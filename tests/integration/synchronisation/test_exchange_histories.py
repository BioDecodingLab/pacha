"""Random histories of sends, outages, cuts and late stamps leave every computer alike.

Three computers write records and exchange them through a simulated cloud store that loses its
connection halfway through a file, refuses writes, goes silent and hands out a file twice. When
the faults end and each computer has exchanged a few more times, every computer holds the same
records in the same arrival order, nothing is lost and nothing counts twice (D-585, level 1).
"""

import tempfile
from contextlib import ExitStack
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.ports import CloudStoreFullError
from tests.support.exchange_world import SHARED, Computer, World, world_in

NAMES = ("iker", "nadia", "olga")
TRIGGERS = [
    SynchronisationTrigger.REQUEST,
    SynchronisationTrigger.CLOCK,
    SynchronisationTrigger.URGENT_ACT,
]
# A file that waited for its stamps needs one exchange to queue them, one to carry them and one for
# every other computer to receive them. The notary list asks each notary once in 15 seconds, so an
# exchange queues the stamps of one file, and a history of many such files needs many rounds.
HEALING_ROUNDS = 60


class ExchangeHistory(RuleBasedStateMachine):
    """Writes, exchanges and faults in any order, then checks that the computers agree."""

    def __init__(self) -> None:
        """Open a world of three computers in a folder of its own."""
        super().__init__()
        # The stack closes the world first and then removes the folder, in the reverse order of
        # their opening.
        self._stack = ExitStack()
        folder = self._stack.enter_context(tempfile.TemporaryDirectory())
        self._world: World = self._stack.enter_context(world_in(Path(folder)))
        self._computers: dict[str, Computer] = {name: self._world.computer(name) for name in NAMES}
        self._written: set[object] = set()
        self._store = self._world.store

    @rule(name=st.sampled_from(NAMES), count=st.integers(min_value=1, max_value=3))
    def write(self, name: str, count: int) -> None:
        """A computer makes records, as its person's acts do."""
        self._written |= {record.identifier for record in self._computers[name].append(count)}

    @rule(name=st.sampled_from(NAMES), trigger=st.sampled_from(TRIGGERS))
    def exchange(self, name: str, trigger: SynchronisationTrigger) -> None:
        """A computer exchanges, after some minutes."""
        self._world.advance(5)
        self._computers[name].synchronise(trigger)

    @rule(name=st.sampled_from(NAMES))
    def send_while_no_notary_answers(self, name: str) -> None:
        """A computer's file goes up stamp pending, and the notaries answer again after it."""
        self._world.silence_notaries(silent=True)
        self.write(name, 2)
        self.exchange(name, SynchronisationTrigger.REQUEST)
        self._world.silence_notaries(silent=False)

    @rule()
    def cut_the_connection_in_the_next_file(self) -> None:
        """The next file goes up half, and the connection stops."""
        self._store.cut_next_write = True

    @rule(on=st.booleans())
    def lose_the_connection(self, *, on: bool) -> None:
        """The store becomes unreachable, or reachable again."""
        self._store.unreachable = on

    @rule(on=st.booleans())
    def fill_the_store(self, *, on: bool) -> None:
        """The store refuses every write because it is full, or accepts them again."""
        self._store.refuse = (lambda: CloudStoreFullError("the store is full")) if on else None

    @rule(on=st.booleans())
    def silence_the_notaries(self, *, on: bool) -> None:
        """No notary answers, or the notaries answer again."""
        self._world.silence_notaries(silent=on)

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def hand_out_a_file_twice(self, data: st.DataObject) -> None:
        """A copy of a file appears at a second path."""
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        content = self._store.files[path]
        self._store.files[f"shared/records/copy-{len(self._store.files)}.jsonl"] = content

    @invariant()
    def no_file_is_rejected(self) -> None:
        """A half-sent file is no rejected file: it has not arrived yet (D-590)."""
        for computer in self._computers.values():
            assert computer.store.files_in(FileState.REJECTED) == []

    def teardown(self) -> None:
        """End the faults, exchange until the files and stamps settle, and compare."""
        try:
            self._store.cut_next_write = False
            self._store.unreachable = False
            self._store.refuse = None
            self._world.silence_notaries(silent=False)
            for _ in range(HEALING_ROUNDS):
                for computer in self._computers.values():
                    self._world.advance(20)
                    computer.synchronise(SynchronisationTrigger.URGENT_ACT)
                if self._settled():
                    break
            self._compare()
        finally:
            self._stack.close()

    def _settled(self) -> bool:
        histories = [computer.arrived() for computer in self._computers.values()]
        return all(history == histories[0] for history in histories) and all(
            not computer.waiting() for computer in self._computers.values()
        )

    def _compare(self) -> None:
        histories = {
            name: [(arrival.key, arrival.record) for arrival in computer.arrived()]
            for name, computer in self._computers.items()
        }
        first, *others = histories.values()
        assert all(other == first for other in others), "the computers hold different records"
        counted = {record.identifier for _, record in first if record.type != "FileStamps"}
        assert counted == self._written, "a written record is missing or invented"
        assert all(record.verdict is Verdict.COUNTS for _, record in first)
        accepted = [
            {file.fingerprint for file in computer.store.files_in(FileState.ACCEPTED)}
            for computer in self._computers.values()
        ]
        assert all(fingerprints == accepted[0] for fingerprints in accepted)
        for computer in self._computers.values():
            assert computer.outbox.records_for(SHARED) == []
            assert computer.waiting() == []


ExchangeHistory.TestCase.settings = settings(max_examples=30, stateful_step_count=20, deadline=None)
TestExchangeHistory = ExchangeHistory.TestCase
