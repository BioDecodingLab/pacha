"""The reads of Annotation's own file behind the review cut (UC-06 V5, D-1057).

A doubtful field is one observation field of one sequence, as the held field of a review batch
names it (C103). Each read takes a set of sequences and asks the file a fixed number of questions,
so a survey of thousands of sequences costs as many as one of ten. The cut itself lives in
``pacha.annotation.domain``.
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import (
    AnswerState,
    BatchState,
    FieldKind,
    FieldReaders,
    FieldState,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    SequenceId,
    SpeciesGroupId,
    TrackId,
)

# An experts' check asks the experts to repeat fields that review batches also hold, so it keeps no
# doubtful field out (I-29). Annotation batches hold memberships, so they keep none out (D-516).
_HELD: Final = (
    "SELECT f.sequence, f.field, h.review_batch FROM held_field h"
    " JOIN batch b ON b.id = h.review_batch JOIN review_batch r ON r.id = b.id"
    " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
    " WHERE h.held = 1 AND b.state = ? AND r.is_experts_check = 0"
)
_ROWS: Final = (
    "SELECT f.id, f.sequence, f.field, f.track, f.needs_another_expert, o.kind, o.readers"
    " FROM field_of_a_sequence f LEFT JOIN observation_field o ON o.id = f.field"
    " WHERE f.sequence IN (SELECT value FROM json_each(?))"
)
# A Final field names the values it became Final with, and only a Final field has any. Any other
# field names the values of its answers that count, without those a newer answer replaced or a
# coordinator discarded (D-241, D-521). A value with no species row, such as a blank's, names no
# species. A species whose group row has not arrived reads as one with no group, since records
# arrive in any order (D-1091).
_SPECIES_NAMED: Final = (
    "SELECT f.id, g.name FROM field_of_a_sequence f"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
    " JOIN species s ON s.id = v.field_value"
    ' LEFT JOIN species_group g ON g.id = s."group"'
    " WHERE f.sequence IN (SELECT value FROM json_each(:sequences))"
    " UNION ALL"
    " SELECT f.id, g.name FROM field_of_a_sequence f"
    " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
    " JOIN observation_values v ON v.observation = o.id"
    " JOIN species s ON s.id = v.field_value"
    ' LEFT JOIN species_group g ON g.id = s."group"'
    " WHERE f.state <> :final AND f.sequence IN (SELECT value FROM json_each(:sequences))"
    " AND a.counted = 1 AND a.state = :current AND o.arrived_at IS NOT NULL"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)


@dataclass(frozen=True, slots=True)
class DoubtKey:
    """One doubtful field: an observation field of one sequence (C103).

    Attributes:
        sequence: The sequence.
        field: The observation field.
    """

    sequence: SequenceId
    field: ObservationFieldId


@dataclass(frozen=True, slots=True)
class HeldDoubt:
    """One doubtful field that an open review batch holds.

    Attributes:
        doubt: The sequence and the field.
        batch: The review batch that holds it.
    """

    doubt: DoubtKey
    batch: BatchId


@dataclass(frozen=True, slots=True)
class _Row:
    """One row of a field of a sequence, with what the review cut reads of its field."""

    identifier: FieldOfASequenceId
    doubt: DoubtKey
    track: TrackId | None
    needs_another_expert: bool
    of_species: bool
    kept_to_coordinators: bool

    @classmethod
    def read(cls, values: tuple[object, ...]) -> "_Row":
        """Read one row of the statement ``_ROWS``."""
        row, sequence, of_field, track, needs, kind, readers = values
        return cls(
            FieldOfASequenceId(uuid.UUID(str(row))),
            DoubtKey(
                SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(of_field)))
            ),
            None if track is None else TrackId(uuid.UUID(str(track))),
            bool(needs),
            kind == FieldKind.SPECIES.value,
            readers == FieldReaders.COORDINATORS_ONLY.value,
        )


@dataclass(frozen=True, slots=True)
class FieldRows:
    """What the rows of some sequences' fields say about the doubts on them.

    Attributes:
        tracks: The track that each row describes, None for a row of the whole sequence (A83).
        species_rows: The rows of the species field on each sequence.
        named: The species group of each species that a species row names, None for no group.
        listed: The doubtful fields on the coordinators' list «necesita otro experto o un
            especialista» (D-914, D-941).
        kept: The fields that only coordinators may answer (D-1021).
    """

    tracks: Mapping[FieldOfASequenceId, TrackId | None]
    species_rows: Mapping[SequenceId, list[FieldOfASequenceId]]
    named: Mapping[FieldOfASequenceId, list[str | None]]
    listed: frozenset[DoubtKey]
    kept: frozenset[ObservationFieldId]

    def groups_named(
        self, sequence: SequenceId, doubted: Collection[FieldOfASequenceId]
    ) -> list[str | None]:
        """Give the group of every species that places a doubtful field (UC-06 V5, A83).

        Each doubted row takes the species of its own animal. A row of the whole sequence, or of
        an animal with no species row, takes every species of the sequence.

        Args:
            sequence: The sequence of the doubtful field.
            doubted: The rows on which it waits.

        Returns:
            One entry for each species that each placing row names, None for one with no group.
        """
        all_rows = self.species_rows.get(sequence, [])
        placing: set[FieldOfASequenceId] = set()
        for row in doubted:
            track = self.tracks.get(row)
            of_animal = [each for each in all_rows if track and self.tracks[each] == track]
            placing.update(of_animal or all_rows)
        return [group for row in placing for group in self.named.get(row, [])]


class DoubtRows:
    """Reads the doubtful fields' holdings and species from Annotation's own file (D-1057)."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection that the module's service reads through.
        """
        self._connection = connection

    def held(self) -> list[HeldDoubt]:
        """Read the doubtful fields that open review batches hold.

        Returns:
            Each held doubtful field with its batch.
        """
        rows = self._connection.execute(_HELD, (BatchState.OPEN.value,))
        return [
            HeldDoubt(
                DoubtKey(
                    SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field)))
                ),
                BatchId(uuid.UUID(str(batch))),
            )
            for sequence, field, batch in rows
        ]

    def rows_of(self, sequences: Collection[SequenceId]) -> FieldRows:
        """Read what places and lists the doubtful fields of some sequences.

        Args:
            sequences: The sequences.

        Returns:
            The rows' tracks, the species named, the coordinators' list and the fields kept to
            coordinators.
        """
        wanted = json.dumps([str(sequence) for sequence in sequences])
        rows = [_Row.read(values) for values in self._connection.execute(_ROWS, (wanted,))]
        species_rows: defaultdict[SequenceId, list[FieldOfASequenceId]] = defaultdict(list)
        for each in rows:
            if each.of_species:
                species_rows[each.doubt.sequence].append(each.identifier)
        return FieldRows(
            tracks={each.identifier: each.track for each in rows},
            species_rows=species_rows,
            named=self._groups_named(wanted),
            listed=frozenset(each.doubt for each in rows if each.needs_another_expert),
            kept=frozenset(each.doubt.field for each in rows if each.kept_to_coordinators),
        )

    def _groups_named(self, wanted: str) -> dict[FieldOfASequenceId, list[str | None]]:
        named: defaultdict[FieldOfASequenceId, list[str | None]] = defaultdict(list)
        parameters = {
            "final": FieldState.FINAL.value,
            "current": AnswerState.CURRENT.value,
            "sequences": wanted,
        }
        for row, group in self._connection.execute(_SPECIES_NAMED, parameters):
            named[FieldOfASequenceId(uuid.UUID(str(row)))].append(
                None if group is None else str(group)
            )
        return named

    def group_named(self, name: str | None) -> SpeciesGroupId | None:
        """Find the species group of a name, which is unique in the organisation (C44).

        Args:
            name: The name that a proposal gives, or None.

        Returns:
            The group, or None when no group has the name.
        """
        row = self._connection.execute(
            "SELECT id FROM species_group WHERE name = ? ORDER BY id LIMIT 1", (name,)
        ).fetchone()
        return None if row is None else SpeciesGroupId(uuid.UUID(str(row[0])))

    def group_of(self, batch: BatchId) -> tuple[str | None, SpeciesGroupId | None]:
        """Read the species group that a review batch shows (A110).

        Args:
            batch: The batch; an annotation batch shows no group.

        Returns:
            The group's name and identifier. Both are None for a batch of no group, and the name
            alone is None while the group's row has not arrived (D-1091).
        """
        row = self._connection.execute(
            "SELECT g.name, r.cut_by FROM review_batch r"
            " LEFT JOIN species_group g ON g.id = r.cut_by WHERE r.id = ?",
            (str(batch),),
        ).fetchone()
        if row is None:
            return None, None
        name, group = row
        return (
            None if name is None else str(name),
            None if group is None else SpeciesGroupId(uuid.UUID(str(group))),
        )
