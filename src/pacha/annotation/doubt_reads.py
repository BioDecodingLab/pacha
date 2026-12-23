"""The reads of Annotation's own file behind the review cut (UC-06 V5, D-1057).

A doubtful field is one observation field of one sequence, as the held field of a review batch
names it (C103). Each read takes a set of sequences and asks the file a fixed number of questions,
so a survey of thousands of sequences costs as many as one of ten. The cut itself lives in
``pacha.annotation.domain``.

A holding names one row of its field, and a field answered per animal has one row for each animal.
``DoubtRows.held_by`` therefore reads the other animals' rows too, and leaves out the Open row of an
animal that nobody doubted or whose doubt was withdrawn, because no expert has to answer it (UC-16
V4, UC-06 V5). The reads of what a review batch still needs start from those rows.
``DoubtRows.work_on`` tells who has finished a field, since an expert may have answered one animal
while another one still needs her.
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consensus.review_queue import DRAWN_REASONS
from pacha.annotation.consensus.rule import EXPERT_ROLES
from pacha.shared_kernel.enumerations import (
    AnswerState,
    BatchState,
    FieldKind,
    FieldReaders,
    FieldState,
    ReviewReason,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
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
# A row that waits is on its author's computer alone (D-370), and nobody answers a row whose track a
# removal ended, so neither leaves work in a review batch.
#
# A review batch holds doubts and no whole sequences (UC-06 V5), so a row that is not Final is work
# for an expert in three cases alone:
# - An entry of the review queue waits on it.
# - An expert ended its wait: one of its entries has a reason that an expert's answer ends, and an
#   answer of an expert or a specialist on it stands. Another expert still has to answer the row,
#   since a field stays under review until it becomes Final (D-943, the postcondition of UC-16). An
#   expert's answer ends no flag, so a row leaves the batch once its author withdraws the flag.
# - The batch keeps it, and either the batch is an experts' check, which asks for each row that it
#   keeps (UC-47 V6), or no row of the field ever entered the queue.
# A review batch keeps the row that arrived first, which tells nothing about the doubt, so the order
# of two answers never decides whether an animal stays.
_ROWS_HELD_BY: Final = (
    "SELECT DISTINCT f.id, f.sequence, f.field, f.state, f.answers_still_needed,"
    " f.needs_another_expert FROM held_field h"
    " JOIN review_batch b ON b.id = h.review_batch"
    " JOIN field_of_a_sequence kept ON kept.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence f ON f.sequence = kept.sequence AND f.field = kept.field"
    " WHERE h.review_batch = :batch AND h.held = 1 AND f.arrived_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM removal_record r"
    "  WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
    " AND (f.state = :final"
    "  OR EXISTS (SELECT 1 FROM review_queue_entry q"
    "   WHERE q.field_of_a_sequence = f.id AND q.waiting = 1)"
    "  OR (EXISTS (SELECT 1 FROM review_queue_entry q WHERE q.field_of_a_sequence = f.id"
    "    AND q.reason IN (SELECT value FROM json_each(:ended_by_an_expert)))"
    "   AND EXISTS (SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
    "    WHERE o.field_of_a_sequence = f.id AND o.arrived_at IS NOT NULL"
    "    AND a.counted = 1 AND a.state = :current"
    "    AND a.author_role IN (SELECT value FROM json_each(:expert_roles))"
    "    AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)))"
    "  OR (f.id = kept.id AND (b.is_experts_check = 1"
    "   OR NOT EXISTS (SELECT 1 FROM field_of_a_sequence animal"
    "    JOIN review_queue_entry q ON q.field_of_a_sequence = animal.id"
    "    WHERE animal.sequence = f.sequence AND animal.field = f.field))))"
    " ORDER BY f.sequence, f.field, f.id"
)
_ENDED_BY_AN_EXPERT: Final = (ReviewReason.SENSITIVE_SPECIES, *DRAWN_REASONS)
"""The reasons whose entry an expert's answer ends while the field may stay Open (D-741, D-731)."""

# A discarded answer counts as no answer, and a superseded one is replaced by a newer answer of the
# same person (D-521, D-419).
_ANSWERED_ROWS: Final = (
    "SELECT DISTINCT s.id, a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " WHERE s.sequence = ? AND s.field = ? AND a.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)
# A field that an expert escalated waits on the coordinators' list «necesita otro experto o un
# especialista» while its mark holds, and the expert who escalated it is not offered it again
# (UC-01 V1.2, D-941).
_ESCALATED_ROWS: Final = (
    "SELECT DISTINCT s.id, a.assigned_by FROM escalation e JOIN assignment a ON a.id = e.id"
    " JOIN escalation_escalated_fields x ON x.escalation = e.id"
    " JOIN field_of_a_sequence s ON s.id = x.field_of_a_sequence"
    " WHERE s.sequence = ? AND s.field = ? AND s.needs_another_expert = 1"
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
class RowInReview:
    """One row of a doubtful field that a review batch holds, with how far its vote has got.

    Attributes:
        identifier: The row, one of the field's rows when the field is answered per animal.
        doubt: The doubtful field that the row belongs to.
        state: The row's state.
        still_needed: The agreeing answers that the row still needs.
        needs_another_expert: Whether the row waits on the coordinators' list «necesita otro
            experto o un especialista» (D-941).
    """

    identifier: FieldOfASequenceId
    doubt: DoubtKey
    state: FieldState
    still_needed: int
    needs_another_expert: bool

    @property
    def is_final(self) -> bool:
        """Whether the row is Final, so that nobody has to answer it any more."""
        return self.state is FieldState.FINAL


@dataclass(frozen=True, slots=True)
class WorkOnDoubt:
    """Who answered and who escalated the rows of one doubtful field of a review batch.

    A person finished the field once no row of it still waits for her. ``DoubtRows.held_by`` leaves
    out the row of an animal that needs no expert, so that row keeps nobody from finishing.

    Attributes:
        waiting: The rows of ``DoubtRows.held_by`` that are not Final.
        answers: Each row of the field with a person whose answer on it stands.
        escalations: Each row of the field with an expert who escalated it to nobody, while it
            waits on the coordinators' list «necesita otro experto o un especialista» (D-941).
    """

    waiting: frozenset[FieldOfASequenceId]
    answers: frozenset[tuple[FieldOfASequenceId, PersonId]]
    escalations: frozenset[tuple[FieldOfASequenceId, PersonId]]

    @property
    def answered_by(self) -> frozenset[PersonId]:
        """The people who answered the field and every row of it that waits."""
        return self._finished_by(self.answers)

    @property
    def escalated_by(self) -> frozenset[PersonId]:
        """The other people with no row left, because they escalated what they did not answer."""
        return self._finished_by(self.answers | self.escalations) - self.answered_by

    def _finished_by(
        self, done: frozenset[tuple[FieldOfASequenceId, PersonId]]
    ) -> frozenset[PersonId]:
        return frozenset(
            person for _, person in done if all((row, person) in done for row in self.waiting)
        )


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

    def held_by(self, batch: BatchId) -> tuple[RowInReview, ...]:
        """Read the arrived rows that count in the doubtful fields a review batch holds now.

        A row counts when it is Final or when it waits in the review queue. A row whose wait an
        expert's answer ended counts too, until it is Final or that answer stands no more (UC-07
        V3, UC-16 V10). The row that the batch keeps counts whatever the queue says in an experts'
        check (UC-47 V6), and in any other batch while no animal of its field entered the queue.

        Args:
            batch: The review batch.

        Returns:
            The rows by sequence, field and identifier, without those of an ended track. A batch
            that holds no doubtful field has none.
        """
        return tuple(
            RowInReview(
                FieldOfASequenceId(uuid.UUID(str(row))),
                DoubtKey(
                    SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field)))
                ),
                FieldState(str(state)),
                int(still),
                bool(needs),
            )
            for row, sequence, field, state, still, needs in self._connection.execute(
                _ROWS_HELD_BY,
                {
                    "batch": str(batch),
                    "final": FieldState.FINAL.value,
                    "current": AnswerState.CURRENT.value,
                    "ended_by_an_expert": json.dumps(
                        [reason.value for reason in _ENDED_BY_AN_EXPERT]
                    ),
                    "expert_roles": json.dumps(sorted(role.value for role in EXPERT_ROLES)),
                },
            )
        )

    def work_on(self, rows: Collection[RowInReview]) -> dict[DoubtKey, WorkOnDoubt]:
        """Read who answered and who escalated the rows of some doubtful fields.

        Args:
            rows: The rows that ``held_by`` gives for a review batch and that are not Final.

        Returns:
            The work done on each doubtful field of the rows.
        """
        waiting: defaultdict[DoubtKey, set[FieldOfASequenceId]] = defaultdict(set)
        for row in rows:
            waiting[row.doubt].add(row.identifier)
        return {
            doubt: WorkOnDoubt(
                waiting=frozenset(of_doubt),
                answers=self._row_and_person(_ANSWERED_ROWS, doubt, AnswerState.CURRENT.value),
                escalations=self._row_and_person(_ESCALATED_ROWS, doubt),
            )
            for doubt, of_doubt in waiting.items()
        }

    def _row_and_person(
        self, statement: str, doubt: DoubtKey, *values: str
    ) -> frozenset[tuple[FieldOfASequenceId, PersonId]]:
        found = self._connection.execute(
            statement, (str(doubt.sequence), str(doubt.field), *values)
        )
        return frozenset(
            (FieldOfASequenceId(uuid.UUID(str(row))), PersonId(uuid.UUID(str(person))))
            for row, person in found
        )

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
