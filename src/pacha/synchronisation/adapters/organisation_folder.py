"""Where the organisation's folder lies in the store, kept in the module's own file (D-1057).

The storage adapter keeps the folder «PACHA · name» once a person file reaches it, and the core
hands the kept path back at every start, so a person keeps her session after a restart without
a new sign-in (D-361). A founding writes those files, and so does a sign-up, which first hands the
adapter the folder shared with the person (UC-44 main.2). The planner's ruling of 20 November 2026
under D-1114 puts the place in Synchronisation and membership's own file.
"""

import sqlite3

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation.ports import OrganisationFolderStore


class KeptOrganisationFolder(OrganisationFolderStore):
    """Keeps the organisation's folder and its storage in the one-row table ``organisation_folder``.

    No record gives the row, so the subscriber's replay never clears it. An update that rebuilds
    the module's file does clear it (S2 of D-1061), and no operation lets a person pick the
    folder again yet. After such an update, ``KeptFolderRule`` refuses every new record with
    ``OrganisationFolderUnknownError`` and ``KeptFolders`` exchanges nothing. The design page
    lists the rebuild among the planner's open points.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the path in Synchronisation and membership's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def keep(self, root: str, storage: StorageKind, founder_key: bytes | None = None) -> None:
        """Replace the kept path and storage with those of the folder this computer wrote into.

        Args:
            root: The path of «PACHA · name» from the store's root.
            storage: The storage that holds the folder, which ``ClientRows.folder_storage``
                reads for ``get_storage_client``.
            founder_key: The public part of the founder's first key on a computer that joined,
                which ``JoinedFounderKey`` reads; None after a founding.
        """
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO organisation_folder (id, root, storage, founder_key)"
                " VALUES (1, ?, ?, ?)",
                (root, to_column(storage), None if founder_key is None else founder_key.hex()),
            )

    def forget(self) -> None:
        """Remove the kept row, so no later start hands on a folder that a founding removed."""
        with self._own.transaction() as connection:
            connection.execute("DELETE FROM organisation_folder")

    def last(self) -> str | None:
        """Give the kept path.

        Returns:
            The path of «PACHA · name» from the store's root, or None before this computer
            founded or joined an organisation.
        """
        return _kept_root(self._own.connection)


def kept_folder_in(owner: OwnerFile) -> str | None:
    """Give the kept path through a read-only connection of its own, which any thread may open.

    ``NamedFolderStore`` asks for the path at each call of the store, also from the thread that
    uploads the media, and the copy of a new version's installer runs on a thread of its own. A
    connection of the module's own file serves only the core's thread (D-1057).

    Args:
        owner: Synchronisation and membership's own file.

    Returns:
        The path of «PACHA · name» from the store's root, or None before this computer founded
        or joined an organisation.
    """
    with owner.reading() as connection:
        return _kept_root(connection)


def _kept_root(connection: sqlite3.Connection) -> str | None:
    row = connection.execute("SELECT root FROM organisation_folder WHERE id = 1").fetchone()
    return None if row is None else str(row[0])
