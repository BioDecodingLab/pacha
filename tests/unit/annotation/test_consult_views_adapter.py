"""Unit tests of ConsultViews, the adapter that serves Annotation's ConsultReads in PACHA.

The adapter reads the sequences, their media and their places from the module that owns each,
through that module's view, and the released prioritised sets from Annotation's own file
(D-1038, D-1057). Each test arranges the owners' rows in its own data folder and opens Annotation's
file as the core does (UC-52 main.1, main.2 and step 4).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import closing

import pytest

from pacha.annotation.adapters import ConsultViews, OwnerViews
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import ConsultScope, InferenceScope, Position
from pacha.shared_kernel.enumerations import FileState, InferenceRunState, StopReason
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    ModelId,
    ObservationFieldId,
    PersonId,
    PrioritisedSetId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.own_lock import open_file
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import FIRST_DAY, Medium, PartitionFiles

_IMPORTER = PersonId(uuid.UUID(int=7))


@pytest.fixture
def own(module_files: ModuleFiles) -> Iterator[OwnFile]:
    with open_own_file(module_files.folder) as opened:
        yield opened


@pytest.fixture
def reads(module_files: ModuleFiles, own: OwnFile) -> ConsultViews:
    return ConsultViews(own, OwnerViews.in_folder(module_files.folder))


def _scope(**parts: object) -> ConsultScope:
    empty: dict[str, object] = {
        "surveys": frozenset(),
        "stations": frozenset(),
        "deployments": frozenset(),
        "prioritised_set": None,
        "period_start": None,
        "period_end": None,
    }
    return ConsultScope.model_validate({**empty, **parts})


def _request(**parts: object) -> InferenceScope:
    empty: dict[str, object] = {
        "cards": frozenset(),
        "deployments": frozenset(),
        "survey": None,
        "batches": frozenset(),
    }
    return InferenceScope.model_validate({**empty, **parts})


def _release(own: OwnFile, sequences: set[SequenceId]) -> PrioritisedSetId:
    released = PrioritisedSetId(uuid.uuid4())
    with own.transaction() as connection:
        connection.execute(
            'INSERT INTO "prioritised_set"'
            ' ("id", "released_at", "size", "sequences", "ranked_by", "released_by")'
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(released),
                to_column(START),
                len(sequences),
                to_column(sequences),
                str(ModelId(uuid.uuid4())),
                str(_IMPORTER),
            ),
        )
    return released


def _record_import(files: ModuleFiles, *, reason: str | None = None) -> None:
    """Write who imported each medium and when, which PartitionFiles leaves empty."""
    with closing(open_file(files.path(Module.MEDIA))) as connection:
        connection.execute(
            'UPDATE "media" SET "imported_at" = ?, "imported_by" = ?, "file_state_reason" = ?',
            (to_column(START + dt.timedelta(hours=1)), str(_IMPORTER), reason),
        )
        connection.commit()


def test_a_survey_covers_its_deployments_and_a_station_every_deployment_that_stood_there(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    north, south = arrange.station("KUY03"), arrange.station("KUY04")
    grouped = arrange.sequences_at(arrange.deployment(north, survey).deployment, 2)
    earlier = arrange.sequences_at(arrange.deployment(north).deployment, 1)
    elsewhere = arrange.sequences_at(arrange.deployment(south).deployment, 3)

    by_survey = reads.sequences_in_scope(_scope(surveys=frozenset({survey})))
    by_station = reads.sequences_in_scope(_scope(stations=frozenset({north})))

    assert by_survey == grouped
    assert by_station == grouped | earlier
    assert elsewhere.isdisjoint(by_survey | by_station)


def test_the_levels_of_a_scope_join_as_alternatives_and_a_deleted_deployment_covers_nothing(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    live, gone = arrange.deployment(station), arrange.deployment(station, deleted=True)
    other = arrange.deployment(arrange.station("KUY04"))
    own_sequences = arrange.sequences_at(live.deployment, 2)
    arrange.sequences_at(gone.deployment, 2)
    more = arrange.sequences_at(other.deployment, 1)

    covered = reads.sequences_in_scope(
        _scope(deployments=frozenset({live.deployment, gone.deployment, other.deployment}))
    )

    assert covered == own_sequences | more


def test_the_period_bounds_the_day_each_sequence_was_taken(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())
    card = arrange.card(placed.deployment)
    day = dt.datetime.combine(FIRST_DAY, dt.time(12), tzinfo=dt.UTC)
    first = arrange.sequence(placed.deployment, card, captured_at=day)
    second = arrange.sequence(placed.deployment, card, captured_at=day + dt.timedelta(days=2))
    arrange.sequence(placed.deployment, card, captured_at=day + dt.timedelta(days=5))
    scope = {"deployments": frozenset({placed.deployment})}

    inside = reads.sequences_in_scope(
        _scope(**scope, period_start=FIRST_DAY, period_end=FIRST_DAY + dt.timedelta(days=2))
    )

    assert inside == {first, second}


def test_a_released_set_covers_its_sequences_within_the_period_and_an_unknown_set_is_refused(
    module_files: ModuleFiles, reads: ConsultViews, own: OwnFile
) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())
    card = arrange.card(placed.deployment)
    day = dt.datetime.combine(FIRST_DAY, dt.time(12), tzinfo=dt.UTC)
    early = arrange.sequence(placed.deployment, card, captured_at=day)
    late = arrange.sequence(placed.deployment, card, captured_at=day + dt.timedelta(days=9))
    released = _release(own, {early, late})

    whole = reads.sequences_in_scope(_scope(prioritised_set=released))
    narrowed = reads.sequences_in_scope(
        _scope(prioritised_set=released, period_end=FIRST_DAY + dt.timedelta(days=1))
    )

    assert whole == {early, late}
    assert narrowed == {early}
    with pytest.raises(UnknownIdentifierError):
        reads.sequences_in_scope(_scope(prioritised_set=PrioritisedSetId(uuid.uuid4())))


def test_a_released_set_joins_the_sequences_of_a_deployment_as_an_alternative(
    module_files: ModuleFiles, reads: ConsultViews, own: OwnFile
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    in_set, apart = arrange.deployment(station), arrange.deployment(station)
    ranked = arrange.sequences_at(in_set.deployment, 2)
    named = arrange.sequences_at(apart.deployment, 1)
    released = _release(own, ranked)

    covered = reads.sequences_in_scope(
        _scope(prioritised_set=released, deployments=frozenset({apart.deployment}))
    )

    assert covered == ranked | named


def test_a_request_covers_the_sequences_of_its_cards_deployments_and_survey_alternatively(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    placed = arrange.deployment(arrange.station(), survey)
    other = arrange.deployment(arrange.station("KUY04"))
    card, alone = arrange.card(placed.deployment), arrange.card(other.deployment, "KUY04_R1")
    in_survey = {arrange.sequence(placed.deployment, card)}
    on_card = {arrange.sequence(other.deployment, alone)}
    in_deployment = {arrange.sequence(other.deployment, arrange.card(other.deployment, "KUY04_R2"))}

    assert reads.sequences_of_request(_request(survey=survey)) == in_survey
    assert reads.sequences_of_request(_request(cards=frozenset({alone}))) == on_card
    assert (
        reads.sequences_of_request(_request(deployments=frozenset({other.deployment})))
        == on_card | in_deployment
    )
    assert reads.sequences_of_request(_request()) == frozenset()
    assert (
        reads.sequences_of_request(_request(survey=survey, cards=frozenset({alone})))
        == in_survey | on_card
    )


def _membership(module_files: ModuleFiles, batch: BatchId, *, held: bool) -> SequenceId:
    """Record one sequence in a batch, held or let go, and give the sequence."""
    sequence = SequenceId(uuid.uuid4())
    module_files.arrange(
        Module.ANNOTATION, "batch_membership", {"batch": batch, "sequence": sequence, "held": held}
    )
    return sequence


def test_a_request_that_names_only_a_batch_covers_the_sequences_that_the_batch_holds_now(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    batch = BatchId(uuid.uuid4())
    held = _membership(module_files, batch, held=True)
    _membership(module_files, batch, held=False)
    _membership(module_files, BatchId(uuid.uuid4()), held=True)
    module_files.create(Module.MEDIA)
    module_files.create(Module.FIELD_REGISTER)

    assert reads.sequences_of_request(_request(batches=frozenset({batch}))) == {held}


def test_a_sequence_is_described_with_the_code_of_its_card_and_its_place_in_the_camera_order(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    placed = arrange.deployment(station)
    card = arrange.card(placed.deployment, "KUY03_R1")
    # The camera fired in the reverse order of the identifiers, so a code that counted the places
    # in the order of the identifiers would give the first photo the last number.
    low, middle, high = (SequenceId(uuid.UUID(int=number)) for number in (1, 2, 3))
    third = arrange.sequence(
        placed.deployment, card, captured_at=START + dt.timedelta(minutes=9), identifier=low
    )
    second = arrange.sequence(
        placed.deployment,
        card,
        captured_at=START + dt.timedelta(minutes=5),
        confidence=0.42,
        identifier=middle,
    )
    first = arrange.sequence(placed.deployment, card, captured_at=START, identifier=high)
    other = arrange.sequence(
        placed.deployment, arrange.card(placed.deployment, "KUY03_R2"), captured_at=START
    )
    _record_import(module_files)

    described = reads.describe({first, second, third, other})

    assert described[first].code == "KUY03_R1-0001"
    assert described[second].code == "KUY03_R1-0002"
    assert described[third].code == "KUY03_R1-0003"
    assert described[other].code == "KUY03_R2-0001"  # Each card counts its own sequences.
    assert (described[first].confidence, described[second].confidence) == (None, 0.42)
    assert described[second].captured_at == START + dt.timedelta(minutes=5)
    assert (described[first].station, described[first].camera) == (station, placed.camera)
    assert described[first].deployment == placed.deployment
    assert described[first].card == card
    assert described[first].imported_at == START + dt.timedelta(hours=1)
    assert described[first].imported_by == _IMPORTER


def test_the_media_of_a_sequence_come_in_the_order_of_their_times_with_their_marks(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())
    card = arrange.card(placed.deployment)
    sequence = arrange.sequence(
        placed.deployment,
        card,
        Medium(after=dt.timedelta(seconds=2), state=FileState.UNVERIFIED, is_night=True),
        Medium(after=dt.timedelta(0), is_night=False),
        Medium(after=dt.timedelta(seconds=4), is_night=True, unrecoverable=True),
        Medium(after=dt.timedelta(seconds=6), state=FileState.ERASED, is_night=None),
    )
    _record_import(module_files, reason="the card was dropped")

    media = reads.describe({sequence})[sequence].media

    assert [(m.state, m.is_night) for m in media] == [
        (FileState.AVAILABLE, False),
        (FileState.UNVERIFIED, True),
        (FileState.AVAILABLE, None),
        (FileState.ERASED, None),
    ]
    assert {m.erase_reason for m in media} == {"the card was dropped"}


def test_a_sequence_that_media_does_not_hold_is_refused(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())
    known = arrange.sequence(placed.deployment, arrange.card(placed.deployment))
    _record_import(module_files)

    with pytest.raises(UnknownIdentifierError):
        reads.describe({known, SequenceId(uuid.uuid4())})


def test_a_place_reads_the_names_and_the_exact_coordinates_with_the_height_to_a_hundred_metres(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    (locality,) = module_files.arrange(Module.FIELD_REGISTER, "locality", {"name": "Quilanga"})
    (habitat,) = module_files.arrange(Module.FIELD_REGISTER, "habitat", {"name": "Paramo"})
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER,
        "station",
        {
            "code": "KUY03",
            "position": Position(latitude=-4.25, longitude=-79.5),
            "altitude_metres": 2650.0,
            "locality": locality,
            "habitat": habitat,
        },
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    place = reads.place_of(placed.deployment)

    assert place.locality_name == "Quilanga"
    assert place.habitat_name == "Paramo"
    assert place.height == 2700.0  # Round half up: 26.5 hundreds make 27.
    assert place.coordinates == Position(latitude=-4.25, longitude=-79.5)
    assert (place.station, place.camera) == (placed.station, placed.camera)


def test_a_place_with_no_locality_or_habitat_reads_empty_names(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER,
        "station",
        {
            "code": "KUY03",
            "position": Position(latitude=1.0, longitude=2.0),
            "altitude_metres": 2750.0,
        },
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    place = reads.place_of(placed.deployment)

    assert (place.locality_name, place.habitat_name, place.height) == ("", "", 2800.0)


@pytest.mark.parametrize(
    ("position", "altitude"),
    [
        (None, None),
        (Position(latitude=-4.25, longitude=-79.5), None),
        (None, 2650.0),
    ],
)
def test_a_station_without_an_altitude_or_a_position_leaves_that_fact_empty_and_keeps_the_rest(
    module_files: ModuleFiles,
    reads: ConsultViews,
    position: Position | None,
    altitude: float | None,
) -> None:
    arrange = PartitionFiles(module_files)
    (locality,) = module_files.arrange(Module.FIELD_REGISTER, "locality", {"name": "Quilanga"})
    columns: dict[str, object] = {"code": "KUY03", "locality": locality}
    if position is not None:
        columns["position"] = position
    if altitude is not None:
        columns["altitude_metres"] = altitude
    (row,) = module_files.arrange(Module.FIELD_REGISTER, "station", columns)
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    place = reads.place_of(placed.deployment)

    assert place.coordinates == position
    assert place.height == (None if altitude is None else 2700.0)
    assert place.locality_name == "Quilanga"
    assert (place.station, place.camera) == (placed.station, placed.camera)


def test_the_place_of_a_deployment_that_the_file_lacks_is_refused(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    module_files.create(Module.FIELD_REGISTER)

    with pytest.raises(UnknownIdentifierError):
        reads.place_of(DeploymentId(uuid.uuid4()))


def test_a_detector_marked_untested_does_not_mark_the_proposals_untested(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    module_files.create(Module.MODELS)
    detector = arrange.model(ObservationFieldId(uuid.uuid4()), untested=True)
    module_files.arrange(Module.MODELS, "detector", {"id": detector})

    assert reads.current_is_untested() is False

    arrange.model(ObservationFieldId(uuid.uuid4()), untested=True)
    assert reads.current_is_untested() is True


def test_the_current_model_is_untested_only_while_a_job_names_an_untested_one_as_current(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    arrange = PartitionFiles(module_files)
    module_files.create(Module.MODELS)
    first, second, third = (ObservationFieldId(uuid.uuid4()) for _ in range(3))

    assert reads.current_is_untested() is False
    arrange.model(first, untested=True, current=False)
    assert reads.current_is_untested() is False
    arrange.model(second, untested=False)
    assert reads.current_is_untested() is False
    arrange.model(third, untested=True)
    assert reads.current_is_untested() is True


def _arrange_run(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A run's row has these.
    module_files: ModuleFiles,
    sequence: SequenceId,
    stop_reason: StopReason,
    *,
    recorded_at: str,
    record: int,
    state: InferenceRunState = InferenceRunState.FAILED,
    covered: frozenset[SequenceId] = frozenset(),
    usual_settings: bool = True,
) -> str:
    [run] = module_files.arrange(
        Module.MODELS,
        "inference_run",
        {
            "id": str(uuid.uuid4()),
            "state": state.value,
            "stop_reason": stop_reason.value,
            "uses_usual_settings": int(usual_settings),
            "uses_brighter_copy": 0,
            "media_not_read": 0,
            "deployments": "[]",
            "cards": "[]",
            "covered_sequences": to_column(covered),
            "recorded_at": recorded_at,
            "record": str(uuid.UUID(int=record)),
        },
    )
    module_files.arrange(
        Module.MODELS, "run_sequence", {"inference_run": run, "sequence": str(sequence)}
    )
    return run


def test_the_runs_over_a_sequence_come_in_the_order_of_their_latest_records(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    module_files.create(Module.MODELS)
    sequence, another = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    later, earlier = "2030-01-02T00:00:00+00:00", "2030-01-01T00:00:00+00:00"
    _arrange_run(module_files, sequence, StopReason.CANCELLED, recorded_at=later, record=2)
    _arrange_run(module_files, sequence, StopReason.MEDIA_ERASED, recorded_at=later, record=1)
    _arrange_run(module_files, sequence, StopReason.HPC_JOB_FAILED, recorded_at=earlier, record=3)
    _arrange_run(module_files, another, StopReason.WEIGHTS_DELETED, recorded_at=later, record=4)

    runs = reads.runs_over(sequence)

    assert [run.stop_reason for run in runs] == [
        StopReason.HPC_JOB_FAILED,
        StopReason.MEDIA_ERASED,
        StopReason.CANCELLED,
    ]


def test_a_recompute_is_not_among_the_runs_over_a_sequence(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    sequence = SequenceId(uuid.uuid4())
    _arrange_run(
        module_files,
        sequence,
        StopReason.CANCELLED,
        recorded_at="2030-01-01",
        record=1,
        usual_settings=False,
    )

    assert reads.runs_over(sequence) == []


def _detector(module_files: ModuleFiles, *, current: bool) -> ModelId:
    model = PartitionFiles(module_files).model(
        ObservationFieldId(uuid.uuid4()), untested=False, current=current
    )
    module_files.arrange(Module.MODELS, "detector", {"id": str(model)})
    return model


def test_a_run_follows_an_import_only_while_a_job_has_a_current_detector(
    module_files: ModuleFiles, reads: ConsultViews
) -> None:
    module_files.create(Module.MODELS)
    PartitionFiles(module_files).model(ObservationFieldId(uuid.uuid4()), untested=False)
    _detector(module_files, current=False)
    assert reads.a_run_follows_an_import() is False

    detector = _detector(module_files, current=True)
    assert reads.a_run_follows_an_import() is True

    # A removal takes the detector out only once its record counts (D-370).
    waiting = {"record": str(uuid.uuid4()), "model": str(detector), "counted": 0}
    module_files.arrange(Module.MODELS, "model_removal", waiting)
    assert reads.a_run_follows_an_import() is True

    counted = {"record": str(uuid.uuid4()), "model": str(detector), "counted": 1}
    module_files.arrange(Module.MODELS, "model_removal", counted)
    assert reads.a_run_follows_an_import() is False


# The worker runs the current or named detector with the lowest identifier, so each case that
# expects False gives that order a different reading than the right one.
@pytest.mark.parametrize(
    ("current", "uses", "expected"),
    [
        ("high", [("high", "current")], True),
        ("low", [("high", "current"), ("low", "comparison")], False),
        ("high", [("low", "named"), ("high", "current")], False),
        ("high", [("species", "current"), ("high", "current")], True),
    ],
    ids=[
        "ran the current detector",
        "only compared with it",
        "another detector ran",
        "a species model beside it",
    ],
)
def test_a_run_ran_a_model_in_use_only_when_its_running_detector_is_current(
    module_files: ModuleFiles,
    reads: ConsultViews,
    current: str,
    uses: list[tuple[str, str]],
    *,
    expected: bool,
) -> None:
    models = {name: str(uuid.UUID(int=number)) for number, name in enumerate(("low", "high"), 1)}
    for model in models.values():
        module_files.arrange(Module.MODELS, "model", {"id": model})
        module_files.arrange(Module.MODELS, "detector", {"id": model})
    # A species model judges no box, so its lower identifier must not stand for the detector.
    models["species"] = str(uuid.UUID(int=0))
    module_files.arrange(Module.MODELS, "model", {"id": models["species"]})
    module_files.arrange(
        Module.MODELS,
        "job_setting",
        {"job": str(uuid.uuid4()), "current_model": models[current]},
    )
    sequence = SequenceId(uuid.uuid4())
    run = _arrange_run(
        module_files, sequence, StopReason.CANCELLED, recorded_at="2030-01-01", record=1
    )
    module_files.arrange(
        Module.MODELS,
        "model_use",
        *({"inference_run": run, "model": models[name], "role": role} for name, role in uses),
    )
    # The uses of another run, which the read must not take for the uses of this one.
    neighbour = _arrange_run(
        module_files,
        SequenceId(uuid.uuid4()),
        StopReason.CANCELLED,
        recorded_at="2030-01-01",
        record=2,
    )
    module_files.arrange(
        Module.MODELS,
        "model_use",
        {"inference_run": neighbour, "model": models["low"], "role": "current"},
    )

    [found] = reads.runs_over(sequence)

    assert found.ran_model_in_use is expected


@pytest.mark.parametrize("read", [True, False])
def test_a_run_covers_a_sequence_only_when_it_read_it(
    module_files: ModuleFiles, reads: ConsultViews, *, read: bool
) -> None:
    sequence, another = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    _arrange_run(
        module_files,
        sequence,
        StopReason.CANCELLED,
        recorded_at="2030-01-01",
        record=1,
        state=InferenceRunState.FINISHED,
        covered=frozenset({sequence if read else another}),
    )

    [found] = reads.runs_over(sequence)

    assert found.covered is read
