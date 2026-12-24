"""An escalation of one field, seeded as the handler of its record writes its rows (UC-19)."""

import uuid

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId


def seed_escalation(
    own: OwnFile, *, holder: PersonId, sender: PersonId, field: FieldOfASequenceId
) -> str:
    """Seed an Issued escalation of one field, which arrived.

    Args:
        own: Annotation's file.
        holder: The person who receives the field.
        sender: The person who escalated it.
        field: The field of a sequence.

    Returns:
        The escalation's identifier.
    """
    escalation = str(uuid.uuid4())
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind, last_answer_at,"
            " completed_at, state, holder, assigned_by)"
            " VALUES (?, '2030-01-07T09:30:00.000000+00:00', NULL, NULL, 'escalation', NULL, NULL,"
            " 'Issued', ?, ?)",
            (escalation, str(holder), str(sender)),
        )
        connection.execute("INSERT INTO escalation (id, arrived) VALUES (?, 1)", (escalation,))
        connection.execute(
            "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " VALUES (?, ?)",
            (escalation, str(field)),
        )
    return escalation
