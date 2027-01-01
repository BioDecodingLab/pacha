"""The reads of Annotation's own file behind Consult sequences (UC-52, D-1057).

They serve the listing, the view of a sequence, the review queue and a batch's progress.

Each method returns plain values and changes nothing. The rules that turn them into what a screen
shows live in ``pacha.annotation.consulting``.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Protocol

from pacha.annotation.distribution_reads import DistributionReads
from pacha.annotation.doubt_reads import DoubtRows
from pacha.shared_kernel.dtos import ConversationMessage
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    FieldProgress,
    FieldReaders,
    FieldState,
    MembershipEnd,
    NotCountedReason,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.field_reading import joined_no_other
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    BoundingBoxId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.review_waits import ENTRY_WAITS_FOR_AN_EXPERT


def _uuid(text: object) -> uuid.UUID:
    return uuid.UUID(str(text))


def _when(text: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text))


def _listed(identifiers: Iterable[object]) -> str:
    """Give the identifiers as the JSON list that a fixed statement reads with ``json_each``."""
    return json.dumps(sorted({str(each) for each in identifiers}))


class _OfASequence(Protocol):
    """A row of a read that belongs to one sequence."""

    @property
    def sequence(self) -> SequenceId:
        """The sequence that the row belongs to."""


def by_sequence[Row: _OfASequence](rows: Iterable[Row]) -> dict[SequenceId, list[Row]]:
    """Group the rows of a read by their sequence in one pass, keeping their order.

    A listing reads each fact of thousands of sequences once and then looks each sequence up here.
    Scanning the whole read for each sequence would take time that grows with the square of the
    scope, and a survey's listing must answer within 2 s (QA-6).

    Args:
        rows: The rows of one read.

    Returns:
        The rows of each sequence that has any; a sequence with none is absent.
    """
    grouped: dict[SequenceId, list[Row]] = defaultdict(list)
    for each in rows:
        grouped[each.sequence].append(each)
    return dict(grouped)


@dataclass(frozen=True)
class QueueRow:  # pylint: disable=too-many-instance-attributes  # One flat reading.
    """One entry that still waits in the review queue, with where its field stands.

    Attributes:
        reason: Why the field went to the experts.
        entered_at: When it entered the queue.
        row: The field of the sequence that it concerns.
        sequence: That field's sequence.
        field: That field's observation field.
        needs_another_expert: Whether no expert who may answer the field exists (D-941).
        review_batch: The open review batch that holds the field now, or None.
    """

    reason: ReviewReason
    entered_at: dt.datetime
    row: FieldOfASequenceId
    sequence: SequenceId
    field: ObservationFieldId
    needs_another_expert: bool
    review_batch: BatchId | None


@dataclass(frozen=True)
class SequenceField:
    """One row of a field of a sequence, with what the view of a sequence reads of it.

    Attributes:
        row: The row.
        sequence: Its sequence.
        field: Its observation field.
        state: Where it stands.
        still_needed: How many more answers it needs before it becomes Final.
        shown_by: The coordinators who showed its answers on purpose (D-744).
    """

    row: FieldOfASequenceId
    sequence: SequenceId
    field: ObservationFieldId
    state: FieldState
    still_needed: int
    shown_by: frozenset[PersonId]


@dataclass(frozen=True)
class ProposalRow:  # pylint: disable=too-many-instance-attributes  # One flat reading.
    """One proposal of a model on a sequence.

    Attributes:
        sequence: The sequence.
        model: The model that proposed.
        value: The value it proposed, or None when it named only its own category.
        category: The model's own name for the category, or None.
        confidence: How sure the model was, or None.
        run: The inference run that made it.
        at: When the run classified the sequence.
    """

    sequence: SequenceId
    model: ModelId
    value: FieldValueId | None
    category: str | None
    confidence: float | None
    run: InferenceRunId
    at: dt.datetime


@dataclass(frozen=True)
class MembershipRow:
    """One membership of a sequence in an annotation batch.

    Attributes:
        sequence: The sequence.
        batch: The batch.
        held: Whether the batch holds the sequence now.
        started_at: When the sequence entered the batch.
        open_batch: Whether the batch is open.
    """

    sequence: SequenceId
    batch: BatchId
    held: bool
    started_at: dt.datetime
    open_batch: bool


@dataclass(frozen=True)
class GivenAnswer:  # pylint: disable=too-many-instance-attributes  # One flat reading.
    """One answer on a field of a sequence.

    Attributes:
        answer: The answer.
        row: The row of the field that it answers.
        sequence: Its sequence.
        field: Its observation field.
        author: Who gave it.
        values: The values it names; empty for a number, a blank or an unknown.
        number: The number it gives, or None.
        kind: A value, «not visible» or «unknown».
        written_at: When her computer classified.
        arrived_at: When it reached the cloud store, or None while it waits.
        counted: Whether it counts.
        not_counted_reason: Why it does not, when it does not.
        not_blind: Whether she answered after seeing other answers.
        state: Current or Superseded.
        reply_opened_at: When an annotator opened the experts' reply to her doubt, or None.
        assignment: The assignment she answered through, or None.
        batch: The batch of that assignment, or None.
    """

    answer: ObservationId
    row: FieldOfASequenceId
    sequence: SequenceId
    field: ObservationFieldId
    author: PersonId
    values: tuple[FieldValueId, ...]
    number: float | None
    kind: AnswerKind
    written_at: dt.datetime
    arrived_at: dt.datetime | None
    counted: bool
    not_counted_reason: str | None
    not_blind: bool
    state: AnswerState
    reply_opened_at: dt.datetime | None
    assignment: AssignmentId | None
    batch: BatchId | None


class ConsultRows:
    """Reads the queue, the fields, the answers and the batches of sequences from Annotation's file.

    The reads take a set of sequences and return what the file holds of them in a few statements,
    so a listing of thousands of sequences asks the file a handful of questions (D-1057).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection that the module's service reads through.
        """
        self._connection = connection

    def waiting_queue(self, sequences: Collection[SequenceId] | None = None) -> list[QueueRow]:
        """Read the entries that still wait for an expert, the longest waiting first.

        Args:
            sequences: The sequences to keep, or None for every sequence.

        Returns:
            The entries, with the open review batch that holds each one's field now.
        """
        statement = (
            "SELECT q.reason,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " q.entered_queue_at, q.field_of_a_sequence, f.sequence,"
            " f.field, f.needs_another_expert,"
            # The batch may hold the field through the row of another animal (UC-16 V4).
            " (SELECT h.review_batch FROM held_field h JOIN batch b ON b.id = h.review_batch"
            "  JOIN field_of_a_sequence named ON named.id = h.field_of_a_sequence"
            "  WHERE named.sequence = f.sequence AND named.field = f.field"
            "  AND h.held = 1 AND b.state = 'Open' ORDER BY b.code, b.id LIMIT 1)"
            " FROM review_queue_entry q JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
            f" WHERE {ENTRY_WAITS_FOR_AN_EXPERT}"
            " AND (? IS NULL OR f.sequence IN (SELECT value FROM json_each(?)))"
            " ORDER BY q.entered_queue_at, q.id"
        )
        listed = None if sequences is None else _listed(sequences)
        return [
            QueueRow(
                reason=ReviewReason(str(reason)),
                entered_at=_when(entered),
                row=FieldOfASequenceId(_uuid(row)),
                sequence=SequenceId(_uuid(sequence)),
                field=ObservationFieldId(_uuid(field)),
                needs_another_expert=bool(needs),
                review_batch=None if batch is None else BatchId(_uuid(batch)),
            )
            for reason, entered, row, sequence, field, needs, batch in (
                self._connection.execute(statement, (listed, listed))
            )
        ]

    def fields_of(self, sequences: Collection[SequenceId]) -> list[SequenceField]:
        """Read the rows of the fields of some sequences.

        Args:
            sequences: The sequences.

        Returns:
            Their rows, in no fixed order, without those of a track that joined another.
        """
        return [
            SequenceField(
                row=FieldOfASequenceId(_uuid(row)),
                sequence=SequenceId(_uuid(sequence)),
                field=ObservationFieldId(_uuid(field)),
                state=FieldState(str(state)),
                still_needed=int(str(needed)),
                shown_by=frozenset(PersonId(_uuid(text)) for text in json.loads(str(shown))),
            )
            for row, sequence, field, state, needed, shown in self._connection.execute(
                "SELECT f.id, f.sequence, f.field, f.state,"  # noqa: S608  # nosec B608  # Fixed text, no value.
                " f.answers_still_needed, f.shown_by FROM field_of_a_sequence f"
                " WHERE f.sequence IN (SELECT value FROM json_each(?))"
                f" AND {joined_no_other('f')}",
                (_listed(sequences),),
            )
        ]

    def proposals_of(self, sequences: Collection[SequenceId]) -> list[ProposalRow]:
        """Read the proposals that models made on some sequences.

        Args:
            sequences: The sequences.

        Returns:
            Each proposal with the value it names, in no fixed order.
        """
        return [
            ProposalRow(
                sequence=SequenceId(_uuid(sequence)),
                model=ModelId(_uuid(model)),
                value=None if value is None else FieldValueId(_uuid(value)),
                category=None if category is None else str(category),
                confidence=None if probability is None else float(str(probability)),
                run=InferenceRunId(_uuid(run)),
                at=_when(at),
            )
            for sequence, model, value, category, probability, run, at in self._connection.execute(
                "SELECT o.sequence, p.proposed_by, v.field_value, p.model_category,"
                " p.classification_probability, p.inference_run, o.classification_timestamp"
                " FROM proposal p JOIN observation o ON o.id = p.id"
                " LEFT JOIN observation_values v ON v.observation = p.id"
                " WHERE o.sequence IN (SELECT value FROM json_each(?))",
                (_listed(sequences),),
            )
        ]

    def memberships_of(self, sequences: Collection[SequenceId]) -> list[MembershipRow]:
        """Read the memberships of some sequences in annotation batches, held or ended.

        Args:
            sequences: The sequences.

        Returns:
            Each membership with whether its batch is open, oldest first.
        """
        return [
            MembershipRow(
                sequence=SequenceId(_uuid(sequence)),
                batch=BatchId(_uuid(batch)),
                held=bool(held),
                started_at=_when(started),
                open_batch=str(state) == "Open",
            )
            for sequence, batch, held, started, state in self._connection.execute(
                "SELECT m.sequence, m.batch, m.held, json_extract(m.period, '$.start'), b.state"
                " FROM batch_membership m JOIN batch b ON b.id = m.batch"
                " WHERE m.sequence IN (SELECT value FROM json_each(?))"
                " ORDER BY json_extract(m.period, '$.start'), m.id",
                (_listed(sequences),),
            )
        ]

    def answers_of(self, sequences: Collection[SequenceId]) -> list[GivenAnswer]:
        """Read the answers on some sequences, current or superseded, counted or not.

        A coordinator's discard marks an answer as not counted with its reason (D-967).

        Args:
            sequences: The sequences.

        Returns:
            The answers, oldest first.
        """
        statement = (
            "SELECT a.id, o.field_of_a_sequence, o.sequence, f.field, a.classified_by,"
            " o.number_value, a.answer_kind, o.classification_timestamp, o.arrived_at, a.counted,"
            " a.not_counted_reason, a.not_blind, a.state, a.reply_opened_at, a.assignment,"
            " EXISTS (SELECT 1 FROM discard_discarded_answers d WHERE d.answer = a.id), ba.batch"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " LEFT JOIN batch_assignment ba ON ba.id = a.assignment"
            " WHERE o.sequence IN (SELECT value FROM json_each(?))"
            " ORDER BY o.classification_timestamp, a.id"
        )
        rows = self._connection.execute(statement, (_listed(sequences),)).fetchall()
        named: dict[str, list[FieldValueId]] = defaultdict(list)
        for observation, value in self._connection.execute(
            "SELECT observation, field_value FROM observation_values WHERE observation IN"
            " (SELECT value FROM json_each(?)) ORDER BY field_value",
            (_listed(row[0] for row in rows),),
        ):
            named[str(observation)].append(FieldValueId(_uuid(value)))
        return [
            GivenAnswer(
                answer=ObservationId(_uuid(answer)),
                row=FieldOfASequenceId(_uuid(field_row)),
                sequence=SequenceId(_uuid(sequence)),
                field=ObservationFieldId(_uuid(field)),
                author=PersonId(_uuid(author)),
                values=tuple(named.get(str(answer), ())),
                number=None if number is None else float(str(number)),
                kind=AnswerKind(str(kind)),
                written_at=_when(written),
                arrived_at=None if arrived is None else _when(arrived),
                counted=bool(counted) and not discarded,
                not_counted_reason=(
                    NotCountedReason.DISCARDED_BY_A_COORDINATOR.value
                    if discarded and reason is None
                    else None
                    if reason is None
                    else str(reason)
                ),
                not_blind=bool(not_blind),
                state=AnswerState(str(state)),
                reply_opened_at=None if opened is None else _when(opened),
                assignment=None if assignment is None else AssignmentId(_uuid(assignment)),
                batch=None if batch is None else BatchId(_uuid(batch)),
            )
            for (
                answer,
                field_row,
                sequence,
                field,
                author,
                number,
                kind,
                written,
                arrived,
                counted,
                reason,
                not_blind,
                state,
                opened,
                assignment,
                discarded,
                batch,
            ) in rows
        ]

    def answered_among(self, sequences: Collection[SequenceId]) -> set[SequenceId]:
        """Give the sequences, among some, that carry an answer, counted or not.

        Only a newer answer of the same person supersedes an answer (D-419), so a sequence with
        any answer always carries a current one, and reading the current answers alone gives the
        same sequences as reading them all.

        Args:
            sequences: The sequences.

        Returns:
            Those with at least one current answer.
        """
        return {
            SequenceId(_uuid(sequence))
            for (sequence,) in self._connection.execute(
                "SELECT DISTINCT o.sequence FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.state = ? AND o.sequence IN (SELECT value FROM json_each(?))",
                (AnswerState.CURRENT.value, _listed(sequences)),
            )
        }

    def identified(self, sequences: Collection[SequenceId]) -> set[SequenceId]:
        """Give the sequences, among some, that hold a track identified as an individual.

        Args:
            sequences: The sequences.

        Returns:
            Those that do.
        """
        return {
            SequenceId(_uuid(sequence))
            for (sequence,) in self._connection.execute(
                "SELECT DISTINCT sequence FROM track WHERE individual IS NOT NULL"
                " AND sequence IN (SELECT value FROM json_each(?))",
                (_listed(sequences),),
            )
        }

    def readers_of(self, fields: Collection[ObservationFieldId]) -> dict[ObservationFieldId, bool]:
        """Tell which of some observation fields are restricted, kept from some of the members.

        Args:
            fields: The observation fields.

        Returns:
            For each field, whether its readers are fewer than every member (D-360, D-955).
        """
        return {
            ObservationFieldId(_uuid(field)): FieldReaders(str(readers))
            is not FieldReaders.EVERY_MEMBER
            for field, readers in self._connection.execute(
                "SELECT id, readers FROM observation_field"
                " WHERE id IN (SELECT value FROM json_each(?))",
                (_listed(fields),),
            )
        }

    def boxes_of(
        self, sequence: SequenceId, hidden: Collection[BoundingBoxId]
    ) -> dict[MediaId, list[tuple[BoundingBoxId, TrackId]]]:
        """Read the boxes of the detector and the people on each medium of a sequence.

        Args:
            sequence: The sequence.
            hidden: The boxes that the screen leaves out, by their identifiers (D-965, D-835).

        Returns:
            For each medium, its boxes with the track each belongs to.
        """
        boxes: dict[MediaId, list[tuple[BoundingBoxId, TrackId]]] = defaultdict(list)
        for medium, box, track in self._connection.execute(
            "SELECT b.medium, b.id, b.track FROM bounding_box b JOIN track t ON t.id = b.track"
            " WHERE t.sequence = ? AND b.id NOT IN (SELECT value FROM json_each(?))"
            " ORDER BY b.instant, b.id",
            (str(sequence), _listed(hidden)),
        ):
            boxes[MediaId(_uuid(medium))].append((BoundingBoxId(_uuid(box)), TrackId(_uuid(track))))
        return boxes

    def messages_of(self, row: FieldOfASequenceId) -> list[ConversationMessage]:
        """Read the messages about one field of a sequence, oldest first.

        A flag names one field of one animal (D-749), so a field answered for each animal has one
        conversation for each row, and the messages of another row never come with these. A
        message that the arrival check refused is left out, and one whose text a coordinator erased
        has no text (UC-52 V7.2, D-957).

        Args:
            row: The field of a sequence whose conversation she opened.

        Returns:
            The messages, with who escalated and who holds the escalation for a doubt of one.
        """
        return [
            ConversationMessage(
                author=PersonId(_uuid(author)),
                role=Role(str(role)),
                sent_at=_when(written),
                field=ObservationFieldId(_uuid(field)),
                instant=None if instant is None else dt.timedelta(microseconds=int(str(instant))),
                text=None if erased else (None if text is None else str(text)),
                erased=bool(erased),
                escalated_from=None if assigned_by is None else PersonId(_uuid(assigned_by)),
                holder=None if holder is None else PersonId(_uuid(holder)),
            )
            for author, role, written, instant, text, erased, field, assigned_by, holder in (
                self._connection.execute(
                    "SELECT m.author, m.author_role, m.written_at, m.instant, m.text, m.erased,"
                    " f.field, a.assigned_by, a.holder FROM message m"
                    " JOIN field_of_a_sequence f ON f.id = m.field_of_a_sequence"
                    " LEFT JOIN assignment a ON a.id = m.escalation"
                    " WHERE m.field_of_a_sequence = ? AND m.counted = 1"
                    " ORDER BY m.written_at, m.id",
                    (str(row),),
                )
            )
        ]

    def field_progress(self, batch: BatchId) -> tuple[FieldProgress, ...]:
        """Give how far each field of a batch has got.

        The result holds one value for each field, in the order of the fields' identifiers. A field
        is Done when every sequence of the batch that counts has it Final, Answered when at least
        one has an answer on it, and Missing otherwise. An annotation batch counts the sequences it
        holds and those it freed as complete; a review batch counts the doubtful fields it holds
        (UC-52 V6.2).

        Args:
            batch: The batch.

        Returns:
            The progress of each asked field.
        """
        states: dict[str, list[FieldState]] = defaultdict(list)
        if self._connection.execute(
            "SELECT 1 FROM annotation_batch WHERE id = ?", (str(batch),)
        ).fetchone():
            for field in self._connection.execute(
                "SELECT observation_field FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ?",
                (str(batch),),
            ):
                states[str(field[0])] = []
            rows = self._connection.execute(
                "SELECT f.field, f.state"  # noqa: S608  # nosec B608  # Fixed text, no value.
                " FROM field_of_a_sequence f"
                " WHERE f.field IN (SELECT observation_field FROM annotation_batch_asked_fields"
                "   WHERE annotation_batch = ?)"
                " AND f.sequence IN (SELECT sequence FROM batch_membership"
                "   WHERE batch = ? AND (held = 1 OR freed_because = ?))"
                f" AND {joined_no_other('f')}",
                (str(batch), str(batch), MembershipEnd.COMPLETE.value),
            )
            for field, state in rows:
                states[str(field)].append(FieldState(str(state)))
        else:
            for row in DoubtRows(self._connection).held_by(batch):
                states[str(row.doubt.field)].append(row.state)
        return tuple(_progress_of(states[field]) for field in sorted(states))

    def value_names(self, values: Iterable[FieldValueId]) -> dict[FieldValueId, str]:
        """Read the original wording of each value's name.

        Args:
            values: The values.

        Returns:
            The name of each, as its author wrote it.
        """
        return DistributionReads(self._connection).value_names(values)


def _progress_of(states: list[FieldState]) -> FieldProgress:
    if states and all(state is FieldState.FINAL for state in states):
        return FieldProgress.DONE
    if any(state is not FieldState.UNANNOTATED for state in states):
        return FieldProgress.ANSWERED
    return FieldProgress.MISSING
