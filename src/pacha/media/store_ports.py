"""The ports of the work that reaches the cloud store: its check, the downloads and the uploads.

The check compares the files that lie in the cloud store's media folders with the fingerprints
that each import recorded (UC-10 E20, E24; D-584). It reads the store through ``StoreListing``
and asks ``MediaInStore`` which media the importing computer recorded as lying there, because a
computer looks for a missing or altered file only once that record exists (UC-10 E20.1). It tells
the coordinator of its computer through ``FindingNotices``, which the Desktop shell serves. A
download or an upload that runs apart asks ``CloudReach`` for the store that its thread may use.
All four are protocols, so a test plugs in a fake (C12 of D-1066).
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from pacha.media.ports import CloudStore
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind
from pacha.shared_kernel.identifiers import MediaId, PersonId


class CloudReach(Protocol):
    """Fixes what a thread apart needs to reach the cloud store, which only the core's thread reads.

    The folders that this computer reaches lie in Synchronisation's file and the paths of a
    card's files in Media's, and only the core's thread may use either (D-1057). A download or an
    upload that runs apart therefore asks for its store first, on that thread (D-1059).
    """

    def cloud_for(self, media: Collection[MediaId]) -> CloudStore:
        """Fix the folders that this computer reaches now, and give the store over them.

        Steps that call it: AssignmentMedia.start and LocalCopy.start.

        Args:
            media: The media that the caller fetches or sends; the store knows the path of no
                other.

        Returns:
            The cloud store, which reads no module's file and so serves any thread.

        Raises:
            ConnectionError: Before a sign-in, when no store answers.
        """


@dataclass(frozen=True, slots=True)
class StoredFile:
    """One file that lies in a folder of the cloud store's media, as the store reports it.

    Attributes:
        name: The file's name from the media folder, which the store gives and which the check
            shows to the coordinators for a file that no import names.
        sha256: The file's SHA-256 in lower-case hexadecimal (D-584).
    """

    name: str
    sha256: str


class StoreListing(Protocol):
    """Lists and removes the media files of the cloud store (UC-10 E20, E24).

    Design source: C12 of D-1066 (a protocol for every outside service).
    """

    def listing(self, folder: FolderKind) -> list[StoredFile]:
        """List every file under the media folder of one folder of the cloud store.

        Steps that call it: StoreCheck.run.

        Args:
            folder: The shared folder, or the coordinators' folder where this computer reaches it.

        Returns:
            Each file with its SHA-256, in the order of their names.

        Raises:
            PermissionError: When this computer does not reach the folder (D-354).
            ConnectionError: When the cloud store does not answer, so the check changes nothing.
        """

    def sha256_of(self, folder: FolderKind, name: str) -> str | None:
        """Give the SHA-256 of one file under the media folder of a folder of the cloud store.

        A listing gives the same for every file at once, and one of 390,000 files takes minutes
        (QA-6). A deletion asks for the one file that another medium's may have replaced.

        Steps that call it: StoreDeletion.delete.

        Args:
            folder: The folder that holds the file.
            name: The file's name, as ``listing`` gives it.

        Returns:
            The SHA-256 in lower-case hexadecimal, or None when no file lies there.

        Raises:
            PermissionError: When this computer does not reach the folder (D-354).
            ConnectionError: When the cloud store does not answer or refuses.
        """

    def delete_file(self, folder: FolderKind, name: str) -> None:
        """Delete one file under the media folder of a folder of the cloud store.

        Steps that call it: StoreCheck.run, for a file marked «borrado» that came back, and
        ErasedFiles.start, for the files of an erasure that this computer signed (D-956).

        Args:
            folder: The folder that holds the file.
            name: The file's name, as ``listing`` gave it.

        Raises:
            PermissionError: When this computer does not reach the folder (D-354).
            ConnectionError: When the cloud store does not answer or refuses, so the file stays.
        """

    def reachable(self) -> bool:
        """Tell whether the cloud store lists its shared folder now, and change nothing.

        Steps that call it: StoreDeletion, to tell a store that refuses one file from a silent
        one.

        Returns:
            True when the store answers.

        Raises:
            Exception: The error of the control behind the store, when that control is silent too.
        """


class MediaInStore(Protocol):
    """Tells which media the computer that imported them recorded as lying in the cloud store.

    The record is the importing computer's statement that the media it imported of a card
    reached the store with their fingerprints (UC-10 V3, step 2). No contract names it, so the
    planner fixed the record ``CardUpload`` (D-1114). Each computer derives from it, in arrival
    order, which media the store must hold, and a medium that its computer imports later waits
    for the record that follows its own upload. ``CoveredMedia`` serves the port in the running
    core, for the check and for ``AssignmentMedia``.

    Design source: C12 of D-1066 (a protocol for every outside service).
    """

    def recorded(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Name the media among the given ones whose upload the importing computer recorded.

        Steps that call it: StoreCheck.run, and AssignmentMedia when a download finds a problem.

        Args:
            media: The media whose files the check or the download may look for.

        Returns:
            The media with that record.
        """


class FindingNotices(Protocol):
    """Lists a notice about what the check found for this computer's coordinator in the shell.

    A finding is no act, so no record carries it (D-1056), and the Desktop shell keeps its notices
    in its own file (D-1059): the check hands each notice over and never writes that file. The
    shell's adapter ``ShellStoreNotices`` serves the port, as it serves the store's room and the
    record files that fail the arrival check (UC-10 E20.1, E24.1).

    Design source: C12 of D-1066 (a protocol for every outside service).
    """

    def tell(self, person: PersonId, kind: NoticeKind, text: str, occasion: str) -> None:
        """List a notice once for each occasion of its kind.

        Steps that call it: StoreCheck.run and StoreCheck.start, after the run keeps its findings.

        Args:
            person: The coordinator whose computer ran the check.
            kind: MediumMissingOrAltered for a medium that is missing or altered, UnimportedFile
                for a file that no import names, CopyRemoved for a file of a medium marked
                «borrado» that the check deleted.
            text: What the notice names, as the JSON of ``FindingNotice.text``.
            occasion: Names the episode of the finding, so a second run that finds the same
                problem lists nothing new.
        """
