"""The records of an animal that the models found, as Models and datasets writes them."""

import dataclasses
import json
import uuid
from collections.abc import Sequence

from pacha.models.run_bodies import ProposalBody, ProposedBox, ProposedTrack
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, make_record
from tests.support.annotation import PartitionWorld
from tests.support.models import KEY


@dataclasses.dataclass(frozen=True)
class FoundAnimal:
    """One track that a run of a detector found on photos of a sequence.

    Attributes:
        sequence: The sequence.
        media: The photos on which the detector drew a box, the surest first.
        detector: The detector that found it.
        track: The track's identifier.
        run: The run.
    """

    sequence: SequenceId
    media: Sequence[MediaId]
    detector: ModelId
    track: TrackId = dataclasses.field(default_factory=lambda: TrackId(uuid.uuid4()))
    run: InferenceRunId = dataclasses.field(default_factory=lambda: InferenceRunId(uuid.uuid4()))

    def proposal(
        self,
        world: PartitionWorld,
        field: ObservationFieldId,
        value: FieldValueId | None,
        *,
        model: ModelId | None = None,
        number: int = 1,
    ) -> Record:
        """Write the record of a value that a model gives the animal, without landing it.

        Args:
            world: The wired module, whose clock dates the record.
            field: The field that the model proposes for.
            value: The value, or None for a category that no value stands for.
            model: The model, or None for the detector itself.
            number: The track's number, which another run may give anew.

        Returns:
            The record, with the boxes of the track at 0.9, 0.8 and so on.
        """
        body = ProposalBody(
            id=ObservationId(uuid.uuid4()),
            sequence=self.sequence,
            track=ProposedTrack(
                id=self.track, number=number, kind=TrackKind.ANIMAL, detector=self.detector
            ),
            field=field,
            value=value,
            model_category="animal",
            classification_probability=0.9,
            classification_timestamp=world.clock.now(),
            proposed_by=model or self.detector,
            inference_run=self.run,
            boxes=tuple(
                ProposedBox(
                    medium=medium,
                    box=Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4),
                    score=0.9 - 0.1 * place,
                )
                for place, medium in enumerate(self.media)
            ),
            names_sensitive_species=0,
        )
        made = make_record(
            world.clock,
            record_type="Proposal",
            version=1,
            author=PersonId(uuid.uuid4()),
            key=KEY,
            body=json.loads(body.model_dump_json()),
        )
        # A proposal is its record, and the two share one identifier (D-580).
        return made.model_copy(update={"body": {**made.body, "id": str(made.identifier)}})
