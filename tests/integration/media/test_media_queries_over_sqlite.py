"""The queries on media read Media's real file, with rows that each test arranges (UC-02 to UC-52).

Each test imports one invented card of three photos, the last with GPS, through the real service,
so the rows come from the records (D-1056). It then changes a medium as another command would,
and reads through the query that the rule shapes.
"""

# pylint: disable=duplicate-code  # Each test asks for a deployment with the same scope.

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media.tables import CardMediumRow, CardRow, MediaRow, MediaShortfallRow, RowRecordRow
from pacha.shared_kernel.dtos import (
    InferenceRequest,
    InferenceScope,
    PartitionScope,
    PreparationStage,
)
from pacha.shared_kernel.enumerations import (
    BatchKind,
    FileState,
    InferenceRunState,
    MediaFileStatus,
    MediaKind,
    MediaProblem,
    ScopeLevel,
    StageName,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BatchId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    SequenceId,
    SurveyId,
)
from tests.support.freeing_season import arrange_season_to_free
from tests.support.media import FakeAssignments
from tests.support.media_world import MediaWorld
from tests.support.partition_data import request_of
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in

FIRST = "IMG_0001.JPG"
SECOND = "IMG_0002.JPG"


@pytest.fixture(name="scene")
def fixture_scene(tmp_path: Path) -> Iterator[RestoreScene]:
    """Give a world whose card is imported, in a folder of the test's own."""
    with restore_scene_in(tmp_path) as scene:
        yield scene


def _sequence(scene: RestoreScene, name: str = FIRST) -> SequenceId:
    return SequenceId(uuid.UUID(scene.sequence_of(name).id))


def _update(world: MediaWorld, name: str, **columns: object) -> None:
    """Change the row of a card file as an arriving record would, without a record of its own."""
    medium = str(next(uuid.UUID(row.id) for row in world.card_media() if row.file_name == name))
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        CardMediumRow.update(**columns).where(CardMediumRow.id == medium).execute()


# get_media_time_bounds (UC-13 E6.1).


def test_a_later_photo_with_an_unconfirmed_time_sets_no_last_confirmed_time(
    scene: RestoreScene,
) -> None:
    world = scene.world
    _update(world, GPS_PHOTO, time_confirmed=False)
    _update(world, FIRST, time_confirmed=True)
    _update(world, SECOND, time_confirmed=True)

    bounds = world.service.get_media_time_bounds(world.coordinator, scene.deployment())

    taken = {row.file_name: row.timestamp for row in world.card_media()}
    assert bounds.first_medium_time == dt.datetime.fromisoformat(taken[FIRST])
    assert bounds.last_confirmed_medium_time == dt.datetime.fromisoformat(taken[SECOND])
    assert bounds.card == world.cards()[0].label


def test_a_deployment_that_holds_no_medium_has_empty_bounds(scene: RestoreScene) -> None:
    world = scene.world

    bounds = world.service.get_media_time_bounds(world.coordinator, DeploymentId(uuid.UUID(int=9)))

    assert (bounds.first_medium_time, bounds.last_confirmed_medium_time, bounds.card) == (
        None,
        None,
        None,
    )


# list_sequence_media, list_field_missing_media and get_media_reference (UC-18, UC-45).


def test_each_medium_shows_why_this_computer_cannot_show_it(scene: RestoreScene) -> None:
    world = scene.world
    scene.set_state(SECOND, FileState.UNREADABLE, "no se abre")
    world.store.remove_file(scene.medium(FIRST))

    listed = world.service.list_sequence_media(world.coordinator, _sequence(scene))

    assert [(item.medium, item.kind, item.status) for item in listed] == [
        (scene.medium(FIRST), MediaKind.STILL, MediaFileStatus.NOT_ON_THIS_COMPUTER),
        (scene.medium(SECOND), MediaKind.STILL, MediaFileStatus.DAMAGED),
    ]


def test_the_list_of_a_sequence_that_no_medium_names_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_sequence_media(
            scene.world.coordinator, SequenceId(uuid.UUID(int=9))
        )


def test_a_field_lists_only_the_media_that_this_computer_lacks(scene: RestoreScene) -> None:
    world = scene.world
    field = FieldOfASequenceId(uuid.UUID(int=5))
    world.queries.field_sequences[field] = _sequence(scene)
    world.store.remove_file(scene.medium(SECOND))
    scene.set_state(SECOND, FileState.IN_THE_RECYCLE_BIN, "importada por error")

    listed = world.service.list_field_missing_media(world.coordinator, field)

    assert [(item.medium, item.status) for item in listed] == [
        (scene.medium(SECOND), MediaFileStatus.IN_RECYCLE_BIN)
    ]


def test_a_reference_names_the_medium_and_refuses_one_of_another_sequence(
    scene: RestoreScene,
) -> None:
    world = scene.world
    sequence = _sequence(scene)

    kept = world.service.get_media_reference(
        world.coordinator, sequence, scene.medium(SECOND), None
    )

    assert (kept.medium, kept.instant) == (scene.medium(SECOND), None)
    with pytest.raises(UnknownIdentifierError):
        world.service.get_media_reference(
            world.coordinator, sequence, scene.medium(GPS_PHOTO), None
        )


def test_a_still_takes_no_instant_and_a_clip_takes_one_within_its_length(
    scene: RestoreScene,
) -> None:
    world = scene.world
    sequence = _sequence(scene)
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(kind=MediaKind.CLIP.value).where(
            MediaRow.id == str(scene.medium(SECOND))
        ).execute()
    _update(world, SECOND, duration=15_000_000)
    ask = world.service.get_media_reference

    inside = ask(world.coordinator, sequence, scene.medium(SECOND), dt.timedelta(seconds=15))
    with pytest.raises(InvalidInputError):
        ask(world.coordinator, sequence, scene.medium(SECOND), dt.timedelta(seconds=21))
    with pytest.raises(InvalidInputError):
        ask(world.coordinator, sequence, scene.medium(FIRST), dt.timedelta(seconds=1))

    assert inside.instant == dt.timedelta(seconds=15)


# list_unverified_sequences, list_unreadable_media and list_inference_missing_media.


def test_a_partition_lists_each_unverified_or_unreadable_medium_by_sequence(
    scene: RestoreScene,
) -> None:
    world = scene.world
    world.queries.partition = {_sequence(scene), _sequence(scene, GPS_PHOTO)}
    scene.set_state(SECOND, FileState.UNVERIFIED)
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    scene.set_state(FIRST, FileState.LOST, "tarjeta formateada")

    listed = world.service.list_unverified_sequences(
        world.coordinator, request_of(_scope(scene), frozenset())
    )

    assert {(item.medium, item.problem) for item in listed} == {
        (scene.medium(SECOND), MediaProblem.UNVERIFIED),
        (scene.medium(GPS_PHOTO), MediaProblem.UNREADABLE),
    }
    assert [str(item.sequence) for item in listed] == sorted(str(item.sequence) for item in listed)


def test_a_medium_that_the_check_of_the_cloud_store_marked_stays_out_of_a_partition(
    scene: RestoreScene,
) -> None:
    world = scene.world
    world.queries.partition = {_sequence(scene)}
    with world.own.transaction():
        # The mark of the check sets the row's state and no record carries it (UC-10 E20.2).
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(file_state=FileState.UNVERIFIED.value).where(
            MediaRow.id == str(scene.medium(FIRST))
        ).execute()

    listed = world.service.list_unverified_sequences(
        world.coordinator, request_of(_scope(scene), frozenset())
    )

    assert [(item.medium, item.problem) for item in listed] == [
        (scene.medium(FIRST), MediaProblem.UNVERIFIED)
    ]


def test_a_dataset_version_lists_what_this_computer_cannot_read(scene: RestoreScene) -> None:
    world = scene.world
    version = DatasetVersionId(uuid.UUID(int=4))
    names = (FIRST, SECOND, GPS_PHOTO)
    world.queries.version_media[version, None] = {scene.medium(name) for name in names}
    scene.set_state(FIRST, FileState.ERASED)
    world.store.remove_file(scene.medium(GPS_PHOTO))

    listed = world.service.list_unreadable_media(world.coordinator, version, None)

    assert [(item.medium, item.problem) for item in listed] == [
        (scene.medium(FIRST), MediaProblem.ERASED),
        (scene.medium(GPS_PHOTO), MediaProblem.NOT_ON_THIS_COMPUTER),
    ]


def test_a_medium_that_a_version_names_and_the_media_file_lacks_is_left_out(
    scene: RestoreScene,
) -> None:
    world = scene.world
    version = DatasetVersionId(uuid.UUID(int=4))
    unknown = MediaId(uuid.UUID(int=77))
    world.queries.version_media[version, None] = {unknown, scene.medium(FIRST)}
    scene.set_state(FIRST, FileState.ERASED)

    listed = world.service.list_unreadable_media(world.coordinator, version, None)

    # The file of Media knows no such medium, so it cannot say what is wrong with it (QR7).
    assert [item.medium for item in listed] == [scene.medium(FIRST)]


def test_a_request_lists_the_media_of_its_cards_deployments_survey_and_batches_once(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    batch = BatchId(uuid.UUID(int=7))
    world.queries.surveys[survey] = {scene.deployment()}
    assignments = world.ports.assignments
    assert isinstance(assignments, FakeAssignments)
    assignments.batches[batch] = {_sequence(scene)}
    for name in (FIRST, SECOND, GPS_PHOTO):
        world.store.remove_file(scene.medium(name))
    every = InferenceScope(
        cards=frozenset({scene.backups.card()}),
        deployments=frozenset({scene.deployment()}),
        survey=survey,
        batches=frozenset({batch}),
    )

    listed = world.service.list_inference_missing_media(
        world.coordinator, InferenceRequest(scope=every, named_model=None)
    )

    assert listed == sorted((scene.medium(n) for n in (FIRST, SECOND, GPS_PHOTO)), key=str)


def test_a_request_by_deployment_alone_lists_the_media_of_that_deployment(
    scene: RestoreScene,
) -> None:
    world = scene.world
    for name in (FIRST, SECOND):
        world.store.remove_file(scene.medium(name))
    scope = InferenceScope(
        cards=frozenset(),
        deployments=frozenset({scene.deployment()}),
        survey=None,
        batches=frozenset(),
    )

    listed = world.service.list_inference_missing_media(
        world.coordinator, InferenceRequest(scope=scope, named_model=None)
    )

    assert listed == sorted((scene.medium(FIRST), scene.medium(SECOND)), key=str)


def test_a_request_by_batch_alone_lists_only_the_media_of_its_sequences(
    scene: RestoreScene,
) -> None:
    world = scene.world
    batch = BatchId(uuid.UUID(int=7))
    assignments = world.ports.assignments
    assert isinstance(assignments, FakeAssignments)
    assignments.batches[batch] = {_sequence(scene, GPS_PHOTO)}
    for name in (FIRST, GPS_PHOTO):
        world.store.remove_file(scene.medium(name))
    scope = InferenceScope(
        cards=frozenset(), deployments=frozenset(), survey=None, batches=frozenset({batch})
    )

    listed = world.service.list_inference_missing_media(
        world.coordinator, InferenceRequest(scope=scope, named_model=None)
    )

    assert listed == [scene.medium(GPS_PHOTO)]


def _scope(scene: RestoreScene) -> PartitionScope:
    """Ask for the deployment of the imported card."""
    return PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=ScopeLevel.DEPLOYMENTS,
        survey=None,
        stations=frozenset(),
        deployments=frozenset({scene.deployment()}),
        prioritised_set=None,
        batches=frozenset(),
    )


# list_imports, get_preparation_progress and list_media_shortfalls (UC-52, UC-02, UC-07).


def test_a_card_shows_who_imported_it_its_sequences_and_its_unverified_media(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    scene.set_state(SECOND, FileState.UNVERIFIED)
    # Two unreadable media are no unverified ones, so they add nothing to the count (UC-52 V1.1).
    scene.set_state(FIRST, FileState.UNREADABLE, "no se abre")
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")

    listed = world.service.list_imports(world.coordinator, survey)

    [card] = listed
    assert (card.card, card.sequences, card.media_unverified, card.model_run) == (
        scene.backups.card(),
        2,
        1,
        None,
    )
    assert card.computer == str(world.ports.key)


def test_a_card_whose_period_is_open_ends_on_the_day_of_its_last_file(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    opened = dt.datetime(2025, 1, 10, 8, 0, tzinfo=dt.UTC)
    last = max(dt.datetime.fromisoformat(row.timestamp) for row in world.card_media())
    # The photos of the scene share one day, so a photo of a later day tells the last from the rest.
    last += dt.timedelta(days=30)
    latest = world.card_media()[0].id
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        CardRow.update(period=json.dumps({"start": opened.isoformat(), "end": None})).execute()
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        moved = CardMediumRow.update(timestamp=last.isoformat())
        moved.where(CardMediumRow.id == latest).execute()

    [card] = world.service.list_imports(world.coordinator, survey)

    assert (card.period_start, card.period_end) == (opened.date(), last.date())
    assert card.period_end > card.period_start


def test_the_cards_of_a_survey_come_in_the_order_of_their_labels(scene: RestoreScene) -> None:
    world = scene.world
    original = scene.deployment()
    scene.back_up()
    # The cards come in the opposite order of their labels, so only the sort puts them right (QR10).
    later = arrange_season_to_free(scene, label="ZED03_R1", files=2, size=10, with_gps=0)
    earlier = arrange_season_to_free(scene, label="ABE03_R1", files=2, size=10, with_gps=0)
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {original, later.deployment, earlier.deployment}

    listed = world.service.list_imports(world.coordinator, survey)

    labels = {row.id: row.label for row in world.cards()}
    assert [labels[str(card.card)] for card in listed] == sorted(labels.values())
    assert len(listed) == 3


def test_a_card_with_a_run_shows_its_state_and_a_survey_without_cards_shows_none(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    world.queries.run_states[scene.backups.card()] = InferenceRunState.RUNNING

    [card] = world.service.list_imports(world.coordinator, survey)

    assert card.model_run is InferenceRunState.RUNNING
    assert world.service.list_imports(world.coordinator, SurveyId(uuid.UUID(int=8))) == []


def test_the_stages_left_are_those_that_have_not_ended(scene: RestoreScene) -> None:
    world = scene.world
    sequence = _sequence(scene)
    world.queries.stages[sequence] = tuple(
        PreparationStage(stage=stage, usual_duration=dt.timedelta(seconds=seconds), done=done)
        for stage, seconds, done in (
            (StageName.DETECTOR, 4, True),
            (StageName.TRACKER, 6, False),
            (StageName.SPECIES_MODEL, 2, False),
        )
    )

    progress = world.service.get_preparation_progress(world.coordinator, sequence)

    assert [stage.stage for stage in progress.stages] == [
        StageName.DETECTOR,
        StageName.TRACKER,
        StageName.SPECIES_MODEL,
    ]
    assert progress.stages_left == 2


def test_the_progress_of_a_sequence_that_no_medium_names_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_preparation_progress(
            scene.world.coordinator, SequenceId(uuid.UUID(int=9))
        )


def test_only_the_reports_of_assignments_still_open_are_listed_in_order(
    scene: RestoreScene,
) -> None:
    world = scene.world
    person = world.coordinator
    batches = [BatchId(uuid.UUID(int=number)) for number in (13, 11, 12)]
    with world.own.transaction():
        for batch in batches:
            # pylint: disable-next=no-value-for-parameter  # Peewee fills the database in.
            MediaShortfallRow.insert(
                person=str(person),
                batch=str(batch),
                sequences_waiting=24,
                room_needed=1_800_000_000,
                room_free_above_floor=0,
            ).execute()
    assignments = world.ports.assignments
    assert isinstance(assignments, FakeAssignments)
    assignments.open.update({(person, batches[0]), (person, batches[1])})

    listed = world.service.list_media_shortfalls(world.coordinator)

    assert [report.batch for report in listed] == [batches[1], batches[0]]
    assert {report.room_needed for report in listed} == {1_800_000_000}


def test_a_survey_alone_names_the_deployments_whose_media_a_request_lists(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    world.store.remove_file(scene.medium(SECOND))
    scope = InferenceScope(
        cards=frozenset(), deployments=frozenset(), survey=survey, batches=frozenset()
    )

    listed = world.service.list_inference_missing_media(
        world.coordinator, InferenceRequest(scope=scope, named_model=None)
    )

    assert listed == [scene.medium(SECOND)]


def test_a_card_that_holds_no_medium_is_no_import(scene: RestoreScene) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    scene.know_empty_card("CAM03_R2")

    listed = world.service.list_imports(world.coordinator, survey)

    assert [card.card for card in listed] == [scene.backups.card()]


def test_a_card_whose_record_names_no_computer_shows_this_computers_key(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    with world.own.transaction():
        # A record that arrived without its envelope's computer names none (QR4).
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        RowRecordRow.update(computer=None).execute()

    [card] = world.service.list_imports(world.coordinator, survey)

    assert card.computer == str(world.ports.key)


def test_the_computer_of_a_card_is_the_one_that_signed_its_last_medium_recording(
    scene: RestoreScene,
) -> None:
    world = scene.world
    survey = SurveyId(uuid.UUID(int=6))
    world.queries.surveys[survey] = {scene.deployment()}
    with world.own.bound():
        last = max(
            (world.media_by_name()[name] for name in (FIRST, SECOND, GPS_PHOTO)),
            key=lambda row: (row.imported_at, row.id),
        )
    with world.own.transaction():
        # The recording of the medium names its computer, and a record that only places it
        # names another, which the card must not show (MI18 in docs/design/media.md).
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        RowRecordRow.update(computer="b-the-recording-computer").where(
            (RowRecordRow.row == last.id) & RowRecordRow.keeps_row
        ).execute()
        # pylint: disable-next=no-value-for-parameter  # Peewee fills the database in.
        RowRecordRow.insert(
            record=str(uuid.uuid4()),
            row=last.id,
            discarded=False,
            keeps_row=False,
            computer="a-the-placing-computer",
        ).execute()

    [card] = world.service.list_imports(world.coordinator, survey)

    assert card.computer == "b-the-recording-computer"
