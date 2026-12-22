"""The steps of UC-02 V16: the annotator asks for the proposals again on a brighter copy.

Models and datasets of the same computer opens beside Annotation, over the same sequence. It runs
the recompute through the real line, and the fake worker finds one animal. No subscriber of
Annotation keeps a Proposal record yet, so the scene seeds what the recompute listed.
"""

import dataclasses
import json
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING

from pacha.models.run_bodies import ProposalBody
from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobOutcome
from pacha.shared_kernel.dtos import (
    Box,
    ProposalAcceptance,
    RecomputedProposal,
    RecomputeSettings,
    TrackProposalView,
)
from pacha.shared_kernel.enumerations import AcceptanceScope, MediaInput
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import InferenceRunId, ModelId
from tests.acceptance.steps.scenario import Step
from tests.support.classification import ImportedCard, card_records
from tests.support.inference import current_detector, request_over
from tests.support.models import COLLEAGUE, PRACTITIONER, ModelsWorld
from tests.support.run_views import record_run, use_of

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field for what each Then step reads.
class RecomputeSteps:
    """Performs the steps of V16 over the world of one scenario.

    Attributes:
        world: The world of the scenario.
        models: Models and datasets, once the first step opens it.
        detector: The current detector.
        first_run: The usual run that proposed nothing.
        card: The card that holds the sequence's photos.
        photos: The bytes of the sequence's photos before the recompute.
        listed: The recomputed proposals that the annotator was shown.
    """

    world: "AnswerWorld"
    models: ModelsWorld | None = None
    detector: ModelId | None = None
    first_run: InferenceRunId | None = None
    card: ImportedCard | None = None
    photos: list[bytes] = dataclasses.field(default_factory=list)
    listed: list[RecomputedProposal] = dataclasses.field(default_factory=list)

    def given(self, step: Step) -> bool:
        """Build the state of a Given step of V16.

        Args:
            step: The step.

        Returns:
            True when the step is one of V16's.
        """
        steps: dict[str, Callable[[], None]] = {
            "a night sequence shows two eyes shining": self._night_sequence,
            "the detector, at the threshold of 0.2 that the expert kept as its default, proposed "
            "nothing": self._first_result,
        }
        return self._perform(steps, step)

    def when(self, step: Step) -> bool:
        """Carry out a When step of V16, through the service layer.

        Args:
            step: The step.

        Returns:
            True when the step is one of V16's.
        """
        steps: dict[str, Callable[[], None]] = {
            "Nora asks PACHA to recompute the proposals on a brighter copy of the photos with the "
            "threshold lowered to 0.1": self._recompute,
            "Nora accepts the animal": self._accept,
        }
        return self._perform(steps, step)

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V16.

        Args:
            step: The step.

        Returns:
            Whether what the step states holds, or None when the step is not one of V16's.
        """
        steps: dict[str, Callable[[], bool]] = {
            "PACHA proposes one animal and records that the proposal came from the brighter copy "
            "at 0.1": self._one_proposal,
            "the first, empty result stays in the history": self._first_result_stays,
            "the stored media do not change": self._photos_unchanged,
            "the new proposal shows to Nora alone": self._hidden_from_others,
            "other people and the figures of PACHA keep the first result, made at 0.2 on the "
            "photos as taken": self._first_result_counts,
            "the animal counts as the answer of Nora": self._answered,
        }
        read = steps.get(step.text)
        return None if read is None else read()

    def _perform(self, steps: dict[str, Callable[[], None]], step: Step) -> bool:
        act = steps.get(step.text)
        if act is not None:
            act()
        return act is not None

    @property
    def _models(self) -> ModelsWorld:
        assert self.models is not None
        return self.models

    def _paths(self) -> list[bytes]:
        return [path.read_bytes() for path in sorted(self._models.store.rglob("*.JPG"))]

    def _night_sequence(self) -> None:
        assert self.world.stack is not None
        assert self.world.folder is not None
        models = self.world.stack.enter_context(
            ModelsWorld.open(self.world.folder / "models", accepting=True)
        )
        sequence = self.world.scene_now.sequence
        imported = card_records(models, [3], sequences=(sequence,))
        models.outbox.append(*imported.records)
        models.scopes.cards[imported.card] = (sequence,)
        self.models, self.card = models, imported

    def _first_result(self) -> None:
        models = self._models
        self.detector = current_detector(models, threshold=0.2)
        assert self.card is not None
        self.first_run = record_run(
            models,
            cards=(self.card.card,),
            covered_sequences=(self.world.scene_now.sequence,),
            model_uses=(use_of(self.detector),),
        )

    def _recompute(self) -> None:
        models, scene = self._models, self.world.scene_now
        self.photos = self._paths()
        models.service.recompute_proposals(
            scene.holder,
            scene.sequence,
            RecomputeSettings(brighter_copy=True, detection_threshold=0.1),
        )
        sheet = models.worker.submitted[-1]
        eyes = DetectedBox(
            box=Box(bbox_x=0.4, bbox_y=0.5, bbox_width=0.1, bbox_height=0.1),
            category=0,
            score=0.15,
        )
        models.runs.receive(
            Detected(subject=sheet.subject, medium=sheet.media_paths[0], boxes=(eyes,))
        )
        models.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
        models.runs.deliver()
        self._show_what_the_worker_found(InferenceRunId(uuid.UUID(sheet.subject)))
        self.listed = models.service.list_recomputed_proposals(scene.holder, scene.sequence)

    def _show_what_the_worker_found(self, run: InferenceRunId) -> None:
        # Annotation's view of a run's proposals, made from the Proposal records that Models wrote.
        models, scene = self._models, self.world.scene_now
        written = [
            ProposalBody.model_validate_json(json.dumps(record.body))
            for record in models.outbox.waiting.made
            if record.type == "Proposal"
        ]
        models.run_views.proposals[run] = {
            scene.sequence: [
                TrackProposalView(
                    track=scene.track,
                    field=scene.listed,
                    value=body.model_category,
                    probability=body.classification_probability,
                    models=frozenset({body.proposed_by}),
                )
                for body in written
                if body.inference_run == run
            ]
        }

    def _accept(self) -> None:
        scene = self.world.scene_now
        (found,) = self.listed
        value = self.world.named_value(found.proposal.value)
        (model,) = found.proposal.models
        scene.propose(value, found.proposal.probability, model)
        acceptance = ProposalAcceptance(
            scope=AcceptanceScope.ONE_VALUE,
            track=scene.track,
            field=scene.listed,
            value=str(value),
            model=None,
        )
        self.world.world.service.accept_proposals(scene.holder, scene.sequence, acceptance)

    def _one_proposal(self) -> bool:
        (found,) = self.listed
        return (found.proposal.value, found.proposal.probability) == ("animal", 0.15) and (
            found.input,
            found.detection_threshold,
        ) == (MediaInput.BRIGHTER_COPY, 0.1)

    def _first_result_stays(self) -> bool:
        rows = self._models.rows(
            "SELECT covered_sequences, uses_usual_settings FROM inference_run WHERE id = ?",
            str(self.first_run),
        )
        return rows == [(json.dumps([str(self.world.scene_now.sequence)]), 1)] and not (
            self._proposals_of(self.first_run)
        )

    def _proposals_of(self, run: InferenceRunId | None) -> list[str]:
        return [
            str(record.body["id"])
            for record in self._models.outbox.waiting.made
            if record.type == "Proposal" and record.body["inference_run"] == str(run)
        ]

    def _photos_unchanged(self) -> bool:
        return self._paths() == self.photos != []

    def _hidden_from_others(self) -> bool:
        sequence = self.world.scene_now.sequence
        return self._models.service.list_recomputed_proposals(COLLEAGUE, sequence) == []

    def _first_result_counts(self) -> bool:
        assert self.card is not None
        found = self._models.service.list_existing_results(PRACTITIONER, request_over(self.card))
        recorded = self._models.rows(
            "SELECT recorded_at FROM inference_run WHERE id = ?", str(self.first_run)
        )
        threshold = self._models.rows(
            "SELECT detection_threshold FROM model_use WHERE inference_run = ?", str(self.first_run)
        )
        return [(to_column(result.made_at),) for result in found] == recorded and threshold == [
            (0.2,)
        ]

    def _answered(self) -> bool:
        # One row per answer of hers: its track and the values that it names.
        scene = self.world.scene_now
        rows = self.world.world.rows(
            "SELECT s.track, v.field_value FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " JOIN observation_values v ON v.observation = a.id"
            " WHERE a.classified_by = ? AND s.field = ?",
            str(scene.holder),
            str(scene.listed),
        )
        return rows == [(str(scene.track), str(self.world.values["animal"]))]
