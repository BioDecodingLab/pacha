"""The deletion of files from the cloud store, past each file that the store refuses.

The removal of erased files, the move of retained files and the check of the store delete files
one call at a time (UC-10 V7.2, E20.1). A provider may refuse one file, such as a locked one,
and every file behind that one must still leave, since a photo with GPS holds the exact position
(D-861, D-956).
"""

import logging
from collections.abc import Callable
from typing import Final

from pacha.media.store_ports import StoreListing
from pacha.shared_kernel.enumerations import FolderKind

_LOG: Final = logging.getLogger(__name__)


class StoreDeletion:
    """Deletes files of the cloud store in one run, and asks a silent store for no further file.

    A provider that refuses one file raises the error of a store that does not answer. The store
    is therefore asked after each failure, and once it is silent the run tries no other file,
    since each would wait for it in vain.
    """

    def __init__(self, listing: StoreListing) -> None:
        """Begin a run, which takes the store for one that answers until a file fails.

        Args:
            listing: The store that holds the files.
        """
        self._listing = listing
        self._answers = True

    def delete(
        self, folder: FolderKind, name: str, only_if: Callable[[str], bool] | None = None
    ) -> bool:
        """Delete one file, unless the store fell silent earlier in the run.

        Args:
            folder: The folder that holds the file.
            name: The file's name there.
            only_if: Tells by the SHA-256 of the file that lies there now whether it must go,
                where another medium's file may lie at the same name; None when any file must go.

        Returns:
            True when no file that must go is left at the name; False when one stays.
        """
        if not self._answers:
            return False
        try:
            if only_if is not None:
                sha256 = self._listing.sha256_of(folder, name)
                if sha256 is None or not only_if(sha256):
                    return True
            self._listing.delete_file(folder, name)
        except (ConnectionError, PermissionError) as error:
            # The name of the error tells the cause, and a file's name could name a person (QA-0).
            _LOG.warning("a file that had to leave stays in the store: %s", type(error).__name__)
            self._answers = self._is_answering()
            return False
        return True

    def _is_answering(self) -> bool:
        try:
            return self._listing.reachable()
        # The control behind the store raises Synchronisation's errors, which Media may not import
        # (C14 of D-1066), and each of them means that nothing answers.
        # pylint: disable-next=broad-exception-caught  # Each error means a silent store.
        except Exception:  # noqa: BLE001  # Each error means a silent store.
            return False
