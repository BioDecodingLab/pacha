"""What the fields of a batch still need, read from Annotation's own file (UC-07 main.1, main.2).

A batch asks fields of sequences, and a sequence gets the row of a field only once an answer or a
track gives it one (D-235). A field with no row has no answer, so the rule counts it as an
ordinary species, the outcome that needs the fewest people (UC-07 step 2). A field with a row
needs what its judgement says. The distribution screens read the answers and the people that each
field still needs through this class. The counting stays apart from the queries that show it, so a
change of the counting touches one place (C15 of D-1066).
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.domain import OpenField
from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)


@dataclass(frozen=True)
class FieldNeed:
    """What one open field of one sequence still needs.

    Attributes:
        row: The field's row, or None while no answer gave it one.
        sequence: The sequence.
        field: The observation field.
        still_needed: The agreeing answers that the field still needs.
        more_people: The further agreeing people that the field takes before it becomes Final or
            goes to the experts; 0 when the need was read from the stored row alone.
        answered: The people whose answer on the field stands.
    """

    row: FieldOfASequenceId | None
    sequence: SequenceId
    field: ObservationFieldId
    still_needed: int
    more_people: int
    answered: frozenset[PersonId]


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
        self._unanswered: dict[ObservationFieldId, FieldJudgement | None] = {}

    def of(
        self, open_fields: Iterable[OpenField], *, exact: bool = False, review: bool = False
    ) -> list[FieldNeed]:
        """Give the need of each open field, in the order of the sequences and fields.

        A field with several rows, one for each animal, gives one need for each row that is not
        Final. A field with no row takes the need of an ordinary species, once for the
        observation field, whatever the sequence.

        Args:
            open_fields: The fields that the batch still needs answered.
            exact: Whether to judge each row again, which also gives the people it takes; the
                stored need is enough for a list, and judging costs a read of every answer.
            review: Whether the batch holds doubtful fields, which take experts and no annotators.

        Returns:
            The needs.
        """
        listed = sorted(open_fields, key=lambda each: (str(each.sequence), str(each.field)))
        rows = self._rows({field.sequence for field in listed})
        needs: list[FieldNeed] = []
        for each in listed:
            kept = rows.get((each.sequence, each.field))
            if not kept:
                judged = self._without_row(each.field)
                still, more = self._read(judged, review=review)
                needs.append(
                    FieldNeed(
                        None, each.sequence, each.field, still, more, self._who(each, review=review)
                    )
                )
                continue
            for row, state, stored in kept:
                if state is FieldState.FINAL:
                    continue
                still, more = stored, 0
                if exact:
                    judged = self._states.judgement(row)
                    still, more = (
                        (stored, 0) if judged is None else self._read(judged, review=review)
                    )
                needs.append(
                    FieldNeed(
                        row, each.sequence, each.field, still, more, self._who(each, review=review)
                    )
                )
        return needs

    def _who(self, each: OpenField, *, review: bool) -> frozenset[PersonId]:
        # A review batch takes experts and specialists only, so the annotators who answered a
        # field before it went to the experts fill none of its places (D-545).
        if not review:
            return each.answered_by
        rows = self._connection.execute(
            "SELECT DISTINCT a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE s.sequence = ? AND s.field = ? AND a.author_role IN (?, ?)",
            (str(each.sequence), str(each.field), Role.EXPERT.value, Role.SPECIALIST.value),
        ).fetchall()
        experts = {PersonId(uuid.UUID(str(row[0]))) for row in rows}
        return each.answered_by & experts

    def _without_row(self, field: ObservationFieldId) -> FieldJudgement | None:
        if field not in self._unanswered:
            self._unanswered[field] = self._states.unanswered(field)
        return self._unanswered[field]

    @staticmethod
    def _read(judged: FieldJudgement | None, *, review: bool) -> tuple[int, int]:
        # An organisation with no rule yet judges nothing, so its fields need and take nobody.
        if judged is None:
            return 0, 0
        more = judged.more_experts if review else judged.more_annotators
        return judged.answers_still_needed, more

    def _rows(
        self, sequences: set[SequenceId]
    ) -> dict[
        tuple[SequenceId, ObservationFieldId], list[tuple[FieldOfASequenceId, FieldState, int]]
    ]:
        found: dict[
            tuple[SequenceId, ObservationFieldId],
            list[tuple[FieldOfASequenceId, FieldState, int]],
        ] = defaultdict(list)
        listed = json.dumps(sorted(str(sequence) for sequence in sequences))
        for identifier, sequence, field, state, still in self._connection.execute(
            "SELECT id, sequence, field, state, answers_still_needed FROM field_of_a_sequence"
            " WHERE sequence IN (SELECT value FROM json_each(?)) ORDER BY id",
            (listed,),
        ):
            key = (SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field))))
            found[key].append(
                (FieldOfASequenceId(uuid.UUID(str(identifier))), FieldState(str(state)), int(still))
            )
        return found
