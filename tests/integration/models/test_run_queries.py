"""The queries on inference runs beyond their contracts and scenarios, over the real file.

Each test records its runs through the outbox and the subscriber, and the queries read the rows
of Models' SQLite file that the records made.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

from pacha.models import records
from pacha.models.errors import NothingLeftToClassify
from pacha.models.run_ports import ScopeMedium, ShellRun
from pacha.shared_kernel.dtos import (
    InferenceRequest,
    InferenceRunRow,
    InferenceScope,
    JobKit,
    Period,
    RunCoverage,
    RunProgress,
    TrackProposalView,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    LeftOutReason,
    MediaInput,
    ModelUseRole,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    InferenceRunId,
    MediaId,
    ModelId,
    PersonId,
    SurveyId,
    TrackId,
    TrainingRunId,
)
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.clock import START, FakeClock
from tests.support.inference import (
    EMPTY_SCOPE,
    current_detector,
    request_over,
    request_over_batches,
)
from tests.support.models import (
    COLLEAGUE,
    COORDINATOR,
    EXPERT,
    KEY,
    OBSERVATION_TYPE,
    PRACTITIONER,
    SPECIES,
    ModelsWorld,
)
from tests.support.run_views import new_sequences, one_medium, record_run, use_of

_ELSEWHERE = ComputerKeyId("c" * 64)
_KIT = JobKit(script="#!/bin/bash", needs_first_sign_in=False)


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as world:
        yield world


def _shell(
    world: ModelsWorld, run: InferenceRunId, computer: ComputerKeyId = KEY, *, timed: bool = True
) -> None:
    world.run_views.shell[run] = ShellRun(
        computer=computer,
        computer_name="Field laptop",
        sequences_done=1,
        estimated_end=world.clock.now() if timed else None,
        queued_behind=None,
    )


def _rows(world: ModelsWorld) -> list[InferenceRunRow]:
    return world.service.list_inference_runs(
        PRACTITIONER, KEY, None, None, None, failed_included=False
    )


def _land(world: ModelsWorld, *records: Record) -> None:
    """Make records arrive in the order given, a minute apart, as their files would."""
    start = len(world.history.arrivals)
    world.history.land(*(arrival(record, start + n) for n, record in enumerate(records)))
    world.outbox.bus.catch_up()


def test_a_filter_with_nothing_chosen_narrows_nothing(world: ModelsWorld) -> None:
    record_run(world, state=InferenceRunState.FAILED)
    nothing = RunCoverage(card=None, deployments=frozenset(), survey=None, batches=frozenset())

    counted = world.service.count_failed_inference_runs(PRACTITIONER, nothing, None, None)

    assert counted == 1


def test_a_filter_by_batch_reaches_a_run_over_a_card_that_holds_its_sequences(
    world: ModelsWorld,
) -> None:
    sequences = new_sequences(2)
    batch = BatchId(uuid.uuid4())
    world.scopes.batches[batch] = sequences[1:]
    record_run(world, state=InferenceRunState.FAILED, sent_sequences=sequences)
    record_run(world, state=InferenceRunState.FAILED, sent_sequences=new_sequences(1))
    wanted = RunCoverage(
        card=None, deployments=frozenset(), survey=None, batches=frozenset({batch})
    )

    counted = world.service.count_failed_inference_runs(PRACTITIONER, wanted, None, None)

    assert counted == 1


def test_a_run_of_another_computer_names_it_and_offers_no_retry(world: ModelsWorld) -> None:
    card = world.import_card([1]).card
    world.run_views.cards[card] = "ZZZ01_R1"
    run = record_run(world, state=InferenceRunState.INTERRUPTED, cards=(card,))
    _shell(world, run, _ELSEWHERE)

    (row,) = world.service.list_inference_runs(
        PRACTITIONER, KEY, None, None, None, failed_included=False
    )

    assert (row.retry_offered, row.ran_on) == (False, "Field laptop")


def test_an_interrupted_run_shows_how_far_it_came_without_an_estimated_end(
    world: ModelsWorld,
) -> None:
    card = world.import_card([1]).card
    world.run_views.cards[card] = "ZZZ01_R1"
    sent = new_sequences(3)
    run = record_run(world, state=InferenceRunState.INTERRUPTED, cards=(card,), sent_sequences=sent)
    _shell(world, run, timed=False)

    (row,) = _rows(world)

    assert row.progress == RunProgress(sequences_done=1, sequences_to_run=3, estimated_end=None)


def test_a_row_names_its_survey_and_batch_and_asks_no_other_view(world: ModelsWorld) -> None:
    survey = SurveyId(uuid.uuid4())
    batch = BatchId(uuid.uuid4())
    world.run_views.surveys[survey] = "Survey 2026"
    world.run_views.batches[batch] = "LOTE-1"
    record_run(world, cards=(), batch=batch, survey=survey)

    (row,) = world.service.list_inference_runs(
        PRACTITIONER, KEY, None, None, None, failed_included=False
    )

    assert row.name == "Survey 2026, LOTE-1"


def test_a_row_lists_the_comparison_model_after_the_model_in_use(world: ModelsWorld) -> None:
    detector = current_detector(world)
    comparison = world.detector("A first name in order", "large")
    card = world.import_card([1]).card
    world.run_views.cards[card] = "ZZZ01_R1"
    uses = (use_of(comparison, ModelUseRole.COMPARISON), use_of(detector))
    record_run(world, cards=(card,), model_uses=uses)
    first, second = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
    with world.own.transaction() as connection:
        connection.execute("UPDATE model SET jobs = ?", (json.dumps([second, first]),))

    (row,) = world.service.list_inference_runs(
        PRACTITIONER, KEY, None, None, None, failed_included=False
    )

    assert [used.role for used in row.models] == [ModelUseRole.CURRENT, ModelUseRole.COMPARISON]
    assert {str(used.job) for used in row.models} == {first}


def test_a_run_that_an_annotator_did_on_one_sequence_is_listed_nowhere(
    world: ModelsWorld,
) -> None:
    record_run(world, state=InferenceRunState.RUNNING, cards=())
    record_run(world, state=InferenceRunState.FAILED, cards=())

    listed = (
        _rows(world),
        world.service.list_active_inference_runs(PRACTITIONER),
        world.service.count_failed_inference_runs(PRACTITIONER, None, None, None),
    )

    assert listed == ([], [], 0)


def test_a_run_that_no_longer_exists_has_no_summary(world: ModelsWorld) -> None:
    found = world.service.get_inference_run(PRACTITIONER, InferenceRunId(uuid.uuid4()))

    assert found is None


def test_a_waiting_run_says_what_it_covers_its_models_and_what_is_ahead(
    world: ModelsWorld,
) -> None:
    detector = current_detector(world)
    comparison = world.detector("A second detector", "large")
    card, deployment = CardId(uuid.uuid4()), DeploymentId(uuid.uuid4())
    survey, batch = SurveyId(uuid.uuid4()), BatchId(uuid.uuid4())
    training = TrainingRunId(uuid.uuid4())
    uses = {detector: use_of(detector), comparison: use_of(comparison, ModelUseRole.COMPARISON)}
    ordered = sorted(uses, key=str)
    run = record_run(
        world,
        state=InferenceRunState.WAITING_FOR_ROOM,
        cards=(card,),
        deployments=(deployment,),
        survey=survey,
        batch=batch,
        # The record lists the models the other way round from the summary.
        model_uses=tuple(uses[model] for model in reversed(ordered)),
    )
    world.run_views.shell[run] = ShellRun(KEY, "Field laptop", 0, None, training)

    summary = world.service.get_inference_run(PRACTITIONER, run)

    assert summary is not None
    assert summary.covers == InferenceScope(
        cards=frozenset({card}),
        deployments=frozenset({deployment}),
        survey=survey,
        batches=frozenset({batch}),
    )
    assert summary.models == tuple(ordered)
    assert (summary.queued_behind, summary.waiting_for_room) == (training, True)


def test_the_job_kit_is_that_of_the_persons_latest_run_on_an_hpc(world: ModelsWorld) -> None:
    record_run(world, state=InferenceRunState.OUT_ON_AN_HPC, started_by=PRACTITIONER)
    latest = record_run(world, state=InferenceRunState.OUT_ON_AN_HPC, started_by=PRACTITIONER)
    record_run(world, state=InferenceRunState.OUT_ON_AN_HPC, started_by=COLLEAGUE)
    record_run(world, state=InferenceRunState.RUNNING, started_by=PRACTITIONER)
    world.run_views.kits[latest] = _KIT

    offer = world.service.get_inference_job_kit_offer(PRACTITIONER, _nothing_chosen())

    assert (offer.inference_run.inference_run, offer.job_kit) == (latest, _KIT)


def test_no_job_kit_without_a_run_on_an_hpc(world: ModelsWorld) -> None:
    record_run(world, state=InferenceRunState.RUNNING, started_by=PRACTITIONER)

    with pytest.raises(UnknownIdentifierError, match="no run out on an HPC"):
        world.service.get_inference_job_kit_offer(PRACTITIONER, _nothing_chosen())


@pytest.mark.parametrize(
    ("annotator", "sequence_number"),
    [(COORDINATOR, 0), (EXPERT, 1)],
    ids=["another person", "another sequence"],
)
def test_a_recompute_shows_only_its_annotator_its_own_sequence(
    world: ModelsWorld, annotator: PersonId, sequence_number: int
) -> None:
    detector = current_detector(world)
    sequences = new_sequences(2)
    recompute = record_run(
        world,
        cards=(),
        covered_sequences=sequences[:1],
        started_by=EXPERT,
        model_uses=(use_of(detector),),
        uses_usual_settings=False,
    )
    world.run_views.proposals[recompute] = {
        sequence: [_proposal(detector)] for sequence in sequences
    }

    found = world.service.list_recomputed_proposals(annotator, sequences[sequence_number])

    assert found == []


def test_only_a_finished_recompute_shows_and_says_which_copy_it_read(world: ModelsWorld) -> None:
    detector = current_detector(world)
    # A recompute also sends the species model, whose use holds no threshold.
    species = use_of(world.classifier(detector), threshold=None)
    (sequence,) = new_sequences(1)
    # A finished recompute, a cancelled one, which wrote nothing, and the same person's usual run.
    for state, covered, usual in (
        (InferenceRunState.FINISHED, (sequence,), False),
        (InferenceRunState.FAILED, (), False),
        (InferenceRunState.FINISHED, (sequence,), True),
    ):
        run = record_run(
            world,
            state=state,
            cards=(),
            sent_sequences=(sequence,),
            covered_sequences=covered,
            started_by=EXPERT,
            model_uses=(use_of(detector), species),
            uses_usual_settings=usual,
        )
        world.run_views.proposals[run] = {sequence: [_proposal(detector)]}

    found = world.service.list_recomputed_proposals(EXPERT, sequence)

    assert [each.input for each in found] == [MediaInput.AS_TAKEN]


def test_the_plan_leaves_out_the_media_that_no_run_reads(world: ModelsWorld) -> None:
    current_detector(world)
    imported = world.import_card([1, 1])
    kept, lost = imported.sequences
    binned = ScopeMedium(
        one_medium(lost).medium, lost, 1.0, LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED
    )
    world.run_views.media[lost] = [binned]
    world.run_views.media[kept] = [
        one_medium(kept, 3.0),
        ScopeMedium(MediaId(uuid.uuid4()), kept, 2.0),
    ]

    plan = world.service.get_inference_plan(PRACTITIONER, request_over(imported))
    room = world.service.get_room_for_run(PRACTITIONER, request_over(imported))

    (run,) = plan.runs
    assert (run.sequences_to_classify, run.media_to_classify, run.estimated_time) == (
        1,
        2,
        dt.timedelta(seconds=2),
    )
    assert [(left.medium, left.sequence, left.reason) for left in run.left_out_media] == [
        (binned.medium, lost, binned.left_out)
    ]
    assert room.media_needed == 5.0


@pytest.mark.parametrize(("stride", "seconds"), [(None, 18), (15, 33)])
def test_the_plan_times_a_clip_as_its_read_frames_and_counts_it_as_one_medium(
    world: ModelsWorld, stride: int | None, seconds: int
) -> None:
    current_detector(world)
    imported = world.import_card([1])
    (sequence,) = imported.sequences
    clip = ScopeMedium(MediaId(uuid.uuid4()), sequence, 40.0, length=dt.timedelta(seconds=15))
    world.run_views.media[sequence] = [
        one_medium(sequence),
        ScopeMedium(MediaId(uuid.uuid4()), sequence, 2.0),
        clip,
    ]
    world.run_views.plan_settings = dataclasses.replace(
        world.run_views.plan_settings, frame_stride=stride
    )

    plan = world.service.get_inference_plan(PRACTITIONER, request_over(imported))

    (run,) = plan.runs
    assert (run.media_to_classify, run.estimated_time) == (3, dt.timedelta(seconds=seconds))


def test_the_plan_counts_once_each_sequence_chosen_classified_and_left_out_ones_too(
    world: ModelsWorld,
) -> None:
    detector = current_detector(world)
    imported = world.import_card([1, 1, 1])
    done, lost, _ = imported.sequences
    record_run(world, covered_sequences=(done,), model_uses=(use_of(detector),))
    binned = LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED
    world.run_views.media[lost] = [ScopeMedium(one_medium(lost).medium, lost, 1.0, binned)]
    # The scope reaches the first sequence twice, through its card and through another card.
    world.scopes.cards[again := CardId(uuid.uuid4())] = (done,)
    scope = EMPTY_SCOPE.model_copy(update={"cards": frozenset({imported.card, again})})

    plan = world.service.get_inference_plan(
        PRACTITIONER, InferenceRequest(scope=scope, named_model=None)
    )

    assert [(run.sequences_chosen, run.sequences_to_classify) for run in plan.runs] == [(3, 1)]


def test_the_plan_counts_the_media_that_this_computer_lacks(world: ModelsWorld) -> None:
    current_detector(world)
    imported = world.import_card([1])
    (elsewhere,) = new_sequences(1)
    world.scopes.cards[imported.card] = (*imported.sequences, elsewhere)

    plan = world.service.get_inference_plan(PRACTITIONER, request_over(imported))
    world.service.start_inference_run(PRACTITIONER, request_over(imported))

    assert [run.sequences_to_classify for run in plan.runs] == [2]
    assert world.rows("SELECT sequence FROM run_sequence") == [
        (str(sequence),) for sequence in imported.sequences
    ]


def test_a_selection_whose_every_medium_is_left_out_leaves_nothing_to_classify(
    world: ModelsWorld,
) -> None:
    current_detector(world)
    imported = world.import_card([1])
    (sequence,) = imported.sequences
    failed = ScopeMedium(
        one_medium(sequence).medium, sequence, 1.0, LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE
    )
    world.run_views.media[sequence] = [failed]

    with pytest.raises(NothingLeftToClassify):
        world.service.get_inference_plan(PRACTITIONER, request_over(imported))


@pytest.mark.parametrize(("seconds", "over"), [(1800.0, False), (1801.0, True)])
def test_the_plan_warns_once_all_its_runs_pass_the_time_limit(
    world: ModelsWorld, seconds: float, *, over: bool
) -> None:
    current_detector(world)
    imported = world.import_card([1, 1])
    world.run_views.seconds_per_medium = seconds
    world.run_views.plan_settings = dataclasses.replace(
        world.run_views.plan_settings, time_limit=dt.timedelta(hours=1)
    )
    world.run_views.tail = training = TrainingRunId(uuid.uuid4())

    plan = world.service.get_inference_plan(PRACTITIONER, request_over_batches(world, imported))

    assert (plan.time_limit, plan.over_time_limit) == (dt.timedelta(hours=1), over)
    assert plan.total_estimated_time == dt.timedelta(seconds=2 * seconds)
    assert [run.queued_behind for run in plan.runs] == [training, training]


@pytest.mark.parametrize(
    ("refusal", "offered"),
    [
        ("restricted folder", False),
        ("local use only", False),
        ("local use only, not planned", True),
    ],
)
def test_the_plan_offers_no_kit_that_pacha_would_refuse(
    world: ModelsWorld, refusal: str, *, offered: bool
) -> None:
    detector = current_detector(world)
    unplanned = world.detector("A second detector", "large")
    imported = world.import_card([1])
    if refusal == "restricted folder":
        world.run_views.restricted.add(PRACTITIONER)
    else:
        local_only = detector if refusal == "local use only" else unplanned
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE model SET local_use_only = 1 WHERE id = ?", (str(local_only),)
            )

    plan = world.service.get_inference_plan(PRACTITIONER, request_over(imported))

    assert plan.can_make_kit is offered


def test_a_species_model_alone_adds_the_time_of_the_detector_that_reads_for_it(
    world: ModelsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The worker's pick takes the lowest identifier, so the species model gets it: a plan that
    # read every model as a detector would then time the species model, on every run of the test.
    ids = iter([uuid.UUID(int=2), uuid.UUID(int=1)])
    with monkeypatch.context() as patch:
        patch.setattr(records, "uuid", SimpleNamespace(uuid4=ids.__next__))
        detector = current_detector(world)
        species = world.classifier(detector)
    world.choose_current(species, job=SPECIES)
    imported = world.import_card([1])
    record_run(
        world,
        covered_sequences=tuple(imported.sequences),
        model_uses=(use_of(detector),),
    )

    plan = world.service.get_inference_plan(PRACTITIONER, request_over(imported))

    (run,) = plan.runs
    rate = world.run_views.seconds_per_medium
    assert (run.sequences_to_classify, run.estimated_time) == (1, dt.timedelta(seconds=rate))


def _nothing_chosen() -> InferenceRequest:
    return InferenceRequest.model_validate(
        {
            "scope": {"cards": [], "deployments": [], "survey": None, "batches": []},
            "named_model": None,
        },
        strict=False,
    )


def _proposal(model: ModelId) -> TrackProposalView:
    return TrackProposalView(
        track=TrackId(uuid.uuid4()),
        field=OBSERVATION_TYPE,
        value="animal",
        probability=0.5,
        models=frozenset({model}),
    )


def test_the_active_runs_follow_the_times_of_their_records(world: ModelsWorld) -> None:
    later = record_run(world, state=InferenceRunState.RUNNING)
    # The second run's record arrives last and was made a day before, on a computer offline.
    world.clock = FakeClock(START - dt.timedelta(days=1))
    earlier = record_run(world, state=InferenceRunState.RUNNING)

    active = world.service.list_active_inference_runs(PRACTITIONER)

    assert [run.inference_run for run in active] == [earlier, later]


def test_a_species_model_holds_no_result_of_a_run_that_only_names_it(world: ModelsWorld) -> None:
    species = world.classifier(current_detector(world))
    world.choose_current(species, job=SPECIES)
    imported = world.import_card([1])
    record_run(
        world,
        covered_sequences=tuple(imported.sequences),
        model_uses=(use_of(species, threshold=None),),
    )

    found = world.service.list_existing_results(PRACTITIONER, request_over(imported))

    assert found == []


def test_a_filter_by_card_reaches_a_run_that_chose_its_deployment(world: ModelsWorld) -> None:
    card, deployment = CardId(uuid.uuid4()), DeploymentId(uuid.uuid4())
    sequences = new_sequences(2)
    world.scopes.cards[card] = sequences[:1]
    world.run_views.deployments[deployment] = "ZZZ01"
    for chosen, covered in ((deployment, sequences[:1]), (deployment, sequences[1:])):
        record_run(world, cards=(), deployments=(chosen,), covered_sequences=covered)
    coverage = RunCoverage(card=card, deployments=frozenset(), survey=None, batches=frozenset())

    rows = world.service.list_inference_runs(
        PRACTITIONER, KEY, coverage, None, None, failed_included=False
    )

    assert len(rows) == 1


@pytest.mark.parametrize(
    "state", [InferenceRunState.FINISHED, InferenceRunState.RUNNING, InferenceRunState.FAILED]
)
def test_a_row_gives_duration_progress_and_proposals_only_where_they_apply(
    world: ModelsWorld, state: InferenceRunState
) -> None:
    card = world.import_card([1]).card
    world.run_views.cards[card] = "ZZZ01_R1"
    run = record_run(world, state=state, cards=(card,), sent_sequences=new_sequences(3))
    end = world.clock.now()
    _shell(world, run)
    world.run_views.proposals[run] = {new_sequences(1)[0]: []}

    (row,) = world.service.list_inference_runs(
        PRACTITIONER, KEY, None, None, None, failed_included=True
    )

    finished = state is InferenceRunState.FINISHED
    duration = dt.timedelta(minutes=9) if finished else None
    assert (row.duration, row.sequences_with_proposals) == (duration, int(finished))
    running = RunProgress(sequences_done=1, sequences_to_run=3, estimated_end=end)
    assert row.progress == (running if state is InferenceRunState.RUNNING else None)


def test_a_sequence_on_a_card_and_in_a_batch_is_counted_once(world: ModelsWorld) -> None:
    imported = world.import_card([1])
    batch = BatchId(uuid.uuid4())
    world.scopes.batches[batch] = tuple(imported.sequences)
    scope = request_over(imported).scope.model_copy(update={"batches": frozenset({batch})})

    room = world.service.get_room_for_run(
        PRACTITIONER, InferenceRequest(scope=scope, named_model=None)
    )

    assert room.media_needed == 1.0


def test_a_result_counts_from_the_arrival_of_the_record_that_finished_its_run(
    world: ModelsWorld,
) -> None:
    detector = current_detector(world)
    (sequence,) = new_sequences(1)
    here, offline = CardId(uuid.uuid4()), CardId(uuid.uuid4())
    world.run_views.cards.update({here: "ZZZ01_R1", offline: "ZZZ02_R1"})
    result = {"covered_sequences": (sequence,), "model_uses": (use_of(detector),)}
    world.arrive()
    run = record_run(world, state=InferenceRunState.RUNNING, cards=(here,))
    record_run(world, id=run, cards=(here,), **result)
    # The other computer made its run a day earlier, offline, and its file arrives later.
    world.clock = FakeClock(START - dt.timedelta(days=1))
    record_run(world, cards=(offline,), **result)
    started, finished, made_offline = world.outbox.waiting.records()

    # The file of the record that started the first run arrives last.
    _land(world, finished, made_offline, started)

    not_used = {row.name: row.sequences_not_used for row in _rows(world)}
    assert not_used == {"ZZZ01_R1": 0, "ZZZ02_R1": 1}


def test_a_named_model_takes_the_current_ones_place_in_the_plan_and_its_results(
    world: ModelsWorld,
) -> None:
    detector = current_detector(world)
    named = world.detector("A second detector", "large")
    imported = world.import_card([1, 1])
    first, second = imported.sequences
    record_run(world, covered_sequences=(first, second), model_uses=(use_of(detector),))
    record_run(world, covered_sequences=(first,), model_uses=(use_of(named, ModelUseRole.NAMED),))
    request = request_over(imported).model_copy(update={"named_model": named})

    plan = world.service.get_inference_plan(PRACTITIONER, request)
    found = world.service.list_existing_results(PRACTITIONER, request)

    (run,) = plan.runs
    planned = [(model.model, model.role) for model in run.models]
    assert (planned, run.sequences_to_classify) == ([(named, ModelUseRole.NAMED)], 1)
    assert [(each.sequence, each.model) for each in found] == [(first, named)]


def test_the_active_runs_are_those_that_have_not_ended(world: ModelsWorld) -> None:
    going = {
        record_run(world, state=state)
        for state in (
            InferenceRunState.QUEUED,
            InferenceRunState.RUNNING,
            InferenceRunState.WAITING_FOR_ROOM,
            InferenceRunState.OUT_ON_AN_HPC,
            InferenceRunState.INTERRUPTED,
        )
    }
    record_run(world, state=InferenceRunState.FINISHED)
    record_run(world, state=InferenceRunState.FAILED)

    active = world.service.list_active_inference_runs(PRACTITIONER)

    assert {run.inference_run for run in active} == going


def test_the_count_of_failed_runs_narrows_to_a_model_and_a_period(world: ModelsWorld) -> None:
    detector = current_detector(world)
    other = world.detector("A second detector", "large")
    for day, model in ((12, detector), (13, other)):
        start = dt.datetime(2026, 10, day, 9, tzinfo=dt.UTC)
        record_run(
            world,
            state=InferenceRunState.FAILED,
            started_at=start,
            ended_at=start + dt.timedelta(hours=1),
            model_uses=(use_of(model),),
        )
    october_13 = Period(start=dt.date(2026, 10, 13), end=dt.date(2026, 10, 13))

    counted = [
        world.service.count_failed_inference_runs(PRACTITIONER, None, model, period)
        for model, period in ((detector, None), (None, october_13), (detector, october_13))
    ]

    assert counted == [1, 1, 0]


def test_the_room_and_the_earlier_results_read_every_batch_of_a_scope(world: ModelsWorld) -> None:
    detector = current_detector(world)
    sequences = new_sequences(2)
    batches = {BatchId(uuid.uuid4()): (sequence,) for sequence in sequences}
    world.scopes.batches.update(batches)
    record_run(world, covered_sequences=sequences, model_uses=(use_of(detector),))
    scope = EMPTY_SCOPE.model_copy(update={"batches": frozenset(batches)})
    request = InferenceRequest(scope=scope, named_model=None)

    room = world.service.get_room_for_run(PRACTITIONER, request)
    found = world.service.list_existing_results(PRACTITIONER, request)

    assert room.media_needed == 2.0
    assert {each.sequence for each in found} == set(sequences)
