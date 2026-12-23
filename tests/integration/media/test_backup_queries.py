"""The backup screens' queries over Media's real SQLite file (UC-15).

Most tests import one invented card of three photos through the service, so the rows follow from
the records. The season test arranges its rows itself: 16,412 photos of 47.6 GB, as UC-15 V2
states, cloned from the imported rows, which also checks that no query binds one value per file.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.media.domain import ProtectedPassword
from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.dtos import BackupRequest, NewBackupPlace
from pacha.shared_kernel.enumerations import (
    BackupMode,
    BackupPlaceKind,
    BackupPlaceProblemReason,
    DestinationProblemKind,
    PasswordReason,
    TaskState,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    CardId,
    DeploymentId,
    MediaId,
    MessageId,
)
from tests.contract_bindings.media.backups import LOCATION, PASSWORD, BackupScene, scene_in
from tests.support.backup_queries import arrange_season
from tests.support.media_world import burst, local

PHOTOS: Final = 16_412
SIZE: Final = 2_900_317
"""The size of each arranged photo, so 16,412 photos make 47.6 GB, as UC-15 V2 states."""
SECOND_CARD: Final = "/cards/CAM03_R5"


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[BackupScene]:
    with scene_in(tmp_path) as made:
        made.import_card()
        yield made


def _cloud(scene: BackupScene) -> BackupPlaceId:
    world = scene.world
    new_place = NewBackupPlace(
        name="OneDrive de la coordinación",
        kind=BackupPlaceKind.CLOUD_ACCOUNT,
        location="coordination-onedrive:pacha",
        keeper=world.coordinator,
    )
    world.service.create_backup_place(world.coordinator, new_place)
    with world.own.bound():
        row = BackupPlaceRow.get(BackupPlaceRow.name == new_place.name)
    return BackupPlaceId(uuid.UUID(row.id))


def _deployment(scene: BackupScene) -> DeploymentId:
    return DeploymentId(uuid.UUID(scene.world.card_media()[0].deployment))


def _every_card(scene: BackupScene, place: BackupPlaceId) -> BackupRequest:
    return scene.request(place, cards=frozenset(), every_card_not_backed_up=True)


def _older_run(scene: BackupScene, place: BackupPlaceId) -> DeploymentId:
    """Back up an older deployment of 5 photos on the place, then let an hour pass."""
    older = arrange_season(scene.world, place, photos=5, size=SIZE, label="ST01_R1")
    request = scene.request(place, cards=frozenset(), deployments=frozenset({older}))
    scene.world.service.back_up_media(scene.world.coordinator, request)
    scene.world.shell.clock.advance(dt.timedelta(hours=1))
    return older


def _second_card(scene: BackupScene) -> tuple[CardId, CardId]:
    """Import a second card, which sorts after the first, and give both cards in that order."""
    scene.world.source.add_card(SECOND_CARD, burst(local(2025, 10, 9, 8, 0), [2, 2]))
    scene.world.import_card(SECOND_CARD)
    # An older run's card, ST01_R1, sorts after both CAM03 cards.
    first, second = sorted(scene.world.cards(), key=lambda row: str(row.label))[:2]
    return CardId(uuid.UUID(first.id)), CardId(uuid.UUID(second.id))


def _files_of(scene: BackupScene, card: CardId) -> int:
    return sum(row.card == str(card) for row in scene.world.card_media())


def _cancel_after(scene: BackupScene, media: int, patch: pytest.MonkeyPatch) -> None:
    """Cancel the running backup once the place has checked a number of media (UC-15 E3)."""
    world = scene.world
    check = world.destination.copy_and_check
    seen: set[MediaId] = set()

    def check_then_cancel(
        at: BackupPlaceId, medium: MediaId, content: bytes, locked: ProtectedPassword | None
    ) -> bool:
        passed = check(at, medium, content, locked)
        # A photo with GPS leaves two files, so the count goes by medium and cancels once.
        new = medium not in seen
        seen.add(medium)
        if new and len(seen) == media:
            (task,) = [t.task for t in world.tasks() if t.state is TaskState.RUNNING]
            world.shell.service.cancel_task(world.coordinator, task)
        return passed

    patch.setattr(world.destination, "copy_and_check", check_then_cancel)


def test_the_first_backup_asks_for_a_first_password_and_a_later_one_for_a_new_one(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    before = world.service.get_backup_password_reason(world.coordinator)
    scene.password()
    world.service.back_up_media(world.coordinator, scene.request(place))

    after = world.service.get_backup_password_reason(world.coordinator)

    assert before is PasswordReason.FIRST_BACKUP_OF_ORGANISATION
    assert after is PasswordReason.COORDINATOR_ROLE_REMOVED


def test_two_entries_that_differ_keep_no_password(scene: BackupScene) -> None:
    world = scene.world
    before = len(world.outbox.appended)

    world.service.set_backup_password(world.coordinator, PASSWORD, PASSWORD + "x")

    status = world.service.get_backup_password_status(world.coordinator)
    assert (status.accepted, status.given_on) == (False, None)
    assert len(world.outbox.appended) == before


def test_checking_again_counts_each_held_copy_and_bringing_up_to_date_counts_none(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    world.service.back_up_media(world.coordinator, scene.request(place))

    again = world.service.get_backup_plan(
        world.coordinator, scene.request(place, verify_again=True)
    )
    lacks = world.service.get_backup_plan(
        world.coordinator, scene.request(place, only_what_the_place_lacks=True)
    )

    sizes = sum(int(row.size_bytes) for row in world.media())
    assert (again.mode, again.deployments[0].file_count) == (BackupMode.VERIFY_AGAIN, 3)
    assert again.deployments[0].total_size == sizes
    assert (lacks.mode, lacks.deployments[0].file_count) == (BackupMode.BRING_PLACE_UP_TO_DATE, 0)


def test_an_unplugged_place_shows_no_room_and_a_full_one_lacks_room(scene: BackupScene) -> None:
    world = scene.world
    place = scene.place()
    world.destination.unplugged.add(place)
    plan = world.service.get_backup_plan(world.coordinator, scene.request(place))
    world.destination.unplugged.clear()
    world.destination.free[place] = 10

    problem = world.service.get_destination_problem(world.coordinator, scene.request(place))

    assert (plan.place.connected, plan.place.free_space) == (False, None)
    assert problem.problem is DestinationProblemKind.LACKS_ROOM
    assert problem.free == 10
    # The photo with GPS leaves its original and its members' copy, so it counts twice (MB13).
    gps = world.media_by_name()["IMG_0003.JPG"]
    assert problem.needed == sum(int(row.size_bytes) for row in world.media()) + int(gps.size_bytes)


def test_a_place_that_no_record_made_is_refused(scene: BackupScene) -> None:
    world = scene.world
    unknown = scene.request(BackupPlaceId(uuid.UUID(int=99)))

    with pytest.raises(UnknownIdentifierError, match="no record made the backup place"):
        world.service.get_backup_plan(world.coordinator, unknown)


def test_only_a_recorded_place_is_accepted_as_a_location(scene: BackupScene) -> None:
    world = scene.world
    scene.place()

    answers = [
        world.service.get_backup_place_problem(world.coordinator, LOCATION),
        world.service.get_backup_place_problem(world.coordinator, "own-onedrive:respaldos"),
    ]

    assert answers == [None, BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE]


def test_a_cloud_store_that_does_not_answer_reads_as_no_connection(scene: BackupScene) -> None:
    world = scene.world
    world.cloud.answers = False

    connected = world.service.get_cloud_connection(world.coordinator)

    assert not connected


def test_a_lost_place_stops_counting_in_the_status_and_leaves_files_without_copy(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    world.service.back_up_media(world.coordinator, scene.request(place))
    held = world.service.get_backup_status(world.coordinator, _deployment(scene))

    world.service.record_backup_place_lost(world.coordinator, place)

    status = world.service.get_backup_status(world.coordinator, _deployment(scene))
    files = world.service.list_files_without_verified_copy(world.coordinator, _deployment(scene))
    assert [copy.files_verified for copy in held.copies] == [3]
    assert status.copies == ()
    assert sorted(file.file_name for file in files) == [
        "IMG_0001.JPG",
        "IMG_0002.JPG",
        "IMG_0003.JPG",
    ]


def test_a_run_for_every_card_not_backed_up_shows_the_deployments_it_backed_up(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    request = scene.request(place, cards=frozenset(), every_card_not_backed_up=True)
    world.service.back_up_media(world.coordinator, request)

    result = world.service.get_backup_result(world.coordinator, request)

    assert [row.files_verified for row in result.deployments] == [3]
    assert result.cards_that_may_be_erased == {scene.card()}
    assert result.place_left_not_yet_cleaned_list


def test_progress_of_every_card_not_backed_up_keeps_the_cards_its_run_backed_up(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    request = _every_card(scene, place)
    world.service.back_up_media(world.coordinator, request)

    progress = world.service.get_backup_progress(world.coordinator, request)

    assert (progress.files_verified, progress.files_missing) == (3, 0)
    assert progress.cards_that_may_be_erased == {scene.card()}


def test_a_failed_file_keeps_its_card_out_while_the_card_that_finished_still_counts(
    scene: BackupScene,
) -> None:
    world = scene.world
    first, second = _second_card(scene)
    place = scene.place()
    scene.password()
    failed = next(row for row in world.card_media() if row.card == str(second))
    world.destination.failing.add(MediaId(uuid.UUID(failed.id)))
    request = _every_card(scene, place)
    world.service.back_up_media(world.coordinator, request)

    progress = world.service.get_backup_progress(world.coordinator, request)
    failed_files = world.service.list_failed_files(world.coordinator, request)

    assert progress.files_verified == _files_of(scene, first) + _files_of(scene, second) - 1
    assert progress.files_missing == 1
    assert progress.cards_that_may_be_erased == {first}
    assert [item.file_name for item in failed_files] == [failed.file_name]


def test_after_a_stop_the_cards_verified_before_it_still_count(
    scene: BackupScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    older = _older_run(scene, place)
    first, second = _second_card(scene)
    request = _every_card(scene, place)
    with monkeypatch.context() as patch:
        _cancel_after(scene, _files_of(scene, first), patch)
        world.service.back_up_media(world.coordinator, request)

    progress = world.service.get_backup_progress(world.coordinator, request)
    result = world.service.get_backup_result(world.coordinator, request)

    # The stopped run recorded no run, so the run that the older backup recorded bounds it.
    assert (progress.files_verified, progress.files_missing) == (
        _files_of(scene, first),
        _files_of(scene, second),
    )
    assert progress.cards_that_may_be_erased == {first}
    assert older not in {row.deployment for row in result.deployments}
    assert result.cards_that_may_be_erased == {first}


def test_a_later_run_on_another_place_leaves_this_places_run_whole(scene: BackupScene) -> None:
    world = scene.world
    disk = scene.place()
    scene.password()
    request = _every_card(scene, disk)
    world.service.back_up_media(world.coordinator, request)
    world.shell.clock.advance(dt.timedelta(hours=1))
    cloud = _cloud(scene)
    world.service.back_up_media(world.coordinator, scene.request(cloud))

    progress = world.service.get_backup_progress(world.coordinator, request)

    assert (progress.files_verified, progress.files_missing) == (3, 0)
    assert progress.cards_that_may_be_erased == {scene.card()}


def test_a_card_backed_up_only_on_another_place_stays_out_of_this_places_run(
    scene: BackupScene,
) -> None:
    world = scene.world
    first, second = _second_card(scene)
    disk = scene.place()
    scene.password()
    cloud = _cloud(scene)
    world.service.back_up_media(world.coordinator, scene.request(cloud, cards=frozenset({first})))
    world.shell.clock.advance(dt.timedelta(hours=1))
    request = _every_card(scene, disk)
    world.service.back_up_media(world.coordinator, request)

    progress = world.service.get_backup_progress(world.coordinator, request)

    # MB18 adds only the cards that this place's latest run copied, so the cloud's card stays out.
    assert (progress.files_verified, progress.files_missing) == (_files_of(scene, second), 0)
    assert progress.cards_that_may_be_erased == {second}


def test_the_result_of_every_card_shows_only_the_deployments_of_its_own_run(
    scene: BackupScene,
) -> None:
    world = scene.world
    place = scene.place()
    scene.password()
    _older_run(scene, place)
    request = _every_card(scene, place)
    world.service.back_up_media(world.coordinator, request)

    result = world.service.get_backup_result(world.coordinator, request)

    assert [row.deployment for row in result.deployments] == [_deployment(scene)]
    assert result.cards_that_may_be_erased == {scene.card()}


def test_a_season_verified_on_one_disk_is_offered_whole_for_a_second_place(
    scene: BackupScene,
) -> None:
    world = scene.world
    disk = scene.place()
    deployment = arrange_season(world, disk, photos=PHOTOS, size=SIZE, label="ST03_R1")
    request = scene.request(disk, cards=frozenset(), deployments=frozenset({deployment}))
    cloud = _cloud(scene)

    on_disk = world.service.get_backup_plan(world.coordinator, request)
    on_cloud = world.service.get_backup_plan(
        world.coordinator, request.model_copy(update={"backup_place": cloud})
    )
    status = world.service.get_backup_status(world.coordinator, deployment)

    assert on_disk.deployments[0].file_count == 0
    assert on_cloud.deployments[0].file_count == PHOTOS
    assert round(on_cloud.deployments[0].total_size / 1e9, 1) == 47.6
    assert [(c.files_verified, c.verified_on) for c in status.copies] == [
        (PHOTOS, world.ports.clock.now().astimezone(dt.UTC).date())
    ]


def test_a_backup_run_at_the_moment_of_an_erasure_no_longer_holds_the_erased_text(
    scene: BackupScene,
) -> None:
    erased_at = dt.datetime(2030, 3, 1, 12, 0, tzinfo=dt.UTC)
    message = MessageId(uuid.uuid4())
    for name, last_run in (
        ("Disco A", erased_at - dt.timedelta(microseconds=1)),
        ("Disco B", erased_at),
    ):
        scene.place(name)
        with scene.world.own.bound():
            query = BackupPlaceRow.update(last_run_at=last_run)
            query.where(BackupPlaceRow.name == name).execute()
    scene.world.queries.erasures[message] = erased_at

    waiting = scene.world.service.list_backups_not_cleaned(scene.world.coordinator, message)

    assert waiting == ["Disco A"]
