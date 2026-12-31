"""The work that waits in the files of membership and of the register, for the tests of a home.

``WaitingWork`` arranges what Annotation holds. ``WaitingMembership`` adds the rows of
Synchronisation and membership and of the Field register: the acts that do not count, the members
and their computers, the client of the organisation and the register's kept answers. Each method
writes the rows as the modules' handlers leave them, so a test needs none of the acts.
"""

import datetime as dt
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    ClientAudience,
    FileState,
    NotCountedReason,
    PersonStatus,
    RefusedActReason,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ClientId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import Interval
from pacha.synchronisation.exchange_store import FileState as ReceivedFileState
from pacha.synchronisation.records import PERSON
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.role_grants import GIVEN_AT, grant_row
from tests.support.waiting_work import Held, WaitingWork, days_ago

ORGANISATION: Final = OrganisationId(uuid.UUID("6b1f2f0e-5d0c-4f0b-9a55-3f2f0d6c1a77"))
"""The invented organisation of every scene."""
CLIENT: Final = ClientId("llano-alto.apps.example")
"""The client that the organisation registered with Google first."""


def person_record(about: PersonId, author: PersonId) -> Record:
    """Make a Person record that waits, written yesterday on this computer.

    Args:
        about: The person whom the record is about.
        author: Its author, the person herself when she signed up alone.

    Returns:
        The record, without a verdict.
    """
    return record_made(
        PERSON, author, 1, person=str(about), organisation=str(ORGANISATION), language="Spanish"
    )


def record_made(record_type: str, author: PersonId, days: int, **body: JsonValue) -> Record:
    """Make a record of this computer that waits.

    Args:
        record_type: The record's type.
        author: Its author.
        days: How many days ago she made it.
        **body: The record's body.

    Returns:
        The record, without a verdict.
    """
    return Record(
        identifier=new_record_id(days_ago(days)),
        type=record_type,
        version=1,
        author=author,
        key=KEY,
        time=days_ago(days),
        superseded_record=None,
        body=body,
    )


@dataclass(frozen=True)
class WaitingMembership:
    """The rows of membership and of the register that a test adds to a scene.

    Attributes:
        work: The scene, whose files take the rows.
    """

    work: WaitingWork

    # The records and the acts that do not count ----------------------------------------------

    def arrived(  # pylint: disable=too-many-arguments  # One keyword per fact of a record.
        self,
        record_type: str,
        author: PersonId,
        days: int,
        *,
        made: int | None = None,
        verdict: Verdict = Verdict.COUNTS,
        **body: JsonValue,
    ) -> RecordId:
        """Add a record that arrived in an accepted file of its author's computer.

        Args:
            record_type: The record's type.
            author: Its author.
            days: How many days ago it arrived.
            made: How many days ago she made it, or None for the day on which it arrived.
            verdict: The verdict of its arrival check.
            **body: The record's body.

        Returns:
            The record.
        """
        made_at = days_ago(days if made is None else made)
        record = new_record_id(made_at)
        path = f"shared/{record}"
        row = {
            "id": record,
            "identifier": record,
            "type": record_type,
            "author": author,
            "time": made_at,
            "arrived_at": days_ago(days),
            "verdict": verdict,
            "body": json.dumps(body),
            "file": path,
        }
        self._add("record", row)
        carried_by = {
            "path": path,
            "fingerprint": path,
            "file_key": KEY,
            "folder": "shared",
            "number": 1,
            "state": ReceivedFileState.ACCEPTED,
            "seen_at": days_ago(days),
        }
        self._add("received_file", carried_by)
        return record

    def refused(self, author: PersonId, days: int, *, may_count: bool) -> RecordId:
        """Add an act that the arrival check refused.

        Args:
            author: Its author.
            days: How many days ago it arrived.
            may_count: Whether it only came after her access or role ended (CE-7).

        Returns:
            The act's record.
        """
        record = self.arrived("Answer", author, days, verdict=Verdict.NOT_COUNTED)
        refusal = {
            "id": record,
            "record": record,
            "reason": RefusedActReason.ACT_NOT_ALLOWED,
            "coordinator_may_count": may_count,
        }
        self._add("refused_act", refusal)
        return record

    def uncounted_answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of an answer.
        self,
        author: PersonId,
        batch: BatchId | None,
        days: int | None,
        *,
        reason: NotCountedReason | None = NotCountedReason.ASSIGNMENT_CLOSED,
        blanked: bool = False,
        replaced: int | None = None,
        record: RecordId | None = None,
        counted: bool = False,
    ) -> RecordId:
        """Add an answer that Annotation keeps as not counted.

        Args:
            author: Who gave it.
            batch: The batch in which she gave it, or None for no batch.
            days: How many days ago it arrived, or None while it waits.
            reason: Why it does not count; None when the arrival check refused its record.
            blanked: Whether a coordinator blanked its value.
            replaced: How many days ago the reassignment that replaced her arrived, made two days
                earlier, or None when nobody replaced her; any other assignment ended with a
                hand-back a year ago.
            record: Its record, when the arrival check refused it; a new one when None.
            counted: Whether it counts after all.

        Returns:
            The answer's record.
        """
        answer = new_record_id(days_ago(days or 0)) if record is None else record
        arrived = None if days is None else days_ago(days)
        annotation = Module.ANNOTATION
        self.work.files.arrange(
            annotation,
            "observation",
            {"id": answer, "arrived_at": arrived, "sequence": uuid.uuid4()},
        )
        row = {
            "id": answer,
            "classified_by": author,
            "not_counted_reason": reason,
            "counted": counted,
            "blanked": blanked,
            "assignment": None if batch is None else self._closed(author, batch, replaced),
        }
        self.work.files.arrange(annotation, "answer", row)
        return answer

    def _closed(self, holder: PersonId, batch: BatchId, replaced: int | None) -> AssignmentId:
        state = AssignmentState.HANDED_BACK if replaced is None else AssignmentState.REASSIGNED
        held = Held(issued=400, state=state)
        assignment = self.work.assign(batch, holder, AssignmentKind.ANNOTATION, held)
        if replaced is None:
            kind, made = "hand_back", 365
            record = self.arrived("HandBack", holder, made)
        else:
            kind, made = "reassignment", replaced + 2
            record = self.arrived("Reassignment", PersonId(uuid.uuid4()), replaced, made=made)
        arrange, annotation = self.work.files.arrange, Module.ANNOTATION
        closing = {"id": record, "assignment": assignment, "closed_at": days_ago(made)}
        arrange(annotation, "assignment_closing", closing)
        arrange(annotation, kind, {"id": record})
        return assignment

    # The members and the client ----------------------------------------------------------------

    def founded(self, founder: PersonId, *, client: ClientId | None = None) -> None:
        """Add the founding record of the organisation, a year before the clock's start.

        Args:
            founder: The person who founded it.
            client: The client that the record brings, or None on a network drive.
        """
        record = self.arrived("FoundingRecord", founder, 365)
        row = {"id": record, "organisation": ORGANISATION, "client": client}
        self._add("founding_record", row)

    def client(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a client.
        self,
        coordinator: PersonId,
        days: int,
        *,
        client: ClientId = CLIENT,
        audience: ClientAudience | None = ClientAudience.EXTERNAL,
        expiry: dt.date | None = None,
        waiting: bool = False,
    ) -> None:
        """Add a record that brought a client, and the client it brought.

        Args:
            coordinator: Its author.
            days: How many days ago she made it.
            client: The client's identifier.
            audience: Whom the client admits, or None when the record names nobody.
            expiry: The day on which its secret expires, or None for a secret without one.
            waiting: Whether the record has not arrived yet.
        """
        record = (
            new_record_id(days_ago(days))
            if waiting
            else self.arrived("ClientRecord", coordinator, days)
        )
        row = {"id": record, "client_id": client, "audience": audience, "secret_expiry": expiry}
        self._add("storage_client", row)

    def computer(self, person: PersonId, name: str = "laptop") -> None:
        """Add a computer that a person registered, which her sign-up through the client does.

        Args:
            person: The person.
            name: What tells her computers apart.
        """
        row = {"person": person, "computer_key": ComputerKeyId(f"{person}-{name}")}
        self._add("computer_key", row)

    def status(
        self, person: PersonId, status: PersonStatus, days: int, *, made: int | None = None
    ) -> None:
        """Add the record with which a coordinator changed a person's status.

        Args:
            person: The person.
            status: Her new status.
            days: How many days ago it arrived.
            made: How many days ago the coordinator made it, or None for the day it arrived.
        """
        self.arrived(PERSON, person, days, made=made, person=str(person), status=status.value)

    def specialist_until(self, person: PersonId, end: dt.datetime | None) -> None:
        """Grant a person the specialist role until an instant.

        Args:
            person: The person.
            end: The last instant of her access, or None for a grant without an end.
        """
        row = grant_row(person, Role.SPECIALIST) | {"validity": Interval(GIVEN_AT, end)}
        self._add("role_grant", row)

    def append(self, *records: Record) -> None:
        """Put records of this computer in its outbox, where they wait to be sent.

        Args:
            *records: The records.
        """
        path = self.work.files.folder / OUTBOX_FILE
        with RecordOutbox(path, OneFolder(SHARED_FOLDER)) as outbox:
            outbox.append(*records)

    # The register ------------------------------------------------------------------------------

    def kept_answers(self, count: int, state: FileState = FileState.AVAILABLE) -> None:
        """Add typed notes that the register keeps for its visits.

        Args:
            count: How many.
            state: Where they stand, such as in «Papelera».
        """
        rows = [{"text": "an invented note", "file_state": state} for _ in range(count)]
        self.work.files.arrange(Module.FIELD_REGISTER, "kept_answer", *rows)

    def _add(self, table: str, row: Mapping[str, object]) -> None:
        self.work.files.arrange(Module.SYNCHRONISATION, table, row)
