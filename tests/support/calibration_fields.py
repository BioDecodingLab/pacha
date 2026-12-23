"""Answers written straight into Annotation's file, on which the calibration and its report rest.

A calibration reads months of answers, and a record for each of them would take a scenario minutes.
The helpers therefore write the rows that the answers' handlers would write, at arrivals that the
test names, and the judge then derives each field's state as it does for a record.
"""

import datetime as dt
import json
import uuid
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from sqlite3 import Connection
from typing import Final

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.review_queue import entry_identifier
from pacha.annotation.experts_check import ExpertsCheckId, batch_of
from pacha.shared_kernel.enumerations import AnswerKind, BoxKind, ReviewReason, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
)
from tests.support.annotation import SEEDED_ARRIVAL

_ANSWER: Final = (
    "INSERT INTO answer (id, answer_kind, flagged, time_estimated, author_role, counted,"
    " accepted_proposal, locked, not_blind, blanked, state, classified_by, picked_views,"
    " accepted_from) VALUES (?, ?, 0, 0, ?, 1, ?, 0, ?, 0, 'Current', ?, '[]', '[]')"
)


@dataclass(frozen=True)
class Reply:
    """One person's answer on one field of a sequence.

    Attributes:
        person: Who answered.
        gives: The value of a list, or the number of a number field; an answer of another kind
            than a value leaves it out.
        at: When the answer arrived.
        role: The role that the answer keeps.
        read_others: Whether she had read the others' answers.
        accepted: Whether she accepted a model's proposal.
        kind: Whether she gave a value, said that nothing is visible, or answered unknown.
    """

    person: PersonId
    gives: FieldValueId | float
    at: dt.datetime
    role: Role = Role.ANNOTATOR
    read_others: bool = False
    accepted: bool = False
    kind: AnswerKind = AnswerKind.VALUE


def write_field(
    connection: Connection,
    sequence: SequenceId,
    observation_field: ObservationFieldId,
    replies: Iterable[Reply],
) -> FieldOfASequenceId:
    """Write a field of a sequence with its answers, and let the judge derive its state.

    Args:
        connection: The module's own file, inside a transaction.
        sequence: The sequence.
        observation_field: The observation field.
        replies: The answers on it.

    Returns:
        The field.
    """
    field = FieldOfASequenceId(uuid.uuid4())
    connection.execute(
        "INSERT INTO field_of_a_sequence (id, state, final_kind, lead, answers_still_needed,"
        " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
        " refused, arrived_at, sequence, shown_by, field)"
        " VALUES (?, 'Unannotated', NULL, 0.0, 3, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
        (str(field), SEEDED_ARRIVAL, str(sequence), str(observation_field)),
    )
    add_replies(connection, field, replies)
    return field


def add_replies(
    connection: Connection, field: FieldOfASequenceId, replies: Iterable[Reply]
) -> None:
    """Write more answers on a field, and let the judge derive its state again.

    Args:
        connection: The module's own file, inside a transaction.
        field: The field.
        replies: The answers.
    """
    ((sequence,),) = connection.execute(
        "SELECT sequence FROM field_of_a_sequence WHERE id = ?", (str(field),)
    ).fetchall()
    for reply in replies:
        answer, at = str(uuid.uuid4()), to_column(reply.at)
        valued = reply.kind is AnswerKind.VALUE
        number = reply.gives if valued and isinstance(reply.gives, float) else None
        connection.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
            " VALUES (?, 'human', ?, ?, ?, ?, ?, NULL)",
            (answer, at, at, number, sequence, str(field)),
        )
        marks = (int(reply.accepted), int(reply.read_others))
        connection.execute(
            _ANSWER, (answer, reply.kind.value, reply.role.value, *marks, str(reply.person))
        )
        if valued and number is None:
            connection.execute(
                "INSERT INTO observation_values VALUES (?, ?)", (answer, str(reply.gives))
            )
    FieldStates(connection).derive(field)


def draw_at_random(connection: Connection, field: FieldOfASequenceId, at: dt.datetime) -> None:
    """Send a field to an expert as a random check, as the draw does (D-721).

    The queue keeps one entry for each field and reason, and a field that stayed Final keeps the
    entry of its earlier draw. The judge draws the fields of these helpers too, so a field that it
    took already keeps that draw.

    Args:
        connection: The module's own file, inside a transaction.
        field: The field.
        at: When the draw took it.
    """
    connection.execute(
        "INSERT OR IGNORE INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
        " raised_by, field_of_a_sequence, entered_queue_record, first_drawn_at,"
        " first_drawn_record) VALUES (?1, ?2, ?3, 0, NULL, ?4, ?5, ?3, ?5)",
        (
            str(entry_identifier(field, ReviewReason.RANDOM_CHECK)),
            ReviewReason.RANDOM_CHECK.value,
            to_column(at),
            str(field),
            str(uuid.uuid4()),
        ),
    )


def start_experts_check(
    connection: Connection,
    organisation: OrganisationId,
    drawn: Mapping[FieldOfASequenceId, SequenceId],
    experts: Collection[PersonId],
    at: dt.datetime,
) -> None:
    """Give the experts the same fields, as an experts' check does (UC-47 V6).

    Args:
        connection: The module's own file, inside a transaction.
        organisation: The organisation.
        drawn: The fields that the check drew, each with its sequence.
        experts: The people whom it asks, each through a review batch that holds every field.
        at: When it started.
    """
    check = ExpertsCheckId(uuid.uuid4())
    connection.execute(
        "INSERT INTO experts_check (id, organisation, whole, surveys, started_at, started_record,"
        " experts, sequences) VALUES (?, ?, 1, '[]', ?, ?, ?, ?)",
        (
            str(check),
            str(organisation),
            to_column(at),
            str(uuid.uuid4()),
            json.dumps([str(expert) for expert in experts]),
            json.dumps(sorted({str(sequence) for sequence in drawn.values()})),
        ),
    )
    connection.executemany(
        "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
        " VALUES (?, '{}', 1, ?, ?)",
        [
            (str(uuid.uuid4()), str(batch_of(check, expert)), str(field))
            for expert in experts
            for field in drawn
        ],
    )


def detect_animal(
    connection: Connection,
    sequence: SequenceId,
    score: float,
    kind: BoxKind = BoxKind.DETECTED,
) -> None:
    """Write a box on a sequence, a detector's one by default.

    Args:
        connection: The module's own file, inside a transaction.
        sequence: The sequence.
        score: How sure the detector was of it.
        kind: Whether the detector found it, or a person drew it.
    """
    track = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO track (id, number, kind, origin, sequence, individual)"
        " VALUES (?, 1, 'animal', 'model', ?, NULL)",
        (track, str(sequence)),
    )
    connection.execute(
        "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
        " VALUES (?, '[0.1, 0.1, 0.2, 0.2]', ?, ?, NULL, ?, ?, ?)",
        (str(uuid.uuid4()), kind.value, score, str(uuid.uuid4()), str(uuid.uuid4()), track),
    )
