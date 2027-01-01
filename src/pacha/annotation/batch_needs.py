"""The answers that the fields of a batch still need, from Annotation's own file (UC-07 main.1).

A batch asks fields of sequences, and a sequence gets the row of a field only once an answer or a
track gives it one (D-235). A field with no row has no answer, so the rule counts it as an
ordinary species, the outcome that needs the fewest people (UC-07 step 2). A field with a row
needs what its judgement says. The distribution screens and the figures of an annotation batch read
the answers that each field still needs through this class, and the people that the batch may still
take come from ``ConsensusLimits`` (pacha.annotation.consensus.limits). The counting stays apart
from the queries that show it, so a change of the counting touches one place (C15 of D-1066).
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.domain import Batch
from pacha.annotation.doubt_reads import DoubtRows
from pacha.shared_kernel.enumerations import BatchKind, FieldState
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    SequenceId,
)

type _RowsOfFields = dict[
    tuple[SequenceId, ObservationFieldId], list[tuple[FieldOfASequenceId, FieldState, int]]
]
"""The rows of each field of a sequence, each with its state and the answers it still asks for."""


@dataclass(frozen=True)
class FieldNeed:
    """What one field of one sequence that a batch still asks needs.

    Attributes:
        row: The field's row, or None while no answer gave it one.
        sequence: The sequence.
        field: The observation field.
        still_needed: The agreeing answers that the field still needs, 1 for a Final field that
            waits for an expert (D-731).
    """

    row: FieldOfASequenceId | None
    sequence: SequenceId
    field: ObservationFieldId
    still_needed: int


class BatchNeeds:
    """Reads the need of each open field of a batch from the module's own file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the service reads through.
        """
        self._connection = connection
        # The rule reads the shape of each observation field once, and a judgement writes nothing,
        # so one instance serves a whole query (QA-8).
        self._states = FieldStates(connection)
        self._needs_without_row: dict[ObservationFieldId, int] = {}

    def of(self, a_batch: Batch, *, exact: bool = False) -> list[FieldNeed]:
        """Give the need of each field that a batch still asks, by sequence and then by field.

        A field with several rows, one for each animal, gives one need for each row that is not
        Final. A review batch also gives one for each Final row that waits for an expert (D-731),
        and leaves out an animal that nobody doubted, as its figures do. A field with no row takes
        the need of an ordinary species, once for the observation field, whatever the sequence.

        Args:
            a_batch: The batch, with the fields that it still needs answered.
            exact: Whether to judge each row again; the stored need is enough for a list, and
                judging costs a read of every answer.

        Returns:
            The needs.
        """
        # A review batch may ask one field twice, for its Final rows and for the others, while
        # _doubtful_rows gives all of its rows at once.
        asked = {(each.sequence, each.field) for each in a_batch.open_fields}
        rows = (
            self._doubtful_rows(a_batch.id)
            if a_batch.kind is BatchKind.REVIEW
            else self._rows({sequence for sequence, _ in asked})
        )
        return self._from_rows(asked, rows, exact=exact)

    def of_fields(
        self, asked: Collection[tuple[SequenceId, ObservationFieldId]]
    ) -> list[FieldNeed]:
        """Give the need of each field that an annotation batch asks, or would ask after a change.

        The summary of a batch counts through this method, and the list to assign and the preview
        of a change take the count from the summary. A batch that nobody answered therefore shows
        the same answers still needed in all three (UC-06 main.4, UC-06 V9.1, UC-07 main.1).

        Args:
            asked: The fields with work left, each as its sequence and its observation field.

        Returns:
            The needs, by sequence and then by field.
        """
        return self._from_rows(asked, self._rows({sequence for sequence, _ in asked}), exact=False)

    def _from_rows(
        self,
        asked: Collection[tuple[SequenceId, ObservationFieldId]],
        rows: _RowsOfFields,
        *,
        exact: bool,
    ) -> list[FieldNeed]:
        needs: list[FieldNeed] = []
        for sequence, field in sorted(asked, key=str):
            kept = rows.get((sequence, field))
            if not kept:
                needs.append(FieldNeed(None, sequence, field, self._need_without_row(field)))
                continue
            for row, state, stored in kept:
                is_final = state is FieldState.FINAL
                if is_final and not stored:
                    continue
                # The rule needs nothing more on a Final row, so judging it again would lose the
                # one answer that it asks of an expert.
                still = self._need_judged_again(row, stored) if exact and not is_final else stored
                needs.append(FieldNeed(row, sequence, field, still))
        return needs

    def _need_without_row(self, field: ObservationFieldId) -> int:
        if field not in self._needs_without_row:
            judged = self._states.unanswered(field)
            self._needs_without_row[field] = 0 if judged is None else judged.answers_still_needed
        return self._needs_without_row[field]

    def _need_judged_again(self, row: FieldOfASequenceId, stored: int) -> int:
        judged = self._states.judgement(row)
        return stored if judged is None else judged.answers_still_needed

    def _doubtful_rows(self, batch: BatchId) -> _RowsOfFields:
        # The offer, the take and the figures of a review batch read the same rows, so the lists of
        # UC-07 give the need that an expert meets when she takes the batch.
        found: _RowsOfFields = defaultdict(list)
        for row in DoubtRows(self._connection).held_by(batch):
            found[row.doubt.sequence, row.doubt.field].append(
                (row.identifier, row.state, row.answers_asked)
            )
        return found

    def _rows(self, sequences: set[SequenceId]) -> _RowsOfFields:
        found: _RowsOfFields = defaultdict(list)
        listed = json.dumps(sorted(str(sequence) for sequence in sequences))
        # A row that waits is on its author's computer alone (D-370), and nobody answers a row
        # whose track a removal ended, so neither one needs an answer. A track that joined another
        # has a removal_record row too, since the answers on it count on the track that stays.
        for identifier, sequence, field, state, still in self._connection.execute(
            "SELECT f.id, f.sequence, f.field, f.state, f.answers_still_needed"
            " FROM field_of_a_sequence f WHERE f.sequence IN (SELECT value FROM json_each(?))"
            " AND f.arrived_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM removal_record r"
            "  WHERE r.removed = f.track AND r.arrived_at IS NOT NULL) ORDER BY f.id",
            (listed,),
        ):
            key = (SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field))))
            # An annotation batch asks nothing on a Final row, whatever need the row stores.
            is_final = FieldState(str(state)) is FieldState.FINAL
            found[key].append(
                (
                    FieldOfASequenceId(uuid.UUID(str(identifier))),
                    FieldState(str(state)),
                    0 if is_final else int(still),
                )
            )
        return found
