"""Decide which media files leave in a package, and copy them without their tags (UC-11 main.4).

A package names each medium in a row of ``media.csv``, and only some rows come with their file.
The rules below decide which. Each rule keeps a person or a place from leaving PACHA (BC-6, QA-0),
so a file leaves only when every rule lets it:

- A request for references only takes no file.
- The files of media showing people go only into a package not for publication, when the
  organisation's signed choice allows them and the coordinator chose them. A package for
  publication carries their rows and no file (UC-11 E2; D-760, D-961, D-1005).
- A package for publication takes the files of a sequence only after a person answered it,
  because a program's guess may miss a person, so only a person's answer clears a file
  (UC-11 V1; D-883).
- A package for publication takes no file of a protected station, because the camera prints the
  station's code on each photo (UC-11 V1; D-949).
- A clip leaves a package for publication without its sound, unless the organisation's signed
  choice allows the sound, which is off until a coordinator signs it (D-1006). A package not for
  publication keeps the sound.
- A clip leaves without its tags, its GPS data among them, as ``clips`` writes its copy. A JPEG,
  or a HEIC whose boxes the reader can follow, leaves without its tags too. A still of another
  format, or a HEIC that the reader cannot follow, leaves with its other tags, and only when it
  holds no GPS position (QA-0; D-354, D-355).

``marks_of`` names what makes a package internal, which the lock of the destination then protects.
``plan_files`` applies the rules to the rows and moves nothing, so the preview can count the files
left out by reason. ``stage_files`` copies the files into the package's folder and hands back the
rows with each file's place in the package.
"""

import dataclasses
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.publication.clips import UnreadableClipError, clip_holds_gps, write_clip_copy
from pacha.publication.gps import UnreadableStillError, holds_gps, without_tags
from pacha.publication.places import carries_exact_places
from pacha.publication.rows import MediumRow, PackageSources
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import ExportPurpose, FileState, MediaContent, MediaKind
from pacha.shared_kernel.identifiers import MediaId

MEDIA_FOLDER: Final = PurePosixPath("media")
"""The folder of a package that holds the files that leave, each under its medium's identifier."""
_FILE_STATES: Final = frozenset({FileState.AVAILABLE, FileState.UNVERIFIED})
# The stills that ``without_tags`` can cut. A still of any other format that carries GPS stays out.
_CUT_SUFFIXES: Final = frozenset({".jpg", ".jpeg", ".heic", ".heif"})
_SUFFIX: Final = re.compile(r"\.[a-z0-9]{1,5}")


class Withheld(StrEnum):
    """Why a medium's file stays out of a package, which the preview counts (UC-11 V1)."""

    PERSON_OR_VEHICLE = "PersonOrVehicle"
    PROTECTED_STATION = "ProtectedStation"
    NO_PERSON_ANSWER = "NoPersonAnswer"
    CARRIES_GPS = "CarriesGps"
    NO_FILE = "NoFile"


class Mark(StrEnum):
    """What makes a package internal, which its name and its sidecar say (UC-11 E2.2)."""

    PEOPLE = "interno: personas"
    EXACT_PLACES = "interno: coordenadas exactas"


def marks_of(request: ExportRequest) -> tuple[Mark, ...]:
    """Name what makes the request's packages internal, which the lock then protects.

    Args:
        request: The export's request.

    Returns:
        «interno: personas» when the files of media showing people go in, and «interno:
        coordenadas exactas» when the places go in exact; empty when neither does, and then the
        package takes no lock.
    """
    marks = []
    if request.people_files:
        marks.append(Mark.PEOPLE)
    if carries_exact_places(request):
        marks.append(Mark.EXACT_PLACES)
    return tuple(marks)


@dataclass(frozen=True, slots=True)
class OrganisationChoices:
    """The two choices of the organisation that decide which files leave, both off by default.

    Attributes:
        people_media: Whether the organisation's signed choice allows the files of media showing
            people in a package not for publication (D-961).
        clip_sound: Whether the organisation's signed choice allows a clip to leave a package for
            publication with its sound (D-1006).
    """

    people_media: bool = False
    clip_sound: bool = False


@dataclass(frozen=True, slots=True)
class FilePlan:
    """The files of one package that leave, and the reason for each that stays.

    Attributes:
        leaving: The media whose files go into the package.
        withheld: The reason for each medium whose file stays out. A request for references only
            lists none, because it takes no file at all.
        public: Whether the package is for publication, so each file that leaves is public.
        silenced: The clips of ``leaving`` whose copy takes no sound (D-1006).
    """

    leaving: frozenset[MediaId]
    withheld: Mapping[MediaId, Withheld]
    public: bool
    silenced: frozenset[MediaId] = frozenset()

    def count(self, reason: Withheld) -> int:
        """Count the files that stay out for one reason.

        Args:
            reason: The reason.

        Returns:
            How many media it keeps out.
        """
        return sum(1 for item in self.withheld.values() if item is reason)


@dataclass(frozen=True, slots=True)
class StagedFiles:
    """What copying the files of a package gave.

    Attributes:
        sources: The package's rows, each with the place of its file in the package, or with none
            and the mark not public where the file stayed out.
        plan: The plan as the copy left it: a file that no copy could take moved to ``withheld``.
        missing: The media whose files the local store does not hold, which a coordinator may let
            go as references only (UC-11 E5).
    """

    sources: PackageSources
    plan: FilePlan
    missing: tuple[MediaId, ...]


def plan_files(
    sources: PackageSources, request: ExportRequest, choices: OrganisationChoices
) -> FilePlan:
    """Decide which files of a package leave, by the rules of the module's header.

    Args:
        sources: The rows of the package, after ``places.protect`` hid its protected stations.
        request: The export's request.
        choices: The organisation's two signed choices.

    Returns:
        The media whose files leave, the reason for each file that stays and the clips that
        leave without their sound.
    """
    public = request.purpose is ExportPurpose.PUBLICATION
    if request.media_content is not MediaContent.FILES:
        return FilePlan(frozenset(), {}, public=public)
    protected = {item.id for item in sources.deployments if item.station.protected}
    people_in = request.people_files and choices.people_media and not public
    leaving: set[MediaId] = set()
    withheld: dict[MediaId, Withheld] = {}
    for medium in sources.media:
        reason = _reason(
            medium, public=public, people_in=people_in, protected=medium.deployment in protected
        )
        if reason is None:
            leaving.add(medium.id)
        else:
            withheld[medium.id] = reason
    # A clip that leaves in a publication takes no sound, so that no voice recorded off camera
    # leaves PACHA, unless the organisation's signed choice allows it (D-1006).
    silences = public and not choices.clip_sound
    silenced = frozenset(
        medium.id
        for medium in sources.media
        if silences and medium.kind is MediaKind.CLIP and medium.id in leaving
    )
    return FilePlan(frozenset(leaving), withheld, public=public, silenced=silenced)


def _reason(
    medium: MediumRow, *, public: bool, people_in: bool, protected: bool
) -> Withheld | None:
    """Give the first reason that keeps a medium's file out, or None when the file leaves."""
    keeps_out = (
        (medium.file_state not in _FILE_STATES, Withheld.NO_FILE),
        (medium.marked_not_public and not people_in, Withheld.PERSON_OR_VEHICLE),
        (public and protected, Withheld.PROTECTED_STATION),
        (public and not medium.answered, Withheld.NO_PERSON_ANSWER),
        (medium.carries_gps and not _loses_gps(medium), Withheld.CARRIES_GPS),
    )
    return next((reason for applies, reason in keeps_out if applies), None)


def _loses_gps(medium: MediumRow) -> bool:
    """Tell whether the copy of a medium's file leaves its GPS data behind.

    Every clip's copy does, and a still's copy does when its format's tags can be cut.
    """
    return (
        medium.kind is MediaKind.CLIP
        or PurePosixPath(medium.file_name).suffix.lower() in _CUT_SUFFIXES
    )


def stage_files(
    sources: PackageSources,
    plan: FilePlan,
    store: Path,
    folder: Path,
    *,
    after_each: Callable[[], None] | None = None,
) -> StagedFiles:
    """Copy the files that the plan lets leave into the package's folder, and note where each sits.

    A file that the folder already holds under its name stays as it is, since each file takes its
    name only once it is whole: a retry restores those that a stopped export finished (UC-11
    E6.2).

    A JPEG, or a HEIC whose boxes the reader can follow, goes in without its tags. A still of
    another format, or a HEIC that the reader cannot follow, goes in as it is, with its other tags.
    A clip goes in as the copy that ``write_clip_copy`` makes, without its tags and, where the
    plan says so, without its sound. Every copy is checked: one that still names a GPS position
    stays out, and so does one that no reader can open. The folder ``media`` of the package holds
    each file under its medium's identifier, so two cards that number their files alike never
    meet.

    Args:
        sources: The rows of the package.
        plan: What ``plan_files`` decided.
        store: Media's local store, which holds each file under its relative path.
        folder: The package's folder, which exists.
        after_each: Called after each file that leaves, so a long export reports its progress and
            can stop between two files by raising.

    Returns:
        The rows with the place of each file, and the plan as the copy left it.
    """
    withheld = dict(plan.withheld)
    missing: list[MediaId] = []
    media: list[MediumRow] = []
    for medium in sources.media:
        placed: str | None = None
        if medium.id in plan.leaving:
            outcome = _copy(medium, store, folder, keeps_sound=medium.id not in plan.silenced)
            if isinstance(outcome, Withheld):
                withheld[medium.id] = outcome
            elif outcome is None:
                missing.append(medium.id)
            else:
                placed = outcome
            if after_each is not None:
                after_each()
        media.append(_row_after(medium, placed, public=plan.public))
    gone = withheld.keys() | set(missing)
    return StagedFiles(
        sources=dataclasses.replace(sources, media=tuple(media)),
        plan=FilePlan(
            plan.leaving - gone, withheld, public=plan.public, silenced=plan.silenced - gone
        ),
        missing=tuple(missing),
    )


def _row_after(medium: MediumRow, placed: str | None, *, public: bool) -> MediumRow:
    """Give a medium's row the place of its file, or make it a reference that is not public.

    A file of a package for publication that the rules let leave is public, whatever Media's own
    mark says: the rules above are the ones that decide it (UC-11 rules).
    """
    if placed is None:
        return dataclasses.replace(medium, package_path=None, file_public=False)
    return dataclasses.replace(
        medium, package_path=placed, file_public=True if public else medium.file_public
    )


def _copy(
    medium: MediumRow, store: Path, folder: Path, *, keeps_sound: bool
) -> str | Withheld | None:
    """Copy one file; give its path in the package, the reason it stays out, or None if absent."""
    suffix = PurePosixPath(medium.file_name).suffix.lower()
    path = MEDIA_FOLDER / f"{medium.id}{suffix if _SUFFIX.fullmatch(suffix) else ''}"
    target = folder / path
    if target.is_file():
        return path.as_posix()
    source = store / medium.store_path
    # A path that leaves the store names a file that Media never put there, so it counts as absent.
    if not source.resolve().is_relative_to(store.resolve()) or not source.is_file():
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    # The copy takes the file's name only once it is whole and on the disk, so a stop in the
    # middle leaves no file that a retry would take for finished. The dot marks it unfinished.
    partial = target.with_name(f".{target.stem}.part{target.suffix}")
    if medium.kind is MediaKind.CLIP:
        kept_out = _copy_clip(source, partial, keeps_sound=keeps_sound)
    else:
        kept_out = _copy_still(source, partial)
    if kept_out is not None:
        return kept_out
    _take_name(partial, target)
    return path.as_posix()


def _copy_still(source: Path, target: Path) -> Withheld | None:
    """Write a photo's copy without its tags; give the reason it stays out, or None."""
    content = source.read_bytes()
    cut = without_tags(content)
    leaving = content if cut is None else cut
    try:
        if holds_gps(leaving):
            return Withheld.CARRIES_GPS
    except UnreadableStillError:
        return Withheld.NO_FILE
    target.write_bytes(leaving)
    return None


def _take_name(partial: Path, target: Path) -> None:
    """Flush a finished copy to the disk and give it its name."""
    with partial.open("rb+") as written:
        os.fsync(written.fileno())
    partial.replace(target)


def _copy_clip(source: Path, target: Path, *, keeps_sound: bool) -> Withheld | None:
    """Write a clip's copy and check it; give the reason it stays out, or None when it leaves."""
    try:
        write_clip_copy(source, target, keeps_sound=keeps_sound)
        if not clip_holds_gps(target):
            return None
        reason = Withheld.CARRIES_GPS
    except UnreadableClipError:
        reason = Withheld.NO_FILE
    target.unlink(missing_ok=True)
    return reason
