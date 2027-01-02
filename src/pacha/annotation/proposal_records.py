"""The handler that derives the animals that the models found, from the records of a run.

Models and datasets writes one Proposal record for each value that a model gives a field of a
track, and the exchange brings the record to every computer (pacha.models.run_bodies, D-1056).
Each record names its track whole. Every order of arrival therefore gives the same rows, also when
the proposal of a species arrives before the detector's own (C52 of D-1079, D-1091).
"""

import json
import sqlite3
import uuid
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.box_records import FieldOfASequenceHandler
from pacha.annotation.ports import RolesOnArrival
from pacha.annotation.sequence_fields import SequenceFieldBody
from pacha.shared_kernel.bus import reaction_name
from pacha.shared_kernel.enumerations import (
    BoxKind,
    ClassificationMethod,
    TrackKind,
    TrackOrigin,
)
from pacha.shared_kernel.files import ColumnValue, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

PROPOSAL: Final = "Proposal"
"""The type of the record, which Models and datasets writes."""

# The first proposal to arrive gives the track its number and its kind, since another run may number
# the animals of the sequence anew. A row that only a waiting record gave has no place yet in the
# order that every computer shares, so an arrival writes over it (D-1091).
_KEEP_TRACK: Final = (
    "INSERT INTO track (id, number, kind, origin, sequence, individual, arrived_at)"
    " VALUES (?, ?, ?, ?, ?, NULL, ?) ON CONFLICT (id) DO UPDATE SET number = excluded.number,"
    " kind = excluded.kind, arrived_at = excluded.arrived_at"
    " WHERE track.arrived_at IS NULL AND excluded.arrived_at IS NOT NULL"
)
# ON CONFLICT names the key alone. INSERT OR IGNORE would also drop, without a word, a row that
# lacks a value.
_KEEP_OBSERVATION: Final = (
    "INSERT INTO observation (id, classification_method, classification_timestamp, arrived_at,"
    " number_value, sequence, field_of_a_sequence, named_individual)"
    " VALUES (?, ?, ?, ?, NULL, ?, ?, NULL) ON CONFLICT (id) DO UPDATE"
    " SET arrived_at = excluded.arrived_at WHERE observation.arrived_at IS NULL"
)
_KEEP_VALUE: Final = (
    "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)"
    " ON CONFLICT (observation, field_value) DO NOTHING"
)
_KEEP_PROPOSAL: Final = (
    "INSERT INTO proposal (id, classification_probability, model_category, proposed_by,"
    " inference_run) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING"
)
_KEEP_BOX: Final = (
    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track,"
    " arrived_at) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE"
    " SET arrived_at = excluded.arrived_at WHERE bounding_box.arrived_at IS NULL"
)


class _Keys(BaseModel):
    """The keys of a part of the record's body; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _Rectangle(_Keys):
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float


class _ProposedBox(_Keys):
    medium: MediaId
    box: _Rectangle
    score: float


class _ProposedTrack(_Keys):
    id: TrackId
    number: int
    kind: TrackKind
    detector: ModelId


class _ProposalBody(_Keys):
    """What Annotation reads of a proposal, as ProposalBody of Models and datasets writes it."""

    id: ObservationId
    sequence: SequenceId
    track: _ProposedTrack
    field: ObservationFieldId
    value: FieldValueId | None
    model_category: str
    classification_probability: float
    classification_timestamp: AwareDatetime
    proposed_by: ModelId
    inference_run: InferenceRunId
    boxes: tuple[_ProposedBox, ...]

    @property
    def covers(self) -> SequenceFieldBody:
        """The field of the sequence that the model proposes a value for."""
        return SequenceFieldBody(sequence=self.sequence, field=self.field, track=self.track.id)


def _read(record: Record) -> _ProposalBody | None:
    """Read a proposal, or None for one whose body lacks a key or that the check refused.

    A refused proposal comes from a computer that had no right to write it (D-370). Its rows would
    show an animal on every screen, so it leaves none.
    """
    if record.verdict is Verdict.NOT_COUNTED:
        return None
    try:
        return _ProposalBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def proposed_field(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the field of a sequence that a proposal creates, for the consensus rule to judge.

    Args:
        connection: The connection to Annotation's own file, which the name does not read.
        record: The proposal's record.
        arrival: The record's arrival key, which the field does not read.

    Returns:
        The field of the sequence, or nothing for a proposal that leaves no row.
    """
    del connection, arrival  # The record's body alone names the field.
    body = _read(record)
    return [] if body is None else [body.covers.identifier]


class ProposalHandler:
    """Derives a track of the detector, its field, its boxes and the value that a model proposes.

    The detector's own proposal brings the boxes. A species proposal repeats them for the readers
    of its record alone, and writing them twice would draw each box twice.
    """

    def __init__(self, own: OwnFile, *, people: RolesOnArrival | None = None) -> None:
        """Keep the module's own file and the handler that keeps the row of a field.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            people: Reads who held a role when a record arrived; None judges no restriction on
                the answers that arrived before their field.
        """
        self._connection = own.connection
        self._fields = FieldOfASequenceHandler(own, people=people)

    @property
    def reaction(self) -> str:
        """The name of the reaction, with that of the field's row that it keeps (C52 of D-1079)."""
        kind = type(self)
        return f"{kind.__module__}.{kind.__qualname__} with {reaction_name(self._fields)}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the rows of a proposal once, and the arrival of the first record that gave them.

        Args:
            record: The proposal's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(record)
        if body is None:
            return
        stamp = None if arrival is None else to_column(arrival.stamp)
        self._connection.execute(
            _KEEP_TRACK,
            (
                str(body.track.id),
                body.track.number,
                body.track.kind.value,
                TrackOrigin.DETECTED.value,
                str(body.sequence),
                stamp,
            ),
        )
        self._fields.keep(body.covers, record, arrival)
        self._connection.execute(
            _KEEP_OBSERVATION,
            (
                str(body.id),
                ClassificationMethod.MACHINE.value,
                to_column(body.classification_timestamp),
                stamp,
                str(body.sequence),
                str(body.covers.identifier),
            ),
        )
        if body.value is not None:
            self._connection.execute(_KEEP_VALUE, (str(body.id), str(body.value)))
        self._connection.execute(
            _KEEP_PROPOSAL,
            (
                str(body.id),
                body.classification_probability,
                body.model_category,
                str(body.proposed_by),
                str(body.inference_run),
            ),
        )
        if body.proposed_by == body.track.detector:
            self._keep_boxes(body, stamp)

    def _keep_boxes(self, body: _ProposalBody, stamp: ColumnValue) -> None:
        for found in body.boxes:
            box = found.box
            self._connection.execute(
                _KEEP_BOX,
                (
                    # A track has at most one box on a photo, so the two name the box.
                    str(uuid.uuid5(body.id, f"annotation: the box on {found.medium}")),
                    json.dumps([box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height]),
                    BoxKind.DETECTED.value,
                    found.score,
                    str(found.medium),
                    str(body.id),
                    str(body.track.id),
                    stamp,
                ),
            )
