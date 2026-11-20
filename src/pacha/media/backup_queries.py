"""The rules that shape what the backup screens read: plans, progress, losses and leftovers.

The screens of Back up media read the plan of a run, its progress and result, the effect of a
lost place and the erased files that a place still holds (UC-15). The loaders of records.py read
the rows, and these pure functions shape them, so a test checks each rule without a file. Two
rules hold everywhere: a copy counts as verified only when it matched the SHA-256 recorded at
import (D-584), and a copy on a place recorded lost stops counting (D-913).
"""

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from pacha.media.backups import BackupMedium, Step
from pacha.shared_kernel.dtos import (
    BackupProgress,
    BackupRequest,
    DeploymentCopyPlan,
    ErasedHeldItem,
    NotYetCleanedPlace,
)
from pacha.shared_kernel.enumerations import BackupMode, ErasedItemKind
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, DeploymentId


def mode_of(request: BackupRequest) -> BackupMode:
    """Tell what a run does with the place: check again, bring up to date or copy media.

    Args:
        request: The coordinator's request.

    Returns:
        VerifyAgain for UC-15 V1, BringPlaceUpToDate for V9, else CopyMedia (UC-15 main.1).
    """
    if request.verify_again:
        return BackupMode.VERIFY_AGAIN
    if request.only_what_the_place_lacks:
        return BackupMode.BRING_PLACE_UP_TO_DATE
    return BackupMode.COPY_MEDIA


def chosen_deployments(
    request: BackupRequest, media: Iterable[tuple[BackupMedium, bool]]
) -> list[DeploymentId]:
    """Give the deployments that a plan or a result shows, in the order of their media.

    The request names deployments, cards or every card not backed up (UC-15 main.1, V4.1). A
    deployment that the request names appears even when it has nothing to copy, and a named card
    brings its own deployment.

    Args:
        request: The coordinator's request.
        media: Each medium that a run may touch, with whether the request names it.

    Returns:
        The deployments, each once, those the request names first by their identifiers.
    """
    named = sorted(request.deployments, key=str)
    found = (medium.deployment for medium, chosen in media if chosen)
    return list(dict.fromkeys([*named, *found]))


def before_latest_run(
    run_ends: Iterable[dt.datetime], latest_copy: dt.datetime | None
) -> dt.datetime | None:
    """Give the end of the run before the place's latest run, after which the latest run copied.

    A finished run records itself after its last copy, and a run that is still going or that
    stopped records nothing. A copy later than the last finished run therefore belongs to such a
    run, which is then the latest (UC-15 E3.1). For example, runs that ended at 10:00 and 11:00
    and a copy verified at 11:05 give 11:00; without that copy they give 10:00.

    Args:
        run_ends: When each finished run on the place recorded itself.
        latest_copy: When the place's latest copy was verified, or None without one.

    Returns:
        The instant, or None when the latest run is the place's first.
    """
    ends = sorted(run_ends)
    if not ends:
        return None
    if latest_copy is not None and latest_copy > ends[-1]:
        return ends[-1]
    return ends[-2] if len(ends) > 1 else None


def plan_rows(
    deployments: Iterable[DeploymentId],
    codes: Mapping[DeploymentId, str],
    steps: Iterable[tuple[BackupMedium, Step]],
) -> tuple[DeploymentCopyPlan, ...]:
    """Count, for each deployment, the files that a run would copy or check again.

    The plan counts what back_up_media does, so a run that brings the place up to date counts no
    media (UC-15 V9.2) and a check again counts every held copy (UC-15 V1.3). A drop writes
    nothing and shows among the removals instead (UC-15 V7.1). The size is the file's own, as
    the use case states it, such as 21,904 photos and 63.5 GB.

    Args:
        deployments: The deployments to show.
        codes: Each deployment's code, as the Field register gives it.
        steps: Each medium of the run with its step.

    Returns:
        One row per deployment, with its file count and total size in bytes.
    """
    counts: dict[DeploymentId, list[int]] = {}
    for medium, step in steps:
        if step in {Step.COPY, Step.CHECK_AGAIN}:
            figures = counts.setdefault(medium.deployment, [0, 0])
            figures[0] += 1
            figures[1] += medium.size_bytes
    return tuple(
        DeploymentCopyPlan(
            deployment=deployment,
            code=codes[deployment],
            file_count=counts.get(deployment, [0, 0])[0],
            total_size=counts.get(deployment, [0, 0])[1],
        )
        for deployment in deployments
    )


def counts_on(medium: BackupMedium, *, place_lost: bool) -> bool:
    """Tell whether a medium has a verified copy that counts on the run's place.

    Args:
        medium: The medium and its copy on the place.
        place_lost: Whether a coordinator recorded the place lost (D-913).

    Returns:
        True when the file still exists and its copy passed its last check on a place not lost.
    """
    return not medium.erased and medium.held and not place_lost


def progress_of(media: Iterable[tuple[BackupMedium, bool]], *, place_lost: bool) -> BackupProgress:
    """Count the files of a request verified on the place so far, and those still missing.

    A run writes each copy's record as soon as its check passes, so a run that stopped leaves
    whole cards counted (UC-15 E3.1, E3.2; D-863). An erased file needs no copy, so it counts on
    neither side.

    Args:
        media: Each medium that a run may touch, with whether the request names it.
        place_lost: Whether a coordinator recorded the place lost.

    Returns:
        The files verified, the files missing and the cards whose files were all verified.
    """
    verified = 0
    missing = 0
    complete: dict[CardId, bool] = {}
    for medium, chosen in media:
        if not chosen or medium.erased:
            continue
        held = counts_on(medium, place_lost=place_lost)
        verified += held
        missing += not held
        complete[medium.card] = complete.get(medium.card, True) and held
    cards = frozenset(card for card, whole in complete.items() if whole)
    return BackupProgress(
        files_verified=verified, files_missing=missing, cards_that_may_be_erased=cards
    )


def holds_erased(last_run_at: dt.datetime | None, erased_at: dt.datetime | None) -> bool:
    """Tell whether a place still holds the copy of a file erased after the copy was made.

    Each run drops the copies of the files erased since the place's last run, so a place stays
    on the list of backups not yet cleaned until a run follows the erasure (UC-15 V7.1, V7.3;
    D-956). A place that never finished a run, or a file erased at an unknown time, counts as
    holding the copy, since nothing shows that it left.

    Args:
        last_run_at: When a run last finished on the place; None when none finished.
        erased_at: When the file was erased; None when its row keeps no time.

    Returns:
        True when no finished run follows the erasure.
    """
    if last_run_at is None or erased_at is None:
        return True
    return erased_at > last_run_at


@dataclass(frozen=True, slots=True)
class ErasedCopy:
    """A copy on a place of a file that a coordinator erased with «Borrar el archivo».

    Attributes:
        place: The place that held the copy.
        file_name: The file's name on its card.
        erased_at: When the file was erased; None when its row keeps no time.
    """

    place: BackupPlaceId
    file_name: str
    erased_at: dt.datetime | None


def not_yet_cleaned(
    copies: Iterable[ErasedCopy],
    last_runs: Mapping[BackupPlaceId, dt.datetime | None],
    lost: Mapping[BackupPlaceId, bool],
) -> dict[BackupPlaceId, NotYetCleanedPlace]:
    """List the places that still hold erased files, each with the files it holds.

    A lost place stays on the list, marked lost, since the disk may still exist somewhere with
    the files on it (UC-15 V6.2; D-956, D-958).

    Args:
        copies: The copies of erased files, on every place.
        last_runs: When a run last finished on each place.
        lost: Whether each place is recorded lost.

    Returns:
        Each place that holds such a copy, with its files by name.
    """
    held: dict[BackupPlaceId, set[str]] = {}
    for copy in copies:
        if holds_erased(last_runs.get(copy.place), copy.erased_at):
            held.setdefault(copy.place, set()).add(copy.file_name)
    return {
        place: NotYetCleanedPlace(
            place=place,
            lost=lost.get(place, False),
            still_holds=tuple(
                ErasedHeldItem(kind=ErasedItemKind.ERASED_FILE, label=name)
                for name in sorted(names)
            ),
        )
        for place, names in held.items()
    }


@dataclass(frozen=True, slots=True)
class PlacedMedium:
    """A file of a deployment that held a counting copy on a place, read for a loss.

    Attributes:
        card: The card the file came from.
        deployment: The deployment it belongs to.
        on_place: Whether the place in question holds a counting copy of it.
        held_elsewhere: Whether another place not lost holds a counting copy of it.
    """

    card: CardId
    deployment: DeploymentId
    on_place: bool
    held_elsewhere: bool


def left_without_copy(media: Iterable[PlacedMedium]) -> tuple[set[CardId], set[DeploymentId]]:
    """Give the cards and deployments that losing a place leaves without a whole verified copy.

    A card or a deployment that had files on the place loses its verified copy when any of its
    files that still exist has no counting copy on another place not lost (UC-15 V6.2; D-863,
    D-913). For example, a card of 3 files whose copies sit on the lost disk and on a cloud
    account keeps counting, and a card with one file only on the lost disk stops.

    Args:
        media: Every file that still exists of the deployments that had a file on the place.

    Returns:
        The cards, and the deployments, that stop counting as backed up.
    """
    touched_cards = set()
    touched_deployments = set()
    short_cards = set()
    short_deployments = set()
    for medium in media:
        if medium.on_place:
            touched_cards.add(medium.card)
            touched_deployments.add(medium.deployment)
        if not medium.held_elsewhere:
            short_cards.add(medium.card)
            short_deployments.add(medium.deployment)
    return touched_cards & short_cards, touched_deployments & short_deployments
