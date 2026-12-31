"""Service tests of a take through the composed core: the person, the media size and the room.

The core gives Annotation the people view over Synchronisation's file, the media view over the
files of Media and Annotation and the folder of Media's local store, and the adapter of the local
store's disk (D-1038, D-1057). A fake stands for the disk, since a real disk's free room changes
while other tests write (C12 of D-1066). Each test arranges an invented batch on offer, with its
media and its holder, in its own data folder, and takes it at the address of take_batch (S1 of
D-1061).
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation import adapters
from pacha.annotation.domain import ROOM_FLOOR_BYTES, DiskReading
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.enumerations import BatchState, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, PersonId, SequenceId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-take-tests-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
# The two sequences of the invented batch hold media of 1,000 and 2,000 bytes, which their
# import recorded at these paths inside Media's local store.
MEDIA_SIZE: Final = 3_000
STORE_PATHS: Final = ("ST31_R2/DCIM/100MEDIA/IMG_0001.JPG", "ST31_R2/DCIM/100MEDIA/IMG_0002.JPG")

type Taking = Callable[[PersonId, int], tuple[int, object]]
"""Takes the invented batch for a holder on a disk with the given free bytes."""


def _holder(files: ModuleFiles, status: PersonStatus) -> PersonId:
    person = PersonId(uuid.uuid4())
    files.arrange(Module.SYNCHRONISATION, "person", {"id": person, "status": status})
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, Role.ANNOTATOR))
    return person


def _batch_on_offer(files: ModuleFiles) -> BatchId:
    # The rows that the commands of UC-06 leave for an open annotation batch on offer that asks
    # one field of two sequences, with the media that Media imported for them.
    batch = BatchId(uuid.uuid4())
    sequences = [SequenceId(uuid.uuid4()) for _ in range(2)]
    offer = {"id": batch, "code": "S26-1120-0a1f", "computed_difficulty": "easy"}
    files.arrange(Module.ANNOTATION, "batch", {**offer, "state": BatchState.OPEN, "on_offer": True})
    files.arrange(Module.ANNOTATION, "annotation_batch", {"id": batch})
    asked = {"annotation_batch": batch, "observation_field": uuid.uuid4()}
    files.arrange(Module.ANNOTATION, "annotation_batch_asked_fields", asked)
    members = ({"batch": batch, "sequence": sequence, "held": True} for sequence in sequences)
    files.arrange(Module.ANNOTATION, "batch_membership", *members)
    media = [str(uuid.uuid4()) for _ in sequences]
    sizes = ({"id": medium, "size_bytes": 1_000 * n} for n, medium in enumerate(media, start=1))
    files.arrange(Module.MEDIA, "media", *sizes)
    placed = zip(media, sequences, STORE_PATHS, strict=True)
    rows = ({"id": m, "sequence": s, "store_path": p} for m, s, p in placed)
    files.arrange(Module.MEDIA, "card_medium", *rows)
    return batch


@dataclass
class _FixedDisk:
    """Stands for the adapter of the local store's disk, with a free room that the test sets.

    Attributes:
        free: The free bytes that the disk reports.
        measured: Each folder whose disk the core asked the adapter to measure.
    """

    free: int = 0
    measured: list[Path] = field(default_factory=list)

    def over(self, folder: Path) -> "_FixedDisk":
        """Stand for the adapter that the core makes over a folder, and keep the folder."""
        self.measured.append(folder)
        return self

    def free_bytes(self) -> int:
        """Give the free room that the test set."""
        return self.free

    def read_disk(self) -> DiskReading:
        """Give a disk of 500 GB with the free room that the test set."""
        return DiskReading(name="/", size=500 * 1024**3, free=self.free)


@pytest.fixture
def disk(monkeypatch: pytest.MonkeyPatch) -> _FixedDisk:
    fixed = _FixedDisk()
    monkeypatch.setattr(adapters, "LocalStoreDisk", fixed.over)
    return fixed


@contextmanager
def _local_api(folder: Path) -> Iterator[TestClient]:
    # The core composes its modules over the test's data folder, as at a launch (S9 of D-1061).
    history = NoRecordFileRead()
    changes = ChangeFeed()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    with (
        CoreThread(lambda: Core.open(folder, ports, changes)) as composed,
        TestClient(create_app(LaunchKey(LAUNCH_KEY), composed, changes)) as api,
    ):
        yield api


def _take_batch(api: TestClient, holder: PersonId, batch: BatchId) -> tuple[int, object]:
    body = {"holder": str(holder), "batch": str(batch)}
    answer = api.post("/annotation/take_batch", json=body, headers=AUTHORIZED)
    return answer.status_code, answer.json() if answer.content else None


@pytest.fixture
def take(module_files: ModuleFiles, disk: _FixedDisk) -> Taking:
    batch = _batch_on_offer(module_files)

    def taking(holder: PersonId, free: int) -> tuple[int, object]:
        disk.free = free
        with _local_api(module_files.folder) as api:
            return _take_batch(api, holder, batch)

    return taking


def _waiting(folder: Path) -> list[str]:
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        return [record.type for record in outbox.records_for(SHARED_FOLDER)]


def _holders(files: ModuleFiles) -> list[str]:
    with closing(open_file(files.path(Module.ANNOTATION))) as annotation:
        return [str(row[0]) for row in annotation.execute("SELECT holder FROM assignment")]


def _assignment_of(files: ModuleFiles, holder: PersonId) -> str:
    with closing(open_file(files.path(Module.ANNOTATION))) as annotation:
        query = "SELECT id FROM assignment WHERE holder = ?"
        return str(annotation.execute(query, (str(holder),)).fetchone()[0])


def _copied_by_media_s_store(files: ModuleFiles, store_path: str, size: int) -> None:
    # Media's store keeps each medium's file at its recorded path inside the store's folder of
    # the data folder (TC-11); the view counts the recorded size, so the bytes only fill the file.
    target = files.folder / MEDIA_STORE_FOLDER / store_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"\xff" * size)


def test_a_take_writes_its_record_and_keeps_the_holder_s_assignment_at_once(
    module_files: ModuleFiles, disk: _FixedDisk, take: Taking
) -> None:
    holder = _holder(module_files, PersonStatus.ACTIVE)

    answer = take(holder, ROOM_FLOOR_BYTES + 10 * MEDIA_SIZE)

    # The author's own computer keeps the take at once, before the record arrives (D-577).
    assert answer == (204, None)
    assert _waiting(module_files.folder) == ["BatchAssignment"]
    assert _holders(module_files) == [str(holder)]
    # The take measures the folder that Media's store fills, so both read one disk (D-593).
    assert disk.measured == [module_files.folder / MEDIA_STORE_FOLDER]


@pytest.mark.parametrize(
    ("room_above_floor", "answer", "waiting"),
    [
        (MEDIA_SIZE - 1, (409, {"exception": "NoRoomForBatchMedia"}), []),
        (MEDIA_SIZE, (204, None), ["BatchAssignment"]),
    ],
    ids=["one byte short", "exact fit"],
)
def test_a_take_needs_room_above_the_floor_for_the_whole_media_of_the_batch(
    module_files: ModuleFiles,
    take: Taking,
    room_above_floor: int,
    answer: tuple[int, object],
    waiting: list[str],
) -> None:
    holder = _holder(module_files, PersonStatus.ACTIVE)

    taken = take(holder, ROOM_FLOOR_BYTES + room_above_floor)

    assert taken == answer
    assert _waiting(module_files.folder) == waiting


def test_an_inactive_holder_is_refused_through_the_people_view(
    module_files: ModuleFiles, take: Taking
) -> None:
    holder = _holder(module_files, PersonStatus.INACTIVE)

    answer = take(holder, ROOM_FLOOR_BYTES + 10 * MEDIA_SIZE)

    assert answer == (409, {"exception": "HolderMayNotTake"})
    assert _waiting(module_files.folder) == []


def test_a_holder_that_the_organisation_does_not_hold_is_refused_before_the_take(
    module_files: ModuleFiles, take: Taking
) -> None:
    _holder(module_files, PersonStatus.ACTIVE)

    answer = take(PersonId(uuid.uuid4()), ROOM_FLOOR_BYTES + 10 * MEDIA_SIZE)

    # The role matrix gives take_batch to the annotator and the expert (UC-01), and a person
    # whom the file does not hold holds no role, so the enforcement point refuses her before
    # Annotation looks her up (D-190). The view's own 404 is tested in test_take_views.py.
    assert answer == (403, {"exception": "ActOutsideRole"})
    assert _waiting(module_files.folder) == []


def test_the_space_freed_counts_the_files_that_media_s_store_keeps_in_the_data_folder(
    module_files: ModuleFiles, disk: _FixedDisk
) -> None:
    # Arrange: her batch holds media of 1,000 and 2,000 bytes, and Media's store has copied only
    # the first.
    holder = _holder(module_files, PersonStatus.ACTIVE)
    batch = _batch_on_offer(module_files)
    _copied_by_media_s_store(module_files, STORE_PATHS[0], 1_000)
    disk.free = ROOM_FLOOR_BYTES + 10 * MEDIA_SIZE

    # Act: she takes the batch, then asks how much room its end frees, at the two addresses.
    with _local_api(module_files.folder) as api:
        taken = _take_batch(api, holder, batch)
        assignment = _assignment_of(module_files, holder)
        body = {"annotator": str(holder), "assignment": assignment}
        freed = api.post("/annotation/get_space_freed", json=body, headers=AUTHORIZED)

    # Assert: the core hands the media view the folder that Media's store fills, so the 1,000
    # bytes copied there count and the 2,000 bytes still missing do not (UC-02 V12.3).
    assert taken == (204, None)
    assert (freed.status_code, freed.json()) == (200, 1_000)
