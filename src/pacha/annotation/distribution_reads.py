"""The reads of Annotation's own file behind the queries that assign batches (UC-07, UC-52 V8).

Each method returns plain values and changes nothing. The rules that turn them into what a screen
shows live in ``pacha.annotation.distribution`` (D-1057).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from pacha.annotation.distribution import AnswerKey, time_per_answer
from pacha.annotation.domain import BatchAssignment, wording_from_json
from pacha.shared_kernel.dtos import HeldOffBatch
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    AssignmentState,
    FieldState,
    FinalKind,
    HandBackReason,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
)


@dataclass(frozen=True)
class AssignmentReading:  # pylint: disable=too-many-instance-attributes  # One flat reading.
    """One assignment of a batch as the module's file holds it.

    Attributes:
        assignment: The assignment.
        batch: The batch it belongs to.
        holder: The person who works it.
        kind: Annotation or review.
        state: Where it stands.
        issued_at: When a coordinator issued it.
        last_answer_at: When its holder last answered through it, or None.
        covered: The sequences it covers.
        counted: Whether its record arrived and counts, since a waiting take counts for nothing.
        time_limit: How long its issuer gave its holder, or None for no limit (D-270).
    """

    assignment: AssignmentId
    batch: BatchId
    holder: PersonId
    kind: AssignmentKind
    state: AssignmentState
    issued_at: dt.datetime
    last_answer_at: dt.datetime | None
    covered: frozenset[SequenceId]
    counted: bool
    time_limit: dt.timedelta | None

    @classmethod
    def read(cls, values: Sequence[object]) -> "AssignmentReading":
        """Read one row of the statement that selects assignments.

        Args:
            values: The row's values, in the order of the statement.

        Returns:
            The assignment.
        """
        identifier, batch, holder, kind, state, issued, last, column, limit = values
        covered, arrival = BatchAssignment.read_column(str(column))
        return cls(
            assignment=AssignmentId(_uuid(identifier)),
            batch=BatchId(_uuid(batch)),
            holder=PersonId(_uuid(holder)),
            kind=AssignmentKind(str(kind)),
            state=AssignmentState(str(state)),
            issued_at=dt.datetime.fromisoformat(str(issued)),
            last_answer_at=None if last is None else dt.datetime.fromisoformat(str(last)),
            covered=covered,
            counted=arrival is not None,
            time_limit=None if limit is None else dt.timedelta(microseconds=int(str(limit))),
        )


@dataclass(frozen=True)
class Vote:
    """One counted answer on a field of a sequence.

    Attributes:
        answer: The answer's identifier.
        person: Who gave it.
        role: The role its author held when it arrived, or None while no handler wrote it.
        key: What the answer says.
    """

    answer: ObservationId
    person: PersonId
    role: Role | None
    key: AnswerKey


@dataclass(frozen=True)
class FieldRow:  # pylint: disable=too-many-instance-attributes  # One flat reading.
    """One field of a sequence with what a coordinator reads of it.

    Attributes:
        row: The field's identifier.
        sequence: Its sequence.
        field: Its observation field.
        final: Whether it is Final.
        shown_by: The coordinators who showed its answers on purpose (D-744).
        final_values: The identifiers of its Final values.
        final_number: Its Final number, or None.
        final_kind: How it is Final when it names no value, or None.
    """

    row: FieldOfASequenceId
    sequence: SequenceId
    field: ObservationFieldId
    final: bool
    shown_by: frozenset[PersonId]
    final_values: tuple[FieldValueId, ...]
    final_number: float | None
    final_kind: FinalKind | None


def _uuid(text: object) -> uuid.UUID:
    return uuid.UUID(str(text))


class DistributionReads:
    """Reads assignments, answers and hand-backs from the module's own file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the service reads through.
        """
        self._connection = connection

    def assignment(self, assignment: AssignmentId) -> AssignmentReading:
        """Read one batch assignment.

        Args:
            assignment: The assignment.

        Returns:
            Its row.

        Raises:
            UnknownIdentifierError: When no batch assignment has the identifier, because the
                caller broke the precondition that it exists; the local API answers 404.
        """
        rows = self._assignments(assignment)
        if not rows:
            message = f"no batch assignment {assignment} exists"
            raise UnknownIdentifierError(message)
        return rows[0]

    def unfinished(
        self, batches: Collection[BatchId] | None = None, *, holder: PersonId | None = None
    ) -> list[AssignmentReading]:
        """Read the batch assignments that are Issued or Being worked and count, oldest first.

        Args:
            batches: The batches to keep, or None for every batch.
            holder: The person whose assignments to keep, or None for those of every person.

        Returns:
            Their rows, in the order of their issue and identifier.
        """
        wanted = None if batches is None else set(batches)
        return [
            row
            for row in self._assignments(holder=holder, only_unfinished=True)
            if row.counted and (wanted is None or row.batch in wanted)
        ]

    def of_batches(self, batches: Collection[BatchId]) -> list[AssignmentReading]:
        """Read every batch assignment of some batches that count, in any state.

        Args:
            batches: The batches.

        Returns:
            Their rows, in the order of their issue and identifier.
        """
        wanted = set(batches)
        return [row for row in self._assignments() if row.counted and row.batch in wanted]

    def _assignments(
        self,
        assignment: AssignmentId | None = None,
        *,
        holder: PersonId | None = None,
        only_unfinished: bool = False,
    ) -> list[AssignmentReading]:
        # The statement drops the rows that the caller does not want, because reading one parses
        # every sequence that it covers, and each season leaves more ended assignments.
        rows = self._connection.execute(
            "SELECT a.id, b.batch, a.holder, a.kind, a.state, a.issued_at, a.last_answer_at,"
            " b.covered_sequences, a.time_limit"
            " FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE (:assignment IS NULL OR a.id = :assignment)"
            " AND (:holder IS NULL OR a.holder = :holder)"
            " AND (NOT :only_unfinished OR a.state IN (:issued, :being_worked))"
            " ORDER BY a.issued_at, a.id",
            {
                "assignment": None if assignment is None else str(assignment),
                "holder": None if holder is None else str(holder),
                "only_unfinished": only_unfinished,
                "issued": AssignmentState.ISSUED.value,
                "being_worked": AssignmentState.BEING_WORKED.value,
            },
        ).fetchall()
        return [AssignmentReading.read(row) for row in rows]

    def standing_answers(
        self, person: PersonId, assignment: AssignmentId | None
    ) -> list[tuple[ObservationId, FieldOfASequenceId]]:
        """List the answers of a person that stand, with the field of a sequence of each.

        A coordinator reads them before she discards, so an answer on an individual that its
        animal's species stops is listed too: the discard takes it, as
        ``BatchActReads.answers_on_fields`` does (UC-07 V1.1, V5.1, UC-48 E9).

        Args:
            person: The person.
            assignment: The assignment to keep, or None for her answers in every assignment.

        Returns:
            Each answer's identifier and its field's identifier, in the order of the answers.
        """
        rows = self._connection.execute(
            "SELECT a.id, o.field_of_a_sequence"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " FROM answer a JOIN observation o ON o.id = a.id WHERE a.classified_by = ?"
            f" AND a.state = ? AND {COUNTS_ONCE_FINAL.format(answer='a')}"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
            " AND (? IS NULL OR a.assignment = ?) ORDER BY a.id",
            (
                str(person),
                AnswerState.CURRENT.value,
                None if assignment is None else str(assignment),
                None if assignment is None else str(assignment),
            ),
        ).fetchall()
        return [
            (ObservationId(_uuid(answer)), FieldOfASequenceId(_uuid(field)))
            for answer, field in rows
        ]

    def answer_times(self) -> list[tuple[dt.timedelta, int]]:
        """Read how long each person took on each sequence she answered, and how many answers.

        The answers that one person gave together on a sequence share its time on her screen, so
        the time of the sequence is the longest among them (UC-02, D-414). An answer that a newer
        answer of its author replaced, or that a coordinator discarded, carries no time and adds no
        answer to the sequence.

        Returns:
            The time and the number of answers for each person and sequence, in the order of
            the person and the sequence.
        """
        rows = self._connection.execute(
            "SELECT MAX(a.time_taken), COUNT(*) FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.state = ? AND a.time_taken IS NOT NULL"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
            " GROUP BY a.classified_by, o.sequence ORDER BY a.classified_by, o.sequence",
            (AnswerState.CURRENT.value,),
        ).fetchall()
        return [(dt.timedelta(microseconds=int(taken)), int(count)) for taken, count in rows]

    def votes(
        self, fields: Iterable[FieldOfASequenceId]
    ) -> dict[FieldOfASequenceId, tuple[Vote, ...]]:
        """Read the answers that stand on some fields of sequences, one vote for each answer.

        They are the answers that ``standing_answers`` lists for one person, so each answer of
        hers has its vote here, one that waits for its animal's species included.

        Args:
            fields: The identifiers of the fields of sequences.

        Returns:
            The votes of each field, in the order of the answers.
        """
        listed = json.dumps(sorted(str(field) for field in set(fields)))
        chosen = self._chosen_values(listed)
        found: dict[FieldOfASequenceId, list[Vote]] = defaultdict(list)
        for field, answer, person, role, kind, number in self._connection.execute(
            "SELECT o.field_of_a_sequence,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " a.id, a.classified_by, a.author_role, a.answer_kind,"
            " o.number_value FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence IN (SELECT value FROM json_each(?))"
            f" AND a.state = ? AND {COUNTS_ONCE_FINAL.format(answer='a')}"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers) ORDER BY a.id",
            (listed, AnswerState.CURRENT.value),
        ):
            observation = ObservationId(_uuid(answer))
            key: AnswerKey = (
                AnswerKind(str(kind)),
                tuple(chosen.get(observation, ())),
                None if number is None else float(str(number)),
            )
            found[FieldOfASequenceId(_uuid(field))].append(
                Vote(
                    observation,
                    PersonId(_uuid(person)),
                    None if role is None else Role(str(role)),
                    key,
                )
            )
        return {field: tuple(votes) for field, votes in found.items()}

    def _chosen_values(self, listed: str) -> dict[ObservationId, list[FieldValueId]]:
        # The values that each answer of the fields names, in the order of the values' identifiers.
        chosen: dict[ObservationId, list[FieldValueId]] = defaultdict(list)
        for observation, value in self._connection.execute(
            "SELECT observation, field_value FROM observation_values"
            " WHERE observation IN (SELECT id FROM observation WHERE field_of_a_sequence IN"
            " (SELECT value FROM json_each(?))) ORDER BY field_value",
            (listed,),
        ):
            chosen[ObservationId(_uuid(observation))].append(FieldValueId(_uuid(value)))
        return chosen

    def field_rows(
        self, fields: Iterable[FieldOfASequenceId]
    ) -> dict[FieldOfASequenceId, FieldRow]:
        """Read some fields of sequences with their state and Final values.

        Args:
            fields: The identifiers of the fields of sequences.

        Returns:
            Each field by its identifier.
        """
        listed = json.dumps(sorted(str(field) for field in set(fields)))
        values: dict[FieldOfASequenceId, list[FieldValueId]] = defaultdict(list)
        for field, value in self._connection.execute(
            "SELECT field_of_a_sequence, field_value FROM field_of_a_sequence_final_values"
            " WHERE field_of_a_sequence IN (SELECT value FROM json_each(?)) ORDER BY field_value",
            (listed,),
        ):
            values[FieldOfASequenceId(_uuid(field))].append(FieldValueId(_uuid(value)))
        rows = self._connection.execute(
            "SELECT id, sequence, field, state, shown_by, final_number, final_kind"
            " FROM field_of_a_sequence WHERE id IN (SELECT value FROM json_each(?))",
            (listed,),
        ).fetchall()
        return {
            FieldOfASequenceId(_uuid(row)): FieldRow(
                row=FieldOfASequenceId(_uuid(row)),
                sequence=SequenceId(_uuid(sequence)),
                field=ObservationFieldId(_uuid(field)),
                final=FieldState(str(state)) is FieldState.FINAL,
                shown_by=frozenset(PersonId(_uuid(text)) for text in json.loads(str(shown))),
                final_values=tuple(values.get(FieldOfASequenceId(_uuid(row)), ())),
                final_number=None if number is None else float(str(number)),
                final_kind=None if kind is None else FinalKind(str(kind)),
            )
            for row, sequence, field, state, shown, number, kind in rows
        }

    def value_names(self, values: Iterable[FieldValueId]) -> dict[FieldValueId, str]:
        """Read the original wording of each value's name.

        Args:
            values: The identifiers of the field values.

        Returns:
            The name of each value, as its author wrote it.
        """
        listed = json.dumps(sorted(str(value) for value in set(values)))
        names: dict[FieldValueId, str] = {}
        for value, wording in self._connection.execute(
            "SELECT id, name FROM field_value WHERE id IN (SELECT value FROM json_each(?))",
            (listed,),
        ):
            names[FieldValueId(_uuid(value))] = wording_from_json(json.loads(str(wording))).original
        return names

    def was_handed_back(self, batch: BatchId) -> bool:
        """Tell whether an assignment of the batch ever closed as a hand-back (UC-07 main.1).

        Args:
            batch: The batch.

        Returns:
            True when one did.
        """
        found = self._connection.execute(
            "SELECT 1 FROM hand_back h JOIN assignment_closing c ON c.id = h.id"
            " JOIN batch_assignment b ON b.id = c.assignment WHERE b.batch = ? LIMIT 1",
            (str(batch),),
        ).fetchone()
        return found is not None

    def held_off(self, batch: BatchId) -> HeldOffBatch | None:
        """Read the hand-back that holds an annotation batch off the offer, if it is held (V9).

        Args:
            batch: The batch.

        Returns:
            The person who handed it back for a problem with the media and her note, or None
            when the batch is not held off the offer.
        """
        held = self._connection.execute(
            "SELECT held_off_offer FROM annotation_batch WHERE id = ?", (str(batch),)
        ).fetchone()
        if held is None or not held[0]:
            return None
        row = self._connection.execute(
            "SELECT a.holder, h.note FROM hand_back h JOIN assignment_closing c ON c.id = h.id"
            " JOIN batch_assignment b ON b.id = c.assignment JOIN assignment a ON a.id = b.id"
            " WHERE b.batch = ? AND h.reason = ? ORDER BY c.closed_at DESC, h.id DESC LIMIT 1",
            (str(batch), HandBackReason.A_PROBLEM_WITH_THE_MEDIA.value),
        ).fetchone()
        if row is None:
            return None
        return HeldOffBatch(
            person=PersonId(_uuid(row[0])), note="" if row[1] is None else str(row[1])
        )

    def open_loads(self) -> dict[PersonId, int]:
        """Count the assignments that each person has open: Issued or Being worked and counted.

        A batch assignment whose record has not arrived counts for nothing, so it adds no load.

        Returns:
            The count of each person who has one.
        """
        rows = self._connection.execute(
            "SELECT a.holder, COUNT(*) FROM assignment a LEFT JOIN batch_assignment b"
            " ON b.id = a.id WHERE a.state IN (?, ?) AND (b.id IS NULL"
            " OR json_extract(b.covered_sequences, '$.arrival') IS NOT NULL) GROUP BY a.holder",
            (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value),
        ).fetchall()
        return {PersonId(_uuid(holder)): int(str(count)) for holder, count in rows}


class KeptAnswerTime:
    """Keeps the organisation's median time of one answer until the module's file changes.

    The median reads every timed answer of the organisation, about 3 s for 300,000 of them, and
    the screens of the batches ask for the summary of one batch at a time. The core runs its calls
    one by one, so a median read again for each batch would hold up every other call (QA-6).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Start with no median kept.

        Args:
            connection: The connection that the module writes its own file through.
        """
        self._connection = connection
        self._kept: tuple[int, dt.timedelta] | None = None

    def current(self) -> dt.timedelta:
        """Give the median time of one answer in the file as it is now.

        Returns:
            The time that ``time_per_answer`` gives, zero while no answer carries its time.
        """
        if self._connection.in_transaction:
            # A rollback brings the rows back and leaves the count of changed rows, so a median
            # read before the commit would outlive the answers that it read.
            return self._read()
        # Annotation alone writes this file, through this one connection (D-1057), so the
        # connection's count of changed rows moves with each answer that arrives or is discarded.
        changed_rows = self._connection.total_changes
        if self._kept is None or self._kept[0] != changed_rows:
            self._kept = (changed_rows, self._read())
        return self._kept[1]

    def _read(self) -> dt.timedelta:
        return time_per_answer(DistributionReads(self._connection).answer_times())
