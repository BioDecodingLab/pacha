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
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.field_reading import joined_no_other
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


# A set ends with the first cut into batches, and nothing more of it is read (D-868). The batch's
# row names the set, so the end follows in whichever order the two records arrive, and a cut whose
# record turns out not to count gives the set back with the batch that it forgets (D-370).
_UNCUT_SETS: Final = (
    "SELECT id, released_at, sequences, ranked_by, released_by FROM prioritised_set"
    " WHERE NOT EXISTS (SELECT 1 FROM annotation_batch WHERE cut_from = prioritised_set.id)"
    " ORDER BY released_at, id"
)


def _uncut_sets(connection: sqlite3.Connection) -> list[PrioritisedSet]:
    return [
        PrioritisedSet(
            id=RecordId(UUID(str(identifier))),
            released_at=dt.datetime.fromisoformat(str(released_at)),
            sequences=tuple(SequenceId(UUID(str(each))) for each in json.loads(str(sequences))),
            ranked_by=ModelId(UUID(str(ranked_by))),
            released_by=PersonId(UUID(str(released_by))),
        )
        for identifier, released_at, sequences, ranked_by, released_by in connection.execute(
            _UNCUT_SETS
        )
    ]


def _uncut_set(connection: sqlite3.Connection, released: PrioritisedSetId) -> PrioritisedSet | None:
    return next((each for each in _uncut_sets(connection) if each.id == released), None)


def unannotated_among(
    connection: sqlite3.Connection, covered: Collection[SequenceId]
) -> set[SequenceId]:
    """Find the sequences of a scope that hold a field nobody has asked yet (A81).

    A field of a track that joined another has no answer of its own, yet the people who drew the
    track answered the animal, so the field makes no sequence unannotated.

    Args:
        connection: The connection to Annotation's own file.
        covered: The sequences that the scope covers.

    Returns:
        Those with at least one field in the state Unannotated.
    """
    rows = connection.execute(
        "SELECT DISTINCT f.sequence"  # noqa: S608  # nosec B608  # Fixed text, no value.
        " FROM field_of_a_sequence f WHERE f.state = ?"
        " AND f.sequence IN (SELECT value FROM json_each(?))"
        f" AND {joined_no_other('f')}",
        (FieldState.UNANNOTATED.value, identifier_list(covered)),
    )
    return {SequenceId(UUID(str(row[0]))) for row in rows}


def held_among(
    connection: sqlite3.Connection, sequences: Collection[SequenceId]
) -> list[HeldSequence]:
    """Find which of the sequences an open annotation batch or a released set holds.

    A set holds its sequences until a coordinator first cuts it into batches (D-868). A sequence in
    two open batches names the first by code, and a sequence in two sets names the set released
    first (UC-20 E4.1).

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
    for released in _uncut_sets(connection):
        for member in released.sequences:
            by_set.setdefault(str(member), str(released.id))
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


def released_sequences(
    connection: sqlite3.Connection, released: PrioritisedSetId
) -> list[SequenceId]:
    """Give the sequences of a released set in the order released, the best rank first.

    The order is the only record of each sequence's rank (UC-06 V3.2, D-533).

    Args:
        connection: The connection to Annotation's own file.
        released: The set.

    Returns:
        Its sequences.

    Raises:
        UnknownIdentifierError: When this computer holds no such set, or a cut ended it.
    """
    found = _uncut_set(connection, released)
    if found is None:
        message = f"no prioritised set has the identifier {released}"
        raise UnknownIdentifierError(message)
    return list(found.sequences)


def set_ranks(
    connection: sqlite3.Connection, released: PrioritisedSetId | None
) -> dict[SequenceId, int]:
    """Give the rank of each sequence of a released set, 1 for the first released.

    Args:
        connection: The connection to Annotation's own file.
        released: The set that a request or a lock names, or None for any other level.

    Returns:
        The rank of each of its sequences. None has one when the level is not a set, or when a cut
        ended the set, since a sequence that the cut left out keeps no rank (D-868).
    """
    found = None if released is None else _uncut_set(connection, released)
    if found is None:
        return {}
    return {sequence: rank for rank, sequence in enumerate(found.sequences, start=1)}


def latest_set(connection: sqlite3.Connection, expert: PersonId) -> PrioritisedSet | None:
    """Read the set that an expert released last.

    Args:
        connection: The connection to Annotation's own file.
        expert: The expert.

    Returns:
        The set, or None when she released none or a coordinator cut every one of hers.
    """
    hers = [each for each in _uncut_sets(connection) if each.released_by == expert]
    return hers[-1] if hers else None
