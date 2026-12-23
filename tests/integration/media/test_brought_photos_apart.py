"""The upload of the photos brought here, as the running core starts it after each exchange.

The core's thread keeps each photo and writes its record, and a thread apart sends it (UC-49
main-create.2, D-1059). Media's file is real and the cloud store a fake, so a test changes what it
needs while a photo travels. The work apart runs at once on the test's thread. The expert, her
photos and her computer are invented.
"""

import dataclasses
import errno
import uuid
from collections.abc import Callable, Collection, Iterator
from pathlib import Path

import pytest

from pacha.media.adapters import LocalMediaStore
from pacha.media.local_copy import PHOTO_WORK, LocalCopy, stored_paths
from pacha.media.ports import CloudStore
from pacha.media.reactions import REFERENCE_PHOTO
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.records import make_record
from tests.support.backup_places import FakeMediaCloud
from tests.support.media import FakeComputers
from tests.support.media_samples import photo
from tests.support.media_upload import BusyApart
from tests.support.media_world import KEY, MediaWorld

EXPERT = PersonId(uuid.UUID(int=9301))
LEFT, RIGHT = MediaId(uuid.UUID(int=9302)), MediaId(uuid.UUID(int=9303))
SHARED = FolderKind.SHARED_FOLDER


@dataclasses.dataclass
class _Cloud(FakeMediaCloud):
    """The cloud store, where something may happen while a photo travels.

    Attributes:
        meanwhile: What happens as the next photo travels.
        signed_in: Whether this computer reaches a store at all.
    """

    meanwhile: Callable[[], object] = bool
    signed_in: bool = True

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Keep the photo, after what the test planned for this moment."""
        self.meanwhile()
        return super().restore_file(medium, content, folder)

    def cloud_for(self, media: Collection[MediaId]) -> CloudStore:
        """Give itself, or refuse before a sign-in as the core's own store does."""
        assert media, "a start asks for a store only when it has something to send"
        if not self.signed_in:
            message = "no store is signed in"
            raise ConnectionError(message)
        return self


class _Store(LocalMediaStore):
    """The local store, whose disk may refuse one photo.

    Attributes:
        unwritable: The photo that the disk refuses to write.
        unreadable: The photo that the disk refuses to read.
    """

    unwritable: MediaId | None = None
    unreadable: MediaId | None = None

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keep the photo, unless the disk refuses it."""
        if medium == self.unwritable:
            raise PermissionError(errno.EACCES, "the disk refuses the photo")
        super().receive_file(medium, content)

    def read(self, medium: MediaId) -> bytes:
        """Read the photo, unless the disk refuses it."""
        if medium == self.unreadable:
            raise PermissionError(errno.EACCES, "the disk refuses the photo")
        return super().read(medium)


@dataclasses.dataclass
class _Laptop:
    """The expert's laptop, with the folder where she keeps her own photos."""

    world: MediaWorld
    store: _Store
    own_photos: Path
    computers: FakeComputers
    cloud: _Cloud = dataclasses.field(default_factory=_Cloud)
    apart: BusyApart = dataclasses.field(default_factory=BusyApart)

    def bring(self, medium: MediaId) -> None:
        """Give a photo as a reference photo, whose record Annotation writes."""
        given = self.own_photos / f"{medium}.jpg"
        given.write_bytes(photo("JPEG"))
        self.world.outbox.append(
            make_record(
                self.world.shell.clock,
                record_type=REFERENCE_PHOTO,
                version=1,
                author=EXPERT,
                key=KEY,
                body={"photo": str(uuid.uuid4()), "medium": str(medium), "file": str(given)},
            )
        )

    def start(self) -> bool:
        """Start the run, as the core does after an exchange."""
        return LocalCopy(self.world.own, self.world.ports).start(self.apart, self.cloud)

    def kept(self) -> set[MediaId]:
        """Tell which of the two photos the local store holds."""
        return {medium for medium in (LEFT, RIGHT) if self.world.ports.store.holds(medium)}

    def recorded(self) -> list[str]:
        """Give the medium of each BroughtPhoto record, in the order written."""
        written = self.world.outbox.appended
        return [str(record.body["id"]) for record in written if record.type == "BroughtPhoto"]


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[_Laptop]:
    own_photos = tmp_path / "expert"
    own_photos.mkdir()
    with MediaWorld.open(tmp_path / "laptop") as world:
        store = _Store(tmp_path / "laptop-store", stored_paths(world.own))
        computers = FakeComputers(people={KEY: EXPERT})
        world.ports = dataclasses.replace(world.ports, store=store, computers=computers)
        yield _Laptop(world, store, own_photos, computers)


def test_a_start_keeps_sends_and_records_each_photo_and_the_next_one_sends_nothing(
    laptop: _Laptop,
) -> None:
    laptop.bring(LEFT)
    laptop.bring(RIGHT)

    first = laptop.start()
    second = laptop.start()

    assert (first, second) == (True, False)
    assert laptop.recorded() == [str(LEFT), str(RIGHT)]
    assert laptop.cloud.restored == {
        (medium, SHARED): laptop.world.ports.store.read(medium) for medium in (LEFT, RIGHT)
    }


def test_before_a_sign_in_the_photo_is_kept_and_the_next_start_sends_it(laptop: _Laptop) -> None:
    laptop.bring(LEFT)
    laptop.cloud.signed_in = False
    started = laptop.start()
    before = (started, laptop.kept(), laptop.recorded())
    laptop.cloud.signed_in = True

    laptop.start()

    assert before == (False, {LEFT}, [])
    assert laptop.recorded() == [str(LEFT)]


def test_a_store_that_falls_silent_leaves_no_record_and_the_next_start_sends_the_rest(
    laptop: _Laptop,
) -> None:
    # The first photo went up whole, so only the second goes up again (QA-9).
    laptop.bring(LEFT)
    laptop.bring(RIGHT)

    def fall_silent_after_the_first() -> None:
        laptop.cloud.answers = not laptop.cloud.written

    laptop.cloud.meanwhile = fall_silent_after_the_first
    laptop.start()
    during = laptop.recorded()
    laptop.cloud.meanwhile = bool
    laptop.cloud.answers = True

    laptop.start()

    assert during == [str(LEFT)]
    assert laptop.cloud.written == [(LEFT, SHARED), (RIGHT, SHARED)]
    assert laptop.recorded() == [str(LEFT), str(RIGHT)]


@pytest.mark.parametrize(
    ("fault", "logged"),
    [
        ("unwritable", "the local store kept no brought photo: PermissionError"),
        ("unreadable", "a brought photo stays unsent: PermissionError"),
    ],
)
def test_a_photo_that_the_disk_refuses_waits_and_the_photo_after_it_goes_up(
    laptop: _Laptop, fault: str, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    # The refused photo comes first, so a run that stopped at it would send nothing.
    laptop.bring(LEFT)
    laptop.bring(RIGHT)
    setattr(laptop.store, fault, LEFT)
    laptop.start()
    during = laptop.recorded()
    setattr(laptop.store, fault, None)

    laptop.start()

    assert during == [str(RIGHT)]
    assert laptop.recorded() == [str(RIGHT), str(LEFT)]
    assert caplog.messages == [logged]


def test_a_photo_that_travels_while_pacha_closes_goes_up_again_at_the_next_start(
    laptop: _Laptop,
) -> None:
    laptop.bring(LEFT)
    laptop.cloud.meanwhile = lambda: setattr(laptop.apart, "closing", True)
    laptop.start()
    during = laptop.recorded()
    laptop.cloud.meanwhile = bool
    laptop.apart.closing = False

    laptop.start()

    assert (during, laptop.recorded()) == ([], [str(LEFT)])


def test_a_photo_that_travels_while_its_expert_loses_her_access_gets_no_record(
    laptop: _Laptop,
) -> None:
    laptop.bring(LEFT)
    laptop.cloud.meanwhile = lambda: laptop.computers.removed.add(EXPERT)

    laptop.start()

    assert laptop.recorded() == []


def test_a_start_while_an_upload_runs_keeps_the_new_photo_and_sends_nothing(
    laptop: _Laptop,
) -> None:
    laptop.bring(LEFT)
    laptop.apart.busy.add(PHOTO_WORK)

    started = laptop.start()

    assert (started, laptop.kept()) == (False, {LEFT})
    assert laptop.cloud.written == []
