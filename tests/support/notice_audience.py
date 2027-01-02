"""A fake audience and the records of other modules' acts, for the tests of the shell's reactions.

The shell asks the other modules who a notice goes to through the port ``NoticeAudience``, so a
test plugs in this fake and sets each answer by hand (C12 of D-1066). The invented people and
identifiers stand for no real person or place (D-1082). Every record that a reaction reads is made
here with the body keys that ``pacha.desktop_shell.reactions`` documents, and the fake answers as
of the arrival key that the reaction hands it, as the port requires.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.local_api.notice_audience import AudienceFromViews
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    FieldOfASequenceId,
    MediaId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import (
    ArrivalKey,
    ClosedAssignment,
    KeptActs,
    ReopenedField,
    StoppedIndividualAnswers,
)
from pacha.shared_kernel.views import OwnerFile, PeopleView
from tests.support.bus import stamp_at
from tests.support.clock import FakeClock
from tests.support.records import sample_record

# Invented people, one for each role the notices tell apart.
ESCALATOR: Final = PersonId(uuid.UUID("11111111-1111-4111-8111-111111111111"))
SPECIALIST: Final = PersonId(uuid.UUID("22222222-2222-4222-8222-222222222222"))
COORDINATOR_ONE: Final = PersonId(uuid.UUID("33333333-3333-4333-8333-333333333333"))
COORDINATOR_TWO: Final = PersonId(uuid.UUID("44444444-4444-4444-8444-444444444444"))
COORDINATOR_THREE: Final = PersonId(uuid.UUID("88888888-8888-4888-8888-888888888888"))
EXPERT: Final = PersonId(uuid.UUID("55555555-5555-4555-8555-555555555555"))
ANNOTATOR: Final = PersonId(uuid.UUID("66666666-6666-4666-8666-666666666666"))
ANNOTATOR_TWO: Final = PersonId(uuid.UUID("77777777-7777-4777-8777-777777777777"))

ESCALATION: Final = AssignmentId(uuid.UUID("a1a1a1a1-a1a1-41a1-81a1-a1a1a1a1a1a1"))
FIELD_ONE: Final = FieldOfASequenceId(uuid.UUID("f1f1f1f1-f1f1-41f1-81f1-f1f1f1f1f1f1"))
FIELD_TWO: Final = FieldOfASequenceId(uuid.UUID("f2f2f2f2-f2f2-42f2-82f2-f2f2f2f2f2f2"))
MEDIUM: Final = MediaId(uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"))
MEDIUM_TWO: Final = MediaId(uuid.UUID("b2b2b2b2-b2b2-42b2-82b2-b2b2b2b2b2b2"))
SEQUENCE: Final = SequenceId(uuid.UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"))
SEQUENCE_TWO: Final = SequenceId(uuid.UUID("e2e2e2e2-e2e2-42e2-82e2-e2e2e2e2e2e2"))
PLACE: Final = BackupPlaceId(uuid.UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc"))
SEQUENCE_NAME: Final = "ST07_R2-0133"


@dataclass
class FakeAudience:  # pylint: disable=too-many-instance-attributes  # One per answer of the port.
    """What the other modules would say about who a notice goes to, as each test sets it.

    Attributes:
        coordinator_set: The people who held the coordinator role at every arrival.
        joined: The people who became coordinators later, by the stamp from which they hold it.
        escalations: The expert who issued each escalation.
        reopened: The fields that left Final through a record, by the record's identifier.
        stopped: The answers on an individual that a record stopped, by the same identifier.
        closed: The assignment that each closing record closed.
        settled: The escalations that each record completed before their holder answered.
        names: The sequence name of each medium.
        uncovered: The deployments left without a verified copy by each lost place.
        asked: The arrival key that the shell handed each time it asked a question, by method
            name; None for a question that takes no key.
    """

    coordinator_set: frozenset[PersonId] = frozenset({COORDINATOR_ONE, COORDINATOR_TWO})
    joined: dict[PersonId, dt.datetime] = field(default_factory=dict)
    escalations: dict[AssignmentId, PersonId] = field(default_factory=dict)
    reopened: dict[RecordId, tuple[ReopenedField, ...]] = field(default_factory=dict)
    stopped: dict[RecordId, tuple[StoppedIndividualAnswers, ...]] = field(default_factory=dict)
    closed: dict[RecordId, ClosedAssignment] = field(default_factory=dict)
    settled: dict[RecordId, tuple[ClosedAssignment, ...]] = field(default_factory=dict)
    names: dict[MediaId, str] = field(default_factory=dict)
    uncovered: dict[BackupPlaceId, int] = field(default_factory=dict)
    asked: dict[str, list[ArrivalKey | None]] = field(default_factory=dict)

    def _ask(self, question: str, as_of: ArrivalKey | None = None) -> None:
        self.asked.setdefault(question, []).append(as_of)

    def coordinators(self, as_of: ArrivalKey) -> frozenset[PersonId]:
        """Name the coordinators of the test, with those who joined before the arrival."""
        self._ask("coordinators", as_of)
        later = {person for person, since in self.joined.items() if since <= as_of.stamp}
        return self.coordinator_set | later

    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Name the expert that the test set for the escalation."""
        self._ask("escalating_expert")
        return self.escalations.get(escalation)

    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Give the assignment that the record closed."""
        self._ask("closed_by")
        return self.closed.get(record)

    def settled_escalations(self, as_of: ArrivalKey) -> tuple[ClosedAssignment, ...]:
        """Give the escalations that the record completed."""
        self._ask("settled_escalations", as_of)
        return self.settled.get(as_of.record, ())

    def reopened_fields(self, as_of: ArrivalKey) -> tuple[ReopenedField, ...]:
        """Give the fields that the test says the arrival's record reopened."""
        self._ask("reopened_fields", as_of)
        return self.reopened.get(as_of.record, ())

    def stopped_individual_answers(self, as_of: ArrivalKey) -> tuple[StoppedIndividualAnswers, ...]:
        """Give the answers on an individual that the test says the arrival's record stopped."""
        self._ask("stopped_individual_answers", as_of)
        return self.stopped.get(as_of.record, ())

    def medium_name(self, media: MediaId, as_of: ArrivalKey) -> str | None:
        """Give the sequence name that the test set for the medium."""
        self._ask("medium_name", as_of)
        return self.names.get(media)

    def deployments_without_verified_copy(self, place: BackupPlaceId, as_of: ArrivalKey) -> int:
        """Give the count that the test set for the place."""
        self._ask("deployments_without_verified_copy", as_of)
        return self.uncovered.get(place, 0)


class AudienceBeside:
    """Answers Annotation's questions from its file, as PACHA does, beside a world of Annotation.

    A scenario that runs Annotation's own commands beside the shell then reads the notices that
    PACHA lists. The world's people have no grants in Synchronisation's file, and the world holds
    no file of Media. A test therefore names the coordinators, and no medium or backup place has
    anything to tell.

    Attributes:
        coordinator_set: The people who held the coordinator role at every arrival; nobody until
            the test names them.
    """

    def __init__(self, folder: Path) -> None:
        """Read Annotation's file in a world's folder.

        Args:
            folder: The folder that holds the file.
        """
        people = PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION), FakeClock())
        annotation = OwnerFile.of(folder, Module.ANNOTATION)
        self._annotation = AudienceFromViews(folder, people, annotation)
        self.coordinator_set: frozenset[PersonId] = frozenset()

    def coordinators(self, as_of: ArrivalKey) -> frozenset[PersonId]:
        """Name the coordinators that the test set."""
        del as_of  # The test's coordinators hold the role at every arrival.
        return self.coordinator_set

    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Name the expert that Annotation's file keeps."""
        return self._annotation.escalating_expert(escalation)

    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Give the assignment that Annotation's file says the record closed."""
        return self._annotation.closed_by(record)

    def settled_escalations(self, as_of: ArrivalKey) -> tuple[ClosedAssignment, ...]:
        """Give the escalations that Annotation's file says the record settled."""
        return self._annotation.settled_escalations(as_of)

    def reopened_fields(self, as_of: ArrivalKey) -> tuple[ReopenedField, ...]:
        """Give the fields that Annotation's file says the record reopened."""
        return self._annotation.reopened_fields(as_of)

    def stopped_individual_answers(self, as_of: ArrivalKey) -> tuple[StoppedIndividualAnswers, ...]:
        """Give the answers on an individual that Annotation's file says the record stopped."""
        return self._annotation.stopped_individual_answers(as_of)

    # pylint: disable-next=useless-return  # The protocol answers None, and mypy wants the return.
    def medium_name(self, media: MediaId, as_of: ArrivalKey) -> str | None:
        """Know no medium."""
        del media, as_of  # The world holds no file of Media.
        return None

    def deployments_without_verified_copy(self, place: BackupPlaceId, as_of: ArrivalKey) -> int:
        """Know no deployment."""
        del place, as_of  # The world holds no file of Media.
        return 0


@dataclass
class FakeKeptActs:
    """The refused acts that a coordinator may count, as each test sets them.

    Attributes:
        kept: What is kept beside each such act, by the act's record.
        asked: The acts that the shell asked about, in order.
    """

    kept: dict[RecordId, KeptActs] = field(default_factory=dict)
    asked: list[RecordId] = field(default_factory=list)

    def kept_beside(self, act: RecordId) -> KeptActs | None:
        """Give what the test kept beside the act."""
        self.asked.append(act)
        return self.kept.get(act)


def act(kind: str, author: PersonId, number: int = 0, **body: JsonValue) -> Record:
    """Make the record of another module's act, with the body keys its reaction reads.

    Args:
        kind: The record type, such as «GiveBack».
        author: The person who made the act.
        number: A number that tells two records of the same kind apart.
        **body: The body's keys; an identifier goes in as its text.

    Returns:
        A record with no verdict, as its author's computer made it.
    """
    made = sample_record(record_type=kind, number=number)
    return made.model_copy(update={"author": author, "body": dict(body)})


def give_back(number: int = 0, *, reason: str = "nothing tells the two guans apart") -> Record:
    """Make a specialist's give-back of one escalated field."""
    return act(
        "GiveBack",
        SPECIALIST,
        number,
        escalation=str(ESCALATION),
        field=str(FIELD_ONE),
        reason=reason,
    )


def discard(command: str | None, author: PersonId = COORDINATOR_ONE, number: int = 0) -> Record:
    """Make a Discard of a command; six commands write one, and only one body names its command."""
    body: dict[str, JsonValue] = {"reason": "the person lost the role"}
    if command is not None:
        body["act"] = command
    return act("Discard", author, number, **body)


def registration(
    command: str | None,
    author: PersonId = COORDINATOR_ONE,
    number: int = 0,
    *,
    person: PersonId | None = None,
) -> Record:
    """Make the ComputerKeyRegistration of a new key, which one of three commands wrote.

    Args:
        command: The command that wrote it, or None for a body that names no command.
        author: The person who wrote the registration.
        number: The number that gives the key, so two numbers register two keys.
        person: The person whose key the registration names; the author by default. The two differ
            when a member registers a key under another person's record (UC-10 E15).

    Returns:
        The record.
    """
    named = author if person is None else person
    body: dict[str, JsonValue] = {"person": str(named), "computer_key": f"{number:064x}"}
    if command is not None:
        body["act"] = command
    return act("ComputerKeyRegistration", author, number, **body)


def repair_record(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per body key.
    command: str = "send_sequence_to_repair",
    *,
    media: MediaId = MEDIUM,
    sequence: SequenceId = SEQUENCE,
    since_minute: int = 0,
    utc_offset_hours: int = 0,
    author: PersonId = ANNOTATOR,
    number: int = 0,
) -> Record:
    """Make a CardMedium of a command that sets a medium unreadable at a minute.

    The instant is spelled in the zone ``utc_offset_hours`` hours from UTC, as a writer in another
    country spells it; the instant itself stays the same.
    """
    zone = dt.timezone(dt.timedelta(hours=utc_offset_hours))
    return act(
        "CardMedium",
        author,
        number,
        act=command,
        media=str(media),
        sequence=str(sequence),
        since=stamp_at(since_minute).astimezone(zone).isoformat(),
    )


def backup_place_record(
    command: str = "record_backup_place_lost", author: PersonId = COORDINATOR_ONE, number: int = 0
) -> Record:
    """Make a record of a backup place written by a command."""
    return act("BackupPlace", author, number, act=command, backup_place=str(PLACE))
