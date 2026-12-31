"""A coordinator acts on a photo's file while another computer works on it too (UC-10 V7, D-968).

Each computer acts through its own commands and over its own SQLite file, and the two then
exchange their records. The photo is the second of its sequence, which its import therefore
records and then places. Every photo is invented. The tests cover the following cases:

- The laptop acts on a photo that the office sent to «Papelera». Only a restore brings the photo
  back, so both computers must still show it there (GF9 in docs/design/media.md).
- The office acts on a photo while the laptop still imports its card. An act keeps no file, so a
  cancel of that import lets the next one copy the photo again, unless the office erased it (MI18
  there, UC-14 V15.2). An act places no photo either, so the laptop's grouping stands (MI19).
"""

import uuid
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.shared_kernel.dtos import UnsavedWork
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision, TaskState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, SequenceId
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.media_exchange import TwoComputers, change_photo
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst
from tests.support.restores import RestoreScene

CARD: Final = "/cards/CAM03_R5"
PHOTO: Final = "IMG_0002.JPG"
_FILE: Final = f"DCIM/100MEDIA/{PHOTO}"
_TARGET: Final = DeploymentId(uuid.UUID(int=32))
_NO_WORK: Final = UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
_FROM_THE_REST: Final = LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA


def _medium(world: MediaWorld) -> MediaId:
    return MediaId(uuid.UUID(world.media_by_name()[PHOTO].id))


def _add_card(computers: TwoComputers, *, damaged: bool = False) -> None:
    """Give both computers one card of three photos, which form one sequence."""
    files = burst(FIRST_PHOTO, [10, 10])
    if damaged:
        files[_FILE] = files[_FILE][: len(files[_FILE]) // 2]
    computers.add_card(CARD, files)


def _bin(world: MediaWorld) -> None:
    change_photo(world, PHOTO, FileState.IN_THE_RECYCLE_BIN, "shows a face")


def _bin_and_restore(world: MediaWorld) -> None:
    _bin(world)
    change_photo(world, PHOTO, FileState.AVAILABLE)


def _erase(world: MediaWorld) -> None:
    change_photo(world, PHOTO, FileState.ERASED, "the person asked for it")


def _bin_at_the_office(computers: TwoComputers) -> None:
    """Send the photo to «Papelera» at the office, once the office knows what the laptop knows."""
    computers.synchronise(computers.laptop)
    _bin(computers.office)
    # Each act of the laptop comes later, so the order of time alone would let it win.
    computers.laptop.shell.later(5)


def _move(laptop: MediaWorld) -> None:
    laptop.shell.later()
    laptop.service.move_media(laptop.coordinator, {_medium(laptop)}, _TARGET)


def _import_a_damaged_photo(computers: TwoComputers) -> None:
    _add_card(computers, damaged=True)
    computers.office.import_card(CARD)
    _bin_at_the_office(computers)
    computers.laptop.import_card(CARD)


def _mark_it_lost(computers: TwoComputers) -> None:
    _add_card(computers, damaged=True)
    laptop = computers.laptop
    laptop.import_card(CARD)
    _bin_at_the_office(computers)
    laptop.service.mark_medium_lost(
        laptop.coordinator, _medium(laptop), "no other copy", _FROM_THE_REST
    )


def _restore_it_from_the_backup(computers: TwoComputers) -> None:
    _add_card(computers)
    laptop = computers.laptop
    laptop.import_card(CARD)
    scene = RestoreScene(BackupScene(laptop))
    scene.back_up()
    laptop.shell.later()
    scene.set_state(PHOTO, FileState.UNREADABLE, "it does not open")
    _bin_at_the_office(computers)
    laptop.service.restore_from_backup(laptop.coordinator, scene.request(), PASSWORD)


def _copy_it_again(computers: TwoComputers) -> None:
    _add_card(computers)
    laptop = computers.laptop
    laptop.store.spoiled.add(_FILE)
    laptop.import_card(CARD)
    laptop.store.spoiled.clear()
    _bin_at_the_office(computers)
    laptop.import_card(CARD)


def _copy_it_again_and_move_it(computers: TwoComputers) -> None:
    _copy_it_again(computers)
    _move(computers.laptop)


def _send_it_to_repair_and_move_it(computers: TwoComputers) -> None:
    _add_card(computers)
    laptop = computers.laptop
    laptop.import_card(CARD)
    _bin_at_the_office(computers)
    [row] = [row for row in laptop.card_media() if row.file_name == PHOTO]
    laptop.store.copies[PurePosixPath(row.store_path)] = b"not a photo"
    laptop.service.send_sequence_to_repair(
        laptop.shell.member, SequenceId(uuid.UUID(row.sequence)), _NO_WORK
    )
    _move(laptop)


@pytest.mark.parametrize("office_first", [True, False], ids=["office first", "laptop first"])
@pytest.mark.parametrize(
    ("act", "laptop_shows"),
    [
        (_import_a_damaged_photo, FileState.UNREADABLE),
        (_mark_it_lost, FileState.LOST),
        (_restore_it_from_the_backup, FileState.AVAILABLE),
        (_copy_it_again, FileState.AVAILABLE),
        (_copy_it_again_and_move_it, FileState.AVAILABLE),
        (_send_it_to_repair_and_move_it, FileState.UNREADABLE),
    ],
    ids=[
        "second import of a damaged photo",
        "lost mark",
        "restore from the backup",
        "second copy",
        "second copy and move",
        "repair and move",
    ],
)
def test_no_act_of_a_computer_that_missed_the_act_takes_a_photo_out_of_papelera(
    tmp_path: Path,
    act: Callable[[TwoComputers], None],
    laptop_shows: FileState,
    *,
    office_first: bool,
) -> None:
    with TwoComputers.open(tmp_path) as computers:
        office, laptop = computers.office, computers.laptop
        act(computers)
        before = laptop.media_by_name()[PHOTO].file_state

        for sender in (office, laptop) if office_first else (laptop, office):
            computers.synchronise(sender)

        assert before == laptop_shows.value
        for world in (office, laptop):
            photo = world.media_by_name()[PHOTO]
            assert photo.file_state == FileState.IN_THE_RECYCLE_BIN.value
            assert photo.file_state_reason == "shows a face"
            # Of these acts only a lost mark decides on the sequence (Q5 of mark_medium_lost).
            incomplete = any(row.incomplete for row in world.sequences())
            assert incomplete is (act is _mark_it_lost)


@pytest.mark.parametrize("act_first", [True, False], ids=["act first", "discarded card first"])
@pytest.mark.parametrize(
    ("act", "state", "copied"),
    [
        (_bin, FileState.IN_THE_RECYCLE_BIN, 4),
        (_bin_and_restore, FileState.AVAILABLE, 4),
        # PACHA keeps the record of an erased photo, so no import copies it again (UC-10 V7.2).
        (_erase, FileState.ERASED, 3),
    ],
    ids=["bin", "bin and restore", "erasure"],
)
def test_the_next_import_copies_a_photo_that_an_act_met_during_a_cancelled_import(
    tmp_path: Path,
    act: Callable[[MediaWorld], None],
    state: FileState,
    copied: int,
    *,
    act_first: bool,
) -> None:
    # Arrange: the laptop shares the card and two of its four photos while it copies the third.
    # The office acts on the second photo, and the coordinator cancels the laptop's import.
    with TwoComputers.open(tmp_path) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, [10, 10, 10]))
        office, laptop = computers.office, computers.laptop

        def office_acts() -> None:
            computers.synchronise(laptop)
            act(office)
            if act_first:
                computers.synchronise(office)

        computers.after_appends(laptop, 3, office_acts)
        laptop.cancel_import_at(3)
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        computers.synchronise(office)
        assert [task.state for task in laptop.tasks()] == [TaskState.CANCELLED]

        # Act: the office imports the card whose import the laptop cancelled (UC-14 E16).
        office.shell.later()
        office.import_card(CARD)
        computers.synchronise(office)

        # Assert: the import copied the photo unless it was erased, and her last act still shows.
        assert len(office.store.copies) == copied
        for world in (office, laptop):
            photos = world.media_by_name()
            assert len(photos) == 4
            assert photos[PHOTO].file_state == state.value


@pytest.mark.parametrize("office_first", [True, False], ids=["office first", "laptop first"])
@pytest.mark.parametrize("act", [_bin, _bin_and_restore], ids=["bin", "bin and restore"])
def test_an_act_of_a_computer_that_lacks_the_grouping_places_no_photo(
    tmp_path: Path, act: Callable[[MediaWorld], None], *, office_first: bool
) -> None:
    # Arrange: the office holds two of the three photos, and the laptop has grouped them all.
    with TwoComputers.open(tmp_path) as computers:
        _add_card(computers)
        office, laptop = computers.office, computers.laptop
        computers.after_appends(laptop, 3, lambda: computers.synchronise(laptop))
        laptop.import_card(CARD)
        [grouped] = [row.id for row in laptop.sequences()]
        assert not office.sequences()

        # Act: her act comes after the grouping, and names the sequence that the photo would open.
        act(office)
        for sender in (office, laptop) if office_first else (laptop, office):
            computers.synchronise(sender)

        # Assert: every photo stays where the grouping placed it, on both computers (MI19).
        for world in (office, laptop):
            assert [row.sequence for row in world.card_media()] == [grouped] * 3
