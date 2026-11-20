"""The rules of a backup run: which media it copies, checks again or drops, and the room it needs.

A run reads, for each medium it may touch, the few columns that the rules need and the medium's
copy on the chosen place (UC-15 main.4). The rules decide one step per medium; the service does
the steps and records their outcome (back_up_media). Each rule is a pure function, so a test
checks it without a file or a place.
"""

import enum
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pacha.media.domain import ProtectedPassword, VerifiedCopy
from pacha.shared_kernel.dtos import BackupRequest
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint


class Step(enum.Enum):
    """What a backup run does with one medium."""

    COPY = "copy"
    """Copy the file to the place and check the copy (UC-15 main.4)."""
    CHECK_AGAIN = "check again"
    """Check the copy already on the place, without copying it again (UC-15 V1.3)."""
    DROP = "drop"
    """Remove the copy of a file erased with «Borrar el archivo» (UC-15 V7.3; D-956)."""
    KEEP = "keep"
    """Leave the place as it is for this medium."""


@dataclass(frozen=True, slots=True)
class BackupMedium:  # pylint: disable=too-many-instance-attributes  # A run reads these columns.
    """What a backup run knows of one medium and of its copy on the run's place.

    Attributes:
        id: The medium.
        fingerprint: The SHA-256 that the import recorded for the medium's file (D-584).
        size_bytes: The file's size, which the room on the place must hold.
        erased: Whether a coordinator erased the file with «Borrar el archivo» (D-956).
        carries_gps: Whether the original carries GPS, so its copy goes into the coordinators'
            part (D-861, D-881).
        shared_copy_fingerprint: The SHA-256 of the members' copy without GPS that the import
            wrote for a photo with GPS; None for a photo without GPS, or in a format that has no
            members' copy yet (D-881).
        file_name: The file's name on its card, which a failed run shows (UC-15 E2.1).
        card: The card the medium came from.
        deployment: The deployment the medium belongs to.
        copy: The medium's copy on the run's place; None when the place never held one.
    """

    id: MediaId
    fingerprint: Fingerprint
    size_bytes: int
    erased: bool
    carries_gps: bool
    shared_copy_fingerprint: Fingerprint | None
    file_name: str
    card: CardId
    deployment: DeploymentId
    copy: VerifiedCopy | None

    @property
    def held(self) -> bool:
        """Whether the place holds a copy of the medium that passed its last check."""
        return self.copy is not None and self.copy.counts_as_verified

    @property
    def bytes_on_place(self) -> int:
        """Give the room that the medium's copies take on a place.

        A photo with GPS leaves two files: its original in the coordinators' part, and its
        members' copy in the plain part (D-861). The members' copy is the original without its tag
        segments, so twice the original's size bounds both.
        """
        if self.shared_copy_fingerprint is None:
            return self.size_bytes
        return 2 * self.size_bytes


def is_chosen(medium: BackupMedium, request: BackupRequest, *, card_backed_up: bool) -> bool:
    """Tell whether a request asks to back up a medium (def chosen_media of back_up_media).

    A card may be backed up as soon as it is imported, whatever its deployment's state, so the
    request names cards or deployments, or asks for every card not backed up (UC-15 main.1,
    V4.1; D-863).

    Args:
        medium: The medium.
        request: The coordinator's request.
        card_backed_up: Whether the medium's card counts as backed up.

    Returns:
        True when the medium belongs to what the request names.
    """
    if request.every_card_not_backed_up:
        return not card_backed_up
    return medium.card in request.cards or medium.deployment in request.deployments


def step_for(medium: BackupMedium, request: BackupRequest, *, chosen: bool) -> Step:
    """Decide what a run does with one medium.

    The following rules apply, in this order:

    1. A copy of an erased file leaves the place, whatever the request names, since each run
       drops what was erased since its last run (D-956). Any copy that the place may hold goes,
       one that failed its check included, since its file may still lie there.
    2. A medium that the request does not name stays as it is.
    3. A held copy is checked again only when the request asks for it (UC-15 V1.3).
    4. A run that brings the place up to date copies no media (UC-15 V9.2).
    5. Every other medium is copied: one without a copy, or one whose copy failed its check
       (UC-15 E2.2).

    Args:
        medium: The medium and its copy on the run's place.
        request: The coordinator's request.
        chosen: Whether the request names the medium (is_chosen).

    Returns:
        The step.
    """
    if medium.erased:
        return Step.KEEP if medium.copy is None else Step.DROP
    if not chosen:
        return Step.KEEP
    if medium.held:
        return Step.CHECK_AGAIN if request.verify_again else Step.KEEP
    if request.only_what_the_place_lacks:
        return Step.KEEP
    return Step.COPY


def backup_steps(
    media: Iterable[tuple[BackupMedium, bool]], request: BackupRequest
) -> list[tuple[BackupMedium, Step]]:
    """Give the step of each medium that a run changes, in the order of the media.

    Args:
        media: Each medium that the run may touch, with whether the request names it.
        request: The coordinator's request.

    Returns:
        Each medium whose step is no KEEP, with its step.
    """
    steps = ((medium, step_for(medium, request, chosen=chosen)) for medium, chosen in media)
    return [(medium, step) for medium, step in steps if step is not Step.KEEP]


def bytes_needed(steps: Iterable[tuple[BackupMedium, Step]]) -> int:
    """Give the room that a run needs on its place (guard X1 of back_up_media; UC-15 E1).

    Only a copy writes files; a check again and a drop write nothing.

    Args:
        steps: Each medium of the run with its step.

    Returns:
        The bytes of every file that the run copies, a photo with GPS counted twice.
    """
    return sum(medium.bytes_on_place for medium, step in steps if step is Step.COPY)


def medium_parts(
    medium: BackupMedium, passwords: Sequence[ProtectedPassword]
) -> list[tuple[Fingerprint, tuple[ProtectedPassword | None, ...]]]:
    """Give each file that a medium keeps on a place, with the locks under which it may lie.

    A photo with GPS keeps its original in the coordinators' part, checked against the medium's
    own fingerprint, and its members' copy in the plain part, checked against the fingerprint
    written at import (UC-15 main.4; D-861, D-881). A copy counts only when every file passes.
    The original lies under the password of the run that copied it, and a backup made before a
    new password keeps the older one (UC-15 V8.4), so each recorded password may open it.

    Args:
        medium: The medium.
        passwords: Every coordinators' password recorded, newest first.

    Returns:
        Each file's fingerprint, with the passwords that may lock it; (None,) for the plain part.
    """
    if not medium.carries_gps:
        return [(medium.fingerprint, (None,))]
    parts: list[tuple[Fingerprint, tuple[ProtectedPassword | None, ...]]] = [
        (medium.fingerprint, tuple(passwords))
    ]
    if medium.shared_copy_fingerprint is not None:
        parts.append((medium.shared_copy_fingerprint, (None,)))
    return parts


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """How the copies and checks of a run ended.

    Attributes:
        cancelled: Whether the person cancelled the run in the list of background work.
        failed: The names of the files that failed their check or that no store gave.
    """

    cancelled: bool
    failed: tuple[str, ...]

    def failure(self) -> str:
        """Give the text that the list of background work shows for a run with failed files.

        Returns:
            How many files failed, and their names (UC-15 E2.1).
        """
        names = ", ".join(self.failed)
        if len(self.failed) == 1:
            return f"1 file failed its check or could not be read: {names}"
        return f"{len(self.failed)} files failed their check or could not be read: {names}"
