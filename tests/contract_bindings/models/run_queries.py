"""One scene of inference runs for the contract bindings of the queries on them.

A card of three sequences carries a finished run over two of them, a run that works, a failed
run, a recompute of one sequence and a run out on an HPC. Each result below is written out from
these runs, by the definition of the query's contract.
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

from pacha.models.run_ports import ShellRun
from pacha.shared_kernel.dtos import (
    ExistingResult,
    InferenceRequest,
    InferenceRunRow,
    InferenceRunSummary,
    InferenceScope,
    JobKit,
    RunCoverage,
    RunModelUsed,
    RunProgress,
    TrackProposalView,
)
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.identifiers import (
    InferenceRunId,
    ModelId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.contract_bindings.models.reads import Arguments, QueryBinding, QueryWorld
from tests.support.classification import ImportedCard
from tests.support.inference import current_detector, member_may_run, request_over, run_exists
from tests.support.models import (
    EXPERT,
    KEY,
    OBSERVATION_TYPE,
    PRACTITIONER,
    ModelsWorld,
)
from tests.support.run_views import record_run, use_of

ANNOTATOR = EXPERT
ESTIMATED_END = dt.datetime(2026, 11, 1, 12, 0, tzinfo=dt.UTC)
KIT = JobKit(script="#!/bin/bash", needs_first_sign_in=True)


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each thing the scene arranges.
class RunScene:
    """The runs of the scene and what they cover.

    Attributes:
        detector: The current detector.
        imported: The card, with its three sequences.
        finished: The finished run over the first two sequences.
        finished_at: When its record was made.
        running: The run that works over the third.
        recompute: The annotator's recompute of the first sequence.
        sent_out: The run out on an HPC.
        proposal: What the recompute proposed.
    """

    detector: ModelId
    imported: ImportedCard
    finished: InferenceRunId
    finished_at: dt.datetime
    running: InferenceRunId
    recompute: InferenceRunId
    sent_out: InferenceRunId
    proposal: TrackProposalView


def run_scene(world: ModelsWorld) -> RunScene:
    """Arrange the runs of the scene."""
    detector = current_detector(world)
    imported = world.import_card([1, 1, 1])
    first, second, third = imported.sequences
    card = frozenset({imported.card})
    world.run_views.cards[imported.card] = "ZZZ01_R1"
    world.run_views.people[PRACTITIONER] = "A practitioner"
    uses = (use_of(detector),)
    finished = record_run(
        world,
        cards=tuple(card),
        covered_sequences=(first, second),
        started_by=PRACTITIONER,
        model_uses=uses,
    )
    finished_at = world.outbox.waiting.made[-1].time
    running = record_run(
        world,
        state=InferenceRunState.RUNNING,
        cards=tuple(card),
        sent_sequences=(third,),
        model_uses=uses,
    )
    record_run(
        world,
        state=InferenceRunState.FAILED,
        stop_reason=StopReason.CANCELLED,
        cards=tuple(card),
        model_uses=uses,
    )
    recompute = record_run(
        world,
        cards=(),
        covered_sequences=(first,),
        started_by=ANNOTATOR,
        model_uses=(use_of(detector, threshold=0.1),),
        uses_usual_settings=False,
        uses_brighter_copy=True,
    )
    sent_out = record_run(
        world,
        state=InferenceRunState.OUT_ON_AN_HPC,
        cards=tuple(card),
        sent_sequences=(third,),
        started_by=PRACTITIONER,
        model_uses=uses,
    )
    proposal = TrackProposalView(
        track=TrackId(uuid.uuid4()),
        field=OBSERVATION_TYPE,
        value="animal",
        probability=0.4,
        models=frozenset({detector}),
    )
    world.run_views.proposals[finished] = {first: [proposal]}
    world.run_views.proposals[recompute] = {first: [proposal]}
    world.run_views.shell[running] = ShellRun(
        computer=KEY,
        computer_name="Laptop",
        sequences_done=0,
        estimated_end=ESTIMATED_END,
        queued_behind=None,
    )
    world.run_views.kits[sent_out] = KIT
    return RunScene(
        detector, imported, finished, finished_at, running, recompute, sent_out, proposal
    )


def summary_of(
    scene: RunScene, run: InferenceRunId, state: InferenceRunState, started_by: PersonId | None
) -> InferenceRunSummary:
    """Give the summary of a run of the scene, the shell's facts only for the running one."""
    working = run == scene.running
    return InferenceRunSummary(
        inference_run=run,
        state=state,
        covers=_card_of(scene),
        models=(scene.detector,),
        estimated_end=ESTIMATED_END if working else None,
        stop_reason=None,
        started_by=started_by,
        computer="Laptop" if working else None,
        queued_behind=None,
        waiting_for_room=False,
    )


def _card_of(scene: RunScene) -> InferenceScope:
    """Give what each run of the scene covers: its one card."""
    return InferenceScope(
        cards=frozenset({scene.imported.card}),
        deployments=frozenset(),
        survey=None,
        batches=frozenset(),
    )


def rows_of(scene: RunScene) -> list[InferenceRunRow]:
    """Give the report's rows: the listed runs that did not fail, the latest first."""
    model = RunModelUsed(
        job=OBSERVATION_TYPE,
        role=ModelUseRole.CURRENT,
        model_name="MegaDetector",
        model_version="v6",
        untested_when_run=False,
        detection_threshold=0.2,
    )
    finished = InferenceRunRow(
        inference_run=scene.finished,
        name="ZZZ01_R1",
        covers=_card_of(scene),
        started_by="A practitioner",
        models=(model,),
        made_on=scene.finished_at.date(),
        duration=dt.timedelta(minutes=9),
        progress=None,
        sequences_with_proposals=1,
        sequences_not_used=0,
        media_not_read=0,
        state=InferenceRunState.FINISHED,
        failure_reason=None,
        retry_offered=False,
        ran_on=None,
    )
    going = {"duration": None, "sequences_with_proposals": 0}
    out = finished.model_copy(
        update={
            **going,
            "inference_run": scene.sent_out,
            "state": InferenceRunState.OUT_ON_AN_HPC,
        }
    )
    working = finished.model_copy(
        update={
            **going,
            "inference_run": scene.running,
            "state": InferenceRunState.RUNNING,
            "started_by": None,
            "progress": RunProgress(
                sequences_done=0, sequences_to_run=1, estimated_end=ESTIMATED_END
            ),
        }
    )
    return [out, working, finished]


def existing_of(scene: RunScene) -> list[ExistingResult]:
    """Give the results that the finished run holds."""
    return [
        ExistingResult(sequence=sequence, model=scene.detector, made_at=scene.finished_at)
        for sequence in scene.imported.sequences[:2]
    ]


def request_of(scene: RunScene) -> InferenceRequest:
    """Ask for a run over the scene's card."""
    return request_over(scene.imported)


def first_sequence(scene: RunScene) -> SequenceId:
    """Give the sequence that the recompute covered."""
    return scene.imported.sequences[0]


def is_member(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P1: the person holds the ML practitioner or the coordinator role."""
    return member_may_run(world, arguments)


def request_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2 of a plan: every name of the request's scope exists, and it names no model."""
    request = arguments["request"]
    assert isinstance(request, InferenceRequest)
    return world.scopes.knows(request.scope) and request.named_model is None


def coverage_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P that the coverage, when given, exists."""
    covered = arguments["covered"]
    if covered is None:
        return True
    assert isinstance(covered, RunCoverage)
    return covered.card in world.scopes.cards


def model_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P that a model, when given, exists."""
    model = arguments["model"]
    return model is None or bool(world.rows("SELECT 1 FROM model WHERE id = ?", str(model)))


def run_is_known(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2 of get_inference_run: the identifier names a run."""
    return run_exists(world, arguments)


def scene_opener(
    binding: QueryBinding, world_type: type[QueryWorld] = QueryWorld
) -> Callable[[Path], contextlib.AbstractContextManager[QueryWorld]]:
    """Give the open_world of a binding, with a world of its own when the query can refuse."""

    @contextlib.contextmanager
    def open_world(folder: Path) -> Iterator[QueryWorld]:
        with ModelsWorld.open(folder) as world:
            yield world_type(world, binding)

    return open_world
