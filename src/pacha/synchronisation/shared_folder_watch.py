"""Whether the storage still gives this computer the organisation's shared folder (D-769, D-929).

A coordinator who sets a person inactive, or removes her last role, withdraws the shared folder
at once, so her computer may never read the record of the act. The storage's refusal of the folder
then tells her PACHA that she lost her access (UC-36 main-update.2). Each exchange reads the
storage's answer before anything else, and this module's file keeps the refusal for the rule of lost
access, ``ComputerView.has_lost_access`` (D-1057).

The question and its keeping are apart. ``ask_for_folder`` asks the storage and touches no file of
PACHA, so any thread may wait for it: a silent storage takes minutes to fail, and the core's one
thread serves the window meanwhile. ``SharedFolderWatch`` keeps the answer on the core's thread,
which alone writes the module's file.

The storage gives one of the following answers:

- **It lists the folder** (``FolderListed``). She holds it, so a kept refusal goes.
- **It denies her the reading** (``FolderRefused``). That alone is the refusal.
- **It answers without a word on her access** (``NoWordOnAccess``): it finds no such folder, is
  full or refuses the sign-in itself. What an earlier exchange kept stays. A member may have
  deleted or renamed the folder, and each computer that holds its files then uploads them again
  (UC-10 E14, UC-15 V5.4, D-267).
- **It does not answer** (``NoAnswer``). What an earlier exchange kept stays too, and the exchange
  ends there, since nothing can leave or arrive (UC-10 E1).

A web storage may hide a withdrawn folder and not deny it. The folder then reads as missing, and her
access stays, because a deleted folder gives the same answer. The exchange makes no new folder in
its place: the path of a shared folder starts with the storage's identifier, which the storage no
longer finds.
"""

from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    OrganisationFolderStore,
)
from pacha.synchronisation.store_silence import is_silence

_IS_KEPT: Final = "SELECT 1 FROM folder_refusal"
# The first refusal keeps its time, so a later one of the same loss writes nothing.
_KEEP: Final = "INSERT OR IGNORE INTO folder_refusal (id, refused_at) VALUES (1, ?)"
_CLEAR: Final = "DELETE FROM folder_refusal"


@dataclass(frozen=True, slots=True)
class WatchedFolder:
    """The shared folder that a question asks for.

    Every organisation names its shared folder alike (D-581), so the name alone would take the
    answer about one organisation's folder for an answer about another's.

    Attributes:
        name: The folder's name in «PACHA · name», by which the exchange calls the store.
        path: Where this computer reaches the folder, from the store's root; None for a store
            whose names are its paths.
    """

    name: str
    path: str | None


@dataclass(frozen=True, slots=True)
class FolderListed:
    """The storage listed the folder, so this computer's person holds it."""


@dataclass(frozen=True, slots=True)
class FolderRefused:
    """The storage denied the folder, so this computer's person lost it.

    Attributes:
        reason: Why, for the exchange's log.
    """

    reason: str


@dataclass(frozen=True, slots=True)
class NoWordOnAccess:
    """The storage answered, and the answer tells nothing about the person's access."""


@dataclass(frozen=True, slots=True)
class NoAnswer:
    """The storage did not answer, or not in the time that PACHA waits.

    Attributes:
        reason: What PACHA met in its place, for the exchange's log.
    """

    reason: str


type FolderReply = FolderListed | FolderRefused | NoWordOnAccess | NoAnswer
"""What the storage said when PACHA asked for the shared folder."""


@dataclass(frozen=True, slots=True)
class FolderAnswer:
    """What the storage said about one folder, from the question to the exchange that reads it.

    Attributes:
        folder: The folder that the question asked for.
        reply: What the storage said.
    """

    folder: WatchedFolder
    reply: FolderReply


def watched_folder(
    folders: FolderPlan, kept: OrganisationFolderStore | None
) -> WatchedFolder | None:
    """Name the shared folder of this computer's organisation, on the core's thread.

    Args:
        folders: The folders that this computer reads, the shared folder first.
        kept: The kept paths of the organisation's folders; None for a store without them.

    Returns:
        The folder, or None on a computer of no organisation.
    """
    shared = next(iter(folders.readable()), None)
    if shared is None:
        return None
    paths = None if kept is None else kept.last()
    return WatchedFolder(shared.folder, None if paths is None else paths.path_of(shared.folder))


def ask_for_folder(cloud: CloudStore, folder: WatchedFolder) -> FolderAnswer:
    """Ask the storage for the shared folder, which any thread may do.

    Args:
        cloud: The cloud store's files.
        folder: The folder.

    Returns:
        What the storage said; a failure of the storage is an answer too, and never an error.
    """
    try:
        cloud.list_folders(folder.name)
    except CloudStoreError as error:
        return FolderAnswer(folder, _reply_of(error))
    return FolderAnswer(folder, FolderListed())


def _reply_of(error: CloudStoreError) -> FolderReply:
    if is_silence(error):
        return NoAnswer(str(error))
    # A full store is a refusal of writes, which says nothing about her access (UC-10 E3).
    if isinstance(error, CloudStoreRefusedError) and not isinstance(error, CloudStoreFullError):
        return FolderRefused(f"the storage refuses this computer the shared folder: {error}")
    return NoWordOnAccess()


class SharedFolderWatch:
    """Reads the storage's answer about the shared folder, and keeps or clears its refusal."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The watch joins the file, the store and the answer once.
        self,
        own: OwnFile,
        *,
        cloud: CloudStore,
        folders: FolderPlan,
        clock: TrustedClock,
        kept: OrganisationFolderStore | None = None,
        handed: FolderAnswer | None = None,
    ) -> None:
        """Watch the first folder that this computer reads, which is the shared folder.

        Args:
            own: The module's own file, which keeps the refusal.
            cloud: The cloud store's files.
            folders: The folders that this computer reads.
            clock: The trusted clock, which dates the refusal (D-371).
            kept: The kept paths of the organisation's folders; None for a store without them.
            handed: The answer that a thread apart waited for before this exchange; None lets
                the watch ask the storage itself.
        """
        self._own = own
        self._cloud = cloud
        self._folders = folders
        self._clock = clock
        self._kept = kept
        self._handed = handed

    def read_answer(self) -> FolderReply:
        """Take the storage's answer, and keep its refusal or clear a kept one.

        The watch asks the storage itself when nobody handed it an answer, or when the answer
        speaks of another folder than the one that this computer reads now: her access to one
        organisation's folder says nothing of her access to another's (D-769).

        Returns:
            What the storage said; ``NoWordOnAccess`` on a computer of no organisation.
        """
        folder = watched_folder(self._folders, self._kept)
        if folder is None:
            return NoWordOnAccess()
        answer = self._handed
        if answer is None or answer.folder != folder:
            answer = ask_for_folder(self._cloud, folder)
        self._keep(answer.reply)
        return answer.reply

    def _keep(self, reply: FolderReply) -> None:
        if isinstance(reply, FolderRefused):
            with self._own.transaction() as connection:
                connection.execute(_KEEP, (to_column(self._clock.now()),))
        # Almost every exchange finds the folder and no kept refusal, so it writes nothing.
        elif (
            isinstance(reply, FolderListed)
            and self._own.connection.execute(_IS_KEPT).fetchone() is not None
        ):
            with self._own.transaction() as connection:
                connection.execute(_CLEAR)
