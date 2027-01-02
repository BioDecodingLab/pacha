"""Fakes and helpers for the tests of a refusing, full or silent cloud store (C12 of D-1066).

No test can fill a disk, so ``FakeRoom`` gives the room and the items that a test sets. The
shell's file lists a store notice once for each person, kind and episode and keeps the first
text, so ``KeptNotices`` keeps the notices by the same key (UC-10 E3.2, E27.1). The watch tells
only a coordinator, so ``make_coordinator`` grants that role and ``grant_role`` any other.
``writes_of`` and ``answers_of`` read the state that the enforcement point reads, and
``keep_silence`` leaves a silent store as an exchange leaves it.
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import NoticeKind, Role, RoleGrantState, StoreWrites
from pacha.shared_kernel.files import Module, OwnFile, own_file_path, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.views import OwnerFile, StoreRoomView
from pacha.synchronisation.room_ports import Room
from pacha.synchronisation.store_room import RoomPolicy
from tests.support.clock import START
from tests.support.role_grants import grant_row

ROOMY: Final = Room(free=10**12, total=10**13)
"""A store with a tenth of its 10 TB free, far above the reserve and the warning."""
LITTLE_ROOM: Final = Room(free=4 * 10**11, total=10**13)
"""A store with 4% of its 10 TB free, under the warning's 5% and above the reserve."""
RESERVE_LEFT: Final = Room(free=RoomPolicy().reserve_bytes, total=10**12)
"""A store with only the reserve of room left, so it counts as full (D-891)."""


class FakeRoom:
    """Gives a set room and item count, as a storage would report them.

    Attributes:
        reading: The room.
        counted: The items.
        limit: The most items that the storage holds, or None for no limit.
        counts: How many counts of the items ran.
        asked: Each folder whose room or items a call read, in order.
    """

    def __init__(self, room: Room, items: int = 0, limit: int | None = None) -> None:
        """Start with the room, the items and the limit that the test sets."""
        self.reading = room
        self.counted = items
        self.limit = limit
        self.counts = 0
        self.asked: list[str] = []

    def item_limit(self) -> int | None:
        """Give the set limit."""
        return self.limit

    def room(self, folder: str) -> Room:
        """Give the set room, and note the folder."""
        self.asked.append(folder)
        return self.reading

    def items(self, folder: str) -> int:
        """Give the set count, and note the folder and that a count ran."""
        self.asked.append(folder)
        self.counts += 1
        return self.counted


class KeptNotices:
    """Keeps each notice that the exchange hands to the shell, once per person, kind and occasion.

    Attributes:
        told: The text of each notice, by its person, kind and occasion.
    """

    def __init__(self) -> None:
        """Start with no notice."""
        self.told: dict[tuple[PersonId, NoticeKind, str], str | None] = {}

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        """Keep the notice, unless its occasion already listed it."""
        self.told.setdefault((person, kind, occasion), text)

    def end(self, person: PersonId, kind: NoticeKind, *, spared: str) -> None:
        """Drop the person's notices of the kind, except the one of the spared occasion."""
        for told in [key for key in self.told if key[:2] == (person, kind) and key[2] != spared]:
            del self.told[told]

    def listed(self) -> set[tuple[NoticeKind, str | None]]:
        """Give the kind and text of every notice listed."""
        return {(kind, text) for (_, kind, _), text in self.told.items()}

    def episodes(self, kind: NoticeKind) -> set[str]:
        """Give the episodes of every notice of the kind."""
        return {episode for (_, told, episode) in self.told if told is kind}


def answers_of(folder: Path, key: ComputerKeyId) -> bool:
    """Tell whether the store answered a key's last exchange, as the enforcement point reads it."""
    return StoreRoomView(OwnerFile.of(folder, Module.SYNCHRONISATION)).answers(key)


def keep_silence(folder: Path, key: ComputerKeyId) -> None:
    """Keep in Synchronisation's file under a data folder that the store did not answer a key."""
    with open_file(own_file_path(folder, Module.SYNCHRONISATION)) as connection:
        connection.execute("INSERT INTO store_silence (id, computer_key) VALUES (1, ?)", (key,))
    connection.close()


def writes_of(folder: Path) -> StoreWrites:
    """Read the store's state as the enforcement point reads it, through the module's view."""
    return StoreRoomView(OwnerFile.of(folder, Module.SYNCHRONISATION)).writes()


def make_coordinator(own: OwnFile, person: PersonId) -> None:
    """Grant the person the coordinator's role in Synchronisation's file, as a counted grant does.

    The watch tells only a coordinator (D-591), and a test's computer founds no organisation.
    """
    grant_role(own, person, Role.COORDINATOR)


def grant_role(
    own: OwnFile, person: PersonId, role: Role, state: RoleGrantState = RoleGrantState.GRANTED
) -> uuid.UUID:
    """Grant the person a role in Synchronisation's file, without the record that gave it.

    Args:
        own: The computer's Synchronisation file.
        person: The person who holds the grant.
        role: The role it gives.
        state: The grant's state at the fake clock's start, such as Withdrawn.

    Returns:
        The identifier of the grant, which its record would have too.
    """
    # A record of this identifier may follow, and the module reads none but a UUID version 7.
    grant = new_record_id(START)
    row = {"id": str(grant), **grant_row(person, role, state)}
    names = ", ".join(f'"{name}"' for name in row)
    marks = ", ".join("?" * len(row))
    sql = f"INSERT INTO role_grant ({names}) VALUES ({marks})"  # noqa: S608  # The test names them.
    with own.transaction() as connection:
        connection.execute(sql, tuple(to_column(value) for value in row.values()))
    return grant
