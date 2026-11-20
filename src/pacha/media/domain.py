"""The domain classes of Media: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every class of the design here.

import datetime as dt
import uuid
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import Final, NewType, Self

from pacha.media.card_files import CardFile
from pacha.media.rules import Firing, SequenceSpans
from pacha.shared_kernel.dtos import CardImportResult, ControlPhotoTime, SequenceSummary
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
    CardId,
    DeploymentId,
    MediaId,
    MemoryCardId,
    OrganisationId,
    PersonId,
    SequenceId,
    StationId,
    TaskId,
    VerifiedCopyId,
    VisitId,
)
from pacha.shared_kernel.records import Record, sequence_opened_by
from pacha.shared_kernel.values import Fingerprint, Interval

# Fixed namespaces for the identifiers that follow from what an object is. A card follows from its
# folder's name, a medium from its fingerprint and a folder mapping from its folder name, so two
# computers that record the same card, file or mapping meanwhile make one row, not two (UC-14
# E16). The values are random UUIDs, fixed once, and no other use may change them.
_CARD_NAMESPACE: Final = uuid.UUID("5d0c3f0e-6a41-4b1f-9b7e-2c58e0a7d6a1")
_MEDIUM_NAMESPACE: Final = uuid.UUID("9a2f7c41-13d8-4e6b-8f0a-b5c1d94e7a32")
_MAPPING_NAMESPACE: Final = uuid.UUID("c71e5b88-0f2d-4a93-a6d4-3e8b19f2c5d7")
# A medium has one copy on each place, so the copy's identifier follows from the two. A copy
# checked again, or dropped after «Borrar el archivo», keeps that identifier and its record
# supersedes the earlier one (D-265); two computers that back up the same medium onto the same
# place meanwhile make one row. The value is a random UUID, fixed once.
_COPY_NAMESPACE: Final = uuid.UUID("3b9e6d12-7c4f-4a85-9e21-d07a5c8f1b46")

FolderMappingId = NewType("FolderMappingId", uuid.UUID)
"""The identifier of a folder mapping, a type of its own as C7 of D-1066 asks."""

BackupRunId = NewType("BackupRunId", uuid.UUID)
"""The identifier of a backup run, a type of its own as C7 of D-1066 asks."""

BackupPasswordId = NewType("BackupPasswordId", uuid.UUID)
"""The identifier of a coordinators' backup password, a type of its own as C7 of D-1066 asks."""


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
    """The coordinators' backup password in the form that the backup destination keeps.

    The form is rclone's obscured form, which rclone turns back into the password without any key,
    so a later backup locks the coordinators' part without asking again (UC-15 V8.4). The form
    hides the password from a reader's eye only, so records.COORDINATOR_RECORD_TYPES names its
    record for the outbox's rule of folders, which sends it to the coordinators' folder (D-354,
    D-861).

    Attributes:
        text: The obscured form, as the destination wrote it.
    """

    text: str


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
    """The three marks that the import gives the time of one file (UC-14 E2.1, E4.3, E19.3).

    Attributes:
        time_confirmed: Whether the time is right: the file is among the card's first photos, no
            reading of the clock disagrees, or a correction has fixed it (D-664, D-685).
        time_unrecoverable: Whether the clock failed in a span that nothing can rebuild, so the
            file keeps the camera's time (D-981).
        marked_camera_setup: Whether the file shows the team arriving or serves as a control
            photo, which PACHA marks as a camera setup file (UC-14 E19.3, D-650).
    """

    time_confirmed: bool
    time_unrecoverable: bool
    marked_camera_setup: bool


@dataclass(frozen=True, slots=True)
class Grouping:
    """Where a medium went when its card grouped it: an existing sequence or a new one.

    Attributes:
        sequence: The sequence that now holds the medium.
        created: The sequence, when this grouping made it; None when the medium joined one that
            already existed, whose record does not change (UC-14 V1.3).
    """

    sequence: SequenceId
    created: "Sequence | None"


# Not frozen, because the import groups each file into the card's spans one after another. The
# other fields never change after the card is made, so they alone give equality and the hash.
@dataclass(unsafe_hash=True)
class Card:  # pylint: disable=too-many-instance-attributes  # The class diagram gives these.
    """One stay of a memory card in a camera, imported into one deployment.

    The stay runs from the visit that put the card in to the visit that took it out. Example:
    ST03_R1.

    Attributes:
        id: The card's identifier, which follows from its label (UC-14 E16).
        spans: The time that each of the card's sequences covers, which a new medium joins by the
            grouping interval. The spans are the one part of the card that changes, as each file
            is grouped. They sit outside the card's row, its comparison and its hash, and hold
            what the card's media rows hold, read once when the card was loaded.
    """

    id: CardId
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
    spans: SequenceSpans = field(default_factory=SequenceSpans, compare=False, repr=False)

    @staticmethod
    def id_of(label: str) -> CardId:
        """Give the identifier of the card that a folder name stands for.

        Args:
            label: The card's folder name, such as ST03_R1.

        Returns:
            The same identifier on every computer.
        """
        return CardId(uuid.uuid5(_CARD_NAMESPACE, label))

    @classmethod
    def create(  # pylint: disable=too-many-arguments  # The class diagram gives four, the period one more.
        cls,
        label: str,
        grouping_interval: dt.timedelta | None,
        deployment: DeploymentId,
        taken_out_at: VisitId | None,
        *,
        period: Interval[dt.datetime],
    ) -> Self:
        """Creates a card with its mandatory attributes and links.

        The class diagram gives the card's period no argument, since the period derives from the
        visits that put the card in and took it out. The card's row cannot hold no period, so the
        import gives the card the span from the deployment's start to the visit that took it out.
        The derived attributes start neutral: the queries that read them derive them again
        (D-235).

        Steps that call it: import_card 8 and import_archive 9.

        Args:
            label: The card's folder name.
            grouping_interval: The interval the import used; None for a time-lapse card.
            deployment: The deployment that holds the card.
            taken_out_at: The visit that took the card out.
            period: The span that the row keeps until a query derives it.

        Returns:
            The card, with no sequence yet.
        """
        return cls(
            id=cls.id_of(label),
            label=label,
            grouping_interval=grouping_interval,
            imported_at=None,
            period=period,
            times_confirmed=False,
            awaits_answer=False,
            backed_up=False,
            deployment=deployment,
            taken_out_at=taken_out_at,
            memory_card=None,
            imported_by=None,
        )

    def group_medium(
        self, medium: "CardMedium", grouping_interval: dt.timedelta | None
    ) -> Grouping:
        """Puts a medium into the sequence it falls within, or opens a new sequence for it.

        A time-lapse photo always opens a sequence of its own (D-680). The class diagram returns
        the Sequence; the import also needs to know whether the sequence is new, because only a
        new sequence gets a record (UC-14 V1.3).

        Steps that call it: import_card 16 and import_archive 17.

        Args:
            medium: The medium to place.
            grouping_interval: The grouping interval, or None for a time-lapse card.

        Returns:
            The sequence that holds the medium, with the sequence itself when this call made it.
        """
        joined = self.sequence_within(medium, grouping_interval)
        if joined is not None:
            self.spans.add(joined, medium.firing)
            return Grouping(joined, None)
        sequence = Sequence.create({medium})
        self.spans.add(sequence.id, medium.firing)
        return Grouping(sequence.id, sequence)

    def sequence_within(
        self, medium: "CardMedium", grouping_interval: dt.timedelta | None
    ) -> SequenceId | None:
        """Finds the sequence of the card that a medium falls within, and changes nothing.

        The class diagram returns the Sequence; the identifier is all that the grouping needs.

        Steps that call it: import_card 16.1 and import_archive 17.1.

        Args:
            medium: The medium in hand.
            grouping_interval: The grouping interval, or None for a time-lapse card.

        Returns:
            The sequence's identifier, or None when the medium falls within none.
        """
        return self.spans.within(medium.firing, grouping_interval)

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


@dataclass(frozen=True)
class Media:  # pylint: disable=too-many-instance-attributes  # The class diagram gives these.
    """One image or video file PACHA keeps.

    The file is a medium from a card, or a photo that an expert brings from outside PACHA.

    The kinds of Media are BroughtPhoto and CardMedium. Every media is one of these kinds.

    Attributes:
        id: The medium's identifier, which follows from its fingerprint (UC-14 E16).
    """

    id: MediaId
    kind: MediaKind
    fingerprint: Fingerprint
    size_bytes: int
    imported_at: dt.datetime
    file_state: FileState
    file_state_reason: str | None
    file_state_since: dt.datetime | None
    file_public: bool
    imported_by: PersonId


@dataclass(frozen=True)
class CardMedium(Media):  # pylint: disable=too-many-instance-attributes  # The diagram gives these.
    """One image or video file a camera wrote, imported from its card.

    Example: photo 0437 of ST03_R1.

    A kind of Media, which it can replace everywhere (C11 of D-1066).

    Attributes:
        sequence: The sequence that holds the medium; None between the medium's creation and its
            grouping, and never in a record (UC-14 import_card 16).
        card: The card that the medium came from.
        store_path: The path of the medium's copy in the local store, which the store finds the
            file by, since two folders of a card may hold the same file name (TC-11).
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
    sequence: SequenceId | None
    card: CardId
    store_path: PurePosixPath

    @staticmethod
    def id_of(fingerprint: Fingerprint) -> MediaId:
        """Give the identifier of the medium whose file has a fingerprint.

        Args:
            fingerprint: The file's SHA-256 (D-584).

        Returns:
            The same identifier on every computer.
        """
        return MediaId(uuid.uuid5(_MEDIUM_NAMESPACE, fingerprint))

    @property
    def firing(self) -> Firing:
        """The time the medium covers: an instant for a still, the clip's length for a clip.

        A clip whose length is unknown covers its start only, since nothing says where it ends
        (D-260).
        """
        return Firing(self.timestamp, self.timestamp + (self.duration or dt.timedelta(0)))

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        file: CardFile,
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
        """Creates a medium for one file of a card, not yet in a sequence.

        The class diagram types the file as FileView; the medium also keeps the file's
        fingerprint, size, GPS mark, camera serial number and length, which only CardFile holds
        (MR1 in docs/design/media.md). A file that carries GPS keeps the fingerprint of its shared
        copy, which the reading of the card computed (UC-14 main.4, D-881).

        Steps that call it: import_card 15 and import_archive 16.

        Args:
            file: The file as the card folder gave it.
            card: The card that the file came from.
            deployment: The deployment that holds the medium.
            imported_by: The coordinator who imports it.
            imported_at: The trusted time of the import (D-371).
            capture_method: Time-lapse or activity detection.
            camera_timestamp: The time the camera wrote, with the deployment's offset.
            timestamp: The camera's time with the clock's correction (D-1036).
            file_state: Available, unverified or unreadable.
            time_confirmed: The mark of E2.1 and E4.3.
            time_unrecoverable: The mark of E4.3.
            marked_camera_setup: The mark of E19.3.

        Returns:
            The medium, with no sequence yet.
        """
        unreadable = file.reading.unreadable
        return cls(
            id=cls.id_of(file.fingerprint),
            kind=file.reading.kind,
            fingerprint=file.fingerprint,
            size_bytes=file.size_bytes,
            imported_at=imported_at,
            file_state=file_state,
            file_state_reason=None if unreadable is None else unreadable.value,
            file_state_since=None if unreadable is None else imported_at,
            file_public=False,
            imported_by=imported_by,
            file_name=file.file_name,
            capture_method=capture_method,
            camera_timestamp=camera_timestamp,
            timestamp=timestamp,
            time_confirmed=time_confirmed,
            time_unrecoverable=time_unrecoverable,
            carries_gps=file.reading.carries_gps,
            shared_copy_fingerprint=file.shared_copy,
            marked_camera_setup=marked_camera_setup,
            camera_serial_number=file.reading.camera.serial_number,
            duration=file.reading.duration,
            reference_distance_metres=None,
            is_night=None,
            analysis_use=(
                AnalysisUse.SPECIES_SEEN_ONLY if time_unrecoverable else AnalysisUse.FULL
            ),
            deployment=deployment,
            sequence=None,
            card=card.id,
            store_path=PurePosixPath(card.label) / file.file,
        )

    def replace_deployment(self, deployment: DeploymentId) -> "CardMedium":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: move_media 7.
        """
        raise NotImplementedError

    def replace_sequence(self, sequence: SequenceId) -> "CardMedium":
        """Puts the medium into a sequence; the medium itself stays as it is.

        The class diagram types the argument as Sequence; the link needs only its identifier.

        Steps that call it: import_card 16, move_media 9, regroup_sequences 6.4 and correct_clock
        8.5.

        Args:
            sequence: The sequence that now holds the medium.

        Returns:
            The medium with its new link.
        """
        return replace(self, sequence=sequence)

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


@dataclass(frozen=True)
class Sequence:  # pylint: disable=too-many-instance-attributes  # The class diagram gives these.
    """One firing of the camera: the burst of media it produced.

    The grouping interval groups the burst. Example: ST03_R1-0437.

    Attributes:
        id: The sequence's identifier, made when its first medium arrives.
    """

    id: SequenceId
    captured_at: dt.datetime
    withdrawn: bool
    incomplete: bool
    in_repair: bool
    complete: bool
    confidence: float | None
    is_night: bool
    disagrees_with_comparison_model: bool

    @staticmethod
    def id_of(card: CardId, first_medium: Fingerprint) -> SequenceId:
        """Give the sequence that a medium opens; two computers that group a card agree (MI1).

        Args:
            card: The card of the sequence.
            first_medium: The fingerprint of the sequence's first medium.

        Returns:
            The same identifier on every computer.
        """
        return sequence_opened_by(card, first_medium)

    @classmethod
    def create(cls, media: set[CardMedium]) -> Self:
        """Creates a sequence that holds some media.

        The derived attributes start neutral, and the queries that read them derive them again
        (D-235); `captured_at` takes the earliest time of the media, since the column cannot be
        empty.

        Steps that call it: import_card 16.2, import_archive 17.2, move_media 8, regroup_sequences
        6.3 and correct_clock 8.4.

        Args:
            media: The media of the new sequence, at least one.

        Returns:
            The sequence, whose identifier follows from its first medium (``id_of``).

        Raises:
            ValueError: When no medium is given, since a sequence holds at least one.
        """
        if not media:
            message = "a sequence holds at least one medium"
            raise ValueError(message)
        # The earliest firing opens the sequence; the fingerprint breaks a tie of two media taken
        # at one instant, so every computer names the same first medium (MI1).
        first = min(media, key=lambda medium: (medium.timestamp, medium.fingerprint))
        return cls.opened_by(first.card, first.fingerprint, first.timestamp)

    @classmethod
    def opened_by(cls, card: CardId, first_medium: Fingerprint, captured_at: dt.datetime) -> Self:
        """Creates the sequence that a medium opens, which the grouping names by its fingerprint.

        Args:
            card: The card of the sequence.
            first_medium: The fingerprint of its first medium.
            captured_at: The first medium's time, the earliest of the sequence.

        Returns:
            The sequence, with derived attributes that start neutral (D-235).
        """
        return cls(
            id=cls.id_of(card, first_medium),
            captured_at=captured_at,
            withdrawn=False,
            incomplete=False,
            in_repair=False,
            complete=False,
            confidence=None,
            is_night=False,
            disagrees_with_comparison_model=False,
        )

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


@dataclass(frozen=True)
class BackupPlace:
    """A disk or a cloud account the organisation owns, accepted as a place for backups.

    One coordinator keeps each such place (D-862).

    Attributes:
        id: The place's identifier, random, since two computers may record places of the same
            name at the same time (X1 of create_backup_place).
        lost: Whether a coordinator recorded the place lost; its copies then stop counting as
            verified (D-913).
        last_run_at: When a backup run last wrote to the place; None before its first run.
    """

    id: BackupPlaceId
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

        Args:
            name: The place's name, unique in the organisation (C39).
            kind: A disk or a cloud account.
            keeper: The coordinator who keeps the place (D-862).
            organisation: The organisation that owns it.

        Returns:
            The place, not lost and with no run yet.
        """
        place = BackupPlaceId(uuid.uuid4())
        return cls(
            id=place,
            name=name,
            kind=kind,
            lost=False,
            last_run_at=None,
            keeper=keeper,
            organisation=organisation,
        )

    def mark_lost(self) -> "BackupPlace":
        """Record the place lost, such as a disk that failed or went missing (UC-15 V6.1).

        Steps that call it: record_backup_place_lost 3.

        Returns:
            The place, lost; a place stays lost, since no act finds it again (D-913).
        """
        return replace(self, lost=True)

    def replace_keeper(self, keeper: PersonId) -> "BackupPlace":
        """Name the coordinator who keeps the place now (UC-36 V9.2; D-862).

        Steps that call it: record_backup_keeper 3.

        Args:
            keeper: The coordinator who recovered the place from its earlier keeper.

        Returns:
            The place with its new keeper.
        """
        return replace(self, keeper=keeper)

    def record_run_at(self, last_run_at: dt.datetime) -> "BackupPlace":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: back_up_media 15.

        Args:
            last_run_at: When the run wrote to the place.

        Returns:
            The place with that time, so it leaves the list of places not yet cleaned (UC-15 V7.3).
        """
        return replace(self, last_run_at=last_run_at)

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


@dataclass(frozen=True)
class VerifiedCopy:
    """One medium's copy on one backup place, checked against the medium's fingerprint.

    Attributes:
        id: The copy's identifier, which follows from the medium and the place.
        verified_at: When the copy last passed its check (D-371).
        counts_as_verified: Whether the place holds the copy and the copy passed its last check.
            A copy on a place recorded lost stops counting even while this stays true, since
            the place's loss decides it (D-913).
        media: The medium (A64).
        backup_place: The place that holds the copy (A64).
    """

    id: VerifiedCopyId
    verified_at: dt.datetime
    counts_as_verified: bool
    media: MediaId
    backup_place: BackupPlaceId

    @classmethod
    def create(cls, medium: MediaId, place: BackupPlaceId, verified_at: dt.datetime) -> Self:
        """Create the copy of a medium on a place, which has just passed its check.

        Steps that call it: back_up_media 10.1 and back_up_media 11.1.

        Args:
            medium: The medium.
            place: The place.
            verified_at: When the copy passed its check.

        Returns:
            The copy, counting as verified.
        """
        return cls(
            id=cls.id_of(medium, place),
            verified_at=verified_at,
            counts_as_verified=True,
            media=medium,
            backup_place=place,
        )

    @staticmethod
    def id_of(medium: MediaId, place: BackupPlaceId) -> VerifiedCopyId:
        """Give the identifier of a medium's copy on a place.

        Args:
            medium: The medium.
            place: The place.

        Returns:
            The same identifier on every computer.
        """
        return VerifiedCopyId(uuid.uuid5(_COPY_NAMESPACE, f"{medium}|{place}"))

    def drop(self) -> "VerifiedCopy":
        """Record that the place no longer holds a good copy (UC-15 V7.3, E2).

        The place dropped the copy of an erased file, or the copy failed its check again.

        Returns:
            The copy, no longer counting as verified.
        """
        return replace(self, counts_as_verified=False)


@dataclass(frozen=True)
class FolderMapping:
    """The station that card folders with a given name come from (UC-14 V9.2).

    PACHA matches the next folder with that name to the station (strike S11).

    Attributes:
        id: The mapping's identifier, which follows from the folder name, so a second mapping of
            the same name replaces the first.
    """

    id: FolderMappingId
    folder_name: str
    station: StationId

    @classmethod
    def create(cls, folder_name: str, station: StationId) -> Self:
        """Creates the mapping of a folder name to a station.

        Steps that call it: import_archive 6 and save_folder_mapping 2.

        Args:
            folder_name: The name that the card folders carry.
            station: The station they come from.

        Returns:
            The mapping.
        """
        mapping = FolderMappingId(uuid.uuid5(_MAPPING_NAMESPACE, folder_name))
        return cls(mapping, folder_name, station)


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


@dataclass(frozen=True)
class BackupRun:
    """One run of a backup, kept for the backup place that the run wrote to (UC-15 main.4).

    The run names its locking password by the day the password was given (UC-15 V8.4; strike S15).
    """

    id: BackupRunId
    backup_place: BackupPlaceId
    given_on: dt.datetime

    @classmethod
    def create(cls, backup_place: BackupPlaceId, given_on: dt.datetime) -> Self:
        """Create the run of a backup onto a place.

        Steps that call it: back_up_media 17.

        Args:
            backup_place: The place that the run wrote to.
            given_on: When the password that locks the run was given.

        Returns:
            The run, with a random identifier, since each run is new.
        """
        return cls(BackupRunId(uuid.uuid4()), backup_place, given_on)


@dataclass(frozen=True)
class BackupPassword:
    """The password with which each backup locks the coordinators' part of the data.

    Coordinators keep it apart from the disk.
    """

    id: BackupPasswordId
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

        Args:
            organisation: The organisation whose backups the password locks.
            protected_password: The password in its protected form, never the clear text.
            given_on: When a coordinator gave it.

        Returns:
            The password, with a random identifier: a new password never replaces the record of
            an earlier one, since each earlier backup keeps its own (UC-15 V8.4).
        """
        return cls(BackupPasswordId(uuid.uuid4()), organisation, protected_password, given_on)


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
