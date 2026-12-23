"""The rules of the check of the cloud store: which files are altered, missing or never imported.

A coordinator's computer reads the files that lie in the cloud store's media folders and compares
them with the fingerprints that each import recorded (UC-10 E20, E24; D-584). Each rule is a pure
function over values, so a test checks it without a file or a store. The runner in
``pacha.media.store_check`` reads the rows, calls the store, and writes the outcome.
"""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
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

    @property
    def name_in_store(self) -> str:
        """The one name under which the upload, a restore and a download know the file (D-227)."""
        return str(self.medium.id) if self.store_path is None else self.store_path

    @property
    def recognised_names(self) -> frozenset[str]:
        """Every name under which the check takes a file for this medium's.

        The store should hold no file of an erased medium, whatever its name. A backup place
        names each file by its medium's identifier and holds an erased one until the next backup
        there, so a copy that someone brings from it returns under that name (UC-10 E20.1,
        D-956). The file of any other medium counts only at the one name where every computer
        looks for it.
        """
        if self.medium.file_state is FileState.ERASED:
            return frozenset({self.name_in_store, str(self.medium.id)})
        return frozenset({self.name_in_store})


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
       finding of the check, which deletes it (UC-10 E20.1, D-956). The file may lie at the
       path that its import recorded or under the medium's identifier. When a medium that is
       not erased has the same name, the file counts as that medium's, so the check never
       deletes it.
    2. A medium that was never in the store, or that left it on purpose, is not missing: only a
       medium in ``held`` is read (UC-10 E20.1). A card's medium enters ``held`` once the
       importing computer recorded it as lying in the store, and a brought photo once its record
       arrived, which follows its file (MA15). A file still on its way is no missing file.
    3. A medium whose expected file is absent from a listed folder is missing, and one whose file
       has another SHA-256 than the import recorded is altered (D-584). A folder that this
       computer did not list is not read.
    4. A file that lies at no medium's name is planted, wherever it lies (UC-10 E24).
    5. A medium that an earlier run marked and that has no problem now is cleared.

    The file of a medium that is not erased counts at one name alone: a card's file at the path
    that its import recorded, and a brought photo's under its identifier. The upload, a restore
    and a download use no other name (D-227; SC13 in docs/design/media.md), so a photo that
    someone moved is missing, as it is for every computer that wants to download it. Two files
    of one card folder and one name share a path, so each medium is compared with the file that
    lies there.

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
    stored = {(folder, found.name): found for folder, files in listed.items() for found in files}
    in_use = {
        item.name_in_store for item in checked if item.medium.file_state is not FileState.ERASED
    }
    findings: list[Finding] = []
    for item in checked:
        medium = item.medium
        if medium.file_state is FileState.ERASED:
            findings.extend(
                Finding(StoreProblem.ERASED_AGAIN, folder, name, medium.id)
                for folder in listed
                for name in item.recognised_names - in_use
                if (folder, name) in stored
            )
        elif medium.id in held and medium.file_state in IN_THE_STORE:
            problem = _problem_of(item, listed, stored)
            if problem is not None:
                findings.append(problem)
    known = {name for item in checked for name in item.recognised_names}
    findings.extend(
        Finding(StoreProblem.PLANTED, folder, name, None)
        for folder, name in stored
        if name not in known
    )
    marked = {finding.medium for finding in findings if finding.problem in MARKING}
    cleared = frozenset(item.medium.id for item in checked if item.marked) - marked
    return Judgement(tuple(sorted(findings)), cleared)


def _problem_of(
    item: Checked,
    listed: Mapping[FolderKind, Sequence[StoredFile]],
    stored: Mapping[tuple[FolderKind, str], StoredFile],
) -> Finding | None:
    """Give the first problem of a medium's files in the folders that were listed, if any.

    The parts are those of a restore, so the check expects each file where a restore would put
    it: a file without GPS in the shared folder, a photo with GPS as its original in the
    coordinators' folder and its members' copy in the shared folder, and a file marked «retener»
    in the coordinators' folder alone (UC-15 V5.4, D-956).
    """
    medium, name = item.medium, item.name_in_store
    for part in restore_parts(medium, with_password=True):
        if part.folder not in listed:
            continue
        found = stored.get((part.folder, name))
        if found is None:
            if (
                medium.file_state is FileState.RETAINED
                and (FolderKind.SHARED_FOLDER, name) in stored
            ):
                # A retained file in the shared folder awaits its move back to the coordinators'
                # folder, which no code does yet; it is misplaced, not missing (UC-10 E20.1).
                continue
            return Finding(StoreProblem.MISSING, part.folder, str(medium.id), medium.id)
        if found.sha256.lower() != str(part.fingerprint).lower():
            return Finding(StoreProblem.ALTERED, part.folder, name, medium.id)
    return None
