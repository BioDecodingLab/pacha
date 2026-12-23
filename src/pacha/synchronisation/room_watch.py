"""How each exchange learns whether the cloud store still takes this computer's writes.

Before it sends, the exchange reads the store's room, and the items of a store with an item
limit, and keeps whether only the reserve is left (D-890, D-891). While the store counts as full,
or the reading shows only the reserve left, the exchange packs only the records of the reserve, so
answers wait in the outbox (D-594). While only the reserve is left, a file that an earlier
exchange packed goes up only when it holds an act of the reserve. The stamps of a file with such an
act use the reserve too, since the act counts for nobody without them. After the exchange, a write
that the store refused for lack of room or for want of rights sets the state that the enforcement
point reads (D-591). That state lasts until an exchange completes, so one episode covers every
exchange in between. When this computer's person is a coordinator, the Desktop shell lists her the
notices of UC-10 E3.2 and E27.1, once for each episode of the state.
"""

import dataclasses
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import NoticeKind, Role, StoreWrites
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import ExchangeOutcome, ExchangeStore
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.records import FILE_STAMPS
from pacha.synchronisation.room_ports import StoreNotices, StoreRoom
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.store_room import RoomPolicy, goes_into_reserve

_COUNTS_AS_FULL = frozenset({StoreWrites.RESERVE_ONLY, StoreWrites.FULL})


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
        items_high_since: When the count of items reached the share of the limit; None while it
            stays under that share.
    """

    writes: StoreWrites
    writes_since: dt.datetime
    items: int | None = None
    counted_at: dt.datetime | None = None
    room_low_since: dt.datetime | None = None
    items_high_since: dt.datetime | None = None

    def turned(self, writes: StoreWrites, now: dt.datetime) -> "KeptRoom":
        """Give the state after the store's writes turn to a new value.

        The episode goes on while a coordinator would read the same case: the store takes the
        writes, counts as full or refuses them (UC-10 E3.1). The end of the room outside the
        reserve and a write refused for lack of room are both a full store, so a move between
        them lists no second notice (D-591).

        Args:
            writes: The new value.
            now: The trusted time, which begins a new episode.

        Returns:
            The state with the new value, and with its episode's start.
        """
        goes_on = _case_of(writes) is _case_of(self.writes)
        return dataclasses.replace(
            self, writes=writes, writes_since=self.writes_since if goes_on else now
        )


def _case_of(writes: StoreWrites) -> StoreWrites:
    return StoreWrites.FULL if writes in _COUNTS_AS_FULL else writes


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
            "SELECT writes, writes_since, items, counted_at, room_low_since, items_high_since"
            " FROM store_room"
        ).fetchone()
        if row is None:
            return None
        return KeptRoom(
            StoreWrites(row[0]),
            _instant(row[1]),
            row[2],
            _maybe(row[3]),
            _maybe(row[4]),
            _maybe(row[5]),
        )

    def keep(self, kept: KeptRoom) -> None:
        """Replace the kept state.

        Args:
            kept: The new state.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO store_room"
                " (id, writes, writes_since, items, counted_at, room_low_since, items_high_since)"
                " VALUES (1, ?, ?, ?, ?, ?, ?)",
                (
                    kept.writes.value,
                    to_column(kept.writes_since),
                    kept.items,
                    to_column(kept.counted_at),
                    to_column(kept.room_low_since),
                    to_column(kept.items_high_since),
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
_FOUND_BY_WRITES = frozenset(_STATE_OF_OUTCOME.values())
_RESERVE_ONLY_REASON = (
    "only the reserve of the cloud store is left, so only the files with a security or privacy"
    " act go up, and the other records wait in the outbox"
)


class RoomWatch:  # pylint: disable=too-many-instance-attributes  # One field per service, and the room this exchange read.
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
        self._by_room: StoreWrites | None = None

    def measure(self) -> None:
        """Read the room before the exchange sends, and keep whether only the reserve is left.

        A store that cannot say its room still exchanges: its writes then tell whether it is
        full, and the state stays as the last exchange left it. A state that a refused write
        found stays too, whatever the room: a network drive with a quota for each user reports
        free room and still refuses the writes (D-591).
        """
        self._by_room = None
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
        high = self._policy.items_remaining(items, limit) is not None
        self._by_room = StoreWrites.RESERVE_ONLY if full else StoreWrites.ACCEPTED
        # Only an exchange that completes ends a refusal that a write found. Until then the
        # enforcement point keeps refusing the commands, also while this exchange runs (D-594).
        writes = last.writes if last.writes in _FOUND_BY_WRITES else self._by_room
        self._kept.keep(
            dataclasses.replace(
                last.turned(writes, now),
                items=items,
                counted_at=counted_at,
                room_low_since=(last.room_low_since or now) if low else None,
                items_high_since=(last.items_high_since or now) if high else None,
            )
        )

    def packs(self, record: Record) -> bool:
        """Tell whether the exchange packs a record that no local file holds yet.

        A record that an earlier exchange packed waits in its file, which ``sends`` decides.

        Args:
            record: A record that waits in the outbox.

        Returns:
            Only the records of the reserve while the store counts as full, or while this
            exchange's reading shows only the reserve left, and every record otherwise (D-594,
            D-891). A store that refuses the writes with room left still gets every record, since
            only a write tells when it takes them again.
        """
        if self._uses_reserve(record):
            return True
        # A refusal that a write found keeps its state whatever the room, so the reading of this
        # exchange holds the answers back too once the store fills meanwhile (D-891).
        kept = self._kept.last()
        full = kept is not None and kept.writes in _COUNTS_AS_FULL
        return not full and self._by_room is not StoreWrites.RESERVE_ONLY

    def sends(self, records: Sequence[Record]) -> bool:
        """Tell whether the exchange sends a local file that an earlier exchange packed.

        Args:
            records: The records of the file.

        Returns:
            While only the reserve is left, True only for a file that holds an act of the
            reserve, which goes up whole since its author signed it whole (D-581, D-891). A file
            of other records stays local, a file half sent included, and its records wait in the
            outbox (UC-10 E3.1). Every file goes up otherwise, also while a refusal that a write
            found lasts, so a write tells when the refusal ends.
        """
        return not self._only_reserve_left() or any(self._uses_reserve(each) for each in records)

    def _uses_reserve(self, record: Record) -> bool:
        """Tell whether a record is an act of the reserve, or the stamps that such an act needs.

        A file may go up before two notaries answer, and it counts for nobody until this
        computer's next file carries its stamps (D-597, UC-10 E11.1). The stamps of an act's file
        therefore use the reserve as the act does (UC-10 E3.1). The file that carries them may lack
        its own stamps, so the search follows the files from one to the next. The stamps of any
        other file wait for room, as that file's records would (D-891).
        """
        if record.type != FILE_STAMPS:
            return goes_into_reserve(record)
        stamped = Fingerprint(str(record.body.get("file")))
        return any(map(self._uses_reserve, ExchangeStore(self._own).records_of_file(stamped)))

    def _only_reserve_left(self) -> bool:
        if self._by_room is not None:
            return self._by_room is StoreWrites.RESERVE_ONLY
        # A failed reading leaves the state that the last exchange kept. Only ReserveOnly says that
        # the room fell to the reserve; a Full or Refused state that a write found says only that
        # the writes failed, so its files go up and a write tells when it ends (D-591, D-891).
        kept = self._kept.last()
        return kept is not None and kept.writes is StoreWrites.RESERVE_ONLY

    def settle(self, outcome: ExchangeOutcome, member: PersonId) -> None:
        """Keep the state that the exchange's writes found, and tell a coordinator of it.

        Args:
            outcome: How the exchange ended.
            member: The person of this computer, whose act or clock started the exchange.
        """
        now = self._clock.now()
        last = self._kept.last()
        writes = self._writes_after(outcome, last)
        if writes is not None and (last is None or last.writes is not writes):
            self._kept.keep((last or KeptRoom(writes, now)).turned(writes, now))
        self._tell(member, now)

    def ended(
        self, outcome: ExchangeOutcome, reason: str | None
    ) -> tuple[ExchangeOutcome, str | None]:
        """Give the outcome that the exchange's log keeps, once ``settle`` kept the state.

        An exchange that completes still ends Full while only the reserve is left. It sent only
        the files that hold an act of the reserve, and the other records wait in the outbox, so
        the log must not date a success at an exchange that held her answers back (UC-10 E3.1,
        D-891).

        Args:
            outcome: How the exchange ended.
            reason: The reason the log keeps; None for a completed exchange.

        Returns:
            The outcome and reason that the log keeps.
        """
        kept = self._kept.last()
        if (
            outcome is ExchangeOutcome.COMPLETED
            and kept is not None
            and kept.writes in _COUNTS_AS_FULL
        ):
            return ExchangeOutcome.FULL, _RESERVE_ONLY_REASON
        return outcome, reason

    def _writes_after(self, outcome: ExchangeOutcome, last: KeptRoom | None) -> StoreWrites | None:
        found = _STATE_OF_OUTCOME.get(outcome)
        if found is not None:
            return found
        if (
            outcome is ExchangeOutcome.COMPLETED
            and last is not None
            and last.writes in _FOUND_BY_WRITES
        ):
            # No write was refused, so the store takes them again, as far as its room allows.
            return self._by_room or StoreWrites.ACCEPTED
        return None

    def _tell(self, member: PersonId, now: dt.datetime) -> None:
        kept = self._kept.last()
        if kept is None or self._notices is None or not self._is_coordinator(member, now):
            return
        # Only a full store gives this notice: UC-10 E3.2 tells every coordinator that the store
        # is full, while a store that refuses her writes shows in her exchange's outcome (E3.1).
        if kept.writes in _COUNTS_AS_FULL:
            self._notices.tell(member, NoticeKind.STORE_FULL, None, kept.writes_since.isoformat())
        elif kept.room_low_since is not None:
            self._notices.tell(
                member, NoticeKind.ROOM_RUNNING_OUT, None, kept.room_low_since.isoformat()
            )
        limit = None if self._room is None else self._room.item_limit()
        left = self._policy.items_remaining(kept.items, limit)
        if left is not None and kept.items_high_since is not None:
            # D-890 tells each coordinator once, when the count reaches the share of the limit, so
            # the notice names the episode's start, and the hourly counts after it list nothing.
            self._notices.tell(
                member, NoticeKind.ITEMS_REMAINING, str(left), kept.items_high_since.isoformat()
            )

    def _is_coordinator(self, member: PersonId, now: dt.datetime) -> bool:
        # The notices go to the coordinators only (D-591).
        return Role.COORDINATOR in MembershipRows(self._own.connection).roles_in_force(member, now)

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
