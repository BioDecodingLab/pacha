"""What one import of a card decides for each file, from what the coordinator confirmed.

The service reads the card folder, the visit, the deployment and the media that PACHA already
holds, then builds one ``ImportRun``. The run answers every question that depends on the file in
hand and on nothing else: which files are new, where each belongs, what the camera's clock did to
its time and what its time deserves to be called (UC-14 main.3, E2, E4, E5, E19). The run reads
no file and writes no row, so a unit test checks each answer alone.
"""

import datetime as dt
from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath

from pacha.media.card_files import CardFile
from pacha.media.domain import Card, TimeMarks
from pacha.media.rules import ClockReading, ReadingKind, TimePlan, plan_times
from pacha.shared_kernel.dtos import CardImportConfirmation, CardVisit
from pacha.shared_kernel.enumerations import FileProblem, FilesWithoutTimeChoice
from pacha.shared_kernel.identifiers import DeploymentId, PersonId
from pacha.shared_kernel.views import Deployment, Visit


def folder_label(card_folder: str) -> str:
    """Name the card that a folder holds: the folder's own name, such as CAM03_R4 (C36, TC-11).

    Args:
        card_folder: The card folder's path.

    Returns:
        The folder's name.

    Raises:
        ValueError: When the folder has no name of its own, such as a drive root, since the store
            keeps one folder per card and two cards would share it (MR9 in docs/design/media.md).
    """
    name = PurePath(card_folder).name
    if name in {"", ".", ".."}:
        message = f"{card_folder} has no name of its own to name its card"
        raise ValueError(message)
    return name


def select_new_files(
    files: Iterable[CardFile],
    confirmation: CardImportConfirmation,
    recorded: Collection[str],
) -> list[CardFile]:
    """Keep the files that the import has still to record (UC-14 main.4, E5.2, E16.1, V1.3).

    A file stays out when the coordinator excluded it, when a medium already has its fingerprint,
    or when it has no readable time and she chose to leave such files out. Two files of one card
    with the same fingerprint are one medium, since the fingerprint names the medium (D-584); the
    first one in the camera's numbering stays.

    Args:
        files: Every file of the card folder.
        confirmation: What the coordinator confirmed.
        recorded: The fingerprints that a medium of any card already has.

    Returns:
        The new files, in the order they came.
    """
    seen: set[str] = set()
    kept: list[CardFile] = []
    for file in files:
        fingerprint = str(file.fingerprint)
        leaves_out = (
            file.problem is FileProblem.NO_READABLE_TIME
            and confirmation.files_without_time is FilesWithoutTimeChoice.LEAVE_OUT
        )
        if (
            fingerprint in confirmation.excluded_files
            or fingerprint in recorded
            or fingerprint in seen
            or leaves_out
        ):
            continue
        seen.add(fingerprint)
        kept.append(file)
    return kept


def clock_readings(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each reading has its own source.
    *,
    confirmation: CardImportConfirmation,
    camera_times: Mapping[str, dt.datetime],
    known_media: Mapping[str, dt.datetime],
    visits: Sequence[Visit],
    visit_moments: Mapping[str, dt.datetime],
    offset: dt.timedelta,
) -> list[ClockReading]:
    """Gather the readings of the camera's clock that the coordinator and the visits give.

    A reading compares the time the camera wrote on a photo with the real time (D-1036). A reading
    names the file of its photo when that file lies on this card, so that only that file takes the
    reading's error:

    1. A control photo with a real time that she typed from the field form (UC-14 E4.2).
    2. An arrival photo that she says shows the team arriving, against the visit's time (E19.3).
    3. A visit's own answer on the clock, which gives the error on arrival and names no file
       (D-1036).

    Args:
        confirmation: What the coordinator confirmed.
        camera_times: The camera time of each file of the card, by the file's path.
        known_media: The camera time of each medium that PACHA holds, by its identifier's text,
            for a control photo given by identifier.
        visits: Every visit of the deployment.
        visit_moments: The time of each visit that an arrival photo answer names, by the visit's
            identifier's text.
        offset: The deployment's UTC offset, which the typed times lack.

    Returns:
        The readings, in no order.
    """
    readings: list[ClockReading] = []
    for control in confirmation.control_photo_times:
        if control.real_time is None:
            continue
        name = str(control.control_photo)
        on_card = name in camera_times
        shown = camera_times[name] if on_card else known_media.get(name)
        if shown is not None:
            error = shown - with_offset(control.real_time, offset)
            readings.append(
                ClockReading(shown, error, ReadingKind.CONTROL, name if on_card else None)
            )
    for answer in confirmation.arrival_photo_answers:
        shown = camera_times.get(answer.arrival_photo)
        moment = visit_moments.get(str(answer.visit))
        if answer.shows_team_arriving and shown is not None and moment is not None:
            readings.append(
                ClockReading(shown, shown - moment, ReadingKind.ARRIVAL, answer.arrival_photo)
            )
    readings.extend(visit_readings(visits))
    return readings


def visit_readings(visits: Iterable[Visit]) -> list[ClockReading]:
    """Give the error on arrival that each visit's own answer on the clock records (D-1036).

    Args:
        visits: Every visit of the deployment.

    Returns:
        One reading for each visit that answers, which names no file.
    """
    return [
        ClockReading(
            visit.moment + visit.clock_offset_on_arrival,
            visit.clock_offset_on_arrival,
            ReadingKind.ARRIVAL,
        )
        for visit in visits
        if visit.clock_offset_on_arrival is not None
    ]


def with_offset(moment: dt.datetime, offset: dt.timedelta) -> dt.datetime:
    """Read a typed time in the deployment's offset when it carries no zone.

    Args:
        moment: The time she typed from the field form.
        offset: The deployment's UTC offset.

    Returns:
        The time with a zone.
    """
    if moment.utcoffset() is not None:
        return moment
    return moment.replace(tzinfo=dt.timezone(offset))


def clocks_disagree(visits: Iterable[Visit], readings: Iterable[ClockReading]) -> bool:
    """Tell whether anything shows the camera's clock wrong, so that a later photo needs a reading.

    The card's times count as confirmed only when no control photo disagrees with its visit's
    typed time, no visit's answer says the clock was wrong and no arrival photo shows an error
    (UC-14 main.2, D-664, D-1036). A visit carries the first two as marks, and the readings carry
    a control photo or an arrival photo that the coordinator gave with its real time.

    Args:
        visits: Every visit of the deployment.
        readings: The readings of the camera's clock.

    Returns:
        True when a visit's mark or a reading's error shows a wrong clock.
    """
    return any(v.clock_disagrees or v.clock_found_wrong for v in visits) or any(
        r.error != dt.timedelta(0) for r in readings
    )


@dataclass(frozen=True)
class ImportRun:  # pylint: disable=too-many-instance-attributes  # One field per thing it read.
    """Everything that one import of a card decided before it copied its first file.

    Attributes:
        coordinator: The coordinator who imports.
        label: The card's name, from its folder.
        card_folder: The card folder's path.
        confirmation: What the coordinator confirmed.
        visit: The visit that took the card out.
        deployment: The deployment of that visit.
        card: The card that an earlier import made; None when this import makes it.
        new_files: The files to record, in the order they came.
        card_files: Every file of the card folder, in any order, which gives the camera's
            numbering: a pair of readings corrects the files between its two photos, and the first
            photos are the earliest files in that numbering.
        readings: The readings of the camera's clock.
        disagreement: Whether a control photo, a visit's answer or an arrival photo disagrees with
            the camera's time, so that a later photo's time needs a correction before it counts
            (D-664, D-911, D-1036).
        setup_files: The paths of the files that PACHA marks as camera setup files.
    """

    coordinator: PersonId
    label: str
    card_folder: str
    confirmation: CardImportConfirmation
    visit: CardVisit
    deployment: Deployment
    card: Card | None
    new_files: tuple[CardFile, ...]
    card_files: tuple[CardFile, ...]
    readings: tuple[ClockReading, ...]
    disagreement: bool
    setup_files: frozenset[str]

    @cached_property
    def _plan(self) -> TimePlan:
        """What the readings decide for each file; found once, since it reads the whole card."""
        # A file without a time takes no correction, yet its name still shows a counter that
        # wrapped, so the plan reads every file of the card in the numbering that the arrival
        # photo rule reads (MI16, D-1094).
        times = {
            file.file: self.camera_time(file) if file.time is not None else None
            for file in self.card_files
        }
        return plan_times(times, self.readings)

    @property
    def offset(self) -> dt.timezone:
        """The deployment's UTC offset as a zone; PACHA stores each time with it (QA-7)."""
        return dt.timezone(self.deployment.utc_offset)

    def camera_time(self, file: CardFile) -> dt.datetime:
        """Give the time the camera wrote, or the file system's date for a file without one.

        A file without a readable time reaches the import only when the coordinator chose to
        import such files with the date of the file system (UC-14 E5.2).

        Args:
            file: A file of the card.

        Returns:
            The time, with the deployment's offset.
        """
        time = file.time if file.time is not None else file.file_system_time
        return time.replace(tzinfo=self.offset)

    def placement(self, file: CardFile) -> DeploymentId:
        """Give the deployment of a file: the one she chose for it, or her visit's (E2.2, E7.2).

        Args:
            file: A file of the card.

        Returns:
            The deployment.
        """
        for placement in self.confirmation.file_placements:
            if placement.file == file.file:
                return placement.deployment
        return self.visit.deployment

    def clock_error(self, file: CardFile) -> dt.timedelta:
        """Give the amount to add to a file's camera time to correct it (UC-14 E4.3, D-1036).

        The camera's error is its time minus the real time, so the amount that corrects the time
        is the opposite of the error.

        Args:
            file: A file of the card.

        Returns:
            The amount; zero when no pair of readings corrects the file.
        """
        return self._plan.correction_of(file.file).shift

    def time_marks(self, file: CardFile) -> TimeMarks:
        """Give the three marks that a file's time earns (UC-14 E2.1, E4.3, E19.3).

        The time is confirmed when the file is among the card's first photos, the earliest files
        in the camera's numbering, which are right (D-664); when the readings place it (E4.3);
        or when nothing disagrees with the camera's clock. A file in a span whose clock failure
        cannot be rebuilt keeps the camera's time, unconfirmed and unrecoverable (D-981). A file
        that has no time of its own keeps the date of the file system, unconfirmed and
        unrecoverable: that date is when the copy was made, no time the camera wrote, so the
        period check of E2 never judges the file by it (E5.2, D-685).

        Args:
            file: A file of the card.

        Returns:
            The marks.
        """
        correction = self._plan.correction_of(file.file)
        first_photo = file.file in self._plan.first_photos
        has_time = file.time is not None
        confirmed = has_time and (correction.confirmed or first_photo or not self.disagreement)
        return TimeMarks(
            time_confirmed=confirmed and not correction.unrecoverable,
            time_unrecoverable=correction.unrecoverable or not has_time,
            marked_camera_setup=file.file in self.setup_files,
        )


class CardQueue:
    """The new files of a card that still lack a medium, in the camera's numbering.

    Two computers may import one card at once, so a file that this import has not reached may
    get its medium from the other computer's record meanwhile (UC-14 E16.1). The queue skips
    such a file. Once it runs dry, it takes back each file of the card whose medium went with a
    discarded card, also one that the other computer recorded before the read, so this import
    copies it before it ends.
    """

    def __init__(self, new_files: Sequence[CardFile], card_files: Sequence[CardFile]) -> None:
        """Start with every new file of the card folder waiting.

        Args:
            new_files: The files that no medium held when the import read the card, in order.
            card_files: Every file that the import records when no medium holds it, in order.
        """
        self._files = tuple(card_files)
        self._waiting = deque(new_files)
        self._given: set[str] = set()

    @property
    def given(self) -> int:
        """The number of files that the queue has given, each counted once.

        A file copied while the other computer recorded it can come back once that record goes
        with a discarded card. The import's progress counts the file once (UC-50 main.2). A file
        that the other computer recorded before the read comes back as one more file, so the
        count can pass the number of new files that the read gave.
        """
        return len(self._given)

    def complete(self, recorded: Callable[[list[str]], set[str]]) -> bool:
        """Tell whether every new file of the card has a medium, without giving a file.

        An import whose copy of a file failed records the file's medium unverified and stops
        (UC-14 E3.1). When that file was the card's last, the import still groups the card.

        Args:
            recorded: Tells which of some fingerprints a medium of Media's file already holds.

        Returns:
            True when no new file lacks a medium.
        """
        held = recorded([str(file.fingerprint) for file in self._files])
        return all(str(file.fingerprint) in held for file in self._files)

    def next_file(self, recorded: Callable[[list[str]], set[str]]) -> CardFile | None:
        """Give the next file that no medium holds, or None when every new file has one.

        Args:
            recorded: Tells which of some fingerprints a medium of Media's file already holds.

        Returns:
            The file to record next, taken off the queue.
        """
        while self._waiting and recorded([str(self._waiting[0].fingerprint)]):
            self._waiting.popleft()
        if not self._waiting:
            held = recorded([str(file.fingerprint) for file in self._files])
            self._waiting.extend(f for f in self._files if str(f.fingerprint) not in held)
        if not self._waiting:
            return None
        file = self._waiting.popleft()
        self._given.add(str(file.fingerprint))
        return file
