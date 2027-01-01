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

type StoreFile = tuple[FolderKind, str]
"""One file of the cloud store: the folder that holds it, and its name there."""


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

    @property
    def fingerprints(self) -> frozenset[Fingerprint]:
        """The SHA-256 of each file of the medium: its original, and its members' copy if any."""
        members = self.shared_copy_fingerprint
        return frozenset({self.fingerprint} if members is None else {self.fingerprint, members})


@dataclass(frozen=True, slots=True)
class PathClaims:
    """Which SHA-256 tell whose file lies at the path of an erased medium.

    Two computers may import different files of one card folder and one name before either receives
    the other's records. Both media then record one path, and the last upload or download there
    decided whose bytes the file holds (SC22 in docs/design/media.md).

    Attributes:
        erased: The SHA-256 of the erased medium's files.
        in_use: The SHA-256 of the files of each medium in use that may have one at the same
            path; empty when none may.
    """

    erased: frozenset[Fingerprint]
    in_use: frozenset[Fingerprint]

    @property
    def is_shared(self) -> bool:
        """Whether only the SHA-256 of the file there tells whose it is."""
        return bool(self.in_use)

    def is_of_erased(self, sha256: str) -> bool:
        """Tell whether the file at the path is the erased medium's, so that it must go.

        At a shared path, a file that fits neither medium stays. It may be the altered file of the
        medium in use, which the check of the store reports (UC-10 E20.1).

        Args:
            sha256: The SHA-256 of the file that lies there.

        Returns:
            True when the file must leave.
        """
        if not self.is_shared:
            return True
        found = Fingerprint(sha256.lower())
        return found in self.erased and found not in self.in_use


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

    def returned_among(self, gone: AbstractSet[MediaId]) -> "Judgement":
        """Leave out each file of an erased medium that this computer never saw leave the store.

        The computer that signed an erasure removes the files one call at a time, so a check may
        run while they are still on their way out. Only a file that was gone can come back
        (UC-10 V7.2, E20.1). When two erased media share a path, their one file came back only
        once both were gone.

        Args:
            gone: The erased media whose files this computer knew gone before it listed the store.

        Returns:
            The judgement without the findings of the files that never left.
        """
        leaving = {
            (finding.folder, finding.name)
            for finding in self.findings
            if finding.problem is StoreProblem.ERASED_AGAIN and finding.medium not in gone
        }
        kept = tuple(
            finding
            for finding in self.findings
            if finding.problem is not StoreProblem.ERASED_AGAIN
            or (finding.folder, finding.name) not in leaving
        )
        return replace(self, findings=kept)

    def confirmed_among(self, missing: AbstractSet[MediaId]) -> "Judgement":
        """Leave out each missing file that this computer had not found missing before the run.

        The computer that signed an erasure sends the act before it deletes the files (D-896), so
        a listing may lack the file of an erasure that this computer has not received yet. The
        exchange before the next run brings that act, and a file that the next run still lacks is
        missing indeed (UC-10 V7.2, E20.1).

        Args:
            missing: The media marked missing before this computer listed the store.

        Returns:
            The judgement without the findings that only this run made.
        """
        kept = tuple(
            finding
            for finding in self.findings
            if finding.problem is not StoreProblem.MISSING or finding.medium in missing
        )
        return replace(self, findings=kept)


def folders_of(state: FileState, *, carries_gps: bool) -> tuple[FolderKind, ...]:
    """Name the folders of the cloud store where the files of a medium may lie.

    A medium that went up has a file in the shared folder, and one that never did has none
    anywhere, which its state cannot always tell. A photo with GPS also has its original in the
    coordinators' folder (D-861). A file marked «retener» belongs in the coordinators' folder, and
    it lies in the shared one until the move that no code makes yet (D-956; UC-10 E20.1).

    Args:
        state: The medium's state.
        carries_gps: Whether the medium's original carries GPS.

    Returns:
        The folders, the shared one first.
    """
    if carries_gps or state is FileState.RETAINED:
        return (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER)
    return (FolderKind.SHARED_FOLDER,)


def in_use_beside_erased(
    checked: Sequence[Checked],
) -> Mapping[StoreFile, frozenset[Fingerprint]]:
    """Give the SHA-256 of the media in use that may have a file where an erased one may.

    Args:
        checked: The media, erased or not.

    Returns:
        The SHA-256 by the folder and the name of each file; no entry where only erased media may
        have one, which is almost everywhere.
    """
    erased = {
        name
        for item in checked
        if item.medium.file_state is FileState.ERASED
        for name in item.recognised_names
    }
    in_use: dict[StoreFile, frozenset[Fingerprint]] = {}
    for item in checked:
        medium, name = item.medium, item.name_in_store
        if medium.file_state is FileState.ERASED or name not in erased:
            continue
        for folder in folders_of(medium.file_state, carries_gps=medium.carries_gps):
            in_use[folder, name] = in_use.get((folder, name), frozenset()) | medium.fingerprints
    return in_use


def erased_and_absent(
    checked: Sequence[Checked], listed: Mapping[FolderKind, Sequence[StoredFile]]
) -> frozenset[MediaId]:
    """Name the erased media of which the store holds no file.

    At a path that a medium in use has too, the SHA-256 tells whose file lies there (SC22 in
    docs/design/media.md). A photo with GPS has its original in the coordinators' folder, so
    nothing is known of it until a listing reached that folder too (D-861).

    Args:
        checked: Every medium that Media holds, as its records left it.
        listed: The files of each folder that this computer reached.

    Returns:
        The erased media whose files are gone.
    """
    stored, in_use = by_place(listed), in_use_beside_erased(checked)
    return frozenset(
        item.medium.id
        for item in checked
        if item.medium.file_state is FileState.ERASED
        and not _files_of_erased(item, stored, in_use)
        and (FolderKind.COORDINATORS_FOLDER in listed or not item.medium.carries_gps)
    )


def by_place(
    listed: Mapping[FolderKind, Sequence[StoredFile]],
) -> Mapping[StoreFile, StoredFile]:
    """Give each listed file by its folder and its name.

    Args:
        listed: The files of each folder that this computer reached.

    Returns:
        The files.
    """
    return {(folder, found.name): found for folder, files in listed.items() for found in files}


def _files_of_erased(
    item: Checked,
    stored: Mapping[StoreFile, StoredFile],
    in_use: Mapping[StoreFile, frozenset[Fingerprint]],
) -> list[StoreFile]:
    """Give the files of an erased medium that lie at one of its names, in whichever folder."""
    places = [(folder, name) for folder in FolderKind for name in item.recognised_names]
    return [
        place
        for place in places
        if place in stored
        and PathClaims(item.medium.fingerprints, in_use.get(place, frozenset())).is_of_erased(
            stored[place].sha256
        )
    ]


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
       not erased may have a file of the same name in that folder, the file counts as the erased
       one's only by its SHA-256, so the check never deletes the other medium's (SC22).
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
    someone moved is missing, as it is for every computer that wants to download it. Two media
    share a path only when two computers imported different files of one name before either
    received the other's records (UC-10 E20; MR9 there), and each medium is then compared with
    the file that lies there.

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
    stored, in_use = by_place(listed), in_use_beside_erased(checked)
    findings: list[Finding] = []
    for item in checked:
        medium = item.medium
        if medium.file_state is FileState.ERASED:
            findings.extend(
                Finding(StoreProblem.ERASED_AGAIN, folder, name, medium.id)
                for folder, name in _files_of_erased(item, stored, in_use)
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
    stored: Mapping[StoreFile, StoredFile],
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
