"""The restore, lost-medium and person queries of Media over its real SQLite file (UC-14 to 36).

Each test imports an invented card, backs it up and changes its media through records, as another
command or computer would, so the rows follow from the records and the queries read them back.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import peewee
import pytest

from pacha.media.tables import (
    BackupPasswordRow,
    BackupPlaceRow,
    RestoredFileRow,
    RestoreFailureRow,
)
from pacha.shared_kernel.dtos import NewBackupPlace, RestoreRequest
from pacha.shared_kernel.enumerations import (
    BackupPlaceKind,
    ErasedMark,
    FileState,
    FolderKind,
    LostMediumSequenceDecision,
    Role,
    SequenceMark,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, PersonId
from tests.contract_bindings.media.backups import NAME, PASSWORD
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import MediaWorld, burst, jpeg, local
from tests.support.restores import (
    GPS_PHOTO,
    SECOND_DEPLOYMENT,
    SECOND_PHOTOS,
    RestoreScene,
    restore_scene_in,
)
from tests.support.store_check import card_upload, record_card_uploads

_BIN_PHOTO = "IMG_0001.JPG"
_ERASED_PHOTO = "IMG_0002.JPG"
_PHOTOS = (_BIN_PHOTO, _ERASED_PHOTO, GPS_PHOTO)
_CARD = "CAM03_R4"
_OTHER_PERSON = PersonId(uuid.UUID(int=77))


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


def _second_disk(
    scene: RestoreScene, name: str = "Disco B", keeper: PersonId | None = None
) -> BackupPlaceId:
    world = scene.world
    new_place = NewBackupPlace(
        name=name,
        kind=BackupPlaceKind.DISK,
        location=f"/backups/{name}",
        keeper=keeper or world.coordinator,
    )
    world.service.create_backup_place(world.coordinator, new_place)
    with world.own.bound():
        return BackupPlaceId(uuid.UUID(BackupPlaceRow.get(BackupPlaceRow.name == name).id))


_LATER_DISKS = ("Disco E", "Disco D", "Disco C", "Disco B")
"""Names that sort after «Disco A», in the reverse order, for the tests of an order by name."""


def _back_up_onto_later_disks(scene: RestoreScene) -> None:
    """Back the card up onto four more disks, each created before the one that sorts before it.

    A place's identifier is random, so a test that checks an order by name uses enough places for
    an order by identifier to differ from it, whatever the identifiers are.
    """
    for name in _LATER_DISKS:
        scene.back_up_onto(_second_disk(scene, name))


def test_a_plan_shows_each_deployment_with_its_files_the_free_room_and_the_password_day(
    scene: RestoreScene,
) -> None:
    scene.import_second_card()
    scene.back_up()
    scene.set_state(_ERASED_PHOTO, FileState.ERASED)
    world = scene.world

    plan = world.service.get_restore_plan(world.coordinator, scene.request(whole=True, named=False))

    assert [(p.code, p.file_count) for p in plan.deployments] == [("CAM03", 2), ("CAM04", 2)]
    assert plan.free_space == world.cloud.free
    assert plan.password_given_on == world.shell.clock.now().date()
    assert (plan.record_files.file_count, plan.record_files.total_size) == (0, 0)


def test_a_plan_shows_the_day_the_password_was_given_and_not_the_day_it_is_read(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    given_on = world.shell.clock.now().date()
    world.shell.later(minutes=3 * 24 * 60)

    plan = world.service.get_restore_plan(world.coordinator, scene.request())

    assert plan.password_given_on == given_on
    assert world.shell.clock.now().date() != given_on


def test_a_plan_for_one_deployment_leaves_the_other_out(scene: RestoreScene) -> None:
    scene.import_second_card()
    scene.back_up()
    world = scene.world

    plan = world.service.get_restore_plan(world.coordinator, scene.request())

    assert [p.code for p in plan.deployments] == ["CAM03"]


def test_a_plan_names_a_deployment_even_when_the_place_holds_none_of_its_photos(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    other = _second_disk(scene)

    plan = world.service.get_restore_plan(
        world.coordinator, RestoreRequest(backup=other, deployment=scene.deployment())
    )

    assert [(p.code, p.file_count) for p in plan.deployments] == [("CAM03", 0)]


def test_a_plan_names_a_deployment_that_has_no_medium_with_no_file(scene: RestoreScene) -> None:
    scene.back_up()
    scene.know_second_deployment()
    world = scene.world

    plan = world.service.get_restore_plan(
        world.coordinator, RestoreRequest(backup=scene.place, deployment=SECOND_DEPLOYMENT)
    )

    # RQ1: the contract's «wanted» holds the named deployment, though Media holds none of its media.
    assert [(p.code, p.file_count, p.total_size) for p in plan.deployments] == [("CAM04", 0, 0)]


def test_a_plan_without_the_cloud_store_refuses_and_changes_nothing(scene: RestoreScene) -> None:
    scene.back_up()
    world = scene.world
    world.cloud.answers = False
    before = scene.snapshot()

    with pytest.raises(ConnectionError):
        world.service.get_restore_plan(world.coordinator, scene.request())

    assert scene.snapshot() == before


def test_a_plan_of_a_place_that_no_record_made_is_an_unknown_identifier(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    request = RestoreRequest(backup=BackupPlaceId(uuid.UUID(int=5)), deployment=None)

    with pytest.raises(UnknownIdentifierError):
        world.service.get_restore_plan(world.coordinator, request)


def test_a_plan_needs_a_backup_password_to_name_its_day(scene: RestoreScene) -> None:
    world = scene.world

    with pytest.raises(UnknownIdentifierError):
        world.service.get_restore_plan(world.coordinator, scene.request(named=False))


def test_the_right_password_opens_the_coordinators_part_and_a_wrong_one_does_not(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    given_on = world.shell.clock.now().date()
    world.shell.later(minutes=3 * 24 * 60)

    right = world.service.get_restore_password_check(world.coordinator, scene.request(), PASSWORD)
    wrong = world.service.get_restore_password_check(
        world.coordinator, scene.request(), "another invented phrase"
    )

    assert right.opens_coordinators_part
    assert not wrong.opens_coordinators_part
    assert right.password_given_on == wrong.password_given_on == given_on


def test_a_password_check_reads_the_first_place_by_name_when_the_request_names_none(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world

    check = world.service.get_restore_password_check(
        world.coordinator, scene.request(named=False), PASSWORD
    )

    assert check.opens_coordinators_part


def test_a_password_check_opens_nothing_where_no_place_holds_a_copy(scene: RestoreScene) -> None:
    world = scene.world
    scene.backups.password()

    check = world.service.get_restore_password_check(
        world.coordinator, scene.request(named=False), PASSWORD
    )

    assert not check.opens_coordinators_part


def test_a_password_check_refuses_a_place_whose_disk_is_unplugged(scene: RestoreScene) -> None:
    place = scene.back_up()
    world = scene.world
    world.destination.unplugged.add(place)

    with pytest.raises(ConnectionError):
        world.service.get_restore_password_check(
            world.coordinator, scene.request(), "another invented phrase"
        )


def test_a_restore_result_lists_what_returned_what_was_skipped_and_what_failed(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state(_BIN_PHOTO, FileState.IN_THE_RECYCLE_BIN, "importada por error")
    scene.set_state(_ERASED_PHOTO, FileState.ERASED, "solicitud de la persona fotografiada")
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)

    result = world.service.get_restore_result(world.coordinator, scene.request())

    assert [(r.file_name, r.folder, r.in_recycle_bin) for r in result.restored] == [
        (_BIN_PHOTO, FolderKind.SHARED_FOLDER.value, True),
        (GPS_PHOTO, FolderKind.COORDINATORS_FOLDER.value, False),
    ]
    assert [(s.file_name, s.erased_mark) for s in result.skipped_erased] == [
        (_ERASED_PHOTO, ErasedMark.ERASED_WITH_DELETE_FILE)
    ]
    assert not result.failed
    assert result.coordinators_part_restored
    assert result.estimated_time is None


def test_an_erased_photo_that_only_another_disk_holds_is_not_skipped_by_the_disk_the_request_names(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.import_second_card()
    scene.back_up_onto(_second_disk(scene))
    scene.set_state(_ERASED_PHOTO, FileState.ERASED, "solicitud de la persona fotografiada")
    scene.set_state(SECOND_PHOTOS[0], FileState.ERASED, "solicitud de la persona fotografiada")
    world = scene.world

    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # RQ5: the first disk holds the first card's photo and never saw the second card's photo.
    assert [s.file_name for s in result.skipped_erased] == [_ERASED_PHOTO]


def test_a_restore_without_the_password_leaves_the_original_with_gps_damaged(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), None)

    result = world.service.get_restore_result(world.coordinator, scene.request())

    assert [f.file_name for f in result.failed] == [GPS_PHOTO]
    assert not result.coordinators_part_restored


def test_a_restore_result_names_the_card_of_a_damaged_photo_that_no_place_holds(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.damage_copy(_BIN_PHOTO)
    scene.set_state(_BIN_PHOTO, FileState.UNREADABLE, "no se abre")
    world = scene.world

    result = world.service.get_restore_result(world.coordinator, scene.request())

    assert [(f.file_name, f.card) for f in result.failed] == [(_BIN_PHOTO, _CARD)]


def test_a_restore_result_of_a_deployment_leaves_out_the_photos_of_another(
    scene: RestoreScene,
) -> None:
    scene.import_second_card()
    scene.back_up()
    scene.set_state(SECOND_PHOTOS[0], FileState.IN_THE_RECYCLE_BIN, "importada por error")
    world = scene.world
    second_request = RestoreRequest(backup=None, deployment=SECOND_DEPLOYMENT)
    world.service.restore_from_backup(world.coordinator, second_request, PASSWORD)

    first = world.service.get_restore_result(world.coordinator, scene.request())
    second = world.service.get_restore_result(world.coordinator, second_request)

    assert not first.restored
    assert [(r.file_name, r.in_recycle_bin) for r in second.restored] == [
        (SECOND_PHOTOS[0], True),
        (SECOND_PHOTOS[1], False),
    ]


def test_a_run_for_one_deployment_does_not_answer_the_request_for_everything_from_its_disk(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    assert world.service.get_restore_result(world.coordinator, scene.request()).restored

    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # UC-15 V5.1 asks for every deployment, which a run of one deployment never served.
    assert not result.restored


def test_a_run_from_a_named_disk_does_not_answer_the_request_that_names_no_disk(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    assert world.service.get_restore_result(world.coordinator, scene.request()).restored

    result = world.service.get_restore_result(world.coordinator, scene.request(named=False))

    # UC-14 V5.1 names only the deployment, so a run that named its disk (UC-15 V5.1) is no answer.
    assert not result.restored


def test_a_whole_restore_of_healthy_photos_into_an_empty_cloud_store_lists_every_file(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    kept = {name: scene.row(name).file_state_since for name in _PHOTOS}

    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # UC-15 V5.4 shows each file restored and verified, though a healthy photo takes no new state.
    assert [(r.file_name, r.folder, r.in_recycle_bin) for r in result.restored] == [
        (_BIN_PHOTO, FolderKind.SHARED_FOLDER.value, False),
        (_ERASED_PHOTO, FolderKind.SHARED_FOLDER.value, False),
        (GPS_PHOTO, FolderKind.COORDINATORS_FOLDER.value, False),
    ]
    assert result.coordinators_part_restored
    assert not result.failed
    assert {name: scene.row(name).file_state_since for name in _PHOTOS} == kept


def test_a_restore_without_the_password_returns_healthy_originals_as_members_copies(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world

    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), None)
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # UC-15 E6.3, E6.4: no photo is lost, and nothing of the coordinators' part comes back.
    assert [(r.file_name, r.folder) for r in result.restored] == [
        (_BIN_PHOTO, FolderKind.SHARED_FOLDER.value),
        (_ERASED_PHOTO, FolderKind.SHARED_FOLDER.value),
        (GPS_PHOTO, FolderKind.SHARED_FOLDER.value),
    ]
    assert not result.coordinators_part_restored
    assert FolderKind.COORDINATORS_FOLDER not in {folder for _, folder in world.cloud.restored}


def test_a_run_that_writes_only_the_members_copy_of_a_photo_with_gps_notes_the_shared_folder(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    # The cloud store lost the members' copy and kept the original, so the run writes the copy.
    del world.cloud.restored[scene.medium(GPS_PHOTO), FolderKind.SHARED_FOLDER]

    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request())

    # UC-14 V5.2 sends the members' copy to the shared folder, and RQ4 keeps the folder of the file.
    assert [(r.file_name, r.folder) for r in result.restored] == [
        (GPS_PHOTO, FolderKind.SHARED_FOLDER.value)
    ]


def test_a_damaged_photo_with_gps_that_the_cloud_store_holds_whole_shows_its_original_folder(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")

    world.service.restore_from_backup(world.coordinator, scene.request(), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request())

    # The run wrote no file, since both of its files lay in the cloud store, and the original is
    # the file whose record makes the photo available again (Q1 of restore_from_backup).
    assert [(r.file_name, r.folder) for r in result.restored] == [
        (GPS_PHOTO, FolderKind.COORDINATORS_FOLDER.value)
    ]


def test_a_password_that_opens_nothing_leaves_the_part_out_of_the_run(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    # A computer that lost the organisation's password has only the phrase typed to try.
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(BackupPasswordRow).execute()

    world.service.restore_from_backup(
        world.coordinator, scene.request(whole=True), "an invented wrong phrase"
    )
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    assert not result.coordinators_part_restored
    assert [r.file_name for r in result.restored] == [_BIN_PHOTO, _ERASED_PHOTO]
    # The original with GPS stayed locked, so the run failed it (UC-15 E6.1; B1 of the contract).
    assert [(f.file_name, f.card) for f in result.failed] == [(GPS_PHOTO, _CARD)]
    assert (scene.medium(GPS_PHOTO), FolderKind.COORDINATORS_FOLDER) not in world.cloud.restored


def test_a_restore_that_fails_the_check_of_a_healthy_photo_lists_it_as_failed_and_not_restored(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    assert scene.place is not None
    # The disk's copy is spoiled with no new check, so the photo still reads as available.
    world.destination.copies[scene.place][scene.medium(_BIN_PHOTO)] = b"damaged on disk"
    kept = scene.row(_BIN_PHOTO).file_state

    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # UC-15 V5.4 and B1: the file fails its fingerprint (D-584) and no row of the photo shows it.
    assert scene.row(_BIN_PHOTO).file_state == kept == FileState.AVAILABLE.value
    assert [(f.file_name, f.card) for f in result.failed] == [(_BIN_PHOTO, _CARD)]
    assert [r.file_name for r in result.restored] == [_ERASED_PHOTO, GPS_PHOTO]
    assert result.coordinators_part_restored


def test_a_retry_that_restores_the_failed_photo_takes_it_out_of_the_failures(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world
    assert scene.place is not None
    medium = scene.medium(_BIN_PHOTO)
    good = world.destination.copies[scene.place][medium]
    world.destination.copies[scene.place][medium] = b"damaged on disk"
    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), PASSWORD)
    world.destination.copies[scene.place][medium] = good

    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # UC-15 E3.2: the retry restores what the first run failed, and its account replaces the first,
    # so no note of the first run stays in Media's file.
    assert not result.failed
    assert [r.file_name for r in result.restored] == [_BIN_PHOTO]
    with world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        assert RestoreFailureRow.select().count() == 0
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        assert RestoredFileRow.select().count() == 1


def test_a_request_that_no_run_served_lists_nothing_though_the_disk_holds_its_photos(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state(_BIN_PHOTO, FileState.IN_THE_RECYCLE_BIN, "importada por error")
    world = scene.world
    assert scene.place is not None
    world.destination.unplugged.add(scene.place)

    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # B2 of the contract: a backup out of reach adds nothing to the result (UC-14 E15).
    assert not result.restored
    assert not result.coordinators_part_restored


def test_a_restore_from_a_disk_out_of_reach_restores_nothing_and_fails_each_file_it_cannot_read(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state(_BIN_PHOTO, FileState.UNREADABLE, "no se abre")
    world = scene.world
    assert scene.place is not None
    world.destination.unplugged.add(scene.place)

    world.service.restore_from_backup(world.coordinator, scene.request(whole=True), PASSWORD)
    result = world.service.get_restore_result(world.coordinator, scene.request(whole=True))

    # B2: nothing returns from a disk out of reach. The run could read none of its three files,
    # so it fails them all, as the list of background work says (UC-14 E15, UC-15 V5.4).
    assert not result.restored
    assert [f.file_name for f in result.failed] == list(_PHOTOS)
    assert not result.coordinators_part_restored


def test_a_refused_restore_leaves_the_account_of_the_earlier_run(scene: RestoreScene) -> None:
    scene.back_up()
    world = scene.world
    request = scene.request(whole=True)
    world.service.restore_from_backup(world.coordinator, request, PASSWORD)
    earlier = world.service.get_restore_result(world.coordinator, request)
    world.cloud.answers = False

    with pytest.raises(ConnectionError):
        world.service.restore_from_backup(world.coordinator, request, PASSWORD)

    assert world.service.get_restore_result(world.coordinator, request) == earlier


def test_a_medium_with_a_copy_that_counts_has_a_verified_copy(scene: RestoreScene) -> None:
    scene.back_up()
    world = scene.world

    status = world.service.get_verified_copy_status(world.coordinator, scene.medium(GPS_PHOTO))

    assert status.available


def test_a_medium_whose_only_place_is_lost_has_no_verified_copy(scene: RestoreScene) -> None:
    place = scene.back_up()
    world = scene.world
    world.service.record_backup_place_lost(world.coordinator, place)

    status = world.service.get_verified_copy_status(world.coordinator, scene.medium(GPS_PHOTO))

    assert not status.available


def test_a_medium_that_no_run_copied_has_no_verified_copy(scene: RestoreScene) -> None:
    world = scene.world

    status = world.service.get_verified_copy_status(world.coordinator, scene.medium(GPS_PHOTO))

    assert not status.available


def test_an_erased_medium_has_no_verified_copy_whatever_the_place_holds(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    scene.set_state(_ERASED_PHOTO, FileState.ERASED)
    world = scene.world

    status = world.service.get_verified_copy_status(world.coordinator, scene.medium(_ERASED_PHOTO))

    assert not status.available


def test_a_verified_copy_status_of_an_unknown_medium_is_an_unknown_identifier(
    scene: RestoreScene,
) -> None:
    world = scene.world

    with pytest.raises(UnknownIdentifierError):
        world.service.get_verified_copy_status(world.coordinator, MediaId(uuid.UUID(int=9)))


def _lose(scene: RestoreScene, photo: str, decision: LostMediumSequenceDecision) -> MediaId:
    scene.set_state(photo, FileState.UNREADABLE, "no se abre")
    medium = scene.medium(photo)
    scene.world.service.mark_medium_lost(
        scene.world.coordinator, medium, "tarjeta formateada", decision
    )
    return medium


def test_a_lost_medium_keeps_its_record_and_leaves_its_sequence_incomplete(
    scene: RestoreScene,
) -> None:
    medium = _lose(scene, _BIN_PHOTO, LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA)
    world = scene.world

    view = world.service.get_lost_medium(world.coordinator, medium)

    assert (view.lost, view.lost_reason, view.record_kept) == (True, "tarjeta formateada", True)
    assert view.sequence_mark is SequenceMark.INCOMPLETE


def test_a_lost_medium_whose_sequence_the_coordinator_withdrew_shows_it_withdrawn(
    scene: RestoreScene,
) -> None:
    medium = _lose(scene, _BIN_PHOTO, LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION)
    world = scene.world

    view = world.service.get_lost_medium(world.coordinator, medium)

    assert view.sequence_mark is SequenceMark.WITHDRAWN


def test_a_medium_that_is_not_lost_says_so(scene: RestoreScene) -> None:
    world = scene.world

    view = world.service.get_lost_medium(world.coordinator, scene.medium(GPS_PHOTO))

    assert not view.lost
    assert view.lost_reason is None


def test_a_lost_medium_query_of_an_unknown_medium_is_an_unknown_identifier(
    scene: RestoreScene,
) -> None:
    world = scene.world

    with pytest.raises(UnknownIdentifierError):
        world.service.get_lost_medium(world.coordinator, MediaId(uuid.UUID(int=9)))


def test_the_place_of_a_verified_copy_is_reachable_while_its_disk_is_connected(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world

    status = world.service.get_backup_place_status(world.coordinator, scene.deployment())

    assert (status.place, status.reachable) == (NAME, True)


def test_the_place_of_a_verified_copy_is_not_reachable_while_its_disk_is_unplugged(
    scene: RestoreScene,
) -> None:
    place = scene.back_up()
    world = scene.world
    world.destination.unplugged.add(place)

    status = world.service.get_backup_place_status(world.coordinator, scene.deployment())

    assert (status.place, status.reachable) == (NAME, False)


def test_a_connected_place_is_named_before_an_unplugged_one_that_comes_first_by_name(
    scene: RestoreScene,
) -> None:
    first = scene.back_up()
    second = _second_disk(scene)
    scene.back_up_onto(second)
    world = scene.world
    world.destination.unplugged.add(first)

    status = world.service.get_backup_place_status(world.coordinator, scene.deployment())

    assert (status.place, status.reachable) == ("Disco B", True)


def test_among_connected_places_the_one_first_by_name_is_the_place_that_is_named(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    _back_up_onto_later_disks(scene)
    world = scene.world

    status = world.service.get_backup_place_status(world.coordinator, scene.deployment())

    assert (status.place, status.reachable) == (NAME, True)


def test_a_deployment_that_no_place_holds_has_no_place_to_name(scene: RestoreScene) -> None:
    world = scene.world

    with pytest.raises(UnknownIdentifierError):
        world.service.get_backup_place_status(world.coordinator, scene.deployment())


def test_a_place_recorded_lost_is_no_place_that_holds_a_verified_copy(scene: RestoreScene) -> None:
    place = scene.back_up()
    world = scene.world
    world.service.record_backup_place_lost(world.coordinator, place)

    with pytest.raises(UnknownIdentifierError):
        world.service.get_backup_place_status(world.coordinator, scene.deployment())


def test_the_backups_a_person_keeps_show_their_place_their_deployments_and_their_date(
    scene: RestoreScene,
) -> None:
    scene.import_second_card()
    place = scene.back_up()
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)

    kept = world.service.list_backups_kept(world.coordinator, world.coordinator)

    assert [(k.backup, k.place, k.holds) for k in kept] == [(place, NAME, "CAM03, CAM04")]
    assert kept[0].backed_up_on == world.shell.clock.now().date()


def test_the_backups_a_person_keeps_come_in_the_order_of_their_places_names(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    _back_up_onto_later_disks(scene)
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)

    kept = world.service.list_backups_kept(world.coordinator, world.coordinator)

    assert [k.place for k in kept] == [NAME, *sorted(_LATER_DISKS)]


def test_a_deployment_whose_copies_no_longer_count_leaves_what_a_place_holds(
    scene: RestoreScene,
) -> None:
    scene.import_second_card()
    scene.back_up()
    scene.damage_copy(*SECOND_PHOTOS)
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)

    kept = world.service.list_backups_kept(world.coordinator, world.coordinator)

    # D-584: a copy that failed its new check is no copy, though its place still holds the file.
    assert [k.holds for k in kept] == ["CAM03"]


def test_a_deployment_whose_only_media_on_a_place_are_erased_leaves_what_the_place_holds(
    scene: RestoreScene,
) -> None:
    scene.import_second_card()
    scene.back_up()
    for photo in SECOND_PHOTOS:
        scene.set_state(photo, FileState.ERASED)
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)

    kept = world.service.list_backups_kept(world.coordinator, world.coordinator)

    # D-956: an erased file never returns, so the place holds nothing of it that counts.
    assert [k.holds for k in kept] == ["CAM03"]


def test_a_place_that_another_person_keeps_is_not_listed_for_this_one(scene: RestoreScene) -> None:
    scene.back_up()
    other = _second_disk(scene, keeper=_OTHER_PERSON)
    scene.back_up_onto(other)
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)
    world.people.give(_OTHER_PERSON, Role.COORDINATOR)

    mine = world.service.list_backups_kept(world.coordinator, world.coordinator)
    theirs = world.service.list_backups_kept(world.coordinator, _OTHER_PERSON)

    assert [k.place for k in mine] == [NAME]
    assert [k.place for k in theirs] == ["Disco B"]


def test_a_place_that_no_backup_reached_is_no_backup_to_list(scene: RestoreScene) -> None:
    _second_disk(scene)
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)

    assert not world.service.list_backups_kept(world.coordinator, world.coordinator)


def test_a_place_recorded_lost_holds_nothing_but_stays_in_the_list_with_its_date(
    scene: RestoreScene,
) -> None:
    place = scene.back_up()
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)
    world.service.record_backup_place_lost(world.coordinator, place)

    kept = world.service.list_backups_kept(world.coordinator, world.coordinator)

    assert [(k.place, k.holds) for k in kept] == [(NAME, "")]


def test_the_backups_of_a_person_whom_the_organisation_does_not_hold_are_refused(
    scene: RestoreScene,
) -> None:
    scene.back_up()
    world = scene.world

    with pytest.raises(UnknownIdentifierError):
        world.service.list_backups_kept(world.coordinator, _OTHER_PERSON)


def test_the_media_a_person_has_not_sent_are_counted_for_each_card(scene: RestoreScene) -> None:
    scene.import_second_card()
    world = scene.world

    unsent = world.service.list_unsent_media(world.coordinator, world.coordinator)

    assert [(u.card, u.media_count) for u in unsent] == [("CAM03_R4", 3), ("CAM04_R1", 2)]


def test_the_media_that_another_person_imported_are_not_listed_for_this_one(
    scene: RestoreScene,
) -> None:
    world = scene.world

    assert not world.service.list_unsent_media(world.coordinator, _OTHER_PERSON)


def test_a_lost_or_erased_medium_is_no_unsent_medium(scene: RestoreScene) -> None:
    scene.set_state(_ERASED_PHOTO, FileState.ERASED)
    _lose(scene, GPS_PHOTO, LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION)
    world = scene.world

    unsent = world.service.list_unsent_media(world.coordinator, world.coordinator)

    assert [(u.card, u.media_count) for u in unsent] == [("CAM03_R4", 1)]


def test_a_card_whose_upload_was_recorded_is_not_listed(scene: RestoreScene) -> None:
    world = scene.world
    record_card_uploads(world)
    scene.import_second_card()

    unsent = world.service.list_unsent_media(world.coordinator, world.coordinator)

    assert [(u.card, u.media_count) for u in unsent] == [("CAM04_R1", 2)]


def test_a_file_that_the_upload_leaves_behind_stays_listed_after_its_card_upload(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        photos = burst(local(2025, 11, 2, 6, 0), [4, 4])
        cut = "DCIM/100MEDIA/IMG_0002.JPG"
        photos[cut] = photos[cut][: len(photos[cut]) // 2]
        world.source.add_card("/cards/CAM07_R2", photos)
        world.import_card("/cards/CAM07_R2")
        record_card_uploads(world)

        unsent = world.service.list_unsent_media(world.coordinator, world.coordinator)

        assert [(u.card, u.media_count) for u in unsent] == [("CAM07_R2", 1)]


def test_media_that_the_same_computer_imports_later_wait_for_its_next_card_upload(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        photos = burst(local(2025, 11, 2, 6, 0), [4, 4])
        world.source.add_card("/cards/CAM07_R2", photos)
        world.import_card("/cards/CAM07_R2")
        record_card_uploads(world)
        world.shell.later()
        photos["DCIM/100MEDIA/IMG_0099.JPG"] = jpeg(local(2025, 11, 2, 7, 0))
        world.source.add_card("/cards/CAM07_R2", photos)
        world.import_card("/cards/CAM07_R2")
        me = world.coordinator

        waiting = world.service.list_unsent_media(me, me)
        record_card_uploads(world)

        assert [(u.card, u.media_count) for u in waiting] == [("CAM07_R2", 1)]
        assert not world.service.list_unsent_media(me, me)


def test_a_coordinators_computer_lists_another_persons_card_until_its_upload_record_arrives(
    tmp_path: Path,
) -> None:
    with TwoComputers.open(tmp_path) as computers:
        office, laptop = computers.office, computers.laptop
        # The laptop signs as another person, whose card the office then asks about.
        laptop.coordinator = _OTHER_PERSON
        laptop.source.add_card("/cards/CAM07_R2", burst(local(2025, 11, 2, 6, 0), [4, 4]))
        laptop.import_card("/cards/CAM07_R2")
        computers.synchronise(laptop)

        listed = office.service.list_unsent_media(office.coordinator, _OTHER_PERSON)
        laptop.outbox.append(card_upload(laptop, laptop.cards()[0].id))
        computers.synchronise(laptop)

        assert [(u.card, u.media_count) for u in listed] == [("CAM07_R2", 3)]
        assert not office.service.list_unsent_media(office.coordinator, _OTHER_PERSON)


def test_the_queries_change_no_record_and_no_row(scene: RestoreScene) -> None:
    scene.back_up()
    world = scene.world
    world.people.give(world.coordinator, Role.COORDINATOR)
    before = scene.snapshot()

    world.service.get_restore_plan(world.coordinator, scene.request())
    world.service.get_restore_result(world.coordinator, scene.request())
    world.service.list_backups_kept(world.coordinator, world.coordinator)
    world.service.list_unsent_media(world.coordinator, world.coordinator)
    world.service.get_backup_place_status(world.coordinator, scene.deployment())

    assert scene.snapshot() == before
