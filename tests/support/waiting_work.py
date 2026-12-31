"""A data folder with the work that waits for people, for the tests of their home (UC-51 main.2).

The home reads rows that many acts wrote: takes, answers, doubts, escalations and messages. A test
of the home needs a few of those rows and none of the acts, so ``WaitingWork`` writes the rows
into the files of Annotation, Media and Synchronisation as their handlers leave them, and asks the
view that the core gives to the shell. ``WaitingMembership`` (tests/support/waiting_membership.py)
adds the rows of membership and of the Field register.
"""

import datetime as dt
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pacha.annotation.domain import BatchAssignment, wording_to_json
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.tables import open_own_file
from pacha.local_api.pending_work import PendingWorkOfOwners
from pacha.shared_kernel.dtos import PendingItem, PendingWork
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentKind,
    AssignmentState,
    BatchDifficulty,
    BatchState,
    FieldReaders,
    FieldState,
    FileState,
    PersonStatus,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey, Interval
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import SHARED_FOLDER, wording_of
from tests.support.answers import answer_on
from tests.support.clock import START, FakeClock
from tests.support.desktop_shell import shell_in
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

CARD_LABEL: Final = "EST03_R1"
"""The label of the one card that holds every sequence of the scene."""
READ_BY_THE_HOME: Final = (
    Module.ANNOTATION,
    Module.MEDIA,
    Module.SYNCHRONISATION,
    Module.FIELD_REGISTER,
)
"""The modules whose files the home reads, all of which a core that runs has created."""


def days_ago(days: int) -> dt.datetime:
    """Give an instant some whole days before the fake clock's start.

    Args:
        days: The days; a negative number gives an instant ahead of the clock.

    Returns:
        The instant.
    """
    return START - dt.timedelta(days=days)


def home_opened_on(folder: Path, clock: FakeClock, member: PersonId) -> PendingWork:
    """Open the home once on a computer that holds real files, as a person who opens PACHA does.

    The files that the scenario did not open are created empty, as a core that starts does.

    Args:
        folder: The computer's data folder, which holds the outbox's file.
        clock: The computer's trusted clock.
        member: The person who opens PACHA.

    Returns:
        What her home shows.
    """
    files = ModuleFiles(folder)
    for module in READ_BY_THE_HOME:
        files.create(module)
    with shell_in(folder, clock=clock) as shell:
        return shell.home_over(folder).get_pending_work(member)


@dataclass(frozen=True, slots=True)
class Held:
    """The facts of an assignment that its home item shows.

    Attributes:
        issued: How many days ago a coordinator or an expert issued it.
        last_answer: How many days ago its holder last answered, or None before her first answer.
        limit: The days of its time limit, or None without one.
        state: Its state.
        arrived: Whether its record arrived and counted.
        covered: The sequences that it covers, which a person's record counts; one invented
            sequence when empty, since the home reads only what the batch holds.
    """

    issued: int = 0
    last_answer: int | None = None
    limit: int | None = None
    state: AssignmentState = AssignmentState.ISSUED
    arrived: bool = True
    covered: frozenset[SequenceId] = frozenset()


@dataclass
class WaitingWork:
    """The files of one organisation, to which a test adds the work of its people.

    Attributes:
        files: The files of every module in the test's data folder.
        clock: The trusted clock of the home.
        sequences: The sequences made so far, whose places on the card give their codes.
    """

    files: ModuleFiles
    clock: FakeClock = field(default_factory=FakeClock)
    sequences: list[SequenceId] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Create the files that the view reads, since a core that runs always has them."""
        for module in READ_BY_THE_HOME:
            self.files.create(module)
        with RecordOutbox(self.files.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)):
            pass
        self._card: str | None = None

    def home(self, member: PersonId, role: Role) -> list[PendingItem]:
        """Ask the view for what waits for a person in one of her roles.

        Args:
            member: The person.
            role: The role.

        Returns:
            The items, as the shell receives them.
        """
        people = PeopleView(self.files.owner_file(Module.SYNCHRONISATION), self.clock)
        return PendingWorkOfOwners(self.files.folder, people, self.clock).pending_of(member, role)

    def person(self, name: str, *roles: Role) -> PersonId:
        """Add an active person with her roles.

        Args:
            name: Her display name.
            *roles: The roles she holds.

        Returns:
            The person.
        """
        person = PersonId(uuid.uuid4())
        row = {"id": person, "status": PersonStatus.ACTIVE, "display_name": name}
        self.files.arrange(Module.SYNCHRONISATION, "person", row)
        grants = (grant_row(person, role) for role in roles)
        self.files.arrange(Module.SYNCHRONISATION, "role_grant", *grants)
        return person

    def remove(self, removed: TrackId | ObservationId) -> None:
        """Remove an animal's track or a person's answer, a day ago.

        Args:
            removed: The track or the answer.
        """
        removal = {"removed": removed, "arrived_at": days_ago(1)}
        self.files.arrange(Module.ANNOTATION, "removal_record", removal)

    def sequence(self) -> SequenceId:
        """Add a sequence of one medium, taken a minute after the sequence before it.

        Returns:
            The sequence; the first one's code is ``EST03_R1-0001``.
        """
        if self._card is None:
            self._card = self.files.arrange(Module.MEDIA, "card", {"label": CARD_LABEL})[0]
        sequence = SequenceId(uuid.uuid4())
        medium = str(uuid.uuid4())
        taken = days_ago(30) + dt.timedelta(minutes=len(self.sequences))
        self.files.arrange(Module.MEDIA, "sequence", {"id": sequence, "captured_at": taken})
        opens = {
            "id": medium,
            "file_state": FileState.AVAILABLE,
            "imported_at": taken,
            "imported_by": uuid.uuid4(),
        }
        self.files.arrange(Module.MEDIA, "media", opens)
        placed = {
            "id": medium,
            "sequence": sequence,
            "card": self._card,
            "deployment": uuid.uuid4(),
            "timestamp": taken,
        }
        self.files.arrange(Module.MEDIA, "card_medium", placed)
        self.sequences.append(sequence)
        return sequence

    def observation_field(
        self, readers: FieldReaders = FieldReaders.EVERY_MEMBER
    ) -> ObservationFieldId:
        """Add an observation field.

        Args:
            readers: Who may read and answer it.

        Returns:
            The field.
        """
        asked = ObservationFieldId(uuid.uuid4())
        name = json.dumps(wording_to_json(wording_of("an invented field")))
        row = {"id": asked, "name": name, "readers": readers}
        self.files.arrange(Module.ANNOTATION, "observation_field", row)
        return asked

    def row_of(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a row.
        self,
        sequence: SequenceId,
        asked: ObservationFieldId,
        state: FieldState = FieldState.OPEN,
        *,
        final_days_ago: int | None = None,
        needs_another_expert: bool = False,
        track: TrackId | None = None,
    ) -> FieldOfASequenceId:
        """Add the row of a field of a sequence.

        Args:
            sequence: The sequence.
            asked: The observation field.
            state: The row's state.
            final_days_ago: How many days ago it became Final, or None.
            needs_another_expert: Whether no expert on hand may answer it (D-941).
            track: The animal's track, for a field that is answered once per animal.

        Returns:
            The row.
        """
        row = FieldOfASequenceId(uuid.uuid4())
        facts = {
            "id": row,
            "sequence": sequence,
            "field": asked,
            "state": state,
            "final_stamp": None if final_days_ago is None else days_ago(final_days_ago),
            "needs_another_expert": needs_another_expert,
            "track": track,
            "shown_by": "[]",
        }
        self.files.arrange(Module.ANNOTATION, "field_of_a_sequence", facts)
        return row

    def answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of an answer.
        self,
        person: PersonId,
        sequence: SequenceId,
        row: FieldOfASequenceId,
        *,
        flagged: bool = False,
        opened: bool = False,
        state: AnswerState = AnswerState.CURRENT,
    ) -> ObservationId:
        """Add a person's answer on one row of a field.

        Args:
            person: Who answered.
            sequence: The row's sequence.
            row: The row.
            flagged: Whether she flagged it as a doubt.
            opened: Whether she opened the reply to her doubt.
            state: Whether a later answer of hers replaced it.

        Returns:
            The answer.
        """
        answer = ObservationId(uuid.uuid4())
        observation = {"id": answer, "sequence": sequence, "field_of_a_sequence": row}
        self.files.arrange(Module.ANNOTATION, "observation", observation)
        given = {
            "id": answer,
            "classified_by": person,
            "flagged": flagged,
            "reply_opened_at": START if opened else None,
            "state": state,
            "counted": True,
        }
        self.files.arrange(Module.ANNOTATION, "answer", given)
        return answer

    def annotation_batch(  # pylint: disable=too-many-arguments  # One value per part of a batch.
        self,
        code: str,
        holder: PersonId,
        sequences: Sequence[SequenceId],
        asked: Sequence[ObservationFieldId],
        held: Held = Held(),  # A frozen value, so every call may share it.
    ) -> BatchId:
        """Add an annotation batch that a person holds.

        Args:
            code: The batch's code.
            holder: The person who took it.
            sequences: The sequences it holds.
            asked: The observation fields it asks.
            held: The facts of her assignment.

        Returns:
            The batch.
        """
        batch = self.open_batch(code)
        members = [
            {"sequence": each, "batch": batch, "held": True, "period": Interval(START, None)}
            for each in sequences
        ]
        self.files.arrange(Module.ANNOTATION, "batch_membership", *members)
        fields = [{"annotation_batch": batch, "observation_field": each} for each in asked]
        self.files.arrange(Module.ANNOTATION, "annotation_batch_asked_fields", *fields)
        self.assign(batch, holder, AssignmentKind.ANNOTATION, held)
        return batch

    def leave_open(self, holder: PersonId, batch: BatchId, sequence: SequenceId) -> None:
        """Keep unsaved work on a sequence, as an interruption leaves the open one (UC-02 E2).

        Args:
            holder: The person who holds the batch.
            batch: Her batch, which ``annotation_batch`` made.
            sequence: The sequence that was open on her screen.
        """
        with open_own_file(self.files.folder) as own:
            ((assignment,),) = own.connection.execute(
                "SELECT id FROM batch_assignment WHERE batch = ?", (str(batch),)
            ).fetchall()
            LocalWorkTables(own).keep_open_answers(
                holder,
                AssignmentId(uuid.UUID(str(assignment))),
                answer_on(sequence, TrackId(uuid.uuid4())),
                START,
            )

    def set_aside(self, holder: PersonId, sequence: SequenceId) -> None:
        """Keep unsaved work on a sequence, as «Luego» leaves it (UC-02 V11.2).

        Args:
            holder: The person who sets the sequence aside.
            sequence: The sequence.
        """
        with open_own_file(self.files.folder) as own:
            LocalWorkTables(own).keep_answers(
                holder, sequence, answer_on(sequence, TrackId(uuid.uuid4()))
            )

    def open_batch(self, code: str, state: BatchState = BatchState.OPEN) -> BatchId:
        """Add an annotation batch that nobody holds yet.

        Args:
            code: The batch's code.
            state: The batch's state.

        Returns:
            The batch.
        """
        batch = BatchId(uuid.uuid4())
        # Annotation reads a batch only with a valid difficulty, which no test here tells apart.
        easy = BatchDifficulty.EASY
        row = {"id": batch, "code": code, "state": state, "computed_difficulty": easy}
        self.files.arrange(Module.ANNOTATION, "batch", row)
        self.files.arrange(Module.ANNOTATION, "annotation_batch", {"id": batch})
        return batch

    def show(self, coordinator: PersonId, sequence: SequenceId, row: FieldOfASequenceId) -> None:
        """Let a coordinator show the answers of one row of a field (D-744).

        Args:
            coordinator: Who showed them.
            sequence: The row's sequence.
            row: The row.
        """
        shown = {
            "id": uuid.uuid4(),
            "shown_at": days_ago(0),
            "field_of_a_sequence": row,
            "person": coordinator,
            "sequence": sequence,
            "closes_answers": False,
        }
        self.files.arrange(Module.ANNOTATION, "shown_field", shown)

    def review_batch(
        self,
        code: str,
        holder: PersonId,
        rows: Sequence[FieldOfASequenceId],
        held: Held = Held(),  # A frozen value, so every call may share it.
    ) -> BatchId:
        """Add a review batch that a person holds.

        Args:
            code: The batch's code.
            holder: The expert or the specialist.
            rows: The rows of the doubtful fields it holds.
            held: The facts of her assignment.

        Returns:
            The batch.
        """
        batch = BatchId(uuid.uuid4())
        row = {"id": batch, "code": code, "state": BatchState.OPEN}
        self.files.arrange(Module.ANNOTATION, "batch", row)
        self.files.arrange(Module.ANNOTATION, "review_batch", {"id": batch})
        doubts = [
            {"review_batch": batch, "field_of_a_sequence": each, "held": True} for each in rows
        ]
        self.files.arrange(Module.ANNOTATION, "held_field", *doubts)
        self.assign(batch, holder, AssignmentKind.REVIEW, held)
        return batch

    def escalate(
        self,
        holder: PersonId,
        rows: Sequence[FieldOfASequenceId],
        held: Held = Held(),  # A frozen value, so every call may share it.
    ) -> None:
        """Escalate the rows of doubtful fields to a person by name.

        Args:
            holder: The person who receives them.
            rows: The rows.
            held: The facts of her assignment.
        """
        escalation = self._assignment(holder, AssignmentKind.ESCALATION, held)
        self.files.arrange(Module.ANNOTATION, "escalation", {"id": escalation, "arrived": True})
        fields = [{"escalation": escalation, "field_of_a_sequence": each} for each in rows]
        self.files.arrange(Module.ANNOTATION, "escalation_escalated_fields", *fields)

    def queue(self, row: FieldOfASequenceId, days: int = 0, *, waiting: bool = True) -> None:
        """Send a row of a doubtful field to the review queue.

        Args:
            row: The row.
            days: How many days ago it entered.
            waiting: Whether the entry still waits for an answer.
        """
        entry = {
            "reason": ReviewReason.ANSWERS_DISAGREE,
            "entered_queue_at": days_ago(days),
            "waiting": waiting,
            "field_of_a_sequence": row,
        }
        self.files.arrange(Module.ANNOTATION, "review_queue_entry", entry)

    def message(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a message.
        self,
        author: PersonId,
        row: FieldOfASequenceId,
        *,
        to: PersonId | None = None,
        days: int = 0,
        erased: bool = False,
        counted: bool = True,
    ) -> None:
        """Write a message about one row of a field.

        Args:
            author: Who wrote it.
            row: The row.
            to: The person it names, or None.
            days: How many days ago it was written.
            erased: Whether a coordinator erased its text.
            counted: Whether its record passed the check of its arrival.
        """
        written = {
            "author": author,
            "addressed_to": to,
            "field_of_a_sequence": row,
            "written_at": days_ago(days),
            "erased": erased,
            "counted": counted,
        }
        self.files.arrange(Module.ANNOTATION, "message", written)

    def assign(
        self, batch: BatchId, holder: PersonId, kind: AssignmentKind, held: Held
    ) -> AssignmentId:
        """Assign a batch to a person.

        Args:
            batch: The batch.
            holder: The person.
            kind: Whether she annotates or reviews it.
            held: The facts of her assignment.

        Returns:
            The assignment.
        """
        arrived_as = ArrivalKey(days_ago(held.issued), RecordId(uuid.uuid4()))
        assignment = BatchAssignment(
            AssignmentId(uuid.UUID(self._assignment(holder, kind, held))),
            holder,
            holder,
            days_ago(held.issued),
            kind=kind,
            batch=batch,
            covered_sequences=held.covered or frozenset({SequenceId(uuid.uuid4())}),
            arrival=arrived_as if held.arrived else None,
        )
        row = {
            "id": assignment.id,
            "batch": batch,
            "covered_sequences": assignment.column(),
        }
        self.files.arrange(Module.ANNOTATION, "batch_assignment", row)
        return assignment.id

    def _assignment(self, holder: PersonId, kind: AssignmentKind, held: Held) -> str:
        row = {
            "holder": holder,
            "assigned_by": uuid.uuid4(),
            "kind": kind,
            "state": held.state,
            "issued_at": days_ago(held.issued),
            "last_answer_at": None if held.last_answer is None else days_ago(held.last_answer),
            "time_limit": None if held.limit is None else dt.timedelta(days=held.limit),
        }
        return self.files.arrange(Module.ANNOTATION, "assignment", row)[0]
