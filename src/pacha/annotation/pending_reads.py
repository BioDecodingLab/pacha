"""What Annotation's own file holds of the work that waits for a person (UC-51 main.2).

A person's home lists, for each of her roles, the work that waits for her. ``PendingReads`` gives
the items of Annotation's kinds over one read-only connection, and the local API's adapter of
``PendingWorkView`` asks it (D-1038). The reads reuse those of the screens where she does the
work, so an item counts what is left of a batch by the rule of the screen that it opens.

An item names one thing that she opens: a batch, a sequence or an assignment. A count that opens
no single thing names none, and the shell then never puts it first. An item leaves the list once
nothing is left in it. The counts by stage alone stay at 0, because the coordinator reads the
stages side by side.

Two kinds of the experts give no item, because no row of this file holds their work. The sequences
to prioritise are those that nobody has answered, and only Media lists them, since a field of a
sequence gets its row with its first answer. No record of the design asks an expert to correct a
Final field.
"""

import datetime as dt
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from pacha.annotation.assignment_reports import AssignmentReads
from pacha.annotation.batch_reads import BatchActReads
from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.conversation_reads import ConversationRows
from pacha.annotation.distribution import silent_since
from pacha.annotation.distribution_reads import AssignmentReading, DistributionReads
from pacha.annotation.domain import may_answer
from pacha.annotation.doubt_reads import ENTRY_WAITS_FOR_AN_EXPERT
from pacha.annotation.local_work import read_open_work
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.reviewing import HeldRow, end_of_limit, left_for_her
from pacha.annotation.standing_reads import StandingReads
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import (
    BatchState,
    FieldState,
    PendingItemKind,
    Role,
)
from pacha.shared_kernel.identifiers import AssignmentId, PersonId, SequenceId
from pacha.shared_kernel.pending_items import PendingItems


class WorkStage(StrEnum):
    """The stages of the work that Annotation counts, which name the items ``WorkByStage``.

    The window shows the Spanish text of each name, since the core writes none (D-1063).
    """

    OPEN_BATCHES = "OpenBatches"
    DOUBTS_IN_REVIEW = "DoubtsInReview"
    FINAL_FIELDS = "FinalFields"


class SubjectNames(Protocol):
    """Names the things that other modules own, as a person knows them.

    Annotation's file holds identifiers alone for a sequence and a person. Either name is None
    while this computer has not received the record that gives it.
    """

    def code_of(self, sequence: SequenceId) -> str | None:
        """Give a sequence's code, such as ``EST03_R1-0377``.

        Args:
            sequence: The sequence.
        """

    def name_of(self, person: PersonId) -> str | None:
        """Give the name that PACHA shows beside a person's work.

        Args:
            person: The person.
        """


@dataclass(frozen=True, slots=True)
class Reader:
    """The person whose home is read.

    Attributes:
        person: The person.
        roles: Every role she holds in force, which together say what she may read (D-955).
        is_only_expert: Whether she is the only active expert, whose doubts left include the fields
            whose answers she showed as a coordinator (UC-16 E9, D-782).
    """

    person: PersonId
    roles: frozenset[Role]
    is_only_expert: bool


class PendingReads:
    """Gives the items of Annotation's kinds that wait for one person."""

    def __init__(
        self, connection: sqlite3.Connection, reader: Reader, names: SubjectNames, now: dt.datetime
    ) -> None:
        """Keep what every read needs.

        Args:
            connection: A connection to Annotation's own file, which the reads never write.
            reader: The person and her roles.
            names: The names of what other modules own.
            now: The trusted time, from which the days of a wait count (D-371).
        """
        self._connection = connection
        self._reader = reader
        self._names = names
        self._now = now
        self._item = PendingItems(now).item

    def waiting_in(self, role: Role) -> list[PendingItem]:
        """Give what waits for her in one of her roles.

        Args:
            role: The role.

        Returns:
            The items, grouped by kind; none for a role whose work Annotation does not hold.
        """
        return [item for read in _READS_OF.get(role, ()) for item in read(self)]

    def batches_to_annotate(self) -> list[PendingItem]:
        """Give each annotation batch she holds, with the sequences left for her (UC-02 main.1)."""
        batches = BatchActReads(self._connection)
        items: list[PendingItem] = []
        for held in self._batches_held():
            standings = StandingReads(
                self._connection, self._reader.person, batches.asked_fields(held.batch)
            )
            left_open = read_open_work(self._connection, held.assignment).left_open
            left = sum(
                standings.of(each).is_left(left_open=each in left_open)
                for each in batches.held_sequences(held.batch)
            )
            items += self._batch(PendingItemKind.BATCH_SEQUENCES_LEFT, held, left)
        return items

    def answers_to_her_doubts(self) -> list[PendingItem]:
        """Give each sequence with replies to her doubts that she has not opened (UC-45 V3)."""
        waiting: defaultdict[SequenceId, list[dt.datetime]] = defaultdict(list)
        for doubt in ConversationRows(self._connection).flagged_final_fields(self._reader.person):
            if doubt.first_reply_at is None or not doubt.unopened:
                continue
            if may_answer(doubt.readers, self._reader.roles):
                # She reads the reply once the field is Final, so the wait starts at the later of
                # the two (D-717).
                readable_at = max(doubt.first_reply_at, doubt.final_at or doubt.first_reply_at)
                waiting[doubt.sequence].append(readable_at)
        return [
            self._item(
                PendingItemKind.ANSWER_TO_DOUBT,
                len(since),
                since=min(since),
                subject=self._names.code_of(sequence),
            )
            for sequence, since in waiting.items()
        ]

    def review_batches(self) -> list[PendingItem]:
        """Give each review batch the expert holds, with the doubts left for her (UC-16 main.1)."""
        return self._review_batches(PendingItemKind.REVIEW_BATCH_DOUBTS)

    def review_batches_naming_her(self) -> list[PendingItem]:
        """Give each review batch the specialist holds, with its time limit (UC-16 V9)."""
        return self._review_batches(PendingItemKind.NAMED_REVIEW_BATCH)

    def escalated_sequences(self) -> list[PendingItem]:
        """Give each sequence that an expert escalated to her by name (UC-19 main.2).

        Two experts may escalate fields of one sequence to her. The sequence then counts once,
        with the nearer time limit, since she opens it once.
        """
        held_by: defaultdict[SequenceId, set[AssignmentId]] = defaultdict(set)
        for row in self._doubts_left():
            if row.escalated:
                held_by[row.sequence].add(row.assignment)
        terms = {
            escalation: (issued_at, end_of_limit(issued_at, limit))
            for escalation, _, issued_at, limit in ReviewReads(self._connection).review_assignments(
                self._reader.person
            )
        }
        items = []
        for sequence, escalations in held_by.items():
            held = [terms[escalation] for escalation in escalations]
            items.append(
                self._item(
                    PendingItemKind.ESCALATED_SEQUENCE,
                    1,
                    since=min(issued_at for issued_at, _ in held),
                    time_limit=min((end for _, end in held if end is not None), default=None),
                    subject=self._names.code_of(sequence),
                )
            )
        return items

    def conversations_naming_her(self) -> list[PendingItem]:
        """Give each conversation with messages that name her and wait for her reply (UC-45 V1)."""
        counts: Counter[SequenceId] = Counter()
        oldest: dict[SequenceId, dt.datetime] = {}
        for messages in ConversationRows(self._connection).naming(self._reader.person):
            # Even the count would tell her that a field kept from her roles exists (D-955).
            if may_answer(messages.readers, self._reader.roles):
                counts[messages.sequence] += messages.count
                # The rows come oldest first, so the first of a sequence started the wait.
                oldest.setdefault(messages.sequence, messages.oldest_at)
        return [
            self._item(
                PendingItemKind.CONVERSATION_NAMING_HER,
                count,
                since=oldest[sequence],
                subject=self._names.code_of(sequence),
            )
            for sequence, count in counts.items()
        ]

    def idle_assignments(self) -> list[PendingItem]:
        """Give each assignment with no answer for the days of the notice (UC-07 V6, V7)."""
        reports = AssignmentReads(self._connection)
        days = reports.idle_days()
        items = []
        for held in DistributionReads(self._connection).unfinished():
            if silent_since(held.last_answer_at, held.issued_at, self._now, days) is None:
                continue
            named = (self._names.name_of(held.holder), reports.code_of(held.batch))
            items.append(
                self._item(
                    PendingItemKind.IDLE_ASSIGNMENT,
                    1,
                    since=_last_moved(held),
                    subject=", ".join(part for part in named if part),
                )
            )
        return items

    def fields_needing_another_expert(self) -> list[PendingItem]:
        """Count the fields that wait because the expert they need does not exist (D-941).

        The mark that the consensus rule leaves on a row decides, because a marked field may have
        no entry in the review queue: a blank disputed while the organisation has no expert has
        none. A field that an open review batch holds counts too, since the field stays on the
        coordinators' list until another expert or a specialist answers it (UC-19 V4.2).

        Returns:
            One item, or none without such a field. Its days count from the oldest entry of these
            fields that waits in the queue, and are None when none of the fields has one.
        """
        # A field answered per animal has one row for each animal, and it waits once. The rows of
        # an ended track belong to no animal (UC-02 V7.4).
        ((count, oldest),) = self._connection.execute(
            "SELECT COUNT(*), MIN(entered_at) FROM"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " (SELECT MIN(q.entered_queue_at) AS entered_at FROM field_of_a_sequence f"
            " LEFT JOIN review_queue_entry q ON q.field_of_a_sequence = f.id"
            f"  AND {ENTRY_WAITS_FOR_AN_EXPERT}"
            " WHERE f.needs_another_expert = 1"
            " AND (f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record))"
            " GROUP BY f.sequence, f.field)"
        ).fetchall()
        if count == 0:
            return []
        return [
            self._item(
                PendingItemKind.FIELD_NEEDING_ANOTHER_EXPERT,
                int(count),
                since=None if oldest is None else dt.datetime.fromisoformat(str(oldest)),
            )
        ]

    def work_by_stage(self) -> list[PendingItem]:
        """Count the work at each of Annotation's stages, in the order that the work follows."""
        ((batches,),) = self._connection.execute(
            # A review batch holds doubts, and the next stage counts those.
            "SELECT COUNT(*) FROM batch b JOIN annotation_batch a ON a.id = b.id WHERE b.state = ?",
            (BatchState.OPEN.value,),
        ).fetchall()
        doubts = {
            (entry.sequence, entry.field) for entry in ConsultRows(self._connection).waiting_queue()
        }
        counts = {
            WorkStage.OPEN_BATCHES: int(batches),
            WorkStage.DOUBTS_IN_REVIEW: len(doubts),
            WorkStage.FINAL_FIELDS: self._final_fields(),
        }
        return [
            self._item(PendingItemKind.WORK_BY_STAGE, count, subject=stage.value)
            for stage, count in counts.items()
        ]

    def _review_batches(self, kind: PendingItemKind) -> list[PendingItem]:
        left = Counter(row.assignment for row in self._doubts_left())
        return [
            item
            for held in self._batches_held()
            for item in self._batch(kind, held, left[held.assignment])
        ]

    def _batches_held(self) -> list[AssignmentReading]:
        # A take counts for nothing until it arrives, since an earlier take of the same batch may
        # win over it (UC-01 main.4). The list holds her batches of both kinds: a review batch has
        # no sequence left to annotate and an annotation batch no doubt left, so each kind of item
        # drops the batches of the other.
        unfinished = DistributionReads(self._connection).unfinished()
        return [held for held in unfinished if held.holder == self._reader.person]

    def _doubts_left(self) -> list[HeldRow]:
        # Where the media lie does not matter here: a doubt waits for her even when its photos
        # are still on their way to this computer.
        held = ReviewReads(self._connection).held_rows(self._reader.person)
        return left_for_her(held, holds_here=None, is_only_expert=self._reader.is_only_expert)

    def _final_fields(self) -> int:
        # A field answered per animal has one row for each animal, and it is Final once every row
        # is (D-269). The rows of an ended track belong to no animal (UC-02 V7.4).
        ((count,),) = self._connection.execute(
            "SELECT COUNT(*) FROM (SELECT 1 FROM field_of_a_sequence"
            " WHERE track IS NULL OR track NOT IN (SELECT removed FROM removal_record)"
            " GROUP BY sequence, field HAVING MIN(state = ?) = 1)",
            (FieldState.FINAL.value,),
        ).fetchall()
        return int(count)

    def _batch(
        self, kind: PendingItemKind, held: AssignmentReading, left: int
    ) -> Iterable[PendingItem]:
        if left == 0:
            return []
        return [
            self._item(
                kind,
                left,
                since=_last_moved(held),
                time_limit=end_of_limit(held.issued_at, held.time_limit),
                subject=AssignmentReads(self._connection).code_of(held.batch),
            )
        ]


def _last_moved(held: AssignmentReading) -> dt.datetime:
    # The days of an assignment count from its last answer, or from its issue before the first
    # one, as the coordinators' notice counts them (UC-07 V6).
    return held.issued_at if held.last_answer_at is None else held.last_answer_at


_READS_OF: Final[Mapping[Role, tuple[Callable[[PendingReads], list[PendingItem]], ...]]] = (
    MappingProxyType(
        {
            Role.ANNOTATOR: (
                PendingReads.batches_to_annotate,
                PendingReads.answers_to_her_doubts,
            ),
            # An expert too may receive an escalation (UC-19 main.1), and a specialist too may be
            # named in a message (UC-45 V1), so each of those kinds serves both roles.
            Role.EXPERT: (
                PendingReads.review_batches,
                PendingReads.escalated_sequences,
                PendingReads.conversations_naming_her,
            ),
            Role.SPECIALIST: (
                PendingReads.escalated_sequences,
                PendingReads.review_batches_naming_her,
                PendingReads.conversations_naming_her,
            ),
            Role.COORDINATOR: (
                PendingReads.work_by_stage,
                PendingReads.idle_assignments,
                PendingReads.fields_needing_another_expert,
            ),
        }
    )
)
"""The kinds that each role sees, one line for each (UC-51 main.2, C13 of D-1066)."""
