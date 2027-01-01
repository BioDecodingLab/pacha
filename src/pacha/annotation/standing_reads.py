"""The reads of Annotation's own file that tell where a sequence of a batch stands for its holder.

The answering screen orders the sequences left for an annotator, and her home counts them. The
summary of her assignment and her record count those that the assignment covers (UC-02 main.1, UC-51
main.2, UC-36 main-retrieve.2). All four read each sequence here, so a change to what counts as
answered or as Final reaches the four at once. The module holds the SQL alone:
``answering.OwnStanding`` says what the facts mean, and nothing here writes (D-1057).
"""

import datetime as dt
import sqlite3
from collections.abc import Collection

from pacha.annotation.answering import OwnStanding
from pacha.shared_kernel.enumerations import AnswerState, FieldState
from pacha.shared_kernel.given_answers import KEEPS_ITS_PLACE
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, SequenceId
from pacha.shared_kernel.sequence_states import field_state
from pacha.shared_kernel.views import identifier_list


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
        self._asked = identifier_list(asked_fields)

    def of(self, sequence: SequenceId) -> OwnStanding:
        """Read where one sequence stands for her.

        Args:
            sequence: A sequence of her batch.

        Returns:
            Its standing.
        """
        # The largest flag of her answers is None without an answer, 0 without a flag and 1 with
        # one, so one read tells both facts.
        (flag,) = self._connection.execute(
            "SELECT MAX(a.flagged) FROM answer a"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND s.sequence = ? AND a.state = ?"
            f" AND {KEEPS_ITS_PLACE.format(answer='a')}",
            (
                self._annotator,
                str(sequence),
                AnswerState.CURRENT.value,
            ),
        ).fetchone()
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
            answered=flag is not None,
            complete=self._state_of(sequence) is FieldState.FINAL,
            flagged=flag == 1,
            tracks=int(tracks),
            in_repair=bool(in_repair),
            last_returned_at=None if returned is None else dt.datetime.fromisoformat(str(returned)),
        )

    def _state_of(self, sequence: SequenceId) -> FieldState:
        # An ended track is no animal any more, and nobody answers its rows, so its rows stay out
        # of the sequence's state, as the track stays out of the count above (UC-02 V7.4, Q1 of
        # clear_proposals). A row of a field answered once per sequence names no track, so no
        # removal matches it and it stays.
        rows = self._connection.execute(
            "SELECT state FROM field_of_a_sequence WHERE sequence = ?"
            " AND field IN (SELECT value FROM json_each(?))"
            " AND NOT EXISTS (SELECT 1 FROM removal_record r"
            "  WHERE r.removed = field_of_a_sequence.track)",
            (str(sequence), self._asked),
        )
        return field_state([FieldState(str(state)) for (state,) in rows])
