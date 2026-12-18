"""What an expert reads of the sequences she ranks and of the sets she released (UC-20).

The ranking itself comes from the models' stored results, which Models and datasets owns and the
module reads through its view (D-868, D-1038). This module reads Annotation's own file for the
rest: which sequences of a scope are still unannotated, which of them an open batch or a released
set already holds, and the set that an expert released last. It writes nothing (D-1057).
"""

import datetime as dt
import json
import sqlite3
from collections.abc import Collection
from typing import Final
from uuid import UUID

from pacha.annotation.domain import PrioritisedSet
from pacha.shared_kernel.dtos import HeldSequence
from pacha.shared_kernel.enumerations import BatchState, FieldState
from pacha.shared_kernel.identifiers import (
    BatchId,
    ModelId,
    PersonId,
    PrioritisedSetId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.views import identifier_list

DEFAULT_DETECTION_THRESHOLD: Final = 0.2
"""The detection threshold of a detector whose expert set none (D-965)."""

_HELD_BY_A_BATCH: Final = (
    "SELECT m.sequence, m.batch FROM batch_membership m JOIN batch b ON b.id = m.batch"
    " JOIN annotation_batch a ON a.id = b.id WHERE m.held = 1 AND b.state = ?"
    " AND m.sequence IN (SELECT value FROM json_each(?)) ORDER BY b.code, b.id"
)


def unannotated_among(
    connection: sqlite3.Connection, covered: Collection[SequenceId]
) -> set[SequenceId]:
    """Find the sequences of a scope that hold a field nobody has asked yet (A81).

    Args:
        connection: The connection to Annotation's own file.
        covered: The sequences that the scope covers.

    Returns:
        Those with at least one field in the state Unannotated.
    """
    rows = connection.execute(
        "SELECT DISTINCT sequence FROM field_of_a_sequence WHERE state = ?"
        " AND sequence IN (SELECT value FROM json_each(?))",
        (FieldState.UNANNOTATED.value, identifier_list(covered)),
    )
    return {SequenceId(UUID(str(row[0]))) for row in rows}


def held_among(
    connection: sqlite3.Connection, sequences: Collection[SequenceId]
) -> list[HeldSequence]:
    """Find which of the sequences an open annotation batch or a released set holds.

    A set stays in the file until a coordinator first cuts it into batches (D-868), so every set
    that the file holds is one not yet cut. A sequence in two open batches names the first by code,
    and a sequence in two sets names the set released first (UC-20 E4.1).

    Args:
        connection: The connection to Annotation's own file.
        sequences: The sequences of the expert's set.

    Returns:
        One entry for each sequence that is held, in the order given.
    """
    by_batch: dict[str, str] = {}
    for sequence, batch in connection.execute(
        _HELD_BY_A_BATCH, (BatchState.OPEN.value, identifier_list(sequences))
    ):
        by_batch.setdefault(str(sequence), str(batch))
    by_set: dict[str, str] = {}
    for identifier, listed in connection.execute(
        "SELECT id, sequences FROM prioritised_set ORDER BY released_at, id"
    ):
        for sequence in json.loads(str(listed)):
            by_set.setdefault(str(sequence), str(identifier))
    held = []
    for sequence in sequences:
        batch, within = by_batch.get(str(sequence)), by_set.get(str(sequence))
        if batch is not None or within is not None:
            held.append(
                HeldSequence(
                    sequence=sequence,
                    held_by=None if batch is None else BatchId(UUID(batch)),
                    in_set=None if within is None else PrioritisedSetId(UUID(within)),
                )
            )
    return held


def latest_set(connection: sqlite3.Connection, expert: PersonId) -> PrioritisedSet | None:
    """Read the set that an expert released last.

    Args:
        connection: The connection to Annotation's own file.
        expert: The expert.

    Returns:
        The set, or None when she released none or a coordinator cut every one of hers.
    """
    row = connection.execute(
        "SELECT id, released_at, sequences, ranked_by FROM prioritised_set WHERE released_by = ?"
        " ORDER BY released_at DESC, id DESC LIMIT 1",
        (str(expert),),
    ).fetchone()
    if row is None:
        return None
    return PrioritisedSet(
        id=RecordId(UUID(str(row[0]))),
        released_at=dt.datetime.fromisoformat(str(row[1])),
        sequences=tuple(SequenceId(UUID(str(each))) for each in json.loads(str(row[2]))),
        ranked_by=ModelId(UUID(str(row[3]))),
        released_by=expert,
    )
