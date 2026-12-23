"""Random histories of sends, outages, tampering and revoked keys leave every computer alike.

Three computers of one founded organisation write records and exchange them through a simulated
cloud store that loses its connection halfway through a file, refuses writes, goes silent,
hands out a file twice, holds a file back and gives it late, and receives altered copies. Files
are also deleted, edited or stripped of their stamps in place, and a computer that holds the
original uploads it again (D-267). The coordinator may revoke another computer's key or remove
another person's role. While no notary answers, the coordinator's computer, when online,
witnesses the files that wait (D-908). When the faults end and each computer has exchanged a few
more times, every computer holds the same records with the same verdicts in the same arrival order,
nothing is lost and nothing counts twice (D-585, level 1; UC-10 E9, E13 to E18).
"""

import hashlib
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from pacha.shared_kernel.enumerations import Role, SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import with_stamps
from pacha.synchronisation.ports import CloudStoreFullError
from tests.support.clock_episodes import SetClockError
from tests.support.exchange_world import (
    SHARED,
    Computer,
    FixedCoordinators,
    HalfWritingStore,
    World,
    world_in,
)
from tests.support.membership import found, grant, person_of, revoke, sign_up

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import RecordId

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
# The founder's computer, which holds the coordinator role and may revoke the others' keys.
FOUNDER = NAMES[0]
# An altered copy goes under a name of its own, so the invariant knows which rejections to expect.
# The place of a changed byte is drawn with a fixed bound and then fitted to the file, because the
# files' sizes vary with the random keys, and Hypothesis replays a draw only under equal bounds.
PLACES = st.integers(min_value=0, max_value=1_000_000)
ALTERED = "shared/records/altered-"


def _signer_of(name: str) -> Ed25519Signer:
    """Give a computer the same key in every example.

    A file's name carries its key (D-582), and the rules pick files in the order of their names,
    so Hypothesis replays an example only when each computer keeps its key.
    """
    seed = hashlib.sha256(name.encode()).digest()
    return Ed25519Signer(Ed25519PrivateKey.from_private_bytes(seed))


class ExchangeHistory(RuleBasedStateMachine):  # pylint: disable=too-many-instance-attributes  # Each kind of fault keeps what it did.
    """Writes, exchanges and faults in any order, then checks that the computers agree."""

    def __init__(self) -> None:
        """Open a world of three computers in a folder of its own."""
        super().__init__()
        # The stack closes the world first and then removes the folder, in the reverse order of
        # their opening.
        self._stack = ExitStack()
        folder = self._stack.enter_context(tempfile.TemporaryDirectory())
        self._world: World = self._stack.enter_context(world_in(Path(folder)))
        self._world.acts = MembershipCheck()
        # The founder is the coordinator, whose computer witnesses the files that wait for their
        # stamps, and every computer counts her witnesses (D-908).
        coordinators = FixedCoordinators({person_of(FOUNDER): self._world.clock.now()})
        self._computers: dict[str, Computer] = {
            name: self._world.computer(
                name,
                author=person_of(name),
                signer=_signer_of(name),
                coordinators=coordinators,
                clock_error=SetClockError() if name == FOUNDER else None,
            )
            for name in NAMES
        }
        self._written: set[object] = set()
        self._grants: dict[str, RecordId] = {}
        self._held: dict[str, bytes] = {}
        self._copied: dict[str, str] = {}
        self._edited: set[str] = set()
        self._found()

    @property
    def _store(self) -> HalfWritingStore:
        """The world's store, which the rules cut, fill, copy and alter."""
        return self._world.store

    def _found(self) -> None:
        """Found the organisation and make every person an annotator, all exchanged."""
        founder = self._computers[FOUNDER]
        found(founder)
        for name, computer in self._computers.items():
            if name != FOUNDER:
                sign_up(computer)
            given = grant(founder, computer.author, Role.ANNOTATOR, self._world.clock.now())
            self._grants[name] = given.identifier
        grant(founder, founder.author, Role.COORDINATOR, self._world.clock.now())
        for computer in self._computers.values():
            self.exchange(computer.name, SynchronisationTrigger.REQUEST)

    @rule(name=st.sampled_from(NAMES), count=st.integers(min_value=1, max_value=3))
    def write(self, name: str, count: int) -> None:
        """A computer makes records, as its person's acts do."""
        self._written |= {record.identifier for record in self._computers[name].append(count)}

    @rule(name=st.sampled_from(NAMES), trigger=st.sampled_from(TRIGGERS))
    def exchange(self, name: str, trigger: SynchronisationTrigger) -> None:
        """A computer exchanges, after some minutes."""
        self._world.advance(5)
        computer = self._computers[name]
        # Each computer exchanges as its own person, who signs its witnesses.
        computer.service.synchronise(computer.author, trigger, SynchronisationScope.RECORDS_ONLY)

    @rule(name=st.sampled_from(NAMES))
    def send_while_no_notary_answers(self, name: str) -> None:
        """A computer's file goes up stamp pending, and the notaries answer again after it."""
        self._world.silence_notaries(silent=True)
        self.write(name, 2)
        self.exchange(name, SynchronisationTrigger.REQUEST)
        self._world.silence_notaries(silent=False)

    @rule(name=st.sampled_from(NAMES[1:]), online=st.booleans())
    def send_while_the_coordinator_witnesses(self, name: str, *, online: bool) -> None:
        """A file goes up stamp pending; the coordinator's computer, when online, witnesses it."""
        self._world.silence_notaries(silent=True)
        self.write(name, 2)
        self.exchange(name, SynchronisationTrigger.REQUEST)
        if online:
            self.exchange(FOUNDER, SynchronisationTrigger.REQUEST)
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
        """A copy of a file appears at a second path; a copy of an altered file is altered too."""
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        prefix = ALTERED if path.startswith(ALTERED) else "shared/records/copy-"
        copy = f"{prefix}{len(self._store.files)}.jsonl"
        self._store.files[copy] = self._store.files[path]
        self._copied[copy] = path

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def plant_an_altered_copy(self, data: st.DataObject) -> None:
        """A copy with one byte changed before its stamps appears beside a file (UC-10 E13)."""
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        content = bytearray(self._store.files[path])
        stamps = content.rfind(b',"stamps":')
        if stamps <= 0:
            return
        position = data.draw(PLACES) % stamps
        content[position] = (content[position] + 1) % 256
        self._store.files[f"{ALTERED}{len(self._store.files)}.jsonl"] = bytes(content)

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def hold_a_file_back(self, data: st.DataObject) -> None:
        """A file goes missing from the store; it comes back late, at the end (UC-10 E14)."""
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        self._held[path] = self._store.files.pop(path)

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def delete_a_file(self, data: st.DataObject) -> None:
        """A file goes from the store for good; a computer that holds it uploads it (UC-10 E14)."""
        del self._store.files[data.draw(st.sampled_from(sorted(self._store.files)))]

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def edit_a_file_in_place(self, data: st.DataObject) -> None:
        """One byte enters the store's own copy before the stamps (UC-10 E13).

        The edit changes the size, which the listing shows; an edit that keeps it waits for the
        listing of changes (task S2-LIST).
        """
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        content = self._store.files[path]
        stamps = content.rfind(b',"stamps":')
        if stamps <= 0:
            return
        position = data.draw(PLACES) % stamps
        self._store.files[path] = content[:position] + b"x" + content[position:]
        self._edited.add(path)

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def remove_the_stamps_in_place(self, data: st.DataObject) -> None:
        """The stamps go from the store's own copy, so it would count later (UC-10 E16)."""
        path = data.draw(st.sampled_from(sorted(self._store.files)))
        try:
            stripped = with_stamps(self._store.files[path], ())
        except ValueError:
            # A file cut halfway holds no last line, so it has no stamps to remove.
            return
        if stripped != self._store.files[path]:
            self._store.files[path] = stripped
            self._edited.add(path)

    @rule(name=st.sampled_from(NAMES[1:]))
    def revoke_a_key(self, name: str) -> None:
        """The coordinator revokes another computer's key; its later files count for nothing."""
        revoke(self._computers[FOUNDER], self._computers[name].key)
        self.exchange(FOUNDER, SynchronisationTrigger.URGENT_ACT)

    @rule(name=st.sampled_from(NAMES[1:]))
    def remove_a_role(self, name: str) -> None:
        """The coordinator removes a person's role; her later acts are kept without counting."""
        author, now = self._computers[name].author, self._world.clock.now()
        founder, given = self._computers[FOUNDER], self._grants[name]
        grant(founder, author, Role.ANNOTATOR, now, removing=given)
        self.exchange(FOUNDER, SynchronisationTrigger.URGENT_ACT)

    @invariant()
    def only_altered_copies_are_rejected(self) -> None:
        """A half-sent file is no rejected file: it has not arrived yet (D-590).

        A copy without stamps of a file that its author's next file stamped can show its bytes
        only beside its original, so a computer that judges the copy while the original is held
        back rejects it. A file edited or stripped of its stamps in place is rejected too.
        """
        for computer in self._computers.values():
            rejected = computer.store.files_in(FileState.REJECTED)
            assert all(
                file.path.startswith(ALTERED)
                or file.path in self._edited
                or self._copied.get(file.path) in self._held.keys() | self._edited
                for file in rejected
            )

    def teardown(self) -> None:
        """End the faults, exchange until the files and stamps settle, and compare."""
        try:
            self._store.cut_next_write = False
            self._store.unreachable = False
            self._store.refuse = None
            self._world.silence_notaries(silent=False)
            # A file held back comes back late, unless its author already sent it again.
            for path, content in self._held.items():
                self._store.files.setdefault(path, content)
            for _ in range(HEALING_ROUNDS):
                for computer in self._computers.values():
                    self.exchange(computer.name, SynchronisationTrigger.URGENT_ACT)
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
        answers = {record.identifier for _, record in first if record.type == "Answer"}
        assert answers == self._written, "a written record is missing or invented"
        marks = [
            set(
                computer.own.connection.execute("SELECT id, coordinator_may_count FROM refused_act")
            )
            for computer in self._computers.values()
        ]
        # Files reach the computers in different orders, and the mark follows the arrivals alone
        # (D-694).
        assert all(marked == marks[0] for marked in marks), "a coordinator may count other acts"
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
