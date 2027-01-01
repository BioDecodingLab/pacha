"""A card comes again with another file under a recorded name (UC-14 V1, D-584).

Each medium keeps a copy of its own in the local store and in the cloud store, because the import
gives the new file a path that no medium holds (MR9 in docs/design/media.md). rclone treats a local
folder as a remote, so the cloud store of these tests is a folder of the test. Every photo is
invented.
"""

import dataclasses
import datetime as dt
import hashlib
import os
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Final

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from pacha.media.adapters import CardFolder, LocalMediaStore, recorded_paths
from pacha.media.card_files import fingerprint_of
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.domain import Card, CardMedium
from pacha.media.local_copy import stored_paths
from pacha.media.service import MediaService
from pacha.shared_kernel.dtos import ClockJump, ControlPhotoTime, MediaTimeBounds
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.synchronisation.adapters.rclone import RcloneControl
from tests.support import media as media_support
from tests.support.media_exchange import TwoComputers, change_photo
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    UTC_MINUS_5,
    MediaWorld,
    jpeg,
)
from tests.support.store_check import rclone_control, store_folders

CARD: Final = "/cards/CAM03_R4"
PHOTO: Final = "DCIM/IMG_0042.JPG"
_AN_HOUR: Final = dt.timedelta(hours=1)


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    with rclone_control(tmp_path_factory.mktemp("rclone")) as daemon:
        yield daemon


@pytest.fixture
def world(tmp_path: Path) -> Iterator[MediaWorld]:
    with MediaWorld.open(tmp_path / "world") as opened:
        yield opened


def _photo(minute: int) -> bytes:
    """Make a photo that its camera dated some minutes after the first; each call makes another."""
    return jpeg(FIRST_PHOTO + dt.timedelta(minutes=minute))


def _medium_of(content: bytes) -> MediaId:
    return CardMedium.id_of(fingerprint_of(content))


def _path_of(world: MediaWorld, content: bytes) -> str:
    """Give the path that the record of a file's medium carries."""
    [path] = [r.store_path for r in world.card_media() if r.id == str(_medium_of(content))]
    return path


def test_a_photo_cut_short_and_the_whole_one_each_keep_their_own_copy(
    world: MediaWorld, control: RcloneControl, tmp_path: Path
) -> None:
    # Arrange: a faulty reader gives 100 bytes of the photo, and then the whole file.
    whole = _photo(0)
    cut = whole[:100]
    place = tmp_path / "CAM03_R4" / PHOTO
    place.parent.mkdir(parents=True)
    store = LocalMediaStore(tmp_path / "store", stored_paths(world.own))
    service = MediaService(
        world.own, dataclasses.replace(world.ports, source=CardFolder(), store=store)
    )
    folders = store_folders(tmp_path)
    cloud = RcloneCloudStore(
        control, {kind: str(root) for kind, root in folders.items()}, recorded_paths(world.own)
    )
    confirmation = world.confirmation(str(tmp_path / "CAM03_R4"))

    # Act: the card comes twice, and each import sends its medium's copy to the cloud store.
    for content in (cut, whole):
        place.write_bytes(content)
        # The cut photo lost its own date, so the import takes the file system's date (UC-14 E5.2).
        os.utime(place, (FIRST_PHOTO.timestamp(), FIRST_PHOTO.timestamp()))
        service.import_card(world.coordinator, confirmation)
        world.shell.later()
        medium = _medium_of(content)
        assert cloud.restore_file(medium, store.read(medium), FolderKind.SHARED_FOLDER)

    # Assert: each medium gives the bytes of its own fingerprint, on this computer and there.
    mark = hashlib.sha256(whole).hexdigest()[:8]
    for content in (cut, whole):
        medium = _medium_of(content)
        assert store.read(medium) == content
        found = cloud.hash_of(medium, FolderKind.SHARED_FOLDER)
        assert found == hashlib.sha256(content).hexdigest()
    assert _path_of(world, cut) == f"CAM03_R4/{PHOTO}"
    assert _path_of(world, whole) == f"CAM03_R4/DCIM/IMG_0042-{mark}.JPG"
    assert {row.file_name for row in world.card_media()} == {"IMG_0042.JPG"}


_CONTENTS: Final = tuple(_photo(minute) for minute in range(4))
_MARKS: Final = tuple(str(fingerprint_of(content)) for content in _CONTENTS)
_NAMES: Final = (
    "IMG_1.JPG",
    # Windows, macOS and OneDrive take this name for the first one.
    "img_1.jpg",
    "IMG_1",
    # Files that already carry the names that the import would give, as a card filled from a copy
    # of PACHA's store holds them.
    *(f"IMG_1-{mark[:8]}.JPG" for mark in _MARKS),
    *(f"IMG_1-{mark}.JPG" for mark in _MARKS),
)
_card_states = st.dictionaries(st.sampled_from(_NAMES), st.sampled_from(_CONTENTS), max_size=5)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@example(imports=[{"IMG_1.JPG": _CONTENTS[0]}, {"img_1.jpg": _CONTENTS[1]}])
@given(imports=st.lists(_card_states, min_size=1, max_size=4))
def test_no_two_media_share_a_path_whatever_files_a_card_brings_again(
    tmp_path_factory: pytest.TempPathFactory, imports: list[dict[str, bytes]]
) -> None:
    with (
        pytest.MonkeyPatch.context() as patch,
        MediaWorld.open(tmp_path_factory.mktemp("again")) as world,
    ):
        # A file without an extension takes the file system's date, here inside the deployment.
        patch.setattr(media_support, "FILE_SYSTEM_TIME", FIRST_PHOTO.replace(tzinfo=None))
        for files in imports:
            world.source.add_card(CARD, {f"DCIM/{name}": files[name] for name in files})
            world.import_card(CARD)
            world.shell.later()

        media = world.card_media()
        brought = {content for files in imports for content in files.values()}
        assert {row.id for row in media} == {str(_medium_of(content)) for content in brought}
        # A path that differs in the case of its letters alone is the same file on Windows.
        assert len({row.store_path.lower() for row in media}) == len(media)
        for content in brought:
            assert world.ports.store.read(_medium_of(content)) == content


def test_a_copy_made_again_keeps_the_path_of_its_medium_when_the_card_renames_the_file(
    world: MediaWorld,
) -> None:
    # Arrange: the copy of the second file of one name failed its check, so its medium stays
    # unverified at a path of its own (UC-14 E3.1).
    first, second = _photo(0), _photo(1)
    world.source.add_card(CARD, {PHOTO: first})
    world.import_card(CARD)
    world.source.change_file(CARD, PHOTO, second)
    world.store.spoiled.add(PHOTO)
    world.shell.later()
    world.import_card(CARD)
    kept = _path_of(world, second)
    world.store.copies.pop(PurePosixPath(kept))

    # Act: the card comes a third time, and its folder now gives the file another name.
    world.source.add_card(CARD, {"DCIM/RENAMED.JPG": second})
    world.shell.later()
    world.import_card(CARD)

    # Assert
    assert _path_of(world, second) == kept
    assert world.store.copies == {
        PurePosixPath("CAM03_R4") / PHOTO: first,
        PurePosixPath(kept): second,
    }
    states = {row.id: row.file_state for row in world.media()}
    assert states[str(_medium_of(second))] == FileState.AVAILABLE.value


def test_the_path_of_an_erased_photo_stays_taken(world: MediaWorld) -> None:
    # Arrange
    world.source.add_card(CARD, {PHOTO: _photo(0)})
    world.import_card(CARD)
    change_photo(world, "IMG_0042.JPG", FileState.ERASED, "the person asked for it")

    # Act: the card comes again with another file under the name of the erased photo.
    second = _photo(1)
    world.source.change_file(CARD, PHOTO, second)
    world.shell.later()
    world.import_card(CARD)

    # Assert: a removal of the erased photo's file must never meet the new one (MR9).
    mark = str(fingerprint_of(second))[:8]
    assert _path_of(world, second) == f"CAM03_R4/DCIM/IMG_0042-{mark}.JPG"


def test_a_copy_that_another_computer_recorded_at_another_path_leaves_the_store(
    tmp_path: Path,
) -> None:
    # Arrange: the laptop's folder of the card gives the same photo another name.
    with TwoComputers.open(tmp_path) as computers:
        office, laptop, photo = computers.office, computers.laptop, _photo(0)
        office.source.add_card(CARD, {PHOTO: photo})
        laptop.source.add_card(CARD, {"DCIM/RENAMED.JPG": photo})

        def laptop_imports(_copied: int) -> None:
            laptop.import_card(CARD)
            computers.synchronise(laptop)

        # Act: the laptop's record reaches the office while the office copies the photo.
        office.store.after_copy = laptop_imports
        office.import_card(CARD)

        # Assert: the laptop's record keeps the medium, and the office keeps no copy that no
        # medium names (UC-14 E16.1).
        assert _path_of(office, photo) == "CAM03_R4/DCIM/RENAMED.JPG"
        assert not office.store.copies


def _with_offset(shown: dt.datetime) -> dt.datetime:
    """Add the deployment's UTC offset to a time that the camera wrote without one."""
    return shown.replace(tzinfo=dt.timezone(UTC_MINUS_5))


def _twice_named_card(world: MediaWorld) -> list[bytes]:
    """Import a card of three photos whose second one then comes again as another file.

    The camera names its files MMDDNNNN, so a counter in two names of one folder would show that
    the counter wrapped (MI16).
    """
    names = [f"DCIM/1102000{number}.JPG" for number in (1, 2, 3)]
    photos = [jpeg(FIRST_PHOTO + dt.timedelta(hours=hour)) for hour in range(3)]
    again = jpeg(FIRST_PHOTO + dt.timedelta(hours=1), serial="B2")
    world.source.add_card(CARD, dict(zip(names, photos, strict=True)))
    world.import_card(CARD)
    world.source.change_file(CARD, names[1], again)
    world.shell.later()
    world.import_card(CARD)
    world.shell.later()
    assert len(world.card_media()) == 4
    return [*photos, again]


def test_the_clock_check_reads_one_time_of_two_files_of_one_name_and_offers_both(
    world: MediaWorld,
) -> None:
    # Arrange: the clock went 300 hours back before the last photo, which a wrapped counter would
    # hide. The second photo comes again as a file taken 5 seconds earlier, which is no jump.
    photos = [jpeg(FIRST_PHOTO + dt.timedelta(hours=hour)) for hour in (0, 5, -300)]
    again = jpeg(FIRST_PHOTO + dt.timedelta(hours=5, seconds=-5))
    # The camera's counter orders these names, and a plain sort would put the third one second.
    names = ["DCIM/11020001.JPG", "DCIM/11030002.JPG", "DCIM/11020003.JPG"]
    setup = tuple(ControlPhotoTime(control_photo=name, real_time=None) for name in names[1:])
    world.source.add_card(CARD, dict(zip(names, photos, strict=True)))
    world.import_card(CARD, control_photo_times=setup)
    world.source.change_file(CARD, names[1], again)
    world.shell.later()
    world.import_card(CARD, control_photo_times=setup)

    # Act
    check = world.service.get_clock_check(world.coordinator, Card.id_of(CARD))

    # Assert
    back = _with_offset(FIRST_PHOTO - dt.timedelta(hours=300))
    assert check.jumps == (
        ClockJump(first_time_after_jump=back, file_count=1, leaves_period=False),
    )
    offered = [offer.control_photo for offer in check.control_photo_offers]
    assert set(offered[:2]) == {_medium_of(photos[1]), _medium_of(again)}
    assert offered[2:] == [_medium_of(photos[2])]


def test_the_clock_check_shows_a_second_file_whose_time_leaves_the_deployment_s_period(
    world: MediaWorld,
) -> None:
    # Arrange: the card comes again with a fourth photo, and with another file under the second
    # name, which a clock that ran ahead dated weeks after the deployment's end.
    names = [f"DCIM/IMG_004{number}.JPG" for number in range(1, 5)]
    photos = [jpeg(FIRST_PHOTO + number * _AN_HOUR) for number in range(4)]
    world.source.add_card(CARD, dict(zip(names[:3], photos[:3], strict=True)))
    world.import_card(CARD)
    late = FIRST_PHOTO + dt.timedelta(days=21)
    photos[1] = jpeg(late)
    world.source.add_card(CARD, dict(zip(names, photos, strict=True)))
    world.shell.later()
    world.import_card(CARD)

    # Act
    check = world.service.get_clock_check(world.coordinator, Card.id_of(CARD))

    # Assert: the photo leaves the period, and the two photos after it step back to the right time.
    assert check.jumps == (
        ClockJump(first_time_after_jump=_with_offset(late), file_count=1, leaves_period=True),
        ClockJump(
            first_time_after_jump=_with_offset(FIRST_PHOTO + 2 * _AN_HOUR),
            file_count=2,
            leaves_period=False,
        ),
    )


def test_a_clock_correction_finds_both_files_of_one_name_by_that_name(world: MediaWorld) -> None:
    # Arrange: the camera ran an hour fast, and the control photo came twice under its name.
    contents = _twice_named_card(world)
    before = {row.id: row for row in world.card_media()}
    hour = dt.timedelta(hours=1)
    shown = FIRST_PHOTO + hour  # What the camera wrote on the second photo.
    named = ControlPhotoTime(control_photo="DCIM/11020002.JPG", real_time=shown - hour)

    # Act: she names the control photo by its file, as the card folder names it.
    world.service.correct_clock(world.coordinator, Card.id_of(CARD), [named])

    # Assert
    after = {row.id: row for row in world.card_media()}
    twins = [str(_medium_of(contents[1])), str(_medium_of(contents[3]))]
    for medium in twins:
        shift = dt.datetime.fromisoformat(after[medium].timestamp) - dt.datetime.fromisoformat(
            before[medium].camera_timestamp
        )
        assert shift == -hour
        assert after[medium].marked_camera_setup


_THREE_NAMES: Final = ("DCIM/IMG_0041.JPG", PHOTO, "DCIM/IMG_0043.JPG")


def _card_with_a_cut_photo_that_comes_again_whole(world: MediaWorld) -> tuple[bytes, bytes]:
    """Import three photos taken an hour apart, the second one cut short, and then whole (#1066).

    Returns:
        The cut photo, whose medium takes the file system's date, and the whole one.
    """
    photos = [jpeg(FIRST_PHOTO + number * _AN_HOUR) for number in range(3)]
    whole = photos[1]
    cut = whole[:100]
    for content in (cut, whole):
        photos[1] = content
        world.source.add_card(CARD, dict(zip(_THREE_NAMES, photos, strict=True)))
        world.import_card(CARD)
        world.shell.later()
    return cut, whole


def test_the_clock_check_reads_no_jump_from_a_cut_photo_once_the_whole_one_came(
    world: MediaWorld,
) -> None:
    _card_with_a_cut_photo_that_comes_again_whole(world)

    check = world.service.get_clock_check(world.coordinator, Card.id_of(CARD))

    assert not check.jumps


@pytest.mark.parametrize("named", [(0, 2), (1,)], ids=["the photos around it", "its own name"])
def test_a_clock_correction_moves_the_whole_photo_and_leaves_the_cut_one(
    world: MediaWorld, named: tuple[int, ...]
) -> None:
    # Arrange: the camera ran an hour fast.
    contents = _card_with_a_cut_photo_that_comes_again_whole(world)
    cut, whole = (str(_medium_of(content)) for content in contents)
    before = {row.id: row for row in world.card_media()}
    controls = [
        ControlPhotoTime(
            control_photo=_THREE_NAMES[number],
            real_time=FIRST_PHOTO + (number - 1) * _AN_HOUR,
        )
        for number in named
    ]

    # Act
    world.service.correct_clock(world.coordinator, Card.id_of(CARD), controls)

    # Assert: no reading confirms the file system's date of the cut photo (MC6), although her pick
    # of its name marks it as a camera setup file too.
    after = {row.id: row for row in world.card_media()}
    assert dt.datetime.fromisoformat(after[whole].timestamp) == _with_offset(FIRST_PHOTO)
    assert after[whole].time_confirmed
    assert after[cut].timestamp == before[cut].timestamp
    assert after[cut].time_unrecoverable
    assert not after[cut].time_confirmed
    assert after[cut].marked_camera_setup is (1 in named)
    moved = 0 if named == (1,) else 1
    assert world.service.get_media_time_bounds(world.coordinator, DEPLOYMENT) == MediaTimeBounds(
        first_medium_time=_with_offset(FIRST_PHOTO - moved * _AN_HOUR),
        last_confirmed_medium_time=_with_offset(FIRST_PHOTO + (2 - moved) * _AN_HOUR),
        card="CAM03_R4",
    )


def test_a_reading_of_the_cut_photo_moves_no_other_file_of_its_name(world: MediaWorld) -> None:
    # Arrange
    cut, whole = _card_with_a_cut_photo_that_comes_again_whole(world)
    before = {row.id: row.timestamp for row in world.card_media()}

    # Act: she gives the cut photo a real time, months after the date that the file system gave it.
    named = ControlPhotoTime(control_photo=_medium_of(cut), real_time=FIRST_PHOTO)
    world.service.correct_clock(world.coordinator, Card.id_of(CARD), [named])

    # Assert: that date tells nothing of the clock, so the whole photo keeps its time (MC6).
    after = {row.id: row.timestamp for row in world.card_media()}
    assert str(_medium_of(whole)) in after
    assert after == before


def _correct_a_clock_that_fell_back_after_a_name_came_twice(world: MediaWorld) -> None:
    """Import photos of seconds 0, 10, 12 and 20, whose clock fell an hour back before the last.

    The second photo comes again as a file taken 5 seconds later, after the third one. The
    coordinator then gives the real times of the first and the fourth photo.
    """
    first, second, third, fourth, again = (
        FIRST_PHOTO + dt.timedelta(seconds=number) for number in (0, 10, 12, 20, 15)
    )
    names = (*_THREE_NAMES, "DCIM/IMG_0044.JPG")
    photos = [jpeg(shown) for shown in (first, second, third, fourth - _AN_HOUR)]
    world.source.add_card(CARD, dict(zip(names, photos, strict=True)))
    world.import_card(CARD)
    world.source.change_file(CARD, PHOTO, jpeg(again))
    world.shell.later()
    world.import_card(CARD)
    world.shell.later()
    readings = [
        ControlPhotoTime(control_photo=names[0], real_time=first),
        ControlPhotoTime(control_photo=names[3], real_time=fourth),
    ]
    world.service.correct_clock(world.coordinator, Card.id_of(CARD), readings)


def test_a_clock_correction_plans_with_the_earliest_time_of_each_name(world: MediaWorld) -> None:
    _correct_a_clock_that_fell_back_after_a_name_came_twice(world)

    # The later time of the second name would show a second step back, so nobody could tell where
    # the clock fell, and three media would stay «hora no recuperable» for good (MC6, MI40).
    media = world.card_media()
    assert all(row.time_confirmed for row in media)
    times = {dt.datetime.fromisoformat(row.timestamp) for row in media}
    assert times == {
        _with_offset(FIRST_PHOTO + dt.timedelta(seconds=number)) for number in (0, 10, 12, 15, 20)
    }


def test_the_clock_check_reads_the_camera_s_times_after_a_correction_too(
    world: MediaWorld,
) -> None:
    _correct_a_clock_that_fell_back_after_a_name_came_twice(world)

    check = world.service.get_clock_check(world.coordinator, Card.id_of(CARD))

    fell = _with_offset(FIRST_PHOTO + dt.timedelta(seconds=20) - _AN_HOUR)
    assert check.jumps == (
        ClockJump(first_time_after_jump=fell, file_count=1, leaves_period=False),
    )
