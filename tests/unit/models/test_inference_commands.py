"""Tests of the commands that start, cancel and retry inference runs and recompute proposals.

Each test arranges a current detector and an imported card in its own folder, acts through the
service of Models and datasets, and asserts on the records, the job sheets that the fake worker
received, the rows of the module's file and the shell's list of background work (UC-33, UC-02
V16). The fake worker runs no model: a test feeds the results that a worker would send.
"""

import json
import uuid
from collections import Counter
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import pytest

from pacha.models.errors import InferenceRunNotCancellable, ModelWeightsDeleted
from pacha.models.run_bodies import InferenceRunBody, ProposalBody
from pacha.models.runs import run_detector
from pacha.models.service import Models
from pacha.models.store import ModelStore
from pacha.models.worker_messages import (
    BoxRanking,
    Detected,
    DetectedBox,
    Ended,
    JobKind,
    JobOutcome,
    JobSheet,
    RankedCategory,
)
from pacha.shared_kernel.dtos import (
    Box,
    InferenceRequest,
    InferenceScope,
    RecomputeSettings,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelState,
    ModelUseRole,
    StopReason,
    TaskState,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    InferenceRunId,
    MediaId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.work import HardwareUse
from tests.support.classification import ImportedCard
from tests.support.inference import (
    EMPTY_SCOPE,
    current_detector,
    interrupt,
    interrupted_run,
    only_run,
    request_over,
    request_over_batches,
    run_column,
    runs,
    uses_of,
)
from tests.support.models import EXPERT, PRACTITIONER, SPECIES, ModelsWorld
from tests.support.run_line import current_model, task_of

if TYPE_CHECKING:
    from pydantic import JsonValue

_BOX = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4), category=0, score=0.9
)


def _bodies(world: ModelsWorld) -> list[InferenceRunBody]:
    return [
        InferenceRunBody.model_validate_json(json.dumps(record.body))
        for record in world.outbox.waiting.made
        if record.type == "InferenceRun"
    ]


def _proposals(world: ModelsWorld) -> list[ProposalBody]:
    return [
        ProposalBody.model_validate_json(json.dumps(record.body))
        for record in world.outbox.waiting.made
        if record.type == "Proposal"
    ]


def _detect(world: ModelsWorld, sheet: JobSheet, *positions: int) -> None:
    for position in positions:
        world.runs.receive(
            Detected(subject=sheet.subject, medium=sheet.media_paths[position], boxes=(_BOX,))
        )
    world.runs.deliver()


def _end(world: ModelsWorld, sheet: JobSheet, outcome: JobOutcome = JobOutcome.FINISHED) -> None:
    world.runs.receive(Ended(subject=sheet.subject, outcome=outcome))
    world.runs.deliver()


def _started(world: ModelsWorld, sizes: list[int]) -> tuple[ImportedCard, InferenceRunId]:
    current_detector(world)
    imported = world.import_card(sizes)
    world.service.start_inference_run(PRACTITIONER, request_over(imported))
    return imported, only_run(world)


def _journal(world: ModelsWorld, run: InferenceRunId) -> Path:
    return world.folder / "journals" / f"{run}.jsonl"


def test_a_run_over_a_card_names_what_it_covers_and_sends_one_sheet(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported, run = _started(world, [2, 1])

        (sheet,) = world.worker.submitted
        (body,) = _bodies(world)
        assert (sheet.kind, sheet.subject, len(sheet.media_paths)) == (
            JobKind.INFERENCE,
            str(run),
            3,
        )
        assert sheet.settings.lowest_score == pytest.approx(0.05)
        assert not sheet.settings.brighter_copy
        assert body.state is InferenceRunState.RUNNING
        assert (body.started_by, body.cards, body.batch) == (PRACTITIONER, (imported.card,), None)
        assert set(body.sent_sequences) == set(imported.sequences)
        assert body.uses_usual_settings
        assert not body.uses_brighter_copy
        (task,) = world.tasks()
        assert task.state is TaskState.RUNNING


def test_two_batches_make_two_runs_and_the_second_waits_for_the_hardware(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1, 1, 1])

        world.service.start_inference_run(PRACTITIONER, request_over_batches(world, imported))

        waiting, running = sorted(_bodies(world), key=lambda body: body.state.value)
        assert (waiting.state, running.state) == (
            InferenceRunState.QUEUED,
            InferenceRunState.RUNNING,
        )
        assert waiting.started_at is None
        (sheet,) = world.worker.submitted
        assert sheet.subject == str(running.id)

        _detect(world, sheet, 0)
        _end(world, sheet)

        assert [sent.subject for sent in world.worker.submitted] == [
            str(running.id),
            str(waiting.id),
        ]
        assert _bodies(world)[-1].state is InferenceRunState.RUNNING
        assert _bodies(world)[-1].id == waiting.id


def test_a_named_species_model_runs_in_place_of_the_current_one_beside_the_comparison(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        current = world.classifier(detector, "PACHA-Andes")
        comparison = world.classifier(detector, "SpeciesNet")
        named = world.classifier(detector, "PACHA-Andes v4")
        world.set_state(named, ModelState.ACCEPTED)
        world.choose_current(current, job=SPECIES, comparison=comparison)
        imported = world.import_card([1])
        request = InferenceRequest(scope=request_over(imported).scope, named_model=named)

        world.service.start_inference_run(PRACTITIONER, request)

        roles = {model: role for model, role, *_ in uses_of(world, only_run(world))}
        assert roles == {
            str(detector): "current",
            str(named): "named",
            str(comparison): "comparison",
        }
        assert len(world.worker.submitted) == 1


def test_a_model_whose_weights_were_deleted_stops_the_start_and_records_nothing(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        comparison = world.classifier(detector)
        world.choose_current(comparison, job=SPECIES)
        imported = world.import_card([1])
        world.retire_weights(comparison)
        before = world.snapshot()

        with pytest.raises(ModelWeightsDeleted):
            world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert world.snapshot() == before
        assert not world.worker.submitted


def test_a_run_leaves_out_the_sequences_that_hold_the_usual_result(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        current_detector(world)
        imported = world.import_card([1, 1, 1])
        first = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(
                update={"batches": frozenset({_batch(world, imported, 2)})}
            ),
            named_model=None,
        )
        world.service.start_inference_run(PRACTITIONER, first)
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0, 1)
        _end(world, sheet)

        world.service.start_inference_run(PRACTITIONER, request_over(imported))

        second = world.worker.submitted[1]
        assert len(second.media_paths) == 1
        assert second.media_paths[0] not in sheet.media_paths


def _batch(world: ModelsWorld, imported: ImportedCard, count: int) -> BatchId:
    batch = BatchId(uuid.uuid4())
    world.scopes.batches[batch] = tuple(imported.sequences[:count])
    return batch


def test_a_scope_whose_sequences_all_hold_the_usual_result_is_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        imported, _ = _started(world, [1, 1])
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0, 1)
        _end(world, sheet)
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match="no sequence to classify"):
            world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert world.snapshot() == before


def test_a_start_over_a_batch_and_a_card_leaves_out_what_the_card_holds(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        current_detector(world)
        lacking, held = world.import_card([1]), world.import_card([1])
        _finish_over(world, request_over(held))
        batches = frozenset({_batch(world, lacking, 1)})
        scope = EMPTY_SCOPE.model_copy(update={"batches": batches, "cards": frozenset({held.card})})

        world.service.start_inference_run(
            PRACTITIONER, InferenceRequest(scope=scope, named_model=None)
        )

        # The run over the held card and the new run over the batch, and none over the card again.
        assert len(runs(world)) == 2


def _finish_over(world: ModelsWorld, request: InferenceRequest) -> JobSheet:
    """Start a run, let the worker give boxes on every medium it was sent, and end the run."""
    world.service.start_inference_run(PRACTITIONER, request)
    sheet = world.worker.submitted[-1]
    _detect(world, sheet, *range(len(sheet.media_paths)))
    _end(world, sheet)
    return sheet


def _classify_over(world: ModelsWorld, request: InferenceRequest) -> JobSheet:
    """Start a run, let the worker name an animal in a box of every medium, and end the run."""
    world.service.start_inference_run(PRACTITIONER, request)
    sheet = world.worker.submitted[-1]
    named = RankedCategory(category="animal", probability=0.9)
    ranking = BoxRanking(classifier=0, field=SPECIES, categories=(named,))
    box = _BOX.model_copy(update={"rankings": (ranking,)})
    for medium in sheet.media_paths:
        world.runs.receive(Detected(subject=sheet.subject, medium=medium, boxes=(box,)))
    _end(world, sheet)
    return sheet


def test_a_species_model_gains_its_usual_result_once_the_worker_ran_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        species = world.classifier(detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)
        imported = world.import_card([1, 1])

        _finish_over(world, request_over(imported))

        store = ModelStore(world.own)
        assert store.usual_results(detector, detector) == frozenset(imported.sequences)
        assert store.usual_results(species, detector) == frozenset(imported.sequences)


def test_a_new_species_model_has_the_detector_read_again_and_records_only_missing_results(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = current_detector(world)
        imported = world.import_card([1, 1, 1])
        first = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(
                update={"batches": frozenset({_batch(world, imported, 2)})}
            ),
            named_model=None,
        )
        _finish_over(world, first)
        species = world.classifier(detector, "PACHA-Andes")
        world.choose_current(species, job=SPECIES)

        second = _classify_over(world, request_over(imported))

        assert len(second.media_paths) == 3
        later = Counter(body.proposed_by for body in _proposals(world)[2:])
        assert later == {detector: 1, species: 3}
        assert ModelStore(world.own).usual_results(species, detector) == frozenset(
            imported.sequences
        )


def test_a_comparison_detector_runs_no_job_and_holds_no_usual_result(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = world.detector()
        other = world.detector("Second detector", size="other")
        world.choose_current(detector, comparison=other)
        imported = world.import_card([1])

        sheet = _finish_over(world, request_over(imported))

        store = ModelStore(world.own)
        assert sheet.kind is JobKind.INFERENCE
        assert store.usual_results(detector, detector) == frozenset(imported.sequences)
        assert store.usual_results(other, detector) == frozenset()


def test_of_two_current_detectors_the_one_with_the_lowest_identifier_runs(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = world.detector()
        second = world.detector("Second detector", size="other")
        world.choose_current(first)
        world.choose_current(second, job=SPECIES)
        imported = world.import_card([1])
        running = run_detector((model, ModelUseRole.CURRENT) for model in (first, second))
        assert running is not None

        _finish_over(world, request_over(imported))

        store = ModelStore(world.own)
        (waiting,) = {first, second} - {running}
        assert store.usual_results(running, running) == frozenset(imported.sequences)
        assert store.usual_results(waiting, running) == frozenset()


def test_a_recompute_never_counts_as_the_usual_result(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        current_detector(world)
        imported = world.import_card([1, 1])
        world.service.recompute_proposals(
            PRACTITIONER,
            imported.sequences[0],
            RecomputeSettings(detection_threshold=0.1, brighter_copy=False),
        )
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0)
        _end(world, sheet)

        world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert len(world.worker.submitted[1].media_paths) == 2


def test_a_scope_with_no_copy_in_the_store_makes_no_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        for copy in world.store.rglob("*.JPG"):
            copy.unlink()
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match="no sequence to classify"):
            world.service.start_inference_run(PRACTITIONER, request_over(imported))

        assert world.snapshot() == before


def test_deployments_and_a_survey_name_what_a_run_without_a_batch_covers(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        deployment, survey = DeploymentId(uuid.uuid4()), SurveyId(uuid.uuid4())
        world.scopes.deployments[deployment] = (imported.card,)
        world.scopes.surveys[survey] = (deployment,)
        scope = InferenceScope(
            cards=frozenset(),
            deployments=frozenset({deployment}),
            survey=survey,
            batches=frozenset(),
        )

        world.service.start_inference_run(
            PRACTITIONER, InferenceRequest(scope=scope, named_model=None)
        )

        (body,) = _bodies(world)
        assert (body.deployments, body.survey, body.batch) == ((deployment,), survey, None)
        run = only_run(world)
        assert run_column(world, run, "survey") == str(survey)
        assert run_column(world, run, "deployments") == json.dumps([str(deployment)])


def test_cancelling_a_running_run_stops_the_worker_and_writes_no_proposal(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, run = _started(world, [2, 1])
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0)
        assert _journal(world, run).is_file()

        world.service.cancel_inference_run(PRACTITIONER, run)
        _detect(world, sheet, 1)
        # The medium that the worker had in hand counts no more, so no file keeps its boxes.
        assert not _journal(world, run).exists()
        _end(world, sheet, JobOutcome.STOPPED)

        assert world.worker.stopped == [run]
        ended = [body for body in _bodies(world) if body.state is InferenceRunState.FAILED]
        assert [(body.stop_reason, body.covered_sequences) for body in ended] == [
            (StopReason.CANCELLED, ())
        ]
        assert not _proposals(world)
        assert run_column(world, run, "state") == "Failed"
        (task,) = world.tasks()
        assert task.state is TaskState.CANCELLED


def test_the_cancelled_runs_end_record_is_signed_by_the_person_who_cancelled(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, run = _started(world, [1])

        world.service.cancel_inference_run(EXPERT, run)

        authors = [r.author for r in world.outbox.waiting.made if r.type == "InferenceRun"]
        assert authors == [PRACTITIONER, EXPERT]


def test_cancelling_the_run_that_holds_the_hardware_lets_the_next_one_start(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        request = request_over_batches(world, world.import_card([1, 1]))
        world.service.start_inference_run(PRACTITIONER, request)
        (first,) = [InferenceRunId(uuid.UUID(b.id.hex)) for b in _bodies(world) if b.started_at]
        sheet = world.worker.submitted[0]

        world.service.cancel_inference_run(PRACTITIONER, first)
        assert len(world.worker.submitted) == 1
        _end(world, sheet, JobOutcome.STOPPED)

        assert len(world.worker.submitted) == 2
        assert world.worker.submitted[1].subject != sheet.subject
        assert _bodies(world)[-1].state is InferenceRunState.RUNNING


def test_cancelling_a_run_that_waits_takes_it_out_of_the_line(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.service.start_inference_run(
            PRACTITIONER, request_over_batches(world, world.import_card([1, 1]))
        )
        (waiting,) = [b for b in _bodies(world) if b.started_at is None]
        sheet = world.worker.submitted[0]

        world.service.cancel_inference_run(PRACTITIONER, InferenceRunId(waiting.id))
        _end(world, sheet)

        assert len(world.worker.submitted) == 1
        assert run_column(world, InferenceRunId(waiting.id), "state") == "Failed"
        assert run_column(world, InferenceRunId(waiting.id), "period") is None


@pytest.mark.parametrize(
    ("ended", "state"),
    [
        (Ended(subject="", outcome=JobOutcome.FINISHED), InferenceRunState.FINISHED),
        (
            Ended(subject="", outcome=JobOutcome.FAILED, reason="out of memory"),
            InferenceRunState.FAILED,
        ),
    ],
)
def test_a_run_that_ended_cannot_be_cancelled(
    tmp_path: Path, ended: Ended, state: InferenceRunState
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, run = _started(world, [1])
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0)
        world.runs.receive(ended.model_copy(update={"subject": sheet.subject}))
        world.runs.deliver()
        assert run_column(world, run, "state") == state.value
        before = world.snapshot()

        with pytest.raises(InferenceRunNotCancellable):
            world.service.cancel_inference_run(PRACTITIONER, run)

        assert world.snapshot() == before


@pytest.mark.parametrize(
    "act", [Models.cancel_inference_run, Models.retry_inference_run], ids=["cancel", "retry"]
)
def test_a_run_that_the_store_lacks_names_nothing(
    tmp_path: Path, act: Callable[[Models, PersonId, InferenceRunId], None]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _started(world, [1])
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            act(world.service, PRACTITIONER, InferenceRunId(uuid.UUID(int=0x404)))

        assert world.snapshot() == before


def test_cancelling_an_interrupted_run_writes_its_end(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        run = interrupted_run(world, world.import_card([1]), detector)

        world.service.cancel_inference_run(PRACTITIONER, run)

        assert run_column(world, run, "state") == "Failed"
        assert run_column(world, run, "stop_reason") == StopReason.CANCELLED.value
        assert '"end":null' not in str(run_column(world, run, "period"))
        assert not world.worker.stopped


def _interrupted_after(world: ModelsWorld, sizes: list[int], finished: int) -> InferenceRunId:
    """Start a run over a card, let the worker finish some media, then cut the power."""
    _, run = _started(world, sizes)
    _detect(world, world.worker.submitted[0], *range(finished))
    interrupt(world, run)
    world.restart()
    return run


def test_a_retry_continues_after_the_last_medium_and_keeps_the_earlier_boxes(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1, 1], finished=2)

        world.service.retry_inference_run(PRACTITIONER, run)

        first, resumed = world.worker.submitted
        assert (resumed.kind, resumed.subject) == (JobKind.RESUME, str(run))
        assert resumed.media_paths == first.media_paths[2:]
        assert resumed.settings.resume_after is None
        latest = _bodies(world)[-1]
        assert (latest.state, latest.stop_reason) == (InferenceRunState.RUNNING, None)
        _detect(world, resumed, 0)
        _end(world, resumed)
        assert len(_proposals(world)) == 3
        assert len(_bodies(world)[-1].covered_sequences) == 3
        assert run_column(world, run, "state") == "Finished"
        assert not _journal(world, run).exists()


def test_a_retry_without_a_journal_starts_at_the_first_medium(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1], finished=1)
        _journal(world, run).unlink()

        world.service.retry_inference_run(PRACTITIONER, run)

        first, resumed = world.worker.submitted
        assert resumed.media_paths == first.media_paths
        assert resumed.settings.resume_after is None


@pytest.mark.parametrize(
    "half_line",
    [b'{"message": "detected", "subj', '{"message": "detected", "medium": "/José'.encode()[:-1]],
    ids=["between characters", "inside a character"],
)
def test_a_run_that_is_cut_twice_scores_no_finished_medium_again(
    tmp_path: Path, half_line: bytes
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1, 1, 1, 1], finished=2)
        with _journal(world, run).open("ab") as journal:
            journal.write(half_line)
        world.service.retry_inference_run(PRACTITIONER, run)
        first, resumed = world.worker.submitted
        _detect(world, resumed, 0)
        interrupt(world, run)
        world.restart()

        world.service.retry_inference_run(PRACTITIONER, run)

        assert world.worker.submitted[-1].media_paths == first.media_paths[3:]


def _join_medium(world: ModelsWorld, imported: ImportedCard, sequence: SequenceId) -> MediaId:
    """Add a medium to a sequence, with a path that sorts between its first and second media.

    A second import of the card gives a sequence a medium that the first import lacked (UC-14
    V1), and the path of that medium may sort anywhere among the paths of the sequence's media.
    """
    ((first,), *_) = world.rows(
        "SELECT store_path FROM imported_medium WHERE sequence = ? ORDER BY store_path",
        str(sequence),
    )
    path = PurePosixPath(str(first))
    added = path.with_name(f"{path.stem}a{path.suffix}")
    (world.store / added).write_bytes(b"invented photo")
    medium = MediaId(uuid.uuid4())
    body: dict[str, JsonValue] = {
        "id": str(medium),
        "card": str(imported.card),
        "sequence": str(sequence),
        "store_path": added.as_posix(),
        "file_name": added.name,
        "fingerprint": str(medium).replace("-", "") * 2,
    }
    world.outbox.append(world.record("CardMedium", body))
    return medium


def test_a_retry_scores_a_medium_that_joined_a_sequence_after_the_cut(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported, run = _started(world, [2, 1])
        first = world.worker.submitted[0]
        _detect(world, first, 0, 1)
        interrupt(world, run)
        world.restart()
        joined = _join_medium(world, imported, imported.sequences[0])

        world.service.retry_inference_run(PRACTITIONER, run)

        resumed = world.worker.submitted[-1]
        (added,) = [path for path in resumed.media_paths if path not in first.media_paths]
        assert resumed.media_paths == (added, first.media_paths[2])
        _detect(world, resumed, 0, 1)
        _end(world, resumed)
        seen = {proposal.sequence: proposal for proposal in _proposals(world)}
        boxed = sorted(box.medium for box in seen[imported.sequences[0]].boxes)
        assert boxed == sorted([*imported.media[imported.sequences[0]], joined])


def test_a_retry_keeps_the_first_result_of_a_medium_that_the_journal_holds_twice(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported, run = _started(world, [1, 1])
        _detect(world, world.worker.submitted[0], 0)
        interrupt(world, run)
        world.restart()
        with _journal(world, run).open("a", encoding="utf-8") as journal:
            journal.write(_journal(world, run).read_text(encoding="utf-8").replace("0.9", "0.5"))

        world.service.retry_inference_run(PRACTITIONER, run)

        resumed = world.worker.submitted[-1]
        _detect(world, resumed, 0)
        _end(world, resumed)
        seen = {proposal.sequence: proposal for proposal in _proposals(world)}
        assert [box.score for box in seen[imported.sequences[0]].boxes] == [0.9]


def test_a_retry_whose_journal_holds_every_medium_sends_none_and_still_ends_the_run(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1], finished=2)

        world.service.retry_inference_run(PRACTITIONER, run)

        resumed = world.worker.submitted[-1]
        assert resumed.media_paths == ()
        _end(world, resumed)
        assert len(_proposals(world)) == 2
        assert run_column(world, run, "state") == "Finished"


def test_a_retry_behind_a_run_that_holds_the_hardware_waits_queued(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1], finished=1)
        imported = world.import_card([1])
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        holder = world.worker.submitted[-1]

        world.service.retry_inference_run(PRACTITIONER, run)

        assert run_column(world, run, "state") == "Queued"
        assert world.worker.submitted[-1] is holder
        _end(world, holder)
        assert world.worker.submitted[-1].subject == str(run)
        assert run_column(world, run, "state") == "Running"


def test_only_an_interrupted_run_is_retried(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, run = _started(world, [1])
        before = world.snapshot()

        with pytest.raises(ValueError, match="only an Interrupted run"):
            world.service.retry_inference_run(PRACTITIONER, run)

        assert world.snapshot() == before


def test_a_recompute_runs_ahead_of_the_run_that_holds_the_hardware(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported, holder = _started(world, [2, 1])

        world.service.recompute_proposals(
            EXPERT,
            imported.sequences[1],
            RecomputeSettings(detection_threshold=None, brighter_copy=True),
        )

        held, quick = world.worker.submitted
        assert held.subject == str(holder)
        assert (quick.kind, len(quick.media_paths), quick.settings.brighter_copy) == (
            JobKind.RECOMPUTE,
            1,
            True,
        )
        recompute = next(run for run in runs(world) if run != holder)
        assert run_column(world, recompute, "state") == "Running"
        assert run_column(world, recompute, "started_by") == str(EXPERT)
        assert run_column(world, recompute, "uses_usual_settings") == 0
        assert run_column(world, holder, "uses_usual_settings") == 1
        assert [task_of(world, run).hardware for run in (holder, recompute)] == [
            HardwareUse.LONG_RUN,
            HardwareUse.QUICK_REQUEST,
        ]

        _detect(world, quick, 0)
        _end(world, quick)

        # The recompute ends while the long run still works (S7 of D-1061).
        assert run_column(world, recompute, "state") == "Finished"
        assert task_of(world, recompute).state is TaskState.FINISHED
        assert run_column(world, holder, "state") == "Running"


@pytest.mark.parametrize(
    ("threshold", "lowest"),
    [(0.5, 0.05), (0.05, 0.05), (0.01, 0.01), (None, 0.05)],
)
def test_a_recompute_asks_the_worker_for_every_box_down_to_its_threshold(
    tmp_path: Path, threshold: float | None, lowest: float
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])

        world.service.recompute_proposals(
            PRACTITIONER,
            imported.sequences[0],
            RecomputeSettings(detection_threshold=threshold, brighter_copy=False),
        )

        assert world.worker.submitted[0].settings.lowest_score == pytest.approx(lowest)


def test_a_run_with_the_usual_settings_keeps_the_models_own_floor(tmp_path: Path) -> None:
    # Only a recompute asks for boxes under the model's floor of 0.05 (UC-02 V16); the
    # detector's threshold of 0.01 then decides which boxes of a usual run become proposals.
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world, threshold=0.01)

        world.service.start_inference_run(PRACTITIONER, request_over(world.import_card([1])))

        assert world.worker.submitted[0].settings.lowest_score == pytest.approx(0.05)


def test_a_retried_recompute_asks_the_worker_down_to_the_same_threshold(tmp_path: Path) -> None:
    # A retry under the usual floor would drop the boxes that the person asked to see (UC-02 V16).
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        world.service.recompute_proposals(
            PRACTITIONER,
            imported.sequences[0],
            RecomputeSettings(detection_threshold=0.01, brighter_copy=True),
        )
        run = only_run(world)
        interrupt(world, run)
        world.restart()

        world.service.retry_inference_run(PRACTITIONER, run)

        asked, resumed = (sheet.settings for sheet in world.worker.submitted)
        assert (resumed.lowest_score, resumed.brighter_copy) == (asked.lowest_score, True)


def test_a_recompute_keeps_the_threshold_it_was_asked_with_or_the_detectors_own(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world, threshold=0.2)
        imported = world.import_card([1, 1])
        for sequence, threshold in ((imported.sequences[0], 0.1), (imported.sequences[1], None)):
            world.service.recompute_proposals(
                PRACTITIONER,
                sequence,
                RecomputeSettings(detection_threshold=threshold, brighter_copy=False),
            )

        kept = {
            use[3] for run in runs(world) for use in uses_of(world, run) if use[0] == str(detector)
        }
        assert kept == {0.1, 0.2}
        assert all(
            use[1] == ModelUseRole.CURRENT.value
            for run in runs(world)
            for use in uses_of(world, run)
        )


def test_a_recompute_writes_proposals_that_name_its_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        world.service.recompute_proposals(
            PRACTITIONER,
            imported.sequences[0],
            RecomputeSettings(detection_threshold=0.1, brighter_copy=False),
        )
        sheet = world.worker.submitted[0]
        _detect(world, sheet, 0)

        _end(world, sheet)

        (proposal,) = _proposals(world)
        assert str(proposal.inference_run) == sheet.subject
        assert proposal.sequence == imported.sequences[0]


def test_a_recompute_of_a_sequence_with_no_copy_here_is_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        for copy in world.store.rglob("*.JPG"):
            copy.unlink()
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError, match="no medium of sequence"):
            world.service.recompute_proposals(
                PRACTITIONER,
                imported.sequences[0],
                RecomputeSettings(detection_threshold=None, brighter_copy=False),
            )

        assert world.snapshot() == before


def _lose_the_files(world: ModelsWorld) -> None:
    world.line_files.absent.add(current_model(world))


def _damage_the_files(world: ModelsWorld) -> None:
    world.line_files.damaged.add(current_model(world))


_WITHOUT_WHOLE_FILES = pytest.mark.parametrize(
    "break_the_files", [_lose_the_files, _damage_the_files], ids=["missing", "damaged"]
)


@_WITHOUT_WHOLE_FILES
def test_a_recompute_without_the_detectors_whole_files_is_refused_and_starts_nothing(
    tmp_path: Path, break_the_files: Callable[[ModelsWorld], None]
) -> None:
    # A computer that did not import the model lacks its files until the cloud brings them.
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = world.import_card([1])
        break_the_files(world)
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError, match="files of model"):
            world.service.recompute_proposals(
                PRACTITIONER,
                imported.sequences[0],
                RecomputeSettings(detection_threshold=None, brighter_copy=False),
            )

        assert world.snapshot() == before
        assert not world.tasks()


@_WITHOUT_WHOLE_FILES
def test_a_retry_without_the_detectors_whole_files_is_refused_and_changes_nothing(
    tmp_path: Path, break_the_files: Callable[[ModelsWorld], None]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_after(world, [1, 1], finished=1)
        break_the_files(world)
        before = (world.snapshot(), [(task.task, task.state) for task in world.tasks()])

        with pytest.raises(UnknownIdentifierError, match="files of model"):
            world.service.retry_inference_run(PRACTITIONER, run)

        after = (world.snapshot(), [(task.task, task.state) for task in world.tasks()])
        assert after == before
        assert _journal(world, run).exists()


def test_a_recompute_needs_a_current_detector(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported = world.import_card([1])

        with pytest.raises(UnknownIdentifierError, match="current detector"):
            world.service.recompute_proposals(
                PRACTITIONER,
                imported.sequences[0],
                RecomputeSettings(detection_threshold=None, brighter_copy=False),
            )

        assert not world.worker.submitted
