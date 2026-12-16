"""What each act does while the cloud store refuses writes or keeps only its reserve.

The cloud store may refuse this computer's writes, or fill up (UC-10 E3, D-591). PACHA leaves a
reserve of room and of items in the store for the security and privacy acts, and counts the store
as full for every other act once only that reserve is left (D-890, D-891). While the store refuses
writes or counts as full, the following holds (D-594):

- Answers and messages save, and their records wait in the outbox.
- The acts of the reserve save and go up into the reserve.
- The acts without a record run, and so does the exchange, which holds back itself what the
  store cannot take.
- Every other command says that it needs the cloud and saves nothing.
- Every query answers, so reading goes on.

The local API's enforcement point asks ``refuses_while``, and the exchange packs only the records
that ``goes_into_reserve`` accepts while the store counts as full. While only the reserve is left,
the exchange sends only the local files that hold such a record. A new act enters as one row of
``STORE_ACTS`` or ``RESERVE_RECORDS`` (C13 of D-1066).
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, StoreWrites
from pacha.shared_kernel.records import Record
from pacha.synchronisation.room_ports import Room

QUERY_PREFIXES: Final = ("get_", "list_", "count_")
"""The catalog names every query with one of these prefixes, and no command (S1 of D-1061)."""


class ActWhileStoreRefuses(StrEnum):
    """What a command does while the store refuses writes or counts as full."""

    WAITS = "Waits"
    """The act saves, and its records wait in the outbox until the store takes them."""
    RESERVE = "Reserve"
    """The act saves, and its records go up into the reserve of room and of items."""
    GOES_ON = "GoesOn"
    """The act writes no record for the store, or it is the exchange, which holds back itself
    what the store cannot take."""
    NEEDS_THE_CLOUD = "NeedsTheCloud"
    """The act says that it needs the cloud and saves nothing."""


def _always(arguments: Mapping[str, object]) -> bool:
    # The row's act does the same whatever its input, so the row needs no condition.
    del arguments
    return True


def _only_removes_or_ends_access(arguments: Mapping[str, object]) -> bool:
    # update_person also grants roles and changes a specialty, which need the cloud. Only the
    # removal of roles and the end of a person's access are security acts (UC-36 E12.1, D-891).
    changes = arguments.get("changes")
    if not isinstance(changes, PersonChanges):
        return False
    return (
        not changes.roles_to_grant
        and changes.specialty is None
        and changes.status in {None, PersonStatus.INACTIVE}
    )


@dataclass(frozen=True, slots=True)
class StoreAct:
    """One command whose behaviour differs from the default while the store refuses writes.

    Attributes:
        behaviour: What the command does while its condition holds.
        source: The use-case step or decision that gives the behaviour.
        applies: Says whether a call's arguments meet the row's condition; a call that does not
            needs the cloud.
    """

    behaviour: ActWhileStoreRefuses
    source: str
    applies: Callable[[Mapping[str, object]], bool] = _always


_WAITS: Final = ActWhileStoreRefuses.WAITS
_RESERVE: Final = ActWhileStoreRefuses.RESERVE
_GOES_ON: Final = ActWhileStoreRefuses.GOES_ON
_NO_RECORD: Final = "its contract writes only rows of this computer, never a record"

STORE_ACTS: Final[Mapping[str, StoreAct]] = MappingProxyType(
    {
        "record_answer": StoreAct(_WAITS, "UC-10 E3.1, D-594"),
        "record_sequence_answers": StoreAct(_WAITS, "UC-10 E3.1, D-594"),
        "record_individual_answer": StoreAct(_WAITS, "UC-10 E3.1, D-594"),
        "accept_proposals": StoreAct(
            _WAITS, "UC-10 E3.1, D-594: an accepted proposal is an answer"
        ),
        "supersede_earlier_answer": StoreAct(_WAITS, "UC-10 E3.1, D-594"),
        "write_message": StoreAct(_WAITS, "UC-10 E3.1, D-594"),
        "update_person": StoreAct(
            _RESERVE,
            "UC-36 E12.1, D-891: removing roles or ending access",
            _only_removes_or_ends_access,
        ),
        "revoke_computer_key": StoreAct(_RESERVE, "UC-36 E12.1 (V4), D-891"),
        "disconnect_computer": StoreAct(_RESERVE, "UC-36 E12.1 (V6), D-891"),
        "erase_message_text": StoreAct(_RESERVE, "UC-10 E3.1, D-891"),
        "remove_misplaced_copy": StoreAct(_RESERVE, "UC-10 E3.1 (E22), D-891, D-970"),
        "synchronise": StoreAct(_GOES_ON, "UC-10 E3.2: a coordinator learns at her exchange"),
        "close_guide": StoreAct(_GOES_ON, _NO_RECORD),
        "free_space": StoreAct(_GOES_ON, _NO_RECORD),
        "cancel_task": StoreAct(_GOES_ON, _NO_RECORD),
        "dismiss_task": StoreAct(_GOES_ON, _NO_RECORD),
        "retry_task": StoreAct(_GOES_ON, _NO_RECORD),
        "recover_background_work": StoreAct(_GOES_ON, _NO_RECORD),
        "download_new_version": StoreAct(_GOES_ON, _NO_RECORD),
        "mark_notices_read": StoreAct(_GOES_ON, _NO_RECORD),
    }
)
"""The commands that do not need the cloud while the store refuses writes, by operation.

Every other command needs the cloud. Two acts of the reserve have no command yet, so each one's
task adds its row here:

- Blanking an answer, for which the catalog holds no operation.
- Erasing a medium with «Borrar el archivo», for which the catalog holds no operation either.

``RESERVE_RECORDS`` already takes ``BlankingAct``, so only «Borrar el archivo» adds a row there
too.
"""


def is_query(operation: str) -> bool:
    """Tell whether an operation of the catalog only reads.

    Args:
        operation: The catalog's name of the operation.

    Returns:
        True for a query, whose name starts with get_, list_ or count_.
    """
    return operation.startswith(QUERY_PREFIXES)


def act_while_store_refuses(
    operation: str, arguments: Mapping[str, object]
) -> ActWhileStoreRefuses:
    """Say what a call does while the store refuses writes or counts as full.

    Args:
        operation: The catalog's name of a command.
        arguments: The call's arguments by parameter name.

    Returns:
        The row's behaviour when the call meets its condition, and NeedsTheCloud otherwise.
    """
    row = STORE_ACTS.get(operation)
    if row is None or not row.applies(arguments):
        return ActWhileStoreRefuses.NEEDS_THE_CLOUD
    return row.behaviour


def refuses_while(writes: StoreWrites, operation: str, arguments: Mapping[str, object]) -> bool:
    """Tell whether a call must say that it needs the cloud and save nothing (D-594).

    Args:
        writes: Whether the store takes this computer's writes.
        operation: The catalog's name of the operation.
        arguments: The call's arguments by parameter name.

    Returns:
        True only for a command that needs the cloud while the store does not take every write.
    """
    if writes is StoreWrites.ACCEPTED or is_query(operation):
        return False
    return act_while_store_refuses(operation, arguments) is ActWhileStoreRefuses.NEEDS_THE_CLOUD


def _removes_role(record: Record) -> bool:
    # A RoleGrant record also grants and changes roles; only the one that removes a grant is a
    # security act (D-891).
    return record.body.get("removed_at") is not None


def _ends_access(record: Record) -> bool:
    # A Person record also records her other changes; only setting her inactive ends her access.
    return record.body.get("status") == PersonStatus.INACTIVE.value


def _every_record(record: Record) -> bool:
    del record
    return True


RESERVE_RECORDS: Final[Mapping[str, Callable[[Record], bool]]] = MappingProxyType(
    {
        "RoleGrant": _removes_role,
        "Person": _ends_access,
        "ComputerKeyRevocation": _every_record,
        "MessageErasure": _every_record,
        "BlankingAct": _every_record,
        "MisplacedCopyRemoval": _every_record,
    }
)
"""The records that go up into the reserve while the store counts as full, by record type."""


def goes_into_reserve(record: Record) -> bool:
    """Tell whether a record of the outbox records a security or privacy act (D-891).

    Args:
        record: A record that waits in the outbox.

    Returns:
        True when its type and body record an act of the reserve.
    """
    rule = RESERVE_RECORDS.get(record.type)
    return rule is not None and rule(record)


@dataclass(frozen=True, slots=True)
class RoomPolicy:
    """The sizes of the reserve and when PACHA warns and counts, all provisional (D-593).

    UC-10 leaves the reserve's size and the warning's lead open until they are measured. A test
    estimates a record file that carries one security act with its two notary stamps at under
    32 KiB, so the reserve of room holds 1,000 such files and the reserve of items 1,000 items.

    Attributes:
        reserve_bytes: The room that PACHA leaves for the acts of the reserve.
        reserve_items: The items that PACHA leaves for the acts of the reserve.
        warn_share: The share of the store's size below which the room left outside the reserve
            makes PACHA warn the coordinators that room is running out (UC-10 E3.2).
        items_share: The share of the item limit at which PACHA tells how many items remain
            (D-890: 80%).
        count_every: How long a count of the items serves before the next one, since a count
            lists the whole folder.
        count_near_limit: The same, once the last count reached ``items_share``.
    """

    reserve_bytes: int = 1_000 * 32 * 1024
    reserve_items: int = 1_000
    warn_share: float = 0.05
    items_share: float = 0.8
    count_every: dt.timedelta = dt.timedelta(days=1)
    count_near_limit: dt.timedelta = dt.timedelta(hours=1)

    def only_reserve_left(self, room: Room, items: int | None, item_limit: int | None) -> bool:
        """Tell whether only the reserve of room or of items is left (D-891).

        Args:
            room: The store's room, as the storage reports it.
            items: The last count of the organisation's items; None when never counted.
            item_limit: The most items the store holds; None for a store without a limit.

        Returns:
            True when the free room or the free items reach the reserve or fall below it.
        """
        if room.free is not None and room.free <= self.reserve_bytes:
            return True
        return (
            items is not None
            and item_limit is not None
            and item_limit - items <= self.reserve_items
        )

    def room_running_out(self, room: Room) -> bool:
        """Tell whether the room left outside the reserve falls below the warning's share.

        Args:
            room: The store's room.

        Returns:
            True when the storage gives its size and little room is left; False otherwise.
        """
        if room.free is None or room.total is None:
            return False
        return room.free - self.reserve_bytes < self.warn_share * room.total

    def items_remaining(self, items: int | None, item_limit: int | None) -> int | None:
        """Give the items that remain once the count reached the share of the limit (D-890).

        Args:
            items: The last count of the organisation's items; None when never counted.
            item_limit: The most items the store holds; None for a store without a limit.

        Returns:
            The items left below the limit, or None while the count stays under the share. For
            example, 400,000 items of 500,000 give 100,000.
        """
        if items is None or item_limit is None or items < self.items_share * item_limit:
            return None
        return max(item_limit - items, 0)

    def count_due(
        self, counted_at: dt.datetime | None, items: int | None, item_limit: int, now: dt.datetime
    ) -> bool:
        """Tell whether the items need a new count, so that no exchange lists the store each time.

        Args:
            counted_at: When the last count ran; None before the first.
            items: The last count; None before the first.
            item_limit: The most items the store holds.
            now: The trusted time (D-371).

        Returns:
            True before the first count and once the last count has served its time.
        """
        if counted_at is None or items is None:
            return True
        near = items >= self.items_share * item_limit
        return now - counted_at >= (self.count_near_limit if near else self.count_every)
