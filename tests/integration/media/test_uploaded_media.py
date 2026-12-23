"""Media reads each file where Synchronisation's upload put it, over rclone and local folders.

Most tests import an invented card, run the real upload over rclone (D-574) and then read or
restore a file through Media's cloud store, which finds it by the path that the import recorded
(D-227). rclone treats the test's own folder as the organisation's storage (D-263).
"""

import dataclasses
import datetime as dt
import hashlib
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.media.adapters import recorded_paths
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.service import MediaService
from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import MediaFile
from pacha.shared_kernel.enumerations import FileState, FolderKind, MediaKind, Role
from pacha.shared_kernel.identifiers import CardId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import MediumFile
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.tables import open_own_file
from tests.contract_bindings.media.backups import PASSWORD
from tests.support.media_upload import FOLDERS, FakeMediaFiles, UploadWork, upload_over
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst, jpeg
from tests.support.restores import RestoreScene, restore_scene_in

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER
CARD = "/cards/ST22_R1"
PLAIN_PHOTO = "DCIM/100MEDIA/IMG_0001.JPG"
GPS_PHOTO = "DCIM/100MEDIA/IMG_0009.JPG"


@dataclasses.dataclass
class UploadedCard:
    """A card that Media imported and Synchronisation uploaded, in a storage of the test.

    Attributes:
        world: Media's world, whose file holds the card's rows.
        control: The remote control of the test's rclone daemon.
        store: The folder that rclone serves as the organisation's storage.
        photos: The bytes of each imported file, by its path in the card.
    """

    world: MediaWorld
    control: RcloneControl
    store: Path
    photos: dict[str, bytes]

    def cloud(self, *folders: FolderKind) -> RcloneCloudStore:
        """Give Media's cloud store over the folders that a computer reaches."""
        roots = {folder: str(self.store / FOLDERS[folder]) for folder in folders}
        return RcloneCloudStore(self.control, roots, recorded_paths(self.world.own))

    def medium(self, photo: str) -> MediaId:
        """Give the medium of a file of the card."""
        (medium,) = [
            row.id for row in self.world.card_media() if row.store_path == f"ST22_R1/{photo}"
        ]
        return MediaId(uuid.UUID(medium))

    def service_without(self, photo: str, *folders: FolderKind) -> MediaService:
        """Give the service of a computer that lacks a photo and reaches the given folders."""
        self.world.store.remove_file(self.medium(photo))
        return MediaService(
            self.world.own, dataclasses.replace(self.world.ports, cloud=self.cloud(*folders))
        )

    def file(self, folder: FolderKind, photo: str) -> Path:
        """Give the place where the upload put a file of the card (D-227)."""
        return self.store / FOLDERS[folder] / "media" / "ST22_R1" / photo


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


@pytest.fixture
def card(tmp_path: Path, control: RcloneControl) -> Iterator[UploadedCard]:
    store = tmp_path / "store"
    store.mkdir()
    (tmp_path / "synchronisation").mkdir()
    photos = burst(FIRST_PHOTO, [5])
    photos[GPS_PHOTO] = jpeg(FIRST_PHOTO, gps=True)
    with (
        MediaWorld.open(tmp_path / "pacha") as world,
        open_own_file(tmp_path / "synchronisation") as synchronisation,
    ):
        world.source.add_card(CARD, photos)
        world.import_card(CARD)
        media = FakeMediaFiles()
        for row in world.card_media():
            media.add(_medium_file(world, row), world.store.copies[PurePosixPath(row.store_path)])
        work = UploadWork()
        upload_over(
            synchronisation,
            media,
            RcloneStore(control, str(store)),
            RcloneHashes(control, str(store)),
            work,
            shared_copy_of=shared_copy_of,
        ).upload_waiting(world.coordinator)
        assert [task.state for task in work.tasks] == ["finished"]
        yield UploadedCard(world, control, store, photos)


def _medium_file(world: MediaWorld, row: CardMediumRow) -> MediumFile:
    """Give an imported medium as Media's view hands it to the upload."""
    (fingerprint,) = [medium.fingerprint for medium in world.media() if medium.id == row.id]
    copy = row.shared_copy_fingerprint
    return MediumFile(
        medium=MediaId(uuid.UUID(row.id)),
        card=CardId(uuid.UUID(row.card)),
        store_path=row.store_path,
        fingerprint=Fingerprint(fingerprint),
        carries_gps=bool(row.carries_gps),
        shared_copy_fingerprint=None if copy is None else Fingerprint(copy),
    )


def test_a_member_fetches_the_uploaded_photo_byte_for_byte(card: UploadedCard) -> None:
    fetched = card.cloud(SHARED).fetch(card.medium(PLAIN_PHOTO))

    assert fetched == card.photos[PLAIN_PHOTO]


def test_a_coordinator_fetches_the_original_with_gps_and_a_member_its_copy(
    card: UploadedCard,
) -> None:
    medium = card.medium(GPS_PHOTO)

    coordinators = card.cloud(SHARED, COORDINATORS).fetch(medium)
    members = card.cloud(SHARED).fetch(medium)

    assert coordinators == card.photos[GPS_PHOTO]
    assert members == shared_copy_of(card.photos[GPS_PHOTO])


def test_the_hash_of_each_uploaded_file_is_that_of_the_bytes_sent(card: UploadedCard) -> None:
    cloud = card.cloud(SHARED, COORDINATORS)
    copy = shared_copy_of(card.photos[GPS_PHOTO])
    assert copy is not None, "a JPEG with GPS has a members' copy"

    hashes = [
        cloud.hash_of(card.medium(PLAIN_PHOTO), SHARED),
        cloud.hash_of(card.medium(GPS_PHOTO), SHARED),
        cloud.hash_of(card.medium(GPS_PHOTO), COORDINATORS),
    ]

    assert hashes == [
        hashlib.sha256(content).hexdigest()
        for content in (card.photos[PLAIN_PHOTO], copy, card.photos[GPS_PHOTO])
    ]


def test_a_restore_replaces_the_damaged_file_at_its_own_place(card: UploadedCard) -> None:
    cloud = card.cloud(SHARED, COORDINATORS)
    uploaded = card.file(SHARED, PLAIN_PHOTO)
    uploaded.write_bytes(b"a photo that a sync client damaged")
    before = [found.name for found in cloud.listing(SHARED)]

    restored = cloud.restore_file(card.medium(PLAIN_PHOTO), card.photos[PLAIN_PHOTO], SHARED)

    assert restored
    assert uploaded.read_bytes() == card.photos[PLAIN_PHOTO]
    # A second file beside the first would read as planted, or hide the damage from the check.
    assert [found.name for found in cloud.listing(SHARED)] == before


def _member(world: MediaWorld, role: Role) -> PersonId:
    return world.people.give(PersonId(uuid.uuid4()), role)


def test_another_photo_in_the_place_of_an_uploaded_one_never_shows_and_its_sequence_goes_to_repair(
    card: UploadedCard,
) -> None:
    # Someone with edit rights on the shared folder puts a photo of a puma, taken elsewhere, in
    # the place of a photo of the sequence (UC-10 E20). A reader decodes it as well as any other.
    card.file(SHARED, PLAIN_PHOTO).write_bytes(jpeg(FIRST_PHOTO + dt.timedelta(days=90)))
    medium, member = card.medium(PLAIN_PHOTO), _member(card.world, Role.ANNOTATOR)
    service = card.service_without(PLAIN_PHOTO, SHARED)
    (row,) = [found for found in card.world.card_media() if found.id == str(medium)]

    shown = service.get_medium(member, medium)
    service.send_sequence_to_repair(member, SequenceId(uuid.UUID(row.sequence)), None)

    assert shown == MediaFile(medium=medium, kind=MediaKind.STILL, content=None, opens=False)
    unreadable = {
        found.id for found in card.world.media() if found.file_state == FileState.UNREADABLE.value
    }
    assert unreadable == {str(medium)}


def test_a_member_opens_the_copy_without_gps_of_an_uploaded_photo(card: UploadedCard) -> None:
    service = card.service_without(GPS_PHOTO, SHARED)

    shown = service.get_medium(_member(card.world, Role.ANNOTATOR), card.medium(GPS_PHOTO))

    assert shown.opens
    assert shown.content == shared_copy_of(card.photos[GPS_PHOTO])


def test_a_coordinator_opens_the_original_with_gps_of_an_uploaded_photo(
    card: UploadedCard,
) -> None:
    service = card.service_without(GPS_PHOTO, SHARED, COORDINATORS)

    shown = service.get_medium(_member(card.world, Role.COORDINATOR), card.medium(GPS_PHOTO))

    assert shown.opens
    assert shown.content == card.photos[GPS_PHOTO]


@pytest.fixture
def backed_up(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path / "pacha") as scene:
        scene.back_up()
        scene.world.shell.later()
        yield scene


def test_a_photo_whose_recorded_path_leaves_the_media_folder_stops_no_other_photo_s_restore(
    tmp_path: Path, control: RcloneControl, backed_up: RestoreScene
) -> None:
    world, outside = backed_up.world, "../records/2026.jsonl"
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        CardMediumRow.update(store_path=outside).where(
            CardMediumRow.id == str(backed_up.medium("IMG_0001.JPG"))
        ).execute()
    shared = tmp_path / "store" / "shared"
    shared.mkdir(parents=True)
    roots = {SHARED: str(shared), COORDINATORS: str(tmp_path / "store" / "coordinators")}
    cloud = RcloneCloudStore(control, roots, recorded_paths(world.own))
    service = MediaService(world.own, dataclasses.replace(world.ports, cloud=cloud))

    service.restore_from_backup(world.coordinator, backed_up.request(), PASSWORD)

    result = service.get_restore_result(world.coordinator, backed_up.request())
    assert [found.file_name for found in result.failed] == ["IMG_0001.JPG"]
    assert [found.file_name for found in result.restored] == ["IMG_0002.JPG", "IMG_0003.JPG"]
    assert not (shared / "records").exists()
