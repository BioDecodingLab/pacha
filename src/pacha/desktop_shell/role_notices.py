"""The notice that tells a person that a coordinator removed one of their roles (UC-16 E7.1).

It has a module of its own, because ``reactions.py``, which maps each record type to its notices,
reached Pylint's limit of 1,000 lines.
"""

import datetime as dt

from pydantic import AwareDatetime

from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.notice_board import (
    NoticeBoard,
    Reading,
    access_text,
    counted,
    notice_for,
    read_body,
)
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


class _GrantBody(Reading):
    """The keys of a RoleGrant that tell the removal of a role and whose role it was."""

    person: PersonId
    role: Role
    # Read as instants, so two spellings of one instant still name the same grant.
    valid_from: AwareDatetime
    removed_at: AwareDatetime | None = None


class RoleRemovedNotice:
    """Tells a person that a coordinator removed one of their roles (UC-16 E7.1).

    A coordinator changes a grant's dates by removing the grant and giving a new one in one act,
    so a grant that starts at the instant of a removal replaces the removed grant, and the person
    keeps the role. The two records arrive in either order, so the shell keeps each grant's start,
    and a replacing grant takes the notice of the removal back.

    The catalog has no kind for a role removed, so the notice takes the kind of a change of access
    to the shared folders (D-1114). Its text is a JSON object that names the role, since every
    other text of that kind is one.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notice into the shell's file.

        Args:
            own: The shell's own file.
            audience: Not asked, since the record names its person.
        """
        del audience  # Every reaction of the map is made from the file and the audience.
        self._connection = own.connection
        self._board = NoticeBoard(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the person's notice, once, unless another grant replaces the removed one.

        Args:
            record: A RoleGrant record; only one that removes a grant may tell.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(_GrantBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        if body.removed_at is None:
            self._connection.execute(
                "INSERT OR IGNORE INTO role_start (id, person, role, started_at)"
                " VALUES (?, ?, ?, ?)",
                (
                    str(record.identifier),
                    str(body.person),
                    body.role.value,
                    to_column(body.valid_from),
                ),
            )
            removal = _removal_subject(body.role, body.valid_from)
            self._board.withdraw(
                notice_for(record, body.person, NoticeKind.FOLDER_ACCESS, subject=removal)
            )
            return
        replaced = self._connection.execute(
            "SELECT 1 FROM role_start WHERE person = ? AND role = ? AND started_at = ?",
            (str(body.person), body.role.value, to_column(body.removed_at)),
        ).fetchone()
        if replaced is None:
            text = access_text({"role": body.role.value})
            self._board.tell(
                record,
                arrival,
                body.person,
                NoticeKind.FOLDER_ACCESS,
                text=text,
                subject=_removal_subject(body.role, body.removed_at),
            )


def _removal_subject(role: Role, instant: dt.datetime) -> str:
    # A grant that replaces a removed one names the notice by the role and the instant that the
    # two records share, since it cannot know the removal's identifier (notice_for).
    return f"role removed|{role.value}|{to_column(instant)!s}"
