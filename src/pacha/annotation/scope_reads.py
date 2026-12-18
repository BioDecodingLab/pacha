"""What an export's screen reads of Annotation's file: who shows in the scope and what it holds.

The screen of an export asks Annotation two things before it writes a package: how many media show
a person, and which species the scope holds, the sensitive ones marked (UC-11 E2.1, V1.1). Each
read is one fixed statement over Annotation's own file, and the sequences of the scope arrive as
one JSON list, so no statement is built from a request (D-1057).
"""

import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.shared_kernel.dtos import ScopeSpecies
from pacha.shared_kernel.enumerations import FieldKind, FieldState, TrackKind
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from pacha.shared_kernel.views import identifier_list

# A track of kind person, whoever made it, lights each medium that holds one of its boxes: an
# annotator's answer and a program's proposal both draw one (UC-11 E2.1, D-760).
_PEOPLE: Final = (
    'SELECT DISTINCT b."medium" FROM "track" t JOIN "bounding_box" b ON b."track" = t."id"'
    ' WHERE t."kind" = ? AND t."sequence" IN (SELECT "value" FROM json_each(?))'
)
# A species field gives its species only once it is Final, and the species row keeps the mark
# that the organisation's list gives it (UC-11 V1.1, D-949).
_SPECIES: Final = (
    'SELECT DISTINCT sp."scientific_name", sp."sensitive" FROM "field_of_a_sequence" f'
    ' JOIN "observation_field" fld ON fld."id" = f."field"'
    ' JOIN "field_of_a_sequence_final_values" v ON v."field_of_a_sequence" = f."id"'
    ' JOIN "species" sp ON sp."id" = v."field_value"'
    ' WHERE fld."kind" = ? AND f."state" = ?'
    ' AND f."sequence" IN (SELECT "value" FROM json_each(?))'
    ' ORDER BY sp."scientific_name", sp."sensitive"'
)


def media_showing_people(
    connection: sqlite3.Connection, sequences: Collection[SequenceId]
) -> frozenset[MediaId]:
    """Find the media that a track of a person lights in the given sequences.

    Args:
        connection: Annotation's own file.
        sequences: The sequences of the export's scope.

    Returns:
        The media, each once.
    """
    rows = connection.execute(_PEOPLE, (TrackKind.PERSON.value, identifier_list(sequences)))
    return frozenset(MediaId(uuid.UUID(str(medium))) for (medium,) in rows)


def species_in(
    connection: sqlite3.Connection, sequences: Collection[SequenceId]
) -> list[ScopeSpecies]:
    """List the species that the species fields of the given sequences hold as Final.

    Args:
        connection: Annotation's own file.
        sequences: The sequences of the export's scope.

    Returns:
        Each species once, in the alphabetical order of its scientific name, with the mark that
        the organisation's list gives it.
    """
    rows = connection.execute(
        _SPECIES, (FieldKind.SPECIES.value, FieldState.FINAL.value, identifier_list(sequences))
    )
    return [ScopeSpecies(scientific_name=str(name), sensitive=bool(mark)) for name, mark in rows]
