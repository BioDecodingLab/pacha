"""Random histories of sends, outages, tampering and revoked keys leave every computer alike.

Three computers of one founded organisation write records and exchange them through a simulated
cloud store that loses its connection halfway through a file, refuses writes, goes silent,
hands out a file twice, holds a file back and gives it late, and receives altered copies. Files
are also deleted, edited or stripped of their stamps in place, and a computer that holds the
original uploads it again (D-267). A computer that meets a file of its own key for the first time
after someone edited the file's first line asks for a new key, and sends nothing until the file
leaves the store (UC-10 E12). The coordinator may revoke another computer's key or remove another
person's role. While no notary answers, the coordinator's computer, when online, witnesses the
files that wait (D-908).
When the faults end and each computer has exchanged a few more times, every computer holds the
same records with the same verdicts in the same arrival order, nothing is lost and nothing counts
twice (D-585, level 1; UC-10 E9, E12 to E18).

Each history that this test once judged wrongly stays below the machine as a test of its own,
because random histories may not draw it again.
"""

import itertools
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from pacha.shared_kernel.enumerations import Role, SynchronisationScope, SynchronisationTrigger
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import (
    fingerprint_of_file,
    key_start,
    sent_file_of,
    with_stamps,
)
from pacha.synchronisation.ports import CloudStoreFullError
from tests.support.clock_episodes import SetClockError
from tests.support.exchange_history import TRIGGERS, signer_of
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


def _seems_forgotten(content: bytes, computer: Computer) -> bool:
    """Tell whether a file names a computer's key and its outbox does not remember sending it."""
    try:
        sent = sent_file_of(content)
    except ValueError:
        # PACHA passes over a file that does not read and over one that is half sent (D-590).
        return False
    return sent.key == computer.key and not computer.outbox.remembers_sending([sent])


class ExchangeHistory(RuleBasedStateMachine):  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # Each kind of fault is a rule and keeps what it did.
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
                signer=signer_of(name),
                coordinators=coordinators,
                clock_error=SetClockError() if name == FOUNDER else None,
            )
            for name in NAMES
        }
        self._written: set[object] = set()
        self._grants: dict[str, RecordId] = {}
        self._held: dict[str, bytes] = {}
        # A name used twice would give a later copy the verdict of the earlier one.
        self._numbers = itertools.count()
        # Each copy with the file it was made from and, when that is a copy too, all before it.
        self._origins: dict[str, frozenset[str]] = {}
        self._edited: set[str] = set()
        self._altered: set[bytes] = set()
        self._found()

    @property
    def _store(self) -> HalfWritingStore:
        """The world's store, which the rules cut, fill, copy and alter."""
        return self._world.store

    @property
    def stored(self) -> dict[str, bytes]:
        """The bytes of each file in the store, by its path."""
        return self._store.files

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
        before = dict(self.stored)
        try:
            # Each computer exchanges as its own person, who signs its witnesses.
            computer.service.synchronise(
                computer.author, trigger, SynchronisationScope.RECORDS_ONLY
            )
        except KeyFilesNotRemembered:
            # No computer here was restored or copied, so only an edit explains the refusal. The
            # design accepts it, since a new key costs less than a number sent twice (UC-10 E12).
            assert self._edits_taken_for_forgotten_files(computer), "no edit explains the new key"
        # A coordinator's computer that never met the original may vouch for a stripped file
        # (D-908). It uploads the bytes that it holds when the store loses the file, so that
        # upload is as altered as the file was. A computer that holds the original uploads the
        # original (UC-10 E16), so altered bytes from that computer are a fault.
        self._edited |= {
            path
            for path, content in self.stored.items()
            if content != before.get(path)
            and content in self._altered
            and computer.store.held.content_of(fingerprint_of_file(content)) == content
        }

    def _edits_taken_for_forgotten_files(self, computer: Computer) -> set[str]:
        """Name the edited files that make a computer ask for a new key (UC-10 E12).

        A computer knows its own file by the first line and the listed fingerprints. When someone
        edited the first line before the computer met the file, the computer cannot tell the file
        from one that a restore made it forget. An edit of a record's line changes neither part,
        so the computer goes on.
        """
        return {
            path
            for path in self._edited & self._store.files.keys()
            if key_start(computer.key) in path
            and computer.store.file_at(path) is None
            and _seems_forgotten(self._store.files[path], computer)
        }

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
        self.copy(data.draw(st.sampled_from(sorted(self._store.files))))

    def copy(self, path: str) -> str:
        """Copy a file to a path that no file had before, and return that path."""
        prefix = ALTERED if path.startswith(ALTERED) else "shared/records/copy-"
        copy = f"{prefix}{next(self._numbers)}.jsonl"
        self._store.files[copy] = self._store.files[path]
        self._origins[copy] = self._origins.get(path, frozenset()) | {path}
        return copy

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
        self._store.files[f"{ALTERED}{next(self._numbers)}.jsonl"] = bytes(content)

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
        self.delete(data.draw(st.sampled_from(sorted(self._store.files))))

    def delete(self, path: str) -> None:
        """Take a file out of the store."""
        del self._store.files[path]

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
        self.edit(path, data.draw(PLACES) % stamps)

    def edit(self, path: str, position: int) -> None:
        """Put one byte into the store's own copy of a file."""
        content = self._store.files[path]
        self._alter(path, content[:position] + b"x" + content[position:])

    @precondition(lambda self: bool(self._store.files))
    @rule(data=st.data())
    def remove_the_stamps_in_place(self, data: st.DataObject) -> None:
        """The stamps go from the store's own copy, so it would count later (UC-10 E16)."""
        self.strip(data.draw(st.sampled_from(sorted(self._store.files))))

    def strip(self, path: str) -> None:
        """Take the stamps out of the store's own copy of a file."""
        try:
            stripped = with_stamps(self._store.files[path], ())
        except ValueError:
            # A file cut halfway holds no last line, so it has no stamps to remove.
            return
        if stripped != self._store.files[path]:
            self._alter(path, stripped)

    def _alter(self, path: str, content: bytes) -> None:
        self._store.files[path] = content
        self._edited.add(path)
        self._altered.add(content)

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
        back rejects it. A file edited or stripped of its stamps in place is rejected too, and so
        is each copy that comes from it, through however many copies or a computer's own upload.
        """
        for name in NAMES:
            assert all(
                path.startswith(ALTERED)
                or path in self._edited
                or self._origins.get(path, frozenset()) & (self._held.keys() | self._edited)
                for path in self.rejected_by(name)
            )

    def rejected_by(self, name: str) -> set[str]:
        """Name the files that a computer rejected."""
        rejected = self._computers[name].store.files_in(FileState.REJECTED)
        return {file.path for file in rejected}

    def last_file_of(self, name: str) -> str:
        """Name a computer's last upload, which sorts last because a name starts with its time."""
        key = key_start(self._computers[name].key)
        return max(path for path in self._store.files if key in path)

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
            # A computer that asks for a new key sends again once the edited file leaves the store.
            for computer in self._computers.values():
                for path in self._edits_taken_for_forgotten_files(computer):
                    self.delete(path)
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


@contextmanager
def _healed_history() -> Iterator[ExchangeHistory]:
    """Give a test a history that ends its faults, compares its computers and closes."""
    history = ExchangeHistory()
    try:
        yield history
    finally:
        history.teardown()


def test_an_edited_upload_stops_its_author_until_it_leaves_the_store() -> None:
    # The nightly run of 27 December 2026 found this history (D-585). The founder's computer
    # uploads its lost file again, and someone changes the folder in the upload's first line
    # before that computer looks at the store. The computer cannot tell the upload from a file
    # that a restore made it forget, so it sends nothing (UC-10 E12). The healing takes the edited
    # file out of the store, and the waiting records then reach every computer.
    with _healed_history() as history:
        history.delete(history.last_file_of(FOUNDER))
        history.exchange(FOUNDER, SynchronisationTrigger.REQUEST)
        upload = history.last_file_of(FOUNDER)
        history.edit(upload, history.stored[upload].index(b"shared"))
        before = dict(history.stored)
        history.write(FOUNDER, 1)

        history.exchange(FOUNDER, SynchronisationTrigger.REQUEST)

        assert history.stored == before


def test_a_copy_of_a_copy_of_a_stripped_file_is_rejected_as_the_file_is() -> None:
    # The nightly run of 27 December 2026 found this history (D-585). The founder's computer
    # holds the original with its stamps, so it rejects the stripped file and both copies.
    with _healed_history() as history:
        stripped = history.last_file_of(FOUNDER)
        history.strip(stripped)
        first = history.copy(stripped)
        second = history.copy(first)

        history.exchange(FOUNDER, SynchronisationTrigger.REQUEST)

        assert history.rejected_by(FOUNDER) == {stripped, first, second}
        history.only_altered_copies_are_rejected()


def test_the_author_rejects_the_upload_of_a_file_that_the_founder_met_stripped() -> None:
    # Random histories run for the repair of that night showed this one (D-585). While no notary
    # answers, the founder's computer meets the author's first file without its stamps, vouches
    # for it and later uploads it for the lost one. The author holds the original (UC-10 E16).
    with _healed_history() as history:
        author = NAMES[-1]
        original = history.last_file_of(author)
        history.strip(original)
        history.send_while_no_notary_answers(FOUNDER)
        history.delete(original)
        history.exchange(FOUNDER, SynchronisationTrigger.REQUEST)
        upload = history.last_file_of(author)

        history.exchange(author, SynchronisationTrigger.REQUEST)

        assert upload != original
        assert history.rejected_by(author) == {upload}
        history.only_altered_copies_are_rejected()


def test_a_copy_never_takes_the_name_of_a_copy_that_left_the_store() -> None:
    # The histories once named a copy by the number of files in the store. The founder's computer
    # rejects the copy of the stripped file. After that copy and the founder's new upload leave
    # the store, a copy of a whole file would take the rejected copy's name and hide its origin.
    with _healed_history() as history:
        stripped = history.last_file_of(FOUNDER)
        history.strip(stripped)
        rejected = history.copy(stripped)
        history.exchange(FOUNDER, SynchronisationTrigger.REQUEST)
        history.delete(rejected)
        history.delete(history.last_file_of(FOUNDER))

        history.copy(history.last_file_of(NAMES[1]))

        assert rejected in history.rejected_by(FOUNDER)
        history.only_altered_copies_are_rejected()
