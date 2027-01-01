"""The arrival of a behaviour span, which votes the spans of its animal again (D-689).

A span travels in a record of its own beside the answer that names its behaviour. Another computer
may handle that answer first, and the judge of the answer then finds no span.
"""

import uuid

from pacha.annotation.answer_records import BehaviourSpanHandler
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.voted_boxes import VotedBoxes
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


class VotedSpanHandler:
    """Keeps the row of a behaviour span, then puts the spans that the vote gives in force."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file and the handler that derives the span's own row.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._inner = BehaviourSpanHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the span's row, then vote the spans of its sequence.

        Args:
            record: The span's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        if arrival is None:
            return
        row = self._connection.execute(
            "SELECT sequence FROM observation WHERE id = ?", (str(record.body.get("observation")),)
        ).fetchone()
        # Without its answer the span counts for nobody, and the answer's own arrival votes it.
        if row is not None:
            # A span's vote reads neither the experts on hand nor the detector's boxes.
            VotedBoxes(self._connection, None).keep_spans(
                SequenceId(uuid.UUID(str(row[0]))), FieldStates(self._connection, None)
            )
