"""Media notes what the Desktop shell tells of a repair and of a lost place, over its real file.

The commands of Media write their records through the service, and each test then hands one of
them again as it arrives, with the verdict of the arrival check. ``SequenceView`` and
``BackupView`` read the note, as the shell does after Media handled every later record too (UC-02
E1.2, UC-15 V6.2, D-1091). The card's first sequence holds two photos, its second a third one, and
the three come from one deployment.
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.media.notes_for_shell import BackupPlaceHandler, CardMediumHandler
from pacha.media.tables import (
    CardMediumRow,
    LostBackupPlaceRow,
    MediumInRepairRow,
    RowRecordRow,
    SequenceRow,
)
from pacha.shared_kernel.dtos import UnsavedWork
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, SequenceId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import (
    BackupView,
    DeploymentView,
    OwnerFile,
    PeopleView,
    SequenceView,
)
from tests.support.bus import arrival
from tests.support.clock import FakeClock
from tests.support.media_world import MediaWorld
from tests.support.restores import RestoreScene, restore_scene_in

_FAILING: Final = "IMG_0003.JPG"
"""The photo of the card's second sequence, which alone goes to repair."""
_WORK: Final = UnsavedWork(tracks=(), track_answers=(), chosen_value=None)


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


def _hand(scene: RestoreScene, record: Record, verdict: Verdict = Verdict.COUNTS) -> None:
    # Media's subscriber hands an arrived record to its handler inside a transaction.
    handler = CardMediumHandler if record.type == "CardMedium" else BackupPlaceHandler
    landed = arrival(record, 1, verdict)
    with scene.world.own.transaction():
        handler(scene.world.own).handle(landed.record, landed.key)


@contextmanager
def _desk_that_lacks(
    folder: Path, scene: RestoreScene, late: list[Record]
) -> Iterator[Callable[[], None]]:
    """Give a second computer every record of the scene but some, and what lands those at last.

    Each record keeps the stamp of its place in the scene, so the late ones land before the desk's
    checkpoint, and Media clears its derived rows and replays every record (D-597, D-1091).
    """
    stamped = [arrival(record, minute) for minute, record in enumerate(scene.world.outbox.appended)]
    missing = {record.identifier for record in late}
    with MediaWorld.open(folder) as desk:
        history, bus = desk.outbox.waiting.history, desk.outbox.bus
        history.land(*(each for each in stamped if each.record.identifier not in missing))
        bus.catch_up()

        def land_the_late_ones() -> None:
            history.land(*stamped)
            bus.catch_up()

        yield land_the_late_ones


def _spoil_the_failing_photo(world: MediaWorld) -> CardMediumRow:
    """Make the file of the failing photo one that does not open, and give the photo's row."""
    with world.own.bound():
        row = CardMediumRow.get(CardMediumRow.file_name == _FAILING)
    world.store.copies[PurePosixPath(row.store_path)] = b"not a photo"
    return row


def _send_to_repair(scene: RestoreScene) -> Record:
    world = scene.world
    row = _spoil_the_failing_photo(world)
    world.service.send_sequence_to_repair(
        world.shell.member, SequenceId(uuid.UUID(str(row.sequence))), _WORK
    )
    return world.outbox.appended[-1]


def _send_animal_to_repair(scene: RestoreScene) -> Record:
    world = scene.world
    medium = MediaId(uuid.UUID(str(_spoil_the_failing_photo(world).id)))
    world.service.send_track_to_repair(world.shell.member, TrackId(uuid.UUID(int=7)), medium, None)
    return world.outbox.appended[-1]


def _code(tmp_path: Path, repair: Record) -> str | None:
    view = SequenceView(OwnerFile.of(tmp_path / "media", Module.MEDIA))
    return view.code_in_repair(repair.identifier, MediaId(uuid.UUID(str(repair.body["media"]))))


@pytest.mark.parametrize(
    "send", [_send_to_repair, _send_animal_to_repair], ids=["sequence", "animal"]
)
def test_a_repair_keeps_the_code_that_its_sequence_had_when_the_record_arrived(
    tmp_path: Path, scene: RestoreScene, send: Callable[[RestoreScene], Record]
) -> None:
    repair = send(scene)
    waiting = _code(tmp_path, repair)

    _hand(scene, repair)
    noted = _code(tmp_path, repair)
    # A clock correction puts the second sequence before the first one, which changes its place on
    # the card, and the record is then handled again.
    with scene.world.own.transaction():
        SequenceRow.update(captured_at="2020-01-01T00:00:00+00:00").where(
            SequenceRow.id == str(repair.body["sequence"])
        ).execute()
    _hand(scene, repair)

    assert waiting is None
    assert noted is not None
    assert noted.endswith("-0002")
    assert _code(tmp_path, repair) == noted


def test_a_replay_names_a_repair_by_the_media_that_arrived_before_it(
    tmp_path: Path, scene: RestoreScene
) -> None:
    repair = _send_to_repair(scene)
    of_the_first_sequence = [
        record
        for record in scene.world.outbox.appended
        if record.type == "CardMedium" and record.body["sequence"] != repair.body["sequence"]
    ]

    desk = tmp_path / "desk"
    with _desk_that_lacks(desk, scene, of_the_first_sequence) as land_the_late_ones:
        alone_on_the_card = _code(desk, repair)
        land_the_late_ones()

        assert alone_on_the_card is not None
        assert alone_on_the_card.endswith("-0001")
        assert _code(desk, repair) == alone_on_the_card.replace("-0001", "-0002")


def test_a_restore_from_papelera_names_itself_and_notes_no_code(scene: RestoreScene) -> None:
    # Each code takes a read of the whole card, and a restore may bring 3,000 photos back.
    scene.set_state(_FAILING, FileState.IN_THE_RECYCLE_BIN, "borrosa")
    scene.set_state(_FAILING, FileState.AVAILABLE)
    restore = scene.world.outbox.appended[-1]

    _hand(scene, restore)

    assert "act" in restore.body
    with scene.world.own.bound():
        assert MediumInRepairRow.get_or_none() is None


def test_a_repair_that_the_arrival_check_refuses_notes_no_code(
    tmp_path: Path, scene: RestoreScene
) -> None:
    repair = _send_to_repair(scene)

    _hand(scene, repair, Verdict.NOT_COUNTED)

    assert _code(tmp_path, repair) is None


def test_a_medium_whose_import_was_cancelled_notes_no_code(
    tmp_path: Path, scene: RestoreScene
) -> None:
    repair = _send_to_repair(scene)
    medium = str(repair.body["media"])
    with scene.world.own.transaction():
        # The discarded card withdraws the recording of the file and the medium's row with it, and
        # a repair only places a medium, so it writes no row again (UC-14 E16.1, MC10).
        RowRecordRow.update(discarded=True).where(RowRecordRow.row == medium).execute()
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        CardMediumRow.delete().where(CardMediumRow.id == medium).execute()

    _hand(scene, repair)

    assert _code(tmp_path, repair) is None


def test_a_medium_that_an_import_records_notes_no_repair(scene: RestoreScene) -> None:
    imported = next(each for each in scene.world.outbox.appended if each.type == "CardMedium")

    _hand(scene, imported)

    with scene.world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        assert MediumInRepairRow.select().count() == 0


def _left(tmp_path: Path, loss: Record, place: BackupPlaceId) -> int:
    folder = tmp_path / "media"
    view = BackupView(
        OwnerFile.of(folder, Module.MEDIA),
        PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION), FakeClock()),
        DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER)),
    )
    return view.deployments_left_by(loss.identifier, place)


def _back_up(scene: RestoreScene, name: str) -> BackupPlaceId:
    backups = scene.backups
    place = backups.place(name)
    scene.world.service.back_up_media(scene.world.coordinator, backups.request(place))
    return place


def _lose(scene: RestoreScene, place: BackupPlaceId) -> Record:
    scene.world.service.record_backup_place_lost(scene.world.coordinator, place)
    return scene.world.outbox.appended[-1]


def test_a_lost_place_keeps_the_deployments_it_left_when_the_record_arrived(
    tmp_path: Path, scene: RestoreScene
) -> None:
    scene.backups.password()
    place = _back_up(scene, "Disco A")
    loss = _lose(scene, place)
    waiting = _left(tmp_path, loss, place)

    _hand(scene, loss)
    noted = _left(tmp_path, loss, place)
    # A later backup covers the deployment again, and the record is then handled again.
    _back_up(scene, "Disco B")
    _hand(scene, loss)

    assert (waiting, noted) == (0, 1)
    assert _left(tmp_path, loss, place) == 1


def test_a_lost_place_counts_a_deployment_of_two_cards_once(
    tmp_path: Path, scene: RestoreScene
) -> None:
    scene.import_second_card(scene.deployment())
    scene.backups.password()
    place = scene.backups.place("Disco A")
    scene.back_up_onto(place)
    loss = _lose(scene, place)

    _hand(scene, loss)

    # The coordinators read how many deployments lost their copy, and not how many cards.
    assert _left(tmp_path, loss, place) == 1


def test_a_lost_place_leaves_no_deployment_that_another_place_still_covers(
    tmp_path: Path, scene: RestoreScene
) -> None:
    scene.backups.password()
    place = _back_up(scene, "Disco A")
    _back_up(scene, "Disco B")
    loss = _lose(scene, place)

    _hand(scene, loss)

    assert _left(tmp_path, loss, place) == 0


def test_a_replay_counts_a_backup_that_arrived_before_the_loss(
    tmp_path: Path, scene: RestoreScene
) -> None:
    scene.backups.password()
    place = _back_up(scene, "Disco A")
    known = len(scene.world.outbox.appended)
    _back_up(scene, "Disco B")
    of_the_second_disk = scene.world.outbox.appended[known:]
    loss = _lose(scene, place)

    desk = tmp_path / "desk"
    with _desk_that_lacks(desk, scene, of_the_second_disk) as land_the_late_ones:
        without_the_second_disk = _left(desk, loss, place)
        land_the_late_ones()

        assert (without_the_second_disk, _left(desk, loss, place)) == (1, 0)


def test_only_the_loss_of_a_place_notes_deployments(tmp_path: Path, scene: RestoreScene) -> None:
    place = scene.backups.place("Disco A")
    made = scene.world.outbox.appended[-1]

    _hand(scene, made)

    with scene.world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        noted = LostBackupPlaceRow.select().count()
    assert (made.type, noted) == ("BackupPlace", 0)
    assert _left(tmp_path, made, place) == 0


def test_a_loss_that_the_arrival_check_refuses_notes_no_deployment(
    tmp_path: Path, scene: RestoreScene
) -> None:
    scene.backups.password()
    place = _back_up(scene, "Disco A")
    loss = _lose(scene, place)

    _hand(scene, loss, Verdict.NOT_COUNTED)

    assert _left(tmp_path, loss, place) == 0
