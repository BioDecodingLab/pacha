"""The reads behind the screens of an escalation: its history, why a hold ended, the evidence.

Each read takes Annotation's own file, changes nothing and gives plain rows, so the service
adds the names that the people view holds and the rules of ``escalating`` judge the rows (D-1057,
UC-19 E3 and E4, UC-21 E1).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pacha.annotation.escalating import ArrivedProposal, HoldingEnd, SequenceEvidence
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    BatchState,
    FieldState,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationId,
    PersonId,
    SequenceId,
)

# The proposals that arrived, one row for each value and one for a proposal without a value, since
# a model's latest proposal replaces its earlier one even when it names nothing. A proposal counts
# from its arrival, as an answer does (D-370).
_ARRIVED_PROPOSALS: Final = (
    "SELECT o.sequence, o.field_of_a_sequence, p.id, p.proposed_by, p.inference_run,"
    " o.classification_timestamp, p.classification_probability, v.field_value, f.camtrap_term"
    " FROM proposal p JOIN observation o ON o.id = p.id"
    " LEFT JOIN observation_values v ON v.observation = p.id"
    " LEFT JOIN field_value f ON f.id = v.field_value"
    " WHERE o.arrived_at IS NOT NULL AND o.sequence IN (SELECT value FROM json_each(?))"
    " ORDER BY p.id"
)
# Camtrap DP's observation type of a blank, which a value of the organisation may carry (D-083).
_BLANK_TERM: Final = "blank"

# Each statement names the rows of the field's observation field in its sequence, one for each
# animal, since a doubt names a sequence and a field, and the holdings and the escalations cover
# each row of it (UC-16 V4).
_HISTORY = (
    "SELECT DISTINCT a.assigned_by, a.holder, a.issued_at, a.id FROM assignment a"
    " JOIN escalation_escalated_fields ef ON ef.escalation = a.id"
    " WHERE ef.field_of_a_sequence IN (SELECT id FROM field_of_a_sequence"
    "  WHERE (sequence, field) = (SELECT sequence, field FROM field_of_a_sequence"
    "   WHERE id = :field)) ORDER BY a.issued_at, a.id"
)
_DOUBT = (
    "SELECT text FROM message WHERE escalation = :escalation AND erased = 0"
    " AND field_of_a_sequence IN (SELECT id FROM field_of_a_sequence"
    "  WHERE (sequence, field) = (SELECT sequence, field FROM field_of_a_sequence"
    "   WHERE id = :field)) ORDER BY written_at LIMIT 1"
)
_HELD_THROUGH_A_BATCH = (
    "SELECT a.state, bt.state, a.issued_at FROM assignment a"
    " JOIN batch_assignment b ON b.id = a.id JOIN batch bt ON bt.id = b.batch"
    " WHERE a.holder = :member AND EXISTS (SELECT 1 FROM held_field h"
    "  WHERE h.review_batch = b.batch AND h.field_of_a_sequence IN"
    "  (SELECT id FROM field_of_a_sequence WHERE (sequence, field) ="
    "   (SELECT sequence, field FROM field_of_a_sequence WHERE id = :field)))"
)
_ESCALATED_TO_HER = (
    "SELECT a.state, a.issued_at FROM assignment a"
    " JOIN escalation_escalated_fields ef ON ef.escalation = a.id WHERE a.holder = :member"
    " AND ef.field_of_a_sequence IN (SELECT id FROM field_of_a_sequence"
    "  WHERE (sequence, field) = (SELECT sequence, field FROM field_of_a_sequence"
    "   WHERE id = :field))"
)
# The escalation of a coordinator's replacement is no escalation of hers (UC-19 E10.1).
_ESCALATED_BY_HER = (
    "SELECT 1 FROM assignment a JOIN escalation_escalated_fields ef ON ef.escalation = a.id"
    " WHERE a.assigned_by = :member AND ef.field_of_a_sequence IN"
    " (SELECT id FROM field_of_a_sequence WHERE (sequence, field) ="
    "  (SELECT sequence, field FROM field_of_a_sequence WHERE id = :field))"
    " AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = a.id)"
)
# A discarded answer counts as no answer (D-521).
_ANSWERED = (
    "SELECT DISTINCT o.sequence FROM answer a JOIN observation o ON o.id = a.id"
    " WHERE a.state = ? AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " AND o.sequence IN (SELECT value FROM json_each(?))"
)
_ANSWERED_BY_EXPERTS = (
    "SELECT DISTINCT o.sequence FROM answer a JOIN observation o ON o.id = a.id"
    " WHERE a.state = ? AND a.counted = 1 AND a.author_role IN (?, ?)"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " AND o.sequence IN (SELECT value FROM json_each(?))"
)
_FINAL = (
    "SELECT DISTINCT sequence FROM field_of_a_sequence WHERE state = ?"
    " AND sequence IN (SELECT value FROM json_each(?))"
)


@dataclass(frozen=True, slots=True)
class EscalationRow:
    """One earlier escalation of a field, as the file keeps it.

    Attributes:
        assigned_by: The person who issued it: the expert who escalated, or the coordinator who
            replaced the person named (A25).
        holder: The person who received it.
        issued_at: When the escalation was issued.
        doubt: The words of her doubt; None when she gave none or a coordinator erased them.
    """

    assigned_by: PersonId
    holder: PersonId
    issued_at: dt.datetime
    doubt: str | None


class EscalationReads:
    """Reads the escalations of a field and the end of a person's hold on it."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection, open for reading.
        """
        self._connection = connection

    def history(self, field: FieldOfASequenceId) -> list[EscalationRow]:
        """Read the escalations that named the field, the earliest first.

        Args:
            field: The field of a sequence.

        Returns:
            One row for each escalation, with the doubt that she wrote for this field.
        """
        rows = self._connection.execute(_HISTORY, {"field": str(field)}).fetchall()
        history: list[EscalationRow] = []
        for assigned_by, holder, issued_at, escalation in rows:
            doubt = self._connection.execute(
                _DOUBT, {"escalation": str(escalation), "field": str(field)}
            ).fetchone()
            history.append(
                EscalationRow(
                    assigned_by=PersonId(uuid.UUID(str(assigned_by))),
                    holder=PersonId(uuid.UUID(str(holder))),
                    issued_at=dt.datetime.fromisoformat(str(issued_at)),
                    doubt=None if doubt is None or doubt[0] is None else str(doubt[0]),
                )
            )
        return history

    def holding_end(self, member: PersonId, field: FieldOfASequenceId) -> HoldingEnd:
        """Read what the file keeps of the end of her hold on the field.

        Args:
            member: The person who no longer holds it.
            field: The field of a sequence.

        Returns:
            Her latest assignment that held the field, whether its batch was cancelled, whether the
            field is Final and whether she escalated it.
        """
        arguments = {"member": str(member), "field": str(field)}
        held = [
            (str(issued), AssignmentState(str(state)), str(batch) == BatchState.CANCELLED.value)
            for state, batch, issued in self._connection.execute(_HELD_THROUGH_A_BATCH, arguments)
        ] + [
            (str(issued), AssignmentState(str(state)), False)
            for state, issued in self._connection.execute(_ESCALATED_TO_HER, arguments)
        ]
        latest = max(held, key=lambda each: each[0], default=None)
        (state,) = self._connection.execute(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", (str(field),)
        ).fetchone()
        return HoldingEnd(
            assignment=None if latest is None else latest[1],
            batch_cancelled=latest is not None and latest[2],
            field_final=FieldState(str(state)) is FieldState.FINAL,
            escalated_by_her=self._connection.execute(_ESCALATED_BY_HER, arguments).fetchone()
            is not None,
        )

    def arrived_proposals(self, sequences: Iterable[SequenceId]) -> list[ArrivedProposal]:
        """Read the proposals that arrived on the sequences of a scope.

        Args:
            sequences: The sequences.

        Returns:
            One proposal each, with the values it names that are no blank.
        """
        listed = json.dumps(sorted({str(sequence) for sequence in sequences}))
        named: dict[tuple[object, ...], set[FieldValueId]] = {}
        for *proposal, value, term in self._connection.execute(_ARRIVED_PROPOSALS, (listed,)):
            values = named.setdefault(tuple(proposal), set())
            if value is not None and term != _BLANK_TERM:
                values.add(FieldValueId(uuid.UUID(str(value))))
        return [
            ArrivedProposal(
                sequence=SequenceId(uuid.UUID(str(sequence))),
                field_of_a_sequence=FieldOfASequenceId(uuid.UUID(str(row))),
                proposal=ObservationId(uuid.UUID(str(identifier))),
                model=ModelId(uuid.UUID(str(model))),
                run=InferenceRunId(uuid.UUID(str(run))),
                made_at=dt.datetime.fromisoformat(str(made_at)),
                probability=None if probability is None else float(str(probability)),
                named_values=frozenset(values),
            )
            for (sequence, row, identifier, model, run, made_at, probability), values in (
                named.items()
            )
        ]

    def evidence_of(self, sequences: Iterable[SequenceId]) -> dict[SequenceId, SequenceEvidence]:
        """Read what each sequence holds that an evidence level reads.

        Args:
            sequences: The sequences of a scope.

        Returns:
            The evidence of each of them, also of a sequence that nobody answered.
        """
        wanted = sorted({str(sequence) for sequence in sequences})
        listed = json.dumps(wanted)
        final = self._column(_FINAL, FieldState.FINAL.value, listed)
        human = self._column(_ANSWERED, AnswerState.CURRENT.value, listed)
        experts = self._column(
            _ANSWERED_BY_EXPERTS,
            AnswerState.CURRENT.value,
            Role.EXPERT.value,
            Role.SPECIALIST.value,
            listed,
        )
        return {
            SequenceId(uuid.UUID(text)): SequenceEvidence(
                has_final_field=text in final,
                has_expert_answer=text in experts,
                has_human_answer=text in human,
            )
            for text in wanted
        }

    def _column(self, statement: str, *values: str) -> set[str]:
        return {str(row[0]) for row in self._connection.execute(statement, values)}
