"""The replies by which rclone reports a store that refuses this computer or has no room left.

rclone passes on the storage's own words, so one table holds them for each storage that PACHA
supports (D-263, D-812). The exchange tells the cases apart: a refused write leaves the answers in
the outbox, and a full store also tells every coordinator (UC-10 E3, D-591). A refused sign-in is
no silence, so a coordinator can still replace an expired client (UC-46 V3.3), and it ends nobody's
access (D-769). A reply that no row names stays a plain failure of the store. A new storage or a
new reply is one row (C13 of D-1066).
"""

from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
)


@dataclass(frozen=True, slots=True)
class StoreReply:
    """One reply that rclone passes on from a storage, and the case it reports.

    Attributes:
        storage: The storage that gives the reply.
        words: A part of the reply that only this case contains, matched without regard to case.
        error: The error that the reply becomes.
    """

    storage: StorageKind
    words: str
    error: type[CloudStoreError]


_DRIVE: Final = StorageKind.GOOGLE_DRIVE
_ONEDRIVE: Final = StorageKind.ONE_DRIVE
_NETWORK: Final = StorageKind.NETWORK_DRIVE
_FULL: Final = CloudStoreFullError
_REFUSED: Final = CloudStoreRefusedError
_TOKEN: Final = CloudStoreTokenRefusedError

STORE_REPLIES: Final = (
    # Google Drive names each case by a reason code at the end of its error.
    StoreReply(_DRIVE, "storageQuotaExceeded", _FULL),
    StoreReply(_DRIVE, "teamDriveFileLimitExceeded", _FULL),
    StoreReply(_DRIVE, "numChildrenInNonRootLimitExceeded", _FULL),
    StoreReply(_DRIVE, "insufficientFilePermissions", _REFUSED),
    StoreReply(_DRIVE, "teamDriveMembershipRequired", _REFUSED),
    # Drive gives this reason when the consent of the sign-in reaches too little, not her folders.
    StoreReply(_DRIVE, "insufficientPermissions", _TOKEN),
    # OneDrive answers through Microsoft Graph, whose error codes rclone keeps.
    StoreReply(_ONEDRIVE, "quotaLimitReached", _FULL),
    StoreReply(_ONEDRIVE, "insufficientStorage", _FULL),
    StoreReply(_ONEDRIVE, "accessDenied", _REFUSED),
    # The secret of an Azure client expires. rclone v1.76.0 passes on this code of OAuth 2.0 (RFC
    # 6749, 5.2) when it cannot renew a token, in the same words for a client of Google.
    StoreReply(_ONEDRIVE, "couldn't fetch token: invalid_client", _TOKEN),
    # A network drive answers with the system's own words, on Linux, macOS and Windows.
    StoreReply(_NETWORK, "no space left on device", _FULL),
    StoreReply(_NETWORK, "disk quota exceeded", _FULL),
    StoreReply(_NETWORK, "not enough space on the disk", _FULL),
    StoreReply(_NETWORK, "the disk is full", _FULL),
    StoreReply(_NETWORK, "permission denied", _REFUSED),
    StoreReply(_NETWORK, "read-only file system", _REFUSED),
    StoreReply(_NETWORK, "access is denied", _REFUSED),
)
"""Each reply of a refused write, a full store or a refused sign-in, the full ones first, since a
full store may also answer with words of refusal."""


def error_of(reply: str) -> type[CloudStoreError]:
    """Give the error that an rclone failure stands for.

    Args:
        reply: rclone's «error» text.

    Returns:
        The error of the first row whose words occur in the reply, and CloudStoreError when no
        row's words do.
    """
    lowered = reply.lower()
    for row in STORE_REPLIES:
        if row.words.lower() in lowered:
            return row.error
    return CloudStoreError
