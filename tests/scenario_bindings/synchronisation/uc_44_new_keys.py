"""The check of the new computer keys on a coordinator's computer of UC-44, as its exchange runs it.

A founding world serves the operations and runs no exchange, so the step that brings a new key to
Celia's computer runs the check here. The storage of the scenario names the account that wrote
each file, as Google Drive does (UC-10 V6, D-954).
"""

from collections.abc import Iterable

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.exchange_store import (
    ExchangeOutcome,
    ExchangeStore,
    OwnWaitingRecords,
)
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.key_answers import KeyAnswers
from pacha.synchronisation.key_check import CheckedKeys, KeyCheck
from pacha.synchronisation.member_contacts import MemberContacts
from pacha.synchronisation.records import FOUNDING_RECORD, ROLE_GRANT
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.waiting_keys import RefusedKeyNotices
from tests.support.exchange_world import FakeStampChecker
from tests.support.founding import SHARED, FoundingWorld
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.mounted_store import MountedStore
from tests.support.named_writers import keep_folder_on
from tests.support.people import storage_of


class _AnswersOfTheOperations(KeyAnswers):
    """Answers each key through the operation that the scenario's step names."""

    def __init__(self, computer: FoundingWorld) -> None:
        """Answer over a computer's service.

        Args:
            computer: The computer whose check runs.
        """
        super().__init__(
            computer.own,
            signers=computer.secrets,
            outbox=computer.outbox,
            bus=computer.bus,
            clock=computer.clock,
        )
        self._service = computer.service

    def countersign(self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId) -> None:
        """Countersign a key through ``countersign_key_registration``."""
        self._service.countersign_key_registration(coordinator_computer, computer_key)

    def reject(
        self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId, reason: str
    ) -> None:
        """Refuse a key through ``reject_key_registration``."""
        self._service.reject_key_registration(coordinator_computer, computer_key, reason)


def land_on(computer: FoundingWorld, records: Iterable[Record], key: ComputerKeyId) -> None:
    """Keep records as arrived in a file of a coordinator's key, as an exchange brings them.

    The check trusts her own computer's key once the founding record arrived, and it reads a role
    only from a record that arrived (D-954, D-1003).
    """
    for record in records:
        if record.type in {FOUNDING_RECORD, ROLE_GRANT}:
            keep_arrived_in_file(computer.own, record, key)


def check_new_keys(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per part of the exchange that the check reads.
    computer: FoundingWorld,
    member: PersonId,
    key: ComputerKeyId,
    root: str,
    notices: StoreNotices,
    *,
    storage: StorageKind = StorageKind.GOOGLE_DRIVE,
) -> CheckedKeys:
    """Check the new keys that wait on a coordinator's computer, and tell her of each refusal.

    Args:
        computer: Her computer.
        member: The coordinator.
        key: The key of her computer, which signs the answers.
        root: The path of the organisation's folder in the storage.
        notices: The shell's notices.
        storage: The kind of storage that holds the folder.

    Returns:
        What the check did.
    """
    keep_folder_on(computer.own, storage)
    reached = MountedStore(computer.cloud, "")
    store = NamedFolderStore(reached, storage_of(computer), lambda: WholeFolder(root))
    checked = KeyCheck(
        own=computer.own,
        waiting=OwnWaitingRecords(ExchangeStore(computer.own), computer.outbox, [SHARED]),
        this_key=key,
        contacts=MemberContacts(computer.own, store, store),
        answers=_AnswersOfTheOperations(computer),
        clock=computer.clock,
        stamps=FakeStampChecker(),
    ).run(member, ExchangeOutcome.COMPLETED, silent=False)
    RefusedKeyNotices(
        computer.own, this_key=key, storage=store, clock=computer.clock, notices=notices
    ).tell(member, checked.refused)
    return checked
