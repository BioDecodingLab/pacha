"""The arrangements that the tests of the inference runs share.

A run needs a current detector, an imported card whose media lie in the local store, and a scope
that names the card. The bindings of start_inference_run, cancel_inference_run,
retry_inference_run and recompute_proposals arrange these states here and read the run's rows.
"""

import json
import uuid
from collections.abc import Mapping

from pacha.models.run_bodies import InferenceRunBody, ModelUseBody
from pacha.shared_kernel.dtos import InferenceRequest, InferenceScope
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.identifiers import BatchId, InferenceRunId, ModelId, SequenceId
from tests.support.classification import ImportedCard
from tests.support.models import ModelsWorld

EMPTY_SCOPE = InferenceScope(
    cards=frozenset(), deployments=frozenset(), survey=None, batches=frozenset()
)


def current_detector(world: ModelsWorld, threshold: float = 0.2) -> ModelId:
    """Import a public detector and make it the current one of its job.

    Args:
        world: The world of the test.
        threshold: The detection threshold that the expert set for the detector (D-965).

    Returns:
        The detector.
    """
    detector = world.detector()
    world.choose_current(detector)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE detector SET detection_threshold = ? WHERE id = ?", (threshold, str(detector))
        )
    return detector


def change_current(world: ModelsWorld, detector: ModelId) -> None:
    """Make another detector the current one of the one job, as an expert does in UC-26.

    Args:
        world: The world of the test, which has a current detector already.
        detector: The detector that takes its place.
    """
    with world.own.transaction() as connection:
        connection.execute("UPDATE job_setting SET current_model = ?", (str(detector),))


def request_over(imported: ImportedCard) -> InferenceRequest:
    """Ask for a run over the imported card."""
    scope = EMPTY_SCOPE.model_copy(update={"cards": frozenset({imported.card})})
    return InferenceRequest(scope=scope, named_model=None)


def request_over_batches(world: ModelsWorld, imported: ImportedCard) -> InferenceRequest:
    """Ask for a run over two batches, one for each of the first two sequences of the card."""
    first, second = imported.sequences[:2]
    batches = {BatchId(uuid.uuid4()): (first,), BatchId(uuid.uuid4()): (second,)}
    world.scopes.batches.update(batches)
    scope = EMPTY_SCOPE.model_copy(update={"batches": frozenset(batches)})
    return InferenceRequest(scope=scope, named_model=None)


def runs(world: ModelsWorld) -> list[InferenceRunId]:
    """List the runs of the module's file, in the order of their identifiers."""
    rows = world.rows("SELECT id FROM inference_run ORDER BY id")
    return [InferenceRunId(uuid.UUID(str(row[0]))) for row in rows]


def only_run(world: ModelsWorld) -> InferenceRunId:
    """Give the one run of the module's file."""
    (run,) = runs(world)
    return run


def run_column(world: ModelsWorld, run: InferenceRunId, column: str) -> object:
    """Read one column of a run's row."""
    query = f"SELECT {column} FROM inference_run WHERE id = ?"  # noqa: S608  # Tests name the column.
    (row,) = world.rows(query, str(run))
    return row[0]


def interrupted_run(
    world: ModelsWorld, imported: ImportedCard, detector: ModelId
) -> InferenceRunId:
    """Record a run that a power cut stopped, which this computer's line no longer holds (E10).

    Args:
        world: The world of the test.
        imported: The card whose sequences the run was sent.
        detector: The detector that the run used.

    Returns:
        The run, in the state Interrupted.
    """
    run = InferenceRunId(uuid.uuid4())
    body = InferenceRunBody(
        id=run,
        state=InferenceRunState.INTERRUPTED,
        started_at=world.clock.now(),
        ended_at=None,
        stop_reason=StopReason.CRASH_OR_SHUTDOWN,
        media_not_read=0,
        cards=(imported.card,),
        sent_sequences=tuple(imported.sequences),
        covered_sequences=(),
        started_by=None,
        model_uses=(
            ModelUseBody(
                model=detector,
                role=ModelUseRole.CURRENT,
                untested_when_run=False,
                detection_threshold=None,
            ),
        ),
    )
    world.outbox.append(world.record("InferenceRun", json.loads(body.model_dump_json())))
    return run


def uses_of(world: ModelsWorld, run: InferenceRunId) -> set[tuple[object, ...]]:
    """List what a run's ModelUse rows keep: the model, its role, untested and its threshold."""
    rows = world.rows(
        "SELECT model, role, untested_when_run, detection_threshold FROM model_use"
        " WHERE inference_run = ?",
        str(run),
    )
    return {tuple(row) for row in rows}


def regroup_first_sequence(world: ModelsWorld, imported: ImportedCard) -> SequenceId:
    """Move the media of the card's first sequence to a new one, as a regrouping does.

    Args:
        world: The world of the test.
        imported: The card.

    Returns:
        The new sequence.
    """
    old = str(imported.sequences[0])
    new = SequenceId(uuid.uuid4())
    world.outbox.append(
        world.record("Sequence", {"id": str(new)}),
        *(
            world.record("CardMedium", {**made.body, "sequence": str(new)})
            for made in imported.records
            if made.type == "CardMedium" and made.body["sequence"] == old
        ),
        world.record("SequenceRemoval", {"id": old}),
    )
    return new


def sequences_of_card(imported: ImportedCard) -> tuple[SequenceId, ...]:
    """Give the sequences of an imported card."""
    return tuple(imported.sequences)


def interrupt(world: ModelsWorld, run: InferenceRunId) -> None:
    """Record that a power cut stopped a run, as the next start does for each run it finds working.

    The record supersedes the run's latest record and keeps everything else that it said.

    Args:
        world: The world of the test.
        run: A run that has started.
    """
    latest = [
        record
        for record in world.outbox.waiting.made
        if record.type == "InferenceRun" and record.body["id"] == str(run)
    ][-1]
    body = InferenceRunBody.model_validate_json(json.dumps(latest.body)).model_copy(
        update={"state": InferenceRunState.INTERRUPTED, "stop_reason": StopReason.CRASH_OR_SHUTDOWN}
    )
    world.outbox.append(
        world.record(
            "InferenceRun",
            json.loads(body.model_dump_json()),
        )
    )


def run_named(arguments: Mapping[str, object]) -> InferenceRunId:
    """Give the «inference_run» argument of a call."""
    run = arguments["inference_run"]
    assert isinstance(run, uuid.UUID)  # The arrangements name a run.
    return InferenceRunId(run)


def run_exists(world: ModelsWorld, arguments: Mapping[str, object]) -> bool:
    """Read the P2 of a command on one run: the run has a row."""
    return bool(world.rows("SELECT 1 FROM inference_run WHERE id = ?", str(run_named(arguments))))


def member_may_run(world: ModelsWorld, arguments: Mapping[str, object]) -> bool:
    """Read the P1 of a command of UC-33: the person is an ML practitioner or a coordinator."""
    return world.holds_role(arguments["member"], "MLPractitioner", "Coordinator")
