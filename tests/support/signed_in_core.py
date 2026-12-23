"""The parts of a composed core over a network drive, as ``running_parts`` gives them.

A test that joins the core to a real rclone over a folder needs the store of the sign-in, the
folders that the computer exchanges and a fixed key, and no notary, since no exchange runs.
"""

import dataclasses

from pacha.local_api.core import NO_STORE_SIGNED_IN, KernelPorts, PartsOf, SignedInParts
from pacha.local_api.key_in_force import FixedKey, KeyInForce
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.network_drives import SystemNetworkDrives
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import START, FakeClock


def parts_over_a_drive(
    control: RcloneControl | None, shared: SharedFolder, keys: KeyInForce | None = None
) -> PartsOf:
    """Give a core's parts over the drives that ``PACHA_NETWORK_DRIVES`` names.

    Args:
        control: The control of rclone, or None for a computer that reaches no store.
        shared: The organisation's shared folder on the drive.
        keys: This computer's key as the core reads it; the tests' fixed key when None.

    Returns:
        The parts, for ``Core.compose``.
    """

    def parts_of(_own: object) -> SignedInParts:
        history = NoRecordFileRead()
        ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(START), KEY)
        cloud = SignedInStore(control, SystemNetworkDrives())
        exchange = dataclasses.replace(
            NO_STORE_SIGNED_IN, cloud=cloud, folders=FolderList((shared,))
        )
        storage = RcloneStorageProvider(cloud, (), drives=SYNCHRONISATION_ADAPTERS.network_drives())
        secrets = SYNCHRONISATION_ADAPTERS.secret_store()
        names = None if control is None else cloud
        key = FixedKey(KEY) if keys is None else keys
        return SignedInParts(ports, exchange, key, storage, secrets, rclone=names)

    return parts_of
