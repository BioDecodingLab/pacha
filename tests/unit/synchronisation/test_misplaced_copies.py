"""Which copies a coordinator's computer removes, which rows it forgets, and what a call adds.

A copy is misplaced when it lies in a folder with wider readers than the folder that its first
line names (UC-10 E22.1, D-354, D-955). A file of another organisation stays where it lies. Two
coordinators' computers may find one copy at once, and only the first removal writes a record
(D-970). The keys and folders are invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import itertools
import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.enumerations import ExchangeOutcome as ShownOutcome
from pacha.shared_kernel.enumerations import (
    FolderKind,
    NoticeKind,
    Role,
    StoreWrites,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import decode_record
from pacha.synchronisation.exchange_store import (
    HOLDS_TAKEN_TEXT,
    OTHER_FOLDER,
    ExchangeOutcome,
    ExchangeStore,
    FileState,
    ReceivedFile,
)
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.incoming import MISPLACEMENT_REASONS
from pacha.synchronisation.misplaced_copies import has_wider_readers, misplaced_copies
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
)
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL
from pacha.synchronisation.schedule import UrgentActs
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START
from tests.support.exchange_world import (
    PERSON,
    Computer,
    HalfWritingStore,
    RoomWatchParts,
    World,
    world_in,
)
from tests.support.membership import found, grant
from tests.support.misplaced_copy import (
    KINDS,
    THIRD,
    copies_of,
    copy_found,
    copy_into_shared,
    lenas_computer,
)
from tests.support.store_room import ROOMY, FakeRoom, KeptNotices, grant_role, writes_of

REQUEST: Final = SynchronisationTrigger.REQUEST
_KEY: Final = ComputerKeyId("ab" * 32)
_SHARED: Final = FolderKind.SHARED_FOLDER
_THIRD: Final = FolderKind.THIRD_FOLDER
_COORDINATORS: Final = FolderKind.COORDINATORS_FOLDER
_TEXT: Final = {kind: text for text, kind in KINDS.items()}
_OTHER_ORGANISATION: Final = next(iter(MISPLACEMENT_REASONS - {OTHER_FOLDER}))

# The pairs that UC-10 E22.1 names: a file of the coordinators' folder in the shared folder or in
# the third folder, and a file of the third folder in the shared folder (D-955).
_WIDER: Final = {(_SHARED, _COORDINATORS), (_THIRD, _COORDINATORS), (_SHARED, _THIRD)}


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    """Give a fresh module file of the test's own."""
    with open_own_file(tmp_path) as opened:
        yield opened


def _rejected(found_in: FolderKind, named: FolderKind, reason: str = OTHER_FOLDER) -> ReceivedFile:
    return ReceivedFile(
        path=f"{_TEXT[found_in]}/records/2030-01-07/{_TEXT[named]}-12.jsonl",
        key=_KEY,
        folder=_TEXT[named],
        number=12,
        fingerprint=None,
        state=FileState.REJECTED,
        reason=reason,
        arrived_at=None,
        seen_at=START,
        content=None,
    )


@pytest.mark.parametrize(("found_in", "named"), list(itertools.product(FolderKind, FolderKind)))
def test_only_the_three_pairs_of_e22_give_wider_readers(
    found_in: FolderKind, named: FolderKind
) -> None:
    assert has_wider_readers(found_in, named) is ((found_in, named) in _WIDER)


@pytest.mark.parametrize(("found_in", "named"), list(itertools.product(FolderKind, FolderKind)))
def test_a_rejected_copy_is_listed_for_removal_only_in_a_folder_with_wider_readers(
    own: OwnFile, found_in: FolderKind, named: FolderKind
) -> None:
    store = ExchangeStore(own)
    store.note_file(_rejected(found_in, named))

    listed = [(copy.found_in, copy.copy.folder) for copy in misplaced_copies(store, KINDS)]

    assert listed == ([(found_in, _TEXT[named])] if (found_in, named) in _WIDER else [])


@pytest.mark.parametrize("folder", list(FolderKind))
def test_a_copy_that_holds_a_taken_text_is_listed_for_removal_in_its_own_folder(
    own: OwnFile, folder: FolderKind
) -> None:
    store = ExchangeStore(own)
    store.note_file(_rejected(folder, folder, reason=HOLDS_TAKEN_TEXT))

    listed = [(copy.found_in, copy.copy.folder) for copy in misplaced_copies(store, KINDS)]

    assert listed == [(folder, _TEXT[folder])]


@pytest.mark.parametrize(
    "file",
    [
        _rejected(_SHARED, _COORDINATORS, reason=_OTHER_ORGANISATION),
        replace(_rejected(_SHARED, _SHARED), path="shared/records/2030-01-07/own.jsonl"),
        replace(_rejected(_SHARED, _COORDINATORS), path="elsewhere/records/2030-01-07/c.jsonl"),
        replace(_rejected(_SHARED, _COORDINATORS), folder="elsewhere"),
        replace(_rejected(_SHARED, _COORDINATORS), state=FileState.ACCEPTED, reason=None),
    ],
    ids=[
        "another-organisation",
        "in-its-own-folder",
        "in-a-folder-of-no-kind",
        "naming-a-folder-of-no-kind",
        "accepted",
    ],
)
def test_a_file_that_is_no_misplaced_copy_stays(own: OwnFile, file: ReceivedFile) -> None:
    store = ExchangeStore(own)
    store.note_file(file)

    assert not misplaced_copies(store, KINDS)


@pytest.mark.parametrize(
    "file",
    [
        _rejected(_SHARED, _COORDINATORS, reason=_OTHER_ORGANISATION),
        replace(_rejected(_SHARED, _COORDINATORS), state=FileState.WAITING_FOR_KEY),
    ],
    ids=["another-organisation", "waiting"],
)
def test_forgetting_a_misplaced_copy_keeps_every_other_row_of_its_path(
    own: OwnFile, file: ReceivedFile
) -> None:
    store = ExchangeStore(own)
    store.note_file(file)

    store.forget_removable([file.path])

    assert store.file_at(file.path) is not None


def test_a_second_removal_finds_the_copy_gone_and_adds_nothing(tmp_path: Path) -> None:
    with copy_found(tmp_path) as scene:
        # Another coordinator's computer removed the copy first, so Lena's still holds its row.
        del scene.world.store.files[scene.path]

        scene.lena.exchange.remove_misplaced_copy(PERSON, scene.copy, _SHARED)

        assert scene.lena.waiting() == []
        assert ExchangeStore(scene.lena.own).file_at(scene.path) is None


def test_a_copy_in_another_folder_is_not_removed_by_the_call(tmp_path: Path) -> None:
    with copy_found(tmp_path) as scene:
        before = scene.world.digest()

        scene.lena.exchange.remove_misplaced_copy(PERSON, scene.copy, _THIRD)

        assert scene.world.digest() == before


@pytest.mark.parametrize(
    "change",
    [{"computer_key": ComputerKeyId("cd" * 32)}, {"folder": "shared"}, {"number": 2}],
    ids=["another-key", "another-folder", "another-number"],
)
def test_a_call_that_names_another_file_removes_nothing(
    tmp_path: Path, change: dict[str, object]
) -> None:
    with copy_found(tmp_path) as scene:
        before = scene.world.digest()

        scene.lena.exchange.remove_misplaced_copy(
            PERSON, scene.copy.model_copy(update=change), _SHARED
        )

        assert scene.world.digest() == before


def test_an_exchange_that_knows_no_folder_kinds_refuses_the_call(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        copy, path = copy_into_shared(world)
        greta = world.computer("greta")

        with pytest.raises(CloudStoreError):
            greta.exchange.remove_misplaced_copy(PERSON, copy, _SHARED)

        assert path in world.store.files


def _removal_bodies(world: World, computer: Computer) -> list[dict[str, JsonValue]]:
    """List the body of each removal record of a computer, as the store holds them."""
    return [
        record.body
        for stored in world.cloud.list_files("coordinators")
        if computer.key[:16] in stored.path
        for record in map(decode_record, record_lines_of(world.cloud.read_file(stored.path)))
        if record.type == MISPLACED_COPY_REMOVAL
    ]


def _removals_sent(world: World, computer: Computer) -> list[str]:
    """List the folder that each removal record of a computer names, as the store holds them."""
    return sorted(str(body["found_in"]) for body in _removal_bodies(world, computer))


def test_every_copy_that_an_exchange_finds_leaves_with_one_record_for_each_folder(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        _, paths = copies_of(world, ("shared", "shared", "third"))
        lena = lenas_computer(world)
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        lena.synchronise(REQUEST)

        assert not set(paths) & set(world.store.files)
        assert _removals_sent(world, lena) == sorted([_SHARED.value, _THIRD.value])


def test_the_removal_record_names_the_file_of_the_copy_and_the_folder_it_lay_in(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        copy, (path,) = copies_of(world, ("shared",), named=THIRD, number=2)
        lena = lenas_computer(world)
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        lena.synchronise(REQUEST)

        # Every coordinator learns which file left and from where (UC-10 E22.1, Q2 of the
        # contract of remove_misplaced_copy).
        assert path not in world.store.files
        assert _removal_bodies(world, lena) == [
            {
                "computer_key": copy.computer_key,
                "folder": "third",
                "number": 2,
                "found_in": _SHARED.value,
            }
        ]


class _FailingDeletion(HalfWritingStore):
    """A store that fails the deletion of some paths and takes every write.

    Google Drive refuses to delete a file that another account owns, and a store may stop
    answering between two calls (B1 of the contract of remove_misplaced_copy).

    Attributes:
        failing: The start of each path whose deletion fails; the shared folder at first.
    """

    def __init__(self, error: Callable[[], CloudStoreError]) -> None:
        """Fail each deletion in the shared folder with the error that the test gives."""
        super().__init__()
        self._error = error
        self.failing = "shared/"

    def remove_file(self, path: str) -> None:
        """Fail where the test says, and remove the file elsewhere."""
        if path.startswith(self.failing):
            raise self._error()
        super().remove_file(path)


def _refused() -> CloudStoreError:
    return CloudStoreRefusedError("insufficientFilePermissions")


def _silent() -> CloudStoreError:
    return CloudStoreUnreachableError("the store did not answer the deletion")


# Each folder in turn fails its deletion, so the copy of the other folder must leave and its
# record must go up at once (D-970), whichever folder the removal takes first.
@pytest.mark.parametrize(
    ("failing", "leaves"), [(_SHARED, _THIRD), (_THIRD, _SHARED)], ids=["shared", "third"]
)
@pytest.mark.parametrize("error", [_refused, _silent], ids=["refused", "silent"])
def test_a_deletion_that_fails_keeps_its_copy_and_the_stores_state_while_the_others_leave(
    tmp_path: Path, error: Callable[[], CloudStoreError], failing: FolderKind, leaves: FolderKind
) -> None:
    store = _FailingDeletion(error)
    store.failing = f"{_TEXT[failing]}/"
    with world_in(tmp_path, store) as world:
        _, paths = copies_of(world, ("shared", "third"))
        copies = dict(zip((_SHARED, _THIRD), paths, strict=True))
        notices = KeptNotices()
        lena = lenas_computer(world, notices=notices, room=RoomWatchParts(FakeRoom(ROOMY)))
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        lena.synchronise(REQUEST)

        # The copy that stays keeps its row, so the notice of a misplaced file names it until a
        # later exchange removes it (UC-10 E22); only a refused write sets the state (UC-10 E3.1).
        misplaced = [
            json.loads(text or "{}")["path"]
            for (_, kind, _), text in notices.told.items()
            if kind is NoticeKind.MISPLACED_FILE
        ]
        assert copies[failing] in world.store.files
        assert copies[leaves] not in world.store.files
        assert misplaced == [copies[failing]]
        assert _removals_sent(world, lena) == [leaves.value]
        assert writes_of(lena.folder) is StoreWrites.ACCEPTED
        assert lena.store.last_outcome(lena.key) is ExchangeOutcome.COMPLETED


@pytest.mark.parametrize("error", [_refused, _silent], ids=["refused", "silent"])
def test_a_call_whose_deletion_fails_raises_and_keeps_the_copy_without_a_record(
    tmp_path: Path, error: Callable[[], CloudStoreError]
) -> None:
    with world_in(tmp_path, _FailingDeletion(error)) as world:
        copy, (path,) = copies_of(world, ("shared",))
        lena = lenas_computer(world)
        lena.synchronise(REQUEST)

        # The act cannot be recorded, so the command fails with the store's error (B1).
        with pytest.raises(CloudStoreError):
            lena.exchange.remove_misplaced_copy(PERSON, copy, _SHARED)

        assert path in world.store.files
        assert ExchangeStore(lena.own).file_at(path) is not None
        assert lena.waiting() == []


def _two_copies_one_refused(
    world: World, store: _FailingDeletion, refused: int
) -> tuple[RecordFileRef, list[str]]:
    """Copy a file of the coordinators' folder twice into the shared folder; refuse one copy."""
    copy, paths = copies_of(world, ("shared", "shared"))
    store.failing = paths[refused]
    return copy, paths


# Each copy in turn is the one refused, so the removal must go on past a refused copy whatever
# order the store lists the two in.
_EACH_COPY: Final = pytest.mark.parametrize("refused", [0, 1], ids=["first", "second"])


@_EACH_COPY
def test_an_exchange_removes_and_records_the_copy_beside_one_whose_deletion_fails(
    tmp_path: Path, refused: int
) -> None:
    store = _FailingDeletion(_refused)
    with world_in(tmp_path, store) as world:
        _, paths = _two_copies_one_refused(world, store, refused)
        lena = lenas_computer(world)
        grant_role(lena.own, PERSON, Role.COORDINATOR)

        lena.synchronise(REQUEST)

        # The copy that left reaches every coordinator at once, while the other stays named by
        # its row (UC-10 E22.1, D-970).
        assert [path in world.store.files for path in paths] == [n == refused for n in (0, 1)]
        assert ExchangeStore(lena.own).file_at(paths[refused]) is not None
        assert ExchangeStore(lena.own).file_at(paths[1 - refused]) is None
        assert _removals_sent(world, lena) == [_SHARED.value]


@_EACH_COPY
def test_a_call_records_the_copy_it_removed_before_it_raises_for_the_one_that_stays(
    tmp_path: Path, refused: int
) -> None:
    store = _FailingDeletion(_refused)
    with world_in(tmp_path, store) as world:
        copy, paths = _two_copies_one_refused(world, store, refused)
        lena = lenas_computer(world)
        lena.synchronise(REQUEST)

        with pytest.raises(CloudStoreError):
            lena.exchange.remove_misplaced_copy(PERSON, copy, _SHARED)

        assert [path in world.store.files for path in paths] == [n == refused for n in (0, 1)]
        assert ExchangeStore(lena.own).file_at(paths[refused]) is not None
        assert [record.type for record in lena.waiting()] == [MISPLACED_COPY_REMOVAL]


def test_a_clock_exchange_sends_the_removal_five_minutes_after_the_last_send(
    tmp_path: Path,
) -> None:
    with copy_found(tmp_path) as scene:
        scene.lena.append(1)
        scene.lena.synchronise(REQUEST)
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        scene.world.advance()

        # A clock exchange sends only 15 minutes after the last send, and an urgent act at once
        # (UC-10 V1, D-970).
        scene.lena.synchronise(SynchronisationTrigger.CLOCK)

        assert scene.path not in scene.world.store.files
        assert _removals_sent(scene.world, scene.lena) == [_SHARED.value]


def test_a_clock_exchange_whose_only_deletion_fails_sends_no_answer_before_15_minutes(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path, _FailingDeletion(_refused)) as world:
        _, (path,) = copies_of(world, ("shared",))
        lena = lenas_computer(world)
        grant_role(lena.own, PERSON, Role.COORDINATOR)
        lena.append(1)
        lena.synchronise(REQUEST)
        answers = lena.append(1)
        world.advance()

        # An answer is no urgent act, so without a removal record it waits for the clock
        # exchange 15 minutes after the last send (UC-10 V1).
        lena.synchronise(SynchronisationTrigger.CLOCK)

        assert path in world.store.files
        assert lena.waiting() == answers


def test_a_copy_found_before_the_role_arrived_leaves_in_the_first_exchange_with_the_role(
    tmp_path: Path,
) -> None:
    with copy_found(tmp_path) as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        scene.world.advance()

        scene.lena.synchronise(REQUEST)

        assert scene.path not in scene.world.store.files


def test_a_role_that_arrives_with_the_copy_lets_the_same_exchange_remove_it(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        # Lena's person founded the organisation on another computer and granted herself the
        # coordinator role there; her computer applies that grant in the exchange that finds the
        # copy (D-190).
        founder = world.computer("iker")
        found(founder)
        grant(founder, PERSON, Role.COORDINATOR, world.clock.now())
        founder.synchronise(REQUEST)
        _, (path,) = copies_of(world, ("shared",))
        lena = lenas_computer(world, reacts=True)

        lena.synchronise(REQUEST)

        assert path not in world.store.files


def test_a_refused_send_of_the_removal_ends_the_exchange_as_the_store_refused_it(
    tmp_path: Path,
) -> None:
    with copy_found(tmp_path) as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        scene.world.store.refuse = _full
        scene.world.advance()

        scene.lena.synchronise(REQUEST)

        waiting = {record.type for record in scene.lena.waiting()}
        assert scene.path not in scene.world.store.files
        assert waiting == {MISPLACED_COPY_REMOVAL}
        assert scene.lena.store.last_outcome(scene.lena.key) is ExchangeOutcome.FULL


def test_a_connection_lost_while_the_removal_goes_up_stops_the_exchange_halfway(
    tmp_path: Path,
) -> None:
    with copy_found(tmp_path) as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        # Lena's outbox is empty, so the record of the removal is the exchange's first write.
        scene.world.store.cut_next_write = True
        scene.world.advance()

        scene.lena.synchronise(REQUEST)

        shown = scene.lena.service.get_exchange_status(PERSON).outcome
        assert scene.path not in scene.world.store.files
        # The removal reached the store before the send broke off (UC-10 E2.1).
        assert shown is ShownOutcome.STOPPED_HALFWAY


def _full() -> Exception:
    return CloudStoreFullError("the store refuses every write")


def test_a_call_tells_the_listener_of_urgent_acts_of_its_record(tmp_path: Path) -> None:
    with copy_found(tmp_path) as scene:
        urgent = UrgentActs()
        scene.lena.bus.listen(urgent)

        scene.lena.exchange.remove_misplaced_copy(PERSON, scene.copy, _SHARED)

        assert urgent.owed
