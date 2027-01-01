"""The rules of the queries that report what changed a card after its import (UC-14).

A repeated import, a move, a regrouping, a clock correction and an archive import change the
media that an import recorded. The service reads the media from Media's own file and the other
modules' facts through their views, and these functions shape the results, so each rule stays
testable without a file (C12 of D-1066).
"""

import datetime as dt
import math
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import Final

from pacha.media.card_files import CardFile
from pacha.media.card_queries import inside
from pacha.media.domain import ArchiveFolder, CardMedium
from pacha.media.rules import jumped_stretches
from pacha.shared_kernel.dtos import (
    ArchiveCard,
    ArchiveDeploymentProposal,
    BlockedSequence,
    ChangedSequence,
    DeploymentFigures,
    FileToCopy,
    ImportEstimate,
    SequenceSummary,
)
from pacha.shared_kernel.enumerations import CopyProblem, FileState, WaitingReason
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    DeploymentId,
    PersonId,
    SequenceId,
    StationId,
    VisitId,
)
from pacha.shared_kernel.numbering import natural_key
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import Deployment

DRIVE_DAILY_LIMIT: Final = 805_306_368_000
"""The bytes that one person may upload to Drive in a day: 750 GiB (UC-14 V9.4)."""


def files_to_copy_again(
    files: Iterable[CardFile], states: Mapping[str, FileState]
) -> list[FileToCopy]:
    """Keep the files whose earlier copy failed its check or never happened (UC-14 V1.1).

    Args:
        files: The files of the card folder, in the order the folder gives them.
        states: The file state of each medium, by its fingerprint.

    Returns:
        A file that no medium holds, as NeverCopied, and one whose medium stays unverified, as
        FailedCheck; an available or unreadable medium needs no copy.
    """
    found: list[FileToCopy] = []
    for file in files:
        state = states.get(str(file.fingerprint))
        if state is None:
            found.append(FileToCopy(file=file.file_view(), problem=CopyProblem.NEVER_COPIED))
        elif state is FileState.UNVERIFIED:
            found.append(FileToCopy(file=file.file_view(), problem=CopyProblem.FAILED_CHECK))
    return found


def count_already_imported(files: Iterable[CardFile], recorded: Collection[str]) -> int:
    """Count the files whose fingerprint a medium already holds, whatever its card (UC-14 V2.1).

    Args:
        files: The files of the card folder.
        recorded: The fingerprints that media of Media's file hold.

    Returns:
        The count; two files with one fingerprint count twice, as the folder shows both.
    """
    return sum(str(file.fingerprint) in recorded for file in files)


def by_sequence(media: Iterable[CardMedium]) -> dict[SequenceId, list[CardMedium]]:
    """Gather media by the sequence that holds them; a medium not yet grouped stays out.

    Args:
        media: The media.

    Returns:
        The media of each sequence, in the order given.
    """
    held: defaultdict[SequenceId, list[CardMedium]] = defaultdict(list)
    for medium in media:
        if medium.sequence is not None:
            held[medium.sequence].append(medium)
    return dict(held)


def sequence_summaries(media: Iterable[CardMedium]) -> list[SequenceSummary]:
    """Summarise each sequence of a card's media, the earliest first (UC-14 V8.2).

    Args:
        media: The media of the card.

    Returns:
        Each sequence with its media count and the times of its first and last medium; two
        sequences that start together go in the order of their identifiers.
    """
    summaries = [
        SequenceSummary(
            sequence=sequence,
            media_count=len(members),
            start=min(medium.timestamp for medium in members),
            end=max(medium.timestamp for medium in members),
        )
        for sequence, members in by_sequence(media).items()
    ]
    return sorted(summaries, key=lambda summary: (summary.start, str(summary.sequence)))


def copied_again(medium: CardMedium, since: dt.datetime) -> bool:
    """Tell whether an import that started at a time copied the medium's file again (UC-14 V1.2).

    An earlier import recorded the medium, and the copy that this import made again matched its
    fingerprint, so the file became available at or after the import's start (MQ9).

    Args:
        medium: The medium.
        since: The start of the import.

    Returns:
        True for a file that the import replaced.
    """
    return (
        medium.imported_at < since
        and medium.file_state is FileState.AVAILABLE
        and medium.file_state_since is not None
        and medium.file_state_since >= since
    )


def repeat_counts(media: Collection[CardMedium], since: dt.datetime) -> tuple[int, int]:
    """Count the files that a repeated import replaced and those it added (UC-14 V1.3).

    Args:
        media: The media of the card.
        since: The start of the card's latest import.

    Returns:
        The replaced and the added files; both are 0 when the latest import was the card's first,
        since no earlier import recorded any medium.
    """
    if all(medium.imported_at >= since for medium in media):
        return 0, 0
    replaced = sum(copied_again(medium, since) for medium in media)
    return replaced, sum(medium.imported_at >= since for medium in media)


def changed_sequences(
    media: Iterable[CardMedium],
    since: dt.datetime,
    answered: Collection[SequenceId],
    authors_of: Callable[[SequenceId], frozenset[PersonId]],
) -> list[ChangedSequence]:
    """Name the sequences that the card's latest import changed or made (UC-14 V1.4).

    A medium belongs to the latest import when that import recorded it, at or after the import's
    start, or copied its file again. An added file joins the sequence it falls within or opens its
    own, and no two sequences join (UC-14 V1.3), so a sequence that the import made holds only the
    media that it recorded.

    Args:
        media: The media of the card.
        since: The start of the card's latest import.
        answered: The sequences that an answer holds.
        authors_of: Gives the people who answered a sequence.

    Returns:
        The changed sequences, the earliest first.
    """
    changed: list[tuple[dt.datetime, ChangedSequence]] = []
    for sequence, members in by_sequence(media).items():
        recorded = [medium.imported_at >= since for medium in members]
        if not any(recorded) and not any(copied_again(medium, since) for medium in members):
            continue
        carries = sequence in answered
        changed.append(
            (
                min(medium.timestamp for medium in members),
                ChangedSequence(
                    sequence=sequence,
                    gained_or_changed_photos=True,
                    is_new=all(recorded),
                    carries_answers=carries,
                    authors=authors_of(sequence) if carries else frozenset(),
                ),
            )
        )
    return [item for _, item in sorted(changed, key=lambda pair: (pair[0], str(pair[1].sequence)))]


def blocked_sequences(
    sequences: Iterable[SequenceId],
    answered: Collection[SequenceId],
    open_batches: Mapping[SequenceId, BatchId],
    code_of: Callable[[BatchId], BatchCode],
) -> list[BlockedSequence]:
    """Name the sequences that an answer or an open batch holds, so no regrouping cuts them.

    Args:
        sequences: The card's sequences.
        answered: The sequences that an answer holds.
        open_batches: The open batch that holds each of the card's sequences that one holds.
        code_of: Gives a batch's readable code.

    Returns:
        The held sequences, in the order of their identifiers (UC-14 E12.1, D-681).
    """
    # Each read opens Annotation's file, and one batch may hold most of a card, so each batch's
    # code is read once.
    codes = {batch: code_of(batch) for batch in set(open_batches.values())}
    return [
        BlockedSequence(
            sequence=sequence,
            carries_answers=sequence in answered,
            open_batch=codes[open_batches[sequence]] if sequence in open_batches else None,
        )
        for sequence in sorted(set(sequences), key=str)
        if sequence in answered or sequence in open_batches
    ]


def night_share(media: Iterable[CardMedium]) -> float:
    """Give the share of night media among those whose night is measured (D-874).

    Args:
        media: The media.

    Returns:
        The share from 0 to 1; 0 when no medium's night is measured yet.
    """
    measured = [bool(medium.is_night) for medium in media if medium.is_night is not None]
    return sum(measured) / len(measured) if measured else 0.0


def deployment_figures(
    deployment: DeploymentId, view: Deployment, media: Sequence[CardMedium]
) -> DeploymentFigures:
    """Compute a deployment's figures again from the media it now holds (UC-14 V3.2, V12.3).

    Args:
        deployment: The deployment.
        view: The deployment as the Field register shows it, with its state (D-679).
        media: Every medium that the deployment holds.

    Returns:
        The figures.
    """
    return DeploymentFigures(
        deployment=deployment,
        state=view.state,
        media_count=len(media),
        sequence_count=len({m.sequence for m in media if m.sequence is not None}),
        night_share=night_share(media),
    )


def medium_of_each_path(
    media: Iterable[CardMedium], period: Interval[dt.datetime] | None = None
) -> dict[str, CardMedium]:
    """Choose the medium that gives each path of a card its one time (UC-14 V1.3, E4).

    A card can come again with another file under a recorded name. The two media then hold one
    place in the camera's numbering, so neither follows the other, and a step in time from one to
    the other is no jump of the clock (MI39 in docs/design/media.md). A time marked unrecoverable
    may be the date of the file system, so it stands only where every medium of the path has the
    mark. Of several other times the camera's earliest stands, so every computer chooses alike.

    Args:
        media: The media of one card, in the order of their paths in the store.
        period: The deployment's period, for a reader that shows where the times leave it. A time
            outside the period is a jump whatever the other files of its name show (MQ5 there),
            so it stands before a time inside. None leaves the choice to the earliest time.

    Returns:
        The medium of each path inside the card folder.
    """

    def rank(medium: CardMedium) -> tuple[bool, bool, dt.datetime]:
        shown = medium.camera_timestamp
        return medium.time_unrecoverable, period is None or inside(shown, period), shown

    chosen: dict[str, CardMedium] = {}
    for medium in sorted(media, key=rank):
        chosen.setdefault(medium.card_path, medium)
    return chosen


def first_photo(media: Iterable[CardMedium]) -> CardMedium | None:
    """Give the card's first photo in the camera's numbering, whose time is right (D-683).

    Args:
        media: The media of the card.

    Returns:
        The medium, or None for a card without media.
    """
    chosen = medium_of_each_path(media)
    return chosen[min(chosen, key=natural_key)] if chosen else None


def outside_period(media: Iterable[CardMedium], period: Interval[dt.datetime]) -> int:
    """Count the media whose confirmed time lies outside the deployment's period (D-685).

    Args:
        media: The media.
        period: The deployment's period.

    Returns:
        The count; a time not confirmed says nothing of the period.
    """
    return sum(medium.time_confirmed and not inside(medium.timestamp, period) for medium in media)


def waiting_reason(
    media: Sequence[CardMedium],
    deployment: DeploymentId,
    period: Interval[dt.datetime],
    serial: str | None,
) -> WaitingReason | None:
    """Give the problem of an archive card that waits for the coordinator's answer (D-684).

    An archive copies a card whole and asks nothing while it copies (MI27), so the answer that
    waits follows from the media. A failed clock decides first, since it decides which times
    count (UC-14 E4); then another camera's files (E7); then files outside the period (E2). A
    card leaves the list once her correction, move or placement removes its problem (V9.4).

    Only the media that the card's deployment still holds count. A move takes the other
    camera's files, or the files outside the period, to the deployment she names, and that
    settles the card as it settles a single card (UC-14 V9.4, E7.2, E2.2).

    The clock failed while a jump of the clock check holds a time that is neither confirmed nor
    marked «hora no recuperable». A later time that is not confirmed is a clock question (E2.1),
    and a span marked unrecoverable raises E4 no more (E4.4). A jump of confirmed times, such as
    the first photos before the period's start, is a matter of the period (E2).

    Two media of one path share its place in the numbering, so a step back there holds both. A
    time outside the period tells nothing of the other medium, so each answers for its own (MI39
    in docs/design/media.md).

    Args:
        media: The media that came from the card, those moved elsewhere included.
        deployment: The card's deployment.
        period: The deployment's period.
        serial: The serial of the deployment's camera, None when the record has none.

    Returns:
        The reason, or None when nothing waits.
    """
    held = [medium for medium in media if medium.deployment == deployment]
    chosen = medium_of_each_path(held)
    numbering = sorted(chosen, key=natural_key)
    stretches = jumped_stretches([chosen[path].timestamp for path in numbering], period)
    # Inside the period only a step back opens a jump, and it holds every medium of the path.
    stepped_back = {
        path
        for stretch in stretches
        for path in numbering[stretch.start : stretch.stop]
        if inside(chosen[path].timestamp, period)
    }
    if any(
        (medium.card_path in stepped_back or not inside(medium.timestamp, period))
        and not medium.time_confirmed
        and not medium.time_unrecoverable
        for medium in held
    ):
        return WaitingReason.CLOCK_FAILED
    if serial is not None and any(
        medium.camera_serial_number not in {None, serial} for medium in held
    ):
        return WaitingReason.OTHER_CAMERA_FILES
    if outside_period(held, period):
        return WaitingReason.FILES_OUTSIDE_PERIOD
    return None


def import_estimate(folders: Iterable[ArchiveFolder]) -> ImportEstimate:
    """Give the days that an archive's upload needs at Drive's daily limit (UC-14 V9.4).

    The total spans every card folder of the archive's tree, as the contract defines it, so the
    estimate gives the time for the whole archive (UC-14 V9.4).

    Args:
        folders: Every card folder of the archive's tree.

    Returns:
        The estimate: 1.5 TB needs at least 2 days at 750 GiB a day.
    """
    total = sum(folder.size_bytes for folder in folders)
    return ImportEstimate(
        minimum_days=math.ceil(total / DRIVE_DAILY_LIMIT),
        total_size=total,
        daily_limit=DRIVE_DAILY_LIMIT,
    )


def archive_card(
    folder: ArchiveFolder, first_photo_time: dt.datetime, visit: VisitId | None
) -> ArchiveCard:
    """Show one card folder of an archive with the visit that took it out (UC-14 V9.2).

    Args:
        folder: The card folder.
        first_photo_time: The time of the folder's first photo, which the tree read.
        visit: The visit, or None when none was found.

    Returns:
        The card; the problems that wait show only after the copy (D-684).
    """
    return ArchiveCard(
        folder=folder.folder,
        card_label=folder.name,
        first_photo_time=first_photo_time,
        file_count=folder.file_count,
        size=folder.size_bytes,
        visit=visit,
        waiting_reason=None,
    )


def survey_folder(folder: ArchiveFolder) -> str | None:
    """Read the campaign folder above a card folder, which names its survey (UC-14 V9.2).

    Args:
        folder: The card folder.

    Returns:
        The name of the top folder's first child on the folder's path, or None at the top.
    """
    return folder.parents[0] if folder.parents else None


def proposed_deployment(
    key: str,
    deployment: DeploymentId | None,
    station: StationId,
    survey_name: str | None,
    cards: Sequence[ArchiveCard],
) -> ArchiveDeploymentProposal:
    """Gather the cards of one deployment of the proposal (UC-14 V9.2).

    Args:
        key: The key she confirms: the deployment's identifier as text, or the station's for a
            deployment to build (MI28).
        deployment: The registered deployment, or None for one new to PACHA.
        station: The station that the folders' names matched.
        survey_name: The survey of a registered deployment, else the campaign folder's name.
        cards: The deployment's cards, in the order of their first photos.

    Returns:
        The proposal; PACHA never creates the survey it proposes (D-655).
    """
    return ArchiveDeploymentProposal(
        key=key,
        deployment=deployment,
        station=station,
        survey_name=survey_name,
        proposed_survey=None,
        cards=tuple(cards),
    )
