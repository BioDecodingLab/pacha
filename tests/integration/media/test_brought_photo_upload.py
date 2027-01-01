"""A brought photo reaches the shared folder before its record, over rclone and real files.

An expert's laptop keeps her reference photo without its metadata, then sends that copy through
rclone, which treats a local folder as the shared folder. Media records the copy's fingerprint
and size only once the provider's hash equals it, so no computer looks for a file that the store
lacks (D-584, UC-48 E7). A second computer replays the records into its own SQLite file and
fetches the photo as a member does (D-354, C52 of D-1079). Every person and photo is invented.
"""

import contextlib
import dataclasses
import hashlib
import io
import shutil
import uuid
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Final, cast

import pytest
from PIL import ExifTags, Image

from pacha.media.adapters import LocalMediaStore, recorded_paths
from pacha.media.backup_destination import MEDIA_FOLDER, RemoteControl
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.local_copy import LocalCopy, stored_paths
from pacha.media.reactions import REFERENCE_PHOTO
from pacha.media.records import RowHandler
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import BroughtPhotoRow, MediaRow
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FileState, FolderKind, MediaKind, PersonStatus
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from tests.support.backup_places import silent_rclone_control
from tests.support.bus import History, Waiting, arrival
from tests.support.media import FakeComputers
from tests.support.media_samples import INVENTED_POSITION, exif, heic
from tests.support.media_world import KEY, MediaWorld

EXPERT = PersonId(uuid.UUID(int=9202))
MEDIUM = MediaId(uuid.UUID(int=9203))
SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER
BROUGHT = "BroughtPhoto"
XMP = b"<x:xmpmeta>GPSLatitude 10,30S</x:xmpmeta>"
"""An XMP packet that names a position, as a photo program writes it."""


def _jpeg_with_position() -> bytes:
    """Make an expert's JPEG whose EXIF holds a GPS position and whose XMP names it too."""
    buffer = io.BytesIO()
    image = Image.effect_noise((64, 48), 40).convert("RGB")
    image.save(buffer, "JPEG", exif=exif(position=INVENTED_POSITION), xmp=XMP)
    return buffer.getvalue()


def _heic_with_position() -> bytes:
    """Make an expert's phone photo whose EXIF holds a GPS position."""
    return heic(position=INVENTED_POSITION)


ORIGINALS: Final[Mapping[str, Callable[[], bytes]]] = {
    "jpeg": _jpeg_with_position,
    "heic": _heic_with_position,
}
"""The photos that an expert gives, each with a position that no copy may keep (QA-0)."""


@dataclasses.dataclass
class CountedControl:
    """rclone's remote control, which counts each upload and may spoil or drop the next one.

    Attributes:
        control: The remote control of the running daemon.
        uploads: The name of each file uploaded, in order.
        spoil_next: Whether the next upload writes other bytes, as a damaged transfer does.
        drop_next: Whether the next upload writes nothing, as a provider does when it accepts a
            file and then fails to keep it.
    """

    control: RemoteControl
    uploads: list[str] = dataclasses.field(default_factory=list)
    spoil_next: bool = False
    drop_next: bool = False

    @property
    def address(self) -> str:
        """Where the running daemon listens."""
        return self.control.address

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Run one command of the remote control."""
        return self.control.call(command, params)

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Write a whole file, spoiled or dropped when the test asked for it."""
        self.uploads.append(name)
        spoiled, self.spoil_next = self.spoil_next, False
        dropped, self.drop_next = self.drop_next, False
        if not dropped:
            self.control.upload(fs, folder, name, content + b"spoiled" if spoiled else content)

    def download(self, fs: str, path: str) -> bytes:
        """Read a whole file."""
        return self.control.download(fs, path)


@dataclasses.dataclass
class Laptop:
    """The expert's laptop: Media over a real local store, and the cloud store's two folders.

    Attributes:
        world: Media's world, whose outbox keeps every record that the laptop wrote.
        folders: The shared folder and the coordinators' folder, as rclone reaches them.
        control: The counted remote control of the cloud store.
        given: The photo that the expert gave, with its metadata.
    """

    world: MediaWorld
    folders: dict[FolderKind, Path]
    control: CountedControl
    given: Path

    def cloud(self, control: RemoteControl | None = None) -> RcloneCloudStore:
        """Give the cloud store over both folders, through the counted control or another one."""
        return RcloneCloudStore(
            control or self.control,
            {kind: str(root) for kind, root in self.folders.items()},
            recorded_paths(self.world.own),
        )

    def run(self, control: RemoteControl | None = None) -> int:
        """Run the laptop's copy once, through the counted control or another one."""
        ports = dataclasses.replace(self.world.ports, cloud=self.cloud(control))
        return LocalCopy(self.world.own, ports).keep_brought_photos()

    def brought_records(self) -> list[Record]:
        """Give the BroughtPhoto records that the laptop wrote."""
        return [record for record in self.world.outbox.appended if record.type == BROUGHT]

    def uploaded(self) -> Path:
        """Give the place of the photo's file in the shared folder (MA5)."""
        return self.folders[SHARED] / MEDIA_FOLDER / str(MEDIUM)

    def kept(self) -> bytes:
        """Read the copy without metadata that the local store keeps."""
        return self.world.ports.store.read(MEDIUM)


@pytest.fixture(scope="module")
def daemon(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as running:
        yield running


def _laptop(tmp_path: Path, daemon: RcloneControl, original: bytes) -> Iterator[Laptop]:
    folders = {SHARED: tmp_path / "shared", COORDINATORS: tmp_path / "coordinators"}
    for root in folders.values():
        root.mkdir()
    given = tmp_path / "expert" / "bear_left.photo"
    given.parent.mkdir()
    given.write_bytes(original)
    with MediaWorld.open(tmp_path / "laptop") as world:
        store = LocalMediaStore(tmp_path / "laptop-store", stored_paths(world.own))
        world.ports = dataclasses.replace(world.ports, store=store)
        # Annotation writes the reference photo into the same outbox, which hands it to Media.
        world.outbox.append(
            make_record(
                world.shell.clock,
                record_type=REFERENCE_PHOTO,
                version=1,
                author=EXPERT,
                key=KEY,
                body={"photo": str(uuid.UUID(int=9204)), "medium": str(MEDIUM), "file": str(given)},
            )
        )
        yield Laptop(world, folders, CountedControl(daemon), given)


@pytest.fixture(params=sorted(ORIGINALS))
def laptop(
    request: pytest.FixtureRequest, tmp_path: Path, daemon: RcloneControl
) -> Iterator[Laptop]:
    yield from _laptop(tmp_path, daemon, ORIGINALS[request.param]())


@pytest.fixture
def jpeg_laptop(tmp_path: Path, daemon: RcloneControl) -> Iterator[Laptop]:
    yield from _laptop(tmp_path, daemon, _jpeg_with_position())


def _store_files(laptop: Laptop) -> dict[Path, bytes]:
    """Read every file of both folders of the cloud store."""
    return {
        path: path.read_bytes()
        for root in laptop.folders.values()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_a_run_sends_the_kept_copy_and_records_its_fingerprint_after_the_file(
    laptop: Laptop, monkeypatch: pytest.MonkeyPatch
) -> None:
    file_there: list[bool] = []
    append = laptop.world.outbox.append

    def append_and_look(*records: Record) -> None:
        file_there.append(laptop.uploaded().is_file())
        append(*records)

    monkeypatch.setattr(laptop.world.outbox, "append", append_and_look)

    assert laptop.run() == 1

    (record,) = laptop.brought_records()
    content = laptop.uploaded().read_bytes()
    assert file_there == [True]
    assert content == laptop.kept()
    assert hashlib.sha256(content).hexdigest() == record.body["fingerprint"]
    assert record.body["size_bytes"] == len(content)
    assert record.body["kind"] == MediaKind.STILL.value
    assert record.body["file_state"] == FileState.AVAILABLE.value
    assert record.body["imported_by"] == str(EXPERT) == str(record.author)
    original = laptop.given.read_bytes()
    assert original not in _store_files(laptop).values()
    with laptop.world.own.bound():
        assert MediaRow.get_by_id(str(MEDIUM)).fingerprint == record.body["fingerprint"]


def test_the_uploaded_bytes_hold_no_exif_xmp_or_gps_block(laptop: Laptop) -> None:
    laptop.run()

    content = laptop.uploaded().read_bytes()
    # JPEG's EXIF segment opens with «Exif\0\0» and PNG's with the chunk «eXIf»; XMP sits in a
    # JPEG segment or a PNG text chunk (QA-0).
    for block in (b"Exif\x00\x00", b"eXIf", b"http://ns.adobe.com/xap/", b"xmpmeta", b"iTXt"):
        assert block not in content
    with Image.open(io.BytesIO(content)) as photo:
        assert not dict(photo.getexif())
        assert not photo.getexif().get_ifd(ExifTags.IFD.GPSInfo)
        assert not {"exif", "xmp", "XML:com.adobe.xmp"} & set(photo.info)


@contextlib.contextmanager
def _desk(folder: Path, records: list[Record]) -> Iterator[tuple[MediaWorld, History]]:
    """Start a second computer whose Media replays the laptop's records in their order."""
    with MediaWorld.open(folder) as desk:
        history = History()
        history.land(*(arrival(record, minute) for minute, record in enumerate(records, 1)))
        _started(desk, history)
        yield desk, history


def _started(desk: MediaWorld, history: History) -> MediaSubscriber:
    """Start Media's subscriber over the desk's file, as the core does at each start."""
    subscriber = MediaSubscriber(desk.own)
    bus = RecordBus(history, Waiting(history))
    bus.subscribe(subscriber.subscriber)
    bus.catch_up()
    return subscriber


def _media_row(world: MediaWorld) -> dict[str, object]:
    """Read the brought photo's row of «media», column by column."""
    with world.own.bound():
        found = MediaRow.select().where(MediaRow.id == str(MEDIUM)).dicts().get()
    # Peewee's dicts() gives each row as a dict of its columns, which its stubs type as the model.
    return cast("dict[str, object]", found)


def test_a_second_computer_that_replays_the_records_fetches_the_photo_by_its_fingerprint(
    jpeg_laptop: Laptop, tmp_path: Path, daemon: RcloneControl
) -> None:
    jpeg_laptop.run()

    with _desk(tmp_path / "desk", jpeg_laptop.world.outbox.appended) as (desk, _):
        row = _media_row(desk)
        with desk.own.bound():
            assert BroughtPhotoRow.get_or_none(BroughtPhotoRow.id == str(MEDIUM)) is not None
        # A member's computer reaches only the shared folder (D-354).
        shared = {SHARED: str(jpeg_laptop.folders[SHARED])}
        member = RcloneCloudStore(daemon, shared, recorded_paths(desk.own))
        fetched = member.fetch(MEDIUM)

    assert hashlib.sha256(fetched).hexdigest() == row["fingerprint"]
    assert row == _media_row(jpeg_laptop.world)


def test_a_record_handled_twice_changes_nothing_and_a_restart_resumes_from_the_checkpoint(
    jpeg_laptop: Laptop, tmp_path: Path
) -> None:
    jpeg_laptop.run()
    (record,) = jpeg_laptop.brought_records()

    with _desk(tmp_path / "desk", jpeg_laptop.world.outbox.appended) as (desk, history):
        before = _media_row(desk)
        with desk.own.transaction():
            RowHandler(desk.own).handle(record.model_copy(update={"verdict": Verdict.COUNTS}), None)
        handled_twice = _media_row(desk)
        reads = history.reads
        restarted = _started(desk, history)

        assert handled_twice == before
        assert restarted.checkpoint == history.last()
        assert history.reads == reads + 1
        assert _media_row(desk) == before


def test_a_hash_that_differs_after_the_upload_writes_no_record_and_the_next_run_sends_again(
    jpeg_laptop: Laptop,
) -> None:
    jpeg_laptop.control.spoil_next = True

    assert jpeg_laptop.run() == 1

    assert jpeg_laptop.brought_records() == []
    with jpeg_laptop.world.own.bound():
        assert MediaRow.get_or_none(MediaRow.id == str(MEDIUM)) is None

    assert jpeg_laptop.run() == 0

    assert jpeg_laptop.control.uploads == [str(MEDIUM), str(MEDIUM)]
    (record,) = jpeg_laptop.brought_records()
    content = jpeg_laptop.uploaded().read_bytes()
    assert hashlib.sha256(content).hexdigest() == record.body["fingerprint"]


def test_a_folder_that_kept_no_file_after_the_upload_fails_the_check(jpeg_laptop: Laptop) -> None:
    jpeg_laptop.control.drop_next = True

    checked = jpeg_laptop.cloud().restore_file(MEDIUM, b"an invented photo", SHARED)

    assert checked is False
    assert jpeg_laptop.control.uploads == [str(MEDIUM)]
    assert not jpeg_laptop.uploaded().exists()


def test_an_upload_that_the_store_did_not_keep_writes_no_record_and_the_next_run_sends_again(
    jpeg_laptop: Laptop,
) -> None:
    jpeg_laptop.control.drop_next = True

    assert jpeg_laptop.run() == 1

    assert not jpeg_laptop.uploaded().exists()
    assert jpeg_laptop.brought_records() == []
    with jpeg_laptop.world.own.bound():
        assert MediaRow.get_or_none(MediaRow.id == str(MEDIUM)) is None

    assert jpeg_laptop.run() == 0

    assert jpeg_laptop.control.uploads == [str(MEDIUM), str(MEDIUM)]
    (record,) = jpeg_laptop.brought_records()
    content = jpeg_laptop.uploaded().read_bytes()
    assert content == jpeg_laptop.kept()
    assert hashlib.sha256(content).hexdigest() == record.body["fingerprint"]


def test_a_store_that_does_not_answer_holds_the_record_until_a_later_run_sends_the_file(
    jpeg_laptop: Laptop,
) -> None:
    assert jpeg_laptop.run(silent_rclone_control()) == 1

    assert jpeg_laptop.brought_records() == []
    assert not jpeg_laptop.uploaded().exists()

    jpeg_laptop.run()

    (record,) = jpeg_laptop.brought_records()
    fingerprint = record.body["fingerprint"]
    assert hashlib.sha256(jpeg_laptop.uploaded().read_bytes()).hexdigest() == fingerprint
    files, records = _store_files(jpeg_laptop), list(jpeg_laptop.world.outbox.appended)

    assert jpeg_laptop.run() == 0

    assert jpeg_laptop.control.uploads == [str(MEDIUM)]
    assert _store_files(jpeg_laptop) == files
    assert jpeg_laptop.world.outbox.appended == records


@pytest.mark.parametrize("act", ["deleted", "set-inactive"])
def test_a_computer_whose_person_lost_her_access_sends_nothing(
    jpeg_laptop: Laptop, act: str
) -> None:
    # A run before she lost her access kept the photo while the store did not answer.
    jpeg_laptop.run(silent_rclone_control())
    if act == "deleted":
        computers = FakeComputers(people={KEY: EXPERT}, removed={EXPERT})
    else:
        computers = FakeComputers(people={KEY: EXPERT}, statuses={EXPERT: PersonStatus.INACTIVE})
    jpeg_laptop.world.ports = dataclasses.replace(jpeg_laptop.world.ports, computers=computers)

    assert jpeg_laptop.run() == 0

    assert jpeg_laptop.control.uploads == []
    assert jpeg_laptop.brought_records() == []
    assert _store_files(jpeg_laptop) == {}
