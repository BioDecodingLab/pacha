"""Unit tests of the cards that wait for the run after their import while another run takes them.

One detector gives a sequence one usual result, and any computer may give it (D-833, D-835). Each
test makes a run over a card that still waits, by another role of the detector, another detector or
another computer, and asks whether the look then starts the card's own run (IR18 of
docs/design/models-and-datasets.md).
"""

import dataclasses
import uuid
from pathlib import Path

import pytest

from pacha.models.run_bodies import InferenceRunBody, ModelUseBody
from pacha.shared_kernel.dtos import RecomputeSettings
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import ComputerKeyId, InferenceRunId
from tests.support.file_lock import locked
from tests.support.inference import (
    change_current,
    current_detector,
    only_run,
    request_over,
    runs,
    uses_of,
)
from tests.support.models import EXPERT, PRACTITIONER, ModelsWorld
from tests.support.run_line import detect, end, run_lines


def test_a_card_that_waits_for_its_weights_gets_its_run_after_a_run_of_another_kind(
    tmp_path: Path,
) -> None:
    # Neither a recompute nor a run of another detector gives a card its usual proposals, so the
    # card stays owed the run of the current detector (D-833, D-835).
    with ModelsWorld.open(tmp_path) as world:
        current = current_detector(world)
        other = world.detector("Other detector", size="MDV6-yolov9-c")
        imported = world.import_card([1, 1])
        settings = RecomputeSettings(detection_threshold=0.1, brighter_copy=False)
        world.service.recompute_proposals(EXPERT, imported.sequences[0], settings)
        world.line_files.absent.add(current)
        named = request_over(imported).model_copy(update={"named_model": other})
        world.service.start_inference_run(PRACTITIONER, named)
        before = set(runs(world))
        assert not world.runs.start_owed()

        world.line_files.absent.clear()
        (run,) = world.runs.start_owed()

        assert set(runs(world)) - before == {run}
        assert {use[0] for use in uses_of(world, run)} == {str(current)}
        sent = InferenceRunBody.model_validate_json(run_lines(world)[-1]).sent_sequences
        assert sent == tuple(sorted(imported.sequences, key=str))


@pytest.mark.parametrize("ended", [True, False], ids=["finished", "at work"])
def test_a_card_gets_no_second_run_of_a_named_detector_that_became_the_current_one(
    tmp_path: Path,
    ended: bool,  # noqa: FBT001  # A case of the parametrization.
) -> None:
    # One detector gives a sequence one usual result, whichever role it had (D-833, D-835).
    with ModelsWorld.open(tmp_path) as world:
        world.line_files.absent.add(current_detector(world))
        other = world.detector("Other detector", size="MDV6-yolov9-c")
        imported = world.import_card([1, 1])
        named = request_over(imported).model_copy(update={"named_model": other})
        world.service.start_inference_run(PRACTITIONER, named)
        assert not world.runs.start_owed()
        if ended:
            detect(world, world.worker.submitted[0], 2)
            end(world, world.worker.submitted[0])

        change_current(world, other)

        assert not world.runs.start_owed()
        assert len(runs(world)) == 1


def test_a_card_gets_its_run_while_the_worker_still_stops_a_cancelled_run_of_its_detector(
    tmp_path: Path,
) -> None:
    # The cancelled run writes no proposal, so it gives the card nothing (UC-33 V3, D-835).
    with ModelsWorld.open(tmp_path) as world:
        world.line_files.absent.add(current_detector(world))
        other = world.detector("Other detector", size="MDV6-yolov9-c")
        imported = world.import_card([1])
        named = request_over(imported).model_copy(update={"named_model": other})
        world.service.start_inference_run(PRACTITIONER, named)
        world.service.cancel_inference_run(PRACTITIONER, only_run(world))
        change_current(world, other)

        assert len(world.runs.start_owed()) == 1


def test_a_card_gets_no_run_beside_one_that_a_person_started_behind_a_lock(tmp_path: Path) -> None:
    # The weights arrive after the card, and she starts its run while no row can tell of it.
    with ModelsWorld.open(tmp_path) as world:
        world.line_files.absent.add(current_detector(world))
        imported = world.import_card([1])
        assert not world.runs.start_owed()
        world.line_files.absent.clear()
        with locked(world.own):
            world.service.start_inference_run(PRACTITIONER, request_over(imported))
        assert not runs(world)

        assert not world.runs.start_owed()

        assert len(world.worker.submitted) == 1


def test_a_card_gets_no_second_run_after_a_person_named_the_current_detector(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current = current_detector(world)
        imported = world.import_card([1])
        named = request_over(imported).model_copy(update={"named_model": current})
        world.service.start_inference_run(PRACTITIONER, named)
        assert {role for _, role, *_ in uses_of(world, only_run(world))} == {"named"}

        assert not world.runs.start_owed()

        assert len(world.worker.submitted) == 1


@dataclasses.dataclass(frozen=True)
class _Elsewhere:
    """A run of a detector that another computer made over the first sequence of a card.

    Attributes:
        state: The state of the run's latest record.
        role: The role of the detector in the run.
        covered: Whether the worker read the sequence.
        named_species: Whether a person also named a species model.
        replaced: Whether another detector became the current one since the run started.
        serves: Whether the sequence needs no run of the detector now current.
    """

    state: InferenceRunState
    role: ModelUseRole = ModelUseRole.NAMED
    covered: bool = False
    named_species: bool = False
    replaced: bool = False
    serves: bool = True


@pytest.mark.parametrize(
    "run",
    [
        pytest.param(_Elsewhere(InferenceRunState.FINISHED, covered=True), id="finished"),
        pytest.param(_Elsewhere(InferenceRunState.INTERRUPTED), id="interrupted"),
        pytest.param(_Elsewhere(InferenceRunState.FAILED, serves=False), id="cancelled"),
        pytest.param(_Elsewhere(InferenceRunState.FINISHED, serves=False), id="read nothing"),
        pytest.param(
            _Elsewhere(InferenceRunState.FAILED, ModelUseRole.CURRENT, named_species=True),
            id="current beside a named species model",
        ),
        pytest.param(
            _Elsewhere(InferenceRunState.FAILED, ModelUseRole.CURRENT, replaced=True),
            id="current until another took its place",
        ),
    ],
)
def test_a_run_elsewhere_serves_a_card_by_the_rule_of_ir18(tmp_path: Path, run: _Elsewhere) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        uses = {detector: run.role}
        if run.named_species:
            uses[world.classifier(detector, "PACHA-Andes")] = ModelUseRole.NAMED
        if run.replaced:
            change_current(world, world.detector("Other detector", size="MDV6-yolov9-c"))
        served, owed = world.import_card([1, 1]).sequences
        body = InferenceRunBody(
            id=InferenceRunId(uuid.uuid4()),
            state=run.state,
            started_at=None,
            ended_at=None,
            stop_reason=None,
            media_not_read=0,
            cards=(),
            sent_sequences=(served,),
            covered_sequences=(served,) if run.covered else (),
            started_by=EXPERT,
            model_uses=tuple(
                ModelUseBody(
                    model=model, role=role, untested_when_run=False, detection_threshold=None
                )
                for model, role in uses.items()
            ),
        )
        world.outbox.append(
            world.record("InferenceRun", body.model_dump(mode="json"), key=ComputerKeyId("d" * 64))
        )

        world.runs.start_owed()

        sent = InferenceRunBody.model_validate_json(run_lines(world)[-1]).sent_sequences
        assert set(sent) == ({owed} if run.serves else {served, owed})
