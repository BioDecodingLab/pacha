"""The rules of a card's import that need no file, database or clock.

Each rule is a pure function or a small value, so a unit test and a property test can check it
alone (C9 of D-1066). The service reads the card and the views, then asks these rules:

- how the grouping interval cuts a card into sequences, at the import and again later (D-260,
  D-680);
- in which order the camera numbered the card's files (MI16);
- which visit took the card out (D-683);
- which file is the arrival photo (D-1094);
- which grouping interval the preview suggests, and where a card's times jump (UC-14 main.2, E4.1);
- what the readings of a camera's clock say about the time of one file (UC-14 E4, E19, D-1036).
"""

# pylint: disable=too-many-lines  # Every pure rule of an import lives here, apart from files and clocks (C9 of D-1066).

import datetime as dt
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.media.card_files import CardFile
from pacha.shared_kernel.dtos import CardVisit, ClockJump, IntervalSequenceCount
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.identifiers import CardId, DeploymentId, SequenceId, VisitId
from pacha.shared_kernel.records import sequence_opened_by
from pacha.shared_kernel.values import Fingerprint, Interval

GROUPING_INTERVAL_DEFAULT: Final = dt.timedelta(seconds=30)
"""The grouping interval that PACHA proposes, which the coordinator may change (D-260)."""

MINIMUM_FREE_BYTES: Final = 2 * 1024**3
"""The room that an import leaves free: below 2 GB this computer receives no more media.

An operating system reports free space in binary units, so 2 GB is 2 GiB (D-593, UC-14 E8).
"""

INTERVAL_CHART: Final = tuple(
    dt.timedelta(seconds=seconds)
    for seconds in (5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300, 600, 900, 1800, 3600)
)
"""The round grouping intervals whose sequence counts the preview charts, from 5 s to 1 hour.

Each value is about one and a half times the one before, so the chart reads the card on a scale
where a step from 10 s to 15 s weighs as much as one from 10 to 15 minutes (MQ3 in
docs/design/media.md).
"""

# Every visit but a placement takes a card out: a revision or a swap changes the card, and a
# retrieval or a relocation ends the camera's stay (D-683, D-649).
_TAKES_A_CARD_OUT: Final = frozenset(
    {VisitAction.REVISION, VisitAction.RETRIEVAL, VisitAction.SWAP, VisitAction.RELOCATION}
)
_DIGITS: Final = re.compile(r"(\d+)")

_STATION: Final = "{station}"
_REVISION: Final = "{revision}"
_PLACEHOLDER: Final = re.compile(r"(\{station\}|\{revision\})")

# A folder copied inside Drive takes a prefix in the language of whoever copied it, such as
# «Copia de ST03_R1»; the station's code lies after it (UC-14 V9.2).
_COPY_PREFIX: Final = re.compile(r"^copia(?: de)?[ _-]+", re.IGNORECASE)
# A camera that names each file by the month and day it wrote and then a counter that runs across
# the card (MMDDNNNN) is numbered by the counter. The date inside the name cannot give the order:
# a clock that stopped at 1 January 2019 (UC-14 E4) or a card that crosses a new year would sort
# the later files first, and the rules that rest on the numbering (D-664, D-1094) would read them
# as the card's first files or last file.
_DATED_COUNTER: Final = re.compile(r"(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])([0-9]{4})")


@dataclass(frozen=True, slots=True)
class Firing:
    """The time that one medium covers: from its start to its end.

    A still covers one instant, and a clip covers its length (D-260).

    Attributes:
        start: When the firing began, with its time zone.
        end: When it ended, never before the start.
    """

    start: dt.datetime
    end: dt.datetime

    def __post_init__(self) -> None:
        """Refuse an end before the start.

        Raises:
            ValueError: When the end comes before the start.
        """
        if self.end < self.start:
            message = f"a firing cannot end at {self.end} before it starts at {self.start}"
            raise ValueError(message)

    def distance_to(self, other: "Firing") -> dt.timedelta:
        """Measure the gap between two firings, zero when they overlap.

        Args:
            other: The other firing.

        Returns:
            The time from the end of the earlier firing to the start of the later one.
        """
        if other.start > self.end:
            return other.start - self.end
        if self.start > other.end:
            return self.start - other.end
        return dt.timedelta(0)


class SequenceSpans:
    """The time that each sequence of one card covers, which a new file joins by the interval.

    A file joins the sequence whose span lies closest, when the gap is below the grouping
    interval. The gap counts from the end of the previous firing, which is the end of a clip, not
    its start (D-260). A file never joins two sequences: the card's sequences stay as they are
    (UC-14 V1). Each time-lapse photo is a sequence of its own, so it joins none (D-680).
    """

    def __init__(self) -> None:
        """Start with no sequence."""
        self._spans: dict[SequenceId, Firing] = {}

    def __len__(self) -> int:
        """Count the sequences."""
        return len(self._spans)

    def add(self, sequence: SequenceId, firing: Firing) -> None:
        """Widen a sequence's span to cover one more firing, or open the sequence.

        Args:
            sequence: The sequence that holds the firing's medium.
            firing: The medium's firing.
        """
        known = self._spans.get(sequence)
        self._spans[sequence] = (
            firing
            if known is None
            else Firing(min(known.start, firing.start), max(known.end, firing.end))
        )

    def within(self, firing: Firing, interval: dt.timedelta | None) -> SequenceId | None:
        """Find the sequence that a firing falls within.

        Args:
            firing: The firing of the file in hand.
            interval: The grouping interval, or None for a time-lapse card, whose photos never
                group.

        Returns:
            The closest sequence whose gap is below the interval, the earliest one when two lie
            as close; None when no sequence lies near enough, so the file opens a new one.
        """
        if interval is None:
            return None
        # The identifier breaks a tie of gap and start, so every computer picks the same one.
        near = [
            (span.distance_to(firing), span.start, str(sequence), sequence)
            for sequence, span in self._spans.items()
            if span.distance_to(firing) < interval
        ]
        return min(near)[3] if near else None


def cut_firings[K](firings: Mapping[K, Firing], interval: dt.timedelta | None) -> list[list[K]]:
    """Cut the firings of one card into groups of consecutive firings, by the grouping interval.

    The firings go in time order. A firing joins the group before it when its start lies less than
    the interval after the latest end of that group, which counts from the end of the previous
    firing (D-260); a gap equal to the interval opens a new group, as MI2 decides for the import.
    Without an interval, as for a time-lapse card, each firing is a group of its own (D-680). Two
    firings at one time keep the order of their keys' text, so every computer cuts alike. A
    regrouping cuts the card with this rule, and the preview counts its groups (count_sequences).

    Args:
        firings: The firing of each medium, by a key that names the medium, such as its
            identifier.
        interval: The grouping interval, more than 0 seconds, or None.

    Returns:
        The groups in time order, each with its keys in time order.
    """
    ordered = sorted(firings, key=lambda key: (firings[key].start, firings[key].end, str(key)))
    groups: list[list[K]] = []
    end: dt.datetime | None = None
    for key in ordered:
        firing = firings[key]
        if interval is None or end is None or firing.start - end >= interval:
            groups.append([key])
            end = firing.end
        else:
            groups[-1].append(key)
            end = max(end, firing.end)
    return groups


def group_firings(
    card: CardId,
    firings: Iterable[tuple[str, Firing, bool]],
    interval: dt.timedelta | None,
    grouped: Iterable[tuple[SequenceId, Firing, bool]] = (),
) -> dict[SequenceId, list[str]]:
    """Place the card's media that no sequence holds yet, once its last file is recorded.

    The card's sequences keep their media, whose firings only widen the spans that a medium in
    hand may join. A file that a later import adds therefore joins a sequence or opens its own,
    and no two sequences join (UC-14 V1.3, E16.1). The media in hand go in the order of their
    firings, the fingerprint breaking a tie, so every computer that groups one card places them
    alike (MI1, MI2, MI15 and MI19 in docs/design/media.md). A medium marked alone, a time-lapse
    photo or a time that cannot be rebuilt, keeps a sequence of its own that no other medium
    joins (D-680, D-981).

    Args:
        card: The card whose media the firings are.
        firings: Each medium in hand: its fingerprint, its firing and whether it stays alone.
        interval: The grouping interval, or None for a time-lapse card.
        grouped: Each medium that a sequence of the card already holds: that sequence, the
            medium's firing and whether it stays alone.

    Returns:
        The fingerprints of the media in hand that each sequence takes, the first medium first,
        the sequences in the order they take their first medium. A sequence that ``grouped``
        names existed before; every other one opens here, named by its card and first medium.
    """
    spans = SequenceSpans()
    for sequence, firing, alone in grouped:
        if not alone:
            spans.add(sequence, firing)
    groups: dict[SequenceId, list[str]] = {}
    ordered = sorted(firings, key=lambda item: (item[1].start, item[0]))
    for fingerprint, firing, alone in ordered:
        joined = None if alone else spans.within(firing, interval)
        if joined is None:
            # The sequence takes its identifier from its card and first medium, so a tie of two
            # spans picks the same sequence on every computer (MI1).
            joined = sequence_opened_by(card, Fingerprint(fingerprint))
            if not alone:
                spans.add(joined, firing)
        else:
            spans.add(joined, firing)
        groups.setdefault(joined, []).append(fingerprint)
    return groups


def natural_key(path: str) -> tuple[tuple[int, int | str], ...]:
    """Order file paths as a camera numbers them: IMG_9 before IMG_10.

    A file name that holds eight digits as MMDDNNNN, a month, a day and a counter of four digits,
    is the form of the cameras that write the date they took the file and then a counter that runs
    across the card. Such a name compares by its counter first and its date second, so a stopped
    clock or a new year leaves the files in the order the camera took them. The form is read only
    in the file's own name, never in a folder's name. A plain counter of eight digits reads as such
    a date only from 01010000, above a million files, while a season holds up to 390,000 (QA-6),
    so every camera takes this reading (D-1114). A counter that wraps after 9999 repeats in its
    folder, and camera_numbering then orders that folder by the camera's times.

    Args:
        path: A file's path inside the card folder, with «/» between folders.

    Returns:
        A key that compares the digit runs as numbers and the rest as text.
    """
    name_start = path.rfind("/") + 1
    key: list[tuple[int, int | str]] = []
    offset = 0
    for index, part in enumerate(_DIGITS.split(path)):
        if index % 2 == 1:
            key.extend(_digit_key(part, dated=offset >= name_start))
        elif part:
            key.append((1, part.lower()))
        offset += len(part)
    return tuple(key)


def _digit_key(run: str, *, dated: bool) -> list[tuple[int, int]]:
    """Key one run of digits: its number, or the counter and then the date of a dated name.

    Args:
        run: The digits.
        dated: Whether the run lies in a file's own name, where MMDDNNNN may be the camera's form.

    Returns:
        The key parts of the run.
    """
    form = _DATED_COUNTER.fullmatch(run) if dated else None
    if form is None:
        return [(0, int(run))]
    month, day, counter = form.groups()
    return [(0, int(counter)), (0, int(month) * 100 + int(day))]


def wrapped_folders(paths: Iterable[str]) -> frozenset[str]:
    """Find the folders of a card whose camera counter ran past 9999 and started again.

    A camera that names its files MMDDNNNN starts its counter at the card's first file, so two
    names of one folder with the same counter show that the counter wrapped. Only the file's own
    name carries the counter, as natural_key reads it, and a counter repeated in two folders
    shows nothing, since each folder may start its own counter (MI16).

    Args:
        paths: The paths of the card's files inside the card folder, with «/» between folders.

    Returns:
        The folder part of each wrapped folder's paths, «» for the card folder itself.
    """
    seen: set[tuple[str, int]] = set()
    wrapped: set[str] = set()
    for path in paths:
        folder, _, name = path.rpartition("/")
        counter = _counter_of(name)
        if counter is None:
            continue
        if (folder, counter) in seen:
            wrapped.add(folder)
        seen.add((folder, counter))
    return frozenset(wrapped)


def _counter_of(name: str) -> int | None:
    """Give the counter of a file name of the form MMDDNNNN, from its first such run of digits.

    Args:
        name: The file's own name, without its folders.

    Returns:
        The four-digit counter, or None when no run of the name reads as MMDDNNNN.
    """
    for run in _DIGITS.findall(name):
        form = _DATED_COUNTER.fullmatch(run)
        if form is not None:
            return int(form.group(3))
    return None


def camera_numbering(times: Mapping[str, dt.datetime | None]) -> list[str]:
    """Order a card's files as the camera numbered them, by camera time in a wrapped folder.

    Every folder keeps the order of natural_key, except a folder whose counter wrapped. Its
    repeated counters would put the files after the wrap among the earliest ones, so its files
    with a time take that folder's places in the order of their camera times. A file without a
    time keeps its place, and two files of one time keep the order of their names. The camera's
    time is the only order left in such a folder, and a failed clock can break it, so the
    arrival photo rule offers no photo that rests on that order, and plan_times finds no first
    photo or jump in it (MI16, D-1094).

    Args:
        times: The camera time of each file of the card, by its path; None for a file without a
            readable time.

    Returns:
        The paths in the camera's numbering.
    """
    ordered = sorted(times, key=natural_key)
    wrapped = wrapped_folders(ordered)
    timed = {path: time for path, time in times.items() if time is not None}
    places: dict[str, list[int]] = {}
    for place, path in enumerate(ordered):
        folder = path.rpartition("/")[0]
        if folder in wrapped and path in timed:
            places.setdefault(folder, []).append(place)
    for slots in places.values():
        by_time = sorted((ordered[slot] for slot in slots), key=timed.__getitem__)
        for slot, path in zip(slots, by_time, strict=True):
            ordered[slot] = path
    return ordered


def in_camera_numbering(files: Iterable[CardFile]) -> list[CardFile]:
    """Order the files of a card folder in the camera's numbering (camera_numbering).

    Args:
        files: The card's files, in any order, each path once.

    Returns:
        The files in the camera's numbering.
    """
    by_path = {file.file: file for file in files}
    return [by_path[path] for path in camera_numbering({p: f.time for p, f in by_path.items()})]


def first_visit_taking_out(
    first_photo: dt.datetime, visits: Iterable[CardVisit]
) -> CardVisit | None:
    """Pick the visit that took a card out: the first one after the card's first photo.

    The card's station and its first photo give the visit, one card to one visit (D-683, D-651).

    Args:
        first_photo: The time of the card's first photo, with its time zone.
        visits: The visits at the card folder's station.

    Returns:
        The earliest visit at or after the photo that took a card out, or None when none did.
    """
    taking = [
        visit
        for visit in visits
        if visit.action in _TAKES_A_CARD_OUT and visit.moment >= first_photo
    ]
    return min(taking, key=lambda visit: visit.moment, default=None)


@dataclass(frozen=True, slots=True)
class StationVisits:
    """The visits at a card folder's station, with what the archive's rule reads of each camera.

    Attributes:
        visits: Every visit at the station, of every deployment there.
        offsets: The UTC offset of each deployment, at which its visits read a camera's time.
        serials: The serial number of each deployment's camera, or None where the register keeps
            none.
    """

    visits: tuple[CardVisit, ...]
    offsets: Mapping[DeploymentId, dt.timedelta]
    serials: Mapping[DeploymentId, str | None]


def first_visit_of_archive_card(
    first_photo: dt.datetime,
    serial: str | None,
    station: StationVisits,
    held: Collection[VisitId],
) -> CardVisit | None:
    """Pick the visit that took out a card of an archive, or None when PACHA cannot tell.

    Each deployment at the station offers its first visit at or after the card's first photo
    that took a card out (D-683). The photo carries no zone, so each deployment reads it at its
    own offset. The serial in the photo decides first: only the offers of deployments whose
    camera carries it stay, and every offer stays when none does (D-683). Among the offers left,
    a deployment with a visit before the photo had its camera at the station then. When none
    had one, every offer stays, since a card's first photos may precede the recorded placement
    (UC-14 E2). Two or more offers left give no visit, so the coordinator is asked (D-683). One
    visit takes one card, so a pick that already holds a card gives no visit (D-651).

    Args:
        first_photo: The camera time of the card's first photo, without a zone.
        serial: The camera's serial number in the first photo, or None when it carries none.
        station: The visits at the card folder's station.
        held: The visits that already hold a card.

    Returns:
        The visit, or None.
    """
    offers: dict[DeploymentId, CardVisit] = {}
    present: set[DeploymentId] = set()
    for visit in station.visits:
        photo = first_photo.replace(tzinfo=dt.timezone(station.offsets[visit.deployment]))
        if visit.moment < photo:
            present.add(visit.deployment)
        elif visit.action in _TAKES_A_CARD_OUT:
            offer = offers.get(visit.deployment)
            if offer is None or visit.moment < offer.moment:
                offers[visit.deployment] = visit
    # The serial runs before the filter of present cameras, because a photo with a camera's
    # serial proves that camera stood at the station even before its recorded placement (D-683,
    # UC-14 E2). A camera that returns to its station in a later year carries the same serial,
    # so the filter then tells its deployments apart (MI26 of docs/design/media.md).
    cameras = list(offers.values())
    if serial is not None:
        cameras = [
            offer for offer in cameras if station.serials[offer.deployment] == serial
        ] or cameras
    cameras = [offer for offer in cameras if offer.deployment in present] or cameras
    if len(cameras) != 1 or cameras[0].visit in held:
        return None
    return cameras[0]


def name_pattern(pattern: str) -> re.Pattern[str]:
    """Turn a folder name pattern into the expression that reads a folder's name (UC-14 V9.1).

    The pattern writes ``{station}`` where the station's code stands and ``{revision}`` where the
    revision's number stands, and every other character stands for itself. Example: the pattern
    ``{station}_R{revision}`` reads station ST03 and revision 1 from ST03_R1.

    Args:
        pattern: The pattern that the organisation saved.

    Returns:
        The expression, whose group «station» holds the code.

    Raises:
        ValueError: When the pattern does not mark the station once, marks the revision twice or
            holds another brace.
    """
    pieces = _PLACEHOLDER.split(pattern)
    literals = [piece for piece in pieces if piece not in {_STATION, _REVISION}]
    if (
        pieces.count(_STATION) != 1
        or pieces.count(_REVISION) > 1
        or any("{" in piece or "}" in piece for piece in literals)
    ):
        message = f"the pattern {pattern!r} must mark {_STATION} once and {_REVISION} at most once"
        raise ValueError(message)
    parts = {_STATION: "(?P<station>.+?)", _REVISION: "(?P<revision>[0-9]+)"}
    return re.compile("".join(parts.get(piece, re.escape(piece)) for piece in pieces))


def without_copy_prefix(folder_name: str) -> str:
    """Drop the prefix that a copy inside a storage provider adds, such as «Copia de» (UC-14 V9.2).

    Args:
        folder_name: A folder's own name.

    Returns:
        The name without the prefix, or the name itself when it has none.
    """
    return _COPY_PREFIX.sub("", folder_name, count=1)


def station_code_of(folder_name: str, pattern: str) -> str | None:
    """Read the station's code from a folder's name by the organisation's pattern (UC-14 V9.2).

    Args:
        folder_name: A folder's own name, with or without a copy's prefix.
        pattern: The organisation's pattern, such as ``{station}_R{revision}``.

    Returns:
        The code, such as ST03, or None when the name does not follow the pattern.
    """
    match = name_pattern(pattern).fullmatch(without_copy_prefix(folder_name))
    return None if match is None else match.group("station")


def find_arrival_photo(
    files: Sequence[CardFile],
    *,
    control_photo: str | None,
    controls_from_phone: bool,
    tolerance: dt.timedelta,
) -> CardFile | None:
    """Find the photo that the camera took of the team arriving at a visit (D-1094, D-1036).

    The files go in the camera's numbering. Two cases decide the photo:

    1. The control photos came from a phone, so none lies on the card: the photo is the card's
       last file in the numbering.
    2. The control photo lies on the card: the photo is the last file before the control photo,
       unless the team took photos after it corrected the clock. Those files show times within
       the tolerance of the control photo's time, and the arrival photo is the last file before
       them, where the camera's time falls back from a time outside the tolerance.

    Only a step back in time proves such a jump. A step forward looks like a night without
    photos, which every visit has: with the clock right, the team's photos at the visit follow
    the animals' photos of the nights before, and a rule that read each such step as a jump would
    offer an animal's photo at every visit (UC-14 E19). A clock that ran behind and was corrected
    before more photos were taken therefore leaves no jump here; the visit's own answer on the
    clock (D-1036) or the coordinator's pick (UC-14 E4) then gives the evidence.

    A file without a readable time cannot show a jump, so the walk skips it.

    The rule offers no photo when the photo, the control photo or a file that the walk reads lies
    in a folder whose counter wrapped. Such a folder goes by the camera's times, which hide the
    step back that the rule looks for, so the coordinator picks the photo (UC-14 E4, D-1094).

    Args:
        files: The files of the card folder, in any order.
        control_photo: The path of the visit's control photo on the card; None when it lies
            elsewhere.
        controls_from_phone: Whether the visit's control photos came from a phone.
        tolerance: The most that a clock may differ from the visit's time and still count as
            right, 30 minutes by default in the organisation's settings (UC-14 main.2).

    Returns:
        The arrival photo, or None when the rule finds none and the coordinator picks it (UC-14
        E4).
    """
    ordered = in_camera_numbering(files)
    if controls_from_phone:
        found, read = (ordered[-1], ordered[-1:]) if ordered else (None, [])
    else:
        found, read = _last_before_control(ordered, control_photo, tolerance)
    wrapped = wrapped_folders(file.file for file in ordered)
    if any(file.file.rpartition("/")[0] in wrapped for file in read):
        return None
    return found


def _last_before_control(
    ordered: Sequence[CardFile], control_photo: str | None, tolerance: dt.timedelta
) -> tuple[CardFile | None, list[CardFile]]:
    """Walk back from the control photo to the arrival photo, the second case of D-1094.

    Args:
        ordered: The card's files in the camera's numbering.
        control_photo: The path of the visit's control photo on the card, or None.
        tolerance: The most that a clock may differ from the visit's time and count as right.

    Returns:
        The arrival photo or None, with the files whose order decided it: the control photo
        and the files from the one where the walk stopped.
    """
    paths = [file.file for file in ordered]
    if control_photo is None or control_photo not in paths:
        return None, []
    position = paths.index(control_photo)
    control = ordered[position]
    # A file without a readable time cannot show a jump, so only the files with a time count.
    before = [(file, file.time) for file in ordered[:position] if file.time is not None]
    if not before:
        return None, [control]
    last = before[-1][0]
    if control.time is None:
        return last, [last, control]
    for number in range(len(before) - 1, -1, -1):
        file, time = before[number]
        if abs(time - control.time) > tolerance:
            after = before[number + 1][1] if number + 1 < len(before) else control.time
            read = [kept for kept, _ in before[number:]]
            return (file if after < time else last), [*read, control]
    return last, [*(kept for kept, _ in before), control]


class ReadingKind(StrEnum):
    """What a reading of the clock measures at a visit (UC-14 E4.3, D-1036).

    Attributes:
        CONTROL: The control photo, taken after the team corrected the clock, so it shows the
            clock as the team left it.
        ARRIVAL: The clock's error on arrival, which shows the clock as the team found it.
    """

    CONTROL = "Control"
    ARRIVAL = "Arrival"


@dataclass(frozen=True, slots=True)
class ClockReading:
    """One reading of a camera's clock: what a photo showed against the real time.

    Attributes:
        camera_time: The time the camera wrote on the photo, with the deployment's offset.
        error: The camera's time minus the real time; positive when the clock ran ahead.
        kind: Whether the reading is a visit's control photo or its error on arrival.
        file: The path of the card's file that the reading names, so that only that file takes
            the reading's error; None when the reading has no file on this card, such as a control
            photo of an earlier card or a visit's own answer.
    """

    camera_time: dt.datetime
    error: dt.timedelta
    kind: ReadingKind
    file: str | None = None

    @property
    def real_time(self) -> dt.datetime:
        """The real time of the photo, which orders the readings in the order of the visits."""
        return self.camera_time - self.error


@dataclass(frozen=True, slots=True)
class TimeCorrection:
    """What the readings of a camera's clock do to the time of one file.

    Attributes:
        shift: The amount to add to the camera's time; the opposite of the clock's error.
        confirmed: Whether the readings place the time: a reading names the file, or a pair of
            readings with one same error, or a jump between two errors, covers it (UC-14 E4.3).
        unrecoverable: Whether the clock failed in a span where the moment of the failure is
            unknown, so the time stays the camera's and cannot be rebuilt (UC-14 E4.3, D-981).
    """

    shift: dt.timedelta = dt.timedelta(0)
    confirmed: bool = False
    unrecoverable: bool = False


@dataclass(frozen=True, slots=True)
class TimePlan:
    """What the readings decide for each file of a card, found once for the whole card.

    Attributes:
        corrections: The correction of each file that a reading or a pair of readings reaches,
            by the file's path; any other file is absent and stays as the camera wrote it.
        first_photos: The paths of the card's first photos, whose times are right (D-664).
    """

    corrections: Mapping[str, TimeCorrection]
    first_photos: frozenset[str]

    def correction_of(self, path: str) -> TimeCorrection:
        """Give the correction of one file.

        Args:
            path: The file's path inside the card folder.

        Returns:
            The correction, or no correction for a file that no reading reaches.
        """
        return self.corrections.get(path, TimeCorrection())


def plan_times(
    camera_times: Mapping[str, dt.datetime | None], readings: Sequence[ClockReading]
) -> TimePlan:
    """Decide the correction of every file of a card from the readings of its clock (UC-14 E4.3).

    The readings go in the order of the visits, which their real times give, never in the order
    of the camera's times, since a failed clock breaks that order. A file that a reading names
    takes that reading's error. A pair is a visit's control photo and the clock's error on
    arrival at the next visit; where no error on arrival exists, the next control photo closes
    the pair. The files that lie between the two readings of a pair, in the camera's numbering,
    follow one of these rules:

    1. Both readings show one error: the files move by it.
    2. The errors differ, so the clock failed between them. The jump is the one step between two
       files that only a failure explains, and the files before it move by the earlier error. The
       files after it move by the later error when their times run on to the later reading, and
       otherwise keep the camera's times, marked unrecoverable.
    3. No single step explains the failure, so the moment of the failure is unknown: the span keeps
       the camera's times and is marked unrecoverable.
    4. The errors differ, and a reading or a file between the two lies in a folder whose counter
       wrapped. That folder goes by the camera's times, which show no step back, so a span that
       holds its files is unrecoverable. A stopped clock also dates the folder's photos before
       its first reading, outside every span, so every file of the folder that no reading and no
       pair with one error confirms keeps the camera's time, marked unrecoverable. The
       coordinator then corrects them as UC-14 E4 lets her.

    A file that no pair covers stays as the camera wrote it.

    Args:
        camera_times: The camera time of every file of the card, by its path; None for a file
            without a readable time, which takes no correction but still shows a wrapped counter.
        readings: The readings of the card's clock, in any order.

    Returns:
        The plan: the corrections and the card's first photos.
    """
    numbering = camera_numbering(camera_times)
    wrapped = wrapped_folders(numbering)
    times = {path: time for path, time in camera_times.items() if time is not None}
    paths = [path for path in numbering if path in times]
    index = {path: position for position, path in enumerate(paths)}
    ordered = sorted(readings, key=lambda r: (r.real_time, r.kind is ReadingKind.CONTROL))
    positions = _positions(ordered, index, len(paths))
    corrections, failed = _pair_spans(ordered, positions, paths, times, wrapped)
    # Rule 4: in a wrapped folder that a failed clock reached, the camera's times cannot tell
    # which files the failure dated, so only a reading or a pair with one error confirms a file
    # there, and the coordinator corrects the rest (MI16, D-1094).
    for path in paths:
        if (
            path.rpartition("/")[0] in failed
            and not corrections.get(path, TimeCorrection()).confirmed
        ):
            corrections[path] = TimeCorrection(unrecoverable=True)
    for reading in ordered:
        if reading.file is not None and reading.file in index:
            corrections[reading.file] = TimeCorrection(shift=-reading.error, confirmed=True)
    return TimePlan(corrections, _first_photos(paths, times, readings, wrapped))


def _pair_spans(
    ordered: Sequence[ClockReading],
    positions: Mapping[ClockReading, int],
    paths: Sequence[str],
    times: Mapping[str, dt.datetime],
    wrapped: frozenset[str],
) -> tuple[dict[str, TimeCorrection], set[str]]:
    """Correct the files between the two readings of each pair, by rules 1 to 4 of plan_times.

    Args:
        ordered: The readings in the order of the visits.
        positions: The position of each reading in the numbering (_positions).
        paths: The paths of the files with a time, in the camera's numbering.
        times: The camera time of each of those files, by its path.
        wrapped: The card's folders whose counter wrapped (wrapped_folders).

    Returns:
        The correction of each file between a pair's readings, by its path, and the wrapped
        folders that a pair of two errors reaches.
    """
    folders = [path.rpartition("/")[0] for path in paths]
    numbered_times = [times[path] for path in paths]
    corrections: dict[str, TimeCorrection] = {}
    failed: set[str] = set()
    for earlier, later in _pairs(ordered):
        start, end = positions[earlier], positions[later]
        if earlier.error != later.error:
            failed |= _folders_reached(start, end, folders) & wrapped
        span = _span_between(
            (start, earlier),
            (end, later),
            numbered_times,
            by_counter=not (set(folders[start + 1 : end]) & wrapped),
        )
        corrections.update((paths[position], correction) for position, correction in span.items())
    return corrections, failed


def _folders_reached(start: int, end: int, folders: Sequence[str]) -> set[str]:
    """Give the folders of the files from one reading's position to the other's, both included.

    A wrapped folder orders its files by the camera's times, so a reading whose photo a failed
    clock dated can sit before the earlier reading; the range therefore runs from the lower
    position to the higher one.

    Args:
        start: The earlier reading's position in the numbering; -1 before the first file.
        end: The later reading's position; the number of files after the last file.
        folders: The folder of each file with a time, in the camera's numbering.

    Returns:
        The folders that the pair reaches.
    """
    low, high = max(min(start, end), 0), min(max(start, end), len(folders) - 1)
    return set(folders[low : high + 1])


def _positions(
    ordered: Sequence[ClockReading], index: Mapping[str, int], files: int
) -> dict[ClockReading, int]:
    """Place each reading in the camera's numbering: the index of the file it names, else an edge.

    A control photo without a file of this card, such as one of an earlier card, sits before the
    card when no reading names a file earlier in the order of the visits, and after it otherwise.
    An error on arrival without a photo sits just before the next reading that names a file, which
    is the same visit's control photo, taken minutes after the team arrived; with none after it,
    the error belongs to the visit that took the card out, so it sits after the card.

    Args:
        ordered: The readings in the order of the visits.
        index: The position of each file of the card, by its path.
        files: The number of files of the card.

    Returns:
        The position of each reading; -1 is before the first file and ``files`` after the last.
    """
    positions: dict[ClockReading, int] = {}
    for number, reading in enumerate(ordered):
        if reading.file is not None and reading.file in index:
            positions[reading] = index[reading.file]
            continue
        later = next(
            (r.file for r in ordered[number + 1 :] if r.file is not None and r.file in index), None
        )
        named_before = any(r.file is not None and r.file in index for r in ordered[:number])
        if reading.kind is ReadingKind.ARRIVAL:
            positions[reading] = files if later is None else index[later]
        else:
            positions[reading] = files if named_before else -1
    return positions


def _pairs(ordered: Sequence[ClockReading]) -> list[tuple[ClockReading, ClockReading]]:
    """Pair each control photo with the error on arrival at the next visit, else its control photo.

    Args:
        ordered: The readings in the order of the visits.

    Returns:
        The pairs, each as the earlier reading and the later one.
    """
    pairs: list[tuple[ClockReading, ClockReading]] = []
    opened: ClockReading | None = None
    for reading in ordered:
        if reading.kind is ReadingKind.ARRIVAL:
            if opened is not None:
                pairs.append((opened, reading))
                opened = None
        else:
            if opened is not None:
                pairs.append((opened, reading))
            opened = reading
    return pairs


def _span_between(
    start: tuple[int, ClockReading],
    end: tuple[int, ClockReading],
    times: Sequence[dt.datetime],
    *,
    by_counter: bool,
) -> dict[int, TimeCorrection]:
    """Correct the files strictly between two readings, by the position of each in the numbering.

    Args:
        start: The earlier reading with its position in the numbering.
        end: The later reading with its position.
        times: The camera time of every file, in the camera's numbering.
        by_counter: Whether the camera's counter orders the files between the readings; False
            when one of them lies in a wrapped folder, whose order of camera times shows no jump,
            so two different errors leave the span unrecoverable (rule 4 of plan_times).

    Returns:
        The correction of each position between the two readings.
    """
    (first, earlier), (last, later) = start, end
    between = range(first + 1, min(last, len(times)))
    if not between:
        return {}
    if earlier.error == later.error:
        return {i: TimeCorrection(shift=-earlier.error, confirmed=True) for i in between}
    chain = [earlier.camera_time, *(times[i] for i in between), later.camera_time]
    jump = _jump(chain, later.error - earlier.error) if by_counter else None
    if jump is None:
        return {i: TimeCorrection(unrecoverable=True) for i in between}
    # chain[k] is the file at position first + k, so the jump leaves the files before it with the
    # earlier error and the files from it to the later reading with the later error.
    runs_on = chain[jump] < chain[-1]
    result: dict[int, TimeCorrection] = {}
    for i in between:
        if i - first < jump:
            result[i] = TimeCorrection(shift=-earlier.error, confirmed=True)
        elif runs_on:
            result[i] = TimeCorrection(shift=-later.error, confirmed=True)
        else:
            result[i] = TimeCorrection(unrecoverable=True)
    return result


def _jump(chain: Sequence[dt.datetime], change: dt.timedelta) -> int | None:
    """Find the step between two times that only a change of the clock's error explains.

    A step is the time from one file to the next. Real time never runs back, so a step explains
    the change only when it is at least the change, which leaves a gap of zero or more real time.
    When the clock fell behind, only a step back in time can come from the failure, because an
    ordinary step never goes back. When it ran ahead, every ordinary step is forward, so the
    candidates are the steps at least as long as the change. One candidate is the jump; none or
    several leave the moment of the failure unknown.

    Args:
        chain: The times from the earlier reading, through the files, to the later reading.
        change: The later error minus the earlier error; never zero.

    Returns:
        The position in the chain of the first time after the jump, or None when no single step
        explains the failure.
    """
    steps = [chain[k] - chain[k - 1] for k in range(1, len(chain))]
    zero = dt.timedelta(0)
    candidates = [
        k
        for k, step in enumerate(steps, start=1)
        if step >= change and (step < zero if change < zero else True)
    ]
    return candidates[0] if len(candidates) == 1 else None


def _first_photos(
    paths: Sequence[str],
    camera_times: Mapping[str, dt.datetime],
    readings: Sequence[ClockReading],
    wrapped: frozenset[str],
) -> frozenset[str]:
    """Find the card's first photos: its earliest files in the camera's numbering (D-664).

    The first photos are right. They end before the first file whose time falls back in time,
    which only a failed clock explains, and before the first file that a reading shows with an
    error. They also end before the first file of a folder whose counter wrapped: that folder
    goes by the camera's times, which never fall back, so a stopped clock there would pass for
    right (MI16, UC-14 E4).

    Args:
        paths: The paths of the files with a time, in the camera's numbering.
        camera_times: The camera time of each of those files, by its path.
        readings: The readings of the card's clock.
        wrapped: The card's folders whose counter wrapped (wrapped_folders).

    Returns:
        The paths of the first photos.
    """
    wrong = {r.file for r in readings if r.file is not None and r.error != dt.timedelta(0)}
    first: set[str] = set()
    previous: dt.datetime | None = None
    for path in paths:
        time = camera_times[path]
        if path in wrong or path.rpartition("/")[0] in wrapped:
            break
        if previous is not None and time < previous:
            break
        first.add(path)
        previous = time
    return frozenset(first)


def count_sequences(firings: Sequence[Firing], interval: dt.timedelta | None) -> int:
    """Count the sequences that a grouping interval makes of a card's firings (D-260, D-680).

    The count is the number of groups that cut_firings makes, so the preview and a regrouping
    keep one copy of the rule and cannot drift apart if D-260's gap changes.

    Args:
        firings: The firings of the files that group, in any order.
        interval: The grouping interval, or None for time-lapse photos, which never group.

    Returns:
        The number of sequences.
    """
    return len(cut_firings(dict(enumerate(firings)), interval))


def chart_intervals(firings: Sequence[Firing], alone: int) -> tuple[IntervalSequenceCount, ...]:
    """Give the sequence count of a card at each round interval of the chart (UC-14 main.2).

    Each count adds the files that make a sequence each at every interval, so the chart gives
    the count of the preview at the interval she typed.

    Args:
        firings: The firings of the files that group.
        alone: The number of files that never group, such as those whose time cannot be
            rebuilt (MI15 in docs/design/media.md).

    Returns:
        One count per value of INTERVAL_CHART, in its order.
    """
    return tuple(
        IntervalSequenceCount(
            grouping_interval=i, sequence_count=count_sequences(firings, i) + alone
        )
        for i in INTERVAL_CHART
    )


def suggest_interval(chart: Sequence[IntervalSequenceCount]) -> dt.timedelta | None:
    """Suggest a round interval inside the widest stretch where the sequence count holds.

    The stretch is the longest run of neighbouring values of the chart with one same count. The
    suggestion is the run's middle value, the lower one of two, so a small error in the
    interval leaves the card's sequences as they are (UC-14 main.2, MQ3 in docs/design/media.md).
    The first such run wins a tie.

    Args:
        chart: The sequence counts, in the order of their intervals.

    Returns:
        The suggested interval, or None for an empty chart.
    """
    if not chart:
        return None
    best_start, best_end, start = 0, 0, 0
    for end in range(1, len(chart) + 1):
        if end == len(chart) or chart[end].sequence_count != chart[start].sequence_count:
            if end - start > best_end - best_start:
                best_start, best_end = start, end
            start = end
    return chart[(best_start + best_end - 1) // 2].grouping_interval


def clock_jumps(times: Sequence[dt.datetime], period: Interval[dt.datetime]) -> list[ClockJump]:
    """Find where a card's times jump back or leave the deployment's period (UC-14 E4.1).

    The stretches come from ``jumped_stretches``, so the clock check and the archive's waiting
    cards read one rule (MQ5 and MQ15 in docs/design/media.md).

    Args:
        times: The camera time of each file, with its time zone, in the camera's numbering.
        period: The deployment's period; an open end holds every later time.

    Returns:
        One jump per such stretch, with its first time, its number of files and whether it lies
        outside the period.
    """
    return [
        ClockJump(
            first_time_after_jump=times[stretch.start],
            file_count=len(stretch),
            leaves_period=not _within(times[stretch.start], period),
        )
        for stretch in jumped_stretches(times, period)
    ]


def jumped_stretches(times: Sequence[dt.datetime], period: Interval[dt.datetime]) -> list[range]:
    """Give the positions of the files of each stretch where a card's times jump (UC-14 E4.1).

    The times go in the camera's numbering. A stretch of files starts at the card's first file,
    at each step back in time and at each step across the period's edge. A jump is a stretch
    that a step back opens or that lies outside the period. A step forward inside the period
    opens nothing, since a night without photos looks the same (MI11).

    Args:
        times: The camera time of each file, with its time zone, in the camera's numbering.
        period: The deployment's period; an open end holds every later time.

    Returns:
        The positions of each jump's files, in the order of the numbering.
    """
    starts: list[tuple[int, bool]] = []
    for position, moment in enumerate(times):
        back = position > 0 and moment < times[position - 1]
        crossed = position > 0 and _within(moment, period) != _within(times[position - 1], period)
        if position == 0 or back or crossed:
            starts.append((position, back))
    stretches = []
    for number, (first, back) in enumerate(starts):
        last = starts[number + 1][0] if number + 1 < len(starts) else len(times)
        if back or not _within(times[first], period):
            stretches.append(range(first, last))
    return stretches


def _within(moment: dt.datetime, period: Interval[dt.datetime]) -> bool:
    """Tell whether a time lies inside a period whose open end holds every later time."""
    return moment >= period.start and (period.end is None or moment <= period.end)
