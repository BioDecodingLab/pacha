"""How individual fields read while the undoing of a merge waits to arrive (UC-49 V5.2).

The undoing shows in the merge's row as soon as its author's computer writes it, while the
consensus rule reads it only once it arrives (D-370). Until then, a track and the state of its
individual field still say what the merge made of them. The reads of sightings and of pending
sequences therefore judge those fields again with the undoing, and write nothing, so each
individual shows its own sightings (D-1015). The judgement reads the experts on hand as the
subscriber does, so a field that is Final because no expert was active stays Final (D-273, D-947).
"""

import sqlite3
import uuid
from dataclasses import dataclass

from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.merges import fields_naming, waiting_undoings
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    SequenceId,
    TrackId,
)


@dataclass(frozen=True, slots=True)
class FieldAhead:
    """One individual field as it will stand once the waiting undoings arrive.

    Attributes:
        field: The field of the sequence.
        track: The animal that the field describes.
        sequence: The sequence of that animal.
        state: The state that the field will have.
        individual: The individual on which it will be Final, or None when it will name none.
    """

    field: FieldOfASequenceId
    track: TrackId
    sequence: SequenceId
    state: FieldState
    individual: IndividualId | None


def fields_ahead(
    connection: sqlite3.Connection, experts: ExpertsInForce | None
) -> list[FieldAhead]:
    """Judge again each individual field that a waiting undoing changes.

    A track that a join or a give ended is left out, since it is no animal any more
    (UC-02 V7.4).

    Args:
        connection: The connection to Annotation's own file.
        experts: Reads the experts on hand when each answer arrived, or None to waive nothing.

    Returns:
        The fields, in the order of their identifiers; none while no undoing waits.
    """
    undoings = waiting_undoings(connection)
    if not undoings:
        return []
    states = FieldStates(connection, experts)
    named = {str(value) for move in undoings for value in (move.absorbed, move.kept)}
    ahead: list[FieldAhead] = []
    for field in fields_naming(connection, named):
        row = connection.execute(
            "SELECT track, sequence FROM field_of_a_sequence WHERE id = ?"
            " AND track NOT IN (SELECT removed FROM removal_record)",
            (str(field),),
        ).fetchone()
        judgement = states.judgement_once_arrived(field, undoings)
        if row is None or judgement is None:
            continue
        value = next(iter(judgement.final_values), None)
        ahead.append(
            FieldAhead(
                field=field,
                track=TrackId(uuid.UUID(str(row[0]))),
                sequence=SequenceId(uuid.UUID(str(row[1]))),
                state=judgement.state,
                individual=None if value is None else IndividualId(value),
            )
        )
    return ahead
