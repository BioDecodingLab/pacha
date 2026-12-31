"""The rules that shape what the restore screens, the lost-medium screen and the person lists read.

The screens of UC-14 V5, E13 and E15, UC-15 V5 and E6, and UC-36 V9 and V10 read the plan and the
result of a restore, which place a restore reads, the backups a person keeps and the media she
has not sent. The loaders read the rows, and these pure functions shape them, so a test checks
each rule without a file. They reuse the rules of ``restores.py``, so a plan promises what
``restore_from_backup`` does (UC-15 V5.4).
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Final

from pacha.media.restores import (
    REPAIRABLE,
    RestoreMedium,
    RestoreRun,
    place_for,
    plan_restore,
)
from pacha.shared_kernel.dtos import (
    DeploymentCopyPlan,
    FailedFile,
    RestoredFile,
    RestoreResult,
    SkippedFile,
    UnsentMedia,
)
from pacha.shared_kernel.enumerations import ErasedMark, FileState
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId

_STORE_LACKS_THE_FILE: Final = frozenset({FileState.UNVERIFIED, FileState.UNREADABLE})
"""The states that keep a medium on the list of unsent media even when a CardUpload covers it.

The upload sends only a card's available files (CARD_FILES in shared_kernel/views.py), so a
medium whose copy failed its check or whose file cannot be read never went up. The check of the
store also marks unverified a file that it finds missing or altered (SC3 in docs/design/media.md).
"""


@dataclass(frozen=True, slots=True)
class ImportedMedium:
    """A medium that a person imported, as the list of unsent media reads it (UC-36 V10.1).

    Attributes:
        id: The medium.
        card: The label of its card, which the list shows.
        file_state: The medium's state.
    """

    id: MediaId
    card: str
    file_state: FileState


def reading_place(
    media: Iterable[RestoreMedium], named: BackupPlaceId | None, names: Mapping[BackupPlaceId, str]
) -> BackupPlaceId | None:
    """Give the place that a restore reads, as the coordinator named it or as the rule picks it.

    UC-15 V5.1 names the place. UC-14 V5.1 names only the deployment, so the restore reads the
    first place, by name, that holds a copy that counts (RS1 in docs/design/media.md).

    Args:
        media: The media of the request, each with the places that hold a copy that counts.
        named: The place that the request names, or None.
        names: The name of each recorded place, which orders two places.

    Returns:
        The place, or None when the request names none and no place holds a copy of its media.
    """
    if named is not None:
        return named
    holding = {place for medium in media for place in medium.places}
    return min(holding, key=lambda place: (names.get(place, ""), str(place)), default=None)


def copy_plans(
    media: Iterable[RestoreMedium],
    named: BackupPlaceId | None,
    codes: Mapping[DeploymentId, str],
) -> tuple[DeploymentCopyPlan, ...]:
    """Count, for each deployment, the files that a restore would copy back (UC-15 V5.2).

    A file counts when ``plan_restore`` would bring it back: its place holds a copy that counts
    and it was not erased. A deployment with no such file still shows, with no file (RQ1 in
    docs/design/media.md).

    Args:
        media: The media of the request.
        named: The place that the request names, or None for the first place that holds each.
        codes: The code of each deployment to show, whose keys are the deployments shown.

    Returns:
        One plan per deployment, in the order of the deployments' codes.
    """
    work, _ = plan_restore(media, named, with_password=True)
    plans: list[DeploymentCopyPlan] = []
    for deployment in sorted(codes, key=lambda d: (codes[d], str(d))):
        mine = [item.medium for item in work if item.medium.deployment == deployment]
        plans.append(
            DeploymentCopyPlan(
                deployment=deployment,
                code=codes[deployment],
                file_count=len(mine),
                total_size=sum(medium.size_bytes for medium in mine),
            )
        )
    return tuple(plans)


def erased_mark(file_state_reason: str | None) -> ErasedMark:
    """Tell how a file was erased, from the reason that came with its state.

    A coordinator who erases with «Borrar el archivo» gives a reason, and the bin's days
    give none (RQ5 in docs/design/media.md).

    Args:
        file_state_reason: The reason that the erased medium keeps.

    Returns:
        ErasedWithDeleteFile when a reason is kept, else RecycleBinEmptied.
    """
    return (
        ErasedMark.ERASED_WITH_DELETE_FILE if file_state_reason else ErasedMark.RECYCLE_BIN_EMPTIED
    )


def restore_result(
    media: Iterable[RestoreMedium], named: BackupPlaceId | None, run: RestoreRun | None
) -> RestoreResult:
    """Shape what a restore copied back, skipped and failed (UC-14 V5.2, UC-15 V5.4, E6.3).

    Args:
        media: The media of the request, in the order of their cards and file names.
        named: The place that the request names, or None.
        run: What the latest run of the request restored, or None when no run served it.

    Returns:
        The files that the run restored and verified, each with the folder it returned to, then
        the erased files that the place still holds and the restore skipped, and the files that
        failed: the ones that the run failed to restore, a healthy photo included, and the damaged
        ones that stayed damaged. The coordinators' part counts as restored when the password
        opened it in that run. A request that no run served restores nothing, so the result
        holds nothing from a backup out of reach (UC-14 E15, B2). No time estimate: no port
        measures the first minute of a restore (RQ6 in docs/design/media.md).
    """
    found = list(media)
    returned = {} if run is None else run.restored
    restored = tuple(
        RestoredFile(
            file_name=medium.file_name,
            folder=returned[medium.id].value,
            in_recycle_bin=medium.file_state is FileState.IN_THE_RECYCLE_BIN,
        )
        for medium in found
        if medium.id in returned
    )
    skipped = tuple(
        SkippedFile(file_name=medium.file_name, erased_mark=erased_mark(medium.file_state_reason))
        for medium in found
        if medium.file_state is FileState.ERASED and place_for(medium, named) is not None
    )
    # A healthy photo takes no new state when its restore fails, so only the run's own notes
    # show it; a damaged one that no place holds never enters a run, so its rows show it (RQ6).
    failed = tuple(
        FailedFile(file_name=medium.file_name, card=medium.card)
        for medium in found
        if medium.file_state in REPAIRABLE or (run is not None and medium.id in run.failed)
    )
    return RestoreResult(
        restored=restored,
        skipped_erased=skipped,
        failed=failed,
        coordinators_part_restored=run is not None and run.coordinators_part_opened,
        estimated_time=None,
    )


def unsent_by_card(
    media: Iterable[ImportedMedium], covered: AbstractSet[MediaId]
) -> list[UnsentMedia]:
    """Count, for each card, the media that the cloud store does not hold (UC-36 V10.1).

    Args:
        media: Each medium that the person imported.
        covered: The media that a CardUpload record covers.

    Returns:
        One item per card with at least one such medium, in the order of the cards' labels.
    """
    # A CardUpload also covers the media that the upload left behind (SC14 in
    # docs/design/media.md), so the cover alone would hide a file that never went up.
    counts = Counter(
        medium.card
        for medium in media
        if medium.id not in covered or medium.file_state in _STORE_LACKS_THE_FILE
    )
    return [UnsentMedia(card=label, media_count=counts[label]) for label in sorted(counts)]
