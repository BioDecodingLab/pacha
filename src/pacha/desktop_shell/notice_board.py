"""What every reaction of the shell shares to read a record and to list a notice.

The notice's identifier comes from the record, the person and what the notice names, so a second
handing adds nothing (C52 of D-1079).
"""

import json
import uuid
from collections.abc import Mapping
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.desktop_shell.store_notices import notice_of_occasion
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    NoticeId,
    PersonId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

# Every computer names a notice alike, from the record, the person and what the notice names, so
# a replay after a late record rebuilds the same identifiers (D-1091).
_NOTICES: Final = uuid.UUID("b3a8e6d4-52c9-4f17-8a0e-6d19c7f2e5b1")


class Reading(BaseModel):
    """What a reaction reads of a record's body: the keys it needs and no others.

    The module that writes the record owns its whole body. The shell asks for the few keys that
    its notice needs and ignores the rest, so a body that grows never breaks the reaction.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


def read_body[B: Reading](reading: type[B], record: Record) -> B | None:
    """Read the keys that a reaction needs from a record's body.

    A computer judges a record by its signature and its author's right to write it, not by its
    body. A body that lacks a key lists nothing and stops no other record, since one wrong body
    must not keep every computer from handling the records behind it (D-370).

    Args:
        reading: The model of the keys the reaction needs.
        record: The record.

    Returns:
        The keys, or None when the body does not hold them.
    """
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def counted(record: Record, arrival: ArrivalKey | None) -> bool:
    """Tell whether a record arrived and counts, as most reactions need before they list a notice.

    The two reactions to a field that a take moved ask the wider question instead, because a take
    may move a field although it does not count (pacha.desktop_shell.reactions).

    Args:
        record: The record; its verdict is None while it waits.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        True once the record arrived with the verdict that it counts (D-370).
    """
    return arrival is not None and record.verdict is Verdict.COUNTS


def access_text(details: Mapping[str, object]) -> str:
    """Write the text of a notice of a change of access, so the window reads them all alike.

    Args:
        details: What the notice names, such as the role removed.

    Returns:
        A JSON object with its keys sorted and no spaces.
    """
    return json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def notice_for(
    record: Record,
    person: PersonId,
    kind: NoticeKind,
    field: FieldOfASequenceId | None = None,
    *,
    subject: str | None = None,
) -> NoticeId:
    """Name the notice that a record makes for a person.

    Args:
        record: The record that causes the notice.
        person: The person it goes to.
        kind: What the notice is.
        field: The field it names, when it names one; a person has one notice for each field.
        subject: What the notice is about when several records of one command name it, such as
            the sequence that three failing photos belong to; the subject then replaces the
            record in the name, so the command lists one notice, whichever record arrives first.

    Returns:
        The same identifier for the same record, person, kind and field on every computer.
    """
    cause = str(record.identifier) if subject is None else subject
    name = f"{cause}|{person}|{kind.value}|{'' if field is None else field}"
    return NoticeId(uuid.uuid5(_NOTICES, name))


class NoticeBoard:
    """Lists notices in the shell's own file, once each, for the reactions of the shell."""

    def __init__(self, own: OwnFile) -> None:
        """Write the notices into the shell's own file.

        Args:
            own: The shell's own file, open for writing inside the subscriber's transaction.
        """
        self._own = own

    def withdraw(self, notice: NoticeId) -> None:
        """Take a listed notice out, once a later record shows that it was never true.

        Args:
            notice: The notice's identifier, from ``notice_for``; one that is not listed changes
                nothing.
        """
        self._own.connection.execute("DELETE FROM notice WHERE id = ?", (str(notice),))

    def tell(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column of a notice.
        self,
        record: Record,
        arrival: ArrivalKey,
        person: PersonId,
        kind: NoticeKind,
        *,
        text: str | None = None,
        field: FieldOfASequenceId | None = None,
        assignment: AssignmentId | None = None,
        subject: str | None = None,
        occasion: str | None = None,
    ) -> None:
        """List a notice for a person, once for each record, each subject or each occasion.

        A later record of the same subject only gives the listed notice its text, so a count
        that grows with each record stays true.

        Args:
            record: The record that causes the notice.
            arrival: The record's arrival key, whose stamp dates the notice by every computer's
                trusted time (D-371).
            person: The person it goes to.
            kind: What the notice is.
            text: What the notice names, such as a reason or a count; None when it names nothing.
            field: The field of a sequence it names, or None.
            assignment: The assignment it names, or None.
            subject: What several records of one command share, when one notice serves them all
                (``notice_for``); None names the notice by the record.
            occasion: What this computer's exchange may have listed the notice for before the
                record counted, such as a new computer key. The notice then keeps the name that
                the exchange gave it (``notice_of_occasion``); None names it by the record or
                the subject.
        """
        notice = (
            notice_for(record, person, kind, field, subject=subject)
            if occasion is None
            else notice_of_occasion(person, kind, occasion)
        )
        self._own.connection.execute(
            "INSERT INTO notice"
            " (id, notice, person, read, kind, text, raised_at, record, field, assignment)"
            " VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET text = excluded.text",
            (
                str(notice),
                str(notice),
                str(person),
                kind.value,
                text,
                to_column(arrival.stamp),
                str(record.identifier),
                to_column(field),
                to_column(assignment),
            ),
        )
