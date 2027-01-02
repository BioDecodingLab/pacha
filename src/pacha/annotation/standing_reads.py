"""The reads of Annotation's own file that tell where a sequence of a batch stands for its holder.

The answering screen orders the sequences left for an annotator, and her home counts them. The
summary of her assignment and her record count those that the assignment covers (UC-02 main.1, UC-51
main.2, UC-36 main-retrieve.2). All four read each sequence here, so a change to what counts as
answered or as complete reaches the four at once. The module holds the SQL alone:
``answering.OwnStanding`` says what the facts mean, and nothing here writes (D-1057).
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Collection

from pacha.annotation.answering import OwnStanding
from pacha.annotation.consensus.whole_answers import IS_BLANK
from pacha.shared_kernel.enumerations import AnswerState, FieldState, NotCountedReason
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, SequenceId
from pacha.shared_kernel.sequence_states import RowState, is_complete, rows_by_field


class StandingReads:
    """Reads the standing of sequences for one annotator and the fields that her batch asks."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        annotator: PersonId,
        asked_fields: Collection[ObservationFieldId],
    ) -> None:
        """Keep the connection, the person and the fields of her batch.

        Args:
            connection: The connection to Annotation's own file.
            annotator: The person who holds the batch.
            asked_fields: The observation fields that the batch asks.
        """
        self._connection = connection
        self._annotator = str(annotator)
        self._asked = frozenset(asked_fields)

    def of(self, sequence: SequenceId) -> OwnStanding:
        """Read where one sequence stands for her.

        Args:
            sequence: A sequence of her batch.

        Returns:
            Its standing.
        """
        # Her answers go from the newest to the oldest. A blank and answers on animals contradict
        # each other, so what she saved last tells whether the sequence is a blank for her, and
        # only the answers that agree with it still flag something (D-241).
        given = self._connection.execute(
            "SELECT a.flagged,"  # noqa: S608  # nosec B608  # Joins a constant only.
            f" {IS_BLANK} FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND s.sequence = ? AND a.state = ?"
            " AND COALESCE(a.not_counted_reason, '') != ?"
            " ORDER BY o.classification_timestamp DESC",
            (
                self._annotator,
                str(sequence),
                AnswerState.CURRENT.value,
                NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,
            ),
        ).fetchall()
        blank = bool(given) and bool(given[0][1])
        # A removal may end every track that she answered, which leaves nothing on the sequence
        # (UC-02 V7.4).
        (tracks,) = self._connection.execute(
            "SELECT COUNT(*) FROM track WHERE sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(sequence),),
        ).fetchone()
        repair = self._connection.execute(
            "SELECT in_repair, returned_at FROM sequence_repair WHERE sequence = ?",
            (str(sequence),),
        ).fetchone()
        in_repair, returned = (0, None) if repair is None else repair
        return OwnStanding(
            answered=bool(given),
            complete=self._is_complete(sequence),
            flagged=any(flag and bool(empty) == blank for flag, empty in given),
            blank=blank or tracks == 0,
            in_repair=bool(in_repair),
            last_returned_at=None if returned is None else dt.datetime.fromisoformat(str(returned)),
        )

    def _is_complete(self, sequence: SequenceId) -> bool:
        # An ended track is no animal any more, and nobody answers its rows, so its rows stay out
        # of the sequence's state, as the track stays out of the count above (UC-02 V7.4, Q1 of
        # clear_proposals). A row of a field answered once per sequence names no track, so no
        # removal matches it and it stays. The statement reads the fields that her batch does not
        # ask too, since a Final blank leaves her nothing to answer whoever asked the type (D-277).
        rows = self._connection.execute(
            "SELECT field, state, final_blank, track IS NOT NULL FROM field_of_a_sequence"
            " WHERE sequence = ?"
            " AND NOT EXISTS (SELECT 1 FROM removal_record r"
            "  WHERE r.removed = field_of_a_sequence.track)",
            (str(sequence),),
        )
        return is_complete(
            self._asked,
            rows_by_field(
                (
                    ObservationFieldId(uuid.UUID(str(field))),
                    RowState(
                        FieldState(str(state)),
                        final_blank=bool(blank),
                        names_track=bool(on_track),
                    ),
                )
                for field, state, blank, on_track in rows
            ),
        )
