"""The handlers of the records that put work in front of the experts (UC-21 V16, UC-20 main.3).

Two records come here. An expert's doubt from an analysis writes a ``ReviewQueueEntry`` that sends
a field to the other experts until it is Final (D-1014, D-731). An expert's doubt of a label that
only a model gave writes the same record, and its entry waits for no review batch, so the field
stays with the annotators (UC-21 V16.2, D-943). A released prioritised set keeps the sequences that
an expert chose, in the order released (D-868). The arrival check judges the author's right to
write each record (D-190), and each handler writes with ``INSERT OR IGNORE`` on the record's
identifier, so a second handing leaves the same rows (C52 of D-1079). A record that the arrival
check refused takes its row back, and a body without its keys changes no row, since one wrong
body must not hold back every record behind it (D-370).
"""

import json
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.consensus.review_queue import mark_recorded_doubts
from pacha.annotation.domain import PrioritisedSet, ReviewQueueEntry
from pacha.annotation.sequence_fields import field_counted_on
from pacha.shared_kernel.enumerations import ReviewReason
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ModelId,
    PersonId,
    PredictionId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

REVIEW_QUEUE_ENTRY: Final = ReviewQueueEntry.record_type
PRIORITISED_SET: Final = PrioritisedSet.record_type


class _EntryBody(BaseModel):
    """The keys of an entry's body that the handler reads.

    ``ReviewQueueEntry.body`` writes the field. Models and datasets writes the field and
    ``model_label``, the prediction that the expert doubted, when the label came from a model
    alone. The key tells the handler which of the two doubts it reads, since both records have one
    type (UC-21 V16).
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    field_of_a_sequence: FieldOfASequenceId
    model_label: PredictionId | None = None


class _SetBody(BaseModel):
    """The keys of a prioritised set's body, as ``PrioritisedSet.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    sequences: tuple[SequenceId, ...]
    ranked_by: ModelId
    released_by: PersonId
    released_at: AwareDatetime


def _read[B: BaseModel](reading: type[B], record: Record) -> B | None:
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


class ReviewQueueEntryHandler:
    """Derives the queue entry of an expert's doubt from an analysis, once its record arrives.

    The entry takes its time from the arrival of the record, and the expert who raised it is the
    record's author, so another computer cannot name someone else in a body (C56 of the
    conceptual model, D-371). A doubt of a field sends it to the other experts, so its entry waits
    while the field is not Final, and the judge marks it again at each judgement of the field
    (D-731). A doubt of a model's label goes to the annotators. Its row names the label in
    ``model_label`` and never waits, since a waiting entry would take the field from the annotators
    (D-943, D-692).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the entry once the record arrives, or take it back when the record does not count.

        Args:
            record: The entry's record.
            arrival: The record's arrival key, or None while the record waits for its stamp.
        """
        identifier = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM review_queue_entry WHERE id = ?", (identifier,))
            return
        body = _read(_EntryBody, record)
        if arrival is None or body is None:
            return
        # The doubt waits on the animal's field, also when the figure behind which she doubted
        # still showed a track that joined another (UC-37).
        counted_on, named_field = field_counted_on(self._connection, body.field_of_a_sequence)
        self._connection.execute(
            "INSERT OR IGNORE INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
            " raised_by, field_of_a_sequence, entered_queue_record, model_label, named_field)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifier,
                ReviewReason.DOUBTED_IN_AN_ANALYSIS.value,
                to_column(arrival.stamp),
                body.model_label is None,
                to_column(record.author),
                to_column(counted_on),
                identifier,
                None if body.model_label is None else str(body.model_label),
                to_column(named_field),
            ),
        )
        mark_recorded_doubts(self._connection, counted_on)


class PrioritisedSetHandler:
    """Keeps a released prioritised set with its sequences in the order released (D-868).

    The set counts until a coordinator first cuts it into batches. Its row then stays, and the
    reads of ``pacha.annotation.prioritising`` leave it out. The order of the list is the rank,
    since the row keeps no number for each sequence.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the set, or take it back when its record does not count.

        Args:
            record: The set's record.
            arrival: The record's arrival key, which the set does not read: it counts as the
                expert's own act as soon as her record counts.
        """
        del arrival
        identifier = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM prioritised_set WHERE id = ?", (identifier,))
            return
        body = _read(_SetBody, record)
        # A set of no sequence, or of one sequence twice, breaks what the constructor of the
        # class holds true, so it changes no row (C9 of D-1066).
        if body is None or not body.sequences or len(set(body.sequences)) != len(body.sequences):
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO prioritised_set (id, released_at, size, sequences, ranked_by,"
            " released_by) VALUES (?, ?, ?, ?, ?, ?)",
            (
                identifier,
                to_column(body.released_at),
                len(body.sequences),
                json.dumps([str(sequence) for sequence in body.sequences]),
                to_column(body.ranked_by),
                to_column(body.released_by),
            ),
        )
