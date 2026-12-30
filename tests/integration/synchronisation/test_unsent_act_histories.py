"""Random histories of acts and lost connections leave each act whole in the store or nowhere.

Nadia's computer saves acts that need the cloud store and answers that may wait, and Kurt's
computer receives what reaches the store. The connection drops before a send, halfway through a
file or right after its last byte, and returns in any order, and the store may be full for a while.
When the faults end and both computers have exchanged again, each record of an act either lies in a
file of the store or was taken back, never both, and no answer is lost (UC-01 E6, E9, UC-10 E2,
CE-4).
"""

import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.enumerations import StoreWrites, SynchronisationTrigger
from pacha.shared_kernel.records import Verdict, decode_record
from pacha.synchronisation.file_parts import HalfSentFileError, record_lines_of, sent_file_of
from pacha.synchronisation.ports import CloudStoreFullError
from tests.support.exchange_history import TRIGGERS, signer_of
from tests.support.exchange_world import Computer, HalfWritingStore, World, world_in
from tests.support.store_acts import Desk

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pacha.shared_kernel.identifiers import RecordId
    from pacha.shared_kernel.records import Record

COUNTS = st.integers(min_value=1, max_value=3)
# A clock exchange sends once 15 minutes passed since the last send (D-583). The notary list asks
# each notary once in 15 seconds, so an exchange stamps one file, and a history that left many
# files needs many rounds.
HEALING_ROUNDS = 60
HEALING_MINUTES = 15


def _made_by_nadia(records: "Iterable[Record]") -> "set[RecordId]":
    # A file that found no notary ready gets its stamps later, in a record that PACHA makes itself
    # (D-597). The exchange world gives the type «Answer» to every record of a person.
    return {record.identifier for record in records if record.type == "Answer"}


# pylint: disable-next=too-many-instance-attributes  # The end of a history reads each of the sets.
class UnsentActHistory(RuleBasedStateMachine):
    """Saves acts and answers under any order of faults, then reads where each record ended."""

    def __init__(self) -> None:
        """Open a world of two computers in a folder of its own."""
        super().__init__()
        self._stack = ExitStack()
        folder = self._stack.enter_context(tempfile.TemporaryDirectory())
        self._world: World = self._stack.enter_context(world_in(Path(folder)))
        self._nadia = Desk(self._world.computer("nadia", signer=signer_of("nadia")))
        self._kurt: Computer = self._world.computer("kurt", signer=signer_of("kurt"))
        self._answers: set[RecordId] = set()
        self._acts: list[set[RecordId]] = []
        self._refused: set[RecordId] = set()
        self._reached: set[RecordId] = set()

    @property
    def _store(self) -> HalfWritingStore:
        return self._world.store

    @rule(count=COUNTS)
    def answer(self, count: int) -> None:
        """Nadia answers sequences, whose records wait for the next send."""
        self._answers |= self._save("record_answer", count)

    @rule(count=COUNTS)
    def act(self, count: int) -> None:
        """Nadia makes an act that needs the store, and PACHA sends it before it answers her."""
        silent, clear, full = self._store.unreachable, self._clear, self._store.refuse is not None
        act = self._save("take_batch", count)
        self._acts.append(act)
        self._world.advance(1)
        self._nadia.send()
        why = self._nadia.told[-1]
        if why is not None:
            self._refused |= act
        # PACHA knows each of these outcomes for sure when it answers her.
        if silent:
            assert why == NeverReached(writes=None), "the store was silent, and she heard no such"
        elif full:
            assert why == NeverReached(StoreWrites.FULL), (
                "the store was full, and she heard no such"
            )
        if clear:
            assert act <= self._in_store(), "nothing failed, and the act did not reach the store"

    @rule(count=COUNTS)
    def act_before_a_power_cut(self, count: int) -> None:
        """PACHA stops after it saved an act and before it sent the act (D-577)."""
        self._acts.append(self._save("take_batch", count))

    @rule(trigger=st.sampled_from(TRIGGERS))
    def exchange(self, trigger: SynchronisationTrigger) -> None:
        """Nadia's computer exchanges on its own, after some minutes."""
        self._world.advance(5)
        self._nadia.computer.synchronise(trigger)

    @rule(on=st.booleans())
    def lose_the_connection(self, *, on: bool) -> None:
        """The store stops answering, or answers again."""
        self._store.unreachable = on

    @rule()
    def cut_the_connection_in_the_next_file(self) -> None:
        """The next file goes up half, and the connection stops."""
        self._store.cut_next_write = True

    @rule()
    def lose_the_answer_to_the_next_file(self) -> None:
        """The next file goes up whole, and the connection stops before the store says so."""
        self._store.lose_next_answer = True

    @rule(on=st.booleans())
    def fill_the_store(self, *, on: bool) -> None:
        """The store refuses every write because it is full, or accepts them again (UC-10 E3)."""
        self._store.refuse = (lambda: CloudStoreFullError("the store is full")) if on else None

    @invariant()
    def no_answer_is_lost(self) -> None:
        """Each answer waits in the outbox or lies in a file of the store (CE-4)."""
        assert self._answers <= self._in_outbox() | self._in_store()

    @invariant()
    def note_what_reached_the_store(self) -> None:
        """Note each record that a whole file carries, which the end of the history reads."""
        self._reached |= self._in_store()

    @invariant()
    def an_act_that_pacha_took_back_is_nowhere(self) -> None:
        """No outbox, no file and no module keeps a record that PACHA took back (D-370)."""
        kept = self._in_outbox() | self._in_store() | self._shown_to_nadia()
        assert self._refused.isdisjoint(kept)

    def teardown(self) -> None:
        """End the faults, exchange until nothing waits, and read where each record ended."""
        try:
            self._store.unreachable = False
            self._store.cut_next_write = False
            self._store.lose_next_answer = False
            self._store.refuse = None
            for _ in range(HEALING_ROUNDS):
                self._world.advance(HEALING_MINUTES)
                self._nadia.computer.synchronise(SynchronisationTrigger.CLOCK)
                self._kurt.synchronise()
                if self._settled():
                    break
            self._check_the_end()
        finally:
            self._stack.close()

    def _settled(self) -> bool:
        return not self._in_outbox() and self._at_kurt() == self._in_store()

    def _check_the_end(self) -> None:
        in_store = self._in_store()
        acts = set().union(*self._acts)
        assert self._in_outbox() == set(), "a record still waits after the connection returned"
        assert self._answers <= in_store, "an answer never reached the store"
        assert self._reached <= in_store, "PACHA took back a record that a whole file carried"
        assert in_store <= self._answers | acts, "the store holds a record that nobody made"
        assert all(act <= in_store or act.isdisjoint(in_store) for act in self._acts), (
            "the store holds a part of an act"
        )
        # A record that the store lacks was taken back, so no module may still show it.
        assert self._shown_to_nadia() == in_store
        assert self._at_kurt() == in_store
        assert self._nadia.computer.outbox.undecided_acts() == []
        with self._nadia.computer.outbox.lines_taken_back() as lines:
            assert lines == []

    @property
    def _clear(self) -> bool:
        store = self._store
        return not (
            store.unreachable or store.cut_next_write or store.lose_next_answer or store.refuse
        )

    def _save(self, operation: str, count: int) -> "set[RecordId]":
        made = [self._nadia.computer.record(n=number) for number in range(count)]
        return {record.identifier for record in self._nadia.save(operation, *made)}

    def _in_outbox(self) -> "set[RecordId]":
        return _made_by_nadia(self._nadia.waiting())

    def _in_store(self) -> "set[RecordId]":
        """Read the acts and answers of the whole files; half a file counts for nobody (D-590)."""
        found: set[RecordId] = set()
        for content in self._store.files.values():
            try:
                sent_file_of(content)
                lines = record_lines_of(content)
            except (HalfSentFileError, ValueError):
                continue
            found |= _made_by_nadia(decode_record(line) for line in lines)
        return found

    def _at_kurt(self) -> "set[RecordId]":
        return _made_by_nadia(arrival.record for arrival in self._kurt.arrived())

    def _shown_to_nadia(self) -> "set[RecordId]":
        """Give the records whose rows a module of her computer shows, by the last verdict."""
        last = {
            record.identifier: record.verdict
            for record, _ in self._nadia.computer.collector.handled
        }
        return {record for record, verdict in last.items() if verdict is not Verdict.NOT_COUNTED}


UnsentActHistory.TestCase.settings = settings(
    max_examples=30, stateful_step_count=20, deadline=None
)
TestUnsentActHistory = UnsentActHistory.TestCase
