"""The daily sign of life of the coordinators' computers, and the notice when it stops.

Six checks run only on a coordinator's computer (``StoppedCheck``), so they stop while every such
computer is offline. Each coordinator's computer therefore leaves a record file in the shared
folder on every day that it synchronises, and signs a ``CoordinatorDay`` record when it has
nothing else to send (D-987). A member's computer that finds no such file for three days tells
its person which checks stopped and asks the coordinators to keep one computer online. The
notice ends once a coordinator's file arrives (UC-10 E28, D-908).

Only the shared folder counts, because every member reads it and only coordinators read the
coordinators' folder (D-354).
"""

import datetime as dt
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import folder_of_path, key_start, key_start_in_name
from pacha.synchronisation.records import COORDINATOR_DAY, CoordinatorDayBody, RecordMaker
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows

SILENT_FOR: Final = dt.timedelta(days=3)
"""The time without a coordinator's file after which each member sees the notice (D-908)."""

# A file that waits for its stamps shows that its computer synchronised, so it counts from the
# time this computer first saw it. A rejected file proves nothing about who sent it.
_LAST_FILES: Final = (
    "SELECT file_key, MAX(COALESCE(arrived_at, seen_at)) FROM received_file"
    " WHERE folder = ? AND file_key IS NOT NULL AND state IN (?, ?) GROUP BY file_key"
)
# A computer that waits for its update keeps nothing of a file in a newer format but its path
# (UC-10 E6), so only the file's name tells whose computer sent it.
_UNREAD_FILES: Final = "SELECT path, seen_at FROM received_file WHERE state = ?"


class StoppedCheck(StrEnum):
    """What stops while no coordinator's computer synchronises, in the notice's order (E28.1)."""

    ACCESS_CHECK = "AccessCheck"
    WITNESSING = "Witnessing"
    KEY_COUNTERSIGNING = "KeyCountersigning"
    COPY_REMOVAL = "CopyRemoval"
    POSITION_BLANKING = "PositionBlanking"
    WEEKLY_BUNDLE = "WeeklyBundle"


@dataclass(frozen=True, slots=True)
class CoordinatorDays:
    """Signs a coordinator's day, and tells each member when three days pass without one.

    Attributes:
        own: The module's own file, which holds the received files, the keys and the roles.
        folders: The folders that this computer exchanges.
        outbox: The records that wait to be sent.
        bus: The event bus, which learns of the record once the outbox holds it.
        clock: The trusted clock (D-371).
        maker: Makes the record with this computer's key.
        notices: Where this computer's person sees the notice; None tells no one.
    """

    own: OwnFile
    folders: FolderPlan
    outbox: RecordOutbox
    bus: RecordBus
    clock: TrustedClock
    maker: RecordMaker
    notices: StoreNotices | None = None

    def sign(self, member: PersonId) -> None:
        """Sign that this coordinator's computer synchronises, on a day without a file of its own.

        Days are counted in UTC, as the record names them. An office computer that only receives
        on Tuesday therefore signs that morning, although its last file dates from Monday
        evening, less than 24 hours before (UC-10 E28.1, D-987).

        The exchange calls it before it sends, so the record goes up in that exchange. A record
        that already waits for the shared folder makes a file of its own, so none is added.

        Args:
            member: The person of this computer.
        """
        shared = self._shared()
        if shared is None or self.outbox.records_for(shared) or not self._coordinates(member):
            return
        today = _day_of(self.clock.now())
        last = self._last_files(shared).get(self.maker.key)
        if last is not None and _day_of(last) >= today:
            return
        body = CoordinatorDayBody(day=today)
        record = self.maker.make(COORDINATOR_DAY, body, author=member)
        self.outbox.append(record)
        self.bus.hand_on_waiting([record])

    def tell(self, member: PersonId) -> None:
        """List the notice after three days without a coordinator's file, and end an earlier one.

        The notice names the time of the last file and the checks that stopped, so the window
        can count the days and ask the coordinators to keep one computer online (E28.1).

        The exchange calls it only when it completed over a store with room, since otherwise a
        missing file does not show that the coordinators' computers are silent.

        Args:
            member: The person of this computer, whatever her role.
        """
        shared = self._shared()
        if shared is None or self.notices is None:
            return
        last = self._last_coordinators_file(shared)
        if last is None:
            return
        kind = NoticeKind.NO_COORDINATOR_SYNCHRONISED
        silent = self.clock.now() - last >= SILENT_FOR
        # A file that came after an earlier silence ends that notice, even when a new silence
        # began before this computer synchronised again.
        self.notices.end(member, kind, spared=last.isoformat())
        if silent:
            details = {"last_file_at": last.isoformat(), "stopped": list(StoppedCheck)}
            text = json.dumps(details, sort_keys=True, separators=(",", ":"))
            self.notices.tell(member, kind, text, last.isoformat())

    def _shared(self) -> SharedFolder | None:
        for folder in self.folders.written():
            if folder.folder.rpartition("/")[2] == SHARED_FOLDER:
                return folder
        return None

    def _coordinates(self, person: PersonId) -> bool:
        roles = MembershipRows(self.own.connection).roles_in_force(person, self.clock.now())
        return Role.COORDINATOR in roles

    def _coordinators_keys(self) -> frozenset[ComputerKeyId]:
        pairs = MembershipRows(self.own.connection).people_with_keys()
        coordinators = {person for person, _ in pairs if self._coordinates(person)}
        return frozenset(key for person, key in pairs if person in coordinators)

    def _last_coordinators_file(self, shared: SharedFolder) -> dt.datetime | None:
        """Give the time of the last file from any coordinator's computer, or None without one."""
        keys = self._coordinators_keys()
        starts = {key_start(key) for key in keys}
        read = [at for key, at in self._last_files(shared).items() if key in keys]
        unread = [at for start, at in self._unread_files(shared) if start in starts]
        return max(read + unread, default=None)

    def _unread_files(self, shared: SharedFolder) -> Iterator[tuple[str | None, dt.datetime]]:
        for path, seen_at in self.own.connection.execute(
            _UNREAD_FILES, (FileState.LEFT_UNREAD.value,)
        ):
            if folder_of_path(str(path)) == shared.folder:
                yield key_start_in_name(str(path)), dt.datetime.fromisoformat(str(seen_at))

    def _last_files(self, shared: SharedFolder) -> Mapping[ComputerKeyId, dt.datetime]:
        states = (FileState.ACCEPTED.value, FileState.WAITING_FOR_STAMPS.value)
        rows = self.own.connection.execute(_LAST_FILES, (shared.folder, *states))
        return {ComputerKeyId(str(k)): dt.datetime.fromisoformat(str(at)) for k, at in rows}


def _day_of(moment: dt.datetime) -> dt.date:
    return moment.astimezone(dt.UTC).date()
