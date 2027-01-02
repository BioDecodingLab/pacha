"""The bodies of the records that a run of the models writes: InferenceRun, Proposal and mark.

A run writes an InferenceRun record when it starts and one when it ends, and a Proposal record
for each value that a model proposes for a field of a track (pacha.models.classification). It also
writes a NotPublicMark record for each medium on which it found a person or a vehicle (D-966).
The subscriber of Models and datasets reads the InferenceRun body into the module's file, and
Annotation and the Field register read the Proposal body (D-1056, D-949).
"""

import datetime as dt
from typing import Annotated, Final

from pydantic import Field

from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason, TrackKind
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    SurveyId,
    TrackId,
)

RECORD_VERSION: Final = 1
"""The version of the records of a run that this module writes (D-1093)."""

type Flag = Annotated[int, Field(ge=0, le=1)]
"""A flag as a record's body keeps it, 1 for true and 0 for false, which the Field register reads.

The Field register reads a Proposal's ``names_sensitive_species`` in this form, so a JSON true or
false would make it refuse the record (pacha.field_register.reactions, D-949).
"""


class ModelUseBody(FrozenModel):
    """One model as the run used it, which ModelUse keeps (A18).

    Attributes:
        model: The model.
        role: Current for its job, named in its place, or the comparison model; the run after an
            import uses the models in use, so each of its uses is Current.
        untested_when_run: Whether the model was still marked «sin probar» (D-851).
        detection_threshold: A detector's threshold at the run's start (D-965).
        names_boxes: Whether the worker ran this classifier on the detector's boxes, so that
            each sequence the run covers holds its usual result (D-835). False for a detector,
            and for every use of an earlier version, which recorded classifiers without running
            them (D-1093).
        read_again: The sequences of the run that the model held the usual result of when the
            run started. It reads them only for another model, and the run records no proposal
            of it for them (D-835). Empty for a recompute, which records every proposal, and in
            every record of an earlier version (D-1093).
    """

    model: ModelId
    role: ModelUseRole
    untested_when_run: bool
    detection_threshold: float | None
    names_boxes: bool = False
    read_again: tuple[SequenceId, ...] = ()


class InferenceRunBody(FrozenModel):
    """The body of an InferenceRun record: the run's row, its model uses and its sequences.

    A run writes a record when it starts and one, superseding it, when it ends. A run that waits
    for the hardware first writes a Queued record, which the record of its start supersedes.

    Attributes:
        id: The run.
        state: Queued or Running at the start; Finished or Failed at the end.
        started_at: When the worker received the run, or None while it waits Queued.
        ended_at: When the run ended, or None while it runs.
        stop_reason: Why a Failed run stopped, such as Cancelled; the queries of UC-33 and
            UC-40 read it as this enumeration (C8 of D-1066).
        media_not_read: The media that the worker could not read.
        cards: The card whose import the run follows (A139).
        sent_sequences: The sequences whose media the job sheet lists.
        covered_sequences: The sequences with a medium that the worker read, once it finished
            (A140).
        started_by: The person who started the run, or None for the run that PACHA starts after
            an import (D-856).
        model_uses: The models that the run used.
        batch: The batch that a run planned for a batch covers, or None (A10).
        deployments: The deployments that the person chose, when the run has no batch (A137).
        survey: The survey that the person chose, when the run has no batch (A138).
        uses_usual_settings: False for a recompute, which only its annotator sees; everyone else
            and every figure keep the result made with the organisation's settings (D-835).
        uses_brighter_copy: Whether the run read the brighter copy of the media (UC-02 V16).
    """

    id: InferenceRunId
    state: InferenceRunState
    started_at: dt.datetime | None
    ended_at: dt.datetime | None
    stop_reason: StopReason | None
    media_not_read: int
    cards: tuple[CardId, ...]
    sent_sequences: tuple[SequenceId, ...]
    covered_sequences: tuple[SequenceId, ...]
    started_by: PersonId | None
    model_uses: tuple[ModelUseBody, ...]
    # A record of an earlier version lacks these keys, so each keeps the value that the run after
    # an import has (D-1093).
    batch: BatchId | None = None
    deployments: tuple[DeploymentId, ...] = ()
    survey: SurveyId | None = None
    uses_usual_settings: bool = True
    uses_brighter_copy: bool = False


class ProposedBox(FrozenModel):
    """One box of a proposal on one medium, with the detector's score.

    Attributes:
        medium: The medium.
        box: The rectangle relative to the medium.
        score: The detector's score, at or above the lowest kept score (D-255).
    """

    medium: MediaId
    box: Box
    score: float


class ProposedTrack(FrozenModel):
    """The track that a proposal names: one animal, person or vehicle of the sequence (D-288).

    Attributes:
        id: The track, whose identifier every run of its detector gives alike
            (pacha.models.found_tracks).
        number: The track's number in the sequence, 1 for the track with the surest box.
        kind: What the detector's category stands for.
        detector: The detector that found the track. Its own proposal brings the boxes.
    """

    id: TrackId
    number: int
    kind: TrackKind
    detector: ModelId


class ProposalBody(FrozenModel):
    """The body of a Proposal record: one value that a model proposes for one field of a track.

    Annotation keeps the proposal as an observation of the sequence (concept C113). To protect
    stations (D-949), the Field register reads ``sequence``, ``field``, ``value``, ``proposed_by``,
    ``model_category`` and ``names_sensitive_species``.

    Attributes:
        id: The proposal, as Annotation's observation.
        sequence: The sequence.
        track: The track that the value describes.
        field: The model's job, the field it proposes a value for.
        value: The field's value that the model's mapping gives the category, or None.
        model_category: The category as the model names it.
        classification_probability: How sure the model is (D-130): for the detector the best
            score of the track's boxes, and for a classifier the category's mean probability over
            the track's crops (D-460).
        classification_timestamp: When the run wrote the proposal.
        proposed_by: The model.
        inference_run: The run.
        boxes: Every box of the track, best score first.
        names_sensitive_species: 1 when the value names a species that the rule in force marks
            sensitive at the moment of the guess (D-949).
    """

    id: ObservationId
    sequence: SequenceId
    track: ProposedTrack
    field: ObservationFieldId
    value: FieldValueId | None
    model_category: str
    classification_probability: float
    classification_timestamp: dt.datetime
    proposed_by: ModelId
    inference_run: InferenceRunId
    boxes: tuple[ProposedBox, ...]
    names_sensitive_species: Flag


class ProposedMarkBody(FrozenModel):
    """The body of a NotPublicMark record that a proposal sets (UC-02 V8, D-966).

    Attributes:
        medium: The medium that shows a person or a vehicle.
        set_by: The detector's proposal that found it.
        inference_run: The run of that proposal. The arrival check reads this key to tell the mark
            from an answer's, since an ML practitioner starts runs and gives no answer (UC-33).
    """

    medium: MediaId
    set_by: ObservationId
    inference_run: InferenceRunId
