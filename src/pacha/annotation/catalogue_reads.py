"""The reads behind the screens of the catalogue of individuals (UC-49).

The reads take Annotation's own file, change nothing and give plain rows; the service adds the
file states that Media holds, the stations that the Field register holds and the names that
Synchronisation and membership holds (D-1057). The rows that they read are those that the
handlers of pacha.annotation.catalogue derive from the records.
"""

import datetime as dt
import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Final

from pacha.annotation import domain
from pacha.annotation.individual_reads import HELD_BY_MERGES
from pacha.shared_kernel.enumerations import FieldKind, FieldState, Flank, IndividualState
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    MergeId,
    PersonId,
    SpeciesId,
)

# Whether an animal whose answers named the individual is now Final on another species, which is
# what an expert's correction of the species leaves behind (UC-49 main-delete.1, D-286).
_SPECIES_CORRECTED: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT EXISTS (SELECT 1 FROM observation o"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " JOIN field_of_a_sequence s ON s.track = f.track"
    " JOIN observation_field k ON k.id = s.field AND k.kind = ?"
    " WHERE o.named_individual IN (SELECT id FROM held) AND s.state = ?"
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence_final_values v"
    " JOIN individual i ON i.species = v.field_value"
    " WHERE v.field_of_a_sequence = s.id AND i.id = ?))"
)
_LISTED: Final = (
    "SELECT id FROM individual WHERE species = ? AND state = ? AND code IS NOT NULL"
    " ORDER BY code, id"
)
# The merges in force that joined the individual with another, with who made each: the author of
# the version that created the merge (UC-49 V5.1, D-580).
_MERGES_IN_FORCE: Final = (
    "SELECT m.id, k.code, a.code, v.author, m.merged_at FROM merge m"
    " JOIN individual k ON k.id = m.kept JOIN individual a ON a.id = m.absorbed"
    " JOIN catalogue_version v ON v.entity = m.id AND v.supersedes IS NULL AND v.counts = 1"
    " WHERE m.undone_at IS NULL AND (m.kept = ? OR m.absorbed = ?) ORDER BY m.merged_at, m.id"
)


@dataclass(frozen=True, slots=True)
class IndividualRow:  # pylint: disable=too-many-instance-attributes  # One flat row.
    """One individual as the catalogue's row gives it.

    Attributes:
        individual: The individual.
        species: Its species.
        code: Its code, or None for a proposal that has none yet.
        description: The description of its marks, empty when it has none.
        deleted: Whether an expert deleted it; its record and code stay (UC-49 E1).
        state: Where it stands, derived from its deletion and the standing merges.
        version: The number of the version shown.
        characteristics: The characteristics that it carries.
    """

    individual: IndividualId
    species: SpeciesId
    code: str | None
    description: str
    deleted: bool
    state: IndividualState
    version: int
    characteristics: frozenset[CharacteristicId]


@dataclass(frozen=True, slots=True)
class PhotoRow:
    """One reference photo of an individual, without what Media keeps of its file.

    Attributes:
        medium: The medium that holds the photo.
        flank: The flank it shows.
        best: Whether an expert marked it as the one the catalogue's list shows.
    """

    medium: MediaId
    flank: Flank
    best: bool


@dataclass(frozen=True, slots=True)
class MergeInForce:
    """One merge that nobody undid.

    Attributes:
        merge: The merge.
        kept: The code that the merge kept.
        absorbed: The code that it absorbed.
        author: Who made it.
        merged_at: When it was made.
    """

    merge: MergeId
    kept: str
    absorbed: str
    author: PersonId
    merged_at: dt.datetime


@dataclass(frozen=True, slots=True)
class UndoneMerge:
    """The two individuals that an undone merge had joined.

    Attributes:
        kept: The individual whose code the merge kept.
        absorbed: The individual that had joined it.
    """

    kept: IndividualId
    absorbed: IndividualId


class CatalogueReads:
    """Reads individuals, their photos, their characteristics and their merges."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection, open for reading.
        """
        self._connection = connection

    def individual(self, individual: IndividualId) -> IndividualRow | None:
        """Read one individual's row.

        Args:
            individual: The individual.

        Returns:
            The row, or None when the file holds no such individual.
        """
        row = self._connection.execute(
            "SELECT species, code, description, deleted_at, state, version FROM individual"
            " WHERE id = ?",
            (str(individual),),
        ).fetchone()
        if row is None:
            return None
        species, code, description, deleted_at, state, version = row
        return IndividualRow(
            individual=individual,
            species=SpeciesId(uuid.UUID(str(species))),
            code=None if code is None else str(code),
            description="" if description is None else str(description),
            deleted=deleted_at is not None,
            state=IndividualState(str(state)),
            version=int(version),
            characteristics=frozenset(
                CharacteristicId(uuid.UUID(str(found)))
                for (found,) in self._connection.execute(
                    "SELECT characteristic FROM individual_characteristics WHERE individual = ?",
                    (str(individual),),
                )
            ),
        )

    def listed(self, species: SpeciesId) -> list[IndividualId]:
        """Read the individuals that the catalogue lists for a species.

        A merged individual and a deleted one stay out, and so does a proposal that has no
        code yet, since the catalogue's list shows each individual by its code.

        Args:
            species: The species.

        Returns:
            The individuals, in the order of their codes.
        """
        rows = self._connection.execute(
            _LISTED, (str(species), IndividualState.CONFIRMED.value)
        ).fetchall()
        return [IndividualId(uuid.UUID(str(found))) for (found,) in rows]

    def codes_held(self) -> list[str]:
        """Read every code that any individual holds, merged and deleted ones included (I-16).

        Returns:
            The codes, in no set order.
        """
        rows = self._connection.execute("SELECT code FROM individual WHERE code IS NOT NULL")
        return [str(code) for (code,) in rows]

    def photos(self, individual: IndividualId) -> list[PhotoRow]:
        """Read the reference photos that an individual shows.

        The photo marked best comes first and the newest one first after it, so the first photo
        is the one that the catalogue's list shows (UC-49 main-update.1, C48.best).

        Args:
            individual: The individual.

        Returns:
            The photos in that order.
        """
        rows = self._connection.execute(
            "SELECT medium, flank, best FROM reference_photo WHERE individual = ?"
            " ORDER BY best DESC, added_at DESC, id",
            (str(individual),),
        ).fetchall()
        return [
            PhotoRow(MediaId(uuid.UUID(str(medium))), Flank(str(flank)), bool(best))
            for medium, flank, best in rows
        ]

    def characteristics_of(self, species: SpeciesId) -> list[tuple[CharacteristicId, str]]:
        """Read the list of characteristics kept for a species, each with its wording.

        Args:
            species: The species.

        Returns:
            The characteristics with their wording in its original language, in the order of
            their identifiers.
        """
        rows = self._connection.execute(
            "SELECT id, wording FROM characteristic WHERE species = ? ORDER BY id",
            (str(species),),
        ).fetchall()
        return [
            (
                CharacteristicId(uuid.UUID(str(identifier))),
                domain.wording_from_json(json.loads(str(wording))).original,
            )
            for identifier, wording in rows
        ]

    def species_corrected(self, individual: IndividualId) -> bool:
        """Tell whether an animal that answers named it on is now Final on another species.

        Args:
            individual: The individual.

        Returns:
            True when a correction of the species left such an animal.
        """
        (found,) = self._connection.execute(
            _SPECIES_CORRECTED,
            (str(individual), FieldKind.SPECIES.value, FieldState.FINAL.value, str(individual)),
        ).fetchone()
        return bool(found)

    def merges_in_force(self, individual: IndividualId) -> list[MergeInForce]:
        """Read the merges that nobody undid and that joined the individual with another.

        Args:
            individual: The individual.

        Returns:
            The merges, the oldest first.
        """
        rows = self._connection.execute(
            _MERGES_IN_FORCE, (str(individual), str(individual))
        ).fetchall()
        return [
            MergeInForce(
                merge=MergeId(uuid.UUID(str(merge))),
                kept=str(kept),
                absorbed=str(absorbed),
                author=PersonId(uuid.UUID(str(author))),
                merged_at=dt.datetime.fromisoformat(str(merged_at)),
            )
            for merge, kept, absorbed, author, merged_at in rows
        ]

    def undone_merge(self, merge: MergeId) -> UndoneMerge | None:
        """Read the two individuals of a merge that an expert undid.

        Args:
            merge: The merge.

        Returns:
            The two, or None when the file holds no such merge or the merge still stands.
        """
        row = self._connection.execute(
            "SELECT kept, absorbed FROM merge WHERE id = ? AND undone_at IS NOT NULL",
            (str(merge),),
        ).fetchone()
        if row is None:
            return None
        return UndoneMerge(
            IndividualId(uuid.UUID(str(row[0]))), IndividualId(uuid.UUID(str(row[1])))
        )
