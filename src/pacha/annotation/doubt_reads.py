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

A coordinator who replaces an expert may discard that expert's answers in the same act, and the
expert named answers the batch that the discard leaves (UC-07 V1.2). ``DoubtRows.held_by``
therefore also reads the rows as a discard will leave them, before its record is written.
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.arrived_state import HELD_BY_ARRIVED_RECORDS
from pacha.annotation.consensus.judgement import DiscardedAnswers
from pacha.annotation.consensus.review_queue import (
    DRAWN_REASONS,
    FIELD_REASONS,
    RECORDED_DOUBT_WAITS,
    STANDING_EXPERT_ANSWER,
    ReviewQueue,
)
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
from pacha.shared_kernel.views import identifier_list

# An experts' check asks the experts to repeat fields that review batches also hold, so it keeps no
# doubtful field out (I-29). Annotation batches hold memberships, so they keep none out (D-516).
_HELD: Final = (
    "SELECT f.sequence, f.field, h.review_batch FROM held_field h"
    " JOIN batch b ON b.id = h.review_batch JOIN review_batch r ON r.id = b.id"
    " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
    " WHERE h.held = 1 AND b.state = ? AND r.is_experts_check = 0"
)
# Whether the entry q of the review queue waits for an expert, for the reads of the experts' side.
# The mark of a sensitive species ends at the first expert's agreement, because annotators may
# answer again from then on (D-741, D-944). Her agreement alone makes no such species Final, so the
# entry still waits for a second expert while the row is not Final and an answer of an expert or a
# specialist stands on it (UC-07 V3, UC-16 post). Two kinds of read ask the mark alone:
# - The reads that decide what annotators may answer.
# - _ROWS_HELD_BY below. A review batch keeps such a species that an expert answered until it is
#   Final, and BatchLimits.of_experts asks for each kept row that is not Final, so the second expert
#   has her place in the batch without this condition.
ENTRY_WAITS_FOR_AN_EXPERT: Final = (
    "(q.waiting = 1"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" OR (q.reason = '{ReviewReason.SENSITIVE_SPECIES.value}' AND EXISTS ("
    "SELECT 1 FROM field_of_a_sequence w JOIN observation o ON o.field_of_a_sequence = w.id"
    " JOIN answer a ON a.id = o.id WHERE w.id = q.field_of_a_sequence"
    f" AND w.state <> '{FieldState.FINAL.value}' AND {STANDING_EXPERT_ANSWER})))"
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
#   keeps (UC-47 V6), or no row of the field has an entry and no answer on the field was discarded.
#   A discard of the flagged answer takes the flag's entry away, and the field then leaves its
#   review batch (UC-06 V5, D-1114).
# A review batch keeps the row that arrived first, which tells nothing about the doubt, so the order
# of two answers never decides whether an animal stays. The doubt of a model's label names the label
# in its entry and sends nothing to the experts, so no part reads that entry (UC-21 V16.2, D-943).
#
# The first three parts read the rows and the entries of the queue as a discard will leave them. A
# row that the discard judges again takes its state from that judgement. ``entries_without`` of the
# review queue gives the entries that its answers and its draws then hold, so a drawn field whose
# blind answer the discard takes away waits again, for the expert who replaces its author (D-731).
# The row keeps its other entries: an expert's doubt from an analysis and a disagreement of the
# audit follow RECORDED_DOUBT_WAITS, read from the row's state and from the experts' answers. The
# mark of either entry tells nothing here, since a discard may open a Final row on which the wait
# had ended (UC-21 V16, UC-47 V3.2).
#
# The rows of an experts' check never say that an entry waits. PACHA cuts the check for one expert,
# who answers the rows for the check itself, and a common review batch takes the entry to an expert
# (UC-47 V6).
_ROWS_HELD_BY: Final = (
    "WITH held AS"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " (SELECT kept.id, kept.sequence, kept.field FROM held_field h"
    "  JOIN field_of_a_sequence kept ON kept.id = h.field_of_a_sequence"
    "  WHERE h.review_batch = :batch"
    f"   AND CASE WHEN :until_arrival = 1 THEN {HELD_BY_ARRIVED_RECORDS} ELSE h.held = 1 END),"
    " animal AS (SELECT DISTINCT f.id, f.sequence, f.field, f.track, f.arrived_at,"
    "  f.needs_another_expert, again.key IS NOT NULL AS judged_again,"
    "  COALESCE(json_extract(again.value, '$.state'), f.state) AS state,"
    "  COALESCE(json_extract(again.value, '$.still_needed'), f.answers_still_needed)"
    "   AS still_needed"
    "  FROM held JOIN field_of_a_sequence f ON f.sequence = held.sequence AND f.field = held.field"
    "  LEFT JOIN json_each(:judged_again) again ON again.key = f.id),"
    " expert_answer AS (SELECT f.id AS animal, o.arrived_at, o.id"
    "  FROM animal f JOIN observation o ON o.field_of_a_sequence = f.id"
    "  JOIN answer a ON a.id = o.id"
    f"  WHERE {STANDING_EXPERT_ANSWER}"
    "   AND a.id NOT IN (SELECT value FROM json_each(:discarded))),"
    f" entry AS (SELECT f.id AS animal, q.reason, COALESCE({RECORDED_DOUBT_WAITS},"
    "   q.waiting = 1) AS waits"
    "  FROM animal f JOIN review_queue_entry q ON q.field_of_a_sequence = f.id"
    "  WHERE (NOT f.judged_again"
    "   OR q.reason NOT IN (SELECT value FROM json_each(:derived)))"
    "   AND q.model_label IS NULL"
    "  UNION ALL SELECT json_extract(value, '$.animal'), json_extract(value, '$.reason'),"
    "   json_extract(value, '$.waits') FROM json_each(:entries_again))"
    " SELECT f.id, f.sequence, f.field, f.state, f.still_needed, f.needs_another_expert,"
    " b.is_experts_check = 0"
    "  AND EXISTS (SELECT 1 FROM entry q WHERE q.animal = f.id AND q.waits)"
    " FROM animal f JOIN review_batch b ON b.id = :batch"
    " WHERE f.arrived_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM removal_record r"
    "  WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
    " AND (f.state = :final"
    "  OR EXISTS (SELECT 1 FROM entry q WHERE q.animal = f.id AND q.waits)"
    "  OR (EXISTS (SELECT 1 FROM entry q WHERE q.animal = f.id"
    "    AND q.reason IN (SELECT value FROM json_each(:ended_by_an_expert)))"
    "   AND EXISTS (SELECT 1 FROM expert_answer e WHERE e.animal = f.id))"
    "  OR (f.id IN (SELECT id FROM held) AND (b.is_experts_check = 1"
    "   OR NOT EXISTS (SELECT 1 FROM animal other JOIN entry q ON q.animal = other.id"
    "    WHERE other.sequence = f.sequence AND other.field = f.field"
    "    UNION ALL SELECT 1 FROM animal other"
    "    JOIN observation o ON o.field_of_a_sequence = other.id"
    "    WHERE other.sequence = f.sequence AND other.field = f.field"
    "    AND (o.id IN (SELECT answer FROM discard_discarded_answers)"
    "     OR o.id IN (SELECT value FROM json_each(:discarded)))))))"
    " ORDER BY f.sequence, f.field, f.id"
)
_DERIVED_FROM_ANSWERS: Final = (*FIELD_REASONS, *DRAWN_REASONS)
"""The reasons whose entries the consensus rule derives, so a discard may change them (D-265)."""

_ENDED_BY_AN_EXPERT: Final = (ReviewReason.SENSITIVE_SPECIES, *DRAWN_REASONS)
"""The reasons whose entry an expert's answer ends while the field may stay Open (D-741, D-731)."""

_ANSWERS_ASKED_OF_A_FINAL_ROW: Final = 1
"""The answers that a Final row asks while an entry waits on it.

The next answer of an expert or a specialist ends each such wait, such as the wait of a field that
the random check drew (D-721, D-731).
"""

_NOTHING_DISCARDED: Final = DiscardedAnswers()

# A discarded answer counts as no answer, and a superseded one is replaced by a newer answer of the
# same person (D-521, D-419).
_ANSWERED_ROWS: Final = (
    "SELECT DISTINCT s.id, a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " WHERE s.sequence = ? AND s.field = ? AND a.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)
# Each row that an expert passed to nobody, with that expert. The act of escalate_fields ends the
# holding of her review batch and writes her doubt on each row she passes, both at its own time,
# and only a doubt that names nobody carries no escalation (UC-19 V4, D-941). Her earlier
# escalations and the row of an animal that she did not pass therefore stay out.
_PASSED_TO_NOBODY: Final = (
    "SELECT DISTINCT s.id, h.passed_by FROM held_field h"
    " JOIN field_of_a_sequence kept ON kept.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence s ON s.sequence = kept.sequence AND s.field = kept.field"
    " JOIN message m ON m.field_of_a_sequence = s.id AND m.author = h.passed_by"
    "  AND m.written_at = json_extract(h.period, '$.end')"
    " WHERE m.escalation IS NULL"
)
# A field that an expert escalated to a person waits on the coordinators' list «necesita otro
# experto o un especialista» while its mark holds, and that expert is not offered it again
# (UC-01 V1.2, D-941). One who passed it to nobody is never offered it again, mark or no mark,
# since it returns to the queue for another expert alone (UC-19 V4.2). A coordinator who replaced
# the person named passed nothing on, so the escalation of a replacement is left out (UC-19 E10.1).
_ESCALATED_ROWS: Final = (
    f"{_PASSED_TO_NOBODY} AND s.sequence = ?1"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " AND s.field = ?2 UNION "
    "SELECT DISTINCT s.id, a.assigned_by FROM escalation e JOIN assignment a ON a.id = e.id"
    " JOIN escalation_escalated_fields x ON x.escalation = e.id"
    " JOIN field_of_a_sequence s ON s.id = x.field_of_a_sequence"
    " WHERE s.sequence = ?1 AND s.field = ?2 AND s.needs_another_expert = 1"
    " AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = a.id)"
)
# Each row whose answers a coordinator showed, with her. Her own computer reads the record while it
# still waits, since PACHA offers her none of these fields from that moment (UC-16 E9, D-744).
_SHOWN_ROWS: Final = (
    "SELECT DISTINCT s.id, w.person FROM shown_field w"
    " JOIN field_of_a_sequence s ON s.id = w.field_of_a_sequence"
    " WHERE s.sequence = ? AND s.field = ?"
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
        still_needed: The agreeing answers that the rule still needs to make the row Final, 0 on a
            Final row.
        needs_another_expert: Whether the row waits on the coordinators' list «necesita otro
            experto o un especialista» (D-941).
        waits_in_queue: Whether an entry of the review queue waits on the row. A Final row waits
            for the blind answer to a field that the draw took (D-721), for the expert that was
            waived when it became Final (D-273), or for the expert whom a disagreement of the
            audit asks (D-731). Each wait ends once an answer of an expert or a specialist arrives
            after it began. A doubt from an analysis ends once the row is Final (D-731). In an
            experts' check the value is always False, since a common review batch takes the entry
            to an expert (UC-47 V6).
    """

    identifier: FieldOfASequenceId
    doubt: DoubtKey
    state: FieldState
    still_needed: int
    needs_another_expert: bool
    waits_in_queue: bool

    @property
    def is_final(self) -> bool:
        """Whether the row is Final, which an expert may still have to check."""
        return self.state is FieldState.FINAL

    @property
    def asks_an_expert(self) -> bool:
        """Whether an expert still has to answer the row (D-1114).

        A Final row asks one only while an entry waits on it, since it then stays in the review
        batch until she answers (UC-16 V14, D-731).
        """
        return self.waits_in_queue or not self.is_final

    @property
    def answers_asked(self) -> int:
        """The answers that the row still asks of the experts, 0 once it asks none."""
        if not self.is_final:
            return self.still_needed
        return _ANSWERS_ASKED_OF_A_FINAL_ROW if self.waits_in_queue else 0


@dataclass(frozen=True, slots=True)
class WorkOnDoubt:
    """Who answered, escalated and showed the rows of one doubtful field of a review batch.

    A person finished the field once no row of it still waits for her. ``DoubtRows.held_by`` leaves
    out the row of an animal that needs no expert, so that row keeps nobody from finishing.

    Attributes:
        waiting: The rows of ``DoubtRows.held_by`` that ask an expert.
        answers: Each row of the field with a person whose answer on it stands.
        escalations: Each row of the field with an expert who passed it to nobody, or who
            escalated it to a person while the row is on the coordinators' list «necesita otro
            experto o un especialista» (D-941).
        shows: Each row of the field with a coordinator who showed its answers (D-744).
    """

    waiting: frozenset[FieldOfASequenceId]
    answers: frozenset[tuple[FieldOfASequenceId, PersonId]]
    escalations: frozenset[tuple[FieldOfASequenceId, PersonId]]
    shows: frozenset[tuple[FieldOfASequenceId, PersonId]]

    @property
    def answered_by(self) -> frozenset[PersonId]:
        """The people who answered the field and every row of it that waits."""
        return self._finished_by(self.answers)

    @property
    def escalated_by(self) -> frozenset[PersonId]:
        """The other people with no row left, because they escalated what they did not answer."""
        return self._finished_by(self.answers | self.escalations) - self.answered_by

    @property
    def shown_by(self) -> frozenset[PersonId]:
        """The other people with no row left to answer blind, because they showed the rest."""
        done = self._finished_by(self.answers | self.escalations | self.shows)
        return done - self.answered_by - self.escalated_by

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


def passed_to_nobody(
    connection: sqlite3.Connection, field: FieldOfASequenceId
) -> frozenset[PersonId]:
    """Name the experts who passed one field of a sequence to nobody (UC-19 V4).

    Args:
        connection: The connection to Annotation's own file.
        field: The field of the sequence.

    Returns:
        The experts whose holding of the field they ended without naming a person.
    """
    found = connection.execute(f"{_PASSED_TO_NOBODY} AND s.id = ?", (str(field),))
    return frozenset(PersonId(uuid.UUID(str(person))) for _, person in found)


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

    def held_by(
        self,
        batch: BatchId,
        discarded: DiscardedAnswers = _NOTHING_DISCARDED,
        *,
        until_arrival: bool = False,
    ) -> tuple[RowInReview, ...]:
        """Read the arrived rows that count in the doubtful fields a review batch holds now.

        A row counts when it is Final or when it waits in the review queue. A row whose wait an
        expert's answer ended counts too, until it is Final or that answer stands no more (UC-07
        V3, UC-16 V10). The row that the batch keeps counts whatever the queue says in an experts'
        check (UC-47 V6). In any other batch it counts while no animal of its field has an entry of
        the queue and no answer on the field was discarded (UC-06 V5).

        Args:
            batch: The review batch.
            discarded: The answers that an act discards, whose record the file does not hold yet.
                The rows then count as that act leaves them.
            until_arrival: Whether a doubt that an expert handed on still counts until the record
                of her act arrives. The other computers hold it until then, so a count that every
                computer makes alike asks for it (D-370).

        Returns:
            The rows by sequence, field and identifier, without those of an ended track. A batch
            that holds no doubtful field has none.
        """
        entries_again = ReviewQueue(self._connection).entries_without(discarded)
        found = self._connection.execute(
            _ROWS_HELD_BY,
            {
                "batch": str(batch),
                "until_arrival": int(until_arrival),
                "final": FieldState.FINAL.value,
                "derived": json.dumps([reason.value for reason in _DERIVED_FROM_ANSWERS]),
                "ended_by_an_expert": json.dumps([reason.value for reason in _ENDED_BY_AN_EXPERT]),
                "discarded": identifier_list(discarded.answers),
                "judged_again": json.dumps(
                    {
                        str(row): {
                            "state": judged.state.value,
                            "still_needed": judged.answers_still_needed,
                        }
                        for row, judged in discarded.judged.items()
                    }
                ),
                "entries_again": json.dumps(
                    [
                        {"animal": str(row), "reason": entry.reason.value, "waits": entry.waiting}
                        for row, entries in entries_again.items()
                        for entry in entries
                    ]
                ),
            },
        )
        return tuple(
            RowInReview(
                FieldOfASequenceId(uuid.UUID(str(row))),
                DoubtKey(
                    SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field)))
                ),
                FieldState(str(state)),
                int(still),
                bool(needs),
                bool(waits),
            )
            for row, sequence, field, state, still, needs, waits in found
        )

    def work_on(self, rows: Collection[RowInReview]) -> dict[DoubtKey, WorkOnDoubt]:
        """Read who answered, escalated and showed the rows of some doubtful fields.

        Args:
            rows: The rows that ``held_by`` gives for a review batch and that ask an expert.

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
                shows=self._row_and_person(_SHOWN_ROWS, doubt),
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
