"""A lost medium and a new keeper of a backup, with Media's real file (UC-14 E13; UC-36 V9).

The card's first sequence holds IMG_0001 and IMG_0002, two seconds apart, and its second holds
IMG_0003 alone, a minute later (D-260).
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.media import records
from pacha.media.records import RowHandler
from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, PersonId
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in

ANNOTATE = LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA
WITHDRAW = LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


def _lose(scene: RestoreScene, name: str, decision: LostMediumSequenceDecision) -> None:
    scene.world.service.mark_medium_lost(
        scene.world.coordinator, scene.medium(name), "tarjeta formateada", decision
    )


def test_a_lost_photo_leaves_its_sequence_incomplete_for_the_remaining_photo(
    scene: RestoreScene,
) -> None:
    scene.set_state("IMG_0002.JPG", FileState.UNREADABLE, "no se abre")

    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    row = scene.row("IMG_0002.JPG")
    sequence = scene.sequence_of("IMG_0002.JPG")
    assert (row.file_state, row.file_state_reason) == (FileState.LOST.value, "tarjeta formateada")
    assert row.fingerprint
    assert sequence.incomplete
    assert not sequence.withdrawn


def _move_to_the_recycle_bin(scene: RestoreScene) -> None:
    scene.set_state(GPS_PHOTO, FileState.IN_THE_RECYCLE_BIN, "borrosa")


def _write_its_sequence_again(scene: RestoreScene) -> None:
    scene.append("Sequence", records.sequence_body(scene.sequence_of(GPS_PHOTO), {}))


@pytest.mark.parametrize(
    "later_record",
    [_move_to_the_recycle_bin, _write_its_sequence_again],
    ids=["medium_record", "sequence_record"],
)
def test_a_lost_photo_leaves_another_sequence_complete_at_that_sequence_next_record(
    scene: RestoreScene, later_record: Callable[[RestoreScene], None]
) -> None:
    scene.set_state("IMG_0002.JPG", FileState.UNREADABLE, "no se abre")
    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    later_record(scene)

    # The record names the sequence of GPS_PHOTO, so its flag is derived again after the loss;
    # only a lost medium of that same sequence may make it incomplete (RS8; D-302).
    assert not scene.sequence_of(GPS_PHOTO).incomplete
    assert scene.sequence_of("IMG_0002.JPG").incomplete


def test_a_sequence_record_written_before_the_loss_keeps_the_sequence_incomplete(
    scene: RestoreScene,
) -> None:
    stale = records.sequence_body(scene.sequence_of("IMG_0002.JPG"), {})
    scene.set_state("IMG_0002.JPG", FileState.UNREADABLE)
    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    scene.append("Sequence", stale)

    # The stale record says complete, yet a medium of the sequence stays lost, so the flag is
    # derived again after the record (RS8).
    assert stale["incomplete"] == 0
    assert scene.sequence_of("IMG_0002.JPG").incomplete


def test_withdrawing_the_sequence_ends_its_incomplete_mark(scene: RestoreScene) -> None:
    scene.set_state("IMG_0002.JPG", FileState.UNVERIFIED)

    _lose(scene, "IMG_0002.JPG", WITHDRAW)

    sequence = scene.sequence_of("IMG_0002.JPG")
    assert sequence.withdrawn
    assert not sequence.incomplete


@pytest.mark.parametrize("decision", list(LostMediumSequenceDecision))
def test_the_last_medium_lost_withdraws_its_sequence_whatever_the_decision(
    scene: RestoreScene, decision: LostMediumSequenceDecision
) -> None:
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE)

    _lose(scene, GPS_PHOTO, decision)

    assert scene.sequence_of(GPS_PHOTO).withdrawn


def test_a_sequence_withdrawn_when_its_second_medium_is_lost_too(scene: RestoreScene) -> None:
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        scene.set_state(name, FileState.UNREADABLE)
    _lose(scene, "IMG_0001.JPG", ANNOTATE)
    first = scene.sequence_of("IMG_0001.JPG")

    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    assert not first.withdrawn
    assert scene.sequence_of("IMG_0002.JPG").withdrawn


def test_a_sequence_already_withdrawn_takes_no_second_record(scene: RestoreScene) -> None:
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        scene.set_state(name, FileState.UNREADABLE)
    _lose(scene, "IMG_0001.JPG", WITHDRAW)
    before = len(scene.world.outbox.appended)

    _lose(scene, "IMG_0002.JPG", WITHDRAW)

    made = scene.world.outbox.appended[before:]
    assert [record.type for record in made] == ["CardMedium"]
    assert scene.sequence_of("IMG_0002.JPG").withdrawn


@pytest.mark.parametrize(
    "state",
    [FileState.AVAILABLE, FileState.LOST, FileState.RETAINED],
)
def test_a_file_that_is_neither_damaged_nor_gone_cannot_be_marked_lost(
    scene: RestoreScene, state: FileState
) -> None:
    if state is not FileState.AVAILABLE:
        scene.set_state("IMG_0001.JPG", state)
    before = scene.snapshot()

    with pytest.raises(ValueError, match="neither damaged nor gone"):
        _lose(scene, "IMG_0001.JPG", ANNOTATE)

    assert scene.snapshot() == before


def test_a_damaged_file_with_a_verified_copy_is_restored_rather_than_lost(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE)

    with pytest.raises(ValueError, match="which a restore brings back"):
        _lose(scene, "IMG_0001.JPG", ANNOTATE)


def test_a_damaged_backup_on_a_place_in_use_no_longer_saves_the_file(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.damage_copy("IMG_0001.JPG")
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE)

    _lose(scene, "IMG_0001.JPG", ANNOTATE)

    # The place is not lost, yet its copy failed its check again and counts no more, so no
    # restore can bring the file back (UC-14 E13; MB14).
    assert scene.row("IMG_0001.JPG").file_state == FileState.LOST.value


def test_a_copy_on_a_lost_place_no_longer_saves_the_file(scene: RestoreScene) -> None:
    place = scene.back_up()
    scene.world.service.record_backup_place_lost(scene.world.coordinator, place)
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE)

    _lose(scene, "IMG_0001.JPG", ANNOTATE)

    assert scene.row("IMG_0001.JPG").file_state == FileState.LOST.value


def test_a_medium_not_recorded_cannot_be_marked_lost(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError, match="no medium"):
        scene.world.service.mark_medium_lost(
            scene.world.coordinator,
            MediaId(uuid.UUID(int=7)),
            "tarjeta formateada",
            ANNOTATE,
        )


def test_handing_the_records_again_gives_the_same_rows(scene: RestoreScene) -> None:
    scene.set_state("IMG_0002.JPG", FileState.UNREADABLE)
    _lose(scene, "IMG_0002.JPG", WITHDRAW)
    before = scene.world.snapshot(with_list=False)
    handler = RowHandler(scene.world.own)

    with scene.world.own.transaction():
        for record in scene.world.outbox.appended[-2:]:
            handler.handle(record, None)

    assert [r.type for r in scene.world.outbox.appended[-2:]] == ["CardMedium", "Sequence"]
    assert scene.world.snapshot(with_list=False) == before


def test_a_new_keeper_replaces_the_one_who_left(scene: RestoreScene) -> None:
    place = scene.backups.place()
    keeper = PersonId(uuid.UUID(int=99))

    scene.world.service.record_backup_keeper(scene.world.coordinator, place, keeper)

    with scene.world.own.bound():
        row = BackupPlaceRow.get(BackupPlaceRow.id == str(place))
    record = scene.world.outbox.appended[-1]
    assert row.keeper == str(keeper)
    assert not row.lost
    assert record.body["act"] == "record_backup_keeper"


def test_a_keeper_of_a_place_not_recorded_is_refused(scene: RestoreScene) -> None:
    before = scene.snapshot()

    with pytest.raises(UnknownIdentifierError, match="not recorded"):
        scene.world.service.record_backup_keeper(
            scene.world.coordinator,
            BackupPlaceId(uuid.UUID(int=5)),
            PersonId(uuid.UUID(int=99)),
        )

    assert scene.snapshot() == before


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.ERASED])
def test_a_sequence_answered_without_a_gone_photo_is_incomplete_and_the_photo_keeps_its_state(
    scene: RestoreScene, state: FileState
) -> None:
    scene.set_state("IMG_0002.JPG", state, "muestra una cara")
    assert not scene.sequence_of("IMG_0002.JPG").incomplete

    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    row = scene.row("IMG_0002.JPG")
    made = scene.world.outbox.appended[-1]
    assert (row.file_state, row.file_state_reason) == (state.value, "muestra una cara")
    assert (made.type, made.body["act"]) == ("CardMedium", "mark_medium_lost")
    assert scene.sequence_of("IMG_0002.JPG").incomplete


def test_a_photo_back_from_papelera_completes_the_sequence_that_was_answered_without_it(
    scene: RestoreScene,
) -> None:
    scene.set_state("IMG_0002.JPG", FileState.IN_THE_RECYCLE_BIN, "muestra una cara")
    _lose(scene, "IMG_0002.JPG", ANNOTATE)
    scene.world.shell.later()

    scene.set_state("IMG_0002.JPG", FileState.AVAILABLE)

    assert not scene.sequence_of("IMG_0002.JPG").incomplete


def test_a_sequence_withdrawn_for_a_gone_photo_records_nothing_of_the_photo(
    scene: RestoreScene,
) -> None:
    scene.set_state("IMG_0002.JPG", FileState.IN_THE_RECYCLE_BIN, "muestra una cara")
    before = len(scene.world.outbox.appended)

    _lose(scene, "IMG_0002.JPG", WITHDRAW)

    assert [made.type for made in scene.world.outbox.appended[before:]] == ["Sequence"]
    assert scene.sequence_of("IMG_0002.JPG").withdrawn
    assert scene.row("IMG_0002.JPG").file_state == FileState.IN_THE_RECYCLE_BIN.value


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.ERASED])
def test_a_coordinator_decides_on_a_gone_photo_that_a_verified_backup_holds(
    scene: RestoreScene, state: FileState
) -> None:
    # Every card is backed up, so the usual photo in «Papelera» has a copy (UC-16 E10.2).
    scene.back_up()
    scene.set_state("IMG_0002.JPG", state, "muestra una cara")

    _lose(scene, "IMG_0002.JPG", ANNOTATE)

    assert scene.sequence_of("IMG_0002.JPG").incomplete


def test_a_sequence_answered_without_its_one_gone_photo_stays_in_annotation(
    scene: RestoreScene,
) -> None:
    # The sequence holds this photo alone, and only a lost medium withdraws it by itself (Q4).
    scene.set_state(GPS_PHOTO, FileState.IN_THE_RECYCLE_BIN, "muestra una cara")

    _lose(scene, GPS_PHOTO, ANNOTATE)

    sequence = scene.sequence_of(GPS_PHOTO)
    assert (sequence.withdrawn, sequence.incomplete) == (False, True)
