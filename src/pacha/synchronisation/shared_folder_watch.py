"""Whether the storage still gives this computer the organisation's shared folder (D-769, D-929).

A coordinator who sets a person inactive, or removes her last role, withdraws the shared folder
at once, so her computer may never read the record of the act. The storage's refusal of the folder
then tells her PACHA that she lost her access (UC-36 main-update.2). Each exchange asks for the
folder before anything else, and this module's file keeps the refusal for the rule of lost access,
``ComputerView.has_lost_access`` (D-1057).

The storage gives one of the following answers:

- **It lists the folder.** She holds it, so a kept refusal goes.
- **It denies her the reading.** That alone is the refusal (``CloudStoreRefusedError``).
- **It finds no such folder, is full, does not answer or fails in another way.** The answer says
  nothing about her access, so what an earlier exchange kept stays. A member may have deleted or
  renamed the folder, and each computer that holds its files then uploads them again (UC-10 E14,
  UC-15 V5.4, D-267).

A web storage may hide a withdrawn folder and not deny it. The folder then reads as missing, and her
access stays, because a deleted folder gives the same answer. The exchange makes no new folder in
its place: the path of a shared folder starts with the storage's identifier, which the storage no
longer finds.
"""

from typing import Final

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
)

_IS_KEPT: Final = "SELECT 1 FROM folder_refusal"
# The first refusal keeps its time, so a later one of the same loss writes nothing.
_KEEP: Final = "INSERT OR IGNORE INTO folder_refusal (id, refused_at) VALUES (1, ?)"
_CLEAR: Final = "DELETE FROM folder_refusal"


class SharedFolderWatch:
    """Asks the storage for the shared folder, and keeps or clears its refusal."""

    def __init__(
        self, own: OwnFile, *, cloud: CloudStore, folders: FolderPlan, clock: TrustedClock
    ) -> None:
        """Watch the first folder that this computer reads, which is the shared folder.

        Args:
            own: The module's own file, which keeps the refusal.
            cloud: The cloud store's files.
            folders: The folders that this computer reads.
            clock: The trusted clock, which dates the refusal (D-371).
        """
        self._own = own
        self._cloud = cloud
        self._folders = folders
        self._clock = clock

    def note_refusal(self) -> str | None:
        """Ask the storage for the shared folder, and keep its refusal or clear a kept one.

        Returns:
            Why the storage refuses the folder, for the exchange's log; None when it gives any
            other answer, or on a computer of no organisation.
        """
        shared = next(iter(self._folders.readable()), None)
        if shared is None:
            return None
        try:
            self._cloud.list_folders(shared.folder)
        except CloudStoreFullError:
            # A full store is a refusal of writes, which says nothing about her access (UC-10 E3).
            return None
        except CloudStoreRefusedError as error:
            with self._own.transaction() as connection:
                connection.execute(_KEEP, (to_column(self._clock.now()),))
            return f"the storage refuses this computer the shared folder: {error}"
        except CloudStoreError:
            return None
        # Almost every exchange finds the folder and no kept refusal, so it writes nothing.
        if self._own.connection.execute(_IS_KEPT).fetchone() is not None:
            with self._own.transaction() as connection:
                connection.execute(_CLEAR)
        return None
