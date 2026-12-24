"""The exchange of the world of UC-44, which moves record files between its computers.

The world of ``uc_44_world.py`` hands this exchange to every computer. It keeps the files of each
organisation's folder and stamps each file, as the notaries would (D-1119).
"""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.dtos import (
    Notice,
    RecordFileRef,
)
from pacha.shared_kernel.enumerations import (
    FolderKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import (
    PersonId,
)
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.waiting_keys import WaitingKeyNotices
from tests.support.desktop_shell import shell_in
from tests.support.founding import SHARED, FoundingWorld


@dataclass
class StampedFiles:
    """The record files that reached the shared folder, each with its file's later notary stamp.

    The list grows as the computers send, so the class is no frozen value (Robust Python, Ch. 9).

    Attributes:
        files: Each file's later stamp and its records, in the order the files reached the store.
    """

    files: list[tuple[dt.datetime, tuple[Record, ...]]] = field(default_factory=list)


class WorldExchange:
    """The exchange of one computer of the world, behind the protocol that ``synchronise`` runs.

    A run sends the records that wait in the computer's outbox as one file, which the notaries
    stamp at the instant of the computer's trusted clock. The run then lands, as counted, every
    file that the computer has not received yet, its own included, and catches the bus up, as
    the exchange does once a file passes the arrival check (D-370, D-1091). The fake stands in for
    the exchange through its protocol (C12 of D-1066); the scenarios of UC-10 run the real one,
    with its signatures and its checks.
    """

    def __init__(self, files: StampedFiles, computer: Callable[[], FoundingWorld]) -> None:
        """Make the exchange of one computer over the world's shared folder.

        Args:
            files: The files of the shared folder, which every computer of the world reads.
            computer: Gives the computer, which the world opens after its exchange.
        """
        self._files = files
        self._computer = computer
        self._received = 0
        # What the computer sent, since its records leave the outbox with their file.
        self.sent: list[Record] = []

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Send the computer's waiting records as one stamped file, then receive every new file.

        Args:
            member: The person who synchronises.
            trigger: What starts the exchange.
            scope: Whether it carries media too.
        """
        del member, trigger, scope  # The world's computers exchange records of one folder only.
        computer = self._computer()
        sent = computer.outbox.records_for(SHARED)
        if sent:
            self._files.files.append((computer.clock.now(), tuple(sent)))
            self.sent.extend(sent)
            computer.outbox.remove(sent)
        for stamp, carried in self._files.files[self._received :]:
            computer.arrivals.land(*(_counted_at(record, stamp) for record in carried))
        self._received = len(self._files.files)
        computer.bus.catch_up()

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Fail, since the world's shared folder holds no misplaced copy (UC-10 E16).

        Raises:
            AssertionError: Always.
        """
        del coordinator, misplaced_copy, found_in  # No copy is removed.
        message = "the UC-44 world keeps one folder, so no copy can be misplaced"
        raise AssertionError(message)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Fail, since the world packs no weekly bundle (UC-10 V4).

        Raises:
            AssertionError: Always.
        """
        del coordinator  # No bundle is packed.
        message = "the UC-44 world packs no weekly bundle; the scenarios of UC-10 V4 pack them"
        raise AssertionError(message)

    def packs_for(self, member: PersonId) -> bool:
        """Pack nothing, since the scenarios of UC-10 V4 pack the weeks with the real exchange.

        Returns:
            False.
        """
        del member  # No computer of the world packs.
        return False


def notices_of_waiting_keys(coordinator: FoundingWorld, person: PersonId) -> list[Notice]:
    """Tell a coordinator of the new keys that wait on her computer, and list her notices.

    The real exchange runs the same part after it received (UC-44 V4.1). The shell keeps its own
    file in the computer's data folder, beside the module's (D-1057).

    Args:
        coordinator: The coordinator's computer, which holds the files that wait.
        person: The coordinator.

    Returns:
        Her notices, as the shell's ``list_notices`` gives them.
    """
    with shell_in(coordinator.folder, clock=coordinator.clock) as shell:
        shell.readings.allowed.add(person)
        told = ShellStoreNotices(shell.own, coordinator.clock)
        WaitingKeyNotices(coordinator.own, clock=coordinator.clock, notices=told).tell(person)
        return list(shell.service.list_notices(person, None))


def _counted_at(record: Record, stamp: dt.datetime) -> Arrival:
    """Give the arrival of a record that counts, in a file with that later stamp (D-371)."""
    counted = record.model_copy(update={"verdict": Verdict.COUNTS})
    return Arrival(
        ArrivalKey(stamp, record.identifier), counted, fingerprint_of(encode_record(record))
    )
