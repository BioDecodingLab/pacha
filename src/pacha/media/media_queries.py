"""The rules that shape what Media's queries on media answer (UC-02, UC-13, UC-29, UC-41, UC-45).

Each function takes plain values and changes nothing, so a test states a rule with one medium and
reads its answer. The service reads Media's own file and the ports, then calls these rules (D-1057).
"""

from collections.abc import Mapping, Sequence
from typing import Final

from pacha.media.domain import CardMedium
from pacha.media.media_rows import MediumFacts
from pacha.shared_kernel.dtos import MediaSummary, MediaTimeBounds
from pacha.shared_kernel.enumerations import FileState, MediaFileStatus, MediaProblem
from pacha.shared_kernel.identifiers import CardId

# The problems that a file state names by itself. An available file that this computer lacks, and
# a file in «Papelera», which the enumeration of problems has no value for, read as «not on this
# computer», the problem that the contract's definition falls back to (D-301, D-956).
_READING_PROBLEMS: Final[Mapping[FileState, MediaProblem]] = {
    FileState.ERASED: MediaProblem.ERASED,
    FileState.RETAINED: MediaProblem.RETAINED,
    FileState.LOST: MediaProblem.MARKED_LOST,
    FileState.UNREADABLE: MediaProblem.UNREADABLE,
    FileState.UNVERIFIED: MediaProblem.UNVERIFIED,
}

_SEQUENCE_PROBLEMS: Final[Mapping[FileState, MediaProblem]] = {
    FileState.UNREADABLE: MediaProblem.UNREADABLE,
    FileState.UNVERIFIED: MediaProblem.UNVERIFIED,
}


def summary_status(state: FileState, *, held: bool) -> MediaFileStatus | None:
    """Tell why this computer lacks a medium or cannot show it, for the list of a sequence's media.

    An erased file, a file in «Papelera» and a damaged file name themselves whether or not the
    computer holds a file. Any other medium shows nothing when the computer holds its file, and
    «not on this computer» when it does not (UC-45 E4.1, UC-18 E4.1; D-1012).

    Args:
        state: The medium's file state.
        held: Whether this computer's store holds the file.

    Returns:
        The status, or None when the file is here and fit to show.
    """
    match state:
        case FileState.ERASED:
            return MediaFileStatus.ERASED
        case FileState.IN_THE_RECYCLE_BIN:
            return MediaFileStatus.IN_RECYCLE_BIN
        case FileState.UNREADABLE:
            return MediaFileStatus.DAMAGED
    return None if held else MediaFileStatus.NOT_ON_THIS_COMPUTER


def summary_of(medium: MediumFacts, *, held: bool) -> MediaSummary:
    """Give the line that lists a medium of a sequence, with why this computer cannot show it.

    Args:
        medium: The medium's facts.
        held: Whether this computer's store holds the file.

    Returns:
        The summary; its status is None when the file is here and fit to show (UC-45 E4.1).
    """
    return MediaSummary(
        medium=medium.id,
        kind=medium.kind,
        taken_at=medium.taken_at,
        status=summary_status(medium.state, held=held),
        duration=medium.duration,
    )


def reading_problem(state: FileState, *, held: bool) -> MediaProblem | None:
    """Tell why a training or an evaluation cannot read a medium on this computer.

    Only an available medium whose file is here reads. Every other state gives its own problem, and
    an available medium without its file reads as «not on this computer» (UC-29 E11.1, UC-32 E9.1).

    Args:
        state: The medium's file state.
        held: Whether this computer's store holds the file.

    Returns:
        The problem, or None when the medium reads.
    """
    if state is FileState.AVAILABLE and held:
        return None
    return _READING_PROBLEMS.get(state, MediaProblem.NOT_ON_THIS_COMPUTER)


def sequence_problem(state: FileState) -> MediaProblem | None:
    """Tell whether a medium keeps its sequence out of a partition, and why.

    Nobody answers from damaged media, so a medium that is unverified or unreadable sets its
    sequence aside until the file is repaired (UC-06 E5.1; D-301).

    Args:
        state: The medium's file state.

    Returns:
        Unverified or Unreadable; None for any other state.
    """
    return _SEQUENCE_PROBLEMS.get(state)


def time_bounds(media: Sequence[CardMedium], card_labels: Mapping[CardId, str]) -> MediaTimeBounds:
    """Give the first and the last confirmed time of a deployment's media.

    A card's first photos are right, so their times are confirmed. A later photo whose time is
    unconfirmed sets nothing, since its clock may be wrong: a clock that fell back to its factory
    date puts the photo years before the first one (UC-13 E6.1; D-664). The kernel's
    ``MediaView.first_medium_time`` follows the same rule, so the refusal of a new start and the
    time that the screen states agree. A photo whose card has no label is one that only its erasure
    kept when a person cancelled the import, which leaves the deployment as it was, so the photo
    sets nothing (UC-14 V15.3; MI37 in docs/design/media.md). Several media may share the last
    confirmed time, and the one with the smallest path names the card, so the answer stays the
    same on every computer.

    Args:
        media: The media of one deployment.
        card_labels: The label of each card that Media holds, among those that the media name.

    Returns:
        The bounds; each field is None when no medium of the deployment has a confirmed time.
    """
    imported = [medium for medium in media if medium.card in card_labels]
    confirmed = [medium.timestamp for medium in imported if medium.time_confirmed]
    if not confirmed:
        return MediaTimeBounds(first_medium_time=None, last_confirmed_medium_time=None, card=None)
    last = max(confirmed)
    holder = min(
        (medium for medium in imported if medium.timestamp == last),
        key=lambda medium: str(medium.store_path),
    )
    return MediaTimeBounds(
        first_medium_time=min(confirmed),
        last_confirmed_medium_time=last,
        card=card_labels[holder.card],
    )
