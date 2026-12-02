"""How each exchange learns whether the cloud store still takes this computer's writes.

Before it sends, the exchange reads the store's room, and the items of a store with an item
limit, and keeps whether only the reserve is left (D-890, D-891). While the store counts as full,
the exchange packs only the records of the reserve, so answers wait in the outbox (D-594). After
the exchange, a write that the store refused for lack of room or for want of rights sets the state
that the enforcement point reads (D-591). When this computer's person is a coordinator, the Desktop
shell lists her the notices of UC-10 E3.2 and E27.1, once for each episode of the state.
"""

import datetime as dt
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import NoticeKind, Role, StoreWrites
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.ports import CloudStoreError, TimeSourceError
from pacha.synchronisation.room_ports import StoreNotices, StoreRoom
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.store_room import RoomPolicy, goes_into_reserve


@dataclass(frozen=True, slots=True)
class KeptRoom:
    """The store's state that the module's file keeps in its one row of ``store_room``.

    Attributes:
        writes: Whether the store takes this computer's writes.
        writes_since: When that state began, which names its episode.
        items: The last count of the organisation's items; None before the first.
        counted_at: When that count ran; None before the first.
        room_low_since: When the room outside the reserve fell under the warning's share; None
            while room is left.
    """

    writes: StoreWrites
    writes_since: dt.datetime
    items: int | None = None
    counted_at: dt.datetime | None = None
    room_low_since: dt.datetime | None = None


class KeptStoreRoom:
    """Keeps the store's state in Synchronisation and membership's own file (D-1057).

    No record gives the row, so the subscriber's replay never clears it; an update that rebuilds
    the file does, and the next exchange keeps the state again (S2 of D-1061).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the state in the module's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def last(self) -> KeptRoom | None:
        """Read the kept state.

        Returns:
            The state, or None before the first exchange that read the store.
        """
        row = self._own.connection.execute(
            "SELECT writes, writes_since, items, counted_at, room_low_since FROM store_room"
        ).fetchone()
        if row is None:
            return None
        return KeptRoom(
            StoreWrites(row[0]), _instant(row[1]), row[2], _maybe(row[3]), _maybe(row[4])
        )

    def keep(self, kept: KeptRoom) -> None:
        """Replace the kept state.

        Args:
            kept: The new state.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO store_room"
                " (id, writes, writes_since, items, counted_at, room_low_since)"
                " VALUES (1, ?, ?, ?, ?, ?)",
                (
                    kept.writes.value,
                    to_column(kept.writes_since),
                    kept.items,
                    to_column(kept.counted_at),
                    to_column(kept.room_low_since),
                ),
            )


def _instant(column: str) -> dt.datetime:
    return dt.datetime.fromisoformat(column)


def _maybe(column: str | None) -> dt.datetime | None:
    return None if column is None else _instant(column)


_STATE_OF_OUTCOME = {
    ExchangeOutcome.FULL: StoreWrites.FULL,
    ExchangeOutcome.REFUSED: StoreWrites.REFUSED,
}
_COUNTS_AS_FULL = frozenset({StoreWrites.RESERVE_ONLY, StoreWrites.FULL})


class RoomWatch:
    """Reads the store's room at each exchange, keeps its state and tells the coordinator."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per service the watch reads or writes.
        self,
        own: OwnFile,
        *,
        room: StoreRoom | None,
        folders: FolderPlan,
        clock: TrustedClock,
        notices: StoreNotices | None,
        policy: RoomPolicy | None = None,
    ) -> None:
        """Set the watch over its services.

        Args:
            own: The module's own file.
            room: The reading of the store's room; None for a store that gives none, whose
                writes alone tell that it is full.
            folders: The folders this computer writes, which lie in the organisation's folder.
            clock: The trusted clock (D-371).
            notices: The Desktop shell's notices; None where no shell runs, as in some tests.
            policy: The reserve and the warnings; the provisional ones of RoomPolicy when None.
        """
        self._kept = KeptStoreRoom(own)
        self._own = own
        self._room = room
        self._folders = folders
        self._clock = clock
        self._notices = notices
        self._policy = RoomPolicy() if policy is None else policy

    def measure(self) -> None:
        """Read the room before the exchange sends, and keep whether only the reserve is left.

        A store that cannot say its room still exchanges: its writes then tell whether it is
        full, and the state stays as the last exchange left it.
        """
        folder = self._organisation_folder()
        if self._room is None or folder is None:
            return
        now = self._clock.now()
        last = self._kept.last() or KeptRoom(StoreWrites.ACCEPTED, now)
        try:
            room = self._room.room(folder)
            items, counted_at = self._items(self._room, folder, last, now)
        except CloudStoreError:
            return
        limit = self._room.item_limit()
        full = self._policy.only_reserve_left(room, items, limit)
        low = self._policy.room_running_out(room)
        writes = StoreWrites.RESERVE_ONLY if full else StoreWrites.ACCEPTED
        self._kept.keep(
            KeptRoom(
                writes,
                last.writes_since if writes is last.writes else now,
                items,
                counted_at,
                (last.room_low_since or now) if low else None,
            )
        )

    def packs(self, record: Record) -> bool:
        """Tell whether the exchange packs a record of the outbox now.

        Args:
            record: A record that waits in the outbox.

        Returns:
            Every record while the store takes the writes; only those of the reserve while it
            counts as full (D-594, D-891).
        """
        kept = self._kept.last()
        return kept is None or kept.writes not in _COUNTS_AS_FULL or goes_into_reserve(record)

    def settle(self, outcome: ExchangeOutcome, member: PersonId) -> None:
        """Keep the state that the exchange's writes found, and tell a coordinator of it.

        Args:
            outcome: How the exchange ended.
            member: The person of this computer, whose act or clock started the exchange.
        """
        now = self._clock.now()
        last = self._kept.last()
        found = _STATE_OF_OUTCOME.get(outcome)
        if found is not None and (last is None or last.writes is not found):
            base = last or KeptRoom(found, now)
            self._kept.keep(KeptRoom(found, now, base.items, base.counted_at, base.room_low_since))
        elif (
            outcome is ExchangeOutcome.COMPLETED
            and last is not None
            and last.writes in {StoreWrites.FULL, StoreWrites.REFUSED}
        ):
            # Every write went up, so the store takes them again.
            self._kept.keep(KeptRoom(StoreWrites.ACCEPTED, now, last.items, last.counted_at))
        self._tell(member)

    def _tell(self, member: PersonId) -> None:
        kept = self._kept.last()
        if kept is None or self._notices is None or not self._is_coordinator(member):
            return
        if kept.writes is not StoreWrites.ACCEPTED:
            self._notices.tell(member, NoticeKind.STORE_FULL, None, kept.writes_since.isoformat())
        elif kept.room_low_since is not None:
            self._notices.tell(
                member, NoticeKind.ROOM_RUNNING_OUT, None, kept.room_low_since.isoformat()
            )
        limit = None if self._room is None else self._room.item_limit()
        left = self._policy.items_remaining(kept.items, limit)
        if left is not None and kept.counted_at is not None:
            # One notice for each count, so a coordinator reads how many items remain now.
            self._notices.tell(
                member, NoticeKind.ITEMS_REMAINING, str(left), kept.counted_at.isoformat()
            )

    def _is_coordinator(self, member: PersonId) -> bool:
        # The notices go to the coordinators only (D-591); a clock that states no time names no
        # role in force, so it tells nobody.
        try:
            at = self._clock.now()
        except TimeSourceError:
            return False
        return Role.COORDINATOR in MembershipRows(self._own.connection).roles_in_force(member, at)

    def _items(
        self, room: StoreRoom, folder: str, last: KeptRoom, now: dt.datetime
    ) -> tuple[int | None, dt.datetime | None]:
        limit = room.item_limit()
        if limit is None:
            return None, None
        if not self._policy.count_due(last.counted_at, last.items, limit, now):
            return last.items, last.counted_at
        return room.items(folder), now

    def _organisation_folder(self) -> str | None:
        # The written folders lie in the organisation's folder, «PACHA · name» (D-354).
        for written in self._folders.written():
            return written.folder.rpartition("/")[0] or written.folder
        return None
