"""The domain classes of Media: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import datetime as dt
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import CardImportResult, ControlPhotoTime, FileView, SequenceSummary
from pacha.shared_kernel.enumerations import (
    AnalysisUse,
    BackupPlaceKind,
    CaptureMethod,
    CardProblem,
    FileState,
    LostMediumSequenceDecision,
    MediaKind,
)
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    DeploymentId,
    MemoryCardId,
    OrganisationId,
    PersonId,
    SequenceId,
    StationId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint, Interval


@dataclass(frozen=True, slots=True)
class ArchiveTree:
    """The class diagrams name this type without its fields.

    MediaService and SourceFolder use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class ClockSpan:
    """The class diagrams name this type without its fields.

    Card and MediaService use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class MediaGroup:
    """The class diagrams name this type without its fields.

    Card and MediaService use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class ProposedCard:
    """The class diagrams name this type without its fields.

    MediaService uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class ProtectedPassword:
    """The class diagrams name this type without its fields.

    BackupDestination and BackupPassword use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class SequenceGroup:
    """The class diagrams name this type without its fields.

    MediaService uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class TaskStatus:
    """The class diagrams name this type without its fields.

    PhotoTransfer uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class TimeMarks:
    """The class diagrams name this type without its fields.

    MediaService uses it. The task that first needs its fields gives them.
    """


class Card:
    """One stay of a memory card in a camera, imported into one deployment.

    The stay runs from the visit that put the card in to the visit that took it out. Example:
    ST03_R1.
    """

    label: str
    grouping_interval: dt.timedelta | None
    imported_at: dt.datetime | None
    period: Interval[dt.datetime]
    times_confirmed: bool
    awaits_answer: bool
    backed_up: bool
    deployment: DeploymentId
    taken_out_at: VisitId | None
    memory_card: MemoryCardId | None
    imported_by: PersonId | None

    @classmethod
    def create(
        cls,
        label: str,
        grouping_interval: dt.timedelta | None,
        deployment: DeploymentId,
        taken_out_at: VisitId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_card 8 and import_archive 9.
        """
        raise NotImplementedError

    def group_medium(
        self, medium: "CardMedium", grouping_interval: dt.timedelta | None
    ) -> "Sequence":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: import_card 16 and import_archive 17.
        """
        raise NotImplementedError

    def sequence_within(
        self, medium: "CardMedium", grouping_interval: dt.timedelta | None
    ) -> "Sequence | None":
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: import_card 16.1 and import_archive 17.1.
        """
        raise NotImplementedError

    def replace_deployment(self, deployment: DeploymentId) -> "Card":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: move_media 12.
        """
        raise NotImplementedError

    def replace_taken_out_at(self, visit: VisitId) -> "Card":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: move_media 13.
        """
        raise NotImplementedError

    def get_sequences(self) -> "set[Sequence]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: regroup_sequences 3, correct_clock 6, list_card_sequences 3 and
        list_sequences_blocking_regroup 3.
        """
        raise NotImplementedError

    def regroup(self, grouping_interval: dt.timedelta) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: regroup_sequences 6.
        """
        raise NotImplementedError

    def change_grouping_interval(self, grouping_interval: dt.timedelta) -> "Card":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: regroup_sequences 6.1.
        """
        raise NotImplementedError

    def group_by_interval(self, grouping_interval: dt.timedelta) -> list[MediaGroup]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: regroup_sequences 6.2.
        """
        raise NotImplementedError

    def sequences_left_empty(self) -> "set[Sequence]":
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: regroup_sequences 6.5 and correct_clock 8.6.
        """
        raise NotImplementedError

    def get_media(self) -> "set[CardMedium]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: correct_clock 3, get_clock_check 3, get_time_correction_result 3,
        list_files_recorded_by_other_import 3 and list_imports 4.
        """
        raise NotImplementedError

    def correct_times(
        self,
        spans: list[ClockSpan],
        control_photo_times: list[ControlPhotoTime],
        answered: set[SequenceId],
    ) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: correct_clock 8.
        """
        raise NotImplementedError

    def summarise(self, a_visit: VisitId | None) -> CardImportResult:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_card_import_result 3 and get_archive_import_result 3.
        """
        raise NotImplementedError

    def changed_sequences(self, visit: VisitId) -> "set[Sequence]":
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_changed_sequences 3.
        """
        raise NotImplementedError


class CardFailure:
    """The record that one card was lost or cannot be read, with the reason."""

    kind: CardProblem
    reason: str

    @classmethod
    def create(cls, card: Card, kind: CardProblem, reason: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: record_card_problem 3.
        """
        raise NotImplementedError


class Media:
    """One image or video file PACHA keeps.

    The file is a medium from a card, or a photo that an expert brings from outside PACHA.

    The kinds of Media are BroughtPhoto and CardMedium. Every media is one of these kinds.
    """

    kind: MediaKind
    fingerprint: Fingerprint
    size_bytes: int
    imported_at: dt.datetime
    file_state: FileState
    file_state_reason: str | None
    file_state_since: dt.datetime | None
    file_public: bool
    imported_by: PersonId


class CardMedium(Media):
    """One image or video file a camera wrote, imported from its card.

    Example: photo 0437 of ST03_R1.

    A kind of Media, which it can replace everywhere (C11 of D-1066).
    """

    file_name: str
    capture_method: CaptureMethod
    camera_timestamp: dt.datetime
    timestamp: dt.datetime
    time_confirmed: bool
    time_unrecoverable: bool
    carries_gps: bool
    shared_copy_fingerprint: Fingerprint | None
    marked_camera_setup: bool
    camera_serial_number: str | None
    duration: dt.timedelta | None
    reference_distance_metres: float | None
    is_night: bool | None
    analysis_use: AnalysisUse
    deployment: DeploymentId

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        file: FileView,
        card: Card,
        deployment: DeploymentId,
        imported_by: PersonId,
        imported_at: dt.datetime,
        capture_method: CaptureMethod,
        camera_timestamp: dt.datetime,
        timestamp: dt.datetime,
        file_state: FileState,
        *,
        time_confirmed: bool,
        time_unrecoverable: bool,
        marked_camera_setup: bool,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_card 15 and import_archive 16.
        """
        raise NotImplementedError

    def replace_deployment(self, deployment: DeploymentId) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: move_media 7.
        """
        raise NotImplementedError

    def replace_sequence(self, sequence: "Sequence") -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: move_media 9, regroup_sequences 6.4 and correct_clock 8.5.
        """
        raise NotImplementedError

    def correct_time(self, clock_error: dt.timedelta) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: correct_clock 8.1.
        """
        raise NotImplementedError

    def mark_time_unrecoverable(self) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: correct_clock 8.2.
        """
        raise NotImplementedError

    def mark_camera_setup(self) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: correct_clock 8.3.
        """
        raise NotImplementedError

    def mark_lost(self, reason: str, sequence_decision: LostMediumSequenceDecision) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: mark_medium_lost 3.
        """
        raise NotImplementedError

    def holds_copy_on(self, place: "BackupPlace") -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: back_up_media 9.
        """
        raise NotImplementedError

    def add_backup_place(self, place: "BackupPlace", verified_at: dt.datetime) -> "VerifiedCopy":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: back_up_media 10.
        """
        raise NotImplementedError

    def renew_backup_place(self, place: "BackupPlace", verified_at: dt.datetime) -> "VerifiedCopy":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: back_up_media 11.
        """
        raise NotImplementedError

    def remove_backup_place(self, place: "BackupPlace") -> "VerifiedCopy":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: back_up_media 12.
        """
        raise NotImplementedError

    def mark_available(self, since: dt.datetime) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restore_from_backup 10.
        """
        raise NotImplementedError

    def has_verified_copy(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: free_space 5, get_verified_copy_status 3 and
        list_files_without_verified_copy 3.
        """
        raise NotImplementedError

    def mark_unreadable(self, since: dt.datetime) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: send_sequence_to_repair 4.2 and send_track_to_repair 4.
        """
        raise NotImplementedError

    def get_sequence(self) -> "Sequence":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_lost_medium 3.
        """
        raise NotImplementedError

    def get_card(self) -> Card:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_failed_files 3.
        """
        raise NotImplementedError

    def check_instant(self, instant: dt.timedelta | None) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_media_reference 3.
        """
        raise NotImplementedError


class BroughtPhoto(Media):
    """A photo an expert brings from outside PACHA as a reference photo.

    PACHA keeps the photo without its metadata, its GPS position included.

    A kind of Media, which it can replace everywhere (C11 of D-1066).
    """


class Sequence:
    """One firing of the camera: the burst of media it produced.

    The grouping interval groups the burst. Example: ST03_R1-0437.
    """

    captured_at: dt.datetime
    withdrawn: bool
    incomplete: bool
    in_repair: bool
    complete: bool
    confidence: float | None
    is_night: bool
    disagrees_with_comparison_model: bool

    @classmethod
    def create(cls, media: set[CardMedium]) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_card 16.2, import_archive 17.2, move_media 8, regroup_sequences
        6.3 and correct_clock 8.4.
        """
        raise NotImplementedError

    def add_medium(self, medium: CardMedium) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: import_card 16.3 and import_archive 17.3.
        """
        raise NotImplementedError

    def get_media(self) -> set[CardMedium]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: move_media 10, list_sequence_media 3 and list_unverified_sequences 4.
        """
        raise NotImplementedError

    def destroy(self) -> "Sequence":
        """Destroys this object.

        Steps that call it: move_media 11, regroup_sequences 6.6 and correct_clock 8.7.
        """
        raise NotImplementedError

    def all_media_lost(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: mark_medium_lost 3.2.
        """
        raise NotImplementedError

    def withdraw(self) -> "Sequence":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: mark_medium_lost 3.3 and remove_sequence_from_batch 3.
        """
        raise NotImplementedError

    def mark_failing_unreadable(self, since: dt.datetime) -> list[Record]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: send_sequence_to_repair 4.
        """
        raise NotImplementedError

    def failing_media(self) -> set[CardMedium]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: send_sequence_to_repair 4.1.
        """
        raise NotImplementedError

    def is_withdrawn(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_lost_medium 4.
        """
        raise NotImplementedError

    def summarise(self) -> SequenceSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_card_sequences 4.
        """
        raise NotImplementedError


class BackupPlace:
    """A disk or a cloud account the organisation owns, accepted as a place for backups.

    One coordinator keeps each such place.
    """

    name: str
    kind: BackupPlaceKind
    lost: bool
    last_run_at: dt.datetime | None
    keeper: PersonId
    organisation: OrganisationId

    @classmethod
    def create(
        cls, name: str, kind: BackupPlaceKind, keeper: PersonId, organisation: OrganisationId
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_backup_place 4.
        """
        raise NotImplementedError

    def mark_lost(self) -> "BackupPlace":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_backup_place_lost 3.
        """
        raise NotImplementedError

    def replace_keeper(self, keeper: PersonId) -> "BackupPlace":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_backup_keeper 3.
        """
        raise NotImplementedError

    def record_run_at(self, last_run_at: dt.datetime) -> "BackupPlace":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: back_up_media 15.
        """
        raise NotImplementedError

    def get_copies(self) -> "set[VerifiedCopy]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_backup_result 3 and get_backup_status 3.
        """
        raise NotImplementedError

    def get_media(self) -> set[CardMedium]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_lost_place_effect 3.
        """
        raise NotImplementedError


class VerifiedCopy:
    """One medium's copy on one backup place, checked against the medium's fingerprint."""

    verified_at: dt.datetime
    counts_as_verified: bool

    @classmethod
    def create(cls, medium: CardMedium, place: BackupPlace, verified_at: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: back_up_media 10.1 and back_up_media 11.1.
        """
        raise NotImplementedError


class FolderMapping:
    """The station that card folders with a given name come from (UC-14 V9.2).

    PACHA matches the next folder with that name to the station (strike S11).
    """

    folder_name: str
    station: StationId

    @classmethod
    def create(cls, folder_name: str, station: StationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_archive 6 and save_folder_mapping 2.
        """
        raise NotImplementedError


class FolderNamePattern:
    """The pattern that the card folder names of an organisation follow (UC-14 V9.1).

    PACHA reads the station and the revision from each folder name, such as ST03_R1 for station
    ST03, revision 1 (strike S11).
    """

    organisation: OrganisationId
    pattern: str

    @classmethod
    def create(cls, organisation: OrganisationId, pattern: str) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: save_folder_name_pattern 3.
        """
        raise NotImplementedError


class BackupRun:
    """One run of a backup, kept for the backup place that the run wrote to (UC-15 main.4).

    The run names its locking password by the day the password was given (UC-15 V8.4; strike S15).
    """

    backup_place: BackupPlaceId
    given_on: dt.datetime

    @classmethod
    def create(cls, backup_place: BackupPlaceId, given_on: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: back_up_media 17.
        """
        raise NotImplementedError


class BackupPassword:
    """The password with which each backup locks the coordinators' part of the data.

    Coordinators keep it apart from the disk.
    """

    organisation: OrganisationId
    protected_password: ProtectedPassword
    given_on: dt.datetime

    @classmethod
    def create(
        cls,
        organisation: OrganisationId,
        protected_password: ProtectedPassword,
        given_on: dt.datetime,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: set_backup_password 5.
        """
        raise NotImplementedError


class PhotoTransfer:
    """One photo transfer that the Desktop shell lists as background work (D-1059).

    Starting a cancelled transfer again records its entry of the list and the status Running, and
    the transfer skips the photos already complete (UC-50 V5.1, UC-50 V5.2).
    """

    task: TaskId
    status: TaskStatus

    @classmethod
    def create(cls, task: TaskId, status: TaskStatus) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: restart_photo_transfer 2.
        """
        raise NotImplementedError
