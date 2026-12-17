"""The rules of the check of the cloud store: which files are altered, missing or never imported.

A coordinator's computer reads the files that lie in the cloud store's media folders and compares
them with the fingerprints that each import recorded (UC-10 E20, E24; D-584). Each rule is a pure
function over values, so a test checks it without a file or a store. The runner in
``pacha.media.store_check`` reads the rows, calls the store, and writes the outcome.
"""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from pacha.media.restores import restore_parts
from pacha.media.store_ports import StoredFile
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.values import Fingerprint


class StoreProblem(StrEnum):
    """What the check of the cloud store found; the values are the ones that the file keeps."""

    ALTERED = "Altered"
    MISSING = "Missing"
    PLANTED = "Planted"
    ERASED_AGAIN = "ErasedAgain"


MARKING: Final = frozenset({StoreProblem.ALTERED, StoreProblem.MISSING})
"""The problems that mark a medium unverified, so that it enters no batch (UC-10 E20.2)."""

IN_THE_STORE: Final = frozenset(
    {FileState.AVAILABLE, FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED}
)
"""The states of a medium whose file the import sent to the store and which has not left it.

An unverified or unreadable medium never went up, since only a verified copy goes (D-584), a lost
one has no copy left (D-302), and an erased one left the store on purpose (D-956), so the check
expects none of them there.
"""


@dataclass(frozen=True, slots=True)
class StoreMedium:
    """The columns of one medium that the check reads, whether a card or an expert brought it.

    Attributes:
        id: The medium.
        fingerprint: The SHA-256 that the import recorded for the original (D-584).
        file_state: The medium's state.
        carries_gps: Whether the original carries GPS, so its members' copy lies in the shared
            folder and its original in the coordinators' folder (D-861).
        shared_copy_fingerprint: The SHA-256 of the members' copy without GPS of a photo with
            GPS; None when the medium has no such copy (D-881).
    """

    id: MediaId
    fingerprint: Fingerprint
    file_state: FileState
    carries_gps: bool
    shared_copy_fingerprint: Fingerprint | None


@dataclass(frozen=True, slots=True)
class Checked:
    """One medium that the check reads, as the records left it.

    Attributes:
        medium: The medium's columns that the rules need; its state is the one that the records
            gave, never the check's own mark.
        marked: Whether an earlier run of the check marked the medium unverified.
        store_path: The path of the medium's copy under the media folder of each cloud folder,
            as the upload of D-227 writes it; None for a brought photo, which the store keeps at
            the name of its identifier.
    """

    medium: StoreMedium
    marked: bool
    store_path: str | None = None


@dataclass(frozen=True, slots=True, order=True)
class Finding:
    """One thing that the check found in the cloud store.

    Attributes:
        problem: What it found.
        folder: The folder that holds the file, or that should hold it.
        name: The file's name in the store; the medium's identifier for a missing file.
        medium: The medium it concerns; None for a file that no import names.
    """

    problem: StoreProblem
    folder: FolderKind
    name: str
    medium: MediaId | None


@dataclass(frozen=True, slots=True)
class Judgement:
    """What the check decides from one listing of the store.

    Attributes:
        findings: Every problem in the store now, in the order of their folders and names.
        cleared: The media that an earlier run marked and whose files match again, so each is
            verified again by itself (UC-10 E20.2).
    """

    findings: tuple[Finding, ...]
    cleared: frozenset[MediaId]

    @property
    def marked(self) -> frozenset[MediaId]:
        """The media that the findings mark unverified."""
        return frozenset(
            finding.medium
            for finding in self.findings
            if finding.problem in MARKING and finding.medium is not None
        )


def judge(
    checked: Sequence[Checked],
    listed: Mapping[FolderKind, Sequence[StoredFile]],
    held: AbstractSet[MediaId],
) -> Judgement:
    """Compare the media of the import records with the files that the store lists.

    The following rules apply, in this order:

    1. A medium marked «borrado» whose file lies in a listed folder came back, so the file is a
       finding of the check, which deletes it (UC-10 E20.1, D-956).
    2. A medium that was never in the store, or that left it on purpose, is not missing: only a
       medium in ``held`` is read (UC-10 E20.1). A card's medium enters ``held`` once the
       importing computer recorded it as lying in the store, and a brought photo once its record
       arrived, which follows its file (MA15). A file still on its way is no missing file.
    3. A medium whose expected file is absent from a listed folder is missing, and one whose file
       has another SHA-256 than the import recorded is altered (D-584). A folder that this
       computer did not list is not read.
    4. A file that names no medium of the records, whether a card's medium or a brought photo,
       is planted, wherever it lies and whatever its name (UC-10 E24).
    5. A medium that an earlier run marked and that has no problem now is cleared.

    A file names its medium by its own name, as a restore writes it, or by the path that the
    upload gave it (SC13 in docs/design/media.md). When both lie in one folder, the file at the
    medium's own name counts, since a restore writes it after the upload wrote the other.

    Args:
        checked: Every medium that Media holds, a card's or a brought photo, as its records left
            it.
        listed: The files of each folder that this computer reached.
        held: The media whose files the store must hold: the card media that a CardUpload
            covers and the reference photos that experts brought. The caller reads them before
            it lists the store, so a medium that a record covers meanwhile waits for the next
            run, since the listing never saw its file (UC-10 E20.1).

    Returns:
        The findings and the media to verify again.
    """
    paths = {item.store_path: item.medium.id for item in checked if item.store_path is not None}
    listed = {
        folder: [replace(found, medium=found.medium or paths.get(found.name)) for found in files]
        for folder, files in listed.items()
    }
    in_folder: dict[tuple[FolderKind, MediaId], StoredFile] = {
        (folder, found.medium): found
        for folder, files in listed.items()
        # The file at the medium's own name comes last, so it replaces the one at its path.
        for found in sorted(files, key=lambda stored: stored.name == str(stored.medium))
        if found.medium is not None
    }
    findings: list[Finding] = []
    for item in checked:
        medium = item.medium
        if medium.file_state is FileState.ERASED:
            findings.extend(
                Finding(
                    StoreProblem.ERASED_AGAIN, folder, in_folder[folder, medium.id].name, medium.id
                )
                for folder in listed
                if (folder, medium.id) in in_folder
            )
        elif medium.id in held and medium.file_state in IN_THE_STORE:
            problem = _problem_of(medium, listed, in_folder)
            if problem is not None:
                findings.append(problem)
    known = {item.medium.id for item in checked}
    findings.extend(
        Finding(StoreProblem.PLANTED, folder, found.name, None)
        for folder, files in listed.items()
        for found in files
        if found.medium is None or found.medium not in known
    )
    marked = {finding.medium for finding in findings if finding.problem in MARKING}
    cleared = frozenset(item.medium.id for item in checked if item.marked) - marked
    return Judgement(tuple(sorted(findings)), cleared)


def _problem_of(
    medium: StoreMedium,
    listed: Mapping[FolderKind, Sequence[StoredFile]],
    in_folder: Mapping[tuple[FolderKind, MediaId], StoredFile],
) -> Finding | None:
    """Give the first problem of a medium's files in the folders that were listed, if any.

    The parts are those of a restore, so the check expects each file where a restore would put
    it: a file without GPS in the shared folder, a photo with GPS as its original in the
    coordinators' folder and its members' copy in the shared folder, and a file marked «retener»
    in the coordinators' folder alone (UC-15 V5.4, D-956).
    """
    for part in restore_parts(medium, with_password=True):
        if part.folder not in listed:
            continue
        found = in_folder.get((part.folder, medium.id))
        if found is None:
            if (
                medium.file_state is FileState.RETAINED
                and (FolderKind.SHARED_FOLDER, medium.id) in in_folder
            ):
                # A retained file in the shared folder awaits its move back to the coordinators'
                # folder, which no code does yet; it is misplaced, not missing (UC-10 E20.1).
                continue
            return Finding(StoreProblem.MISSING, part.folder, str(medium.id), medium.id)
        if found.sha256.lower() != str(part.fingerprint).lower():
            return Finding(StoreProblem.ALTERED, part.folder, found.name, medium.id)
    return None
