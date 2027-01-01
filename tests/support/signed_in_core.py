"""The parts of a composed core over a network drive, as ``running_parts`` gives them.

A test that joins the core to a real rclone over a folder needs the store of the sign-in, the
folders that the computer exchanges and a fixed key, and no notary, since no exchange runs.
"""

import dataclasses

from pacha.local_api.core import NO_STORE_SIGNED_IN, KernelPorts, PartsOf, SignedInParts
from pacha.local_api.key_in_force import FixedKey, KeyInForce
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS, FolderList
from pacha.synchronisation.ports import SecretStoreError
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import START, FakeClock
from tests.support.mounted_store import over_drives


class SilentKeys:
    """A secure store that refuses every reading of the key."""

    def key(self) -> ComputerKeyId | None:
        """Refuse, as a locked keyring does.

        Raises:
            SecretStoreError: Always.
        """
        message = "the test's secure store does not answer"
        raise SecretStoreError(message)


def parts_over_a_drive(
    control: RcloneControl | None,
    root: str,
    keys: KeyInForce | None = None,
    arrived: ArrivedRecords | None = None,
    *,
    coordinators_folder: bool = False,
) -> PartsOf:
    """Give a core's parts over the drives that ``PACHA_NETWORK_DRIVES`` names.

    Args:
        control: The control of rclone, or None for a computer that reaches no store.
        root: The path of «PACHA · name» on the drive.
        keys: This computer's key as the core reads it; the tests' fixed key when None.
        arrived: The records that arrived on this computer; none when None.
        coordinators_folder: Whether the computer reaches the coordinators' folder too, as a
            coordinator's does (D-354).

    Returns:
        The parts, for ``Core.compose``.
    """

    def parts_of(_own: object) -> SignedInParts:
        nothing = NoRecordFileRead()
        history = nothing if arrived is None else arrived
        ports = KernelPorts(history, nothing, OneFolder(SHARED_FOLDER), FakeClock(START), KEY)
        cloud = over_drives(control, root)
        reached = [ORGANISATION_FOLDERS[FolderKind.SHARED_FOLDER]]
        if coordinators_folder:
            reached.append(ORGANISATION_FOLDERS[FolderKind.COORDINATORS_FOLDER])
        exchange = dataclasses.replace(
            NO_STORE_SIGNED_IN, cloud=cloud, folders=FolderList(tuple(reached))
        )
        storage = RcloneStorageProvider(cloud, (), drives=SYNCHRONISATION_ADAPTERS.network_drives())
        secrets = SYNCHRONISATION_ADAPTERS.secret_store()
        names = None if control is None else cloud
        key = FixedKey(KEY) if keys is None else keys
        return SignedInParts(ports, exchange, key, storage, secrets, rclone=names)

    return parts_of
