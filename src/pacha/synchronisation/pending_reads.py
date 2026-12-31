"""What the files of Synchronisation and membership hold of the work that waits for a person.

A person's home lists the work that waits for her in each of her roles (UC-51 main.2). A
specialist sees when her access ends. A coordinator sees the late and the refused acts, the
members awaiting a role, the places of the organisation's client, the steps left after the
founding and the reminder to renew the client's secret. The local API's adapter of
``PendingWorkView`` asks this module over files opened read-only, and gives it what the files of
other modules tell (D-1038, D-1057).

An item names a subject only where it opens one thing: a group of late acts, a member or a step.
A count of several things, a time limit alone and a reminder name none.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol, cast

from pacha.shared_kernel.bus import WaitingRecord
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import ItemWarning, PendingItemKind, Role
from pacha.shared_kernel.files import from_column, to_column
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.pending_items import PendingItems
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.role_grants import role_grant_at
from pacha.shared_kernel.values import Interval, UncountedAnswer
from pacha.synchronisation.access_check import first_waiting_authors
from pacha.synchronisation.client_places import PLACES_WARNING, client_places_used
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.commitments import CommitmentRows
from pacha.synchronisation.exchange_reports import ExchangeReads
from pacha.synchronisation.exchange_store import FileState, waiting_records_of
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.guide import ChecklistStep, founding_checklist
from pacha.synchronisation.late_acts import LateAct, late_act_groups
from pacha.synchronisation.records import PERSON
from pacha.synchronisation.store import MembershipRows

SECRET_REMINDER: Final = dt.timedelta(days=60)
"""How long before the client's secret expires the reminder to renew it starts (UC-46 V3)."""

_GRANTS: Final = (
    'SELECT "validity", "removed_at" FROM "role_grant" WHERE "person" = ? AND "role" = ?'
)
_LATE_ACTS: Final = (
    "SELECT record.id, record.author, record.arrived_at FROM refused_act"
    " JOIN record ON record.id = refused_act.id WHERE refused_act.coordinator_may_count = 1"
)
# The record that creates a person always names a language, so the first one that names a language
# created her. A coordinator's later change names none, and it never gives its own date to a
# sign-up that still waits on a network drive (UC-44 E2.4).
_SIGNED_UP_AT: Final = (
    'SELECT MIN("arrived_at") FROM "record" WHERE "type" = ? AND "verdict" = ?'
    """ AND json_extract("body", '$.person') = ?"""
    """ AND json_extract("body", '$.language') IS NOT NULL"""
)
_ARRIVALS_OF: Final = (
    'SELECT "id", "arrived_at" FROM "record" WHERE "id" IN (SELECT "value" FROM json_each(?))'
)
_TIMES_OF_TYPE: Final = 'SELECT "time" FROM "record" WHERE "type" = ? AND "verdict" = ?'


class OtherModules(Protocol):
    """Tells what the coordinators' items need from the files of other modules."""

    def uncounted_answers(self) -> list[UncountedAnswer]:
        """Give every answer that Annotation keeps as not counted."""

    def steps_done(self) -> frozenset[ChecklistStep]:
        """Give the steps of the founding checklist whose traces other modules hold."""


@dataclass(frozen=True, slots=True)
class MembershipFiles:
    """The two files of the module, open for reading: its own and its outbox.

    Attributes:
        own: A connection to the module's own file.
        outbox: A connection to the outbox's file, ``OUTBOX_FILE``.
    """

    own: sqlite3.Connection
    outbox: sqlite3.Connection

    def waiting(self) -> Iterable[WaitingRecord]:
        """List this computer's records that have not arrived, in the order it made them.

        They wait in the outbox, or in a file of this computer that waits for its stamps (D-597).
        ``OwnWaitingRecords`` finds them in the same two places through the open stores of the
        exchange, which write their files, so a view cannot use it (D-1057).

        Returns:
            The records, each once.
        """
        keys = {str(key) for (key,) in self.outbox.execute("SELECT key FROM outbox_keys")}
        lines: list[bytes] = []
        # A file keeps its content as long as it waits, and only so long.
        for key, content in self.own.execute(
            "SELECT file_key, content FROM received_file WHERE state = ?",
            (to_column(FileState.WAITING_FOR_STAMPS),),
        ):
            if key in keys:
                lines += record_lines_of(str(content).encode())
        lines += (bytes(line) for (line,) in self.outbox.execute("SELECT line FROM outbox_records"))
        return waiting_records_of(lines, self.own)

    def last_made(self, record_type: str) -> dt.datetime | None:
        """Give the time of the latest act of one type that counts or still waits.

        Args:
            record_type: The type of its record, which another module may own.

        Returns:
            The trusted time at which its author made it (D-371), or None without such an act.
        """
        counted = self.own.execute(_TIMES_OF_TYPE, (record_type, to_column(Verdict.COUNTS)))
        times = [dt.datetime.fromisoformat(str(time)) for (time,) in counted]
        times += [item.record.time for item in self.waiting() if item.record.type == record_type]
        return max(times, default=None)


class PendingReads:
    """Gives the items of the module's kinds that wait for one person."""

    def __init__(
        self, files: MembershipFiles, member: PersonId, others: OtherModules, now: dt.datetime
    ) -> None:
        """Keep what every read needs.

        Args:
            files: The module's two files, which the reads never write.
            member: The person whose home it is.
            others: What the files of other modules tell.
            now: The trusted time, from which the days of a wait count (D-371).
        """
        self._files = files
        self._rows = MembershipRows(files.own)
        self._member = member
        self._others = others
        self._now = now
        self._item = PendingItems(now).item

    def waiting_in(self, role: Role) -> list[PendingItem]:
        """Give what waits for her in one of her roles.

        Args:
            role: The role.

        Returns:
            The items, grouped by kind; none for a role whose work the module does not hold.
        """
        return [item for read in _READS_OF.get(role, ()) for item in read(self)]

    def access_ending(self) -> list[PendingItem]:
        """Give the end of a specialist's access, or nothing while a grant of hers has no end."""
        ends: list[dt.datetime] = []
        for validity, removed_at in self._files.own.execute(
            _GRANTS, (to_column(self._member), to_column(Role.SPECIALIST))
        ):
            span = _interval(validity)
            removed = None if removed_at is None else _instant(removed_at)
            if role_grant_at(span, removed, self._now).in_force:
                if span.end is None:
                    return []
                ends.append(span.end)
        return [self._item(PendingItemKind.ACCESS_ENDING, 1, time_limit=max(ends))] if ends else []

    def late_acts(self) -> list[PendingItem]:
        """Give each group of late acts, named by its person, its batch and its reason.

        The reason is the last part of the subject. It is a value of ``NotCountedReason``, which
        the window words in the reader's language (D-1063).
        """
        refused = [
            LateAct(RecordId(uuid.UUID(record)), PersonId(uuid.UUID(author)), _instant(arrived))
            for record, author, arrived in self._files.own.execute(_LATE_ACTS)
        ]
        uncounted = self._others.uncounted_answers()
        reassigned_at = self._arrivals_of(
            {answer.replaced_by for answer in uncounted if answer.replaced_by is not None}
        )
        items: list[PendingItem] = []
        for group in late_act_groups(refused, uncounted, reassigned_at):
            parts = (self._name_of(group.author), group.batch, group.reason.value)
            subject = ", ".join(part for part in parts if part)
            items.append(
                self._item(
                    PendingItemKind.LATE_ACTS_GROUP,
                    len(group.acts),
                    since=group.since,
                    subject=subject,
                )
            )
        return items

    def refused_acts(self) -> list[PendingItem]:
        """Give the count of the refused acts that no coordinator can count (UC-10 E18, E23)."""
        acts = ExchangeReads(self._files.own).refused_acts()
        if not acts:
            return []
        return [self._item(PendingItemKind.REFUSED_ACTS, len(acts), since=acts[0].arrived_at)]

    def members_awaiting_role(self) -> list[PendingItem]:
        """Give each member awaiting a role, by the rule of the access check (UC-44 E2, D-933)."""
        waiting_authors = first_waiting_authors(self._files.waiting())
        return [
            self._item(
                PendingItemKind.MEMBER_AWAITING_ROLE,
                1,
                since=self._signed_up_at(member),
                subject=self._name_of(member),
            )
            for member in self._rows.awaiting_role(waiting_authors)
        ]

    def client_places(self) -> list[PendingItem]:
        """Give the places used of an unverified Google client, with a warning from 80 on."""
        used = client_places_used(self._files.own)
        if used is None:
            return []
        warning = ItemWarning.CLIENT_PLACES_NEAR_LIMIT if used >= PLACES_WARNING else None
        return [self._item(PendingItemKind.CLIENT_PLACES_USED, used, warning=warning)]

    def founding_steps_left(self) -> list[PendingItem]:
        """Give each step left to prepare the organisation, named by its key (UC-46 main.4)."""
        founding = self._rows.founding_record()
        if founding is None:
            return []
        checklist = founding_checklist(
            committed=CommitmentRows(self._files.own).any_written(founding.organisation),
            invited=self._rows.person_count() > 1,
            done_elsewhere=self._others.steps_done(),
        )
        return [
            self._item(PendingItemKind.FOUNDING_STEPS_LEFT, 1, subject=step.step)
            for step in checklist
            if not step.marked
        ]

    def secret_renewal(self) -> list[PendingItem]:
        """Give the reminder to renew the client's secret, until a new secret arrives (UC-46 V3)."""
        client = ClientRows(self._files.own).in_force()
        if client is None or client.secret_expiry is None:
            return []
        # The console names the day alone, so the secret may fail from that day's first instant.
        expires = dt.datetime.combine(client.secret_expiry, dt.time(), dt.UTC)
        if self._now < expires - SECRET_REMINDER:
            return []
        return [self._item(PendingItemKind.CLIENT_SECRET_RENEWAL, 1, time_limit=expires)]

    def _arrivals_of(self, records: Iterable[RecordId]) -> dict[RecordId, dt.datetime]:
        named = json.dumps([str(record) for record in records])
        return {
            RecordId(uuid.UUID(record)): _instant(arrived)
            for record, arrived in self._files.own.execute(_ARRIVALS_OF, (named,))
        }

    def _name_of(self, person: PersonId) -> str | None:
        # A deletion takes the person's row away and leaves her acts, which then name nobody.
        row = self._files.own.execute(
            'SELECT "display_name" FROM "person" WHERE "id" = ?', (to_column(person),)
        ).fetchone()
        return None if row is None or not row[0] else str(row[0])

    def _signed_up_at(self, member: PersonId) -> dt.datetime | None:
        ((arrived,),) = self._files.own.execute(
            _SIGNED_UP_AT, (PERSON, to_column(Verdict.COUNTS), to_column(member))
        ).fetchall()
        return None if arrived is None else _instant(arrived)


def _interval(column: str) -> Interval[dt.datetime]:
    # A column of this type always reads back as an interval of instants.
    return cast("Interval[dt.datetime]", from_column(Interval[dt.datetime], column))


def _instant(column: str) -> dt.datetime:
    return dt.datetime.fromisoformat(column)


_READS_OF: Final[Mapping[Role, tuple[Callable[[PendingReads], list[PendingItem]], ...]]] = (
    MappingProxyType(
        {
            Role.SPECIALIST: (PendingReads.access_ending,),
            Role.COORDINATOR: (
                PendingReads.late_acts,
                PendingReads.refused_acts,
                PendingReads.members_awaiting_role,
                PendingReads.client_places,
                PendingReads.founding_steps_left,
                PendingReads.secret_renewal,
            ),
        }
    )
)
"""The reads that serve each role; every other role finds no work in this module's files."""
