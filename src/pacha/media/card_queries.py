"""The rules that shape what the import screen reads before, during and after a card's import.

Each rule takes what the service read from the card folder, the module's file and the views, and
changes nothing, so a unit test checks it alone (C9 of D-1066). The service's queries of UC-14
call them: the preview, the clock check, the arrival photo question and the lists of files that
need the coordinator's answer.
"""

import datetime as dt
from collections import Counter
from collections.abc import Iterable, Sequence
from typing import Final

from pacha.media.card_files import CameraTags, CardFile
from pacha.media.card_import import ImportRun
from pacha.media.rules import Firing, chart_intervals, count_sequences
from pacha.shared_kernel.dtos import (
    CameraMetadataProposal,
    CardImportConfirmation,
    CardImportRequest,
    CardVisit,
    FileView,
    IntervalSequenceCount,
    MetadataWarning,
)
from pacha.shared_kernel.enumerations import (
    CameraMetadataField,
    FileProblem,
    MediaKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import VisitId
from pacha.shared_kernel.values import Interval

MEASURES_CLOCK_ON_ARRIVAL: Final = frozenset({VisitAction.REVISION, VisitAction.RETRIEVAL})
"""The visits whose clock error on arrival the preview shows: those that revised or retrieved
the camera (UC-14 main.2, D-1036)."""


def confirmation_of(request: CardImportRequest, visit: VisitId) -> CardImportConfirmation:
    """Read a preview's request as the confirmation that the import would receive.

    The preview and the import then share one reading of the card, so the preview shows what
    the import records (UC-14 main.2, main.3).

    Args:
        request: What the coordinator gave so far.
        visit: The visit that the preview found for the card.

    Returns:
        The confirmation, with no camera details and no choice for files without a time yet.
    """
    return CardImportConfirmation(
        card_folder=request.card_folder,
        visit=visit,
        grouping_interval=request.grouping_interval,
        time_lapse=request.time_lapse,
        camera_details=None,
        excluded_files=request.excluded_files,
        file_placements=request.file_placements,
        control_photo_times=request.control_photo_times,
        arrival_photo_answers=request.arrival_photo_answers,
        files_without_time=None,
    )


def listed(file: CardFile, problem: FileProblem) -> FileView:
    """Give a file as the import screen's lists show it, with the reason it is listed.

    Args:
        file: A file of the card folder.
        problem: Why the list holds the file.

    Returns:
        The file's path, name, size, camera time and the reason.
    """
    return file.file_view().model_copy(update={"problem": problem})


def corrected_time(file: CardFile, run: ImportRun) -> dt.datetime:
    """Give the time that the import would record for a file, after the clock's correction.

    Args:
        file: A file of the card folder.
        run: The reading of the card.

    Returns:
        The camera time with the deployment's offset, moved by the clock's error (UC-14 E4.3).
    """
    return run.camera_time(file) + run.clock_error(file)


def inside(moment: dt.datetime, period: Interval[dt.datetime]) -> bool:
    """Tell whether a time lies in a deployment's period; an open end holds every later time.

    Args:
        moment: The time, with its zone.
        period: The deployment's period.

    Returns:
        True when the time lies from the start to the end, both included.
    """
    return moment >= period.start and (period.end is None or moment <= period.end)


def outside_period(
    files: Iterable[CardFile], run: ImportRun, period: Interval[dt.datetime]
) -> list[CardFile]:
    """Keep the files whose confirmed time lies outside a deployment's period (UC-14 E2.1).

    Only a confirmed time counts, since a wrong clock's time says nothing of the period
    (D-685). The time is the one the import would record, so a corrected clock moves its files
    back inside (UC-14 E4).

    Args:
        files: Files of the card folder.
        run: The reading of the card.
        period: The deployment's period.

    Returns:
        The files outside the period, in the order given.
    """
    return [
        file
        for file in files
        if file.time is not None
        and run.time_marks(file).time_confirmed
        and not inside(corrected_time(file, run), period)
    ]


def sequence_count(files: Sequence[CardFile], run: ImportRun, interval: dt.timedelta | None) -> int:
    """Count the sequences that the import would make of the files with an interval (D-260).

    A file whose time cannot be rebuilt, and every time-lapse photo, is a sequence of its own,
    as the import groups them (MI15 in docs/design/media.md, D-680).

    Args:
        files: The files that the import would record.
        run: The reading of the card.
        interval: The grouping interval, or None for time-lapse photos.

    Returns:
        The number of sequences.
    """
    firings, alone = _grouping(files, run)
    return count_sequences(firings, interval) + alone


def interval_chart(files: Sequence[CardFile], run: ImportRun) -> tuple[IntervalSequenceCount, ...]:
    """Count the sequences that the import would make of the files at each interval of the chart.

    The chart groups the files as sequence_count does, so both give one count at one interval
    (UC-14 main.2).

    Args:
        files: The files that the import would record.
        run: The reading of the card.

    Returns:
        One count per value of INTERVAL_CHART, in its order.
    """
    firings, alone = _grouping(files, run)
    return chart_intervals(firings, alone)


def _grouping(files: Sequence[CardFile], run: ImportRun) -> tuple[list[Firing], int]:
    """Split the files into the firings that group and the number that stand alone (MI15)."""
    marks = [(file, run.time_marks(file).time_unrecoverable) for file in files]
    firings = [firing_of(file, run) for file, unrecoverable in marks if not unrecoverable]
    return firings, len(marks) - len(firings)


def firing_of(file: CardFile, run: ImportRun) -> Firing:
    """Give the time that a file covers once corrected: a still's instant, or a clip's length.

    Args:
        file: A file of the card folder.
        run: The reading of the card.

    Returns:
        The firing, whose gap to the next one the grouping interval judges (D-260).
    """
    start = corrected_time(file, run)
    duration = file.reading.duration if file.reading.kind is MediaKind.CLIP else None
    return Firing(start, start + (duration or dt.timedelta(0)))


def _photos_value(files: Iterable[CardFile], field: CameraMetadataField) -> str | None:
    """Give the value of a camera field that most of the files carry, or None when none does."""
    values = Counter(
        value for file in files if (value := _tag(file.reading.camera, field)) is not None
    )
    # The earliest name breaks a tie, so every computer proposes the same value.
    ranked = sorted(values.items(), key=lambda item: (-item[1], item[0]))
    return ranked[0][0] if ranked else None


def _tag(tags: CameraTags, field: CameraMetadataField) -> str | None:
    """Read one field of a camera's tags."""
    match field:
        case CameraMetadataField.MAKE:
            return tags.make
        case CameraMetadataField.MODEL:
            return tags.model
        case CameraMetadataField.SERIAL_NUMBER:
            return tags.serial_number


def camera_proposal(files: Iterable[CardFile], record: CameraTags) -> CameraMetadataProposal | None:
    """Propose the camera's make, model and serial from the photos where its record lacks them.

    Each field takes the value that most photos carry, and only where the camera record leaves
    the field empty (UC-14 main.2, UC-12 V6).

    Args:
        files: The files of the card folder.
        record: The camera record of the visit's deployment.

    Returns:
        The proposal, or None when the record lacks nothing that the photos give.
    """
    kept = list(files)
    proposed = {
        field: _photos_value(kept, field) if _tag(record, field) is None else None
        for field in CameraMetadataField
    }
    if all(value is None for value in proposed.values()):
        return None
    return CameraMetadataProposal(
        make=proposed[CameraMetadataField.MAKE],
        model=proposed[CameraMetadataField.MODEL],
        serial_number=proposed[CameraMetadataField.SERIAL_NUMBER],
    )


def metadata_warnings(files: Iterable[CardFile], record: CameraTags) -> tuple[MetadataWarning, ...]:
    """Name the camera fields where most photos disagree with the camera record (UC-14 main.2).

    Args:
        files: The files of the card folder.
        record: The camera record of the visit's deployment.

    Returns:
        One warning per field that the record fills and the photos give otherwise.
    """
    kept = list(files)
    warnings = []
    for field in CameraMetadataField:
        recorded, in_photos = _tag(record, field), _photos_value(kept, field)
        if recorded is not None and in_photos is not None and in_photos != recorded:
            warnings.append(MetadataWarning(field=field, recorded=recorded, in_photos=in_photos))
    return tuple(warnings)


def from_other_camera(files: Iterable[CardFile], record: CameraTags) -> list[CardFile]:
    """Keep the files whose camera serial differs from the deployment camera's (UC-14 E7.1).

    A file without a serial, or a camera record without one, tells nothing, so the file stays.

    Args:
        files: The files of the card folder.
        record: The camera record of the deployment.

    Returns:
        The files that another camera took, in the order given.
    """
    serial = record.serial_number
    return [
        file
        for file in files
        if serial is not None
        and file.reading.camera.serial_number is not None
        and file.reading.camera.serial_number != serial
    ]


def same_name_groups(files: Iterable[CardFile]) -> list[tuple[str, list[CardFile]]]:
    """Group the files that share a name, as a camera that restarts its numbering leaves them.

    Args:
        files: The files of the card folder.

    Returns:
        Each shared name with its files, in the order of the names' first files (UC-14 E10.1).
    """
    groups: dict[str, list[CardFile]] = {}
    for file in files:
        groups.setdefault(file.file_name, []).append(file)
    return [(name, group) for name, group in groups.items() if len(group) > 1]


def ordered_candidates(
    visits: Iterable[tuple[CardVisit, dt.datetime, str]],
) -> list[CardVisit]:
    """Order the visits that may have taken a card out: the first one after the first photo first.

    Every visit but a placement takes a card out (D-683). A visit counts when it came at or after
    the card's first photo, read in the visit's own offset. The camera serial breaks a tie of
    two visits at one moment, as two cameras of one station give (D-664, UC-14 main.2).

    Args:
        visits: Each visit with the card's first photo in the offset of the visit's deployment
            and its camera's serial, empty when the record has none.

    Returns:
        The visits that took a card out, the earliest first.
    """
    taking = [
        (visit.moment, serial, visit)
        for visit, first_photo, serial in visits
        if visit.action is not VisitAction.PLACEMENT and visit.moment >= first_photo
    ]
    return [visit for _, _, visit in sorted(taking, key=lambda item: (item[0], item[1]))]
