"""A coordinator acts on a photo's file while another computer works on it too (UC-10 V7, D-968).

Each computer acts through its own commands and over its own SQLite file, and the two then
exchange their records. The photo is the second of its sequence, which its import therefore
records and then places. Every photo is invented. The tests cover the following cases:

- The laptop acts on a photo that the office sent to «Papelera». Only a restore brings the photo
  back, so both computers must still show it there (GF9 in docs/design/media.md).
- The office acts on a photo while the laptop still imports its card. An act keeps no file, so a
  cancel of that import lets the next one copy the photo again, unless the office erased it (MI18
  there, UC-14 V15.2). An act places no photo either, so the laptop's grouping stands (MI19).
- The office erases a photo that the laptop imported and grouped. The erasure keeps the photo's
  record through a later cancel (UC-10 V7.2), and it makes the office no importer (UC-52 V1).
"""

import uuid
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.media.covered_media import CoveredMedia
from pacha.media.records import DISCARDED_CARD, RECORD_VERSION
from pacha.shared_kernel.dtos import MediaTimeBounds, UnsavedWork
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision, TaskState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, SequenceId, SurveyId
from pacha.shared_kernel.records import make_record
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.media_exchange import TwoComputers, change_photo
from tests.support.media_world import DEPLOYMENT, FIRST_PHOTO, MediaWorld, burst
from tests.support.restores import RestoreScene
from tests.support.store_check import card_upload

CARD: Final = "/cards/CAM03_R5"
PHOTO: Final = "IMG_0002.JPG"
_FILE: Final = f"DCIM/100MEDIA/{PHOTO}"
_TARGET: Final = DeploymentId(uuid.UUID(int=32))
_SURVEY: Final = SurveyId(uuid.UUID(int=6))
_NO_WORK: Final = UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
_FROM_THE_REST: Final = LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA


def _medium(world: MediaWorld) -> MediaId:
    return MediaId(uuid.UUID(world.media_by_name()[PHOTO].id))


def _damaged(photo: bytes) -> bytes:
    """Cut a photo in half, which keeps its date and leaves a picture that does not open."""
    return photo[: len(photo) // 2]


def _add_card(computers: TwoComputers, *, damaged: bool = False) -> None:
    """Give both computers one card of three photos, which form one sequence."""
    files = burst(FIRST_PHOTO, [10, 10])
    if damaged:
        files[_FILE] = _damaged(files[_FILE])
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


def _lose(world: MediaWorld) -> None:
    world.shell.later()
    world.service.mark_medium_lost(
        world.coordinator, _medium(world), "no other copy", _FROM_THE_REST
    )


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
        # The card still holds the damaged photo, so the import finds the damage again.
        (_lose, FileState.UNREADABLE, 4),
        # PACHA keeps the record of an erased photo, so no import copies it again (UC-10 V7.2).
        (_erase, FileState.ERASED, 3),
    ],
    ids=["bin", "bin and restore", "lost mark", "erasure"],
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
        files = burst(FIRST_PHOTO, [10, 10, 10])
        if act is _lose:
            files[_FILE] = _damaged(files[_FILE])
        computers.add_card(CARD, files)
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

        # Assert: the import copied the photo unless it was erased, and no act of hers on a whole
        # photo is undone.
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


def _discard_import(world: MediaWorld, withdrawn: list[str]) -> None:
    """Withdraw the records of the card's import, as a cancel does once they left the outbox."""
    [card] = world.cards()
    world.outbox.append(
        make_record(
            world.shell.clock,
            record_type=DISCARDED_CARD,
            version=RECORD_VERSION,
            author=world.coordinator,
            key=world.ports.key,
            body={"card": card.id, "records": [*withdrawn]},
        )
    )


def _erase_what_the_laptop_grouped(computers: TwoComputers, *, erased_first: bool) -> None:
    """Erase a photo of the laptop's grouped card at the office, while the laptop cancels it."""
    _add_card(computers)
    office, laptop = computers.office, computers.laptop
    laptop.import_card(CARD)
    computers.synchronise(laptop)
    withdrawn = [str(record.identifier) for record in laptop.outbox.appended]
    _erase(office)
    _discard_import(laptop, withdrawn)
    for sender in (office, laptop) if erased_first else (laptop, office):
        computers.synchronise(sender)


_BOTH_ORDERS: Final = pytest.mark.parametrize(
    "erased_first", [True, False], ids=["erasure first", "discarded card first"]
)


@_BOTH_ORDERS
def test_the_erasure_of_a_photo_that_the_grouping_placed_outlives_the_cancelled_import(
    tmp_path: Path, *, erased_first: bool
) -> None:
    with TwoComputers.open(tmp_path) as computers:
        _erase_what_the_laptop_grouped(computers, erased_first=erased_first)
        office, laptop = computers.office, computers.laptop
        states = [
            {name: row.file_state for name, row in world.media_by_name().items()}
            for world in (office, laptop)
        ]

        # Act: the card comes again.
        office.shell.later()
        office.import_card(CARD)
        computers.synchronise(office)

        # Assert: the import copied the two other photos, and one sequence holds all three.
        assert states == [{PHOTO: FileState.ERASED.value}] * 2
        assert len(office.store.copies) == 2
        for world in (office, laptop):
            assert world.media_by_name()[PHOTO].file_state == FileState.ERASED.value
            assert [row.sequence for row in world.card_media()] == [world.sequences()[0].id] * 3


@_BOTH_ORDERS
def test_a_photo_that_only_its_erasure_keeps_dates_no_deployment_and_still_moves(
    tmp_path: Path, *, erased_first: bool
) -> None:
    with TwoComputers.open(tmp_path) as computers:
        _erase_what_the_laptop_grouped(computers, erased_first=erased_first)
        for world in (computers.office, computers.laptop):
            bounds = world.service.get_media_time_bounds(world.coordinator, DEPLOYMENT)

            _move(world)

            assert bounds == MediaTimeBounds(
                first_medium_time=None, last_confirmed_medium_time=None, card=None
            )
            [photo] = world.card_media()
            assert photo.deployment == str(_TARGET)


@pytest.mark.parametrize("office_first", [True, False], ids=["office first", "laptop first"])
def test_an_erasure_that_missed_an_earlier_move_decides_the_photo_s_place_on_both_computers(
    tmp_path: Path, *, office_first: bool
) -> None:
    # Arrange: the laptop moved the photo, and the office erases it before it learns of the move.
    with TwoComputers.open(tmp_path) as computers:
        _add_card(computers)
        office, laptop = computers.office, computers.laptop
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        [grouped] = [row.id for row in office.sequences()]
        _move(laptop)
        office.shell.later(5)
        _erase(office)

        # Act
        for sender in (office, laptop) if office_first else (laptop, office):
            computers.synchronise(sender)

        # Assert: the erasure is the later record, so its deployment and its sequence stand, and
        # neither column keeps the move's value beside the other's (MI19, MC10).
        for world in (office, laptop):
            [photo] = [row for row in world.card_media() if row.file_name == PHOTO]
            assert (photo.deployment, photo.sequence) == (str(DEPLOYMENT), grouped)


def test_a_computer_that_erases_a_photo_imported_none_of_its_card(tmp_path: Path) -> None:
    # Arrange: the laptop imported the card's three photos.
    with TwoComputers.open(tmp_path) as computers:
        _add_card(computers)
        office, laptop = computers.office, computers.laptop
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        office.queries.surveys[_SURVEY] = {DEPLOYMENT}

        # Act: she erases every photo, and the office then says that its media went up.
        for name in office.media_by_name():
            change_photo(office, name, FileState.ERASED, "the person asked for it")
        office.outbox.append(card_upload(office, office.cards()[0].id))
        computers.synchronise(office)

        # Assert: PACHA still names the laptop as the importer (UC-52 V1), and the office's
        # word covers no medium of the laptop's (UC-10 E20.1).
        [listed] = office.service.list_imports(office.coordinator, _SURVEY)
        assert listed.computer == str(laptop.ports.key)
        elsewhere = office.service.list_files_recorded_by_other_import(office.coordinator, CARD)
        assert len(elsewhere) == 3
        media = {MediaId(uuid.UUID(row.id)) for row in office.card_media()}
        assert CoveredMedia(office.own).recorded(media) == frozenset()


def test_the_list_of_imports_reads_nothing_from_a_photo_that_only_its_erasure_keeps(
    tmp_path: Path,
) -> None:
    # Arrange: the laptop imports three photos of the card. The office later imports a fourth one,
    # which opens a sequence of its own.
    with TwoComputers.open(tmp_path) as computers:
        files = burst(FIRST_PHOTO, [10, 10, 3600])
        fourth = "IMG_0004.JPG"
        office, laptop = computers.office, computers.laptop
        for world in (office, laptop):
            world.queries.surveys[_SURVEY] = {DEPLOYMENT}
        office.source.add_card(CARD, files)
        laptop.source.add_card(CARD, dict(list(files.items())[:3]))
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        [imported] = laptop.service.list_imports(laptop.coordinator, _SURVEY)
        office.shell.later(30)
        office.import_card(CARD)
        withdrawn = [str(record.identifier) for record in office.outbox.appended]
        computers.synchronise(office)

        # Act: she erases the fourth photo on the laptop, and the office's import is cancelled.
        laptop.shell.later(60)
        change_photo(laptop, fourth, FileState.ERASED, "the person asked for it")
        _discard_import(office, withdrawn)
        for sender in (laptop, office):
            computers.synchronise(sender)

        # Assert: both computers list the laptop's import alone, with its time and its sequence.
        assert imported.computer == str(laptop.ports.key)
        for world in (office, laptop):
            assert fourth in world.media_by_name()
            assert world.service.list_imports(world.coordinator, _SURVEY) == [imported]
