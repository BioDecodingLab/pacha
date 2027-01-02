"""The operations of Media, one method of MediaService each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import dataclasses
import datetime as dt
import functools
import itertools
import uuid
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from pathlib import PurePosixPath
from typing import Final

from pacha.media import (
    backup_rows,
    file_changes,
    freeing_rows,
    media_queries,
    media_rows,
    person_rows,
    records,
    recycle_bin,
    repairs,
    restore_rows,
    scope_rows,
    store_marks,
    wait_rows,
)
from pacha.media.archive import card_confirmation, mapping_name, select_cards, station_of
from pacha.media.backup_queries import (
    before_latest_run,
    chosen_deployments,
    counts_on,
    left_without_copy,
    mode_of,
    not_yet_cleaned,
    plan_rows,
    progress_of,
)
from pacha.media.backups import (
    BackupMedium,
    RunOutcome,
    Step,
    backup_steps,
    bytes_needed,
    medium_parts,
)
from pacha.media.card_changes import plan_move, refreshed_capture_times
from pacha.media.card_files import CardFile, MediaDigests
from pacha.media.card_import import (
    CardQueue,
    ImportRun,
    clock_readings,
    clocks_disagree,
    select_new_files,
    visit_readings,
    with_offset,
)
from pacha.media.card_queries import (
    MEASURES_CLOCK_ON_ARRIVAL,
    camera_proposal,
    confirmation_of,
    corrected_time,
    from_other_camera,
    interval_chart,
    listed,
    metadata_warnings,
    ordered_candidates,
    outside_period,
    same_name_groups,
    sequence_count,
)
from pacha.media.copies import COPIES_AHEAD
from pacha.media.domain import (
    ArchiveFolder,
    ArchiveTree,
    BackupPassword,
    BackupPlace,
    BackupRun,
    Card,
    CardChange,
    CardFailure,
    CardMedium,
    FolderMapping,
    FolderNamePattern,
    Media,
    PhotoTransfer,
    ProposedCard,
    ProtectedPassword,
    Sequence,
    SequenceGroup,
    TimeMarks,
    VerifiedCopy,
)
from pacha.media.errors import (
    BackupPlaceNameTaken,
    DeploymentChangedMeanwhile,
    NoRoomForCard,
    NoRoomOnDestination,
    SequencesBlockRegroup,
)
from pacha.media.later_changes import (
    archive_card,
    blocked_sequences,
    changed_sequences,
    count_already_imported,
    deployment_figures,
    files_to_copy_again,
    first_photo,
    import_estimate,
    medium_of_each_path,
    night_share,
    proposed_deployment,
    repeat_counts,
    sequence_summaries,
    survey_folder,
    waiting_reason,
)
from pacha.media.later_changes import outside_period as outside_period_count
from pacha.media.ports import MediaPorts
from pacha.media.restore_queries import (
    ImportedMedium,
    copy_plans,
    reading_place,
    restore_result,
    unsent_by_card,
)
from pacha.media.restores import (
    REPAIRABLE,
    RestoreMedium,
    RestorePart,
    RestoreWork,
    leave_out_held,
    part_open_at_start,
    plan_restore,
    restore_parts,
)
from pacha.media.restores import bytes_needed as restore_bytes
from pacha.media.rules import (
    GROUPING_INTERVAL_DEFAULT,
    GROUPING_INTERVAL_FLOOR,
    MINIMUM_FREE_BYTES,
    ClockReading,
    Firing,
    ReadingKind,
    StationVisits,
    TimePlan,
    clock_jumps,
    find_arrival_photo,
    first_visit_of_archive_card,
    group_firings,
    in_camera_numbering,
    plan_times,
    suggest_interval,
)
from pacha.media.shared_copies import shared_copy_of
from pacha.media.store_paths import free_path, store_path
from pacha.media.tables import CardFailureRow, CardMediumRow, CardRow, MediaRow, SequenceRow
from pacha.media.wait_rows import STORE_FLOOR_BYTES, decodes
from pacha.shared_kernel.backup_holdings import holdings_text
from pacha.shared_kernel.dtos import (
    ArchiveCard,
    ArchiveConfirmation,
    ArchiveImportResult,
    ArchiveProposal,
    ArchiveSource,
    ArrivalPhotoQuestion,
    BackupHeld,
    BackupPasswordStatus,
    BackupPlaceStatus,
    BackupPlaceView,
    BackupPlan,
    BackupProgress,
    BackupRemovals,
    BackupRequest,
    BackupResult,
    BackupStatus,
    BlockedSequence,
    CardImportConfirmation,
    CardImportPreview,
    CardImportRequest,
    CardImportResult,
    CardReadingProblem,
    CardVisit,
    ChangedSequence,
    ClockCheck,
    ClockErrorOnArrival,
    ControlPhotoOffer,
    ControlPhotoTime,
    DeploymentBackupResult,
    DeploymentCopyPlan,
    DeploymentFigures,
    DestinationProblem,
    ExportScope,
    FailedFile,
    FileAlreadyRecorded,
    FileInOtherDeployment,
    FileTimestampIssue,
    FileToCopy,
    FileTotals,
    FileView,
    FileWithoutCopy,
    FolderStation,
    FreeSpaceCheck,
    FreeSpacePreview,
    FreeSpaceResult,
    GroupingIntervalCheck,
    ImportedCard,
    IndividualAnswer,
    InferenceRequest,
    LostMediumView,
    LostPlaceEffect,
    MediaFile,
    MediaMoveResult,
    MediaMoveWarning,
    MediaReference,
    MediaSelection,
    MediaShortfall,
    MediaSummary,
    MediaTimeBounds,
    MediaWait,
    NewBackupPlace,
    NotYetCleanedPlace,
    PartitionRequest,
    PreparationProgress,
    RestorePasswordCheck,
    RestorePlan,
    RestoreRequest,
    RestoreResult,
    SameNameFiles,
    SequenceSummary,
    TimeCorrectionResult,
    TimeSpan,
    UnreadableMedium,
    UnreadableVideo,
    UnsavedWork,
    UnsentMedia,
    UnverifiedSequence,
    VerifiedCopyStatus,
    VerifiedCopyView,
    WaitingCard,
)
from pacha.shared_kernel.enumerations import (
    ArrivalClockSource,
    BackupPlaceProblemReason,
    CaptureMethod,
    CardProblem,
    ControlPhotoSource,
    DeploymentState,
    DestinationProblemKind,
    EvaluationLevel,
    FileProblem,
    FileState,
    FolderKind,
    FreeSpaceInterruption,
    KeptReason,
    LostMediumSequenceDecision,
    MediaKind,
    PasswordReason,
    Role,
    SequenceMark,
    StorageProblem,
    TaskKind,
    TaskState,
    TimestampIssueKind,
    UnreadableReason,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
    SurveyId,
    TaskId,
    TrackId,
    VisitId,
)
from pacha.shared_kernel.numbering import camera_numbering, natural_key, path_on_card
from pacha.shared_kernel.records import Record, archive_named, folder_label
from pacha.shared_kernel.values import Fingerprint, Interval
from pacha.shared_kernel.views import Visit
from pacha.shared_kernel.work import TaskProgress

_WRITING_STEPS: Final = frozenset({Step.COPY, Step.CHECK_AGAIN})
"""The steps that the shell's list counts as the run's units; a drop is one call for all."""

_ONE_MINUTE: Final = dt.timedelta(minutes=1)
"""The precision of a visit's typed time, which the field form keeps to the minute."""

_UNREADABLE_FOLDER: Final = "the folder cannot be read; get_card_reading_problem gives the reason"
"""The rule that a refused card folder breaks, without the path, which may name a person."""
_NAMELESS_FOLDER: Final = "the folder has no name of its own, so it stands for no station"
"""Why a drive root is refused where only a card folder's name is read."""

# The parameters that a refusal names, as the local API gives them to the window (422).
_CARD_FOLDER_INPUT: Final = "card_folder"
_CARD_INPUT: Final = "card"
_CONFIRMATION_INPUT: Final = "confirmation"
_FREEING_NEEDS_A_CONNECTION: Final = "freeing space needs a connection to check the cloud store"
"""Why a freeing stops when the cloud store does not answer, as the list of work shows it."""

_INSTANT_INPUT: Final = "instant"
"""The argument of get_media_reference that a refused moment names."""

_REQUEST_INPUT: Final = "request"
_SOURCE_INPUT: Final = "source"
_INTERVAL_INPUT: Final = "grouping_interval"


@dataclasses.dataclass(frozen=True)
class _Freeing:
    """One call of free_space once its run is noted and its task listed.

    Attributes:
        run: The run that notes each file's outcome.
        progress: The task's progress report.
        settled: The files of the run that this call does not take, since they left the computer
            before it (UC-41 E6).
        files: The media whose local files this call takes in hand, in order.
    """

    run: freeing_rows.FreeingRunId
    progress: TaskProgress
    settled: int
    files: tuple[CardMedium, ...]


def _zoned(moment: dt.datetime, offset: dt.timezone) -> dt.datetime:
    """Read a typed time in the deployment's offset when it carries no zone."""
    return moment if moment.utcoffset() is not None else moment.replace(tzinfo=offset)


def _overlaps(period: Interval[dt.datetime], other: Interval[dt.datetime]) -> bool:
    """Tell whether two periods share a moment; an open end runs on for ever."""
    starts_before_end = period.end is None or other.start <= period.end
    return starts_before_end and (other.end is None or period.start <= other.end)


def _path_of(medium: CardMediumRow) -> str:
    """Give a medium's path in its card folder, under the name that the camera gave the file."""
    return path_on_card(str(medium.store_path), str(medium.file_name))


def _medium_view(medium: CardMediumRow, row: MediaRow) -> FileView:
    """Give a recorded medium as the window shows a file, with the time the camera wrote."""
    return FileView(
        file=_path_of(medium),
        file_name=str(medium.file_name),
        size_bytes=int(row.size_bytes),
        time=dt.datetime.fromisoformat(str(medium.camera_timestamp)),
        problem=None,
    )


def _visit_answer(visit: Visit) -> dt.timedelta | None:
    """Give the clock's error on arrival that a visit's own answers give (UC-14 main.2, D-1036).

    A team that found the clock right gives an error of 0, and one that found it wrong gives the
    error it noted.

    Args:
        visit: A visit that revised or retrieved the camera.

    Returns:
        The error, or None when the visit answered nothing that measures it.
    """
    if visit.clock_offset_on_arrival is not None:
        return visit.clock_offset_on_arrival
    return dt.timedelta(0) if visit.clock_found_wrong is False else None


def _night_share(media: Iterable[CardMediumRow]) -> float:
    """Give the share of night media among those whose night is measured (D-874).

    A medium whose night no task measured yet counts in neither part of the share.
    """
    measured = [bool(medium.is_night) for medium in media if medium.is_night is not None]
    return sum(measured) / len(measured) if measured else 0.0


def _firings_of(media: list[tuple[CardMediumRow, MediaRow]]) -> list[tuple[str, Firing, bool]]:
    """Give each medium's fingerprint, firing and whether it stays a sequence of its own."""
    firings: list[tuple[str, Firing, bool]] = []
    for medium, row in media:
        start = dt.datetime.fromisoformat(str(medium.timestamp))
        length = dt.timedelta(microseconds=int(medium.duration or 0))
        # A time that cannot be rebuilt groups nothing: its medium is a sequence of its own, as a
        # time-lapse photo is, so a stopped clock never makes one sequence of 214 (UC-14 E4.3).
        alone = bool(medium.time_unrecoverable) or (
            medium.capture_method == CaptureMethod.TIME_LAPSE.value
        )
        firings.append((str(row.fingerprint), Firing(start, start + length), alone))
    return firings


def _split_by_sequence(
    media: list[tuple[CardMediumRow, MediaRow]], held: set[str]
) -> tuple[list[tuple[SequenceId, Firing, bool]], list[tuple[str, Firing, bool]]]:
    """Split a card's media into those that a sequence holds and those that wait for one.

    A medium waits while the sequence that its record names has no row: its first record names
    the sequence it would open, which only the grouping writes (MI19 in docs/design/media.md).

    Args:
        media: The media of the card, with their rows of the table «media».
        held: The sequences of the card that a row holds.

    Returns:
        Each held medium with its sequence, its firing and whether it stays alone; then each
        waiting medium with its fingerprint, its firing and whether it stays alone.
    """
    grouped: list[tuple[SequenceId, Firing, bool]] = []
    waiting: list[tuple[str, Firing, bool]] = []
    for (medium, _), (fingerprint, firing, alone) in zip(media, _firings_of(media), strict=True):
        if str(medium.sequence) in held:
            grouped.append((SequenceId(uuid.UUID(str(medium.sequence))), firing, alone))
        else:
            waiting.append((fingerprint, firing, alone))
    return grouped, waiting


def _opened_body(card: Card, fingerprint: str, first: CardMediumRow) -> tuple[str, records.Body]:
    """Give the record of the sequence that a card's first medium of a group opens."""
    opened_at = dt.datetime.fromisoformat(str(first.timestamp))
    opened = Sequence.opened_by(card.id, Fingerprint(fingerprint), opened_at)
    return "Sequence", records.body_of(opened)


def _grouping_bodies(
    card: Card,
    media: list[tuple[CardMediumRow, MediaRow]],
    held: set[str],
    kept: Mapping[str, records.Body],
) -> list[tuple[str, records.Body]]:
    """Give the records of a card's grouping: each sequence it opens, then each medium that moves.

    Args:
        card: The card whose last file an import recorded.
        media: The media of the card, with their rows of the table «media».
        held: The sequences of the card that a row holds, which keep their media (UC-14 V1.3).
        kept: The state that the records gave each medium that the check of the cloud store marked
            on this computer, by medium (UC-10 E20.2).

    Returns:
        The type and the body of each record of the one act, the sequences first.
    """
    by_print = {str(row.fingerprint): (medium, row) for medium, row in media}
    grouped, waiting = _split_by_sequence(media, held)
    bodies: list[tuple[str, records.Body]] = []
    joined: list[tuple[str, records.Body]] = []
    for sequence, group in group_firings(card.id, waiting, card.grouping_interval, grouped).items():
        if str(sequence) not in held:
            bodies.append(_opened_body(card, group[0], by_print[group[0]][0]))
        for fingerprint in group:
            medium, row = by_print[fingerprint]
            if medium.sequence != str(sequence):
                joined.append(
                    ("CardMedium", records.regrouped_body(medium, row, sequence, kept.get(row.id)))
                )
    return bodies + joined


@contextmanager
def _showing_failure(progress: TaskProgress) -> Iterator[None]:
    """Show in the list why a task stopped, and let the error go on to the caller.

    Raises:
        Exception: The error that stopped the work, after the list shows it.
    """
    try:
        yield
    except Exception as error:
        progress.fail(str(error))
        raise


def _card_of(card_folder: str) -> CardId | None:
    """Name the card that an import's task works on, or None for a folder with no name.

    The import refuses a folder with no name of its own once its task is listed, so the list
    shows why the import failed (MR9 in docs/design/media.md).
    """
    try:
        return Card.id_of(card_folder)
    except ValueError:
        return None


def _files_done(files: int) -> int:
    """Count a single card's import in files, the units of its task."""
    return files


def _by_first_photo(folder: ArchiveFolder) -> tuple[bool, str, str]:
    """Order an archive's folders by their first photo, the folders without one last.

    ISO texts with every digit written order like the times they write.
    """
    time = folder.first_photo_time
    text = "" if time is None else time.isoformat(timespec="microseconds")
    return (time is None, text, folder.folder)


def _require_grouping_interval(grouping_interval: dt.timedelta | None, location: str) -> None:
    """Refuse a missing interval, or one of 0 seconds or below, at the input that carries it.

    The import screen asks get_grouping_interval_check first and sends no such interval, so only
    another caller reaches this refusal, which writes nothing (UC-14 E9, E9.1).

    Args:
        grouping_interval: The interval that the card would be grouped by.
        location: The operation's parameter that carries it, such as ``confirmation``.

    Raises:
        InvalidInputError: When the interval is absent or is not above 0 seconds.
    """
    if grouping_interval is None or grouping_interval <= GROUPING_INTERVAL_FLOOR:
        message = "the grouping interval must be more than 0 seconds (UC-14 E9)"
        raise InvalidInputError(location, message)


def _cards_before(cards: int) -> Callable[[int], int]:
    """Count an archive's import in whole cards: the files of the card in hand add none."""
    return lambda _files: cards


def _members_by_sequence(media: list[CardMedium]) -> dict[SequenceId, list[CardMedium]]:
    """Gather a card's media by the sequence that holds each."""
    members: dict[SequenceId, list[CardMedium]] = {}
    for medium in media:
        if medium.sequence is not None:
            members.setdefault(medium.sequence, []).append(medium)
    return members


def _control_photos(
    media: list[CardMedium], control_photo_times: list[ControlPhotoTime]
) -> set[MediaId]:
    """Find the media that she named as control photos, by identifier or by path (UC-14 E4.1)."""
    named = {str(control.control_photo) for control in control_photo_times}
    return {m.id for m in media if str(m.id) in named or m.card_path in named}


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class MediaService:
    """Runs the 85 operations of the catalog that Media owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Wire the service to the module's own file and to what it needs outside the file.

        Args:
            own: The module's own file, open for writing. The service only reads it, and deletes
                rows only for a cancelled import; the subscriber writes each row from its record
                (D-1050, D-1056).
            ports: The outbox, the clock, this computer's key, the card folder, the local store,
                the Desktop shell's background work, the Field register's visits, the
                organisation and the backup places.
        """
        self._own = own
        self._ports = ports
        self._writer = records.RecordWriter(ports.outbox, ports.clock, ports.key)

    def back_up_media(self, coordinator: PersonId, request: BackupRequest) -> None:
        """Copies the media of the request to a backup place and records a verified copy of each.

        The request names deployments or cards. A run may instead check the copies already on the
        place, or bring the place up to date. Use-case steps: UC-15 main.3, UC-15 V7.2.

        Preconditions:
            P3: The place is a disk or an account that the organisation owns, not on the same disk
                as the local store nor in the cloud store or its account (UC-15 E4, UC-15 E5, UC-15
                V2.1).
            P4: The coordinators' backup password is set, since the coordinators' part of the backup
                is locked with it (UC-15 V8.1, UC-15 main.4).
            P5: The place holds no verified copy of the deployments when it is a second backup
                elsewhere (UC-15 V2.2, UC-15 V1.3).

        Postconditions:
            Q1: For each m of verified without a copy on a_place: each medium whose copy on the
                place passed its check is held by that place (UC-15 main.4; D-584).
            Q2: For each m of verified without a copy on a_place: a verified copy exists for the
                medium on the place (association class of A64).
            Q3: For each m of verified without a copy on a_place: the copy records the date it was
                verified (UC-15 main.4; D-371).
            Q4: If request.verify_again, for each copy c of a_copy: a copy checked again is shown
                verified with the new date, and no medium is copied again (UC-15 V1.3).
            Q5: For each m of erased_here that a_place still holds: the place drops the copy of a
                file erased with «Borrar el archivo», so the backup holds none (UC-15 V7.3; D-956).
            Q6: The place records when a backup run last wrote to it, so PACHA stops listing it as
                not yet cleaned (UC-15 V7.3).
            Q7: A backup run is kept for the place (UC-15 main.4).
            Q8: The run records which password locks it, by the date it was given (UC-15 V8.4).

        Effects outside PACHA's files:
            Copies each file from the local store, or downloads it from the cloud store when this
            computer holds no copy («sin copia local»), writes it to the place and checks it: a disk
            is read back, and a cloud account is compared with the provider's own hash without a
            download (UC-15 main.4, D-584, D-969).
            Locks the coordinators' part with the coordinators' backup password: the record files of
            the coordinators' folder, the originals that carry GPS and the record files of the third
            folder. It copies the photos and the record files of the shared folder as they are
            (UC-15 main.4, D-861, D-955).
            Removes from the place what V7 listed, the files erased, the texts of messages erased
            and the person files anonymised or erased, and replaces each record file whose answers a
            coordinator blanked with its blanked version (UC-15 V7.3, D-956, D-957, D-958, D-953).
            Reads the local store and the cloud store for the media to copy (UC-15 main.4).

        Arrival:
            Each verified copy counts once its record arrives (D-370).

        Records:
            VerifiedCopy (D-265, D-580).
            BackupPlace (D-265, D-580).
            BackupRun (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392, UC-15 main.3).
            request: Every deployment and card of the request exists, and so does the backup place
                (UC-15 main.1, UC-15 main.3).

        Raises:
            NoRoomOnDestination: The place lacks the room for what the backup copies (UC-15 E1,
                UC-15 E1.1).
            LookupError: The place or the backup password is not recorded, against P2 or P4.
            ConnectionError: A medium that this computer does not hold needs the cloud store,
                which does not answer, so the run copies nothing (UC-15 E7, B4).
        """
        with self._own.bound():
            place = self._find_place(request.backup_place)
            password = self._find_backup_password()
            recorded = records.find_backup_passwords()
        # P2 and P4 hold when the window calls (UC-15 main.1, V8); the run still stops before it
        # copies, since a run without its place or its password has nothing to write to or lock.
        if place is None or password is None:
            # The store lacks what P2 or P4 names, so the local API answers 404.
            message = f"the place {request.backup_place} or the backup password is not recorded"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            steps = backup_steps(records.find_backup_media(place, request), request)
        self._refuse_without_room(place, steps)
        work = [(medium, step) for medium, step in steps if step in _WRITING_STEPS]
        progress = self._ports.work.start(TaskKind.BACKUP, coordinator, len(work))
        # The newest password locks what this run copies. A backup made before a new password
        # keeps the older one (UC-15 V8.4), and rclone's crypt layer hides each original under the
        # password that locked it, so a drop or a check again opens the part with each of them.
        older = (p.protected_password for p in recorded if p.id != password.id)
        passwords = (password.protected_password, *older)
        with _showing_failure(progress):
            self._refuse_without_cloud(work)
            self._ports.destination.lock_coordinators_part(place.id, passwords[0])
            self._drop_erased(coordinator, place, steps, passwords)
            outcome = self._copy_all(coordinator, place, passwords, work, progress)
            if outcome.cancelled:
                progress.stopped()
                return
            ran = place.record_run_at(self._ports.clock.now())
            run = BackupRun.create(place.id, password.given_on)
            self._writer.append(coordinator, ran, run, act="back_up_media")
        # The verified files are already recorded, so their cards count as backed up; the task
        # still fails and names the other files, which the person retries (UC-15 E2; UC-50 V2).
        if outcome.failed:
            progress.fail(outcome.failure())
        else:
            progress.finish()

    # pylint: disable-next=too-many-locals  # One local per part of the act that the diagram names.
    def change_file_state(
        self, coordinator: PersonId, media: MediaSelection, state: FileState, reason: str | None
    ) -> None:
        """Sends files to the recycle bin, restores them or erases them.

        A coordinator takes a photo or a clip out of use with her reason, one by one or for a whole
        card or deployment. She may bring it back while it waits in the recycle bin, delete it for
        good, or keep it for coordinators only. Use-case steps: UC-10 V7.1, UC-10 V7.2, UC-10 E3.1.

        Preconditions:
            P3: The present state of each file allows the change: from available, unverified or
                unreadable to in the recycle bin, erased or retained, and from in the recycle bin to
                available or erased. A retained file changes no more, since no flow undoes the mark
                «retener» (UC-10 V7.1, UC-10 V7.2, D-956, D-1114).
            P4: A reason is given when files go to the recycle bin or become retained and when a
                file outside the bin is erased, and a restore takes none (UC-10 V7.1, UC-10 V7.2,
                D-956, D-1114).

        Postconditions:
            Q1: For each m of selected: the file takes the new state; a restored file takes back the
                state it had before the recycle bin. The rest of its record stays (UC-10 V7.2).
            Q2: For each m of selected: the file keeps the reason she gave, or none. On an erased
                file, a reason marks an erasure with «Borrar el archivo» (D-956).
            Q3: For each m of selected: the file records when its state changed (D-371).

        Effects outside PACHA's files:
            The computer that signed an erasure deletes the file from the cloud store in the
            exchange that sends the act, once the act has passed the check (UC-10 V7.2, D-896).
            Every other computer deletes its copy of an erased file at its next synchronisation
            (UC-10 V7.2, D-956).
            The computer that signed the mark «retener» copies the file into the coordinators'
            folder, checks the copy and then removes the shared one. Every computer without the
            coordinator role deletes its copy (UC-10 V7.2, D-956).

        Arrival:
            The change counts once its record passes the arrival check (D-370).

        Records:
            CardMedium (D-265, D-580, D-956).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-10
                V7.1, UC-10 V7.2, D-190).
            media: The selection names at least one medium, and each medium that it names exists
                (UC-10 V7.1).
            state: The state that the files take, which P3 checks.
            reason: Her reason, such as «solicitud de la persona fotografiada», or None, as P4 asks.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The selection names no medium, or one
                that does not exist, against P2.
            ValueError: A file's present state does not allow the change, against P3, or the reason
                is missing or not wanted, against P4.
        """
        with self._own.bound():
            selected = restore_rows.find_selected(media)
            if not selected:
                message = "the selection names no medium, or one that no card brought"
                raise UnknownIdentifierError(message)
            present = {FileState(row.file_state) for _, row in selected}
            kept = recycle_bin.reason_to_keep(present, state, reason)
            now = self._ports.clock.now()
            bodies = []
            for card_medium, row in selected:
                # A damaged file does not turn available by a visit to the bin (Q1).
                restored = state is FileState.AVAILABLE
                given = (
                    file_changes.state_before_bin(MediaId(uuid.UUID(card_medium.id)))
                    if restored
                    else state
                )
                changes: records.Body = {
                    "file_state": given.value,
                    "file_state_reason": kept,
                    "file_state_since": str(to_column(now)),
                }
                if restored:
                    # Any other record that gives a file a state leaves a file in «Papelera», so
                    # her restore names itself (GF9 in docs/design/media.md; D-968).
                    changes |= records.act_keys(card_medium, NamedAct.RESTORED_FROM_BIN, now)
                bodies.append(("CardMedium", records.medium_body(card_medium, row, changes)))
        self._writer.append_bodies(coordinator, *bodies)

    def correct_clock(
        self, coordinator: PersonId, card: CardId, control_photo_times: list[ControlPhotoTime]
    ) -> None:
        """Corrects the media times of an imported card between each pair of clock readings.

        The readings are the real times of the card's control photos and the clock's error on
        arrival at each visit.

        Use-case steps: UC-14 V14.2.

        Postconditions:
            Q1: For each m of a_card.media in a span with a known error: each file between two
                readings gets the camera time corrected by their errors; the camera time stays
                beside it (UC-14 E4.3).
            Q2: For each m that Q1 corrected: a corrected time counts as confirmed (UC-14 E2.1,
                E4.3).
            Q3: For each m in a span whose moment of failure is unknown: a file in a span whose
                clock failure cannot be rebuilt keeps the camera time and is marked unrecoverable
                (UC-14 E4.3; D-981).
            Q4: For each control photo picked from the card: a photo of the card that she picked as
                a control photo becomes a camera setup file (UC-14 E4.1).
            Q5: For each m of Q3 whose sequence carries no answer: each file of an unrecoverable
                span is a sequence of its own, as time-lapse photos are, unless its sequence already
                carries answers (UC-14 E4.3, V14.3, V4.2).
            Q6: For each m of Q3 whose sequence carries no answer: the file leaves its old sequence
                for its own.
            Q7: If old_sequence.media->isEmpty(): an old sequence left without media ends as a
                record of removal (D-228).

        Arrival:
            The correction counts once its records arrive (D-370).

        Records:
            CardMedium (D-265, D-580).
            Sequence (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: A card with this identifier exists and holds media (UC-14 V14.1).
            control_photo_times: Every control photo named is a file of the card that
                get_clock_check offered, or a photo of the card that she picked as one (UC-14 E4.1,
                UC-14 E4.2).

        Raises:
            LookupError: No import made the card, which P2 rules out for the caller.
        """
        # A correction writes no copy and reads no card folder, so it runs as one act without a
        # task in the list: each step reads rows of the module's own file (UC-14 V14).
        a_card = self._find_card(card)
        if a_card is None:
            message = f"no import made the card {card}"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            media = records.card_media(a_card.id)
        # A typed time is read in the UTC offset of the card's own deployment, which holds it even
        # after a move whose visit that took the card out has not arrived (MC4, UC-14 E4.3).
        spans = self._clock_spans(
            media,
            self._ports.visits.get_visits(a_card.deployment),
            control_photo_times,
            self._ports.visits.find_deployment(a_card.deployment).utc_offset,
        )
        members = _members_by_sequence(media)
        change = a_card.correct_times(
            spans,
            control_photos=_control_photos(media, control_photo_times),
            answered=self._held(set(members)),
            media=media,
        )
        with self._own.bound():
            kept = records.find_sequences(members)
        refreshed = refreshed_capture_times(kept, members, change)
        self._writer.append(
            coordinator,
            *change.sequences,
            *refreshed,
            *self._night_measured(change.media),
            *change.removed,
            superseded=self._superseded(change),
        )

    def count_fields_waiting_for_media(self, member: PersonId) -> int:
        """Counts the fields of the person's review assignments that wait for media to arrive.

        Use-case steps: UC-16 E4.2.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-16 E4.2).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre).

        Returns:
            Each field of the result and the data it comes from:
            count: the doubtful fields of her review batches whose sequence has a medium that this
                computer does not hold (UC-16 E4.2).
        """
        fields = self._ports.assignments.review_fields_of(member)
        waiting = self._sequences_waiting(set(fields.values()))
        return sum(1 for sequence in fields.values() if sequence in waiting)

    def count_files_already_imported(self, coordinator: PersonId, card_folder: str) -> int:
        """Counts the files of the card folder that PACHA already holds.

        Use-case steps: UC-14 V2.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 V2.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            count: the files of the card folder whose fingerprint a medium of PACHA already holds.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        with self._own.bound():
            recorded = records.recorded_fingerprints(str(file.fingerprint) for file in files)
        return count_already_imported(files, recorded)

    def create_backup_place(self, coordinator: PersonId, new_place: NewBackupPlace) -> None:
        """Creates a backup place: a disk or a cloud account with its keeper.

        Use-case steps: UC-15 V2.1.

        Preconditions:
            P3: The location is neither on the same disk as the local store nor in the cloud store
                or its account (UC-15 E4, UC-15 E4.1, UC-15 E5.1).

        Postconditions:
            Q1: A new backup place exists.
            Q2: The place keeps its name.
            Q3: The place is a disk or a cloud account.
            Q4: The place names the coordinator who keeps it (UC-15 V2.1; D-862).
            Q5: The place belongs to the organisation that owns it.

        Effects outside PACHA's files:
            Keeps the location of the place, a disk path or a cloud account, on the computers that
            reach it (UC-15 V2.1, Object-Oriented Analysis and Design for Information Systems,
            §12.2).

        Arrival:
            The place counts once its record arrives (D-370).

        Records:
            BackupPlace (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392, UC-15 V2.1).
            new_place: The person named as keeper exists and holds the coordinator role (UC-15 V2.1,
                UC-15 E5, D-862).

        Raises:
            BackupPlaceNameTaken: Another backup place of the organisation already holds this name,
                which is unique (C39, Object-Oriented Analysis and Design for Information Systems,
                §12.7.1).
        """
        with self._own.bound():
            taken = {place.name for place in self._find_places()}
        if new_place.name in taken:
            message = f"another backup place is already named {new_place.name!r}"
            raise BackupPlaceNameTaken(message)
        organisation = self._ports.organisations.current()
        place = BackupPlace.create(new_place.name, new_place.kind, new_place.keeper, organisation)
        self._ports.destination.keep_location(place, new_place.location)
        self._writer.append(coordinator, place, act="create_backup_place")

    def free_space(
        self, coordinator: PersonId, this_computer: ComputerKeyId, deployments: set[DeploymentId]
    ) -> None:
        """Frees the media of the deployments on this computer, which keeps their verified copies.

        Use-case steps: UC-41 main.3.

        The freeing lists one task in the background work and notes each file's outcome in Media's
        own file, so a result read after a power cut shows the files removed and those still here
        (QF1, QF2, QF5 and QF6 in docs/design/media.md).

        Preconditions:
            P4: Each deployment chosen still has files on this computer, and every one of them has a
                verified backup and a whole copy in the cloud store (UC-41 E1, UC-41 E4, UC-41
                main.2).

        Postconditions:
            Q1: For each m of files_here with passes(m): the medium shows «sin copia local» on this
                computer (UC-41 main.4; D-969).

        Effects outside PACHA's files:
            Removes the local file of each medium that passed its check, and keeps on this computer,
            with its reason, each file that did not pass (UC-41 main.4, UC-41 E8.1, D-969).
            Reads again, for each file just before it goes, the hash that the cloud store gives for
            its copy (UC-41 main.4, D-584).

        Arrival:
            No record is written. The change belongs to this computer's local store, and the cloud
            store keeps every file (UC-41 post; TC-1, D-225, D-370).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-41
                pre, QA-5, D-392).
            this_computer: The key is the key of the computer the coordinator works on (UC-41
                main.1).
            deployments: Every deployment named exists (UC-41 main.1, UC-41 main.3).

        Raises:
            ConnectionError: The cloud store does not answer. The files removed before stay
                removed, and every other file stays on this computer (UC-41 E7).
        """
        # The local API admits only a coordinator (QA-5, D-190), and the window sends the key of its
        # own computer, so the key is not read again here (UC-41 main.1).
        del this_computer
        store = self._ports.store
        with self._own.bound():
            chosen = [
                medium
                for deployment in sorted(deployments, key=str)
                for medium in records.deployment_media(deployment)
            ]
            ids_here = store.held_among([medium.id for medium in chosen])
            held = [medium for medium in chosen if medium.id in ids_here]
            # A place recorded lost stops counting as verified, so no file goes on its strength
            # (D-913). UC-41 main.4 asks for this check just before each file. One read before the
            # first file gives that answer until the last file, because the core's thread answers
            # one call at a time and only Media writes its file (D-1057). A freeing that moves to a
            # thread of its own must ask again before each file (QF7 in docs/design/media.md).
            backed_up = restore_rows.backed_up_in(deployments)
            cuts = freeing_rows.find_cut_runs(deployments, store.held_among)
        freeing = self._begin_freeing(coordinator, held, cuts)
        try:
            for done, medium in enumerate(freeing.files, start=freeing.settled + 1):
                self._free_one(freeing.run, medium, backed=medium.id in backed_up)
                # A freeing is no task that a person cancels (UC-50 V1.1), so the answer of
                # advance, which tells a cancel, needs no reading. A retry takes again the files
                # kept before the cut, which the task counts already, and its units never fall.
                freeing.progress.advance(max(done, freeing.progress.progress.units_done))
        except ConnectionError:
            # The files not yet reached stay here with the reason «no connection» (UC-41 E7.1).
            with self._own.transaction():
                freeing_rows.end(freeing.run, FreeSpaceInterruption.CONNECTION_DROPPED)
            freeing.progress.fail(_FREEING_NEEDS_A_CONNECTION)
            raise
        with self._own.transaction():
            freeing_rows.end(freeing.run, None)
        # A power cut after the last removal leaves the retry no file to take, so the task reaches
        # its total here (UC-41 E6.1).
        freeing.progress.advance(freeing.settled + len(freeing.files))
        freeing.progress.finish()

    def _begin_freeing(
        self,
        coordinator: PersonId,
        held: list[CardMedium],
        cuts: list[tuple[freeing_rows.FreeingRunId, TaskId]],
    ) -> _Freeing:
        """List the freeing in the background work and note its run, or take a cut run up again.

        A run that never ended was cut by a power cut, and the shell marks its task interrupted
        when PACHA opens again (UC-50 V3.1). The retry goes on with that task and its run, so the
        list keeps one task whose units are the files of the run, each counted once. The retry
        takes again every file that lies here, those kept before the cut included (UC-41 E6.2,
        E8.2; QF5 and QF6 in docs/design/media.md).

        Args:
            coordinator: The coordinator whose list shows the task.
            held: The media whose local files this call frees.
            cuts: The cut runs that this call can take up, with their tasks, the latest first.

        Returns:
            The run, noted, the task's progress report, the files of the run that this call does
            not take and the media that it frees.
        """
        media = [medium.id for medium in held]
        for run, task in cuts:
            # A dismissed task has given up its retry, so no call takes its run up again (UC-50
            # V4, D-573).
            if self._ports.work.is_cancelled(task):
                continue
            try:
                progress = self._ports.work.resume(task)
            except LookupError:
                # The list no longer holds the task, so nothing can show this run (UC-50 main.2).
                continue
            with self._own.transaction():
                noted = freeing_rows.continue_run(run, task, media, self._ports.store.held_among)
            progress.set_total(noted)
            return _Freeing(run, progress, noted - len(held), tuple(held))
        progress = self._ports.work.start(TaskKind.COPY_REMOVAL, coordinator, len(held))
        with self._own.transaction():
            run = freeing_rows.begin(progress.task, media)
        return _Freeing(run, progress, 0, tuple(held))

    # pylint: disable-next=too-many-locals  # The result gathers one list per kind of card.
    def get_archive_import_result(
        self, coordinator: PersonId, source: ArchiveSource
    ) -> ArchiveImportResult:
        """Returns what the archive import created.

        Use-case steps: UC-14 V9.4, UC-14 V10.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            source: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            imported_cards: each card that this computer imported, with what get_card_import_result
                gives (UC-14 V9.4, V10.2).
            waiting_cards: the imported cards with a problem that waits for her answer, such as
                ClockFailed, OtherCameraFiles or FilesOutsidePeriod (UC-14 V9.4; D-684).
            discarded_card: the card in progress that a cancel discarded whole (UC-14 V10.2).
            removed_files: files already copied that PACHA removed from the cloud store (UC-14
                V10.2; D-574).
            task: the background task of the import (UC-50, BC7 view).

        Raises:
            shared_kernel.errors.InvalidInputError: The archive's folders cannot be read (MR14 in
                docs/design/media.md).
            shared_kernel.errors.UnknownIdentifierError: This computer never imported the archive
                (MQ19).
            media.errors.DeploymentChangedMeanwhile: The deployment of one of the imported cards
                was deleted, or its dates changed so that it no longer holds the card (UC-14 E17).
                The contract declares no exception, so the API's document leaves this one out.
        """
        tree = self._archive_tree(source)
        imported: list[CardImportResult] = []
        waiting: list[WaitingCard] = []
        absent: dict[CardId, ArchiveFolder] = {}
        reads = self._ports.visits
        # The cards carry no trace of their archive, so the result reads the archive's tree
        # again and shows the cards that its folders name (UC-14 V9.4; MQ11).
        for folder in sorted(tree.folders, key=_by_first_photo):
            card = self._find_card(folder.name)
            if card is None or card.taken_out_at is None:
                absent[Card.id_of(folder.name)] = folder
                continue
            # The archive skips a folder whose card another computer imported (UC-14 V9.2). This
            # computer lists no import of that card, so the result shows it in neither list
            # (MQ20 in docs/design/media.md).
            if not self._lists_import_of(card):
                continue
            imported.append(
                self.get_card_import_result(coordinator, folder.folder, card.taken_out_at)
            )
            with self._own.bound():
                media = records.card_media(card.id)
            period = reads.find_deployment(card.deployment).period
            serial = reads.get_camera(card.deployment).serial_number
            reason = waiting_reason(media, card.deployment, period, serial)
            if reason is not None:
                waiting.append(WaitingCard(card_label=card.label, reason=reason))
        # Only this computer's cancel notes the card it discarded, and the latest cancel names
        # the card in progress (UC-14 V10.2; MQ12).
        with self._own.bound():
            discarded = records.discarded_imports(absent)
        latest = max(discarded, key=lambda card: discarded[card].discarded_at, default=None)
        return ArchiveImportResult(
            imported_cards=tuple(imported),
            waiting_cards=tuple(waiting),
            discarded_card=None if latest is None else absent[latest].name,
            removed_files=0 if latest is None else discarded[latest].removed_files,
            task=self._ports.changes.archive_task_of(source),
        )

    # pylint: disable-next=too-many-locals  # The result gathers one list per kind of card.
    def get_archive_proposal(self, coordinator: PersonId, source: ArchiveSource) -> ArchiveProposal:
        """Returns the deployments that an archive folder would create.

        Use-case steps: UC-14 V9.1.

        Preconditions:
            P2: The pattern of the project's folder names is saved (UC-14 V9.1).

        Effects outside PACHA's files:
            Reads the folder tree of the archive, on this computer or on a cloud storage, without
            downloading photos, and changes nothing (UC-14 V9.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            source: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            registered_deployments: deployments already registered, each with its new cards at their
                visits (UC-14 V9.2; D-651).
            new_deployments: deployments new to PACHA, built from the Epicollect entries around the
                card first photo (UC-14 V9.2; D-653, D-664).
            cards_without_visit: cards with no visit found anywhere (UC-14 V9.2).
            unmatched_folders: folder names that match no station by the pattern or a saved mapping
                (UC-14 V9.2).
            estimate: the days the upload needs at 750 GB a day per person (UC-14 V9.4).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        try:
            tree = self._ports.source.read_tree(source)
        except OSError:
            # B1: the source storage refuses access or cannot be reached, so PACHA reads no
            # folder and the proposal holds none; get_storage_problem gives the reason (UC-14
            # E14).
            tree = ArchiveTree(())
        with self._own.bound():
            pattern = records.folder_name_pattern()
            mappings = records.folder_mappings()
            imported, held = records.imported_cards()
        reads = self._ports.visits
        folders = sorted(tree.folders, key=_by_first_photo)
        stations = {
            folder.name: station_of(folder.name, pattern, mappings, reads.find_station)
            for folder in folders
        }
        registered: dict[DeploymentId, tuple[StationId, list[ArchiveCard]]] = {}
        new: dict[StationId, list[tuple[ArchiveFolder, ArchiveCard]]] = {}
        without_visit: list[ArchiveCard] = []
        # The proposal hides every folder already imported, which she can show again (UC-14
        # V9.2, V10.2); a folder without a time holds no card to place.
        for folder in folders:
            station, taken = stations[folder.name], folder.first_photo_time
            if folder.name in imported or taken is None or station is None:
                continue
            visits = self._station_visits(station)
            # A station without any visit in the register is new to PACHA, so its cards wait
            # for a deployment built from the Epicollect entries (UC-14 V9.2, V11; MQ10).
            if not visits.visits:
                new.setdefault(station, []).append((folder, archive_card(folder, taken, None)))
                continue
            visit = first_visit_of_archive_card(taken, folder.first_photo_serial, visits, held)
            if visit is None:
                without_visit.append(archive_card(folder, taken, None))
                continue
            # A later folder that claims this visit too gets none (D-651).
            held.add(visit.visit)
            entry = registered.setdefault(visit.deployment, (station, []))
            entry[1].append(archive_card(folder, taken, visit.visit))
        return ArchiveProposal(
            registered_deployments=tuple(
                proposed_deployment(
                    str(deployment), deployment, station, reads.survey_name_of(deployment), cards
                )
                for deployment, (station, cards) in registered.items()
            ),
            new_deployments=tuple(
                proposed_deployment(
                    str(station),
                    None,
                    station,
                    survey_folder(placed[0][0]),
                    [card for _, card in placed],
                )
                for station, placed in new.items()
            ),
            cards_without_visit=tuple(without_visit),
            # The contract reads the unmatched folders and the estimate from the whole tree, so
            # the time covers the whole archive (UC-14 V9.4).
            unmatched_folders=tuple(name for name, station in stations.items() if station is None),
            estimate=import_estimate(folders),
        )

    def get_arrival_photo_question(
        self, coordinator: PersonId, request: CardImportRequest
    ) -> ArrivalPhotoQuestion:
        """Returns the arrival photo of a visit that carries no answer on the clock.

        The result gives the time that the camera wrote on the photo and the time typed in the
        visit.

        Use-case steps: UC-14 E19.1.

        Preconditions:
            P3: A visit has no answer on the clock, and the time on its arrival photo lies farther
                from the visit time than the organisation's tolerance, 30 minutes by default (UC-14
                E19, UC-14 E19.1, D-1036).

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E19.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            request: Every visit that an arrival photo answer names exists (UC-14 E19.2).

        Returns:
            Each field of the result and the data it comes from:
            visit: the first visit of the card with no answer on the clock and no answer of hers yet
                (UC-14 E19.1).
            arrival_photo: the last file the camera recorded before the visit control photo (UC-14
                E19.1; D-1036).
            camera_time: the time the camera wrote on the arrival photo
                (CardMedium.cameraTimestamp).
            visit_time: the time typed in the visit (Visit.moment).

        Raises:
            ValueError: No arrival photo of the card lies beyond the tolerance, so P3 does not
                hold.
        """
        files = self._card_files(request.card_folder, _REQUEST_INPUT)
        the_visit = self._card_visits(request, files)[0]
        run = self._read_run(coordinator, confirmation_of(request, the_visit.visit), files)
        answered = {answer.visit for answer in request.arrival_photo_answers}
        tolerance = self._ports.visits.arrival_photo_tolerance()
        for visit, seen, arrival in self._arrival_photos(run, files):
            # A visit that answered on the clock, or whose photo she answered, asks nothing more.
            if visit in answered or arrival is None:
                continue
            shown = run.camera_time(arrival)
            if abs(shown - seen.moment) > tolerance:
                return ArrivalPhotoQuestion(
                    visit=visit,
                    arrival_photo=arrival.file,
                    camera_time=shown,
                    visit_time=seen.moment,
                )
        # The preview asks about the photo only when P3 holds (UC-14 main.2, E19), so the local
        # API answers 422 at the request, and the message holds no folder.
        message = "no arrival photo of the card lies beyond the tolerance (P3)"
        raise InvalidInputError(_REQUEST_INPUT, message)

    def get_backup_password_reason(self, coordinator: PersonId) -> PasswordReason:
        """Returns why the backup asks for a password now.

        Use-case steps: UC-15 V8.1.

        Preconditions:
            P2: The organisation has no password yet, or a coordinator's role was removed since the
                password was given (UC-15 V8.1, UC-15 main.4).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).

        Returns:
            Each field of the result and the data it comes from:
            reason: FirstBackupOfOrganisation when no place was ever written to, else
                CoordinatorRoleRemoved (UC-15 V8.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            places = self._find_places()
        # A run records the place's last run as it finishes, so no last run anywhere means the
        # organisation never finished a backup (UC-15 V8.1).
        if all(place.last_run_at is None for place in places):
            return PasswordReason.FIRST_BACKUP_OF_ORGANISATION
        return PasswordReason.COORDINATOR_ROLE_REMOVED

    def get_backup_password_status(self, coordinator: PersonId) -> BackupPasswordStatus:
        """Returns whether a backup password is set.

        Use-case steps: UC-15 V8.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).

        Returns:
            Each field of the result and the data it comes from:
            accepted: the organisation holds a password (UC-15 V8.3).
            given_on: the day the password was given (UC-15 V8.4).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            password = self._find_backup_password()
        if password is None:
            return BackupPasswordStatus(accepted=False, given_on=None)
        return BackupPasswordStatus(accepted=True, given_on=password.given_on.date())

    def get_backup_place_problem(
        self, coordinator: PersonId, location: str
    ) -> BackupPlaceProblemReason | None:
        """Returns why a backup location cannot be used as a place, if it cannot.

        Use-case steps: UC-15 E4.1, UC-15 E5.1.

        Effects outside PACHA's files:
            Compares the location with the disk of the local store and with the cloud store and its
            account (UC-15 E4.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            location: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            problem: SameDiskAsLocalStore, InCloudStoreAccount or NotRecordedAsOrganisationPlace;
                none when the location can be used (UC-15 E4.1, E5.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.destination.problem(location)

    def get_backup_place_status(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> BackupPlaceStatus:
        """Returns the backup places that hold the deployment's media.

        The result says whether each place can be reached.

        Use-case steps: UC-14 E15.1.

        Effects outside PACHA's files:
            Reads whether the place is connected (UC-14 E15.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            deployment: A deployment with this identifier exists (UC-14 E15.1).

        Returns:
            Each field of the result and the data it comes from:
            place: the name of the place that holds the verified copy (UC-14 E15.1; C39.name).
            reachable: the drive is connected or the account answers (UC-14 E15.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No place that is not lost holds a copy of
                the deployment's media that counts, so no verified copy lives anywhere (UC-14
                E13.1; RQ2).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            holding = sorted(
                self._find_places_holding(deployment), key=lambda found: (found.name, str(found.id))
            )
        if not holding:
            message = (
                f"no place that is not lost holds a verified copy of the deployment {deployment}"
            )
            raise UnknownIdentifierError(message)
        # The contract names one place at random. A restore can go on from a place that answers,
        # so the first place that is connected comes before the first by name (RQ2).
        reachable = [found for found in holding if self._ports.destination.connected(found.id)]
        place = (reachable or holding)[0]
        return BackupPlaceStatus(place=place.name, reachable=bool(reachable))

    def get_backup_plan(self, coordinator: PersonId, request: BackupRequest) -> BackupPlan:
        """Returns the files that the backup would copy to the place.

        Use-case steps: UC-15 main.1, UC-15 V1.2, UC-15 V2.1, UC-15 V4.1, UC-15 V9.1.

        Preconditions:
            P3: The place is not on the same disk as the local store and not in the cloud store or
                its account (UC-15 E4, UC-15 E5).

        Effects outside PACHA's files:
            Reads the free room and the connection of the place (UC-15 main.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and backup place that the request names exists (UC-15
                main.1).

        Returns:
            Each field of the result and the data it comes from:
            deployments: for each deployment, the number and size of its files (UC-15 main.2).
            record_files: the record files of the three folders that the place does not hold yet
                (UC-15 main.2; D-955).
            place: the place, its keeper and its free room (UC-15 main.2; C39).
            mode: verify again (V1), bring up to date (V9) or copy media (UC-15 main.1, V1.3, V9.2).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        place = self._existing_place(request.backup_place)
        connected = self._ports.destination.connected(place.id)
        # A place that is not connected gives no room; get_destination_problem then names it
        # (UC-15 E1.1), so the plan shows the place without its free room.
        free = self._ports.destination.free_space(place.id) if connected else None
        return BackupPlan(
            deployments=tuple(self._plan_files(request)),
            # No port gives Media the record files of the three folders yet, and the run copies
            # none (MB7), so the plan counts none either.
            record_files=FileTotals(file_count=0, total_size=0),
            place=BackupPlaceView(
                place=place.id,
                name=place.name,
                kind=place.kind,
                keeper=place.keeper,
                free_space=free,
                connected=connected,
                lost=place.lost,
            ),
            mode=mode_of(request),
        )

    def get_backup_progress(
        self, coordinator: PersonId, request: BackupRequest | RestoreRequest
    ) -> BackupProgress:
        """Returns how far a backup or restore has got.

        Use-case steps: UC-15 E3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and place that the request names exists (UC-15 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            files_verified: the files verified so far (UC-15 E3.1).
            files_missing: the files not yet copied (UC-15 E3.1).
            cards_that_may_be_erased: the cards whose files were all verified before the stop; they
                count as backed up (UC-15 E3.2; D-863).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._progress_of(request)

    def get_backup_removals(self, coordinator: PersonId, request: BackupRequest) -> BackupRemovals:
        """Returns what the backup would remove from the backup place.

        The backup removes what was erased since its last backup there, and replaces record files
        with their blanked version.

        Use-case steps: UC-15 V7.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and backup place that the request names exists (UC-15
                V7.1).

        Returns:
            Each field of the result and the data it comes from:
            erased_files: the files erased with «Borrar el archivo» since the last run (UC-15 V7.1;
                D-956).
            erased_message_texts: the texts of messages erased since the last run (UC-15 V7.1;
                D-957; BC1 view).
            erased_person_files: the person files anonymised or erased since the last run (UC-15
                V7.1; D-958; BC2 view).
            blanked_record_files: the record files whose answers a coordinator blanked (UC-15 V7.1;
                D-953; BC2 view).
            places_not_yet_cleaned: the other places that still hold such files, not cleaned until
                their next run (UC-15 V7.1; D-956).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            erased = self._erased_media_since(place)
            others = self._places_not_yet_cleaned()
        others.pop(place.id, None)
        # The messages, the person files and the blanked answers come from the record files,
        # which no port gives Media yet, and the run removes none of them (MB7), so each count
        # stays 0 until that view exists.
        return BackupRemovals(
            erased_files=tuple(erased),
            erased_message_texts=0,
            erased_person_files=0,
            blanked_record_files=0,
            places_not_yet_cleaned=tuple(others[p] for p in sorted(others, key=str)),
        )

    def get_backup_result(self, coordinator: PersonId, request: BackupRequest) -> BackupResult:
        """Returns the files that the backup copied, skipped and failed.

        Use-case steps: UC-15 main.4, UC-15 V7.3.

        Effects outside PACHA's files:
            Reads the place for the date of the last verification and the estimate (UC-15 main.4).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and backup place that the request names exists (UC-15
                main.4, UC-15 V7.3).

        Returns:
            Each field of the result and the data it comes from:
            deployments: for each deployment, the files verified, the place, the date and the
                deployment state (UC-15 main.4).
            cards_that_may_be_erased: the cards whose files are all verified (UC-15 main.4; D-302,
                D-863; C36.backedUp).
            estimated_time: the range from the bytes per second of the first minute (UC-15 main.4).
            record_files_verified: the record files verified against their signature (UC-15 main.4).
            place_left_not_yet_cleaned_list: the place leaves the list of backups not yet cleaned
                (UC-15 V7.3).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            deployments = chosen_deployments(request, self._request_media(place, request))
            figures = backup_rows.find_verified_figures(deployments)
            cards = backup_rows.find_cards_backed_up(deployments)
            held_erased = place.id in self._places_not_yet_cleaned()
        rows = []
        for deployment in deployments:
            verified = figures.get((place.id, deployment))
            # A deployment with no file verified on the place has no day to show; the failed
            # files follow in list_failed_files (UC-15 E2.1).
            if verified is None:
                continue
            state = self._ports.visits.find_deployment(deployment).state
            rows.append(
                DeploymentBackupResult(
                    deployment=deployment,
                    files_verified=verified[0],
                    backup_place=place.id,
                    verified_on=verified[1],
                    state=state,
                )
            )
        return BackupResult(
            deployments=tuple(rows),
            cards_that_may_be_erased=cards,
            # No port measures the bytes per second of a run's first minute yet, so the result
            # states no time (MB19).
            estimated_time=None,
            record_files_verified=0,
            place_left_not_yet_cleaned_list=not held_erased,
        )

    def get_backup_status(self, coordinator: PersonId, deployment: DeploymentId) -> BackupStatus:
        """Returns the verified copies of the deployment's media.

        Each copy comes with its backup place and the date it was verified.

        Use-case steps: UC-15 V1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            deployment: A deployment with this identifier exists (UC-15 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: the deployment asked about.
            copies: for each place, the date and the number of files verified (UC-15 V1.1;
                C40.verifiedAt).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            places = {place.id: place for place in self._find_places_holding(deployment)}
            figures = backup_rows.find_verified_figures([deployment])
        copies = (
            VerifiedCopyView(
                place=place.id,
                place_name=place.name,
                verified_on=figures[(place.id, deployment)][1],
                files_verified=figures[(place.id, deployment)][0],
            )
            for place in sorted(places.values(), key=lambda found: found.name)
        )
        return BackupStatus(deployment=deployment, copies=tuple(copies))

    # pylint: disable-next=too-many-locals  # Each local is one field of the preview's result.
    def get_card_import_preview(
        self, coordinator: PersonId, request: CardImportRequest
    ) -> CardImportPreview:
        """Returns what importing the card would create, before PACHA copies anything.

        The import would create the visit, the deployment, the files and the sequences.

        Use-case steps: UC-14 main.1, UC-14 V4.1, UC-14 E2.2, UC-14 E4.2, UC-14 E7.2, UC-14 E11.2,
        UC-14 E17.2, UC-14 E19.2.

        Preconditions:
            P3: The grouping interval, when given, is more than 0 seconds (UC-14 E9, UC-14 E9.1).

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 main.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            request: Every deployment, station, visit and medium that the request names exists
                (UC-14 main.1, UC-14 V4.1, UC-14 E2.2, UC-14 E7.2, UC-14 E11.2, UC-14 E19.2).

        Returns:
            Each field of the result and the data it comes from:
            card_label: the folder name, the card label (C36.label).
            visit: the first visit at the folder station that took a card out after the first photo;
                the camera serial breaks a tie (UC-14 main.2; D-683, D-664).
            other_visit_candidates: the other visits that took a card out at the station, for her to
                choose another (UC-14 main.3).
            file_count: the files read from the folder.
            total_size: the sum of the file sizes in bytes.
            span: the first and last time the camera wrote.
            carries_gps: whether any file carries GPS coordinates (QA-0).
            files_outside_period: files outside the deployment period, judged by confirmed times
                only (UC-14 E2.1; D-685).
            files_already_imported: files whose fingerprint a medium already holds (UC-14 main.2).
            clock_errors_on_arrival: for each visit that revised or retrieved the camera, the visit
                answer, else the arrival photo, else no evidence (UC-14 main.2; D-1036).
            grouping_interval: the interval she gave, or the 30 seconds that D-260 and D-399 set.
            sequence_count: the sequences the interval would make on this card (UC-14 main.2;
                D-260).
            suggested_interval: the interval PACHA suggests from the card (UC-14 main.2).
            interval_chart: the sequence count for a range of intervals (UC-14 main.2).
            camera_proposal: make, model and serial that the photos carry, proposed when the camera
                record leaves them empty (UC-14 main.2; UC-12 V6).
            metadata_warnings: the fields where the photos differ from the camera record (UC-14
                main.2).

        Raises:
            shared_kernel.errors.InvalidInputError: The card folder cannot be read (UC-14 E18),
                or the interval that she gave is 0 seconds or below (UC-14 E9).
        """
        interval = request.grouping_interval
        if interval is None:
            interval = GROUPING_INTERVAL_DEFAULT
        _require_grouping_interval(interval, _REQUEST_INPUT)
        files = self._card_files(request.card_folder, _REQUEST_INPUT)
        candidates = self._card_visits(request, files)
        the_visit = candidates[0]
        run = self._read_run(coordinator, confirmation_of(request, the_visit.visit), files)
        # The files she left out no longer belong to the card, so the counts skip them (E11.2).
        kept = [file for file in files if file.fingerprint not in request.excluded_files]
        on_visit = [file for file in kept if run.placement(file) == the_visit.deployment]
        timed = [corrected_time(file, run) for file in kept if file.time is not None] or [
            run.camera_time(file) for file in kept
        ]
        shown_interval = None if request.time_lapse else interval
        chart = () if request.time_lapse else interval_chart(kept, run)
        with self._own.bound():
            recorded = records.recorded_fingerprints(str(file.fingerprint) for file in kept)
        camera = self._ports.visits.get_camera(the_visit.deployment)
        return CardImportPreview(
            card_label=request.card_folder,
            visit=the_visit,
            other_visit_candidates=tuple(candidates[1:]),
            file_count=len(kept),
            total_size=sum(file.size_bytes for file in kept),
            span=TimeSpan(first=min(timed), last=max(timed)),
            carries_gps=any(file.reading.carries_gps for file in kept),
            files_outside_period=len(outside_period(on_visit, run, run.deployment.period)),
            files_already_imported=sum(str(file.fingerprint) in recorded for file in kept),
            clock_errors_on_arrival=self._clock_errors(run, files),
            grouping_interval=shown_interval,
            sequence_count=sequence_count(kept, run, shown_interval),
            suggested_interval=suggest_interval(chart),
            interval_chart=chart,
            camera_proposal=camera_proposal(kept, camera),
            metadata_warnings=metadata_warnings(kept, camera),
        )

    def get_card_import_result(
        self, coordinator: PersonId, card_label: str, visit: VisitId
    ) -> CardImportResult:
        """Returns what the card import created: the card, its media and its sequences.

        Use-case steps: UC-14 main.4, UC-14 V1.3, UC-14 E3.1, UC-14 E6.1.

        Preconditions:
            P3: A card with this label is recorded at this visit, by this computer or, while it
                still copies, by another computer that recorded the card's first file (UC-14 main.4,
                UC-14 E16, UC-14 E16.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_label: The contract states no precondition on this argument.
            visit: A visit with this identifier exists (UC-14 main.4, UC-14 V1.3).

        Returns:
            Each field of the result and the data it comes from:
            card: the card made by the import (C36).
            visit: the visit that took the card out (A56).
            media_recorded: the media of the card, whoever recorded them (UC-14 E16.1).
            media_copied: the media whose copy matches its fingerprint (UC-14 main.4).
            sequence_count: the sequences of the card (A112).
            deployment_state: the deployment: Ingested when the visit is a retrieval, Active when it
                is a revision (UC-14 main.4; D-679).
            night_share: the share of night media, measured once per medium (UC-14 main.4; D-874).
            unverified_files: files recorded unverified because they could not be copied or checked
                (UC-14 main.4, E3.1).
            missing_files: files of the folder that never arrived, those whose bytes cannot be
                read among them (UC-14 main.4, E3.1).
            unreadable_videos: every file kept unreadable, with its reason: a video that cannot be
                decoded, a format that no reader opens (D-1048) or a recording that holds only sound
                (D-1052) (UC-14 E6.1). The reason is a value of UnreadableReason, which adds
                FormatNotRead and SoundOnly to the catalog's EndsBeforeLastFrame (C8 of D-1066,
                enumerations for fixed lists).
            files_left_out: files she left out, listed in the result (UC-14 E5.2, E11.2).
            timestamp_issues: files with a clock problem, such as a clip that disagrees with its
                stills (UC-14 main.4).
            replaced_files: files a repeated import replaced (UC-14 V1.3).
            added_files: files a repeated import added (UC-14 V1.3).
            classification: the models in use and the sequences they classify on this computer
                (UC-14 main.4; D-833, BC3 view).
            import_task: the background task of the import (UC-14 main.4; UC-50, BC7 view).

        Raises:
            DeploymentChangedMeanwhile: The deployment was deleted, or its dates changed so that it
                no longer holds the card (UC-14 E17, UC-14 E17.1).
            LookupError: No import recorded the card, so P3 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        label = folder_label(card_label)
        card = self._find_card(label)
        if card is None:
            message = f"no import recorded the card {label} (P3)"
            raise UnknownIdentifierError(message)
        deployment = self._ports.visits.find_deployment(card.deployment)
        media = self._media_of_card(card.id)
        if deployment.deleted_at is not None or not _overlaps(deployment.period, card.period):
            message = f"the deployment of {label} was deleted or changed from another computer"
            raise DeploymentChangedMeanwhile(message)
        missing, left_out = self._unrecorded_files(
            card_label, {row.fingerprint for _, row in media}
        )
        with self._own.bound():
            sequences = SequenceRow.select().where(
                SequenceRow.id.in_({medium.sequence for medium, _ in media})
            )
            # A repeated import replaced the files that it copied again and added the files that
            # it recorded, both from the start of the card's latest import (UC-14 V1.3; MQ9).
            replaced, added = repeat_counts(
                records.card_media(card.id), self._ports.changes.import_started_at(label)
            )
        return CardImportResult(
            card=card.id,
            visit=self._ports.visits.get_visit(visit),
            media_recorded=len(media),
            media_copied=sum(row.file_state == FileState.AVAILABLE for _, row in media),
            sequence_count=sequences.count(),
            deployment_state=deployment.state,
            night_share=_night_share(medium for medium, _ in media),
            unverified_files=tuple(
                _medium_view(medium, row)
                for medium, row in media
                if row.file_state == FileState.UNVERIFIED
            ),
            missing_files=missing,
            unreadable_videos=tuple(
                UnreadableVideo(
                    file_name=str(medium.file_name),
                    reason=UnreadableReason(str(row.file_state_reason)),
                )
                for medium, row in media
                if row.file_state == FileState.UNREADABLE
            ),
            files_left_out=left_out,
            timestamp_issues=tuple(
                FileTimestampIssue(
                    file_name=str(medium.file_name), issue=TimestampIssueKind.TIME_UNRECOVERABLE
                )
                for medium, _ in media
                if medium.time_unrecoverable
            ),
            replaced_files=replaced,
            added_files=added,
            classification=self._ports.card_work.classification_of(card.id),
            import_task=self._ports.card_work.import_task_of(label),
        )

    def get_card_reading_problem(
        self, coordinator: PersonId, card_folder: str
    ) -> CardReadingProblem:
        """Returns why the card folder cannot be read.

        Use-case steps: UC-14 E18.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E18.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            card_folder: the folder asked about.
            reason: lost or unreadable (CardProblem), from the attempt to read the folder (UC-14
                E18.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return CardReadingProblem(
            card_folder=card_folder, reason=self._ports.source.problem(card_folder)
        )

    # pylint: disable-next=too-many-locals  # A folder and an imported card read apart.
    def get_clock_check(self, coordinator: PersonId, card: CardId | str) -> ClockCheck:
        """Returns where the times of the card jump or leave the deployment's period.

        The result adds the control photos that PACHA offers and the clock's error on arrival at
        each visit that gives one.

        Use-case steps: UC-14 V14.1, UC-14 E4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: The card is an imported card with this identifier, or a card folder named for an
                import that is under way (UC-14 V14.1, UC-14 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            jumps: the places where the times jump by hours, days or a year, or leave the deployment
                period (UC-14 E4.1).
            control_photo_offers: photos attached to visit entries, media already marked camera
                setup, arrival photos a coordinator confirmed and any photo she picks; each offer's
                source is a value of the model's ControlPhotoSource, arrival photo included (UC-14
                E4.1, E19.3; D-363, D-421, D-650, D-1036, D-1086).
            clock_errors_on_arrival: for each visit that gives one, the visit answer or the arrival
                photo (UC-14 E4.1; D-1036).

        Raises:
            LookupError: No import recorded the card that the identifier names.
        """
        if isinstance(card, str):
            files = self._card_files(card, _CARD_INPUT)
            plain = CardImportRequest(
                card_folder=card,
                grouping_interval=None,
                time_lapse=False,
                folder_station=None,
                deployment=None,
                excluded_files=frozenset(),
                file_placements=(),
                control_photo_times=(),
                arrival_photo_answers=(),
            )
            visit = self._card_visits(plain, files)[0]
            run = self._read_run(coordinator, confirmation_of(plain, visit.visit), files)
            ordered = in_camera_numbering(files)
            # A file without a time of its own shows no jump of the clock, so it stays out.
            times = [run.camera_time(file) for file in ordered if file.time is not None]
            deployment, offers = run.deployment, []
            errors = self._clock_errors(run, files)
            deployment_id = visit.deployment
        else:
            found = self._find_card(card)
            if found is None:
                message = f"no import recorded the card {card}"
                raise UnknownIdentifierError(message)
            deployment_id = found.deployment
            deployment = self._ports.visits.find_deployment(deployment_id)
            with self._own.bound():
                media = records.card_media(found.id)
                setups = records.marked_setups(media)
            chosen = medium_of_each_path(media, deployment.period)
            shown = {path: medium.camera_timestamp for path, medium in chosen.items()}
            numbering = camera_numbering(shown)
            times = [shown[path] for path in numbering]
            # The check reads one time for each path (MI39), but she may pick either photo of one
            # path as a control photo, so both stay among the offers.
            place = {path: position for position, path in enumerate(numbering)}
            offers = [
                ControlPhotoOffer(
                    control_photo=medium.id,
                    source=ControlPhotoSource.MARKED_CAMERA_SETUP,
                    visit=None,
                    time_shown=medium.camera_timestamp,
                )
                for medium in sorted(media, key=lambda medium: place[medium.card_path])
                if medium.id in setups
            ]
            errors = self._visit_answers(deployment_id, found.taken_out_at)
        entries = self._ports.visits.entry_control_photos(deployment_id)
        return ClockCheck(
            jumps=tuple(clock_jumps(times, deployment.period)),
            control_photo_offers=(*entries, *offers),
            clock_errors_on_arrival=errors,
        )

    def get_cloud_connection(self, coordinator: PersonId) -> bool:
        """Returns whether this computer reaches the organisation's cloud store.

        Use-case steps: UC-15 E7.1.

        Effects outside PACHA's files:
            Asks the cloud store client whether the store answers (UC-15 E7.1, D-370).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).

        Returns:
            Each field of the result and the data it comes from:
            connected: this computer reaches the cloud store (UC-15 E7.1; D-370).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.cloud.reachable()

    def get_destination_problem(
        self, coordinator: PersonId, request: BackupRequest | RestoreRequest
    ) -> DestinationProblem:
        """Returns why the backup or restore destination cannot be used.

        Use-case steps: UC-15 E1.1.

        Preconditions:
            P3: The destination is unavailable or full (UC-15 E1).

        Effects outside PACHA's files:
            Reads whether the destination is connected and how much room it has (UC-15 E1.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and place that the request names exists (UC-15 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            problem: NotConnected when the destination is not connected to this computer, LacksRoom
                when it has too little room (UC-15 E1.1).
            needed: the bytes the backup or restore needs (UC-15 E1.1).
            free: the room free there (UC-15 E1.1).

        Raises:
            LookupError: No record made the place or the backup, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        if isinstance(request, BackupRequest):
            place = self._existing_place(request.backup_place)
            connected = self._ports.destination.connected(place.id)
            # A place that is not connected cannot report its room, and the field free has no
            # empty value, so 0 stands for the room it cannot report (UC-15 E1.1; MB26).
            free = self._ports.destination.free_space(place.id) if connected else 0
        else:
            # A restore writes into the cloud store and reads the backup, so either one that does
            # not answer stops it (UC-15 E1.2; MB20).
            backup = self._existing_place(request.backup)
            connected = self._ports.cloud.reachable() and self._ports.destination.connected(
                backup.id
            )
            free = self._ports.cloud.free_space() if connected else 0
        problem = DestinationProblemKind.LACKS_ROOM
        if not connected:
            problem = DestinationProblemKind.NOT_CONNECTED
        return DestinationProblem(problem=problem, needed=self._bytes_needed(request), free=free)

    def get_folder_station(self, coordinator: PersonId, card_folder: str) -> FolderStation:
        """Returns the station that a card folder's name stands for, and the name for its mapping.

        Use-case steps: UC-14 main.1, UC-14 V4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            station: the station of the saved mapping of the folder's name, else of its code, else
                the station with that code (C22.code); None when the name matches no station (UC-14
                main.1, V9.2).
            folder_name: the name under which save_folder_mapping keeps a mapping of this folder:
                the code that the pattern reads, which serves the camera's later cards, else the
                folder's own name without a copy's prefix (UC-14 V9.2, V11.1).

        Raises:
            shared_kernel.errors.InvalidInputError: The folder has no name of its own, as when she
                gives a memory card's drive root (MQ22 in docs/design/media.md).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        try:
            label = folder_label(card_folder)
        except ValueError as nameless:
            raise InvalidInputError(_CARD_FOLDER_INPUT, _NAMELESS_FOLDER) from nameless
        with self._own.bound():
            pattern = records.folder_name_pattern()
            mappings = records.folder_mappings()
        return FolderStation(
            station=station_of(label, pattern, mappings, self._ports.visits.find_station),
            folder_name=mapping_name(label, pattern),
        )

    def get_free_space_check(self, coordinator: PersonId, card_folder: str) -> FreeSpaceCheck:
        """Returns whether this computer has room for the card's files.

        Use-case steps: UC-14 E8.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E8.1).
            Reads the free room of the volume that holds the local store (UC-14 E8.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            card_size: the sum of the file sizes in bytes (UC-14 E8.1).
            free_space: the free room of the volume that holds the local store.
            minimum_free: the 2 GB the local store keeps free (CE-3).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        return FreeSpaceCheck(
            card_size=sum(file.size_bytes for file in files),
            free_space=self._ports.store.free_space(),
            minimum_free=MINIMUM_FREE_BYTES,
        )

    def get_free_space_result(
        self, coordinator: PersonId, this_computer: ComputerKeyId
    ) -> FreeSpaceResult:
        """Returns the space that the last freeing returned and the files it kept.

        Use-case steps: UC-41 main.4, UC-41 E6.1, UC-41 E7.1.

        Effects outside PACHA's files:
            Reads which media this computer still holds, and the size of each file, in the local
            store (UC-41 main.4).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-41
                pre, QA-5, D-392).
            this_computer: The key is the key of the computer the coordinator works on (UC-41
                main.4).

        Returns:
            Each field of the result and the data it comes from:
            removed_files: the files removed from this computer (UC-41 main.4).
            files_still_here: the files not yet removed (UC-41 E6.1, E7.1).
            space_freed: the bytes freed, less the files kept (UC-41 main.4, E8.1).
            kept_files: each file kept, with BackupOnLostPlace, CloudCopyFailsFingerprint,
                CouldNotBeRemoved or NoConnection (UC-41 E7.1, E8.1).
            interrupted_by: ComputerWentOff or ConnectionDropped, absent when the removal ran to its
                end (UC-41 E6.1, E7.1).
        """
        # The local API admits only a coordinator (QA-5, D-190), and a core serves one computer, so
        # neither argument is read again here (UC-41 main.4).
        del coordinator, this_computer
        with self._own.bound():
            return freeing_rows.find_result(self._ports.store.held_among)

    def get_grouping_interval_check(
        self, coordinator: PersonId, grouping_interval: dt.timedelta
    ) -> GroupingIntervalCheck:
        """Returns whether the grouping interval is more than 0 seconds, the only limit it has.

        Use-case steps: UC-14 E9.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            grouping_interval: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            valid: the interval is more than 0 seconds (UC-14 E9.1).
            minimum_exclusive: the lower limit, which the interval must exceed.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return GroupingIntervalCheck(
            valid=grouping_interval > GROUPING_INTERVAL_FLOOR,
            minimum_exclusive=GROUPING_INTERVAL_FLOOR,
        )

    def get_lost_medium(self, coordinator: PersonId, medium: MediaId) -> LostMediumView:
        """Returns a lost medium's record: whether the record stays and what became of its sequence.

        Use-case steps: UC-14 E13.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            medium: A medium with this identifier exists (UC-14 E13.3).

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium.
            lost: the file state is lost (C5.fileState).
            lost_reason: the reason she gave (C5.fileStateReason).
            record_kept: a lost medium keeps its record and metadata (UC-14 E13.3).
            sequence_mark: the mark of its sequence: Withdrawn when it left annotation, else
                Incomplete (UC-14 E13.2, E13.3; C6.withdrawn, C6.incomplete).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No record made the medium, against P2.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            found = restore_rows.find_medium(medium)
            withdrawn = found is not None and restore_rows.find_sequence_withdrawn(
                found[0].sequence
            )
        if found is None:
            message = f"no record made the medium {medium}"
            raise UnknownIdentifierError(message)
        _, row = found
        return LostMediumView(
            medium=medium,
            lost=row.file_state == FileState.LOST.value,
            lost_reason=row.file_state_reason,
            # A lost medium keeps its record and its metadata (UC-14 E13.3; D-302).
            record_kept=True,
            sequence_mark=SequenceMark.WITHDRAWN if withdrawn else SequenceMark.INCOMPLETE,
        )

    def get_lost_place_effect(
        self, coordinator: PersonId, backup_place: BackupPlaceId
    ) -> LostPlaceEffect:
        """Returns the media that lose their verified copy when the place is lost.

        Use-case steps: UC-15 V6.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            backup_place: A backup place with this identifier exists (UC-15 V6.2).

        Returns:
            Each field of the result and the data it comes from:
            deployments_back_to_ingested: each Archived deployment left without a verified copy
                (UC-15 V6.2; D-913; BC4 view).
            cards_no_longer_backed_up: the cards whose only verified copy sat on the place (UC-15
                V6.2; D-863).
            not_yet_cleaned: the place stays on the list of backups not yet cleaned, marked lost,
                when it still holds erased items (UC-15 V6.2; D-956, D-958).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        place = self._existing_place(backup_place)
        with self._own.bound():
            placed = backup_rows.find_placed_media(place.id)
            leftover = self._places_not_yet_cleaned().get(place.id)
        cards, deployments = left_without_copy(placed)
        archived = (self._ports.visits.find_deployment(deployment) for deployment in deployments)
        codes = sorted(found.code for found in archived if found.state is DeploymentState.ARCHIVED)
        # The contract marks the place lost in the effect, since the effect is what recording the
        # place lost does, whether or not the record already arrived (UC-15 V6.2).
        not_cleaned = None if leftover is None else leftover.model_copy(update={"lost": True})
        return LostPlaceEffect(
            deployments_back_to_ingested=tuple(codes),
            cards_no_longer_backed_up=frozenset(cards),
            not_yet_cleaned=not_cleaned,
        )

    def get_media_move_result(
        self, coordinator: PersonId, media: set[MediaId], deployment: DeploymentId
    ) -> MediaMoveResult:
        """Returns where the moved media and their sequences ended up.

        Use-case steps: UC-14 V3.2, UC-14 V12.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            media: Every medium named exists (UC-14 V3.2, UC-14 V12.3).
            deployment: A deployment with this identifier exists (UC-14 V3.2).

        Returns:
            Each field of the result and the data it comes from:
            moved_media: the media moved (UC-14 V3.2).
            source: the old deployment: state, media, sequences and night share, computed again
                (UC-14 V3.2, V12.3).
            target: the target deployment, computed again (UC-14 V3.2, V12.3).
            card_moved_to: the visit that took the card out in the target deployment, when all its
                media moved (A56).
            target_station_protected: the target station is protected (C22.protectedSince; D-949,
                BC4 view).
            marked_dataset_versions: each dataset version that holds the sequences, with its
                evaluations and the media now elsewhere (UC-14 V12.3; BC3 view).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            selected = records.media_named(media)
        if not selected:
            message = "no medium of the move exists (P2)"
            raise UnknownIdentifierError(message)
        # Each moved medium keeps the deployment it left, since a card that moves whole keeps
        # no other trace of it (UC-14 V3.2; MQ8 in docs/design/media.md).
        left = next((m.moved_from for m in selected if m.moved_from is not None), None)
        source = selected[0].deployment if left is None else left
        with self._own.bound():
            in_source = records.deployment_media(source)
            in_target = records.deployment_media(deployment)
        reads = self._ports.visits
        moved_cards = self._cards_named({m.card for m in selected})
        moved_to = next(
            (card.taken_out_at for card in moved_cards if card.deployment == deployment), None
        )
        return MediaMoveResult(
            moved_media=len(media),
            source=deployment_figures(source, reads.find_deployment(source), in_source),
            target=deployment_figures(deployment, reads.find_deployment(deployment), in_target),
            card_moved_to=moved_to,
            target_station_protected=self._ports.changes.station_protected(deployment),
            marked_dataset_versions=self._ports.changes.dataset_marks(frozenset(media)),
        )

    def get_media_move_warning(
        self, coordinator: PersonId, media: set[MediaId], deployment: DeploymentId
    ) -> MediaMoveWarning:
        """Returns what moving the media would change in answers and batches.

        Use-case steps: UC-14 V12.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            media: Every medium named exists (UC-14 V12.1, UC-14 V3.1).
            deployment: A deployment with this identifier exists (UC-14 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            sequences_with_answers: sequences of the media that already carry answers (UC-14 V12.1).
            sequences_in_open_batches: sequences of the media that sit in open batches (UC-14
                V12.1).
        """
        # The local API lets only a coordinator call it, and the target changes no hold.
        del coordinator, deployment
        with self._own.bound():
            selected = records.media_named(media)
            sequences = {m.sequence for m in selected if m.sequence is not None}
            answered, batches = records.sequence_holds(sequences)
        return MediaMoveWarning(
            sequences_with_answers=len(answered), sequences_in_open_batches=len(batches)
        )

    def get_media_reference(
        self, member: PersonId, sequence: SequenceId, medium: MediaId, instant: dt.timedelta | None
    ) -> MediaReference:
        """Returns the pointer to a medium, and to an instant of a clip, that a message may carry.

        Use-case steps: UC-45 V5.1.

        Preconditions:
            P4: The instant, when given, lies within the clip's length, and only a clip takes an
                instant (UC-45 E4, UC-45 E4.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-45 pre).
            sequence: A sequence with this identifier exists (UC-45 V5.1).
            medium: A medium with this identifier exists and belongs to the sequence (UC-45 V5.1,
                UC-45 E4).
            instant: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium identifier (C5).
            instant: the moment of the clip, absent for a still (UC-45 V5.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No medium of the sequence has this
                identifier, against P3.
            shared_kernel.errors.InvalidInputError: A still takes the instant, or the instant lies
                outside the clip, against P4 (QR5 in docs/design/media.md).
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del member
        with self._own.bound():
            found = records.media_named([medium])
        if not found or found[0].sequence != sequence:
            message = f"the medium {medium} does not belong to the sequence {sequence}"
            raise UnknownIdentifierError(message)
        if not found[0].check_instant(instant):
            problem = "only a clip takes an instant, and the instant must lie within the clip"
            raise InvalidInputError(_INSTANT_INPUT, problem)
        return MediaReference(medium=medium, instant=instant)

    def get_media_time_bounds(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> MediaTimeBounds:
        """Returns the earliest and latest media times of the deployment.

        Use-case steps: UC-13 E6.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5, D-392).
            deployment: A deployment with this identifier exists (UC-13 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            first_medium_time: the time of the first medium with a confirmed time (UC-13 E6.1;
                D-664).
            last_confirmed_medium_time: the last medium with a confirmed time; a later photo with an
                unconfirmed time sets nothing (UC-13 E6.1; D-664).
            card: the card of the last medium (A55).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            media = records.deployment_media(deployment)
            labels = media_rows.card_labels({medium.card for medium in media})
        return media_queries.time_bounds(media, labels)

    def get_media_wait(self, annotator: PersonId, assignment: AssignmentId) -> MediaWait:
        """Returns the media of the assignment that have not arrived on this computer yet.

        Use-case steps: UC-02 E3.2, UC-02 E11.1.

        Effects outside PACHA's files:
            Reads which media this computer holds and the free room of its volume (UC-02 E11.1).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists and the annotator holds it (UC-02
                pre, UC-02 E3.2, UC-02 E11.1).

        Returns:
            Each field of the result and the data it comes from:
            sequences_waiting: the sequences of her batch whose media are not on this computer
                (UC-02 E3.2, E11.1).
            room_needed: the bytes that those media need (UC-02 E11.1).
            free_above_floor: the room free above the 2 GB the store keeps free (UC-02 E11.1; CE-3).
        """
        del annotator  # The local API lets only the holder ask (D-190).
        sequences = self._ports.assignments.get_batch_sequences(assignment)
        with self._own.bound():
            media = wait_rows.sequence_media(sequences)
        store = self._ports.store
        missing = [(sequence, size) for sequence, medium, size in media if not store.holds(medium)]
        return MediaWait(
            sequences_waiting=len({sequence for sequence, _ in missing}),
            room_needed=sum(size for _, size in missing),
            # The room may fall below the floor, and the screen then says how much is lacking,
            # so the figure keeps its sign (UC-02 E11.1, D-593).
            free_above_floor=store.free_space() - STORE_FLOOR_BYTES,
        )

    def get_medium(self, member: PersonId, medium: MediaId) -> MediaFile:
        """Returns one medium with its kind and content, and whether it opens.

        Use-case steps: UC-02 E1.1, UC-16 E1.1, UC-48 E7.1, UC-52 E2.1.

        Effects outside PACHA's files:
            Reads the file of the medium from the local store, and fetches it again from the cloud
            store when this computer holds none (UC-02 E1.1).
            Fetches the file again from the cloud store when this computer's copy does not open
            (UC-02 E1.1).
            A file in the recycle bin is never fetched: a coordinator sees the copy of this
            computer or none (UC-52 E2).

        Args:
            member: A person with this identifier exists in the organisation (UC-02 pre).
            medium: A medium with this identifier exists (UC-02 E1.1, UC-16 E1.1, UC-48 E7.1, UC-52
                E2.1).

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium identifier (C5).
            kind: still or clip (C5.kind), absent when the file is not shown.
            content: the file read from this computer, or fetched again from the cloud store; absent
                for a file in the recycle bin or a retained file shown to a non-coordinator, and
                for an erased file (UC-02 E14.1, UC-10 V7.2; D-956, D-968, D-1012). Absent too
                when this computer holds no file and the cloud store lacks it, does not answer or
                holds another file in its place (UC-02 E1.1, E3; UC-10 E20.1).
            opens: true when a reader decodes the file (UC-02 E1.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: Media's file holds no such medium, since
                the caller broke P2.
        """
        with self._own.bound():
            found = restore_rows.find_medium(medium)
        if found is None:
            message = f"no medium {medium} exists"
            raise UnknownIdentifierError(message)
        state = FileState(found[1].file_state)
        roles = self._ports.people.get_person(member).roles_in_force
        # An erased file shows to nobody, a file in the recycle bin only to a coordinator, who
        # may restore it, and a retained file only to a coordinator, whose folder keeps it
        # (UC-02 E14.1, UC-10 V7.2; D-956, D-968, D-1012).
        coordinators_only = state in {FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED}
        if state is FileState.ERASED or (coordinators_only and Role.COORDINATOR not in roles):
            return MediaFile(medium=medium, kind=None, content=None, opens=False)
        kind = MediaKind(found[1].kind)
        # A file in «Papelera» was removed from use, so only the copy that this computer still
        # holds shows, and nothing is fetched again (UC-52 E2; D-968, D-1012).
        if state is FileState.IN_THE_RECYCLE_BIN:
            here = self._local_copy(medium)
            opens = here is not None and decodes(here, kind)
            return MediaFile(medium=medium, kind=kind, content=here, opens=opens)
        try:
            return self._file_to_show(medium, kind)
        except ConnectionError:
            # The window marks a photo that does not open, so a silent cloud store reaches the
            # screen as such a photo and never as a failed request (B1; UC-02 E1.1).
            here = self._local_copy(medium)
            return MediaFile(medium=medium, kind=kind, content=here, opens=False)

    def get_preparation_progress(
        self, annotator: PersonId, sequence: SequenceId
    ) -> PreparationProgress:
        """Returns how far this computer has got in preparing the media of the sequence.

        Use-case steps: UC-02 E7.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists (UC-02 E7.1).

        Returns:
            Each field of the result and the data it comes from:
            stages: each stage the batch needs, such as the detector, the tracker and the species
                model, with its usual duration and whether it ended (UC-02 E7.1; D-852, D-980; BC3
                view).
            stages_left: the stages still running (UC-02 E7.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No medium of Media's file belongs to the
                sequence, against P2.
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del annotator
        with self._own.bound():
            known = media_rows.sequence_exists(sequence)
        if not known:
            message = f"no medium of Media's file belongs to the sequence {sequence}"
            raise UnknownIdentifierError(message)
        stages = self._ports.queries.stages_of(sequence)
        return PreparationProgress(
            stages=stages, stages_left=sum(1 for stage in stages if not stage.done)
        )

    def get_restore_password_check(
        self, coordinator: PersonId, request: RestoreRequest, backup_password: str
    ) -> RestorePasswordCheck:
        """Returns whether the password opens the backup that the restore reads.

        Use-case steps: UC-15 E6.1.

        Effects outside PACHA's files:
            Tries the password against the locked part and changes nothing (UC-15 E6.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: The backup place, when named, and the deployment, when named, exist (UC-15
                E6.1).
            backup_password: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            opens_coordinators_part: the password opens the coordinators' part of the backup (UC-15
                E6.1; D-861).
            password_given_on: the day the password was given, which the backup records (UC-15 V5.2,
                V8.4).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The named place is not recorded, against
                P2.
            shared_kernel.errors.UnknownIdentifierError: The organisation holds no backup password,
                so no backup of it exists (UC-15 V8; RQ3).
            ConnectionError: This computer does not reach the place that the restore reads, so
                the part can be neither opened nor found missing; the screen asks
                get_destination_problem first, which says that the backup is not connected
                (UC-15 E1; RQ10).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        given_on = self._password_day()
        media = self._restore_media(request)
        place = self._reading_place(media, request)
        # A restore that finds no place to read has no part to open, so the password opens none.
        opens = place is not None and self._ports.destination.opens_coordinators_part(
            place, backup_password
        )
        return RestorePasswordCheck(opens_coordinators_part=opens, password_given_on=given_on)

    def get_restore_plan(self, coordinator: PersonId, request: RestoreRequest) -> RestorePlan:
        """Returns the files that the restore would copy back.

        Use-case steps: UC-15 V5.1.

        Effects outside PACHA's files:
            Reads the backup place and the room free in the cloud store (UC-15 V5.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: The backup place, when named, and the deployment, when named, exist (UC-15
                V5.1).

        Returns:
            Each field of the result and the data it comes from:
            deployments: for each deployment, the number and size of its files (UC-15 V5.2).
            record_files: the record files that no computer holds, since the others come from the
                computers first (UC-15 V5.2, V5.4; D-267).
            free_space: the room free in the cloud store (UC-15 V5.2).
            password_given_on: the day the password that locks this backup was given (UC-15 V5.2).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The named place is not recorded, against
                P2.
            shared_kernel.errors.UnknownIdentifierError: The organisation holds no backup password,
                so no backup of it exists (UC-15 V8; RQ3).
            ConnectionError: The cloud store does not answer, so its free room is unknown (UC-15
                E7, B1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        plans = self._plan_restore(request)
        given_on = self._password_day()
        # B1: without the cloud store, PACHA cannot read its free room (UC-15 E7).
        if not self._ports.cloud.reachable():
            message = "the plan needs the room free in the cloud store, which does not answer"
            raise ConnectionError(message)
        return RestorePlan(
            deployments=tuple(plans),
            # No port gives Media the record files of the three folders yet (MB7).
            record_files=FileTotals(file_count=0, total_size=0),
            free_space=self._ports.cloud.free_space(),
            password_given_on=given_on,
        )

    def get_restore_result(self, coordinator: PersonId, request: RestoreRequest) -> RestoreResult:
        """Returns the files that the restore copied back, skipped and failed.

        Use-case steps: UC-14 V5.2, UC-15 V5.4, UC-15 E6.3.

        Effects outside PACHA's files:
            None. The design reads the backup place, and the result reads the account that the
            latest run of the request kept in Media's own file instead (RQ4).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            request: The backup place, when named, and the deployment, when named, exist (UC-14
                V5.2, UC-15 V5.4).

        Returns:
            Each field of the result and the data it comes from:
            restored: the files that the latest run of the request restored and verified, each in
                its folder, and none when no run served it (UC-14 V5.2, E15; UC-15 V5.4).
            skipped_erased: the files erased with «Borrar el archivo» or by an emptied «Papelera»,
                which a restore skips (UC-14 V5.2; D-956, D-968).
            failed: the files that the latest run failed to restore, and the unverified and
                unreadable media, to be imported again or marked lost (UC-15 V5.4, B1; D-302).
            coordinators_part_restored: false when she gave no password or it did not open that part
                in the latest run, and when no run served the request (UC-15 E6.3).
            estimated_time: the range from the bytes per second of the first minute (UC-15 V5.4).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The named place is not recorded, against
                P2.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        # The design reads the place for what a run restored (B2, B3), and no port keeps a
        # run's files, so each run keeps its own account in Media's file (RQ4, RQ6).
        media = self._restore_media(request)
        with self._own.bound():
            run = restore_rows.find_restore_run(request)
        return restore_result(media, request.backup, run)

    def get_storage_problem(self, coordinator: PersonId, source: ArchiveSource) -> StorageProblem:
        """Returns why the storage of the archive source cannot be read.

        Use-case steps: UC-14 E14.1.

        Effects outside PACHA's files:
            Tries to open the archive source and changes nothing (UC-14 E14.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            source: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            problem: FoldersNotShared, SignInExpired or StorageUnreachable, from the attempt to open
                the source (UC-14 E14.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.source.storage_problem(source)

    def get_time_correction_result(
        self, coordinator: PersonId, card: CardId
    ) -> TimeCorrectionResult:
        """Returns the new media times after the clock correction.

        Use-case steps: UC-14 V14.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: A card with this identifier exists (UC-14 V14.3).

        Returns:
            Each field of the result and the data it comes from:
            media_redated: media whose time differs from the camera time (UC-14 V14.3).
            night_share: the share of night media, measured again with the corrected times (UC-14
                V14.3).
            card_visit: the visit of the card, checked again with the corrected times (UC-14 V14.3).
            visit_changed: the corrected times point to another visit, for her to confirm (UC-14
                V14.3).
            files_outside_period: files whose corrected time is confirmed and lies outside the
                deployment period (UC-14 V14.3, E2.1; D-685).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        found = self._find_card(card)
        if found is None or found.taken_out_at is None:
            message = f"no import recorded the card {card} (P2)"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            media = records.card_media(found.id)
        reads = self._ports.visits
        card_visit = reads.get_visit(found.taken_out_at)
        best = card_visit.visit
        first = first_photo(media)
        # The corrected first photo places the card again, as at its import (D-683): the first
        # visit after it that took a card out, the camera serial breaking a tie.
        if first is not None:
            candidates = ordered_candidates(
                (visit, first.timestamp, reads.get_camera(visit.deployment).serial_number or "")
                for visit in reads.find_visits(None, found.deployment)
                if visit.deployment == found.deployment
            )
            best = candidates[0].visit if candidates else best
        period = reads.find_deployment(found.deployment).period
        return TimeCorrectionResult(
            media_redated=sum(m.timestamp != m.camera_timestamp for m in media),
            night_share=night_share(media),
            card_visit=card_visit,
            visit_changed=best != card_visit.visit,
            files_outside_period=outside_period_count(media, period),
        )

    def get_verified_copy_status(
        self, coordinator: PersonId, medium: MediaId
    ) -> VerifiedCopyStatus:
        """Returns whether a backup place holds a verified copy of the medium.

        Use-case steps: UC-14 E13.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            medium: A medium with this identifier exists (UC-14 E13.1).

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium.
            available: some copy of the medium counts as verified, so its place is not lost
                (C40.countsAsVerified).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No record made the medium, against P2.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            found = restore_rows.find_medium(medium)
            # An erased file has no copy that counts, whatever its rows say (MB23).
            counts = (
                found is not None
                and found[1].file_state != FileState.ERASED.value
                and restore_rows.held_anywhere(medium)
            )
        if found is None:
            message = f"no record made the medium {medium}"
            raise UnknownIdentifierError(message)
        return VerifiedCopyStatus(medium=medium, available=counts)

    def import_archive(self, coordinator: PersonId, confirmation: ArchiveConfirmation) -> None:
        """Imports the media of an archive folder under the proposed deployments.

        The archive holds many cards, and the deployments are those that get_archive_proposal showed
        and the coordinator confirmed. Use-case steps: UC-14 V9.3.

        Preconditions:
            P3: Every deployment she confirmed is one of the proposal's deployments, registered or
                built from the Epicollect entries (UC-14 V9.3).
            P4: Every card of a confirmed deployment has its visit, and the field register already
                holds each deployment that was new to PACHA (UC-14 V9.3, UC-14 V11.3).

        Postconditions:
            Q1: For each c of cards_to_import: a new card exists for each card of a confirmed
                deployment.
            Q2: For each c of cards_to_import: the card keeps the name of its folder.
            Q3: For each c of cards_to_import: the card belongs to the deployment of its own visit
                (UC-14 V9.4; D-683).
            Q4: For each c of cards_to_import: the card records the interval used: the
                organisation's default grouping interval, 30 seconds unless a coordinator changed it
                (C20.defaultGroupingInterval; D-260).
            Q5: For each c of cards_to_import: the card is recorded at the visit that took it out
                (UC-14 V9.4; D-683).
            Q6: For each m of confirmation.folder_mappings: the mapping keeps the folder name.
            Q7: For each m of confirmation.folder_mappings: the mapping names the station of folders
                with this name, so PACHA matches them later (UC-14 V9.2).
            Q8: For each f of new_files: a new medium of the card exists for the file.
            Q9: For each f of new_files: the medium is a still or a clip.
            Q10: For each f of new_files: the medium keeps the fingerprint computed at import
                (SHA-256, D-584).
            Q11: For each f of new_files: the medium keeps its size in bytes.
            Q12: For each f of new_files: the medium records when it was imported.
            Q13: For each f of new_files: the medium keeps the name the camera gave it.
            Q14: For each f of new_files: the archive confirmation carries no time-lapse choice
                (UC-14 V9.3), so each medium records activity detection.
            Q15: For each f of new_files: the medium keeps the time the camera wrote, beside the
                corrected time (UC-14 E4.3).
            Q16: For each f of new_files: the medium gets the camera time corrected by the clock
                error between its two readings (UC-14 E4.3, E19.3; D-1036).
            Q17: For each f of new_files: the medium records whether the file carries GPS
                coordinates (UC-14 main.2; QA-0).
            Q18: For each f of new_files: the medium names the coordinator who imported it (UC-14
                post; D-197).
            Q19: For each f of new_files: the medium belongs to the deployment of its card's visit
                (UC-14 V9.4; D-683).
            Q20: For each f of new_files: the medium belongs to its card.
            Q21: If a_sequence->isEmpty(): a new sequence exists when the file falls within no
                existing sequence of the card, and for every time-lapse photo (UC-14 V1.3, V4.1).
            Q22: If a_sequence->isEmpty(): the new sequence holds the medium.
            Q23: If a_sequence->notEmpty(): the file joins the sequence it falls within by the
                grouping interval (UC-14 V1.3).
            Q24: For each f of new_files and the copy of f matches its fingerprint: a file whose
                copy matches its fingerprint is available; any other stays unverified, its initial
                state (UC-14 main.4, E3.1; D-584).
            Q25: For each f of new_files and f is a video that no reader decodes: a video that no
                reader decodes is recorded unreadable, with its reason (UC-14 E6.1).
            Q26: For each f of new_files and the time of f is confirmed: the time of a file is
                confirmed when it belongs to the first photos of the card, or when no control photo,
                visit answer or arrival photo disagrees, or once E4 corrected it (UC-14 E2.1; D-664,
                D-685).
            Q27: For each f of new_files and f lies in a span that E4.3 cannot rebuild: a file in a
                span whose clock failure cannot be rebuilt keeps the camera time and is marked
                unrecoverable (UC-14 E4.3; D-981).
            Q29: For each f of new_files and f carries GPS: a file that carries GPS keeps the
                fingerprint of its shared copy, written without the tags (UC-14 main.4; D-881).
            Q30: For each f of new_files and the camera wrote a serial in f: the medium keeps the
                camera serial that the photo carries.
            Q31: For each f of new_files and f is a clip: a clip keeps its length.

        Effects outside PACHA's files:
            Copies the files of the confirmed cards from the source into the organisation's cloud
            store and checks each copy against the source's fingerprint. Inside one storage provider
            the copy does not pass through this computer, except for a file that carries GPS, which
            goes to the coordinators' folder and gets a shared copy without the tags made on this
            computer (UC-14 V9.4, D-355, D-881, QA-0).
            Reads the folder tree and the start of each file, never the whole photo, and never
            changes the source folders (UC-14 V9.2, UC-14 V9.4).
            From a folder on this computer, copies the next card only while the free room stays
            above 2 GB. Below that the import waits, says so in the list of background work and goes
            on when she frees room (UC-14 V9.4, UC-41).

        Arrival:
            Each file counts once its record arrives. A card imported inside the storage provider is
            recorded when its files are checked (UC-14 V9.4; D-370).

        Records:
            Card (D-265, D-580).
            FolderMapping (D-265, D-580).
            CardMedium (D-265, D-580).
            Sequence (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            confirmation: Every survey named in survey_choices exists, and every station named in
                folder_mappings exists (UC-14 V9.3, UC-14 V9.2).
        """
        # The task joins the list before the tree is read, which opens one photo per card folder,
        # so the coordinator sees it within a second (QA-9). The task counts whole cards, the
        # units that a cancel keeps (UC-14 V10.2). The task names its archive, so the import's
        # result finds the task by the archive (UC-14 V9.4; MQ19 in docs/design/media.md).
        progress = self._ports.work.start(
            TaskKind.ARCHIVE_IMPORT,
            coordinator,
            None,
            works_on=archive_named(confirmation.source),
        )
        with _showing_failure(progress):
            interval = self._ports.organisations.get_default_grouping_interval()
            tree = self._ports.source.read_tree(confirmation.source)
            cards = self._proposal_cards(tree, confirmation)
            # The list shows the cards done of the cards to import, and the time left from them,
            # once the import has counted its cards (UC-14 V9.4, UC-50 main.2, QA-9).
            progress.set_total(len(cards))
            for mapping in confirmation.folder_mappings:
                self._writer.append(
                    coordinator, FolderMapping.create(mapping.folder_name, mapping.station)
                )
            for done, proposed in enumerate(cards):
                confirmed = card_confirmation(proposed, interval)
                files = list(self._ports.source.files(confirmed.card_folder).files)
                run = self._read_run(coordinator, confirmed, files)
                # A card starts only when it leaves 2 GB free. The shell has no state for an
                # import that waits for room, so the import stops before the card, and the next
                # import of the archive starts at it (UC-14 V9.4; MI25 in docs/design/media.md).
                if not self._has_room(run):
                    progress.fail(f"{run.label} needs more room than this computer has free")
                    return
                # The archive's task names each card as its copy starts, so the result of the
                # card's import names the archive's task (UC-14 V9.4, UC-50).
                progress.work_on(Card.id_of(run.label))
                # A card with a problem copies whole, as any other, and waits for her answer
                # after the import (D-684): the archive asks nothing while it copies.
                if not self._copy_card(run, progress, _cards_before(done)):
                    progress.stopped()
                    return
                if not progress.advance(done + 1):
                    progress.stopped()
                    return
        progress.finish()

    def import_card(self, coordinator: PersonId, confirmation: CardImportConfirmation) -> None:
        """Imports a card: creates its media and groups them into sequences under the deployment.

        Use-case steps: UC-14 main.3, UC-14 V1.2.

        Preconditions:
            P4: A card not imported as time-lapse photos has a grouping interval, and the interval
                is more than 0 seconds; it has no upper bound (UC-14 E9, UC-14 E9.1, UC-14 main.1,
                UC-14 V4.1).
            P5: Each file that falls outside the deployment's period, comes from another camera or
                is recorded under another deployment is placed in a deployment or left out (UC-14
                E2, UC-14 E7, UC-14 E11).
            P6: When files carry no readable time, she chose to import them with the date of the
                file system or to leave them out (UC-14 E5, UC-14 E5.1).

        Postconditions:
            Q1: If a_card->isEmpty(): a new card exists, named by its folder.
            Q2: If a_card->isEmpty(): the card keeps the name of its folder, such as ST03_R1.
            Q3: If a_card->isEmpty(): the card belongs to the deployment of the visit that took it
                out.
            Q4: If a_card->isEmpty() and not confirmation.time_lapse: the card records the grouping
                interval it used (D-260). A time-lapse card makes no groups and records none.
            Q5: If a_card->isEmpty(): the card is recorded at the visit that took it out, one card
                to one visit (UC-14 post; D-647, D-651, D-683).
            Q6: For each f of new_files: a new medium of the card exists for the file.
            Q7: For each f of new_files: the medium is a still or a clip.
            Q8: For each f of new_files: the medium keeps the fingerprint computed at import
                (SHA-256, D-584).
            Q9: For each f of new_files: the medium keeps its size in bytes.
            Q10: For each f of new_files: the medium records when it was imported.
            Q11: For each f of new_files: the medium keeps the name the camera gave it.
            Q12: For each f of new_files: a time-lapse card gives time-lapse media (UC-14 V4.1).
            Q13: For each f of new_files: the medium keeps the time the camera wrote, beside the
                corrected time (UC-14 E4.3). A file without a readable time takes the date of the
                file system instead (UC-14 E5.2).
            Q14: For each f of new_files: the medium gets the camera time corrected by the clock
                error between its two readings (UC-14 E4.3, E19.3; D-1036).
            Q15: For each f of new_files: the medium records whether the file carries GPS
                coordinates (UC-14 main.2; QA-0).
            Q16: For each f of new_files: the medium names the coordinator who imported it (UC-14
                post; D-197).
            Q17: For each f of new_files: the medium belongs to the deployment of its visit, or to
                the one she chose for the file (UC-14 E2.2, E7.2, E11.2).
            Q18: For each f of new_files: the medium belongs to its card.
            Q19: If a_sequence->isEmpty(): a new sequence exists when the file falls within no
                existing sequence of the card, and for every time-lapse photo (UC-14 V1.3, V4.1).
            Q20: If a_sequence->isEmpty(): the new sequence holds the medium.
            Q21: If a_sequence->notEmpty(): the file joins the sequence it falls within by the
                grouping interval (UC-14 V1.3).
            Q22: For each f of new_files and the copy of f matches its fingerprint: a file whose
                copy matches its fingerprint is available; any other stays unverified, its initial
                state (UC-14 main.4, E3.1; D-584).
            Q23: For each f of new_files and f is a video that no reader decodes: a video that no
                reader decodes is recorded unreadable, with its reason (UC-14 E6.1).
            Q24: For each f of new_files and the time of f is confirmed: the time of a file is
                confirmed when it belongs to the first photos of the card, or when no control photo,
                visit answer or arrival photo disagrees, or once E4 corrected it (UC-14 E2.1; D-664,
                D-685).
            Q25: For each f of new_files and f lies in a span that E4.3 cannot rebuild, or f has no
                readable time: a file in a span whose clock failure cannot be rebuilt keeps the
                camera time and is marked unrecoverable (UC-14 E4.3; D-981). A file imported with
                the date of the file system gets the same mark, which gives its deployment timestamp
                issues (UC-14 E5.2; Deployment.timestampIssues).
            Q26: For each f of new_files and f is an arrival photo that she answered yes to: the
                arrival photo that she says shows the team arriving becomes a camera setup file
                (UC-14 E19.3).
            Q27: For each f of new_files and f carries GPS: a file that carries GPS keeps the
                fingerprint of its shared copy, written without the tags (UC-14 main.4; D-881).
            Q28: For each f of new_files and the camera wrote a serial in f: the medium keeps the
                camera serial that the photo carries.
            Q29: For each f of new_files and f is a clip: a clip keeps its length.

        Effects outside PACHA's files:
            Copies each new file onto this computer, one folder per card as the cards arrive
            (TC-11), and checks each copy against its fingerprint. A file that carries GPS goes to
            the coordinators' folder, and its shared copy, written without the tags, goes to the
            shared folder (UC-14 main.4, D-584, D-355, TC-11, QA-0).
            Reads each file of the card folder: its start for date, time and serial, and its digests
            (SHA-256 and QuickXorHash).

        Arrival:
            Each file counts once its record arrives. PACHA records each file as it copies it, so
            that another computer importing the same card meets the files already recorded and goes
            on with the rest (UC-14 main.4, E16; D-370).

        Records:
            Card (D-265, D-580).
            CardMedium (D-265, D-580).
            Sequence (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            confirmation: The visit named exists in the field register (UC-14 main.2, UC-14 main.3).
                Every deployment that confirmation.file_placements names exists, every visit of an
                arrival photo answer exists, and every control photo given by identifier is a medium
                PACHA holds (UC-14 E2.2, UC-14 E7.2, UC-14 E11.2, UC-14 E19.2, UC-14 E4.2).

        Raises:
            NoRoomForCard: The card's files would leave less than 2 GB free on this computer (UC-14
                E8, UC-14 E8.1).
            DeploymentChangedMeanwhile: The deployment was deleted, or its dates changed so that it
                no longer holds the card, from another computer (UC-14 E17).
            ValueError: The card folder cannot be read, though its preview read it (UC-14 E18).
            shared_kernel.errors.InvalidInputError: The interval is 0 seconds or below, or a
                card that is not time-lapse has none (UC-14 E9).
            OSError: When the card or the store failed while a file was copied. The file's medium
                stays recorded unverified, and the card is grouped when that file was its last
                (UC-14 E3.1).
        """
        # The refusal comes before the task, so it writes nothing (P4 of import_card).
        if confirmation.grouping_interval is not None or not confirmation.time_lapse:
            _require_grouping_interval(confirmation.grouping_interval, _CONFIRMATION_INPUT)
        # The task joins the list before the card is read: the read takes every byte of every file,
        # minutes for a card of thousands of photos, and QA-9 asks to see the task within a second.
        # The task names its card, so the import's result names the task (UC-14 main.4).
        progress = self._ports.work.start(
            TaskKind.IMPORT, coordinator, None, works_on=_card_of(confirmation.card_folder)
        )
        with _showing_failure(progress):
            run = self._prepare_import(coordinator, confirmation)
            # The read counted the files left to copy, so the list can now show the files done out
            # of that total and the time left (UC-50 main.2, QA-9). The total leaves out the files
            # that an earlier import copied and checked, and counts those it copies again (UC-14
            # V1.2).
            total = len(run.new_files)
            again = self._files_to_copy_again(run)
            progress.set_total(total + len(again))
            # A person may have cancelled the task while the card was read. Nothing is made yet,
            # so the cancel has nothing to discard (UC-14 V6, UC-50 E2).
            if not progress.advance(0):
                progress.stopped()
                return
            if not self._copy_card(run, progress, _files_done):
                progress.stopped()
                return
            if not self._copy_again(run, again, progress, total):
                progress.stopped()
                return
        progress.finish()

    def _files_to_copy_again(self, run: ImportRun) -> list[CardFile]:
        """Derived query: keeps the files of the card folder whose medium stays unverified.

        These are the files of list_files_to_copy_again whose earlier copy failed its check; a
        file that no medium holds is among the import's new files (UC-14 V1.1, V1.2).

        Args:
            run: What the import decided before it copied.

        Returns:
            The files, in the order they came, one per fingerprint and none that she left out.
        """
        with self._own.bound():
            states = records.file_states(str(file.fingerprint) for file in run.card_files)
        unverified = {
            fingerprint for fingerprint, state in states.items() if state is FileState.UNVERIFIED
        }
        kept = select_new_files(run.card_files, run.confirmation, set(states) - unverified)
        return [file for file in kept if str(file.fingerprint) in unverified]

    def _copy_again(
        self, run: ImportRun, files: list[CardFile], progress: TaskProgress, done: int
    ) -> bool:
        """Copy each unverified file again, and record its medium available when the copy matches.

        A copy that fails its check again leaves its medium unverified, as the earlier one did. A
        cancel stops at the file in hand and discards nothing: each file copied again replaced a
        copy that an earlier import recorded, so the card stays as that import left it, with the
        files replaced so far (UC-14 V1.2, E3.1; MQ9 in docs/design/media.md).

        Args:
            run: What the import decided before it copied.
            files: The files to copy again.
            progress: The task's progress report.
            done: The files that the import copied before these.

        Returns:
            False when a person cancelled the task, else True.
        """
        for number, file in enumerate(files, start=1):
            medium = CardMedium.id_of(file.fingerprint)
            with self._own.bound():
                path = records.recorded_path(medium)
            # The copy goes where the medium's record says, also when the card folder now gives the
            # file another name, so every store still finds it (MQ13 in docs/design/media.md).
            if path is not None and self._ports.store.copy_file(file, run.card_folder, path):
                self._record_available(run.coordinator, medium)
            if not progress.advance(done + number):
                return False
        return True

    def list_backups_holding_field_answers(
        self, coordinator: PersonId, field: ObservationFieldId
    ) -> list[str]:
        """Lists the backup places that still hold the blanked answers of the field.

        Use-case steps: UC-43 E8.3a.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre, UC-43 E8.2, D-953).
            field: An observation field with this identifier exists and a coordinator blanked its
                answers (UC-43 E8.3).

        Returns:
            Each field of the result and the data it comes from:
            name: the name of the place (C39.name).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No act blanked an answer of the field,
                against P2.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        blanked_at = self._ports.queries.get_blanking_time(field)
        with self._own.bound():
            places = self._find_places_run_before(blanked_at)
        return sorted(place.name for place in places)

    def list_backups_kept(self, coordinator: PersonId, person: PersonId) -> list[BackupHeld]:
        """Lists the backup places that the person keeps.

        Use-case steps: UC-36 V9.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-36
                pre, UC-36 V9.1).
            person: A person with this identifier exists in the organisation (UC-36 V9.1).

        Returns:
            Each field of the result and the data it comes from:
            backup: the place identifier (C39).
            place: the place name (C39.name).
            holds: what the place holds: the deployments whose media have a copy on it (UC-36 V9.1;
                A64).
            backed_up_on: the date of the last backup run to the place (C39.lastRunAt).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The organisation holds no such person,
                against P2.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        # P2: the people view refuses a person whom the organisation does not hold.
        self._ports.people.get_person(person)
        with self._own.bound():
            places = sorted(
                self._find_places_kept_by(person), key=lambda found: (found.name, str(found.id))
            )
            held = person_rows.find_deployments_held(self._own, (found.id for found in places))
        codes = {
            deployment: self._ports.visits.find_deployment(deployment).code
            for deployments in held.values()
            for deployment in deployments
        }
        # A place that no run reached holds no backup yet, so it has no date to show (RQ7).
        return [
            BackupHeld(
                backup=place.id,
                place=place.name,
                holds=holdings_text(codes[d] for d in held.get(place.id, ())),
                backed_up_on=place.last_run_at.date(),
            )
            for place in places
            if place.last_run_at is not None
        ]

    def list_backups_not_cleaned(self, coordinator: PersonId, message: MessageId) -> list[str]:
        """Lists the backup places that still hold the erased text.

        Use-case steps: UC-45 V7.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-45
                pre, UC-45 V7.1, D-957).
            message: A message with this identifier exists and its text was erased (UC-45 V7.3).

        Returns:
            Each field of the result and the data it comes from:
            name: the name of the place (C39.name).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        # A message that no coordinator erased breaks P2, and the view refuses it.
        erased_at = self._ports.queries.message_erased_at(message)
        with self._own.bound():
            return sorted(place.name for place in self._find_places_run_before(erased_at))

    def list_card_sequences(self, coordinator: PersonId, card: CardId) -> list[SequenceSummary]:
        """Lists the sequences of the card.

        Use-case steps: UC-14 V8.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: A card with this identifier exists (UC-14 V8.2).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence identifier (C6).
            media_count: the media of the sequence (A5).
            start: the first medium time.
            end: the last medium time.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        found = self._find_card(card)
        if found is None:
            message = f"no import recorded the card {card} (P2)"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            return sequence_summaries(records.card_media(found.id))

    def list_changed_sequences(
        self, coordinator: PersonId, card_label: str, visit: VisitId
    ) -> list[ChangedSequence]:
        """Lists the sequences that the repeated import changed.

        Use-case steps: UC-14 V1.4.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_label: The contract states no precondition on this argument.
            visit: A visit with this identifier exists (UC-14 V1.4).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence identifier (C6).
            gained_or_changed_photos: the repeated import added or replaced a medium of it (UC-14
                V1.4).
            is_new: the repeated import made the sequence (UC-14 V1.4).
            carries_answers: the sequence carries answers (UC-14 V1.4; BC1 view).
            authors: the people who answered it (UC-14 V1.4; BC1 view).
        """
        # The local API lets only a coordinator call it. One card goes to one visit (D-651), so the
        # card's label names the card, and the visit adds nothing to the read.
        del coordinator, visit
        label = folder_label(card_label)
        found = self._find_card(label)
        if found is None:
            message = f"no import recorded the card {label}"
            raise UnknownIdentifierError(message)
        # The latest import starts when its task joins the list, before it records any file
        # (QA-9), so every medium it added or copied again carries a later time (MQ9).
        since = self._ports.changes.import_started_at(label)
        with self._own.bound():
            media = records.card_media(found.id)
            answered, _ = records.sequence_holds({m.sequence for m in media if m.sequence})
        return changed_sequences(media, since, answered, self._ports.changes.authors_of)

    def list_failed_files(
        self, coordinator: PersonId, request: BackupRequest | RestoreRequest
    ) -> list[FailedFile]:
        """Lists the files that a backup or restore could not copy, each with its cause.

        Use-case steps: UC-15 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            request: Every deployment, card and place that the request names exists (UC-15 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            file_name: the name of the file (C110.fileName).
            card: the card of the file (C36.label).

        Raises:
            LookupError: No record made the place, so P2 does not hold.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        if isinstance(request, RestoreRequest):
            return self._failed_restore_files(request)
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            media = records.find_backup_media(place, request)
            # No record names a copy that failed right after its upload (MB14), so a file of the
            # request without a counting copy is one that the last run could not copy or verify,
            # whether its check failed or the run stopped first (MB17).
            failed = [
                medium
                for medium, chosen in media
                if chosen and not medium.erased and not counts_on(medium, place_lost=place.lost)
            ]
            labels = backup_rows.find_card_labels(medium.card for medium in failed)
        return [FailedFile(file_name=m.file_name, card=labels[m.card]) for m in failed]

    def list_field_missing_media(
        self, expert: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> list[MediaSummary]:
        """Lists the media of the field's sequence that this computer does not hold.

        Use-case steps: UC-18 E4.1.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-18 E4.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-18 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists (UC-18 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium identifier (C5).
            kind: still or clip (C5.kind).
            taken_at: the corrected time of the medium (C110.timestamp).
            status: why this computer lacks or cannot show the file, absent when it holds the file
                (C5.fileState; D-1012).
            duration: the length of a clip (C110.duration).
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del expert
        sequence = self._ports.queries.sequence_of_field(field_of_a_sequence)
        with self._own.bound():
            found = media_rows.media_of_sequences([sequence]).get(sequence, [])
        store = self._ports.store
        return [
            media_queries.summary_of(medium, held=False)
            for medium in found
            if not store.holds(medium.id)
        ]

    def list_files_in_other_deployment(
        self, coordinator: PersonId, card_folder: str
    ) -> list[FileInOtherDeployment]:
        """Lists the files that PACHA already holds under another deployment.

        Use-case steps: UC-14 E11.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E11.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            file: the file of the card folder (FileView).
            deployment: the deployment of the medium with the same fingerprint (A4).
            code: the deployment code (C2.code, BC4 view).
            survey_name: the name of its survey, when it has one (BC4 view).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        with self._own.bound():
            wanted = [str(file.fingerprint) for file in files]
            prints = MediaRow.select(MediaRow.id, MediaRow.fingerprint).where(
                MediaRow.fingerprint.in_(wanted)
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            by_id = {str(row.id): str(row.fingerprint) for row in prints}
            placed = CardMediumRow.select(CardMediumRow.id, CardMediumRow.deployment).where(
                CardMediumRow.id.in_(list(by_id))
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            held = {by_id[str(row.id)]: str(row.deployment) for row in placed}
        listed_files = []
        reads = self._ports.visits
        for file in files:
            if str(file.fingerprint) not in held:
                continue
            deployment = DeploymentId(uuid.UUID(held[str(file.fingerprint)]))
            listed_files.append(
                FileInOtherDeployment(
                    file=file.file_view(),
                    deployment=deployment,
                    code=reads.find_deployment(deployment).code,
                    survey_name=reads.survey_name_of(deployment),
                )
            )
        return listed_files

    def list_files_of_other_camera(
        self, coordinator: PersonId, card_folder: str, deployment: DeploymentId
    ) -> list[FileView]:
        """Lists the files that another camera took.

        Use-case steps: UC-14 E7.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E7.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.
            deployment: A deployment with this identifier exists (UC-14 E7.1).

        Returns:
            Each field of the result and the data it comes from:
            file: the file path in the card folder.
            file_name: the name the camera gave.
            size_bytes: the size on disk.
            time: the time the camera wrote, absent when unreadable.
            problem: the reason the file is listed (FileProblem).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        camera = self._ports.visits.get_camera(deployment)
        return [
            listed(f, FileProblem.FROM_ANOTHER_CAMERA) for f in from_other_camera(files, camera)
        ]

    def list_files_outside_period(
        self, coordinator: PersonId, card_folder: str, deployment: DeploymentId
    ) -> list[FileView]:
        """Lists the files whose time lies outside the deployment's period.

        Use-case steps: UC-14 E2.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E2.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.
            deployment: A deployment with this identifier exists (UC-14 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            file: the file path in the card folder.
            file_name: the name the camera gave.
            size_bytes: the size on disk.
            time: the time the camera wrote, absent when unreadable.
            problem: the reason the file is listed (FileProblem).
        """
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        plain = CardImportRequest(
            card_folder=card_folder,
            grouping_interval=None,
            time_lapse=False,
            folder_station=None,
            deployment=deployment,
            excluded_files=frozenset(),
            file_placements=(),
            control_photo_times=(),
            arrival_photo_answers=(),
        )
        visit = self._card_visits(plain, files)[0]
        run = self._read_run(coordinator, confirmation_of(plain, visit.visit), files)
        period = self._ports.visits.find_deployment(deployment).period
        return [
            listed(file, FileProblem.OUTSIDE_DEPLOYMENT_PERIOD)
            for file in outside_period(files, run, period)
        ]

    def list_files_recorded_by_other_import(
        self, coordinator: PersonId, card_label: str
    ) -> list[FileAlreadyRecorded]:
        """Lists the files of a card that another computer recorded.

        Use-case steps: UC-14 E16.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_label: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            file: the file path in the card folder.
            imported_by: the person who imported it (A27).
            imported_at: when it was imported (C5.importedAt).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        card = self._find_card(folder_label(card_label))
        if card is None:
            return []
        media = self._media_of_card(card.id)
        # The band of UC-14 E16.1 names the files that another computer recorded, so the files
        # that this computer's own imports recorded stay out.
        here = self._media_recorded_here(
            {MediaId(uuid.UUID(str(medium.id))) for medium, _ in media}
        )
        return [
            FileAlreadyRecorded(
                file=_path_of(medium),
                imported_by=PersonId(uuid.UUID(str(row.imported_by))),
                imported_at=dt.datetime.fromisoformat(str(row.imported_at)),
            )
            for medium, row in media
            if MediaId(uuid.UUID(str(medium.id))) not in here
        ]

    def list_files_to_copy_again(self, coordinator: PersonId, card_folder: str) -> list[FileToCopy]:
        """Lists the files of the card folder whose earlier copy failed its check or is missing.

        Use-case steps: UC-14 V1.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 V1.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            file: the file of the card folder (FileView).
            problem: FailedCheck when a medium with the fingerprint is not available, NeverCopied
                when none exists (UC-14 V1.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        files = self._card_files(card_folder, _CARD_FOLDER_INPUT)
        with self._own.bound():
            states = records.file_states(str(file.fingerprint) for file in files)
        return files_to_copy_again(files, states)

    def list_files_without_time(self, coordinator: PersonId, card_folder: str) -> list[FileView]:
        """Lists the files that carry no readable time.

        Use-case steps: UC-14 E5.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E5.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            file: the file path in the card folder.
            file_name: the name the camera gave.
            size_bytes: the size on disk.
            time: the time the camera wrote, absent when unreadable.
            problem: the reason the file is listed (FileProblem).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return [
            listed(file, FileProblem.NO_READABLE_TIME)
            for file in self._card_files(card_folder, _CARD_FOLDER_INPUT)
            if file.time is None
        ]

    def list_files_without_verified_copy(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> list[FileWithoutCopy]:
        """Lists the media of the deployment that have no verified copy.

        Use-case steps: UC-15 E8.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392).
            deployment: A deployment with this identifier exists (UC-15 E8.1).

        Returns:
            Each field of the result and the data it comes from:
            file_name: the name of the file (C110.fileName).
            card: the card of the file (C36.label).
            deployment: the deployment (A4).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            files = backup_rows.find_media_without_counting_copy(deployment)
        return [
            FileWithoutCopy(file_name=name, card=label, deployment=deployment)
            for name, label in files
        ]

    def list_free_space_previews(
        self, coordinator: PersonId, this_computer: ComputerKeyId, deployments: set[DeploymentId]
    ) -> list[FreeSpacePreview]:
        """Lists the space that freeing each deployment would return on this computer.

        Use-case steps: UC-41 main.1.

        Effects outside PACHA's files:
            Reads which media this computer still holds, and the size of each file, in the local
            store (UC-41 main.2).
            Reads the hash that the cloud store gives for the copy of each file (UC-41 main.2,
            D-584).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-41
                pre, QA-5, D-392).
            this_computer: The key is the key of the computer the coordinator works on (UC-41
                main.1).
            deployments: Every deployment named exists (UC-41 main.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: the deployment (A4).
            files_here: the files of the deployment still on this computer (UC-41 main.2).
            size_here: the size of those files in bytes (UC-41 main.2).
            files_without_verified_backup: files with no verified backup on a place that is not lost
                (UC-41 E1; D-913).
            files_without_whole_cloud_copy: files whose copy in the cloud store is missing or does
                not match the fingerprint (UC-41 E1; D-584).
            open_batches_here: the open batches of this computer's own assignments that need the
                files, and no one else's (UC-41 E2; D-976, D-415; BC1 view).
            dataset_versions: the dataset versions that reference the files (UC-41 E3; D-872; BC3
                view).
            runs_reading: the runs on this computer that read the files, training, evaluation or
                inference (UC-41 E5; D-976; BC3 view).

        Raises:
            ConnectionError: This computer has no connection, so PACHA cannot read the hash that
                the cloud store gives for each file (UC-41 E7).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        store = self._ports.store
        queries = self._ports.queries
        previews: list[FreeSpacePreview] = []
        for deployment in sorted(deployments, key=str):
            with self._own.bound():
                media = records.deployment_media(deployment)
                ids_here = store.held_among([medium.id for medium in media])
                here = [medium for medium in media if medium.id in ids_here]
                backed_up = restore_rows.backed_up_in({deployment})
                unbacked = [medium for medium in here if medium.id not in backed_up]
            # Each hash comes from the cloud store, so a computer without a connection raises
            # ConnectionError here and the screen says that freeing space needs one (UC-41 E7).
            mismatched = [medium for medium in here if not self._cloud_copy_matches(medium)]
            previews.append(
                FreeSpacePreview(
                    deployment=deployment,
                    files_here=len(here),
                    size_here=sum(medium.size_bytes for medium in here),
                    files_without_verified_backup=tuple(sorted(m.file_name for m in unbacked)),
                    files_without_whole_cloud_copy=tuple(sorted(m.file_name for m in mismatched)),
                    open_batches_here=queries.batches_needing_here(ids_here, coordinator),
                    dataset_versions=queries.versions_referencing(ids_here),
                    runs_reading=queries.runs_reading_here(ids_here, this_computer),
                )
            )
        return previews

    def list_imports(self, coordinator: PersonId, survey: SurveyId) -> list[ImportedCard]:
        """Lists the cards imported for the survey, each with its model run state.

        Use-case steps: UC-52 V1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-52
                pre).
            survey: A survey with this identifier exists (UC-52 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            card: the card identifier (C36).
            deployment: the deployment of the card (A54).
            period_start: the start of the card period (C36.period).
            period_end: the end of the card period (C36.period).
            imported_by: the person who imported its last medium (A195, derived).
            imported_at: when its last medium was imported (C36.importedAt).
            computer: the computer that recorded it, from the record envelope (UC-52 V1.2; D-580).
            sequences: the sequences it gave (A112).
            media_unverified: the media still unverified (C5.fileState).
            model_run: whether a model has run on its sequences, after the import or later (UC-52
                V1.2; D-833; BC3 view).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        deployments = self._ports.queries.deployments_of_survey(survey)
        with self._own.bound():
            cards = media_rows.imported_cards(deployments)
        return [
            ImportedCard(
                card=card.card,
                deployment=card.deployment,
                period_start=card.period_start,
                period_end=card.period_end,
                imported_by=card.imported_by,
                imported_at=card.imported_at,
                # A record that has not arrived names no computer, so the card shows this one,
                # which holds the media it lists (QR4).
                computer=card.computer or str(self._ports.key),
                sequences=card.sequences,
                media_unverified=card.media_unverified,
                model_run=self._ports.queries.run_state_after(card.card),
            )
            for card in cards
        ]

    def list_inference_missing_media(
        self, member: PersonId, request: InferenceRequest
    ) -> list[MediaId]:
        """Lists the media of the request that this computer does not hold.

        Use-case steps: UC-33 E5.1.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-33 E5.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-33 pre).
            request: Every card, deployment, survey and batch of request.scope exists, and so does
                the named model (UC-33 pre, UC-33 main.1, UC-33 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            media: the identifier of each medium of the scope that this computer lacks (UC-33 E5.1).
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del member
        scope = request.scope
        deployments = set(scope.deployments)
        if scope.survey is not None:
            deployments |= self._ports.queries.deployments_of_survey(scope.survey)
        sequences = {
            sequence
            for batch in scope.batches
            for sequence in self._ports.assignments.sequences_of(batch)
        }
        with self._own.bound():
            wanted = media_rows.media_of_cards(scope.cards) | media_rows.media_of_deployments(
                deployments
            )
            wanted |= {
                medium.id
                for media in media_rows.media_of_sequences(sequences).values()
                for medium in media
            }
        store = self._ports.store
        return sorted((medium for medium in wanted if not store.holds(medium)), key=str)

    def list_media_not_on_this_computer(
        self, coordinator: PersonId, scope: ExportScope
    ) -> list[MediaId]:
        """Lists the media of the export scope that this computer does not hold.

        A medium in «Papelera» or erased goes into no package, so it is not listed (D-956, D-968).

        Use-case steps: UC-11 E5.1.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-11 E5.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-11
                pre).
            scope: Every survey and deployment of the scope exists (UC-11 pre, UC-11 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            media: the identifier of each medium of the scope that this computer lacks (UC-11 E5.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        offsets = self._ports.visits.deployments_in(scope)
        with self._own.bound():
            in_scope = scope_rows.find_media_in(offsets, scope.period)
        store = self._ports.store
        return [medium for medium in in_scope if not store.holds(medium)]

    def list_media_shortfalls(self, coordinator: PersonId) -> list[MediaShortfall]:
        """Lists the people whose computers lack the media of their assignments.

        Use-case steps: UC-07 E8.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-07
                pre).

        Returns:
            Each field of the result and the data it comes from:
            person: the person whose computer refused the media (UC-07 E8.1).
            batch: the batch whose media did not fit (UC-07 E8.1).
            sequences_waiting: the sequences that wait for their media (UC-07 E8.1).
            room_needed: the bytes that those media need (UC-07 E8.1).
            room_free_above_floor: the room free above the 2 GB the store keeps free (UC-07 E8.1;
                CE-3).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            reports = self._find_shortfall_reports()
        # An assignment that ended or was replaced no longer waits for media (UC-07 E8.1).
        waiting = [
            report
            for report in reports
            if self._ports.assignments.is_open(report.person, report.batch)
        ]
        return sorted(waiting, key=lambda report: (str(report.person), str(report.batch)))

    def list_same_name_files(self, coordinator: PersonId, card_folder: str) -> list[SameNameFiles]:
        """Lists the files of the card that share a name with another file.

        Use-case steps: UC-14 E10.1.

        Effects outside PACHA's files:
            Reads the file names, sizes, times and fingerprints of the card folder, and changes
            nothing (UC-14 E10.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            file_name: the shared name.
            files: the files with that name, told apart by their time and content (UC-14 E10.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return [
            SameNameFiles(file_name=name, files=tuple(file.file_view() for file in group))
            for name, group in same_name_groups(self._card_files(card_folder, _CARD_FOLDER_INPUT))
        ]

    def list_sequence_media(self, member: PersonId, sequence: SequenceId) -> list[MediaSummary]:
        """Lists the media of the sequence that a message may point to.

        Use-case steps: UC-45 E4.1.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-45 E4.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-45 pre).
            sequence: A sequence with this identifier exists (UC-45 E4.1, UC-45 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium identifier (C5).
            kind: still or clip (C5.kind).
            taken_at: the corrected time of the medium (C110.timestamp).
            status: why this computer lacks or cannot show the file, absent when it holds the file
                (C5.fileState; D-1012).
            duration: the length of a clip (C110.duration).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No medium of Media's file belongs to the
                sequence, against P2.
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del member
        with self._own.bound():
            found = media_rows.media_of_sequences([sequence]).get(sequence)
        if found is None:
            message = f"no medium of Media's file belongs to the sequence {sequence}"
            raise UnknownIdentifierError(message)
        store = self._ports.store
        return [media_queries.summary_of(medium, held=store.holds(medium.id)) for medium in found]

    def list_sequences_blocking_regroup(
        self, coordinator: PersonId, card: CardId
    ) -> list[BlockedSequence]:
        """Lists the sequences of the card that carry answers or sit in open batches.

        These sequences stop the card from regrouping.

        Use-case steps: UC-14 E12.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: A card with this identifier exists (UC-14 E12.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence identifier (C6).
            carries_answers: the sequence carries answers (UC-14 E12.1; BC1 view).
            open_batch: the open batch that holds it, when one does (UC-14 E12.1; BC1 view).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        found = self._find_card(card)
        if found is None:
            message = f"no import recorded the card {card} (P2)"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            sequences = {m.sequence for m in records.card_media(found.id) if m.sequence}
            answered, batches = records.sequence_holds(sequences)
        return blocked_sequences(sequences, answered, batches, self._ports.changes.code_of)

    def list_unreadable_media(
        self,
        ml_practitioner: PersonId,
        dataset_version: DatasetVersionId,
        level: EvaluationLevel | None,
    ) -> list[UnreadableMedium]:
        """Lists the media of the dataset version that this computer cannot read.

        Use-case steps: UC-29 E5.1, UC-29 E11.1, UC-29 E21.1, UC-29 E23.1, UC-32 E5.1, UC-32 E9.1,
        UC-32 E15.1.

        Effects outside PACHA's files:
            Reads which media this computer holds in the local store (UC-29 E5.1).

        Args:
            ml_practitioner: A person with this identifier exists in the organisation (UC-29 pre,
                UC-32 pre).
            dataset_version: A dataset version with this identifier exists (UC-29 E5.1, UC-32 E5.1).
            level: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            medium: the medium identifier (C5).
            problem: why the medium cannot be read: unverified, unreadable, not on this computer,
                marked lost, erased or retained (UC-29 E11.1, E21.1; UC-32 E9.1, E15.1;
                C5.fileState).
        """
        # The local API admits any member of the organisation (D-190), so no role is read again.
        del ml_practitioner
        needed = self._ports.queries.media_of_version(dataset_version, level)
        with self._own.bound():
            found = media_rows.media_named(needed)
        store = self._ports.store
        problems = [
            (medium, media_queries.reading_problem(medium.state, held=store.holds(medium.id)))
            for medium in found
        ]
        return [
            UnreadableMedium(medium=medium.id, problem=problem)
            for medium, problem in problems
            if problem is not None
        ]

    def list_unsent_media(self, coordinator: PersonId, person: PersonId) -> list[UnsentMedia]:
        """Lists the media that the person has not sent to the cloud store yet.

        Use-case steps: UC-36 V10.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-36
                pre).
            person: A person with this identifier exists in the organisation (UC-36 V10.1).

        Returns:
            Each field of the result and the data it comes from:
            card: the card the media came from (C36.label).
            media_count: the media of the card that no CardUpload record covers yet, so a card half
                sent counts whole. A covered medium that is unverified or unreadable counts too
                (UC-10 V3.2, UC-36 V10.1).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        with self._own.bound():
            imported = self._find_media_imported_by(person)
        # Media's own file answers, because every computer receives the CardUpload that says a
        # card's media lie in the store. Synchronisation notes uploads only on the computer that
        # made them, so a coordinator's computer would count another person's photos as unsent
        # for good (D-1114; row RQ8 in docs/design/media.md). One call names all the media,
        # because a card holds thousands of them.
        covered = self._ports.in_store.recorded({medium.id for medium in imported})
        return unsent_by_card(imported, covered)

    def list_unverified_sequences(
        self, coordinator: PersonId, request: PartitionRequest
    ) -> list[UnverifiedSequence]:
        """Lists the sequences of the scope that hold an unverified or unreadable medium.

        Use-case steps: UC-06 E5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-06
                pre).
            request: Every survey, station, deployment, prioritised set, batch, camera and field
                that the request names exists (UC-06 E5.1, UC-06 main.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence identifier (C6).
            medium: the medium that is unverified or unreadable (C5).
            problem: Unverified or Unreadable (UC-06 E5.1; C5.fileState).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        sequences = self._ports.queries.sequences_in(request)
        with self._own.bound():
            grouped = media_rows.media_of_sequences(sequences)
        return [
            UnverifiedSequence(sequence=sequence, medium=medium.id, problem=problem)
            for sequence in sorted(grouped, key=str)
            for medium in grouped[sequence]
            if (problem := media_queries.sequence_problem(medium.state)) is not None
        ]

    # pylint: disable-next=too-many-locals  # One local per part of the two records that the act may write.
    def mark_medium_lost(
        self,
        coordinator: PersonId,
        medium: MediaId,
        reason: str,
        sequence_decision: LostMediumSequenceDecision,
    ) -> None:
        """Marks a medium lost with a reason and decides what happens to its sequence.

        No copy of the medium is left anywhere, and the sequence is either annotated from its
        remaining media or withdrawn. Use-case steps: UC-14 E13.2, UC-16 E10.2, UC-48 E8.3.

        Preconditions:
            P3: The file cannot be restored: it is unverified or unreadable, and no backup place
                holds a verified copy that counts; or it sits in the recycle bin or is erased (UC-14
                E13, UC-14 E13.1, D-302, UC-16 E10.2, UC-48 E8.3).

        Postconditions:
            Q1: If the file is unverified or unreadable: the medium is lost; its record and metadata
                stay (UC-14 E13.3; D-302).
            Q2: If the file is unverified or unreadable: the medium keeps the reason she gave.
            Q3: If the file is unverified or unreadable: the medium records when it was marked lost
                (D-371).
            Q4: If the file is unverified or unreadable: the sequence leaves annotation when she
                chose to withdraw it, or when every one of its media is lost (UC-14 E13.2, E13.3;
                D-302, D-537).
            Q5: If the file is in the recycle bin or erased: the medium keeps its file state, with
                its reason and its time, and only the decision about its sequence applies (UC-16
                E10.2, UC-48 E8.3; D-302).

        Arrival:
            The mark counts once its record arrives (D-370).

        Records:
            CardMedium (D-265, D-580).
            Sequence (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            medium: A medium with this identifier exists (UC-14 E13).
            reason: The reason she gives, such as «tarjeta formateada».
            sequence_decision: Whether the sequence is annotated from its remaining media or
                withdrawn from annotation (UC-14 E13.2).

        Raises:
            LookupError: The medium is not recorded, against P2.
            ValueError: A place not lost holds a copy of a damaged medium that counts, or the
                file is available, lost or retained, against P3.
        """
        with self._own.bound():
            found = restore_rows.find_medium(medium)
            # P2 and P3 hold when the window calls (UC-14 E13.1). The command still refuses a
            # medium whose file is whole or that a restore could repair, since a lost mark never
            # returns (D-302).
            if found is None:
                message = f"no medium {medium} is recorded"
                raise UnknownIdentifierError(message)
            card_medium, row = found
            gone = repairs.is_gone(FileState(row.file_state))
            if not gone and FileState(row.file_state) not in REPAIRABLE:
                message = f"the medium {medium} is neither damaged nor gone"
                raise ValueError(message)
            if not gone and restore_rows.held_anywhere(medium):
                message = (
                    f"a place not lost holds a verified copy of the medium {medium}, "
                    "which a restore brings back"
                )
                raise ValueError(message)
            sequence = SequenceRow.get_or_none(SequenceRow.id == card_medium.sequence)
            states = restore_rows.sequence_file_states(str(card_medium.sequence))
        now = self._ports.clock.now()
        withdraw = sequence_decision is LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION
        bodies: list[tuple[str, records.Body]] = []
        if not gone:
            changes: records.Body = {
                "file_state": FileState.LOST.value,
                "file_state_reason": reason,
                "file_state_since": str(to_column(now)),
            }
            bodies.append(("CardMedium", records.medium_body(card_medium, row, changes)))
        elif not withdraw:
            # The file keeps its state, so the record names the act that brings the sequence back
            # without the file (Q5; GF7 in docs/design/media.md).
            decided = records.gone_body(card_medium, row, NamedAct.DECIDED_AS_LOST, now)
            bodies.append(("CardMedium", decided))
        # The medium itself is among the states, still damaged, so the count of the others
        # that are lost tells whether it was the last one (UC-14 E13.3; D-537).
        last = not gone and sum(state is not FileState.LOST for state in states) <= 1
        if sequence is not None and not sequence.withdrawn and (withdraw or last):
            bodies.append(("Sequence", records.sequence_body(sequence, {"withdrawn": 1})))
        self._writer.append_bodies(coordinator, *bodies)

    def move_media(
        self, coordinator: PersonId, media: set[MediaId], deployment: DeploymentId
    ) -> None:
        """Moves media from their deployment to the deployment they belong to.

        The operation regroups the sequences that nobody has answered.

        The media were imported into the wrong deployment. Regrouping happens in both deployments,
        and a sequence that carries answers moves whole. Use-case steps: UC-14 V3.1, UC-14 V12.2.

        Preconditions:
            P4: The media do not already belong to the target deployment (UC-14 V3.1).

        Postconditions:
            Q1: For each m of moved: each moved medium belongs to the target deployment (UC-14
                V3.2).
            Q2: For each group g of a_new_group: a new sequence exists for each group of media that
                no answer and no open batch holds, in each deployment (UC-14 V3.2; D-681).
            Q3: For each m of g: each medium of an unanswered sequence joins the sequence of its new
                group.
            Q4: If old_sequence.media->isEmpty(): a sequence left without media ends as a record of
                removal (D-228). Sequences that carry answers or sit in an open batch keep their
                media and are never regrouped (UC-14 V12.1; D-681).
            Q5: For each c of moved_cards: when all the media of a card move, the card moves with
                them (UC-14 V3.2, V12.3).
            Q6: For each c of moved_cards: the card moves to the visit that took it out in the
                target deployment (UC-14 V3.2).

        Arrival:
            The move counts once its records arrive; both deployments' figures are derived from the
            records (UC-14 V3.2, V12.3; D-370).

        Records:
            CardMedium (D-265, D-580).
            Sequence (D-265, D-580).
            Card (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            media: Every medium named exists (UC-14 V3.1, UC-14 V12.2).
            deployment: A deployment with this identifier exists (UC-14 V3.1, UC-14 V12.2).
        """
        with self._own.bound():
            selected = records.media_named(media)
            touched = {m.sequence for m in selected if m.sequence is not None}
            members = records.sequence_media(touched)
        cards = {card.id: card for card in self._cards_named({m.card for m in selected})}
        plan = plan_move(selected, members, self._held(touched), deployment, cards)
        moved_cards = self._cards_moved_whole(plan.moved, list(cards.values()))
        # Each card that moves whole goes to the visit that took it out in its new deployment
        # (UC-14 V3.2). A card that keeps some media stays where it was.
        new_cards = [
            card.replace_deployment(deployment).replace_taken_out_at(
                self._ports.visits.taking_out(deployment, card.id)
            )
            for card in moved_cards
        ]
        change = plan.change
        self._writer.append(
            coordinator,
            *change.sequences,
            *new_cards,
            *self._night_measured(change.media),
            *change.removed,
            superseded=self._superseded(change),
        )

    def record_backup_keeper(
        self, coordinator: PersonId, backup_place: BackupPlaceId, keeper: PersonId
    ) -> None:
        """Names the person who keeps a backup place.

        The earlier keeper lost the coordinator role or was set inactive.

        Use-case steps: UC-36 V9.2.

        Postconditions:
            Q1: The place names the new keeper in place of the old one (UC-36 V9.2).

        Arrival:
            The change counts once its record arrives (D-370).

        Records:
            BackupPlace (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-36
                pre, QA-5, D-392).
            backup_place: A backup place with this identifier exists (UC-36 V9.2).
            keeper: The new keeper exists and holds the coordinator role (UC-36 V9.2, D-862).

        Raises:
            LookupError: The place is not recorded, against P2.
        """
        with self._own.bound():
            place = self._find_place(backup_place)
        # P2 holds when the window calls (UC-36 V9.1); a keeper of no recorded place has nothing
        # to keep, so the command stops before it writes.
        if place is None:
            message = f"the place {backup_place} is not recorded"
            raise UnknownIdentifierError(message)
        self._writer.append(coordinator, place.replace_keeper(keeper), act="record_backup_keeper")

    def record_backup_place_lost(self, coordinator: PersonId, backup_place: BackupPlaceId) -> None:
        """Records that a backup place is lost or has failed.

        The place's copies stop counting as verified.

        Use-case steps: UC-15 V6.1.

        Postconditions:
            Q1: The place is recorded lost; each copy on it stops counting as verified (UC-15 V6.2;
                D-913).

        Arrival:
            The record counts once it arrives (D-370).

        Records:
            BackupPlace (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392, UC-15 V6.1).
            backup_place: A backup place with this identifier exists (UC-15 V6.1).

        Raises:
            LookupError: No such place is recorded, against P2.
        """
        with self._own.bound():
            place = self._find_place(backup_place)
        if place is None:
            message = f"no backup place {backup_place} is recorded"
            raise UnknownIdentifierError(message)
        self._writer.append(coordinator, place.mark_lost(), act="record_backup_place_lost")

    def record_card_problem(
        self, coordinator: PersonId, card: CardId, problem: CardProblem, reason: str
    ) -> None:
        """Records that a card was lost or is unreadable, with the reason.

        Only that card's period then counts as worked without data. Use-case steps: UC-13 V12.1.

        Preconditions:
            P3: The card holds no media and has no failure recorded yet (UC-13 V12.1, UC-14 E18.2,
                I-10).

        Postconditions:
            Q1: A failure record exists for the card.
            Q2: The record says whether the card was lost or is unreadable.
            Q3: The record keeps the reason she gave.
            Q4: The failure belongs to its card; a card with a failure holds no media (UC-13 V12.1;
                D-668).

        Arrival:
            The record counts once it arrives (D-370).

        Records:
            CardFailure (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5, D-392).
            card: A card with this identifier exists (UC-13 V12.1).
            problem: The contract states no precondition on this argument.
            reason: The contract states no precondition on this argument.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: Media's file holds no such card, against
                P2.
            ValueError: The card holds media or has a failure already, against P3.
        """
        with self._own.bound():
            if not CardRow.select().where(CardRow.id == str(card)).exists():
                message = f"no card {card} is recorded"
                raise UnknownIdentifierError(message)
            if CardMediumRow.select().where(CardMediumRow.card == str(card)).exists():
                message = f"the card {card} holds media, so it was neither lost nor unreadable"
                raise ValueError(message)
            if CardFailureRow.select().where(CardFailureRow.card == str(card)).exists():
                message = f"the card {card} has a failure recorded already"
                raise ValueError(message)
        self._writer.append(coordinator, CardFailure.create(card, problem, reason))

    def regroup_sequences(
        self, coordinator: PersonId, card: CardId, grouping_interval: dt.timedelta
    ) -> None:
        """Groups the media of an imported card into sequences again with a new grouping interval.

        The regrouping happens before anyone answers the sequences.

        Use-case steps: UC-14 V8.1.

        Preconditions:
            P3: The grouping interval is more than 0 seconds; it has no upper bound (UC-14 E9, UC-14
                E9.1).
            P4: The card was not imported as time-lapse photos, which are one sequence each and
                never regroup (UC-14 V8.title, UC-14 V4.2).

        Postconditions:
            Q1: The card records the new interval it used.
            Q2: For each group g of a_new_group: a new sequence exists for each group of the new
                grouping.
            Q3: For each m of g: each medium joins the sequence of its group.
            Q4: If old_sequence.media->isEmpty(): each old sequence ends as a record of removal once
                it holds no medium (D-228).

        Arrival:
            The regrouping counts once its records arrive (UC-14 V8.2; D-370).

        Records:
            Card (D-265, D-580).
            Sequence (D-265, D-580).
            CardMedium (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            card: A card with this identifier exists (UC-14 V8.1).
            grouping_interval: The new interval, more than 0 seconds (UC-14 E9).

        Raises:
            shared_kernel.errors.InvalidInputError: The interval is 0 seconds or below (UC-14 E9).
            SequencesBlockRegroup: Some sequence of the card carries answers or sits in an open
                batch (UC-14 E12, UC-14 E12.1).
            LookupError: No import made the card, which P2 rules out for the caller.
        """
        _require_grouping_interval(grouping_interval, _INTERVAL_INPUT)
        a_card = self._find_card(card)
        if a_card is None:
            message = f"no import made the card {card}"
            raise UnknownIdentifierError(message)
        with self._own.bound():
            media = records.card_media(a_card.id)
        members = _members_by_sequence(media)
        held = self._held(set(members))
        if held:
            # Another computer may have answered a sequence or opened a batch while she chose
            # the interval, so the refusal comes from the rows and changes nothing (UC-14 E12).
            message = f"{len(held)} sequences of {a_card.label} carry answers or sit in batches"
            raise SequencesBlockRegroup(message)
        change = a_card.regroup(grouping_interval, media)
        self._writer.append(
            coordinator,
            *change.cards,
            *change.sequences,
            *change.media,
            *change.removed,
            superseded=self._superseded(change),
        )

    def remove_sequence_from_batch(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Removes the sequence from the annotator's batch.

        The removal happens when every one of its media is in the recycle bin or erased.

        Use-case steps: UC-02 E14.2.

        Preconditions:
            P3: Every medium of the sequence is in the recycle bin or erased (UC-02 E14, UC-02
                E14.1, UC-02 E14.2).
            P4: The annotator holds an open assignment on a batch that holds the sequence (UC-02
                pre, UC-02 E14.2).

        Postconditions:
            Q1: The sequence is withdrawn from annotation, so it enters no batch and leaves the one
                that holds it (UC-02 E14.2; D-302, D-537).

        Effects outside PACHA's files:
            Drops her unsaved work on the sequence, which was never saved as an answer, and tells
            her so (UC-02 E14.2).

        Arrival:
            The removal counts once its record arrives (D-370).

        Records:
            Sequence (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists (UC-02 E14.2).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: Media's file holds no such sequence,
                against P2.
            ValueError: A medium of the sequence is neither in the recycle bin nor erased, against
                P3. Annotation decides whether the annotator holds the sequence in an open batch,
                so P4 is not checked again here (UC-02 main.1).
        """
        with self._own.bound():
            row = SequenceRow.get_or_none(SequenceRow.id == str(sequence))
            if row is None:
                message = f"no sequence {sequence} is recorded"
                raise UnknownIdentifierError(message)
            states = restore_rows.sequence_file_states(str(sequence))
        if not all(repairs.is_gone(state) for state in states):
            message = f"a medium of the sequence {sequence} is neither in «Papelera» nor erased"
            raise ValueError(message)
        # A sequence that left annotation already takes no second record (UC-14 E13.3).
        if not row.withdrawn:
            self._writer.append_bodies(
                annotator, ("Sequence", records.sequence_body(row, {"withdrawn": 1}))
            )
        # Her work goes after the record, so a record that fails to save leaves her work whole
        # (D-577).
        self._ports.local_work.drop_unsaved_work(annotator, sequence)

    def restart_photo_transfer(self, member: PersonId, task: TaskId) -> None:
        """Starts again a cancelled photo transfer that the list of background work still shows.

        The transfer skips the photos already complete.

        Use-case steps: UC-50 V5.1.

        Preconditions:
            P3: The task is a cancelled photo transfer (UC-50 V5.1).

        Postconditions:
            Q1: The transfer runs again (UC-50 V5.2).

        Arrival:
            The restart counts once its record arrives, and records keep synchronising meanwhile
            (UC-50 V5.2; D-370).

        Records:
            PhotoTransfer (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier exists in the list of background work (UC-50 V5.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The list of background work holds no
                such task, against P2.
            ValueError: The task is no cancelled photo transfer, against P3.
        """
        standing = self._ports.card_work.standing_of(task)
        if standing is None:
            message = f"the list of background work holds no task {task}"
            raise UnknownIdentifierError(message)
        if not repairs.is_cancelled_photo_transfer(*standing):
            message = f"the task {task} is no cancelled photo transfer"
            raise ValueError(message)
        self._writer.append(member, PhotoTransfer.create(task, TaskState.RUNNING))

    def restore_from_backup(
        self, coordinator: PersonId, request: RestoreRequest, backup_password: str | None
    ) -> None:
        """Restores the media and the record files of a backup place into the cloud store.

        Each file returns to its folder, and the operation checks it as it comes back.

        The restore covers one deployment or everything. Use-case steps: UC-14 V5.1, UC-15 V5.3,
        UC-15 E6.2.

        Preconditions:
            P3: The password, when given, opens the coordinators' part of the backup. She may give
                none, because it is lost, and then the restore leaves that part out (UC-15 E6, UC-15
                E6.1, UC-15 E6.3).

        Postconditions:
            Q1: For each m of restorable with fileState unverified or unreadable: a medium that was
                unverified or unreadable is available again once its restored file matches its
                fingerprint (UC-14 V5.2; D-584).
            Q2: For each m of restorable with fileState unverified or unreadable: the medium records
                when it became available again.

        Effects outside PACHA's files:
            Copies each file of the backup back into its folder of the cloud store: the
            coordinators' part, after the password, into a new coordinators' folder shared only with
            coordinators; the record files of the third folder into a new third folder; the rest
            into the shared folder. One deployment restored into the current cloud store goes into
            its folders there (UC-15 V5.4, UC-14 V5.2, D-864, D-955, D-354).
            Takes the record files first from the computers that hold them, and restores from the
            backup only the record files that no computer holds. It checks each record file against
            its signature (UC-15 V5.4, D-267).
            Reads the backup place and checks each file as it comes back (UC-15 V5.4, D-584).
            Notes in Media's own file each file it restored and verified, with its folder, each
            file that failed its check, and whether the password opened the coordinators' part,
            so that get_restore_result shows this run (RQ4, RQ6, RQ11).

        Arrival:
            The state of a medium counts once its record arrives (D-370).

        Records:
            CardMedium (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392, UC-15 V5.3).
            request: The backup place, when named, and the deployment, when named, exist (UC-15
                V5.1, UC-14 V5.1).
            backup_password: The password of the coordinators' part, in clear text; None when
                it is lost, and the restore then leaves that part out (UC-15 E6.3).

        Raises:
            NoRoomOnDestination: The cloud store lacks the room for what the restore needs (UC-15
                E1, UC-15 V5.2).
            ValueError: The named place is not recorded, against P2.
            ConnectionError: The cloud store does not answer, so the restore copies nothing
                (UC-15 E7, B2).
        """
        with self._own.bound():
            unknown = request.backup is not None and self._find_place(request.backup) is None
            media = restore_rows.find_restore_media(request.deployment)
        # P2 holds when the window calls (UC-15 V5.1); a restore from no recorded place has
        # nothing to read, so it stops before it writes.
        if unknown:
            message = f"the place {request.backup} is not recorded"
            raise ValueError(message)
        locks = self._restore_locks(backup_password)
        work, unheld = plan_restore(media, request.backup, with_password=bool(locks))
        # Both refusals come before the list shows the restore, so a refused restore changes
        # nothing, not even the account of the request's earlier run (UC-15 E1, E7).
        if not self._ports.cloud.reachable():
            message = "the restore needs the cloud store, which does not answer"
            raise ConnectionError(message)
        # A retry continues from the last file restored and verified, so the files that the
        # cloud store already holds intact need neither a read nor room (B3; UC-15 E3.2).
        work = leave_out_held(work, self._held_in_cloud(work))
        needed = restore_bytes(work)
        free = self._ports.cloud.free_space()
        if free < needed:
            message = f"the restore needs {needed} bytes and the cloud store has {free} free"
            raise NoRoomOnDestination(message)
        # The shell has no kind of its own for a restore, and lists it as backup work with its
        # time range (UC-15 V5.4; UC-50).
        progress = self._ports.work.start(TaskKind.BACKUP, coordinator, len(work))
        with _showing_failure(progress):
            # The result of the request shows this run alone, since no port keeps what a run
            # restored (RQ4 in docs/design/media.md).
            with self._own.transaction():
                restore_rows.start_restore_run(
                    progress.task,
                    request,
                    part_opened=part_open_at_start(work, with_password=bool(locks)),
                )
            outcome = self._restore_all(coordinator, work, locks, progress)
            if outcome.cancelled:
                progress.stopped()
                return
        # A damaged file that no place holds stays damaged, so the list names it beside the
        # files that failed their check (UC-14 E13.1; B4).
        failed = tuple(medium.file_name for medium in unheld) + outcome.failed
        if failed:
            progress.fail(RunOutcome(cancelled=False, failed=failed).failure())
        else:
            progress.finish()

    def save_folder_mapping(
        self, coordinator: PersonId, folder_name: str, station: StationId
    ) -> None:
        """Saves that card folders with this name come from the station.

        PACHA then matches such a folder to its station the next time.

        Use-case steps: UC-14 main.1, UC-14 V4.1.

        Preconditions:
            P3: The folder's name matches no station by the project's pattern (UC-14 main.1, UC-14
                V9.2).

        Postconditions:
            Q1: The mapping keeps the folder name.
            Q2: The mapping names the station of folders with this name (UC-14 main.1).

        Arrival:
            The mapping counts once its record arrives (D-370).

        Records:
            FolderMapping (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392).
            folder_name: The contract states no precondition on this argument.
            station: A station with this identifier exists (UC-14 main.1, UC-14 V4.1).
        """
        self._writer.append(coordinator, FolderMapping.create(folder_name, station))

    def save_folder_name_pattern(self, coordinator: PersonId, folder_name_pattern: str) -> None:
        """Saves the pattern that card folder names follow.

        PACHA then reads the station and the revision from each name.

        Use-case steps: UC-14 V9.1.

        Postconditions:
            Q1: The organisation keeps the pattern, such as ST03_R1 for station ST03, revision 1
                (UC-14 V9.1).

        Arrival:
            The pattern counts once its record arrives (D-370).

        Records:
            FolderNamePattern (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, D-392, UC-14 V9.1).
            folder_name_pattern: The contract states no precondition on this argument.

        Raises:
            ValueError: When the pattern does not mark the station once with ``{station}``, marks
                ``{revision}`` twice or holds another brace (MI22 in docs/design/media.md).
        """
        organisation = self._ports.organisations.current()
        self._writer.append(
            coordinator, FolderNamePattern.create(organisation, folder_name_pattern)
        )

    def send_sequence_to_repair(
        self, member: PersonId, sequence: SequenceId, unsaved_work: UnsavedWork | None
    ) -> None:
        """Sends the sequence to repair because a medium does not open.

        The work done so far stays, and the coordinator restores the file or decides what happens to
        the sequence.

        Use-case steps: UC-02 E1.2, UC-16 E1.2, UC-16 E10.2.

        Preconditions:
            P4: A medium of the sequence fails to open even after PACHA fetched it again from the
                cloud store, or sits in the recycle bin or erased (UC-02 E1.1, UC-02 E1.2, UC-16
                E1.1, UC-16 E10.1, UC-16 E10.2).

        Postconditions:
            Q1: For each m of failing: each medium that still fails to open is unreadable, so the
                sequence is in repair and nobody answers from it (UC-02 E1.2; D-301).
            Q2: For each m of failing: the medium records when it became unreadable (D-371).
            Q3: For each medium of the sequence in the recycle bin or erased: the act writes the
                record of the medium with the file state unchanged and the keys act, media and
                since, so that PACHA sets the sequence aside and tells the coordinator (UC-16 E10.2;
                D-1114).

        Effects outside PACHA's files:
            Keeps on her computer what she had done on the sequence, so that it comes back with her
            work once the sequence is repaired (UC-02 E1.2, UC-02 V11, UC-16 E1.2).

        Arrival:
            The repair counts once its record arrives (D-370).

        Records:
            CardMedium (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists (UC-02 E1.2, UC-16 E1.2, UC-16 E10.2).
            unsaved_work: Every track and medium of the unsaved work belongs to the sequence (UC-02
                E1.2, UC-16 E1.2).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: Media's file holds no such sequence,
                against P2.
            ValueError: No medium of the sequence fails to open or is in the recycle bin or
                erased, against P4.
            ConnectionError: The cloud store does not answer, so the file cannot be fetched again.
        """
        with self._own.bound():
            if not records.find_sequences([sequence]):
                message = f"no sequence {sequence} is recorded"
                raise UnknownIdentifierError(message)
            held = records.sequence_media([sequence]).get(sequence, [])
        failing = [
            medium
            for medium in held
            if repairs.fails_to_open(
                medium.file_state, functools.partial(self._opens, medium.id, medium.kind)
            )
        ]
        gone = [medium.id for medium in held if repairs.is_gone(medium.file_state)]
        if not failing and not gone:
            message = f"no medium of the sequence {sequence} fails to open or is gone"
            raise ValueError(message)
        # Her work stays on her computer first, so a record that fails to save loses none of it
        # (D-577).
        if unsaved_work is not None:
            self._ports.local_work.keep_unsaved_work(member, sequence, unsaved_work)
        broken = [medium.id for medium in failing]
        self._append_repairs(member, broken, gone, NamedAct.SEQUENCE_TO_REPAIR)

    def send_track_to_repair(
        self,
        member: PersonId,
        track: TrackId,
        medium: MediaId,
        unsaved_choice: IndividualAnswer | None,
    ) -> None:
        """Sets the animal aside in repair because a view of it does not open or is in «Papelera».

        The operation keeps the choice made so far and tells the coordinator.

        Use-case steps: UC-48 E7.2, UC-48 E8.3.

        Preconditions:
            P5: The view fails to open even after PACHA fetched it again from the cloud store, or
                sits in the recycle bin or erased (UC-48 E7.1, UC-48 E7.2, UC-48 E8.1, UC-48 E8.3).

        Postconditions:
            Q1: If a_medium.fileState = #available and not a_medium.opens: a view that still fails
                to open is unreadable, so the animal waits in repair (UC-48 E7.2; D-301).
            Q2: If a_medium.fileState = #available and not a_medium.opens: the medium records when
                it became unreadable (D-371).
            Q3: If the view is in the recycle bin or erased: the act writes the record of the medium
                with the file state unchanged and the keys act, media and since, so that PACHA sets
                the animal aside and tells the coordinator (UC-48 E8.3; D-1114).

        Effects outside PACHA's files:
            Keeps on her computer the choice made so far for the animal, so that it comes back with
            her work once the view is repaired (UC-48 E7.2, UC-48 E8.3, UC-48 V5).

        Arrival:
            The repair counts once its record arrives (D-370).

        Records:
            CardMedium (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-48 pre).
            track: A track with this identifier exists (UC-48 E7.2, UC-48 E8.3).
            medium: A medium with this identifier exists and is a view of the track's sequence
                (UC-48 E7.1, UC-48 E8.1).
            unsaved_choice: Every medium that the unsaved choice names belongs to the track's
                sequence, and so does the individual's answer (UC-48 E7.2, UC-48 E8.3).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: Media's file holds no such medium,
                against P3.
            ValueError: The view neither fails to open nor is in the recycle bin or erased,
                against P5.
            ConnectionError: The cloud store does not answer, so the file cannot be fetched again.
        """
        with self._own.bound():
            found = restore_rows.find_medium(medium)
        if found is None:
            message = f"no medium {medium} is recorded"
            raise UnknownIdentifierError(message)
        state, kind = FileState(found[1].file_state), MediaKind(found[1].kind)
        fails = repairs.fails_to_open(state, functools.partial(self._opens, medium, kind))
        if not fails and not repairs.is_gone(state):
            message = f"the medium {medium} neither fails to open nor is gone"
            raise ValueError(message)
        # The choice stays on her computer first, so a record that fails to save loses none of it
        # (D-577).
        if unsaved_choice is not None:
            self._ports.local_work.keep_unsaved_choice(member, track, unsaved_choice)
        failing, gone = ([medium], []) if fails else ([], [medium])
        self._append_repairs(member, failing, gone, NamedAct.ANIMAL_TO_REPAIR)

    def _opens(self, medium: MediaId, kind: MediaKind) -> bool:
        """Tell whether the file that the screen shows for a medium opens (UC-02 E1.1).

        The repair asks the reader of get_medium, so a photo that the screen marks as one that
        does not open is never refused for repair as one that opens (P4: «still fails to open
        even after PACHA fetched it again»).

        Raises:
            ConnectionError: The cloud store does not answer, so nobody knows whether it opens.
        """
        return self._file_to_show(medium, kind).opens

    def _file_to_show(self, medium: MediaId, kind: MediaKind) -> MediaFile:
        """Read a medium's file from this computer, or fetch it again when that copy fails.

        A copy on this computer that decodes ends the read. A copy that is missing or does not
        decode comes again from the cloud store, so a damaged copy here never hides a photo whose
        cloud copy is whole (UC-02 E1.1).

        Returns:
            The file, and whether it opens. When the cloud store gives no file of the medium, the
            damaged copy of this computer stays the content, and a missing one leaves none.

        Raises:
            ConnectionError: No copy here decodes, and the cloud store does not answer.
        """
        here = self._local_copy(medium)
        if here is not None and decodes(here, kind):
            return MediaFile(medium=medium, kind=kind, content=here, opens=True)
        fetched = self._cloud_copy(medium)
        if fetched is None:
            return MediaFile(medium=medium, kind=kind, content=here, opens=False)
        return MediaFile(medium=medium, kind=kind, content=fetched, opens=decodes(fetched, kind))

    def _local_copy(self, medium: MediaId) -> bytes | None:
        """Read a medium's file from this computer, or give None when it holds none."""
        with suppress(FileNotFoundError):
            return self._ports.store.read(medium)
        return None

    def _cloud_copy(self, medium: MediaId) -> bytes | None:
        """Fetch a medium's file from the cloud store, as long as it is the one imported.

        Anyone with edit rights on the shared folder can put another photo in the file's place.
        Two computers that import different files of one card folder and name, each before it
        receives the other's records, record one path, and the later upload replaces the earlier
        file there (MR9 in docs/design/media.md). Neither photo may show as the medium's, because
        the annotator would answer from another photo (UC-10 E20.1, D-584).

        Returns:
            The file's bytes, or None when the cloud store holds no file of the medium or one
            that fits no fingerprint of its import.

        Raises:
            ConnectionError: The cloud store does not answer.
        """
        try:
            content = self._ports.cloud.fetch(medium)
        except FileNotFoundError:
            return None
        with self._own.bound():
            fingerprints = wait_rows.imported_fingerprints(medium)
        return content if MediaDigests.of(content).fingerprint in fingerprints else None

    def _append_repairs(
        self, member: PersonId, failing: list[MediaId], gone: list[MediaId], act: NamedAct
    ) -> None:
        """Record each failing medium as unreadable, and name each gone one with its state kept.

        One instant for the whole act lets the shell tell each coordinator once for a sequence
        with several such media (Q2 and Q3 of send_sequence_to_repair).
        """
        since = self._ports.clock.now()
        with self._own.bound():
            broken = [row for row in map(restore_rows.find_medium, failing) if row is not None]
            out_of_use = [row for row in map(restore_rows.find_medium, gone) if row is not None]
        bodies = [
            *(("CardMedium", records.repair_body(*row, act, since)) for row in broken),
            *(("CardMedium", records.gone_body(*row, act, since)) for row in out_of_use),
        ]
        self._writer.append_bodies(member, *bodies)

    def _cloud_copy_matches(self, medium: CardMedium) -> bool:
        """Tell whether the cloud store holds the file that this computer holds, whole (D-584).

        A file with GPS coordinates is checked against its original in the coordinators' folder
        and any other against its copy in the shared folder, which is where a restore puts each
        (D-881). A file that the cloud store lacks does not match.

        Raises:
            ConnectionError: The cloud store does not answer.
        """
        parts = restore_parts(medium, with_password=True)
        if not parts:
            return False
        try:
            return self._ports.cloud.hash_of(medium.id, parts[0].folder) == parts[0].fingerprint
        except FileNotFoundError:
            return False

    def _free_one(
        self, run: freeing_rows.FreeingRunId, medium: CardMedium, *, backed: bool
    ) -> None:
        """Remove one medium's local file when every check passes, and note what became of it.

        A file that fails a check, or that the system refuses to remove, stays on the computer
        with its reason, and the run goes on with the next file (UC-41 E8, E8.1).

        Raises:
            ConnectionError: The cloud store does not answer, which stops the whole run.
        """
        reason: KeptReason | None = None
        if not backed:
            reason = KeptReason.BACKUP_ON_LOST_PLACE
        elif not self._cloud_copy_matches(medium):
            reason = KeptReason.CLOUD_COPY_FAILS_FINGERPRINT
        else:
            try:
                self._ports.store.remove_file(medium.id)
            except OSError:
                reason = KeptReason.COULD_NOT_BE_REMOVED
        with self._own.transaction():
            if reason is None:
                freeing_rows.note_removed(run, medium.id)
            else:
                freeing_rows.note_kept(run, medium.id, reason)

    def set_backup_password(
        self, coordinator: PersonId, backup_password: str, repeated_password: str
    ) -> None:
        """Sets the password that protects the backup.

        The password locks the coordinators' part of the backups. Use-case steps: UC-15 V8.2.

        Preconditions:
            P2: The two entries are equal (UC-15 V8.3).
            P3: The organisation needs a new password: this is its first backup, or the first since
                a coordinator's role was removed (UC-15 V8.1, UC-15 main.4).

        Postconditions:
            Q1: The organisation keeps the password in protected form in the coordinators' folder,
                so later backups do not ask again (UC-15 V8.4).
            Q2: The password records the day it was given, so each backup says which password locks
                it (UC-15 V8.4; D-371).

        Effects outside PACHA's files:
            Writes the password in protected form into the coordinators' folder. The record never
            carries the password in clear text (UC-15 V8.4, D-354, D-861).

        Arrival:
            The password counts once its record arrives (D-370).

        Records:
            BackupPassword (D-265, D-580, D-354).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-15
                pre, QA-5, D-392, UC-15 V8.2).
            backup_password: The contract states no precondition on this argument.
            repeated_password: The contract states no precondition on this argument.
        """
        # Two entries that differ keep nothing, so get_backup_password_status still shows no new
        # password and the window asks for both entries again (UC-15 V8.3; MB21).
        if backup_password != repeated_password:
            return
        organisation = self._ports.organisations.current()
        protected = self._ports.destination.keep_password(backup_password)
        password = BackupPassword.create(organisation, protected, self._ports.clock.now())
        self._writer.append(coordinator, password)

    def _refuse_without_room(
        self, place: BackupPlace, steps: list[tuple[BackupMedium, Step]]
    ) -> None:
        """Refuse a run whose copies the place lacks the room for (guard X1; UC-15 E1).

        Raises:
            NoRoomOnDestination: The place has less room than the run's copies need.
        """
        needed = bytes_needed(steps)
        free = self._ports.destination.free_space(place.id)
        if free < needed:
            message = f"the backup needs {needed} bytes and the place has {free} free"
            raise NoRoomOnDestination(message)

    def _refuse_without_cloud(self, work: list[tuple[BackupMedium, Step]]) -> None:
        """Refuse a run that needs the cloud store while the cloud store does not answer.

        A medium that this computer does not hold comes from the cloud store («sin copia local»,
        D-969). Without a connection the run copies nothing, so no card turns backed up from half
        of its files (UC-15 E7; B4 of back_up_media).

        Raises:
            ConnectionError: A medium to copy lacks its local file, and the cloud store does not
                answer.
        """
        store = self._ports.store
        missing = [m for m, step in work if step is Step.COPY and not store.holds(m.id)]
        if missing and not self._ports.cloud.reachable():
            message = (
                f"the backup needs the cloud store for {len(missing)} files that this computer"
                " does not hold, and the cloud store does not answer"
            )
            raise ConnectionError(message)

    def _drop_erased(
        self,
        coordinator: PersonId,
        place: BackupPlace,
        steps: list[tuple[BackupMedium, Step]],
        passwords: tuple[ProtectedPassword, ...],
    ) -> None:
        """Remove the copies of erased files from the place, then record that it holds none.

        The records follow the removal, so a removal that fails leaves the copies counted until
        the next run drops them (UC-15 V7.3; D-956). A copy that already stopped counting keeps
        its record, since the record says the same. Every recorded password opens the
        coordinators' part, since an original stays under the password that locked it.
        """
        dropped = [medium for medium, step in steps if step is Step.DROP]
        if not dropped:
            return
        self._ports.destination.remove_listed_files(
            place.id, {medium.id for medium in dropped}, passwords
        )
        copies = [
            m.copy.drop() for m in dropped if m.copy is not None and m.copy.counts_as_verified
        ]
        self._writer.append(coordinator, *copies)

    def _copy_all(
        self,
        coordinator: PersonId,
        place: BackupPlace,
        passwords: tuple[ProtectedPassword, ...],
        work: list[tuple[BackupMedium, Step]],
        progress: TaskProgress,
    ) -> RunOutcome:
        """Copy or check each medium of the run in turn, and record each outcome at once.

        Each copy's record goes out as soon as the copy is checked, so a run that stops keeps
        every card whose files were all verified, and a retry continues from the last file
        verified (UC-15 E3.2; UC-50 V2). The first password locks the copies; a check again
        tries each one.

        Returns:
            Whether the person cancelled the run in the list, and the files that failed.
        """
        failed: list[str] = []
        for done, (medium, step) in enumerate(work, start=1):
            copy = self._back_up_medium(medium, step, place, passwords)
            if copy is not None:
                self._writer.append(coordinator, copy)
            if copy is None or not copy.counts_as_verified:
                failed.append(medium.file_name)
            if not progress.advance(done):
                return RunOutcome(cancelled=True, failed=tuple(failed))
        return RunOutcome(cancelled=False, failed=tuple(failed))

    def _back_up_medium(
        self,
        medium: BackupMedium,
        step: Step,
        place: BackupPlace,
        passwords: tuple[ProtectedPassword, ...],
    ) -> VerifiedCopy | None:
        """Copy or check one medium on the place, and give the copy that records the outcome.

        A file that fails its check records no counting copy, so its card does not count as
        backed up, and the next run copies it again (UC-15 E2.2; D-863). A copy locks its
        original with the newest password, the first; a check again passes an original that any
        recorded password opens, since each backup keeps its own password (UC-15 V8.4).

        Returns:
            A counting copy when every file of the medium passed its check, the earlier copy no
            longer counting when a check again failed, or None when the copy failed.
        """
        destination = self._ports.destination
        now = self._ports.clock.now()
        if step is Step.CHECK_AGAIN:
            parts = medium_parts(medium, passwords)
            if all(
                any(
                    destination.check_copy(place.id, medium.id, fingerprint, lock) for lock in locks
                )
                for fingerprint, locks in parts
            ):
                return VerifiedCopy.create(medium.id, place.id, now)
            return None if medium.copy is None else medium.copy.drop()
        files = self._files_of(medium, passwords[0])
        if files is not None and all(
            destination.copy_and_check(place.id, medium.id, *file) for file in files
        ):
            return VerifiedCopy.create(medium.id, place.id, now)
        # A failed upload leaves bytes that no copy's record names, so no later run would drop
        # them once the file is erased; they leave the place at once (D-956).
        if files is not None:
            destination.remove_listed_files(place.id, {medium.id}, passwords[:1])
        return None

    def _files_of(
        self, medium: BackupMedium, locked: ProtectedPassword
    ) -> list[tuple[bytes, ProtectedPassword | None]] | None:
        """Give the files that a medium leaves on a place, each with the password of its part.

        Returns:
            The original, and for a photo with GPS its members' copy too; None when no store
            gives the file, or a file differs from the fingerprint written at import.
        """
        content = self._content_of(medium.id)
        # The file must still be the one that the import fingerprinted, or the backup would keep
        # a damaged file as verified (D-584). The Rust digests compute the SHA-256 (D-1046).
        if content is None or MediaDigests.of(content).fingerprint != medium.fingerprint:
            return None
        if not medium.carries_gps:
            return [(content, None)]
        # The original with GPS lies in the coordinators' part, and the members' copy without
        # GPS in the plain part, so a backup whose password is lost still restores every photo
        # (D-861, D-881; UC-15 E6.4).
        files: list[tuple[bytes, ProtectedPassword | None]] = [(content, locked)]
        if medium.shared_copy_fingerprint is not None:
            shared = shared_copy_of(content)
            if (
                shared is None
                or MediaDigests.of(shared).fingerprint != medium.shared_copy_fingerprint
            ):
                return None
            files.append((shared, None))
        return files

    def _content_of(self, medium: MediaId) -> bytes | None:
        """Read a medium's file from the local store, or from the cloud store when it lacks one.

        Returns:
            The file's bytes, or None when neither store holds the file.

        Raises:
            ConnectionError: This computer holds no file, and the cloud store does not answer.
        """
        here = self._local_copy(medium)
        if here is not None:
            return here
        # A medium that this computer does not hold comes from the cloud store («sin copia
        # local», D-969).
        with suppress(FileNotFoundError):
            return self._ports.cloud.fetch(medium)
        return None

    def _restore_locks(self, backup_password: str | None) -> tuple[ProtectedPassword, ...]:
        """Give the passwords that may open the coordinators' part of the backup, the given first.

        rclone's crypt layer hides each original under the password of the run that copied it,
        so a place backed up before a new password holds originals under each (MB15). The given
        password opens the part, and every password that this computer holds opens the older
        originals. A lost password leaves the part out (UC-15 E6.3).

        Returns:
            The passwords in rclone's protected form; empty when the coordinator gave none.
        """
        if backup_password is None:
            return ()
        given = self._ports.destination.keep_password(backup_password)
        with self._own.bound():
            recorded = [p.protected_password for p in records.find_backup_passwords()]
        return (given, *(lock for lock in recorded if lock != given))

    def _held_in_cloud(self, work: list[RestoreWork]) -> set[tuple[MediaId, FolderKind]]:
        """Find the files of a restore that the cloud store already holds intact in their folders.

        The cloud store's SHA-256 must equal the fingerprint of the import, so a file that a
        stopped restore wrote but that the cloud store spoiled is written again (D-584).

        Returns:
            Each medium and folder whose file matches its fingerprint.
        """
        held: set[tuple[MediaId, FolderKind]] = set()
        for item in work:
            for part in item.parts:
                with suppress(FileNotFoundError):
                    if self._ports.cloud.hash_of(item.medium.id, part.folder) == part.fingerprint:
                        held.add((item.medium.id, part.folder))
        return held

    def _restore_all(
        self,
        coordinator: PersonId,
        work: list[RestoreWork],
        locks: tuple[ProtectedPassword, ...],
        progress: TaskProgress,
    ) -> RunOutcome:
        """Restore each medium in turn, note each one, and record each one that turns available.

        Each note and record go out as soon as the medium's files pass their checks, so a
        restore that stops keeps what it repaired (UC-15 E3.2; B3). A medium whose files fail
        their check is noted too, because a healthy photo takes no new state when its restore
        fails, so no row would show it (UC-15 V5.4, B1; RQ6 in docs/design/media.md).

        Returns:
            Whether the person cancelled the restore in the list, and the files that failed.
        """
        failed: list[str] = []
        for done, item in enumerate(work, start=1):
            if not self._restore_medium(item, locks):
                failed.append(item.medium.file_name)
                with self._own.transaction():
                    restore_rows.note_failed(progress.task, item.medium.id)
            else:
                # Note the file before its record. A stop between the two leaves the medium
                # damaged, so the retry restores and notes it again, whereas the reverse order
                # would leave a medium that no run lists.
                with self._own.transaction():
                    restore_rows.note_restored(
                        progress.task,
                        item.medium.id,
                        item.restored_folder,
                        opened_part=item.reads_locked_part,
                    )
                if item.becomes_available:
                    self._record_available(coordinator, item.medium.id)
            if not progress.advance(done):
                return RunOutcome(cancelled=True, failed=tuple(failed))
        return RunOutcome(cancelled=False, failed=tuple(failed))

    def _restore_medium(self, item: RestoreWork, locks: tuple[ProtectedPassword, ...]) -> bool:
        """Read each file of a medium from its place, check it, and write it into the cloud store.

        Returns:
            True when every file matched its fingerprint and the cloud store holds it intact.
        """
        for part in item.parts:
            if part.held:
                continue
            content = self._read_part(item, part, locks)
            if content is None or not self._ports.cloud.restore_file(
                item.medium.id, content, part.folder
            ):
                return False
        return True

    def _read_part(
        self, item: RestoreWork, part: RestorePart, locks: tuple[ProtectedPassword, ...]
    ) -> bytes | None:
        """Read one file of a medium from its place, as long as it matches its fingerprint.

        A file that differs from the fingerprint of its import never returns, so the cloud store
        never takes a damaged file as good (D-584). The Rust digests compute the SHA-256
        (D-1046).

        Returns:
            The file's bytes, or None when no password opens it or it fails its check.
        """
        for lock in locks if part.locked else (None,):
            with suppress(FileNotFoundError):
                content = self._ports.destination.read_file(item.place, item.medium.id, lock)
                if MediaDigests.of(content).fingerprint == part.fingerprint:
                    return content
        return None

    def _record_available(self, coordinator: PersonId, medium: MediaId) -> None:
        """Record that a medium's restored file matched its fingerprint (Q1 and Q2).

        The record gives the state again at a later time, which ends the check's mark on every
        computer, this one included (UC-10 E20.2; ``store_marks.keep_over_record``).
        """
        with self._own.bound():
            found = restore_rows.find_medium(medium)
        if found is None:
            return
        changes: records.Body = {
            "file_state": FileState.AVAILABLE.value,
            # The reason belonged to the damaged state, which ends here.
            "file_state_reason": None,
            "file_state_since": str(to_column(self._ports.clock.now())),
        }
        self._writer.append_bodies(
            coordinator, ("CardMedium", records.medium_body(*found, changes))
        )

    def _sequences_waiting(self, sequences: set[SequenceId]) -> set[SequenceId]:
        """Give the sequences that have a medium this computer does not hold (UC-16 E4.2)."""
        with self._own.bound():
            media = wait_rows.sequence_media(sequences)
        store = self._ports.store
        return {sequence for sequence, medium, _ in media if not store.holds(medium)}

    def _held(self, sequences: set[SequenceId]) -> set[SequenceId]:
        """Read which of the sequences an answer or an open batch holds (D-681).

        The design reads ObservationView and BatchView; Media notes each hold from Annotation's
        records in its own file instead, as the Media rows of accept_partition,
        record_sequence_answers and record_answer say (pacha.media.reactions).
        """
        with self._own.bound():
            return records.sequences_annotation_holds(sequences)

    def _superseded(self, change: CardChange) -> dict[MediaId, RecordId]:
        """Read the record that each changed medium's new record supersedes (MC9).

        A move, a regrouping or a correction writes a medium again, also in the sequence that
        the medium opens. Naming the latest record behind the medium's row marks the new record
        as one that only places the medium, so a discarded card still withdraws a medium whose
        file no computer holds (UC-14 E16.1, V15.2; D-580).
        """
        with self._own.bound():
            return records.latest_medium_records(medium.id for medium in change.media)

    def _cards_named(self, cards: set[CardId]) -> list[Card]:
        """Load the cards of some media, in the order of their identifiers."""
        found = [self._find_card(card) for card in sorted(cards, key=str)]
        return [card for card in found if card is not None]

    def _cards_moved_whole(self, moved: frozenset[MediaId], cards: list[Card]) -> list[Card]:
        """Derived query: keeps the cards whose every medium moves (UC-14 V3.2, def moved_cards).

        The design hands it the moved media alone; the cards of those media come along, since
        the service has already loaded them.

        Steps that call it: move_media 3.

        Args:
            moved: The media that move, held sequences' other media included.
            cards: The cards of those media.

        Returns:
            The cards that move whole.
        """
        whole: list[Card] = []
        for card in cards:
            with self._own.bound():
                media = records.card_media(card.id)
            if all(medium.id in moved for medium in media):
                whole.append(card)
        return whole

    @staticmethod
    def _clock_spans(
        media: list[CardMedium],
        visits: list[Visit],
        control_photo_times: list[ControlPhotoTime],
        offset: dt.timedelta,
    ) -> TimePlan:
        """Derived query: decides what the readings of the clock do to each medium (UC-14 E4.3).

        The design returns the spans between each pair of readings; plan_times, the rule of the
        import, gives what those spans decide for each file of a card already imported too (MC5
        in docs/design/media.md). A medium already marked unrecoverable stays out, because its
        row cannot tell a stopped clock from a file imported with the date of the file system
        (MC6).

        Steps that call it: correct_clock 5.

        Args:
            media: The media of the card.
            visits: The visits of the card's deployment, with their answers on the clock.
            control_photo_times: The control photos with the real times she gave.
            offset: The deployment's UTC offset, which a typed time lacks.

        Returns:
            The plan, by each file's path in the card folder. Two media of one path hold one
            place in the camera's numbering, so one correction serves both, except a medium
            already marked unrecoverable, which takes none (MI40).
        """
        timed = [m for m in media if not m.time_unrecoverable]
        by_path = medium_of_each_path(timed)
        named = {str(m.id): m for m in timed} | by_path
        readings = visit_readings(visits)
        for control in control_photo_times:
            photo = named.get(str(control.control_photo))
            if photo is None or control.real_time is None:
                continue
            error = photo.camera_timestamp - with_offset(control.real_time, offset)
            readings.append(
                ClockReading(photo.camera_timestamp, error, ReadingKind.CONTROL, photo.card_path)
            )
        return plan_times({p: m.camera_timestamp for p, m in by_path.items()}, readings)

    def _card_visits(self, request: CardImportRequest, files: list[CardFile]) -> list[CardVisit]:
        """Find the visits that may have taken the card out, the one that did first (UC-14 main.2).

        Args:
            request: What the coordinator gave: the folder's station or a deployment.
            files: Every file of the card folder.

        Returns:
            The visit that took the card out, then the other candidates.

        Raises:
            LookupError: When the card folder holds no file.
            UnknownIdentifierError: When no visit took a card out after the card's first photo,
                so the visits are not in PACHA yet (UC-14 V11 adds them).
        """
        # The card's first photo places the card, because its time is right (D-664, D-683). The
        # names of MI16 give that photo even in a wrapped folder, where the counter starts at the
        # card's first file. The camera times there may come from a stopped clock, and a photo
        # dated 2019 would attach the card to an earlier visit (MI16, D-1094).
        timed = sorted((f for f in files if f.time is not None), key=lambda f: natural_key(f.file))
        first = (timed or files)[0] if files else None
        if first is None:
            message = f"{request.card_folder} holds no file"
            raise LookupError(message)
        local = first.time if first.time is not None else first.file_system_time
        reads = self._ports.visits
        found = reads.find_visits(request.folder_station, request.deployment)
        candidates = ordered_candidates(
            (
                visit,
                local.replace(tzinfo=dt.timezone(reads.get_deployment(visit.visit).utc_offset)),
                reads.get_camera(visit.deployment).serial_number or "",
            )
            for visit in found
            if request.deployment is None or visit.deployment == request.deployment
        )
        if not candidates:
            message = f"no visit took {request.card_folder} out after its first photo"
            # The local API answers this one with 404, so the import screen tells it apart from a
            # fault and offers the station's entries (UC-14 V11.1).
            raise UnknownIdentifierError(message)
        return candidates

    def _arrival_photos(
        self, run: ImportRun, files: list[CardFile]
    ) -> list[tuple[VisitId, Visit, CardFile | None]]:
        """Find the arrival photo of each visit that revised or retrieved the camera on the card.

        The rule of D-1094 gives the arrival photo from the visit's control photo, which
        _control_photo_on_card finds on the card.

        Args:
            run: The reading of the card.
            files: Every file of the card folder.

        Returns:
            Each visit up to the one that took the card out, in the order of the visits, with its
            arrival photo, or None when the visit answered on the clock or nothing gives one.
        """
        reads = self._ports.visits
        tolerance = reads.arrival_photo_tolerance()
        phone = {offer.visit for offer in reads.entry_control_photos(run.visit.deployment)}
        ordered = in_camera_numbering(files)
        found: list[tuple[VisitId, Visit, CardFile | None]] = []
        visits = reads.get_visits_by_id(run.visit.deployment).items()
        for visit_id, visit in sorted(visits, key=lambda item: item[1].moment):
            if visit.action not in MEASURES_CLOCK_ON_ARRIVAL or visit.moment > run.visit.moment:
                continue
            if visit.clock_offset_on_arrival is not None or visit.clock_found_wrong is not None:
                found.append((visit_id, visit, None))
                continue
            control = self._control_photo_on_card(visit.moment, run, ordered, tolerance)
            arrival = find_arrival_photo(
                ordered,
                control_photo=None if control is None else control.file,
                controls_from_phone=visit_id in phone and visit_id == run.visit.visit,
                tolerance=tolerance,
            )
            found.append((visit_id, visit, arrival))
        return found

    @staticmethod
    def _control_photo_on_card(
        moment: dt.datetime, run: ImportRun, ordered: list[CardFile], tolerance: dt.timedelta
    ) -> CardFile | None:
        """Find a visit's control photo on the card, which shows the clock as the team left it.

        The rule takes the first of the following that the card holds (MQ4 in
        docs/design/media.md):

        1. A photo that she gave with a real time within the tolerance of the visit's time.
        2. The file after a step back in time that lands within the tolerance of the visit's
           time, since the team set a fast clock back before it took the control photo.
        3. The first file that the camera dated after the visit's typed minute and within the
           tolerance. The visit's time is the minute the team arrived, so a file of that minute
           shows the team arriving.

        Args:
            moment: The time typed in the visit.
            run: The reading of the card, with the control photos she gave.
            ordered: The card's files in the camera's numbering.
            tolerance: The organisation's tolerance for a clock on arrival.

        Returns:
            The control photo, or None when no file of the card lies there.
        """
        by_path = {file.file: file for file in ordered}
        for control in run.confirmation.control_photo_times:
            if (
                isinstance(control.control_photo, str)
                and control.control_photo in by_path
                and control.real_time is not None
                and abs(_zoned(control.real_time, run.offset) - moment) <= tolerance
            ):
                return by_path[control.control_photo]
        # A file without a readable time shows no step of the clock, so only dated files count.
        timed = [(file, run.camera_time(file)) for file in ordered if file.time is not None]
        # The team takes the control photo only after it corrects a wrong clock (UC-14 E4.2).
        # Setting a fast clock back leaves a step back in time at the visit: the file before
        # the step shows the clock as the team found it, which D-1094 takes as the arrival
        # photo, and the file after it is the control photo, even when both lie within the
        # tolerance.
        for (_, earlier), (file, time) in itertools.pairwise(timed):
            if time < earlier and abs(time - moment) <= tolerance:
                return file
        # A form types the visit's time to the minute, so the team's arrival photo of a right
        # clock carries that minute; the control photo follows once the team has checked the
        # clock (UC-14 E4.2, D-1036).
        after_arrival = moment.replace(second=0, microsecond=0) + _ONE_MINUTE
        for file, time in timed:
            if after_arrival <= time <= moment + tolerance:
                return file
        return None

    def _clock_errors(
        self, run: ImportRun, files: list[CardFile]
    ) -> tuple[ClockErrorOnArrival, ...]:
        """Give the clock's error on arrival at each visit, and where PACHA read it (D-1036).

        A visit's own answer comes first. Else the arrival photo gives the error: the one she
        answered, or the one the rule finds when it lies within the tolerance. An arrival photo
        beyond the tolerance waits for her answer (UC-14 E19.1), and every other visit shows no
        evidence.

        Args:
            run: The reading of the card, with her answers so far.
            files: Every file of the card folder.

        Returns:
            One error per visit that revised or retrieved the camera on the card.
        """
        answers = {a.visit: a for a in run.confirmation.arrival_photo_answers}
        tolerance = self._ports.visits.arrival_photo_tolerance()
        errors = []
        for visit_id, visit, arrival in self._arrival_photos(run, files):
            source, error = ArrivalClockSource.NO_EVIDENCE, None
            answer, own = answers.get(visit_id), _visit_answer(visit)
            if own is not None:
                source, error = ArrivalClockSource.VISIT_ANSWER, own
            elif answer is not None:
                photo = next((f for f in files if f.file == answer.arrival_photo), None)
                if answer.shows_team_arriving and photo is not None:
                    source = ArrivalClockSource.ARRIVAL_PHOTO
                    error = run.camera_time(photo) - visit.moment
            elif arrival is not None:
                source = ArrivalClockSource.ARRIVAL_PHOTO
                gap = run.camera_time(arrival) - visit.moment
                error = gap if abs(gap) <= tolerance else None
            errors.append(ClockErrorOnArrival(visit=visit_id, source=source, error=error))
        return tuple(errors)

    def _visit_answers(
        self, deployment: DeploymentId, taken_out: VisitId | None
    ) -> tuple[ClockErrorOnArrival, ...]:
        """Give each visit's own answer on the clock, for a card whose files PACHA already holds.

        The visits run up to the one that took the card out, as for a card folder.

        Args:
            deployment: The card's deployment.
            taken_out: The visit that took the card out, or None when the card names none.

        Returns:
            One error per visit that revised or retrieved the camera.
        """
        visits = self._ports.visits.get_visits_by_id(deployment)
        last = visits.get(taken_out) if taken_out is not None else None
        errors = []
        for visit_id, visit in sorted(visits.items(), key=lambda item: item[1].moment):
            if visit.action not in MEASURES_CLOCK_ON_ARRIVAL or (
                last is not None and visit.moment > last.moment
            ):
                continue
            own = _visit_answer(visit)
            source = (
                ArrivalClockSource.NO_EVIDENCE if own is None else ArrivalClockSource.VISIT_ANSWER
            )
            errors.append(ClockErrorOnArrival(visit=visit_id, source=source, error=own))
        return tuple(errors)

    def _card_files(self, card_folder: str, location: str) -> list[CardFile]:
        """Read every file of the card folder that a call names, or refuse a folder it cannot read.

        A card that no reader can read is exception E18 of UC-14, and get_card_reading_problem
        gives its reason. The query has no result for such a folder, so the local API answers
        422 at the field that carries it, a ruling of the planner under D-1114 that the project
        lead may reopen. The preview takes the same answer, since its type holds a visit and a
        span that an unread card cannot give. The import takes it too, since its preview read the
        folder first (UC-14 main.2).

        Args:
            card_folder: The card folder on this computer.
            location: The query's parameter that carries the folder, such as ``card_folder``.

        Returns:
            One CardFile for each file read, in the order of their paths. A file whose bytes
            cannot be read stays out, so the others are still previewed and imported (UC-14
            main.4).

        Raises:
            InvalidInputError: When the card folder cannot be listed, or no file of it can be
                read.
        """
        try:
            return list(self._ports.source.files(card_folder).files)
        except OSError as unreadable:
            raise InvalidInputError(location, _UNREADABLE_FOLDER) from unreadable

    def _archive_tree(self, source: ArchiveSource) -> ArchiveTree:
        """Read the card folders of an archive, or refuse a top folder that cannot be read.

        The result of an archive import reads the same folders as its proposal, which already
        showed that the folders can be read (UC-14 V9.2). A top folder that cannot be read then
        breaks what the screen assures, so the local API answers 422 at the source, as for a
        card folder.

        Args:
            source: The archive's location and top folder.

        Returns:
            The card folders, in the order of their paths.

        Raises:
            InvalidInputError: When the top folder or a folder under it cannot be listed, or
                when a card folder holds photos and no file of it can be read.
        """
        try:
            return self._ports.source.read_tree(source)
        except OSError as unreadable:
            message = "the archive cannot be read; get_storage_problem gives the reason"
            raise InvalidInputError(_SOURCE_INPUT, message) from unreadable

    def _unrecorded_files(
        self, card_label: str, held: set[str]
    ) -> tuple[tuple[FileView, ...], tuple[FileView, ...]]:
        """Split the folder's files that the card's media lack into missing and left out.

        Args:
            card_label: The card folder's path.
            held: The fingerprints of the card's media.

        Returns:
            The files that never arrived (UC-14 E3.1), those whose bytes cannot be read among
            them, then those she left out: a file without a time (E5.2) or one that another card
            holds (E11.2).
        """
        try:
            contents = self._ports.source.files(card_label)
        except OSError:
            # The card has left its reader, so no file of the folder can be named as missing.
            return (), ()
        absent = [file for file in contents.files if str(file.fingerprint) not in held]
        with self._own.bound():
            # A file that another card holds did arrive, under that card: she left it out here
            # because another deployment holds it (UC-14 E11.2), so it is no missing file.
            elsewhere = records.recorded_fingerprints(str(file.fingerprint) for file in absent)
        missing = [f for f in absent if f.time is not None and str(f.fingerprint) not in elsewhere]
        left_out = tuple(file.file_view() for file in absent if file not in missing)
        # A file without bytes has no fingerprint to look up, so it counts as missing.
        unread = tuple(file.file_view() for file in contents.unread)
        return tuple(file.file_view() for file in missing) + unread, left_out

    def _media_of_card(self, card: CardId) -> list[tuple[CardMediumRow, MediaRow]]:
        """Read the media of a card, whoever recorded them, in the order of their file names."""
        with self._own.bound():
            media = list(
                CardMediumRow.select()
                .where(CardMediumRow.card == str(card))
                .order_by(CardMediumRow.file_name)
            )
            rows = MediaRow.select().where(MediaRow.id.in_([str(row.id) for row in media]))
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            by_id = {str(row.id): row for row in rows}
        return [(medium, by_id[str(medium.id)]) for medium in media]

    def _find_card(self, card: CardId | str) -> Card | None:
        """Basic query: finds a card by its identifier or by its folder, and changes nothing.

        Steps that call it: import_card 5, regroup_sequences 2, correct_clock 2, record_card_problem
        2, get_card_import_result 2, get_clock_check 2, get_time_correction_result 2,
        list_card_sequences 2 and 3 more.

        Args:
            card: The card's identifier, or its folder, whose own name names the card.

        Returns:
            The card with the spans of its sequences, or None when no import made it.
        """
        with self._own.bound():
            if isinstance(card, str):
                return records.find_card(folder_label(card))
            row = CardRow.get_or_none(CardRow.id == str(card))
            return None if row is None else records.find_card(str(row.label))

    def _lists_import_of(self, card: Card) -> bool:
        """Tells whether an import of this computer, the card's own or an archive's, names it."""
        try:
            self._ports.changes.import_started_at(card.label)
        except UnknownIdentifierError:
            return False
        return True

    def _new_files_of(
        self, files: list[CardFile], confirmation: CardImportConfirmation
    ) -> list[CardFile]:
        """Derived query: keeps the files that no medium holds and she did not leave out.

        The class diagram types the files as FileView and the confirmation as card or archive;
        the import reads each file's fingerprint, which only CardFile holds (MR1 in
        docs/design/media.md), and import_archive's task widens the confirmation.

        Steps that call it: import_card 6 and import_archive 12.

        Args:
            files: Every file of the card folder.
            confirmation: What the coordinator confirmed.

        Returns:
            The files to record.
        """
        with self._own.bound():
            recorded = records.recorded_fingerprints(str(file.fingerprint) for file in files)
        return select_new_files(files, confirmation, recorded)

    def _clock_error(self, file: CardFile, run: ImportRun) -> dt.timedelta:
        """Derived query: gives the amount that corrects the file's camera time.

        The class diagram gives the step the file alone; the readings of the clock come from the
        run that read them once for the whole card.

        Steps that call it: import_card 12 and import_archive 14.

        Args:
            file: The file in hand.
            run: What the import decided before it copied.

        Returns:
            The amount to add to the camera time (UC-14 E4.3, D-1036).
        """
        return run.clock_error(file)

    def _placement(self, file: CardFile, run: ImportRun) -> DeploymentId:
        """Derived query: gives the deployment of a file, which she may have chosen.

        Steps that call it: import_card 13.

        Args:
            file: The file in hand.
            run: What the import decided before it copied.

        Returns:
            The deployment of her visit, or the one she chose for the file (UC-14 E2.2).
        """
        return run.placement(file)

    def _time_marks(self, file: CardFile, run: ImportRun) -> TimeMarks:
        """Derived query: gives the marks that the file's time earns.

        Steps that call it: import_card 14 and import_archive 15.

        Args:
            file: The file in hand.
            run: What the import decided before it copied.

        Returns:
            The confirmed, unrecoverable and camera-setup marks (UC-14 E2.1, E4.3, E19.3).
        """
        return run.time_marks(file)

    def _prepare_import(
        self, coordinator: PersonId, confirmation: CardImportConfirmation
    ) -> ImportRun:
        """Read what an import needs and refuse it before any change (X1, X2 of import_card).

        Args:
            coordinator: The coordinator who imports.
            confirmation: What she confirmed.

        Returns:
            The run, with the card of an earlier import when one exists.

        Raises:
            NoRoomForCard: The files would leave less than 2 GB free (UC-14 E8).
            DeploymentChangedMeanwhile: Another computer changed the deployment (UC-14 E17).
            ValueError: The card folder has no name of its own (MR9 in docs/design/media.md).
            InvalidInputError: The card folder cannot be read, though its preview read it (UC-14
                E18, MR13 in docs/design/media.md).
        """
        files = self._card_files(confirmation.card_folder, _CONFIRMATION_INPUT)
        run = self._read_run(coordinator, confirmation, files)
        self._refuse_if_no_room(run)
        self._refuse_if_deployment_changed(run)
        return run

    def _read_run(
        self, coordinator: PersonId, confirmation: CardImportConfirmation, files: list[CardFile]
    ) -> ImportRun:
        """Decide what an import of the files would do, and change nothing.

        The import and its preview share this reading, so the preview shows the times, the
        marks and the placements that the import then records (UC-14 main.2).

        Args:
            coordinator: The coordinator who imports.
            confirmation: What she confirmed, what an archive confirms for the card, or what the
                preview's request says so far.
            files: Every file of the card folder.

        Returns:
            The run, with the card of an earlier import when one exists.

        Raises:
            ValueError: The card folder has no name of its own (MR9 in docs/design/media.md).
        """
        label = folder_label(confirmation.card_folder)
        reads = self._ports.visits
        visit = reads.get_visit(confirmation.visit)
        deployment = reads.get_deployment(confirmation.visit)
        offset = dt.timezone(deployment.utc_offset)
        camera_times = {
            file.file: (file.time if file.time is not None else file.file_system_time).replace(
                tzinfo=offset
            )
            for file in files
        }
        visits = reads.get_visits(visit.deployment)
        answers = confirmation.arrival_photo_answers
        readings = clock_readings(
            confirmation=confirmation,
            camera_times=camera_times,
            known_media=self._known_camera_times(confirmation),
            visits=visits,
            visit_moments={str(a.visit): reads.get_visit(a.visit).moment for a in answers},
            offset=deployment.utc_offset,
        )
        card = self._find_card(label)
        return ImportRun(
            coordinator=coordinator,
            label=label,
            card_folder=confirmation.card_folder,
            confirmation=confirmation,
            visit=visit,
            deployment=deployment,
            card=card,
            new_files=tuple(self._new_files_of(files, confirmation)),
            card_files=tuple(files),
            readings=tuple(readings),
            disagreement=clocks_disagree(visits, readings),
            setup_files=frozenset(
                {a.arrival_photo for a in answers if a.shows_team_arriving}
                | {
                    c.control_photo
                    for c in confirmation.control_photo_times
                    if isinstance(c.control_photo, str)
                }
            ),
        )

    def _known_camera_times(self, confirmation: CardImportConfirmation) -> dict[str, dt.datetime]:
        """Read the camera time of each control photo that she gave by a medium's identifier."""
        wanted = [
            str(c.control_photo)
            for c in confirmation.control_photo_times
            if not isinstance(c.control_photo, str)
        ]
        with self._own.bound():
            media = CardMediumRow.select(CardMediumRow.id, CardMediumRow.camera_timestamp).where(
                CardMediumRow.id.in_(wanted)
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            return {str(m.id): dt.datetime.fromisoformat(m.camera_timestamp) for m in media}

    def _has_room(self, run: ImportRun) -> bool:
        """Tell whether the card's new files leave at least 2 GB free (UC-14 E8, V9.4)."""
        card_size = sum(file.size_bytes for file in run.new_files)
        return card_size <= self._ports.store.free_space() - MINIMUM_FREE_BYTES

    def _refuse_if_no_room(self, run: ImportRun) -> None:
        """Refuse the import when its files would leave under 2 GB free (X1, UC-14 E8)."""
        if not self._has_room(run):
            card_size = sum(file.size_bytes for file in run.new_files)
            free = self._ports.store.free_space()
            message = f"the card needs {card_size} bytes and this computer has {free} free"
            raise NoRoomForCard(message)

    def _copy_card(
        self, run: ImportRun, progress: TaskProgress, units_done: Callable[[int], int]
    ) -> bool:
        """Record the card when it is new, copy and record each new file, then group the card.

        The card's record goes first, since every medium's record names the card (A55). After
        each file the task reports its units; a person may cancel there, and the file in hand is
        whole by then, so that is the safe point at which to discard the card (UC-14 V10, V15,
        UC-50 E2). A cancel discards only this card: the cards of an archive that finished before
        it stay (D-574).

        Args:
            run: What the import decided before it copied.
            progress: The task's progress report.
            units_done: Gives the task's units done after the given number of files: the files
                of a single card, or the cards finished before this one in an archive.

        Returns:
            False when a person cancelled the task and the card was discarded, else True.

        Raises:
            OSError: When the card or the store failed while a file was copied. The file's medium
                stays recorded unverified, and the card is grouped when that file was its last
                (UC-14 E3.1).
        """
        made: list[Record] = []
        card = run.card
        if card is None:
            confirmation = run.confirmation
            card = Card.create(
                run.label,
                None if confirmation.time_lapse else confirmation.grouping_interval,
                run.visit.deployment,
                confirmation.visit,
                period=Interval(run.deployment.period.start, run.visit.moment),
            )
            made.extend(self._writer.append(run.coordinator, card))
        total = units_done(len(run.new_files))
        queue = CardQueue(run.new_files, select_new_files(run.card_files, run.confirmation, ()))
        file = queue.next_file(self._recorded)
        # An import that stopped, or whose copy of the card's last file failed, may have
        # recorded every file without grouping the card. The next import of the card finds
        # no new file, so it groups the card in that import's place (UC-14 E3.1, IFR-1).
        if file is None and self._left_ungrouped(card.id):
            self._group_card(card, run.coordinator)
        # The copier may copy the queue's next file while this import records the one before,
        # and closing it removes a copy that the import never recorded (QA-6; UC-14 V15.2).
        with self._ports.store.copier(run.card_folder) as copier:
            while file is not None:
                try:
                    copy = functools.partial(copier.copy, file, then=queue.peek(COPIES_AHEAD))
                    recorded = self._import_file(file, run, card, made, copy)
                except OSError:
                    # A failed copy still records its medium, unverified (UC-14 E3.1). When that
                    # file was the card's last, this import groups the card before it stops.
                    if queue.complete(self._recorded):
                        self._group_card(card, run.coordinator)
                    raise
                # A file that the other computer recorded before the read came back with its
                # discarded card, so a task that counts files grows its total by that file
                # (UC-14 E16.1, UC-50 main.2). The queue counts a file that came back after a
                # race once, and a task that counts cards keeps its total.
                done = units_done(queue.given)
                if done > total:
                    total = done
                    progress.set_total(total)
                if not progress.advance(done):
                    self._discard_import(card, made, run.coordinator)
                    return False
                file = queue.next_file(self._recorded)
                # Every new file has a medium right after this import recorded one, so this
                # import recorded the card's last file and alone groups the card (UC-14 E16.1).
                if file is None and recorded:
                    self._group_card(card, run.coordinator)
        return True

    @staticmethod
    def _refuse_if_deployment_changed(run: ImportRun) -> None:
        """Refuse the import when the deployment no longer holds the card (X2, UC-14 E17)."""
        deployment = run.deployment
        times = [run.camera_time(file) for file in run.new_files]
        outside = bool(times) and (
            max(times) < deployment.period.start
            or (deployment.period.end is not None and min(times) > deployment.period.end)
        )
        if deployment.deleted_at is not None or outside:
            message = f"the deployment of {run.label} was deleted or changed from another computer"
            raise DeploymentChangedMeanwhile(message)

    # pylint: disable-next=too-many-arguments  # Only the card's loop holds the file's copier.
    def _import_file(
        self,
        file: CardFile,
        run: ImportRun,
        card: Card,
        made: list[Record],
        copy: Callable[[PurePosixPath], bool],
    ) -> bool:
        """Copy one file and record its medium; the checkpoint of an import (IFR-1).

        The records of the file reach the outbox before the next file starts, so an import that
        stops at any file resumes at the next one, and another computer meets the files
        recorded so far (UC-14 E16). A copy that fails its check, or that the failing card
        cannot give, leaves a medium recorded as unverified (UC-14 E3.1). The medium names the
        sequence that it would open, which the grouping after the card's last file confirms or
        changes (MI19 in docs/design/media.md).

        Args:
            file: The file to import.
            run: What the import decided before it copied.
            card: The card that holds the file.
            made: Every record that this import appended so far, which gains the file's.
            copy: Copies the file to a path of the store through the card's copier, and checks the
                copy.

        Returns:
            Whether this import recorded the file; False when the other computer's record of it
            arrived during the copy, which leaves the file to that record (UC-14 E16.1).

        Raises:
            OSError: When the card or the store failed while the file was copied, after the
                medium was recorded as unverified.
        """
        now = self._ports.clock.now()
        # The path is chosen here and nowhere else. The earlier files of this import have their
        # records by now, so the choice sees the paths of those files too.
        path = free_path(store_path(run.card_folder, file), file.fingerprint, self._is_path_taken)
        failure: OSError | None = None
        try:
            copied = copy(path)
        except OSError as error:
            copied, failure = False, error
        if failure is None and self._recorded([str(file.fingerprint)]):
            # The other computer recorded the file while this one copied it: its record keeps
            # the medium, so this copy and a second record would only repeat it (UC-14 E16.1).
            # That record may carry another path, so the copy goes by the path chosen here.
            self._ports.store.remove_copy(path)
            return False
        if file.reading.unreadable is not None:
            state = FileState.UNREADABLE
        else:
            state = FileState.AVAILABLE if copied else FileState.UNVERIFIED
        marks = self._time_marks(file, run)
        medium = CardMedium.create(
            file,
            card,
            self._placement(file, run),
            run.coordinator,
            now,
            CaptureMethod.TIME_LAPSE
            if run.confirmation.time_lapse
            else CaptureMethod.ACTIVITY_DETECTION,
            run.camera_time(file),
            run.camera_time(file) + self._clock_error(file, run),
            state,
            time_confirmed=marks.time_confirmed,
            time_unrecoverable=marks.time_unrecoverable,
            marked_camera_setup=marks.marked_camera_setup,
            store_path=path,
        ).measure_night(self._ports.visits.night_place_of(self._placement(file, run)))
        entities: list[Card | CardMedium] = []
        # The records of each import start with the card's record, also when the import found
        # the card that the other computer recorded. A discarded card of the other computer
        # withdraws only that computer's record of the card, so the card's row stays while this
        # import's media name it (UC-14 E16.1, V15.2).
        if not made:
            entities.append(card)
        entities.append(medium.replace_sequence(Sequence.id_of(card.id, file.fingerprint)))
        made.extend(self._writer.append(run.coordinator, *entities))
        if failure is not None:
            raise failure
        return True

    def _night_measured(self, media: Collection[CardMedium]) -> list[CardMedium]:
        """Measure again whether each medium was taken at night, at its deployment (D-874).

        A clock correction changes a medium's time and a move changes its station, so both
        measure again before they record the medium (UC-14 V3.2, V14.3).
        """
        places = {
            deployment: self._ports.visits.night_place_of(deployment)
            for deployment in {medium.deployment for medium in media}
        }
        return [medium.measure_night(places[medium.deployment]) for medium in media]

    def _left_ungrouped(self, card: CardId) -> bool:
        """Tell whether a medium of the card names a sequence that no row holds yet."""
        with self._own.bound():
            return records.left_ungrouped(card)

    def _is_path_taken(self, path: PurePosixPath) -> bool:
        """Tell whether a medium of Media's file already keeps its copy at a path."""
        with self._own.bound():
            return records.is_path_taken(path)

    def _recorded(self, fingerprints: list[str]) -> set[str]:
        """Tell which of some fingerprints a medium of Media's file already holds."""
        with self._own.bound():
            return records.recorded_fingerprints(fingerprints)

    def _group_card(self, card: Card, author: PersonId) -> None:
        """Place every medium of the card that no sequence holds, once its last file is recorded.

        The grouping reads each medium of the card, whichever computer recorded it. The card's
        sequences keep their media, and each other medium joins one of them or a sequence that
        this grouping opens, so a file that a later import adds joins no two sequences (UC-14
        V1.3). The grouping writes each sequence it opens and each medium that moves to another
        medium's sequence. The sequences mark the end of the import: Models and datasets starts
        the run on the computer that wrote them, and Synchronisation uploads the card's files
        only after them (UC-14 E16.1; D-574, D-833).

        Args:
            card: The card whose last file this import recorded.
            author: The coordinator who imported it.
        """
        media = self._media_of_card(card.id)
        with self._own.bound():
            held = records.held_sequences(card.id)
            kept = store_marks.kept_by_medium()
        self._writer.append_bodies(author, *_grouping_bodies(card, media, held, kept))

    def _discard_import(self, card: Card, made: list[Record], coordinator: PersonId) -> None:
        """Discard the card whole: its copies, the records still waiting and their rows.

        A record that a record file already carried cannot be recalled (TC-15), so the import
        names those records in a discarded card, and every computer stops counting them. The
        copies go first, because the store finds each by the path its row keeps (UC-14 V15.2,
        E16.1; D-570). This computer notes the card and its removed copies for the archive's
        result, which leaves out a card that an earlier import keeps (UC-14 V10.2; MQ12).

        Args:
            card: The card of the import.
            made: Every record that this import appended, in order.
            coordinator: The coordinator who cancelled.
        """
        withdrawal = self._ports.outbox.retract(made)
        removed = list(
            dict.fromkeys(
                MediaId(uuid.UUID(str(record.body["id"])))
                for record in made
                if record.type == "CardMedium"
            )
        )
        for medium in removed:
            self._ports.store.remove_file(medium)
        with self._own.transaction():
            records.forget(withdrawal.taken_back)
            records.note_discarded_import(card.id, self._ports.clock.now(), len(removed))
        if withdrawal.sent:
            named = tuple(record.identifier for record in withdrawal.sent)
            discarded = records.DiscardedCard(card=card.id, records=named)
            self._writer.append_bodies(
                coordinator, (records.DISCARDED_CARD, discarded.model_dump(mode="json"))
            )

    def _proposal_cards(
        self, tree: ArchiveTree, confirmation: ArchiveConfirmation
    ) -> list[ProposedCard]:
        """Derived query: finds the cards to import, each with its station and visit.

        The step follows the definitions proposal, chosen and cards_to_import of the contract
        (UC-14 V9.2, V9.3). Each folder's station comes from a mapping, the confirmation's
        included, or from the pattern. Its visit is the first after its first photo that took a
        card out, and the serial tells two cameras of the station apart (D-683). The folders go
        in the order of their first photos: when two folders claim one visit, the earlier card
        takes the visit and the later gets none, since one visit takes one card (D-651).

        Steps that call it: import_archive 4.

        Args:
            tree: The archive's card folders.
            confirmation: What the coordinator confirmed.

        Returns:
            The cards of the confirmed deployments that she did not skip and that no earlier
            import made, in the order of their first photos.
        """
        with self._own.bound():
            pattern = records.folder_name_pattern()
            mappings = records.folder_mappings()
            imported, held = records.imported_cards()
        mappings.update({m.folder_name: m.station for m in confirmation.folder_mappings})
        reads = self._ports.visits
        proposed: list[ProposedCard] = []
        for folder in sorted(tree.folders, key=_by_first_photo):
            # An imported card holds its visit, and the proposal hides its folder (UC-14 V10.2).
            if folder.name in imported or folder.first_photo_time is None:
                continue
            station = station_of(folder.name, pattern, mappings, reads.find_station)
            if station is None:
                continue
            visit = first_visit_of_archive_card(
                folder.first_photo_time,
                folder.first_photo_serial,
                self._station_visits(station),
                held,
            )
            if visit is None:
                continue
            # A later folder that claims this visit too gets none (D-651).
            held.add(visit.visit)
            proposed.append(
                ProposedCard(folder.folder, folder.name, station, visit, str(visit.deployment))
            )
        return select_cards(proposed, confirmation, imported)

    def _station_visits(self, station: StationId) -> StationVisits:
        """Derived query: reads a station's visits with each deployment's offset and serial.

        Steps that call it: import_archive 4.

        Args:
            station: The station that a card folder's name matched.

        Returns:
            What the archive's visit rule reads of the station (D-683).
        """
        reads = self._ports.visits
        visits = tuple(reads.find_visits(station, None))
        offsets = {v.deployment: reads.get_deployment(v.visit).utc_offset for v in visits}
        serials = {d: reads.get_camera(d).serial_number for d in offsets}
        return StationVisits(visits, offsets, serials)

    def _find_media(
        self, selection: set[MediaId] | BackupRequest | RestoreRequest
    ) -> set[CardMedium]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: move_media 2, back_up_media 6, get_media_move_result 2,
        get_restore_result 3, list_failed_files 2, list_inference_missing_media 3 and
        list_unreadable_media 3.
        """
        raise NotImplementedError

    def _find_sequences(self, selection: set[MediaId] | set[SequenceId]) -> set[Sequence]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: move_media 6, get_media_move_warning 2, get_media_wait 3 and
        list_unverified_sequences 3.
        """
        raise NotImplementedError

    def _find_medium(self, medium: MediaId) -> CardMedium:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: mark_medium_lost 2, send_track_to_repair 2, get_lost_medium 2,
        get_verified_copy_status 2, get_medium 2 and get_media_reference 2.
        """
        raise NotImplementedError

    def _find_places(self) -> set[BackupPlace]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_backup_place 3 and get_backup_password_reason 2.
        """
        return set(records.find_places())

    def _find_place(self, backup_place: BackupPlaceId | None) -> BackupPlace | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_backup_place_lost 2, record_backup_keeper 2, back_up_media 2,
        restore_from_backup 2, get_backup_plan 2, get_backup_removals 2, get_backup_result 2,
        get_lost_place_effect 2 and 3 more.
        """
        return None if backup_place is None else records.find_place(str(backup_place))

    def _existing_place(self, backup_place: BackupPlaceId | None) -> BackupPlace:
        """Load a place that a request names, or refuse a request against P2.

        Raises:
            UnknownIdentifierError: No record made the place, which the caller chose from the
                listed places (P2), so the local API answers 404.
        """
        with self._own.bound():
            place = self._find_place(backup_place)
        if place is None:
            message = f"no record made the backup place {backup_place}"
            raise UnknownIdentifierError(message)
        return place

    def _places_not_yet_cleaned(self) -> dict[BackupPlaceId, NotYetCleanedPlace]:
        """Derived query: the places that still hold erased files, lost ones included.

        Read it inside ``own.bound()`` (UC-15 V6.2, V7.1; D-956).
        """
        places = self._find_places()
        return not_yet_cleaned(
            backup_rows.find_erased_copies(),
            {place.id: place.last_run_at for place in places},
            {place.id: place.lost for place in places},
        )

    @staticmethod
    def _request_media(
        place: BackupPlace, request: BackupRequest
    ) -> list[tuple[BackupMedium, bool]]:
        """Basic query: the media of a request as the place's latest run covered them.

        Read it inside ``own.bound()``. A run of every card not backed up makes its cards backed
        up, so after the run that request no longer names them. The request therefore also names
        the cards that the latest run copied, after the run before it ended (MB18).

        Steps that call it: get_backup_progress 2 and get_backup_result 3.
        """
        if not request.every_card_not_backed_up:
            return records.find_backup_media(place, request)
        since = before_latest_run(*backup_rows.find_run_times(place))
        run_cards = backup_rows.cards_copied_after(place, since)
        return records.find_backup_media(place, request, run_cards=run_cards)

    def _restore_progress(self, request: RestoreRequest) -> BackupProgress:
        """Derived query: how far a restore has got, which restore_from_backup records.

        Steps that call it: get_backup_progress 2, for a restore (UC-15 E3.3). The task of
        restore_from_backup fills it.
        """
        raise NotImplementedError

    def _failed_restore_files(self, request: RestoreRequest) -> list[FailedFile]:
        """Derived query: the files that a restore could not copy back, which it records.

        Steps that call it: list_failed_files 2, for a restore. The task of restore_from_backup
        fills it.
        """
        raise NotImplementedError

    def _bytes_needed(self, request: BackupRequest | RestoreRequest) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: back_up_media 4 and get_destination_problem 2.
        """
        if isinstance(request, RestoreRequest):
            return sum(plan.total_size for plan in self._plan_restore(request))
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            return bytes_needed(backup_steps(records.find_backup_media(place, request), request))

    def _plan_restore(self, request: RestoreRequest) -> list[DeploymentCopyPlan]:
        """Derived query: counts the files that a restore would copy back, for each deployment.

        Steps that call it: restore_from_backup 4 and get_restore_plan 3.
        """
        media = self._restore_media(request)
        deployments = (
            {request.deployment}
            if request.deployment is not None
            else {medium.deployment for medium in media}
        )
        codes = {d: self._ports.visits.find_deployment(d).code for d in deployments}
        return list(copy_plans(media, request.backup, codes))

    def _restore_media(self, request: RestoreRequest) -> list[RestoreMedium]:
        """Basic query: loads the media that a restore request names, with their places.

        Raises:
            UnknownIdentifierError: The request names a place that no record made, against P2.
        """
        if request.backup is not None:
            self._existing_place(request.backup)
        with self._own.bound():
            return restore_rows.find_restore_media(request.deployment)

    def _reading_place(
        self, media: list[RestoreMedium], request: RestoreRequest
    ) -> BackupPlaceId | None:
        """Derived query: gives the place that the restore reads (RS1)."""
        with self._own.bound():
            names = {place.id: place.name for place in self._find_places()}
        return reading_place(media, request.backup, names)

    def _password_day(self) -> dt.date:
        """Basic query: gives the day the organisation gave its backup password (UC-15 V5.2).

        Raises:
            UnknownIdentifierError: The organisation holds no backup password, so no backup of it
                exists.
        """
        with self._own.bound():
            password = self._find_backup_password()
        if password is None:
            message = "the organisation holds no backup password, so no backup of it exists"
            raise UnknownIdentifierError(message)
        return password.given_on.date()

    def _find_media_of(
        self, deployments: set[DeploymentId] | DeploymentId | None
    ) -> set[CardMedium]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: restore_from_backup 7, free_space 2, get_media_time_bounds 2,
        list_files_without_verified_copy 2, list_free_space_previews 2 and
        list_media_not_on_this_computer 3.
        """
        raise NotImplementedError

    def _find_sequence(self, sequence: SequenceId) -> Sequence | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: send_sequence_to_repair 2, remove_sequence_from_batch 2,
        list_field_missing_media 3 and list_sequence_media 2.
        """
        raise NotImplementedError

    def _count_recorded(self, files: list[FileView]) -> int:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: count_files_already_imported 3.
        """
        raise NotImplementedError

    def _find_recorded(self, files: list[FileView]) -> set[Media]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_card_import_preview 5, list_files_in_other_deployment 3 and
        list_files_to_copy_again 3.
        """
        raise NotImplementedError

    def _plan_groups(self, files: list[FileView], interval: dt.timedelta) -> list[SequenceGroup]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_card_import_preview 6.
        """
        raise NotImplementedError

    def _find_arrival_photo(self, visit: VisitId, files: list[FileView]) -> FileView:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_arrival_photo_question 3.
        """
        raise NotImplementedError

    def _check_interval(self, grouping_interval: dt.timedelta) -> GroupingIntervalCheck:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_grouping_interval_check 2.
        """
        raise NotImplementedError

    def _figures(self, deployment: DeploymentId) -> DeploymentFigures:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_media_move_result 3.
        """
        raise NotImplementedError

    def _select_files(self, files: list[FileView]) -> list[FileView]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_files_outside_period 4, list_files_of_other_camera 4 and
        list_files_without_time 3.
        """
        raise NotImplementedError

    def _media_recorded_here(self, media: set[MediaId]) -> set[MediaId]:
        """Basic query: tells which of the media this computer recorded, and changes nothing.

        Steps that call it: list_files_recorded_by_other_import 4.

        Args:
            media: The media to ask about.

        Returns:
            The media among them whose recording this computer signed; a discarded import's
            recordings no longer count (UC-14 V15.2).
        """
        # Every record's envelope holds the key of the computer that signed it (D-580), and
        # Media keeps that key beside each recording in its own table row_record, so the query
        # reads no other module's file (D-1057).
        with self._own.bound():
            return records.media_recorded_by(media, self._ports.key)

    def _group_by_name(self, files: list[FileView]) -> list[SameNameFiles]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_same_name_files 3.
        """
        raise NotImplementedError

    def _find_imported_cards(self, folders: ArchiveSource | set[str]) -> set[Card]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_archive_proposal 5 and get_archive_import_result 2.
        """
        raise NotImplementedError

    def _time_bounds(self, media: set[MediaId]) -> MediaTimeBounds:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_media_time_bounds 3.
        """
        raise NotImplementedError

    def _plan_files(self, request: BackupRequest) -> list[DeploymentCopyPlan]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_backup_plan 4.
        """
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            media = records.find_backup_media(place, request)
        deployments = chosen_deployments(request, media)
        codes = {d: self._ports.visits.find_deployment(d).code for d in deployments}
        return list(plan_rows(deployments, codes, backup_steps(media, request)))

    def _erased_media_since(self, place: BackupPlace) -> list[str]:
        """Derived query: computes its answer from stored data and changes nothing.

        Gives the names of the erased files that the place still holds, since no run finished
        there after their erasure (backup_queries.holds_erased). Read it inside ``own.bound()``.

        Steps that call it: get_backup_removals 3.
        """
        held = self._places_not_yet_cleaned().get(place.id)
        return [] if held is None else [item.label for item in held.still_holds]

    def _progress_of(self, request: BackupRequest | RestoreRequest) -> BackupProgress:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_backup_progress 2.
        """
        if isinstance(request, RestoreRequest):
            return self._restore_progress(request)
        place = self._existing_place(request.backup_place)
        with self._own.bound():
            media = self._request_media(place, request)
        return progress_of(media, place_lost=place.lost)

    def _find_places_holding(self, deployment: DeploymentId) -> set[BackupPlace]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_backup_status 2 and get_backup_place_status 2.
        """
        figures = backup_rows.find_verified_figures([deployment])
        holding = {place for place, _ in figures}
        return {place for place in self._find_places() if place.id in holding}

    def _find_places_kept_by(self, person: PersonId) -> set[BackupPlace]:
        """Basic query: returns stored data and changes nothing.

        Read it inside ``own.bound()``.

        Steps that call it: list_backups_kept 2.
        """
        return {place for place in self._find_places() if place.keeper == person}

    def _find_places_run_before(self, erased_at: dt.datetime) -> set[BackupPlace]:
        """Read the places that may still hold what an act removed at this time (D-953, D-958).

        The act erased a message's text or blanked the answers of a field. A place whose last run
        is older than the act, or that no run has written to, counts as not cleaned. Read it
        inside ``own.bound()``.

        Steps that call it: list_backups_not_cleaned 3 and list_backups_holding_field_answers 3.

        Args:
            erased_at: When the text was erased or the answers were blanked.

        Returns:
            The places.
        """
        # A place that never ran counts too, since the contract of both callers selects it.
        return {
            place
            for place in self._find_places()
            if place.last_run_at is None or place.last_run_at < erased_at
        }

    @staticmethod
    def _find_shortfall_reports() -> set[MediaShortfall]:
        """Basic query: returns stored data and changes nothing.

        Read it inside ``own.bound()``.

        Steps that call it: list_media_shortfalls 2.
        """
        return media_rows.shortfall_reports()

    @staticmethod
    def _find_media_imported_by(person: PersonId) -> list[ImportedMedium]:
        """Basic query: returns stored data and changes nothing.

        Read it inside ``own.bound()``. The design returns the media; the service keeps each
        with the label of its card, which the list shows, and its state, which tells whether a
        CardUpload that covers it counts (UC-36 V10.1).

        Steps that call it: list_unsent_media 2.
        """
        return person_rows.find_media_imported_by(person)

    def _find_backup_password(self) -> BackupPassword | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: back_up_media 16 and get_backup_password_status 2.
        """
        return records.find_backup_password()
