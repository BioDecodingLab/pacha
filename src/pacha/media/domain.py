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
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Final, NewType, Self

from pacha.media.card_files import CardFile
from pacha.media.night import is_night_at
from pacha.media.rules import Firing, SequenceSpans, TimePlan, cut_firings, name_pattern
from pacha.shared_kernel.dtos import (
    CardImportResult,
    CardVisit,
    SequenceSummary,
)
from pacha.shared_kernel.enumerations import (
    AnalysisUse,
    BackupPlaceKind,
    CaptureMethod,
    CardProblem,
    FileState,
    LostMediumSequenceDecision,
    MediaKind,
    TaskState,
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
from pacha.shared_kernel.numbering import path_on_card
from pacha.shared_kernel.records import Record, card_named, sequence_opened_by
from pacha.shared_kernel.values import Fingerprint, Interval
from pacha.shared_kernel.views import NightPlace

# Fixed namespaces for the identifiers that follow from what an object is. A medium follows from
# its fingerprint, a folder mapping from its folder name and a folder name pattern from its
# organisation, so two computers that record the same file, mapping or pattern meanwhile make one
# row, not two (UC-14 E16); a card follows from its folder's name by
# shared_kernel.records.card_named. The values are random UUIDs, fixed once, and no other use may
# change them.
_MEDIUM_NAMESPACE: Final = uuid.UUID("9a2f7c41-13d8-4e6b-8f0a-b5c1d94e7a32")
_MAPPING_NAMESPACE: Final = uuid.UUID("c71e5b88-0f2d-4a93-a6d4-3e8b19f2c5d7")
_PATTERN_NAMESPACE: Final = uuid.UUID("3b6f0d27-94c1-4e58-b2a7-61d8f0c4e9b3")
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

FolderNamePatternId = NewType("FolderNamePatternId", uuid.UUID)
"""The identifier of a folder name pattern, a type of its own as C7 of D-1066 asks."""


@dataclass(frozen=True, slots=True)
class ArchiveFolder:
    """One card folder of an archive, as the tree shows it before any copy (UC-14 V9.2).

    Attributes:
        folder: The card folder's path, which SourceFolder.files reads.
        name: The folder's own name, which names the card, such as ST03_R1.
        parents: The names of the folders between the archive's top folder and this one, from
            the top down, such as the campaign and the locality.
        file_count: How many files the folder holds.
        size_bytes: The bytes of all its files.
        first_photo_time: The time that the camera wrote in the file that places the folder,
            without a zone: its first photo, which is right (D-683), or the file that stands in
            for it when no photo gives its bytes (reading_that_dates of archive.py). None when
            that file holds no time, or the folder holds no photo.
        first_photo_serial: The camera's serial number in that same file, which tells two
            cameras of one station apart (D-683); None when the file carries none.
    """

    folder: str
    name: str
    parents: tuple[str, ...]
    file_count: int
    size_bytes: int
    first_photo_time: dt.datetime | None
    first_photo_serial: str | None


@dataclass(frozen=True, slots=True)
class ArchiveTree:
    """The card folders of an archive, read once without copying a file (UC-14 V9.2).

    Attributes:
        folders: Every card folder of the archive, in the order of their paths.
    """

    folders: tuple[ArchiveFolder, ...]


@dataclass(frozen=True, slots=True)
class ClockSpan:
    """The class diagrams name this type, without fields, for the spans between two clock readings.

    No code uses it: rules.TimePlan, which the rule of the import gives, carries what the spans
    decide for each file, so a correction and an import read a clock alike (MC5 in
    docs/design/media.md).
    """


@dataclass(frozen=True, slots=True)
class MediaGroup:
    """The media that one new sequence takes when a card is cut again by its interval (A55).

    Attributes:
        deployment: The deployment that holds every medium of the group.
        media: The media, in time order.
    """

    deployment: DeploymentId
    media: tuple[MediaId, ...]


@dataclass(frozen=True, slots=True)
class ProposedCard:
    """One card folder of an archive with the visit that took the card out (UC-14 V9.2, D-683).

    Attributes:
        folder: The card folder's path.
        card_label: The folder's own name, which names the card.
        station: The station that the folder's name matched.
        visit: The visit that took the card out, with its deployment.
        key: The key of the card's deployment in the proposal, which the coordinator confirms:
            the deployment's identifier as text (MI28 in docs/design/media.md).
    """

    folder: str
    card_label: str
    station: StationId
    visit: CardVisit
    key: str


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


class SequenceHold(StrEnum):
    """What holds a sequence, so that no move, regrouping or clock correction splits it (D-681).

    Media notes each hold from a record of Annotation, which owns answers and batches.

    Attributes:
        ANSWERED: An answer names the sequence (UC-14 V12).
        IN_OPEN_BATCH: An open annotation batch or review batch holds the sequence (UC-14 E12).
    """

    ANSWERED = "Answered"
    IN_OPEN_BATCH = "InOpenBatch"


@dataclass(frozen=True, slots=True)
class SequenceRemoval:
    """The record of removal that ends a sequence left without media (D-228).

    Attributes:
        id: The sequence removed.
    """

    id: SequenceId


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
        return card_named(label)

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
        """Moves the card to another deployment, once all its media move there (UC-14 V3.2).

        Steps that call it: move_media 12.

        Args:
            deployment: The deployment that now holds the card.

        Returns:
            The card with its new link; the spans stay with it.
        """
        return replace(self, deployment=deployment)

    def replace_taken_out_at(self, visit: VisitId | None) -> "Card":
        """Records the card at the visit that took it out in its new deployment (UC-14 V3.2).

        The class diagram types the visit as VisitId. The Field register may hold no such visit
        yet, and the row then keeps none, as its column allows (MC4 in docs/design/media.md).

        Steps that call it: move_media 13.

        Args:
            visit: The visit that took the card out, or None when the deployment holds none.

        Returns:
            The card with its new link.
        """
        return replace(self, taken_out_at=visit)

    def get_sequences(self) -> "set[Sequence]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: regroup_sequences 3, correct_clock 6, list_card_sequences 3 and
        list_sequences_blocking_regroup 3.
        """
        raise NotImplementedError

    def regroup(
        self, grouping_interval: dt.timedelta, media: "Collection[CardMedium]"
    ) -> "CardChange":
        """Cuts every sequence of the card again by a new grouping interval (UC-14 V8.2).

        The card is an active record whose media live in rows of their own (D-1087), so the
        service loads them and hands them in. The class diagram returns the records; the change
        holds the objects that the service appends as records.

        Steps that call it: regroup_sequences 6.

        Args:
            grouping_interval: The new interval, more than 0 seconds.
            media: Every medium of the card.

        Returns:
            The card with its new interval, a new sequence per group, every medium in its new
            sequence and the removal of each old sequence.
        """
        regrouped = self.change_grouping_interval(grouping_interval)
        return replace(regrouped.cut_again(grouping_interval, media), cards=(regrouped,))

    def cut_again(
        self, grouping_interval: dt.timedelta | None, media: "Collection[CardMedium]"
    ) -> "CardChange":
        """Cuts whole sequences of the card again by an interval, each group a new sequence.

        The caller hands every medium of each sequence it cuts, so each of those sequences ends
        without media and leaves as a record of removal (D-228). A regrouping cuts them all by
        the new interval; a move cuts the sequences it touches by the card's own (UC-14 V3.2).

        Steps that call it: regroup_sequences 6.2 to 6.6, and move_media 5 and 8 to 11.

        Args:
            grouping_interval: The interval, or None for a time-lapse card.
            media: The media of the sequences to cut, each in the deployment it ends in.

        Returns:
            A new sequence per group, every medium in its new sequence, and the removals.
        """
        by_id = {medium.id: medium for medium in media}
        sequences: list[Sequence] = []
        changed: list[CardMedium] = []
        for group in self.group_by_interval(grouping_interval, media):
            members = [by_id[identifier] for identifier in group.media]
            sequence = Sequence.create_after_import(set(members))
            sequences.append(sequence)
            changed.extend(medium.replace_sequence(sequence.id) for medium in members)
        empty = self.sequences_left_empty(media, changed)
        return CardChange(
            sequences=tuple(sequences),
            media=tuple(changed),
            removed=tuple(SequenceRemoval(s) for s in sorted(empty, key=str)),
        )

    def change_grouping_interval(self, grouping_interval: dt.timedelta) -> "Card":
        """Records the interval that the card's media were grouped by again (UC-14 V8.2).

        Steps that call it: regroup_sequences 6.1.

        Args:
            grouping_interval: The new interval, more than 0 seconds.

        Returns:
            The card with the new interval.
        """
        return replace(self, grouping_interval=grouping_interval)

    def group_by_interval(
        self, grouping_interval: dt.timedelta | None, media: "Collection[CardMedium]"
    ) -> list[MediaGroup]:
        """Cuts the card's media into groups of consecutive firings, one deployment at a time.

        A move can leave a card's media in two deployments, and a sequence lies in one, so each
        deployment groups apart (UC-14 V3.2). A medium whose time cannot be rebuilt is a group of
        its own, as at the import (MI15 in docs/design/media.md).

        Steps that call it: regroup_sequences 6.2 and move_media 5.

        Args:
            grouping_interval: The interval, or None for a time-lapse card, which groups nothing.
            media: The media to group.

        Returns:
            The groups, by deployment and then by the time of their first medium.
        """
        buckets: defaultdict[str, dict[MediaId, CardMedium]] = defaultdict(dict)
        for medium in media:
            buckets[str(medium.deployment)][medium.id] = medium
        groups: list[MediaGroup] = []
        for key in sorted(buckets):
            bucket = buckets[key]
            timed = {i: m.firing for i, m in bucket.items() if not m.time_unrecoverable}
            cut = cut_firings(timed, grouping_interval)
            cut.extend([m.id] for m in bucket.values() if m.time_unrecoverable)
            groups.extend(
                MediaGroup(bucket[group[0]].deployment, tuple(group))
                for group in _by_start(cut, bucket)
            )
        return groups

    def sequences_left_empty(
        self, before: "Collection[CardMedium]", after: "Iterable[CardMedium]"
    ) -> set[SequenceId]:
        """Finds the old sequences that hold no medium once an act has moved media out (A112).

        The class diagram returns the sequences; a removal needs only their identifiers.

        Steps that call it: regroup_sequences 6.5 and correct_clock 8.6.

        Args:
            before: Every medium of the sequences that the act touched, as it was.
            after: The media that the act changed, as they end.

        Returns:
            The sequences left without a medium.
        """
        ending = {medium.id: medium.sequence for medium in after}
        old = {medium.sequence for medium in before if medium.sequence is not None}
        kept = {ending.get(medium.id, medium.sequence) for medium in before}
        return old - kept

    def get_media(self) -> "set[CardMedium]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: correct_clock 3, get_clock_check 3, get_time_correction_result 3,
        list_files_recorded_by_other_import 3 and list_imports 4.
        """
        raise NotImplementedError

    def correct_times(
        self,
        plan: TimePlan,
        *,
        control_photos: Collection[MediaId],
        answered: Collection[SequenceId],
        media: "Collection[CardMedium]",
    ) -> "CardChange":
        """Corrects the card's media from its clock's readings, then splits off each lost time.

        The class diagram hands the card the clock's spans; plan_times, the rule of the import,
        gives what those spans decide for each file (MC5 in docs/design/media.md). A medium that
        the readings place takes the corrected time, confirmed. A medium in a span whose failure
        nothing can rebuild keeps the camera's time, marked unrecoverable, and leaves its sequence
        for one of its own (UC-14 E4.3, D-981). The medium stays when an answer or an open batch
        holds that sequence (UC-14 V14.3) or when it is alone there already. A file that no reading
        reaches stays as it is, and so does the time of a medium already marked unrecoverable (MC6
        there).

        Steps that call it: correct_clock 8.

        Args:
            plan: What the clock's readings decide for each file, by its path in the card folder.
            control_photos: The media that she picked as control photos (UC-14 E4.1).
            answered: The sequences that an answer or an open batch holds.
            media: Every medium of the card, as it is.

        Returns:
            The new sequences, the media as they end and the removal of each emptied sequence.
        """
        changed = {m.id: m for m in _retimed(media, plan, control_photos)}
        sizes = Counter(medium.sequence for medium in media)
        sequences: list[Sequence] = []
        for medium in _in_time_order(changed.values()):
            sequence = medium.sequence
            if sequence is None or not medium.time_unrecoverable or sequence in answered:
                continue
            if sizes[sequence] <= 1:
                continue
            alone = Sequence.create_after_import({medium})
            sequences.append(alone)
            changed[medium.id] = medium.replace_sequence(alone.id)
        empty = self.sequences_left_empty(media, changed.values())
        return CardChange(
            sequences=tuple(sequences),
            media=tuple(_in_time_order(changed.values())),
            removed=tuple(SequenceRemoval(s) for s in sorted(empty, key=str)),
        )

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


def _in_time_order(media: "Iterable[CardMedium]") -> "list[CardMedium]":
    """Order media by time, the identifier breaking a tie, so every computer lists them alike."""
    return sorted(media, key=lambda medium: (medium.timestamp, str(medium.id)))


def _by_start(
    groups: list[list[MediaId]], media: "Mapping[MediaId, CardMedium]"
) -> list[list[MediaId]]:
    """Order groups by the time of their first medium, its identifier breaking a tie."""
    return sorted(groups, key=lambda group: (media[group[0]].timestamp, str(group[0])))


def _retimed(
    media: "Collection[CardMedium]", plan: TimePlan, control_photos: Collection[MediaId]
) -> "list[CardMedium]":
    """Give the media whose time or marks a clock correction changes, as they end (UC-14 E4.3)."""
    changed: list[CardMedium] = []
    for medium in media:
        after = medium
        # A marked time may be the file system's date, as for a photo that a faulty reader cut
        # short. The plan of its path then comes from the whole photo that took the same name
        # later, and it would confirm a time that no camera wrote (MC6 and MI40 in
        # docs/design/media.md).
        if not medium.time_unrecoverable:
            correction = plan.correction_of(medium.card_path)
            if correction.unrecoverable:
                after = after.mark_time_unrecoverable()
            elif correction.confirmed:
                after = after.correct_time(correction.shift)
        if medium.id in control_photos:
            # A picked control photo becomes a camera setup file, so that a later import of the
            # deployment offers it among the control photos again (UC-14 E4.1, D-650).
            after = after.mark_camera_setup()
        if after != medium:
            changed.append(after)
    return changed


CardFailureId = NewType("CardFailureId", uuid.UUID)
"""The identifier of one card failure, random: two computers may record one at the same time."""


@dataclass(frozen=True, slots=True)
class CardFailure:
    """The record that one card was lost or cannot be read, with the reason.

    Attributes:
        id: The failure's identifier.
        kind: Whether the card was lost or is unreadable.
        reason: The reason the coordinator gave.
        card: The card, which holds no media (D-668).
    """

    id: CardFailureId
    kind: CardProblem
    reason: str
    card: CardId

    @classmethod
    def create(cls, card: CardId, kind: CardProblem, reason: str) -> Self:
        """Create the failure of a card that holds no media.

        The design passes the card, and the failure keeps only its identifier, so the caller needs
        no whole card.

        Steps that call it: record_card_problem 3.

        Args:
            card: The card's identifier.
            kind: Whether it was lost or is unreadable.
            reason: The reason the coordinator gave.

        Returns:
            The failure, with an identifier of its own.
        """
        return cls(id=CardFailureId(uuid.uuid4()), kind=kind, reason=reason, card=card)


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
# pylint: disable-next=too-many-public-methods  # The diagram's acts, and two later reads of a file.
class CardMedium(Media):  # pylint: disable=too-many-instance-attributes  # The diagram gives these.
    """One image or video file a camera wrote, imported from its card.

    Example: photo 0437 of ST03_R1.

    A kind of Media, which it can replace everywhere (C11 of D-1066).

    Attributes:
        camera_make: The make that the file names, spelled as the file writes it, such as
            ``BUSHNELL``; None when the file names none. With ``camera_model``, it lets the Field
            register propose a camera's make and model and warn when they differ (UC-12 V6, E7).
            The conceptual model lacks both; the planner gave them on 21 November 2026 (D-1114,
            MR10 in docs/design/media.md).
        camera_model: The model that the file names, spelled as the file writes it; None when
            the file names none.
        sequence: The sequence that holds the medium; None between the medium's creation and its
            grouping, and never in a record (UC-14 import_card 16).
        card: The card that the medium came from.
        store_path: The path of the medium's copy in the local store, which the store finds the
            file by, since two folders of a card may hold the same file name (TC-11).
        moved_from: The deployment that held the medium before its latest move, which the move's
            result shows again (UC-14 V3.2; MQ8 in docs/design/media.md); None before any move.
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
    camera_make: str | None
    camera_model: str | None
    camera_serial_number: str | None
    duration: dt.timedelta | None
    reference_distance_metres: float | None
    is_night: bool | None
    analysis_use: AnalysisUse
    deployment: DeploymentId
    sequence: SequenceId | None
    card: CardId
    store_path: PurePosixPath
    moved_from: DeploymentId | None = None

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

    @property
    def card_path(self) -> str:
        """The file's path inside its card folder, under the camera's name (path_on_card)."""
        return path_on_card(str(self.store_path), self.file_name)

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
        store_path: PurePosixPath,
    ) -> Self:
        """Creates a medium for one file of a card, not yet in a sequence.

        The class diagram types the file as FileView; the medium also keeps the file's
        fingerprint, size, GPS mark, length and the camera's make, model and serial number, which
        only CardFile holds (MR1 and MR10 in docs/design/media.md). A file that carries GPS keeps
        the fingerprint of its shared copy, which the reading of the card computed (UC-14
        main.4, D-881).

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
            store_path: The path that the import chose for the file's copy in both stores (MR9 in
                docs/design/media.md); the class diagram gives the medium no path (MI6 there).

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
            camera_make=file.reading.camera.make,
            camera_model=file.reading.camera.model,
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
            store_path=store_path,
        )

    def replace_deployment(self, deployment: DeploymentId) -> "CardMedium":
        """Moves the medium to the deployment it belongs to (UC-14 V3.2).

        Steps that call it: move_media 7.

        Args:
            deployment: The deployment that now holds the medium.

        Returns:
            The medium with its new link, which keeps the deployment it leaves.
        """
        # The move's result recomputes the deployment that the medium left, which no other row
        # keeps once the card moves whole (UC-14 V3.2; MQ8 in docs/design/media.md).
        left = self.moved_from if deployment == self.deployment else self.deployment
        return replace(self, deployment=deployment, moved_from=left)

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
        """Corrects the medium's time from the camera's time, which stays beside it (UC-14 E4.3).

        A corrected time counts as confirmed, and a time that a correction rebuilds is a real
        time again, so the medium serves every analysis (D-981).

        Steps that call it: correct_clock 8.1.

        Args:
            clock_error: The amount to add to the camera's time: the opposite of the clock's error.

        Returns:
            The medium with its corrected time.
        """
        return replace(
            self,
            timestamp=self.camera_timestamp + clock_error,
            time_confirmed=True,
            time_unrecoverable=False,
            analysis_use=AnalysisUse.FULL,
        )

    def measure_night(self, place: NightPlace | None) -> "CardMedium":
        """Marks whether the medium was taken between sunset and sunrise (UC-14 main.4; D-874).

        The time is the corrected one where a correction exists. A medium whose time cannot be
        recovered counts as neither day nor night, so its mark stays empty (D-981), as does the
        mark of a medium whose station has no position.

        Steps that call it: import_card 15, import_archive 16, correct_clock 8 and move_media 8.

        Args:
            place: Where the sun is read for the medium's deployment, or None while unknown.

        Returns:
            The medium with its night mark.
        """
        if place is None or self.time_unrecoverable:
            return replace(self, is_night=None)
        return replace(self, is_night=is_night_at(self.timestamp, place))

    def mark_time_unrecoverable(self) -> "CardMedium":
        """Keeps the camera's time and marks it as a time that nothing can rebuild (UC-14 E4.3).

        The medium then counts only for the species seen and stays out of time-based analyses,
        such as activity patterns (D-981).

        Steps that call it: correct_clock 8.2.

        Returns:
            The medium with its mark.
        """
        return replace(
            self,
            timestamp=self.camera_timestamp,
            time_confirmed=False,
            time_unrecoverable=True,
            analysis_use=AnalysisUse.SPECIES_SEEN_ONLY,
        )

    def mark_camera_setup(self) -> "CardMedium":
        """Marks the medium as a camera setup file, which a coordinator picked as a control photo.

        Steps that call it: correct_clock 8.3.

        Returns:
            The medium with its mark (UC-14 E4.1, D-650).
        """
        return replace(self, marked_camera_setup=True)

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
        """Tell whether a message may point to an instant of this medium.

        Only a clip takes an instant, and the instant lies between its start and its length, both
        included. A still takes none (UC-45 E4, E4.1).

        Steps that call it: get_media_reference 3.

        Args:
            instant: The moment that the message cites, or None for the medium as a whole.

        Returns:
            True when the instant is absent or lies within the clip.
        """
        if instant is None:
            return True
        return (
            self.kind is MediaKind.CLIP
            and self.duration is not None
            and dt.timedelta(0) <= instant <= self.duration
        )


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

        Steps that call it: import_card 16.2 and import_archive 17.2.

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
    def create_after_import(cls, media: set[CardMedium]) -> Self:
        """Creates a sequence that a move, a regrouping or a clock correction cuts (MC3).

        Each of these acts runs on one computer, so a random identifier names its new sequence,
        which stays new to the card even when its first medium opened an old one. That identifier
        never equals the one that `id_of` gives a medium, so Models reads the act's record of a
        medium in it as a placement, as Media reads every record that supersedes another (MC9).

        Steps that call it: move_media 8, regroup_sequences 6.3 and correct_clock 8.4.

        Args:
            media: The media of the new sequence, at least one.

        Returns:
            The sequence, with a random identifier.
        """
        return replace(cls.create(media), id=SequenceId(uuid.uuid4()))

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

    def destroy(self) -> SequenceRemoval:
        """Ends the sequence once it holds no medium.

        The class diagram returns the Sequence; the destruction is a record of removal of its
        own, which every computer applies by deleting the sequence's row (D-228).

        Steps that call it: move_media 11, regroup_sequences 6.6 and correct_clock 8.7.

        Returns:
            The removal.
        """
        return SequenceRemoval(self.id)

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


@dataclass(frozen=True, slots=True)
class CardChange:
    """The objects that one act on a card's media writes as its records.

    Attributes:
        cards: The cards that the act changed, as they end.
        sequences: The new sequences.
        media: The media that changed, each as it ends.
        removed: The removals of the old sequences that the act left without media (D-228).
    """

    cards: tuple[Card, ...] = ()
    sequences: tuple[Sequence, ...] = ()
    media: tuple[CardMedium, ...] = ()
    removed: tuple[SequenceRemoval, ...] = ()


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


@dataclass(frozen=True)
class FolderNamePattern:
    """The pattern that the card folder names of an organisation follow (UC-14 V9.1).

    PACHA reads the station and the revision from each folder name, such as ST03_R1 for station
    ST03, revision 1 (strike S11). The pattern writes ``{station}`` where the station's code
    stands and ``{revision}`` where the revision's number stands: ``{station}_R{revision}``.

    Attributes:
        id: The pattern's identifier, which follows from the organisation, so a pattern saved
            later replaces the earlier one on every computer.
    """

    id: FolderNamePatternId
    organisation: OrganisationId
    pattern: str

    @classmethod
    def create(cls, organisation: OrganisationId, pattern: str) -> Self:
        """Creates the pattern of an organisation's folder names.

        Steps that call it: save_folder_name_pattern 3.

        Args:
            organisation: The organisation whose folders follow the pattern.
            pattern: The pattern, such as ``{station}_R{revision}``.

        Returns:
            The pattern.

        Raises:
            ValueError: When the pattern does not mark the station once, marks the revision twice
                or holds another brace, since PACHA could read no station from it.
        """
        name_pattern(pattern)
        identifier = FolderNamePatternId(uuid.uuid5(_PATTERN_NAMESPACE, str(organisation)))
        return cls(identifier, organisation, pattern)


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


PhotoTransferId = NewType("PhotoTransferId", uuid.UUID)
"""The identifier of one restart of a photo transfer, random: a task may restart more than once."""


@dataclass(frozen=True, slots=True)
class PhotoTransfer:
    """One photo transfer that the Desktop shell lists as background work (D-1059).

    Starting a cancelled transfer again records its entry of the list and the status Running, and
    the transfer skips the photos already complete (UC-50 V5.1, UC-50 V5.2).

    Attributes:
        id: The restart's identifier.
        task: The task in the list of background work that the restart starts again.
        status: What the task does after the restart; always Running.
    """

    id: PhotoTransferId
    task: TaskId
    status: TaskState

    @classmethod
    def create(cls, task: TaskId, status: TaskState) -> Self:
        """Create the record of a transfer that starts again.

        Steps that call it: restart_photo_transfer 2.

        Args:
            task: The cancelled task.
            status: The state it takes, Running.

        Returns:
            The transfer, with an identifier of its own.
        """
        return cls(id=PhotoTransferId(uuid.uuid4()), task=task, status=status)
