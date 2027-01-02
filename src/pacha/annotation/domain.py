"""The domain classes of Annotation: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import dataclasses
import datetime as dt
import hashlib
import json
import math
import uuid
from collections import defaultdict
from collections.abc import Collection, Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import chain
from types import MappingProxyType
from typing import Any, ClassVar, Final, NamedTuple, NewType, Self, TypedDict, assert_never

from pydantic import JsonValue

from pacha.annotation.consensus.draw import draw
from pacha.annotation.consensus.rule import MILLIONTHS, fixed_points
from pacha.annotation.consensus.taxa import shared_group
from pacha.annotation.defaults import RULE_PARAMETERS, RuleValues
from pacha.annotation.errors import FieldNoLongerHeld
from pacha.annotation.field_rules import (
    GroupKey,
    RefusedRow,
    TextPurpose,
    definition_of,
    finest_group,
    groups_of,
    holds_name,
    is_given,
    most_threatened,
    rank_of,
    reworded,
    texts_for,
    wording_of,
)
from pacha.annotation.frames import FrameOrder
from pacha.annotation.rule_reading import changes as changed_values
from pacha.annotation.rule_reading import describe_parameters, parameters_of, setting_changes
from pacha.annotation.sequence_fields import field_identifier
from pacha.annotation.species_groups import NO_GROUPS, SpeciesGroup, SpeciesGroups
from pacha.annotation.versions import normal_wording
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    AnimalToIdentify,
    AnswerComparison,
    AnswerCounts,
    AnsweredFieldView,
    AnswerLine,
    AnswerLock,
    AnswerSummary,
    AnswerView,
    AssignmentRow,
    AssignmentSummary,
    AuditFinding,
    BatchFieldNeed,
    BatchHistory,
    BatchHolding,
    BatchNeed,
    BatchOffer,
    BatchProgress,
    BatchToDistribute,
    BehaviourSpanView,
    BlankUnderSweep,
    Box,
    BoxDeletion,
    BoxPlacement,
    BoxView,
    BrokenRule,
    CalibrationEntry,
    CalibrationPreview,
    CalibrationResult,
    CalibrationSchedule,
    CharacteristicView,
    ClosingView,
    ConsensusRuleVersion,
    ConversationMessage,
    DisagreeingSequence,
    Doubt,
    DoubtfulFieldLine,
    DoubtfulFieldView,
    EscalatedField,
    EscalationRecord,
    ExcludedBatch,
    ExpertsCheckSetting,
    ExportScope,
    FieldAlphaFigure,
    FieldAnswer,
    FieldAsAsked,
    FieldNeed,
    FieldOutcome,
    FieldStanding,
    FieldValueView,
    FieldView,
    FinalityWarning,
    FrameRef,
    HandBackEntry,
    HandBackPreview,
    HandBackResult,
    IndividualAnswer,
    IndividualCandidate,
    IndividualCard,
    IndividualDetail,
    IndividualMerge,
    IndividualOutcome,
    IndividualRemoval,
    IndividualStatus,
    IndividualSummary,
    IndividualUse,
    IndividualView,
    LastAnswer,
    LeftOutGroup,
    LocalisedText,
    LockConflict,
    MergeEntry,
    MergeRefusal,
    MessageDraft,
    NameHolder,
    NumberFieldLimits,
    NumberRange,
    ObservationFieldDraft,
    ObservationFieldListItem,
    ObservationFieldView,
    OpenFieldsNotice,
    PartitionFilters,
    PartitionProposal,
    PartitionRequest,
    PartitionScope,
    Period,
    PersonOrVehicleAnswer,
    PhotoUpload,
    PhotoView,
    PrioritisedSetSummary,
    ProposalAcceptance,
    ProposalAdjustment,
    ProposalSummary,
    ProposalView,
    ProposedBatch,
    ReferencePhotoView,
    RestrictedFieldAgreement,
    ReturnWarning,
    ReviewAssignmentSummary,
    ReviewBatchOffer,
    ReviewProgress,
    RoomCheck,
    RuleChange,
    RuleParameterInfo,
    RuleParameters,
    SequenceAnswer,
    SequenceUnderReview,
    SightingView,
    SilentAssignment,
    SpeciesThreat,
    TargetFieldOffer,
    TaxonomicGroupListItem,
    TextChange,
    ThreatCategoryProposalView,
    ThreatProposal,
    TrackStretch,
    TrackView,
    UnsavedWork,
    ValueAsAsked,
    ValueChangeResult,
    ValueDraft,
    ValueImportResult,
    ViewFlank,
)
from pacha.shared_kernel.enumerations import (
    AcceptanceScope,
    AdjustmentKind,
    AnswerDisposition,
    AnswerGranularity,
    AnswerKind,
    AnswerOrigin,
    AnswerPlace,
    AssignmentKind,
    AssignmentState,
    AuditModel,
    BatchDifficulty,
    BatchFilter,
    BatchKind,
    BatchState,
    BoxKind,
    CalibrationFrequency,
    ClassificationMethod,
    ConfidenceBand,
    DayOrNight,
    DeletionReach,
    Direction,
    ExpertsCheckTrigger,
    FieldKind,
    FieldReaders,
    FieldState,
    FieldStateFilter,
    FileState,
    FinalKind,
    Flank,
    HandBackReason,
    IndividualAnswerKind,
    IndividualState,
    InterfaceLanguage,
    LeftOutReason,
    LevelOfMeasurement,
    MembershipEnd,
    MergeRefusalReason,
    NotReadableBecause,
    PartitionCriterion,
    PersonStatus,
    RefusalReason,
    ReviewReason,
    Role,
    ScheduleFrequency,
    ScopeLevel,
    SpeciesBasis,
    TaxonRank,
    ThreatCategory,
    ThreatCategoryProposalState,
    ThreatList,
    TrackKind,
    TrackOrigin,
    ValueStatus,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    BoundingBoxId,
    CalibrationId,
    CameraId,
    CardId,
    CharacteristicId,
    DeploymentId,
    FieldOfASequenceId,
    FieldValueId,
    IndividualId,
    InferenceRunId,
    MediaId,
    MergeId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    RecordId,
    RuleVersionNumber,
    SequenceId,
    SpeciesGroupId,
    SpeciesId,
    StationId,
    SurveyId,
    TaxonomicGroupId,
    ThreatCategoryProposalId,
    TrackId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import (
    ArrivalKey,
    Interval,
    MultilingualText,
    PersonReading,
    Schedule,
)
from pacha.shared_kernel.views import Sequence


def refuse_unfit_individual_answer(answer: IndividualAnswer) -> None:
    """Refuse an answer whose parts do not fit together (P6 and P7 of record_individual_answer).

    A catalogue individual names one, a new individual picks views and names none, and not
    identifiable names none (UC-48 main.3, V1.1, V2.1). Each view that she picks has its flank,
    because a picked view may become a reference photo, which has one flank (UC-48 V1.2, D-1114).
    She may also mark a view that she does not pick.

    Args:
        answer: The answer as the screen built it.

    Raises:
        InvalidInputError: When a part is missing or does not belong to the kind, when a picked
            view has no flank, or when a view has two. The screen builds the answer from her choice
            and asks for the flank of each view that she picks, so the caller broke P6 or P7.
    """
    named = answer.individual is not None
    fits = {
        IndividualAnswerKind.CATALOGUE_INDIVIDUAL: named,
        IndividualAnswerKind.NEW_INDIVIDUAL: not named and bool(answer.views),
        IndividualAnswerKind.NOT_IDENTIFIABLE: not named,
    }[answer.kind]
    if not fits:
        message = f"the parts of an answer of kind {answer.kind.value} do not fit it"
        raise InvalidInputError(_ANSWER_INPUT, message)
    marked = {mark.medium for mark in answer.flanks}
    if len(marked) < len(answer.flanks):
        message = "a view of the animal has two flanks"
        raise InvalidInputError(_ANSWER_INPUT, message)
    if not answer.views <= marked:
        message = "a view that she picked has no flank"
        raise InvalidInputError(_ANSWER_INPUT, message)


def refuse_unfit_merge(merge: IndividualMerge, kept: "Individual", absorbed: "Individual") -> None:
    """Refuse a merge that the screen never offers (P3 of merge_individuals).

    The two must be different individuals, and each characteristic she keeps comes from one of
    them (UC-49 V1.1, I-17).

    Args:
        merge: What she asks for.
        kept: The individual whose code stays, as the catalogue shows it now.
        absorbed: The individual that joins it, as the catalogue shows it now.

    Raises:
        InvalidInputError: When the two are one individual, or she keeps a characteristic that
            neither carries.
    """
    if merge.kept == merge.absorbed:
        message = "an individual cannot be merged with itself"
        raise InvalidInputError(MERGE_INPUT, message)
    if not merge.characteristics <= kept.characteristics | absorbed.characteristics:
        message = "the characteristics she keeps come from the two individuals"
        raise InvalidInputError(MERGE_INPUT, message)


ReferencePhotoId = NewType("ReferencePhotoId", uuid.UUID)
"""Identifies one reference photo of an individual. The photo is its own first record (D-580).

No operation of the catalog takes a photo by its identifier, since an expert names a photo by
its medium; the type lives in Annotation, which alone keeps the photos (C7 of D-1066).
"""

# A behaviour span and a not-public mark are their own records, and the shared kernel names no
# type for their identifiers, so the module gives each one here (C7 of D-1066).
BehaviourSpanId = NewType("BehaviourSpanId", uuid.UUID)
"""Identifies one behaviour span: a stretch of a track where the animal shows one behaviour.

The span is its own record and takes that record's identifier (UC-02 V13, D-580).
"""

NotPublicMarkId = NewType("NotPublicMarkId", uuid.UUID)
"""Identifies one not-public mark, which keeps a medium out of published packages (D-966).

The mark is its own record and takes that record's identifier (D-580).
"""

# Every computer, and Media's reaction, derive a reference photo's medium from this namespace
# (A76, D-1056). The namespace never changes: a new value would cut the link of every photo
# kept before.
_KEPT_PHOTO: Final = uuid.UUID("5a1d7f0e-0c2b-5d0e-9a51-2b3c4d5e6f70")


def kept_photo(photo: ReferencePhotoId) -> MediaId:
    """Give the identifier of the brought photo that Media keeps for a reference photo.

    The identifier is a UUID version 5 of the photo's own, so every computer derives the same
    medium from the photo's record without asking Media (A76, D-1056).

    Args:
        photo: The reference photo.

    Returns:
        The medium's identifier.
    """
    return MediaId(uuid.uuid5(_KEPT_PHOTO, str(photo)))


def _id_list(identifiers: Iterable[uuid.UUID]) -> list[JsonValue]:
    # A set has no order, so a record writes its identifiers sorted, and one act gives one line.
    return [str(identifier) for identifier in sorted(identifiers, key=str)]


def _items(value: object) -> list[object]:
    # A record's body keeps a set of identifiers as a list of their texts.
    if not isinstance(value, list):
        message = f"a record keeps a list of identifiers, not {value!r}"
        raise TypeError(message)
    return value


def _instant(value: dt.datetime) -> str:
    # A record keeps each instant in UTC at the precision of the trusted time (D-371).
    return value.astimezone(dt.UTC).isoformat(timespec="microseconds")


def wording_to_json(wording: MultilingualText) -> dict[str, JsonValue]:
    """Write a wording with its translations as JSON values, in the form its column keeps.

    Args:
        wording: The wording.

    Returns:
        The original, its language and the translations by language.
    """
    return {
        "original": wording.original,
        "original_language": wording.original_language.value,
        "translations": {
            language.value: text for language, text in sorted(wording.translations.items())
        },
    }


def wording_from_json(value: object) -> MultilingualText:
    """Read a wording back from its JSON values.

    Args:
        value: The JSON object that wording_to_json wrote.

    Returns:
        The wording.

    Raises:
        TypeError: The value is no such object.
    """
    if not isinstance(value, dict):
        message = f"a wording is a JSON object, not {value!r}"
        raise TypeError(message)
    translations = value["translations"]
    if not isinstance(translations, dict):
        message = f"a wording's translations are a JSON object, not {translations!r}"
        raise TypeError(message)
    return MultilingualText(
        original=str(value["original"]),
        original_language=InterfaceLanguage(str(value["original_language"])),
        translations={InterfaceLanguage(str(k)): str(v) for k, v in translations.items()},
    )


@dataclass(frozen=True, slots=True)
class AnswerPoint:
    """The class diagrams name this type without its fields.

    Annotation and FieldOfASequence use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True)
class CalibrationValues:
    """The values that one calibration sets, which a return to it copies (UC-47 V5.3, D-711).

    Attributes:
        group_reliabilities: Each person's reliability per species group (C108).
        field_reliabilities: Each person's reliability per field other than the species (C109).
        drawing_weights: Each person's box weight and behaviour-span weight (A239).
        model_precisions: Each model's precision per category, which weighs no vote (D-938).
        role_averages: The annotators' and the experts' averages and pull (A123); empty for the
            roles' starting values, which learned nothing.
    """

    group_reliabilities: tuple["GroupReliability", ...] = ()
    field_reliabilities: tuple["FieldReliability", ...] = ()
    drawing_weights: tuple[dtos.PersonWeights, ...] = ()
    model_precisions: tuple[dtos.ModelPrecisionFigure, ...] = ()
    role_averages: tuple["RoleAverage", ...] = ()


def _latest_first[K: Hashable](
    changes: Iterable[tuple[K, dt.datetime]],
) -> Mapping[K, dt.datetime]:
    return MappingProxyType(dict(sorted(changes, key=lambda change: change[1], reverse=True)))


@dataclass(frozen=True, slots=True)
class LocalWork:
    """The unsaved work that the holder of an assignment keeps on this computer.

    None of it is a record: it never leaves this computer, and it counts as an answer only once
    she saves it (D-1050, UC-02 V11.2). She left each sequence and each field in one of two ways:
    she set it aside, or it was still open on her screen, as an interruption leaves it (UC-02 E2,
    UC-16 E3). ``LocalWorkStore.open_work`` gives the work, and the hand-back preview lists it
    (UC-05 main.1).

    Attributes:
        answers: Her partial answer on each sequence that she set aside or left open, in the order
            in which this computer kept them.
        fields: Her work on each field that she set aside or left open, in the order in which this
            computer kept it (UC-16 V5.1, E3.1, UC-48 V5.1).
        left_open: When she last changed each sequence that she left open, the latest first.
        fields_left_open: When she last changed each field that she left open, the latest first.
    """

    answers: Mapping[SequenceId, SequenceAnswer]
    fields: Mapping[FieldOfASequenceId, UnsavedWork]
    left_open: Mapping[SequenceId, dt.datetime]
    fields_left_open: Mapping[FieldOfASequenceId, dt.datetime]

    @classmethod
    def joined(cls, works: Iterable[Self]) -> Self:
        """Join the unsaved work that one person keeps in several of her assignments.

        A field of her review batch may also be escalated to her by name, and then both
        assignments hold the same work, which the join keeps once (UC-19).

        Args:
            works: Her work in each assignment.

        Returns:
            All of it. What she set aside keeps the order of the assignments, and what she left
            open comes in the order of her last changes, the latest first.
        """
        every = tuple(works)
        return cls(
            answers=MappingProxyType(dict(chain.from_iterable(w.answers.items() for w in every))),
            fields=MappingProxyType(dict(chain.from_iterable(w.fields.items() for w in every))),
            left_open=_latest_first(chain.from_iterable(w.left_open.items() for w in every)),
            fields_left_open=_latest_first(
                chain.from_iterable(w.fields_left_open.items() for w in every)
            ),
        )

    @property
    def open_sequence(self) -> SequenceId | None:
        """The sequence that she changed last among those she left open, or None without one."""
        return next(iter(self.left_open), None)

    @property
    def set_aside(self) -> tuple[SequenceId, ...]:
        """The sequences that she set aside, in the order she set them aside."""
        return tuple(sequence for sequence in self.answers if sequence not in self.left_open)

    @property
    def open_field(self) -> FieldOfASequenceId | None:
        """The field that she changed last among those she left open, or None without one."""
        return next(iter(self.fields_left_open), None)

    @property
    def set_aside_fields(self) -> tuple[FieldOfASequenceId, ...]:
        """The fields that she set aside, in the order she set them aside."""
        return tuple(field for field in self.fields if field not in self.fields_left_open)


# A lock lapses 10 minutes after the computer that holds it stops answering, and the count starts
# at the computer's last mark, not at the coordinator's last click (D-904, D-535).
LOCK_LAPSE: Final = dt.timedelta(minutes=10)
# The three classes of a batch's difficulty split the share from 0 to 1 into equal bands. The
# design names the three classes and gives no band edges (D-328, D-329), so the code takes
# thirds, which a later decision may change in this one place.
_EASY_BELOW: Final = 1 / 3
_MEDIUM_BELOW: Final = 2 / 3
# PACHA keeps 2 GB of the disk free and receives no media below that line (D-593). The decision
# gives no unit, so the code takes 2 GB as 2 x 1024^3 bytes, the unit in which operating systems
# report free space. A later decision may change the line in this one place.
ROOM_FLOOR_BYTES: Final = 2 * 1024**3
# Below 500 MB free, PACHA refuses new answers until room is freed (D-593, UC-10 E7). The unit
# follows the floor above: 500 x 1024^2 bytes.
ANSWER_FLOOR_BYTES: Final = 500 * 1024**2
# The states that close an assignment, so that its holder no longer works it and loses the work that
# she left open in it (UC-02 E4, E9, E13, UC-16 E8).
CLOSED_STATES: Final = frozenset(
    {AssignmentState.HANDED_BACK, AssignmentState.REASSIGNED, AssignmentState.CANCELLED}
)
# The states in which an assignment still has work to do: the only ones that a closing ends, whether
# a hand-back, a cancellation or a reassignment, and the only ones that a time limit can overrun
# (UC-05 E2.1, UC-07 V1, V2, D-511).
WORKING_STATES: Final = frozenset({AssignmentState.ISSUED, AssignmentState.BEING_WORKED})
# The Camtrap DP terms of the values that show a person or a vehicle. An answer that names one
# marks the media of its track not public, counted or not (D-966).
PEOPLE_TERMS: Final = frozenset({"human", "vehicle"})
# The input whose values break a rule of the answer, as the local API names it to the window.
_ANSWER_INPUT: Final = "answer"
# The input that names a merge, as the local API names it to the window: a merge that breaks a
# rule of merge_individuals, or one that undo_merge cannot undo.
MERGE_INPUT: Final = "merge"
# A caller that gives no groups adds species that join none, since only a table's import writes
# groups (D-768), so ``add_values`` takes this empty map for its default.
_NO_GROUPS: Final[Mapping[GroupKey, TaxonomicGroupId]] = MappingProxyType({})
# The input of get_adjusted_proposal whose adjustment breaks a rule of the proposal.
_ADJUSTMENT_INPUT: Final = "adjustment"
_DIFFICULTY_INPUT: Final = "difficulty"
# The input of the acceptance and of the answer-ordering commands whose values break a rule.
_ACCEPTANCE_INPUT: Final = "acceptance"
_FIELD_INPUT: Final = "field"
# The inputs whose values break a rule of the conversation: the person who writes, the message a
# coordinator erases and the reason she gives (UC-45 pre, UC-45 V7.1).
_AUTHOR_INPUT: Final = "author"
_MESSAGE_INPUT: Final = "message"
_FRAME_INPUT: Final = "frame"
# The inputs of hand_back_assignment whose values break a rule of the hand-back (UC-05 E3).
_REASON_INPUT: Final = "reason"
_NOTE_INPUT: Final = "note"
_SEQUENCES_INPUT: Final = "sequences"
_MICROSECOND: Final = dt.timedelta(microseconds=1)
_NO_ORDER: Final = FrameOrder(())
# The ready text of a flag whose annotator writes no doubt of her own (UC-02 V2.1, V4.1).
READY_DOUBT: Final = "No lo sé"
# The role that a batch of each kind needs: only the annotator role takes an annotation batch, and
# only the expert role a review batch (QA-5, D-413). An expert who takes an annotation batch holds
# the annotator role too (UC-01 actors). A new kind of batch adds one line here (C13 of D-1066).
NEEDED_ROLE: Final = MappingProxyType(
    {BatchKind.ANNOTATION: Role.ANNOTATOR, BatchKind.REVIEW: Role.EXPERT}
)
# The roles that a coordinator may name on a batch of each kind. A specialist counts as an expert
# on a review batch, and only a coordinator names her there (D-511, D-504); a specialist whose
# access ended no longer holds the role in force (UC-07 E2).
HOLDING_ROLES: Final[Mapping[BatchKind, frozenset[Role]]] = MappingProxyType(
    {
        BatchKind.ANNOTATION: frozenset({Role.ANNOTATOR}),
        BatchKind.REVIEW: frozenset({Role.EXPERT, Role.SPECIALIST}),
    }
)
# The kind of assignment that a take of each kind of batch creates; the assignment's kind is
# derived and never set by a person (D-235).
ASSIGNMENT_KIND: Final = MappingProxyType(
    {
        BatchKind.ANNOTATION: AssignmentKind.ANNOTATION,
        BatchKind.REVIEW: AssignmentKind.REVIEW,
    }
)


@dataclass(frozen=True, slots=True)
class DiskReading:
    """What the system reports of the disk that holds the local store, at one moment.

    One reading gives the three figures together, so that the free room that the screen shows and
    the room above the floor never differ.

    Attributes:
        name: The drive on Windows, such as «C:», or the mount point on macOS and Linux, such
            as «/».
        size: The total bytes of the disk.
        free: The bytes that this computer's user may still write there.
    """

    name: str
    size: int
    free: int


def room_above_floor(free_bytes: int) -> int:
    """Give the room that is free above the 2 GB floor of the local store (D-593).

    A computer below the floor has no room at all, so the room never goes below zero
    (UC-01 E5.1).

    Args:
        free_bytes: The free space of the local store, in bytes.

    Returns:
        The bytes above the floor.
    """
    return max(0, free_bytes - ROOM_FLOOR_BYTES)


def room_check(media_size: int, disk: DiskReading) -> RoomCheck:
    """Compare the size of a batch's media with the room free above the 2 GB floor (D-593).

    Example: media of 1.8 GB on a disk with 3.0 GB free leave 1.0 GB of room, 0.8 GB short.

    Args:
        media_size: The total size of the batch's media, in bytes.
        disk: What the system reports of the local store's disk.

    Returns:
        The media size, the room above the floor and the disk's name, size and free space.
    """
    return RoomCheck(
        media_size=media_size,
        free_above_floor=room_above_floor(disk.free),
        disk_name=disk.name,
        disk_size=disk.size,
        free_room=disk.free,
    )


def _names(proposal: "Proposal", text: str) -> bool:
    """Tell whether a proposal names the value or the number that an acceptance's text gives.

    A list value travels as the text of its identifier and a number as its decimal text, since one
    text field carries both (FieldAnswer.value).
    """
    if text in {str(value) for value in proposal.values}:
        return True
    try:
        return proposal.number_value is not None and proposal.number_value == float(text)
    except ValueError:
        return False


def opened_by_a_box(answer: "Answer") -> bool:
    """Tell whether an answer is the empty one that her first box on an animal opened.

    Her first box opens an answer with no value, whose value she gives later (UC-02 V7.4), and
    only that answer has no time on screen. A join counts it as no answer (D-442).

    Args:
        answer: Her answer.

    Returns:
        True for the empty answer that a box opened.
    """
    return (
        answer.time_taken is None
        and answer.answer_kind is AnswerKind.VALUE
        and not answer.values
        and answer.number_value is None
    )


@dataclass(frozen=True, slots=True)
class OpenField:
    """One field of one sequence that a batch still needs answered, and who answered it already.

    A field answered per animal may hold Final rows that wait for an expert beside rows that are not
    Final. A review batch then gives the field twice, once for each kind of row, since a specialist
    answers the second kind alone (UC-16 V9).

    Attributes:
        sequence: The sequence.
        field: The observation field.
        readers: Who may read and answer the field (D-955).
        answered_by: The people whose answer on the field stands; an answer that a coordinator
            discarded counts as no answer (D-521). A field of a review batch names only those who
            answered every animal of it that still needs an expert (UC-16 V4).
        escalated_by: The other experts with nothing left on the field, because they passed it to
            nobody, or escalated it to a person while it waits on the coordinators' list «necesita
            otro experto o un especialista»; the field is no work of theirs (UC-01 V1.2,
            UC-19 V4.2, D-941).
        shown_by: The other people who can no longer answer the field blind, because they showed
            the answers on what was left to them as coordinators. The field is left to another
            expert, so the only active expert is not among them (UC-16 E9, D-744, D-782).
        is_final: Whether the rows to answer are Final and wait for an expert to check them
            (UC-16 V14, D-731).
    """

    sequence: SequenceId
    field: ObservationFieldId
    readers: FieldReaders
    answered_by: frozenset[PersonId]
    escalated_by: frozenset[PersonId] = frozenset()
    shown_by: frozenset[PersonId] = frozenset()
    is_final: bool = False

    def takes_answer_from(self, roles: "frozenset[Role] | set[Role]") -> bool:
        """Tell whether PACHA saves an answer to the field from a person with these roles.

        The coordinators choose who answers a restricted field (D-955). A specialist never corrects
        a Final field, so only an expert checks one that waits (UC-16 V9, UC-18 E6). The act itself
        asks ``FieldOfASequence.can_be_answered_by``, which refuses her answer for the same reason.

        Args:
            roles: The roles the person holds now.

        Returns:
            True when her roles let her answer.
        """
        return may_answer(self.readers, roles) and (not self.is_final or Role.EXPERT in roles)

    def waits_for(self, person: PersonId, roles: "frozenset[Role] | set[Role]") -> bool:
        """Tell whether the field is still work for the person.

        She has not answered it, she did not pass it on, her roles may answer it, and no other
        expert has to answer it in her place because she showed its answers (UC-16 E9).

        Args:
            person: The person who would take the batch.
            roles: The roles she holds now.

        Returns:
            True when the field is work that she can still do.
        """
        return (
            person not in self.answered_by
            and person not in self.escalated_by
            and person not in self.shown_by
            and self.takes_answer_from(roles)
        )


def _arrival_to_json(arrival: ArrivalKey | None) -> dict[str, JsonValue] | None:
    # A column keeps the stamp at the precision of the notary token, in UTC, and the record that
    # breaks a tie between two equal stamps (D-1091, D-1092).
    if arrival is None:
        return None
    return {
        "stamp": arrival.stamp.astimezone(dt.UTC).isoformat(timespec="microseconds"),
        "record": str(arrival.record),
    }


COMPLETED_KEY: Final = "completed"
"""The key under which the column of covered sequences marks that the completion arrived."""


def _arrival_from_json(written: JsonValue) -> ArrivalKey | None:
    if written is None:
        return None
    if not isinstance(written, dict):
        message = f"a column holds an arrival as an object, not {written!r}"
        raise TypeError(message)
    return ArrivalKey(
        dt.datetime.fromisoformat(str(written["stamp"])),
        RecordId(uuid.UUID(str(written["record"]))),
    )


def batch_code(survey_code: str, made_at: dt.datetime, batch: BatchId) -> BatchCode:
    """Write the readable code of a batch: survey code, creation day and the end of its identifier.

    Example: survey ``S26`` and a batch made on 2 October with an identifier that ends in
    ``7f3a`` give ``S26-1002-7f3a`` (D-348, D-512).

    Args:
        survey_code: The code of the batch's survey.
        made_at: The trusted time at which the batch was made.
        batch: The batch's identifier, a UUID version 7.

    Returns:
        The code, which people read where they would otherwise read the identifier.
    """
    return BatchCode(f"{survey_code}-{made_at.astimezone(dt.UTC):%m%d}-{str(batch)[-4:]}")


def difficulty_class(share: float) -> BatchDifficulty:
    """Give the class of a difficulty that the proposal shows as a share from 0 to 1.

    Args:
        share: The difficulty of a proposed batch, from 0 for the easiest to 1 for the hardest.

    Returns:
        Easy below one third, medium below two thirds, otherwise hard.

    Raises:
        ValueError: When the share lies outside 0 to 1, which no class can hold.
    """
    if not 0.0 <= share <= 1.0:
        message = f"a batch's difficulty is a share from 0 to 1, not {share}"
        raise ValueError(message)
    if share < _EASY_BELOW:
        return BatchDifficulty.EASY
    if share < _MEDIUM_BELOW:
        return BatchDifficulty.MEDIUM
    return BatchDifficulty.HARD


def _sorted_ids(
    identifiers: "frozenset[SequenceId] | frozenset[ObservationFieldId]",
) -> list[JsonValue]:
    # A set has no order, so a record writes its identifiers sorted, and the same act always
    # gives the same line.
    return [*sorted(str(identifier) for identifier in identifiers)]


def scope_to_json(scope: PartitionScope) -> dict[str, JsonValue]:
    """Write a partition scope as JSON values, with each set of identifiers sorted.

    Args:
        scope: The scope of a lock.

    Returns:
        The scope's fields as a record body or a column keeps them.
    """
    written: dict[str, JsonValue] = json.loads(scope.model_dump_json())
    for name, value in written.items():
        if isinstance(value, list):
            written[name] = sorted(value, key=str)
    return written


def scope_from_json(written: JsonValue) -> PartitionScope:
    """Read a partition scope that ``scope_to_json`` wrote.

    Args:
        written: The scope as JSON values.

    Returns:
        The scope.
    """
    return PartitionScope.model_validate_json(json.dumps(written))


def interval_to_json(span: Interval[dt.datetime]) -> dict[str, JsonValue]:
    """Write a period of instants as JSON values, with the end null while the span stays open.

    Args:
        span: The period.

    Returns:
        The period as a record body or a column keeps it.
    """
    return {
        "start": span.start.astimezone(dt.UTC).isoformat(timespec="microseconds"),
        "end": None
        if span.end is None
        else span.end.astimezone(dt.UTC).isoformat(timespec="microseconds"),
    }


# What the partition needs to know of a sequence comes from Media and the Field register, and
# Annotation reads it through PartitionReads. These values carry it, so the rules below stay pure
# functions that a test calls without any file (D-1038, D-1057, C12 of D-1066).


@dataclass(frozen=True, slots=True)
class MediumFacts:
    """What the partition knows of one medium of a sequence.

    Attributes:
        state: Where the medium's file stands, such as available, unverified or in the recycle bin.
        is_night: Whether the medium was taken at night, or None when its time is marked «hora no
            recuperable», so that it counts as neither day nor night (D-981, D-986).
    """

    state: FileState
    is_night: bool | None


@dataclass(frozen=True, slots=True)
class SequenceFacts:  # pylint: disable=too-many-instance-attributes  # One flat record of facts.
    """What the partition knows of one sequence outside Annotation's own file.

    Attributes:
        sequence: The sequence.
        survey: The survey of its deployment's station.
        station: The station where the camera stood.
        station_code: The station's code, such as ``KUY03``, which a batch cut by station shows.
        deployment: The deployment of the camera at that station.
        camera: The camera.
        card: The label of the memory card that the sequence came from, such as ``KUY03_R1``.
        card_id: The identifier of that card.
        captured_at: When the camera fired, by the card's confirmed time.
        media: Its media, with the state and the night mark of each.
        withdrawn: Whether a coordinator withdrew the sequence from annotation (UC-14 E13).
        confidence: The model's confidence in the sequence, from 0 to 1, or None when the model has
            not run on it (D-500).
        individually_identified: Whether an animal of the sequence is identified as an individual.
        rank: Its rank in the released prioritised set that the request names, 1 for the highest;
            None for a request of any other level.
    """

    sequence: SequenceId
    survey: SurveyId
    station: StationId
    station_code: str
    deployment: DeploymentId
    camera: CameraId
    card: str
    card_id: CardId
    captured_at: dt.datetime
    media: tuple[MediumFacts, ...]
    withdrawn: bool
    confidence: float | None
    individually_identified: bool = False
    rank: int | None = None


# The confidence bands of the filter: sure from 0.80, unsure from 0.50 and very unsure below, a
# confidence of 0 included. A sequence the model has not run on has no confidence and no band but
# «without a proposal» (UC-06 main.1, D-500).
_SURE_FROM: Final = 0.80
_UNSURE_FROM: Final = 0.50
# The reasons that a proposal gives for a batch's difficulty, which the window turns into its
# Spanish texts (D-328, D-329). A coordinator who overrides the difficulty replaces them with the
# third, which also tells a later move to keep her figure.
NIGHT_MEDIA: Final = "night media"
UNCERTAIN_MODELS: Final = "uncertain models"
SET_BY_COORDINATOR: Final = "set by the coordinator"
# A reason shows once its share reaches this fraction of the batch.
_REASON_SHARE: Final = 0.5
_UNSOUND_MEDIA: Final = frozenset({FileState.UNVERIFIED, FileState.UNREADABLE})
_GONE_MEDIA: Final = frozenset({FileState.IN_THE_RECYCLE_BIN, FileState.ERASED})
# The filters that read the answers and proposals of Annotation's file. The partition judges them,
# and the listing of Consult sequences does not yet.
_FILTERS_THE_LISTING_LACKS: Final = (
    "species",
    "observation_type",
    "species_basis",
    "field_state",
)


def confidence_band(confidence: float | None) -> ConfidenceBand:
    """Give the band of the confidence filter that a sequence falls in.

    Example: the detector found two deer, and the model proposed no species for one of them, so
    the lowest probability is 0 and the sequence falls in «very unsure», not in «without a
    proposal», which holds only sequences the model has not run on (UC-06 main.1, D-500).

    Args:
        confidence: The sequence's confidence from 0 to 1, or None when the model has not run.

    Returns:
        The band.
    """
    if confidence is None:
        return ConfidenceBand.WITHOUT_PROPOSAL
    if confidence >= _SURE_FROM:
        return ConfidenceBand.SURE
    if confidence >= _UNSURE_FROM:
        return ConfidenceBand.UNSURE
    return ConfidenceBand.VERY_UNSURE


def night_class(marks: Iterable[bool | None]) -> DayOrNight | None:
    """Tell whether media taken at these marks make a day sequence or a night sequence.

    A sequence is a night sequence when more than half of its timed media are night media, so
    one night photo and one day photo make a day sequence. A medium with an unrecoverable time
    counts as neither, so a sequence of such media is neither (D-981). The partition and the
    listing of Consult sequences both read this rule, so the two give one class.

    Args:
        marks: The night mark of each medium: True at night, False by day, None when its time is
            marked «hora no recuperable».

    Returns:
        The class of the sequence, or None when none of its media has a time.
    """
    timed = [mark for mark in marks if mark is not None]
    if not timed:
        return None
    return DayOrNight.NIGHT if 2 * sum(timed) > len(timed) else DayOrNight.DAY


def day_or_night(facts: SequenceFacts) -> DayOrNight | None:
    """Tell whether a sequence was taken by day or by night.

    Args:
        facts: The sequence's facts.

    Returns:
        The class of the sequence, as ``night_class`` gives it for its media.
    """
    return night_class(medium.is_night for medium in facts.media)


def night_share(sequences: Iterable[SequenceFacts]) -> float:
    """Give the share of night media among the timed media of some sequences.

    The media marked «hora no recuperable» leave the count, so they raise neither the numerator
    nor the denominator (UC-06 main, D-981).

    Args:
        sequences: The sequences of a batch.

    Returns:
        The share from 0 to 1, or 0 when no medium has a time.
    """
    return _share_of_night(m.is_night for f in sequences for m in f.media)


def _share_of_night(night_marks: Iterable[bool | None]) -> float:
    timed = [is_night for is_night in night_marks if is_night is not None]
    return sum(timed) / len(timed) if timed else 0.0


def estimate_difficulty(sequences: list[SequenceFacts]) -> tuple[float, frozenset[str]]:
    """Estimate the difficulty of a batch from what PACHA stores, and say why.

    The estimate is the mean of two shares: the night media and the sequences whose confidence
    falls in «very unsure». The design lists two more causes, the animals per sequence and the
    disagreement between the models, that no stored fact feeds yet (D-328, D-329).

    Args:
        sequences: The sequences of the batch, at least one.

    Returns:
        The share from 0 for the easiest to 1 for the hardest, and the reasons that weigh in it.
    """
    night = night_share(sequences)
    unsure = sum(
        1 for f in sequences if confidence_band(f.confidence) is ConfidenceBand.VERY_UNSURE
    ) / len(sequences)
    reasons = {
        reason
        for reason, share in ((NIGHT_MEDIA, night), (UNCERTAIN_MODELS, unsure))
        if share >= _REASON_SHARE
    }
    return (night + unsure) / 2, frozenset(reasons)


def difficulty_of_sequence(
    night_marks: Iterable[bool | None], confidence: float | None
) -> BatchDifficulty:
    """Give the class of one sequence's difficulty, which the difficulty filter compares.

    The class is the one that a batch of this sequence alone would show, so the filter and the
    batch's figure weigh the same two shares (D-328, D-329). A sequence whose share of night media
    stays under two thirds is still easy while the model is not very unsure of it.

    Example: a day sequence that the model is very unsure of is medium, and a sequence of one
    night photo and one day photo is easy.

    Args:
        night_marks: Whether each medium was taken at night, or None for a medium with no time.
        confidence: The model's confidence in the sequence, or None when the model has not run.

    Returns:
        Easy, medium or hard.
    """
    unsure = confidence_band(confidence) is ConfidenceBand.VERY_UNSURE
    return difficulty_class((_share_of_night(night_marks) + unsure) / 2)


def refuse_unjudgeable_filters(filters: PartitionFilters | None) -> None:
    """Refuse a difficulty that names no class, before any sequence is judged.

    A difficulty is a share that names one of the three classes, so a number outside 0 to 1
    names none.

    Args:
        filters: The filters of the listing or of the request.

    Raises:
        InvalidInputError: When the difficulty is not a share from 0 to 1.
    """
    if filters is None or filters.difficulty is None:
        return
    if not 0.0 <= filters.difficulty <= 1.0:
        message = "the filter by difficulty is a share from 0 to 1"
        raise InvalidInputError(_DIFFICULTY_INPUT, message)


def refuse_filters_the_listing_lacks(filters: PartitionFilters | None) -> None:
    """Refuse a filter that the listing of Consult sequences does not judge yet.

    A filter that the listing ignored would show a coordinator sequences that her choice
    excludes, so it stops instead. The partition judges all of these filters.

    Args:
        filters: The filters of the listing.

    Raises:
        NotImplementedError: When the filters set one that the listing does not judge.
    """
    if filters is None:
        return
    for name in _FILTERS_THE_LISTING_LACKS:
        if getattr(filters, name) is not None:
            message = f"the listing does not judge the filter {name} yet"
            raise NotImplementedError(message)


@dataclass(frozen=True, slots=True)
class NamedValues:
    """The species and observation types that Final fields or proposals name in a sequence.

    Attributes:
        species: The identifiers of values of the species field, as a proposal on the
            annotation screen carries them.
        types: The kinds that values of the observation type name; «Vacía» names none.
    """

    species: frozenset[str] = frozenset()
    types: frozenset[TrackKind] = frozenset()

    def __or__(self, other: "NamedValues") -> "NamedValues":
        """Give what either of the two names."""
        return NamedValues(self.species | other.species, self.types | other.types)


def unite_by_sequence(
    named: Iterable[tuple[SequenceId, NamedValues]],
) -> dict[SequenceId, NamedValues]:
    """Unite what the rows of each sequence name, since a sequence may hold several animals.

    Args:
        named: Each row's sequence with what the row names.

    Returns:
        What all the rows of each sequence name.
    """
    united: dict[SequenceId, NamedValues] = {}
    for sequence, values in named:
        united[sequence] = united.get(sequence, NamedValues()) | values
    return united


@dataclass(frozen=True, slots=True)
class JudgedProposal:
    """One proposal of a model for one field of a sequence, as the filter by value judges it.

    Attributes:
        sequence: The sequence.
        field: The field that the model proposed for.
        track: The track of the animal, or None while no tracker ran.
        probability: How sure the model was; a proposal without a probability counts as 0.
        value: The value it proposed, or None for a category that no value stands for.
        named: What that value names.
    """

    sequence: SequenceId
    field: ObservationFieldId
    track: TrackId | None
    probability: float
    value: FieldValueId | None
    named: NamedValues


def best_of_each_track(proposals: Iterable[JudgedProposal]) -> list[JudgedProposal]:
    """Keep the best proposal of each track and every proposal that lies on no track.

    Without a tracker a model makes one proposal for each category it saw, and each may be
    another animal, so none of them hides another (UC-06 main.1, D-500).

    Args:
        proposals: The proposals of the current models.

    Returns:
        For each track and field the proposal with the highest probability, the smaller value
        among equals so that every computer keeps the same one, and every proposal with no track.
    """
    loose: list[JudgedProposal] = []
    best: dict[tuple[SequenceId, ObservationFieldId, TrackId], JudgedProposal] = {}
    for proposal in proposals:
        if proposal.track is None:
            loose.append(proposal)
            continue
        key = (proposal.sequence, proposal.field, proposal.track)
        kept = best.get(key)
        if kept is None or _surest_first(proposal) < _surest_first(kept):
            best[key] = proposal
    return [*loose, *best.values()]


def _surest_first(proposal: JudgedProposal) -> tuple[float, str]:
    return -proposal.probability, str(proposal.value)


@dataclass(frozen=True, slots=True)
class FilterEvidence:
    """What Annotation's own file and the current models say of one sequence, for the filters.

    Attributes:
        final: What its Final fields name.
        proposed: What the best proposals of the current models name.
        has_final_asked_field: Whether one of the asked fields, or of the fields they bring, is
            Final in it.
    """

    final: NamedValues
    proposed: NamedValues
    has_final_asked_field: bool


def _named_under(basis: SpeciesBasis | None, evidence: FilterEvidence) -> NamedValues:
    match basis:
        case SpeciesBasis.FINAL:
            return evidence.final
        case SpeciesBasis.PROPOSED:
            return evidence.proposed
        case None:
            # The window sends no basis, so a value from either source counts.
            return evidence.final | evidence.proposed
    assert_never(basis)


def passes_answer_filters(filters: PartitionFilters | None, evidence: FilterEvidence) -> bool:
    """Tell whether a sequence passes the filters that read answers and proposals (UC-06 main.1).

    The species and the observation type are judged by the chosen basis: «Final», «proposed»
    or either. The state of the fields is judged on the fields she asks and those they bring.

    Args:
        filters: The filters, or None for none.
        evidence: What the file and the current models say of the sequence.

    Returns:
        True when the sequence passes the species, the observation type and the state that the
        filters set.
    """
    if filters is None:
        return True
    named = _named_under(filters.species_basis, evidence)
    if filters.species is not None and filters.species not in named.species:
        return False
    if filters.observation_type is not None and filters.observation_type not in named.types:
        return False
    return filters.field_state is None or evidence.has_final_asked_field is (
        filters.field_state is FieldStateFilter.ALREADY_FINAL
    )


def passes_filters(
    facts: SequenceFacts, period: Period | None, filters: PartitionFilters | None
) -> bool:
    """Tell whether a sequence passes the period and the filters of a request.

    Args:
        facts: The sequence's facts.
        period: The period that narrows the scope, or None for the whole scope.
        filters: The filters, or None for none.

    Returns:
        True when the sequence passes every filter the request sets.
    """
    if period is not None and not period.start <= facts.captured_at.date() <= period.end:
        return False
    if filters is None:
        return True
    return (
        (filters.camera is None or facts.camera == filters.camera)
        and (filters.day_or_night is None or day_or_night(facts) is filters.day_or_night)
        and (
            filters.confidence_band is None
            or confidence_band(facts.confidence) is filters.confidence_band
        )
        and (
            filters.individually_identified is None
            or facts.individually_identified is filters.individually_identified
        )
        and (
            filters.difficulty is None
            or difficulty_of_sequence((m.is_night for m in facts.media), facts.confidence)
            is difficulty_class(filters.difficulty)
        )
    )


def left_out_reason(
    facts: SequenceFacts, *, passes: bool, held: bool, needs_answers: bool
) -> LeftOutReason | None:
    """Give the first cause that keeps a sequence, or a doubtful field on it, out of new batches.

    The causes come in the order of UC-06 E1, and each counts once, under its first cause.

    Args:
        facts: The sequence's facts.
        passes: Whether it passes the period and the filters.
        held: Whether an open batch of the request's kind holds it, so a doubtful field asks
            only about review batches (D-516).
        needs_answers: Whether a field she asked still needs answers in it, that is, is neither
            Final nor waiting for the experts.

    Returns:
        The cause, or None when the sequence enters.
    """
    cause: LeftOutReason | None = None
    if not passes:
        cause = LeftOutReason.FILTERS_LEAVE_OUT
    elif held:
        cause = LeftOutReason.HELD_BY_OPEN_BATCH
    elif any(medium.state in _UNSOUND_MEDIA for medium in facts.media):
        cause = LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE
    elif facts.media and all(medium.state in _GONE_MEDIA for medium in facts.media):
        cause = LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED
    elif facts.withdrawn:
        cause = LeftOutReason.WITHDRAWN
    elif not needs_answers:
        cause = LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS
    return cause


def count_left_out(causes: Iterable[LeftOutReason | None]) -> tuple[LeftOutGroup, ...]:
    """Count the sequences left out under each cause, in the order of the causes.

    Args:
        causes: The first cause of each sequence of the scope, None for one that enters.

    Returns:
        One group for each cause that holds a sequence, in the order of the causes; an empty
        tuple when no sequence is left out, an empty scope included. The caller adds the group
        «the scope holds none» for a scope with no sequence (UC-06 E1.1).
    """
    found = [cause for cause in causes if cause is not None]
    return tuple(
        LeftOutGroup(reason=reason, count=found.count(reason))
        for reason in LeftOutReason
        if reason in found
    )


def _shuffled(sequences: list[SequenceFacts], lock: PartitionLockId) -> list[SequenceFacts]:
    # A cut at random must give the same batches whenever the coordinator reads the proposal again,
    # so the order comes from a hash of the lock and the sequence, not from a random generator.
    def key(f: SequenceFacts) -> str:
        return hashlib.sha256(f"{lock}|{f.sequence}".encode()).hexdigest()

    return sorted(sequences, key=key)


def _groups_of(
    entering: list[SequenceFacts], request: PartitionRequest, lock: PartitionLockId
) -> list[tuple[str | None, list[SequenceFacts]]]:
    """Group the sequences that enter by card, by station or all together, each in its order."""
    if request.scope.level is ScopeLevel.PRIORITISED_SET:
        # A released set is cut in rank order, whatever the card or the station (UC-06 V3.2).
        ranked = sorted(entering, key=lambda f: (f.rank is None, f.rank or 0, str(f.sequence)))
        return [("set", ranked)]
    by_time = sorted(entering, key=lambda f: (f.captured_at, str(f.sequence)))
    if request.criterion is PartitionCriterion.AT_RANDOM:
        return [(None, _shuffled(by_time, lock))]
    grouped: dict[tuple[str, str], list[SequenceFacts]] = {}
    for f in by_time:
        label = f.card if request.criterion is PartitionCriterion.BY_CARD else f.station_code
        grouped.setdefault((label, str(f.survey)), []).append(f)
    return [(label, members) for (label, _survey), members in sorted(grouped.items())]


def propose_batches(
    request: PartitionRequest,
    entering: list[SequenceFacts],
    *,
    lock: PartitionLockId,
    asked_in: Mapping[SequenceId, frozenset[ObservationFieldId]],
) -> list[ProposedBatch]:
    """Cut the sequences that enter into batches of consecutive days.

    A card or a station larger than the batch size gives several batches in the camera's order,
    and a station cut puts the sequences of its cameras together in time order (UC-06 main.2).
    The last batch of a group keeps what is left, so 260 sequences at a size of 100 give batches of
    100, 100 and 60.

    Args:
        request: The request, whose criterion and batch size shape the cut.
        entering: The sequences that enter, each with the facts the cut reads.
        lock: The coordinator's lock, which seeds a cut at random.
        asked_in: The fields that each entering sequence still asks.

    Returns:
        The proposed batches, group by group.

    Raises:
        ValueError: When the criterion cuts no annotation batches.
    """
    if request.scope.level is not ScopeLevel.PRIORITISED_SET and request.criterion not in {
        PartitionCriterion.BY_CARD,
        PartitionCriterion.BY_STATION,
        PartitionCriterion.AT_RANDOM,
    }:
        message = (
            "an annotation partition is cut by card, by station or at random, "
            f"not {request.criterion}"
        )
        raise ValueError(message)
    proposed: list[ProposedBatch] = []
    for label, members in _groups_of(entering, request, lock):
        for start in range(0, len(members), request.batch_size):
            chunk = members[start : start + request.batch_size]
            key = f"{label or 'random'}-{start // request.batch_size + 1}"
            proposed.append(_proposed(chunk, key, label, blind=request.blind, asked_in=asked_in))
    return proposed


def _best_rank(sequences: Iterable[SequenceFacts]) -> int | None:
    # The priority of a batch cut from a released set is the best rank among its sequences, rank 1
    # being the highest. A batch that a later change makes takes the best rank among its own
    # sequences (UC-06 V3.2, V9).
    return min((f.rank for f in sequences if f.rank is not None), default=None)


def _proposed(
    chunk: list[SequenceFacts],
    key: str,
    label: str | None,
    *,
    blind: bool,
    asked_in: Mapping[SequenceId, frozenset[ObservationFieldId]],
) -> ProposedBatch:
    difficulty, reasons = estimate_difficulty(chunk)
    return ProposedBatch(
        key=key,
        kind=BatchKind.ANNOTATION,
        survey=chunk[0].survey,
        card_or_station=label,
        species_group=None,
        cameras=frozenset(f.camera for f in chunk),
        period=Period(
            start=min(f.captured_at for f in chunk).date(),
            end=max(f.captured_at for f in chunk).date(),
        ),
        sequences=tuple(f.sequence for f in chunk),
        doubtful_fields=(),
        fields=frozenset().union(*(asked_in[f.sequence] for f in chunk)),
        # A blind batch hides the proposals, and a batch of sequences that no model ran on has none
        # to show (UC-06 V7).
        carries_proposals=not blind and any(f.confidence is not None for f in chunk),
        night_share=night_share(chunk),
        difficulty=difficulty,
        difficulty_reasons=reasons,
        blind=blind,
        priority=_best_rank(chunk),
    )


_REVIEW_CRITERIA: Final = frozenset(
    {PartitionCriterion.BY_SPECIES_GROUP, PartitionCriterion.BY_SURVEY}
)


def refuse_annotation_choices(request: PartitionRequest) -> None:
    """Refuse the choices of a request that only an annotation partition takes (UC-06 V5).

    A review batch holds doubtful fields, so no filter or narrowing of the sequences and no blind
    batch applies to it, and only a species group or a survey cuts the queue (D-343, D-507). PACHA
    stops instead of dropping such a choice in silence, since the coordinator would read the batches
    as narrowed.

    Args:
        request: A review partition's request.

    Raises:
        InvalidInputError: When the request sets a filter or blindness, narrows the scope to
            some sequences, or names another criterion.
    """
    filters = request.filters
    if filters is not None and any(value is not None for value in filters.model_dump().values()):
        location, problem = "filters", "a review partition takes no filter of the sequences"
    elif request.narrowed_to is not None:
        location, problem = "narrowed_to", "a review partition is not narrowed to sequences"
    elif request.blind:
        location, problem = "blind", "a review batch is never blind"
    elif request.criterion not in _REVIEW_CRITERIA:
        location, problem = "criterion", "a review partition is cut by species group or survey"
    else:
        return
    raise InvalidInputError(location, problem)


@dataclass(frozen=True, slots=True)
class EnteringDoubt:
    """One doubtful field that enters a review batch: an observation field of a sequence (C103).

    Attributes:
        sequence: The sequence.
        field: The observation field.
        reason: The reason that entered the queue last among those the coordinator asked for.
        since: When the doubtful field first entered the queue.
        group: The name of the species group that holds every species named on it, or None.
        kept_to_coordinators: Whether only coordinators may answer the field (D-1021).
    """

    sequence: SequenceId
    field: ObservationFieldId
    reason: ReviewReason
    since: dt.datetime
    group: str | None
    kept_to_coordinators: bool


class _ReviewPart(NamedTuple):
    """The doubtful fields that may share a review batch, in the order that the proposal lists them.

    The named groups come first, then the fields with no group, then each field kept to
    coordinators, which shares a batch with no other field (D-1021). An empty text sorts first.
    """

    kept_field: str
    ungrouped: bool
    group: str
    survey: str


def _cut_in_order(doubts: list[EnteringDoubt], size: int) -> Iterator[list[EnteringDoubt]]:
    # The sequence that has waited longest comes first. Its doubts stay together, so a batch
    # closes when the next sequence would pass the size, and only a sequence with more doubts
    # than the size is parted (UC-06 V5, D-343).
    together: defaultdict[SequenceId, list[EnteringDoubt]] = defaultdict(list)
    for doubt in sorted(doubts, key=lambda d: (d.since, str(d.field))):
        together[doubt.sequence].append(doubt)
    batch: list[EnteringDoubt] = []
    for sequence in sorted(together, key=lambda s: (together[s][0].since, str(s))):
        if batch and len(batch) + len(together[sequence]) > size:
            yield batch
            batch = []
        batch += together[sequence]
        while len(batch) > size:
            yield batch[:size]
            batch = batch[size:]
    if batch:
        yield batch


def _review_batch(
    doubts: list[EnteringDoubt],
    key: str,
    group: str | None,
    facts: Mapping[SequenceId, SequenceFacts],
) -> ProposedBatch:
    asked_in: defaultdict[SequenceId, set[ObservationFieldId]] = defaultdict(set)
    for doubt in doubts:
        asked_in[doubt.sequence].add(doubt.field)
    figures = _proposed(
        [facts[sequence] for sequence in asked_in],
        key,
        None,
        blind=False,
        asked_in={sequence: frozenset(fields) for sequence, fields in asked_in.items()},
    )
    views = tuple(
        DoubtfulFieldView(sequence=d.sequence, field=d.field, reason=d.reason) for d in doubts
    )
    # An expert answers blind to any model, so the batch carries no proposal (UC-16 main.2). The
    # wait orders the experts' work, so no rank of a prioritised set gives a priority (UC-06 V5).
    return figures.model_copy(
        update={
            "kind": BatchKind.REVIEW,
            "species_group": group,
            "doubtful_fields": views,
            "carries_proposals": False,
            "priority": None,
        }
    )


def propose_review_batches(
    request: PartitionRequest,
    entering: Collection[EnteringDoubt],
    facts: Mapping[SequenceId, SequenceFacts],
) -> list[ProposedBatch]:
    """Cut the doubtful fields that enter into review batches (UC-06 V5, D-343).

    Each batch keeps to one survey, to one species group when the request cuts by group, and
    holds a field kept to coordinators with no other field (D-1021). At a size of 30, 45 doubtful
    fields of one group give batches of 30 and 15, the longest wait first.

    Args:
        request: A review partition's request, whose criterion and size shape the cut.
        entering: The doubtful fields that enter.
        facts: The facts of every sequence that they stand on.

    Returns:
        The batches by group name, then those with no group, then those of each field kept to
        coordinators.
    """
    by_group = request.criterion is PartitionCriterion.BY_SPECIES_GROUP
    parts: defaultdict[_ReviewPart, list[EnteringDoubt]] = defaultdict(list)
    for doubt in entering:
        group = doubt.group if by_group else None
        part = _ReviewPart(
            kept_field=str(doubt.field) if doubt.kept_to_coordinators else "",
            ungrouped=group is None,
            group=group or "",
            survey=str(facts[doubt.sequence].survey),
        )
        parts[part].append(doubt)
    cuts = [
        (part, chunk)
        for part in sorted(parts)
        for chunk in _cut_in_order(parts[part], request.batch_size)
    ]
    return [
        _review_batch(chunk, f"doubts-{number}", None if part.ungrouped else part.group, facts)
        for number, (part, chunk) in enumerate(cuts, start=1)
    ]


def _holding(
    batch: ProposedBatch,
    doubts: tuple[DoubtfulFieldView, ...],
    givers: Collection[ProposedBatch],
) -> ProposedBatch:
    """Give a reshaped review batch its doubts, their fields and the group that its givers share.

    Each doubt follows its sequence, so no adjustment loses or repeats one. The batch shows a
    group only while every batch that gave it doubts shows that group (UC-06 V1.1). An annotation
    batch holds no doubt and stays as it is.

    Args:
        batch: The reshaped batch.
        doubts: The doubts of its sequences.
        givers: The batches that the doubts came from.

    Returns:
        The batch with its doubts.
    """
    if batch.kind is not BatchKind.REVIEW:
        return batch
    return batch.model_copy(
        update={
            "doubtful_fields": doubts,
            "fields": frozenset(doubt.field for doubt in doubts),
            "species_group": shared_group(giver.species_group for giver in givers),
            "carries_proposals": False,
            "priority": None,
        }
    )


def _regroup(
    base: ProposedBatch, sequences: list[SequenceId], facts: Mapping[SequenceId, SequenceFacts]
) -> ProposedBatch:
    """Rebuild the figures of a batch whose sequences changed, keeping a difficulty she set."""
    chosen = [facts[sequence] for sequence in sequences]
    kept = base.difficulty_reasons == frozenset({SET_BY_COORDINATOR})
    difficulty, reasons = estimate_difficulty(chosen)
    return base.model_copy(
        update={
            "sequences": tuple(sequences),
            "cameras": frozenset(f.camera for f in chosen),
            "period": Period(
                start=min(f.captured_at for f in chosen).date(),
                end=max(f.captured_at for f in chosen).date(),
            ),
            "night_share": night_share(chosen),
            "priority": _best_rank(chosen),
            "carries_proposals": not base.blind and any(f.confidence is not None for f in chosen),
            "difficulty": base.difficulty if kept else difficulty,
            "difficulty_reasons": base.difficulty_reasons if kept else reasons,
        }
    )


def _refuse_unequal_work(batches: list[ProposedBatch]) -> None:
    """Refuse a merge or a move between batches that ask other fields or differ in blindness."""
    first = batches[0]
    if any(b.fields != first.fields or b.blind != first.blind for b in batches[1:]):
        # Two batches merge, and sequences move between them, only when they ask the same fields
        # and are both blind or both not; a mix would hand an annotator work that she cannot
        # answer in one sitting (UC-06 V1.1, D-513).
        message = (
            "batches merge, and sequences move between them, only when they ask the same fields "
            "and are both blind or both not"
        )
        raise InvalidInputError(_ADJUSTMENT_INPUT, message)


def _in_time_order(
    sequences: Iterable[SequenceId], facts: Mapping[SequenceId, SequenceFacts]
) -> list[SequenceId]:
    # Each sequence is listed once. Two review batches may share a sequence, because its doubtful
    # fields may name two species groups, and a merge or a move joins those batches (UC-06 V1.1).
    return sorted(set(sequences), key=lambda s: (facts[s].captured_at, str(s)))


def _days_cross(first: ProposedBatch, second: ProposedBatch) -> bool:
    # Two batches cut in the camera's order may share the day where the first ends and the second
    # starts, which is no crossing; they cross when one reaches into the other's days.
    return first.period.start < second.period.end and second.period.start < first.period.end


def _merged(
    batches: list[ProposedBatch], facts: Mapping[SequenceId, SequenceFacts]
) -> ProposedBatch:
    _refuse_unequal_work(batches)
    sequences = _in_time_order((s for b in batches for s in b.sequences), facts)
    merged = _regroup(batches[0], sequences, facts)
    labels = {b.card_or_station for b in batches}
    merged = merged.model_copy(
        update={"card_or_station": batches[0].card_or_station if len(labels) == 1 else None}
    )
    return _holding(merged, tuple(d for b in batches for d in b.doubtful_fields), batches)


def _moved(
    source: ProposedBatch,
    target: ProposedBatch,
    sequences: tuple[SequenceId, ...],
    facts: Mapping[SequenceId, SequenceFacts],
) -> tuple[ProposedBatch, ProposedBatch]:
    _refuse_unequal_work([source, target])
    named = set(sequences)
    if not named or not named <= set(source.sequences):
        message = "a move names sequences of the batch they leave, at least one"
        raise InvalidInputError(_ADJUSTMENT_INPUT, message)
    if named == set(source.sequences):
        message = "a move never leaves a batch empty"
        raise InvalidInputError(_ADJUSTMENT_INPUT, message)
    left = [s for s in source.sequences if s not in named]
    arrived = _in_time_order([*target.sequences, *sequences], facts)
    stayed = tuple(d for d in source.doubtful_fields if d.sequence not in named)
    moved = tuple(d for d in source.doubtful_fields if d.sequence in named)
    return (
        _holding(_regroup(source, left, facts), stayed, [source]),
        _holding(
            _regroup(target, arrived, facts),
            (*target.doubtful_fields, *moved),
            [target, source],
        ),
    )


def adjust_proposal(
    proposal: PartitionProposal,
    adjustment: ProposalAdjustment,
    facts: Mapping[SequenceId, SequenceFacts],
) -> PartitionProposal:
    """Apply one adjustment of the coordinator to a proposal and give the changed proposal.

    A move that makes the days of two annotation batches cross changes nothing until the
    coordinator confirms it, since the result has no field for a warning: the window reads the
    crossing in the batches' periods, asks her, and sends the move again confirmed (UC-06 V1.1).
    Each doubtful field of a review batch follows its sequence.

    Args:
        proposal: The proposal she is adjusting.
        adjustment: What she asks: a merge, a move, a split or a difficulty of her own.
        facts: The facts of every sequence in the proposal.

    Returns:
        The proposal after the adjustment; the same proposal for a move that awaits her warning.
        A split names its offcut after its source, «b0-split», then «b0-split-2» when a batch
        already bears that key, so every key of the proposal stays unique.

    Raises:
        InvalidInputError: When a named batch or sequence is not in the proposal (P3 of
            get_adjusted_proposal), a merge or a move joins batches that differ (P4), a move
            would empty a batch, a split names no proper part, or a difficulty lies outside 0
            to 1. The screen offers only what the proposal holds and what P4 allows, so the
            local API answers each with 422 at the adjustment, and no message holds a value.
    """
    by_key = {p.key: p for p in proposal.batches}
    if not adjustment.batches or any(key not in by_key for key in adjustment.batches):
        message = "the adjustment names no batch, or a batch that the proposal lacks"
        raise InvalidInputError(_ADJUSTMENT_INPUT, message)
    named = [by_key[key] for key in dict.fromkeys(adjustment.batches)]
    replaced: dict[str, list[ProposedBatch]] = {}
    match adjustment.kind:
        case AdjustmentKind.MERGE if len(named) >= 2:  # noqa: PLR2004  # A merge joins two batches or more.
            replaced = {named[0].key: [_merged(named, facts)], **{b.key: [] for b in named[1:]}}
        case AdjustmentKind.MOVE if len(named) == 2:  # noqa: PLR2004  # A move names its source and target.
            source, target = _moved(named[0], named[1], adjustment.sequences, facts)
            # Only batches cut in the camera's order cross days; a review batch is cut by wait.
            crossing = (
                source.kind is BatchKind.ANNOTATION
                and _days_cross(source, target)
                and not _days_cross(named[0], named[1])
            )
            if crossing and not adjustment.warning_confirmed:
                return proposal
            replaced = {source.key: [source], target.key: [target]}
        case AdjustmentKind.SPLIT if len(named) == 1:
            replaced = {named[0].key: _split(named[0], adjustment.sequences, facts, set(by_key))}
        case AdjustmentKind.OVERRIDE_DIFFICULTY if len(named) == 1:
            difficulty = adjustment.difficulty
            if difficulty is None or not 0.0 <= difficulty <= 1.0:
                message = "a difficulty of her own is a share from 0 to 1"
                raise InvalidInputError(_ADJUSTMENT_INPUT, message)
            replaced = {
                named[0].key: [
                    named[0].model_copy(
                        update={
                            "difficulty": difficulty,
                            "difficulty_reasons": frozenset({SET_BY_COORDINATOR}),
                        }
                    )
                ]
            }
        case _:
            message = "a merge takes two batches or more, a move two, a split or a difficulty one"
            raise InvalidInputError(_ADJUSTMENT_INPUT, message)
    batches = tuple(new for p in proposal.batches for new in replaced.get(p.key, [p]))
    return proposal.model_copy(update={"batches": batches})


def _unused_key(wanted: str, taken: Collection[str]) -> str:
    # The adjustments name batches by key, and a later one replaces every batch that bears the
    # key, so no two batches of a proposal may share one (UC-06 V1.1). The first free number after
    # the wanted key keeps the keys short and in order.
    key, number = wanted, 1
    while key in taken:
        number += 1
        key = f"{wanted}-{number}"
    return key


def _split(
    source: ProposedBatch,
    sequences: tuple[SequenceId, ...],
    facts: Mapping[SequenceId, SequenceFacts],
    taken: Collection[str],
) -> list[ProposedBatch]:
    named = set(sequences)
    if not named or not named < set(source.sequences):
        message = "a split names a part of the batch, never all of it and never none"
        raise InvalidInputError(_ADJUSTMENT_INPUT, message)
    apart = [s for s in source.sequences if s in named]
    rest = [s for s in source.sequences if s not in named]
    key = _unused_key(f"{source.key}-split", taken)
    offcut = _regroup(source.model_copy(update={"key": key}), apart, facts)
    stayed = tuple(d for d in source.doubtful_fields if d.sequence not in named)
    moved = tuple(d for d in source.doubtful_fields if d.sequence in named)
    return [
        _holding(_regroup(source, rest, facts), stayed, [source]),
        _holding(offcut, moved, [source]),
    ]


@dataclass(frozen=True, slots=True)
class Freed:
    """What freeing the unanswered sequences of a batch makes.

    Attributes:
        freeing: The freeing, which ends the memberships of the sequences nobody answered.
        cancelled: Whether the freeing left the batch no sequence, which cancels the batch.
        closings: The cancellation of each assignment that was Issued or Being worked, which only a
            freeing that cancels the batch makes.
    """

    freeing: "Freeing"
    cancelled: bool
    closings: "tuple[Cancellation, ...]" = ()


@dataclass(frozen=True, slots=True)
class BatchCancellation:
    """What a batch's cancellation makes: one closing for each open assignment, and a discard.

    Attributes:
        closings: The cancellation of each assignment that was Issued or Being worked.
        discard: The discard of the batch's answers, or None when the coordinator keeps them.
    """

    closings: "tuple[Cancellation, ...]"
    discard: "Discard | None"


@dataclass(frozen=True, slots=True)
class AssignmentCancellation:
    """What a coordinator's cancellation of one assignment makes: its closing and a discard.

    Attributes:
        closing: The cancellation that closes the assignment.
        discard: The discard of the answers she names, or None when she keeps every answer.
    """

    closing: "Cancellation"
    discard: "Discard | None"


@dataclass(frozen=True, slots=True)
class AssignmentReassignment:
    """What a coordinator's replacement of a person makes: a closing, a new assignment, a discard.

    Attributes:
        closing: The reassignment that closes the replaced person's assignment.
        assignment: The new assignment, issued to the person named, which the closing names as its
            replacement.
        discard: The discard of the answers she names, or None when she keeps every answer.
    """

    closing: "Reassignment"
    assignment: "BatchAssignment"
    discard: "Discard | None"


@dataclass(frozen=True, slots=True)
class BatchPeople:
    """The people who fill the places of a batch, parted by whether they still work it.

    A holder will answer the fields she has not answered yet, and a person who finished will
    answer no more, so a field that stays open counts on the holders alone (UC-07 V8, D-901). A
    person counts once, whatever number of assignments she had on the batch.

    Attributes:
        holders: The people with an assignment that is Issued or Being worked.
        finished: The other people, whose assignment is Complete.
    """

    holders: frozenset[PersonId] = frozenset()
    finished: frozenset[PersonId] = frozenset()

    def __post_init__(self) -> None:
        """Refuse a person in both groups, whom ``len`` would count twice.

        Raises:
            ValueError: When a holder is also among the people who finished.
        """
        if not self.holders.isdisjoint(self.finished):
            message = "a person who holds the batch again no longer counts as finished"
            raise ValueError(message)

    @classmethod
    def of(cls, assignments: Iterable[tuple[PersonId, bool]]) -> Self:
        """Part the people of a batch by their assignments that fill a place.

        Args:
            assignments: The person of each assignment that is Issued, Being worked or Complete,
                and whether she finished it.

        Returns:
            The people; one who finished an assignment and holds another is a holder.
        """
        kept = tuple(assignments)
        holders = frozenset(person for person, finished in kept if not finished)
        return cls(holders, frozenset(person for person, _ in kept) - holders)

    def with_holder(self, person: PersonId) -> "BatchPeople":
        """Give the people once a person takes the batch or is named on it.

        Args:
            person: The person, who may have finished an earlier assignment on the batch.

        Returns:
            The people, with her among the holders.
        """
        return BatchPeople(self.holders | {person}, self.finished - {person})

    def __len__(self) -> int:
        """Count the places that the people fill."""
        return len(self.holders) + len(self.finished)


# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method and attribute.
class Batch:
    """A set of sequences or doubtful fields, prepared for distribution.

    An annotation batch holds whole sequences, and a review batch holds doubtful fields.

    The kinds of Batch are AnnotationBatch and ReviewBatch. Every batch is one of these kinds.
    """

    code: BatchCode
    cancel_reason: str | None
    deleted_at: dt.datetime | None
    difficulty_override: BatchDifficulty | None
    computed_difficulty: BatchDifficulty
    completed_at: dt.datetime | None
    state: BatchState
    on_offer: bool
    coordinators_only: bool
    survey: SurveyId | None
    id: BatchId
    kind: BatchKind
    held_sequences: frozenset[SequenceId]
    open_fields: tuple["OpenField", ...]
    assignments: set[AssignmentId]
    holders: set[PersonId]
    people: BatchPeople
    people_allowed: int | None

    def __init__(  # pylint: disable=too-many-arguments  # A batch has these parts.
        self,
        identifier: BatchId,
        code: BatchCode,
        survey: SurveyId | None,
        difficulty: BatchDifficulty,
        *,
        kind: BatchKind,
    ) -> None:
        """Start an open batch that is on offer and has no answer, cancellation or deletion.

        The batch's state, offer and difficulty class follow from what the module stores, and a
        new batch starts as the use case's postcondition says: open and on offer (UC-06, D-503).
        The batch starts with no sequence, no open field and no assignment; the service that reads
        a stored batch fills them from its rows (UC-01 main.3).

        Args:
            identifier: The batch's identifier, the identifier of its first record.
            code: The batch's readable code.
            survey: The survey of the batch, or None when its sequences share no single survey.
            difficulty: The class of the estimate that the proposal showed.
            kind: Whether the batch holds whole sequences or doubtful fields.
        """
        self.kind = kind
        self.held_sequences = frozenset()
        self.open_fields = ()
        self.assignments = set()
        # The holders hold the batch now, Issued or Being worked; the people also count those
        # whose assignment is Complete, since each fills a place of the batch's limit (D-518,
        # D-901). The limit is None while no adapter gives it, and then refuses nobody.
        self.holders = set()
        self.people = BatchPeople()
        self.people_allowed = None
        self.id = identifier
        self.code = code
        self.cancel_reason = None
        self.deleted_at = None
        self.difficulty_override = None
        self.computed_difficulty = difficulty
        self.completed_at = None
        self.state = BatchState.OPEN
        self.on_offer = True
        self.coordinators_only = False
        self.survey = survey

    def needed_role(self) -> Role:
        """Give the role that a person needs to take a batch of this kind (QA-5, D-413).

        Returns:
            The annotator role for an annotation batch, the expert role for a review batch.
        """
        return NEEDED_ROLE[self.kind]

    def holding_roles(self) -> frozenset[Role]:
        """Give the roles of the people whom a coordinator may name on a batch of this kind.

        Returns:
            The annotator role for an annotation batch; the expert and specialist roles for a
            review batch, since a specialist counts as an expert there (D-504, D-511).
        """
        return HOLDING_ROLES[self.kind]

    def assignment_kind(self) -> AssignmentKind:
        """Give the kind of the assignments of this batch; the kind is derived, never set (D-235).

        Returns:
            The annotation kind for an annotation batch, the review kind for a review batch.
        """
        return ASSIGNMENT_KIND[self.kind]

    def can_be_taken_by(self, holder: PersonId, roles: set[Role]) -> bool:
        """Tell whether the batch is on offer and holds work that the person can still do.

        The work is a field that she has not answered and that her roles may answer. The field has
        no Final value or, in a review batch, has one and still waits for an expert (UC-16 V14,
        D-731). A field whose answers she showed as a coordinator is work of hers only while she is
        the only active expert (UC-16 E9). A batch held off the offer, or one that is no longer
        open, has no work for anyone (UC-01 E2, D-955, D-521).

        Steps that call it: take_batch 5.

        Args:
            holder: The person who would take the batch.
            roles: The roles she holds now.

        Returns:
            True when she can take it.
        """
        if not self.on_offer or self.state is not BatchState.OPEN:
            return False
        return any(field.waits_for(holder, roles) for field in self.open_fields)

    def is_offered_to(self, person: PersonId, roles: set[Role]) -> bool:
        """Tell whether the offer shows the batch to the person (UC-01 main.2, V1.2).

        She holds the role that the batch's kind needs (QA-5, D-413), and the batch holds work
        that she can still do. A batch of its own of a field kept to the coordinators shows only
        to a coordinator (UC-06, D-1021).

        Args:
            person: The person who asks for batches.
            roles: The roles she holds now.

        Returns:
            True when the offer lists the batch for her.
        """
        if self.needed_role() not in roles:
            return False
        if self.coordinators_only and Role.COORDINATOR not in roles:
            return False
        return self.can_be_taken_by(person, roles)

    def take(
        self, holder: PersonId, *, identifier: AssignmentId, issued_at: dt.datetime
    ) -> "BatchAssignment":
        """Make the assignment that the person issues to herself when she takes the batch.

        The assignment covers the sequences the batch holds now, and the person is both its holder
        and the one who issued it (UC-01 main.3). The batch reads no clock: the service gives the
        trusted time, since a domain class never asks the computer for it (D-371).

        Steps that call it: take_batch 7.

        Args:
            holder: The person who takes the batch.
            identifier: The identifier of the assignment's record.
            issued_at: The trusted time of the take.

        Returns:
            The new assignment, Issued.
        """
        return BatchAssignment.create(
            holder,
            holder,
            issued_at,
            batch=self.id,
            identifier=identifier,
            kind=self.assignment_kind(),
            covered_sequences=self.held_sequences,
        )

    def add_assignment(self, new_assignment: "BatchAssignment") -> None:
        """Link an assignment to the batch that it assigns.

        A new assignment is Issued, so its person holds the batch from now on and fills one of
        its places, even before she opens it (D-518, D-901).

        Steps that call it: take_batch 7.3, assign_batch 10.3 and reassign_assignment 8.2.2.

        Args:
            new_assignment: The assignment, which names this batch.

        Raises:
            ValueError: When the assignment names another batch, which would break the link A7.
        """
        if new_assignment.batch != self.id:
            message = (
                f"assignment {new_assignment.id} is of batch {new_assignment.batch}, not {self.id}"
            )
            raise ValueError(message)
        self.assignments.add(new_assignment.id)
        self.holders.add(new_assignment.holder)
        self.people = self.people.with_holder(new_assignment.holder)

    def delete(self, deleted_at: dt.datetime, *, answered: bool) -> "Batch":
        """Delete the batch, which frees its sequences, when nobody holds it and it has no answer.

        An assignment that is Issued or Being worked holds its batch, even before its person
        opens it, and nobody holds a batch handed back without answers (D-518). Nothing is
        destroyed in place: the batch keeps the date it was deleted (D-226, D-228). The batch
        reads no clock, because a domain class never asks the computer for the time (D-371).

        Steps that call it: change_batch 11 and delete_batch 3.

        Args:
            deleted_at: The trusted time of the deletion.
            answered: Whether an answer was given in the batch, which the service reads.

        Returns:
            The batch, deleted.

        Raises:
            ValueError: When the batch is not open, someone holds it, or it has answers.
        """
        if self.state is not BatchState.OPEN:
            message = f"batch {self.id} is {self.state}, and only an open batch is deleted"
            raise ValueError(message)
        if self.holders or answered:
            message = f"batch {self.id} is held or has answers, so it cannot be deleted (D-518)"
            raise ValueError(message)
        return self.mark_deleted(deleted_at)

    def mark_deleted(self, deleted_at: dt.datetime) -> "Batch":
        """Keep the date of the deletion; the state Deleted follows from it (D-235).

        Steps that call it: change_batch 11.2 and delete_batch 3.2.

        Args:
            deleted_at: The trusted time of the deletion.

        Returns:
            The batch.
        """
        self.deleted_at = deleted_at
        self.state = BatchState.DELETED
        self.on_offer = False
        return self

    def may_be_held_by(self, reading: PersonReading) -> bool:
        """Tell whether a coordinator may name this person on the batch.

        She must be active, hold in force a role that the batch's kind takes, and be allowed to
        see every field that the batch still asks (UC-07 E2, D-955). A field that asks nobody on
        any sequence hides nothing from her, so its readers no longer matter.

        Steps that call it: assign_batch 4.

        Args:
            reading: The person's status and roles, read through the people view.

        Returns:
            True when nothing of UC-07 E2 refuses her.
        """
        if reading.status is not PersonStatus.ACTIVE:
            return False
        if HOLDING_ROLES[self.kind].isdisjoint(reading.roles_in_force):
            return False
        return not self.fields_hidden_from(reading.roles_in_force)

    def fields_hidden_from(
        self, roles: "frozenset[Role] | set[Role]"
    ) -> frozenset[ObservationFieldId]:
        """Give the fields that the batch still asks and that a person with these roles may not see.

        UC-07 E2 names each such field, so the coordinator can partition it for the roles that may
        see it (D-360, D-955).

        Args:
            roles: The roles the person holds now.

        Returns:
            The fields, empty when she may see every one.
        """
        return frozenset(
            field.field for field in self.open_fields if not may_answer(field.readers, roles)
        )

    def is_held_by(self, person: PersonId) -> bool:
        """Tell whether the person holds the batch now, by an assignment Issued or Being worked.

        Steps that call it: assign_batch 5.

        Args:
            person: The person named.

        Returns:
            True when she already holds it (UC-07 E3).
        """
        return person in self.holders

    def is_withdrawn(self) -> bool:
        """Tell whether a coordinator cancelled or deleted the batch; a split or a merge deletes it.

        Steps that call it: assign_batch 7.

        Returns:
            True when the batch is Cancelled or Deleted (UC-07 E5, UC-06 V2, V6, D-517).
        """
        return self.state in {BatchState.CANCELLED, BatchState.DELETED}

    def has_nothing_left_for(self, person: PersonId, roles: "frozenset[Role] | set[Role]") -> bool:
        """Tell whether the batch asks no field that the person named could still answer.

        Each field is out of her reach for one of three reasons:

        - She has a counted answer on it. A discarded answer counts as no answer, so a person whose
          answers were discarded still has those fields to answer (UC-07 E6, D-547, D-967).
        - She showed its answers as a coordinator, and another expert is active (UC-16 E9).
        - PACHA would refuse her answer, as it refuses a specialist's on a Final field that waits
          for an expert (UC-16 V9).

        A batch with no field left has nothing for anyone.

        Steps that call it: assign_batch 8.

        Args:
            person: The person named.
            roles: The roles she holds now.

        Returns:
            True when nothing is left for her.
        """
        return all(
            person in field.answered_by
            or person in field.shown_by
            or not field.takes_answer_from(roles)
            for field in self.open_fields
        )

    def would_exceed_people(self, person: PersonId) -> bool:
        """Tell whether naming the person gives the batch more people than its limit.

        The limit is as many people as the batch's neediest answer needs when everyone agrees,
        and the people already named on the batch count, the ones named earlier in the same act
        included (UC-07 E7, D-541, D-545). No limit known refuses nobody. The arrival of her
        assignment compares the same two numbers, so the command refuses whom it would drop
        (D-370).

        Steps that call it: assign_batch 9.

        Args:
            person: The person named.

        Returns:
            True when she would be one person too many.
        """
        # A person who finished the batch and comes back needs a free place as anybody does, since
        # the count adds her earlier place to the limit as well (UC-07 V5.2).
        del person
        return self.people_allowed is not None and len(self.people) >= self.people_allowed

    def assign(  # pylint: disable=too-many-arguments  # The act needs these parts.
        self,
        person: PersonId,
        coordinator: PersonId,
        time_limit: dt.timedelta | None,
        *,
        identifier: AssignmentId,
        issued_at: dt.datetime,
    ) -> "BatchAssignment":
        """Make the assignment that a coordinator issues to the person she names.

        The assignment covers the sequences the batch holds now, names the person as its holder
        and the coordinator as its issuer (UC-07 main.3). The service gives the trusted time,
        since a domain class never reads the clock (D-371).

        Steps that call it: assign_batch 10.

        Args:
            person: The person named.
            coordinator: The coordinator who names her.
            time_limit: A specialist's time limit, or None.
            identifier: The identifier of the assignment's record.
            issued_at: The trusted time of the act.

        Returns:
            The new assignment, Issued.
        """
        return BatchAssignment.create(
            person,
            coordinator,
            issued_at,
            time_limit=time_limit,
            batch=self.id,
            identifier=identifier,
            kind=self.assignment_kind(),
            covered_sequences=self.held_sequences,
        )

    def issue(
        self,
        new_holder: PersonId,
        coordinator: PersonId,
        issued_at: dt.datetime,
        *,
        identifier: AssignmentId,
    ) -> "BatchAssignment":
        """Issue the assignment that replaces the one of a person whom the coordinator replaces.

        The new assignment is made as ``assign`` makes it, and the batch holds it at once (A7). It
        carries no time limit, since the contract of reassign_assignment gives none.

        Steps that call it: reassign_assignment 8.2.

        Args:
            new_holder: The person who takes over.
            coordinator: The coordinator who replaces her predecessor.
            issued_at: The trusted time of the act.
            identifier: The identifier of the new assignment's record.

        Returns:
            The new assignment, Issued.
        """
        new_assignment = self.assign(
            new_holder, coordinator, None, identifier=identifier, issued_at=issued_at
        )
        self.add_assignment(new_assignment)
        return new_assignment

    def cancel(  # pylint: disable=too-many-arguments  # The batch reads no clock and no rows, so the service passes what it needs.
        self,
        reason: str,
        answers: AnswerDisposition,
        *,
        cancelled_at: dt.datetime,
        open_assignments: Collection["BatchAssignment"],
        answers_given: Collection[ObservationId],
    ) -> "BatchCancellation":
        """Cancel the batch, close its open assignments and discard its answers if asked.

        The batch asks each assignment that is Issued or Being worked to close itself as
        cancelled, since an assignment holds its closing (A7, A201). The coordinator keeps or
        discards the answers given in the batch, and PACHA keeps using the answers that stay
        (UC-06 V6.1).

        Steps that call it: cancel_batch 3.

        Args:
            reason: The coordinator's reason, which every closing and the discard carry.
            answers: Whether the answers given in the batch stay or are discarded.
            cancelled_at: The trusted time of the act.
            open_assignments: The assignments of the batch that are Issued or Being worked.
            answers_given: The answers given in the batch, which a discard names.

        Returns:
            The closings and, when the coordinator discards, the discard.

        Raises:
            ValueError: When the batch is not open, or an assignment is not open.
        """
        if self.state is not BatchState.OPEN:
            message = f"batch {self.id} is {self.state}, and only an open batch is cancelled"
            raise ValueError(message)
        self.mark_cancelled(reason)
        closings = tuple(a.close_as_cancelled(reason, cancelled_at) for a in open_assignments)
        discard = None
        if answers is AnswerDisposition.DISCARD:
            discard = self.discard_answers(reason, discarded_at=cancelled_at, answers=answers_given)
        return BatchCancellation(closings, discard)

    def mark_cancelled(self, reason: str) -> "Batch":
        """Keep the reason of the cancellation; the state Cancelled follows from it (D-235).

        Steps that call it: cancel_batch 3.1 and free_unanswered_sequences 3.3.

        Args:
            reason: The coordinator's reason.

        Returns:
            The batch.
        """
        self.cancel_reason = reason
        self.state = BatchState.CANCELLED
        self.on_offer = False
        return self

    def discard_answers(
        self, reason: str, *, discarded_at: dt.datetime, answers: Collection[ObservationId]
    ) -> "Discard":
        """Make the discard of the answers given in the batch, with the coordinator's reason.

        The batch holds the answers it collected, so it makes the discard (s13.4.1). An answer
        stays in the history, marked not counted, and any coordinator may count it later
        (UC-06 V10.2; CE-7, D-900).

        Steps that call it: discard_batch_answers 3 and cancel_batch 3.4.

        Args:
            reason: The coordinator's reason.
            discarded_at: The trusted time of the act.
            answers: Every answer given in the batch.

        Returns:
            The discard.
        """
        return Discard.create(answers, discarded_at, reason, batch=self.id)

    def get_code(self) -> BatchCode:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_open_assignment 3.1, get_assignment 3.1, list_open_assignments 3.1
        and list_issued_assignments 3.1.
        """
        raise NotImplementedError

    def count_sequences(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_open_assignment 3.2, get_assignment 3.2 and list_open_assignments
        3.2.
        """
        raise NotImplementedError

    def count_sequences_left(self, holder: PersonId) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_open_assignment 3.3, get_assignment 3.3, count_sequences_left 3,
        get_assignment_notice 3, list_open_assignments 3.3 and list_offered_batches 3.1.
        """
        raise NotImplementedError

    def count_answers(self, annotator: PersonId) -> AnswerCounts:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answer_counts 3.
        """
        raise NotImplementedError

    def summarise_to_distribute(self) -> BatchToDistribute:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_batches_to_distribute 3 and get_batch_to_distribute 3.
        """
        raise NotImplementedError

    def summarise_need(self) -> BatchNeed:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_batch_needs 3.
        """
        raise NotImplementedError

    def summarise_exclusion(self) -> ExcludedBatch:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_excluded_batches 3.
        """
        raise NotImplementedError

    def progress(self) -> BatchProgress:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_batch_progress 3.
        """
        raise NotImplementedError

    def best_rank(self) -> int | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_what_to_start 3.
        """
        raise NotImplementedError

    def history(self) -> BatchHistory:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_batch_histories 3.
        """
        raise NotImplementedError

    def is_moved_out(self, sequence: SequenceId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: place_box 4.1, delete_boxes 4.1, fill_stretch 4.1, give_stretch 4.1 and
        join_tracks 4.1.
        """
        raise NotImplementedError

    def get_blind(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_guide_parts 3.1.
        """
        raise NotImplementedError


_UNIX_EPOCH: Final = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
"""The instant from which a UUID version 7 counts its milliseconds."""

_UUID_TIME_SHIFT: Final = 80
"""The bits after the 48 bits of milliseconds that start a UUID version 7 (RFC 9562)."""


class Observation:
    """One classification of one observation field of a sequence.

    The classification covers one track when the field is answered per animal, and is a person's
    answer or a model's proposal. Camtrap DP's observation differs: the export writes the values of
    a field of a sequence as Camtrap DP observations (D-1054).

    The kinds of Observation are Answer and Proposal. Every observation is one of these kinds.
    """

    classification_method: ClassificationMethod
    classification_timestamp: dt.datetime
    arrived_at: dt.datetime | None
    number_value: float | None
    sequence: SequenceId


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes,too-many-public-methods  # The record of an answer holds each attribute, and the design gives each method.
class Answer(Observation):
    """A kind of observation that a person made.

    The person records one observation field of a sequence as a value, not visible or unknown, with
    a comment if she wishes.

    A kind of Observation, which it can replace everywhere (C11 of D-1066).

    The answer is its own record, so an instance never changes (D-265). The attributes that the
    consensus rule and the arrival check derive, such as ``flagged``, ``counted`` and ``state``,
    live in the module's rows and never in the record (D-235).

    Attributes:
        id: The answer's identifier, which is its record's identifier (D-580).
        sequence: The sequence it answers.
        field_of_a_sequence: The field of the sequence it answers, for its track (A80).
        field: The observation field of that field of the sequence (A82).
        track: The track it answers, or None for a field of the whole sequence. The class
            diagram's query trackId() is this attribute, which step 3 of
            get_track_answered_with_individual reads.
        classified_by: The person who answered (A11).
        assignment: The assignment it came through, or None for an expert's correction of a Final
            field, which comes through none (A85, I-19).
        classification_timestamp: The trusted time of the answer (D-371).
        answer_kind: A value, not visible, or unknown, which an annotator's flag gives.
        values: The values she chose of a list field (A86); empty for any other answer.
        number_value: The number of a number field, or None.
        comment: Her comment on the whole answer, or None (UC-02 V20).
        time_taken: How long the sequence was on her screen (UC-02 main.3), or None for the empty
            answer that a box opens, whose value she gives later.
        accepted_from: The models whose proposals she accepted as her values (UC-02 V5).
        holds_people: Whether a value shows a person or a vehicle (D-966).
        accepted_proposals: The proposals she accepted as her values (A90), none for an answer she
            chose herself.
        time_estimated: Whether the time of the answer is an estimate, as an answer written
            offline is (UC-02 E12.2).
        superseded_by: The later answer of hers on the field that replaces this one, which the
            record of its supersession names (UC-02 E12.1), or None.
        reply_opened_at: When she opened the reply to the doubt that this answer flags, or None
            while she has not (UC-45 V3.2); her answers on the sequence close from then on.
        named_individual: The individual that an expert's answer on the individual field names,
            a catalogue individual or the one she proposes (A87); None for any other answer and
            for the answer «not identifiable».
        picked_views: The views of the animal that she picked as showing its marks best (A230).
        view_flanks: The flank that she marked on views of the animal, one for each medium (D-1114).
        marked_camera_setup: Whether she marked the sequence as the setup of its camera when she
            saved this answer (UC-02 V8.2, D-421), or None for an answer that says nothing of it,
            such as an accepted proposal. Her newest answer that says it holds.
    """

    record_type: ClassVar[str] = "Answer"

    # The class diagram lists the derived attributes beside the stored ones. The data class keeps
    # what the record stores, and the read model keeps the rest.
    id: ObservationId
    sequence: SequenceId
    field_of_a_sequence: FieldOfASequenceId
    field: ObservationFieldId
    track: TrackId | None
    classified_by: PersonId
    assignment: AssignmentId | None
    classification_timestamp: dt.datetime
    answer_kind: AnswerKind
    values: frozenset[FieldValueId]
    number_value: float | None
    comment: str | None
    time_taken: dt.timedelta | None
    accepted_from: frozenset[ModelId]
    holds_people: bool
    accepted_proposals: frozenset[ObservationId] = frozenset()
    time_estimated: bool = False
    superseded_by: ObservationId | None = None
    reply_opened_at: dt.datetime | None = None
    named_individual: IndividualId | None = None
    picked_views: frozenset[MediaId] = frozenset()
    view_flanks: frozenset[ViewFlank] = frozenset()
    marked_camera_setup: bool | None = None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An answer to one field keeps each of these parts.
        cls,
        field_of_a_sequence: "FieldOfASequence",
        classified_by: PersonId,
        assignment: AssignmentId | None,
        classification_timestamp: dt.datetime,
        *,
        field_answers: tuple[FieldAnswer, ...],
        comment: str | None,
        time_taken: dt.timedelta | None,
    ) -> Self:
        """Create a person's answer to one field of a sequence from what she gave for it.

        A field that takes several values, such as the behaviour, receives one field answer for
        each value, and the answer names them all (UC-02 main.3, D-688).

        Steps that call it: record_sequence_answers 8.2 and record_answer 8.2;
        record_individual_answer, place_box and give_stretch reach it through their own tasks.
        accept_proposals writes its answers through ``accepting``.

        Args:
            field_of_a_sequence: The field of the sequence that she answers, for its track.
            classified_by: The annotator.
            assignment: The assignment the answer comes through.
            classification_timestamp: The trusted time of the answer (D-371).
            field_answers: What she gave for the field: one value, not visible or a flag, or
                several values where the field allows them.
            comment: Her comment on the whole answer, or None.
            time_taken: How long the sequence was on her screen, or None for an expert's answer,
                whose contract keeps no time.

        Returns:
            The answer.

        Raises:
            InvalidInputError: When the field answers mix kinds, give several values to a field
                that takes one, give no number to a number field, or write a doubt without a
                flag. The screen offers no such answer, so the caller broke P4.
            UnknownIdentifierError: When a value is none of the field's values, which breaks P4.
        """
        kinds = {given.kind for given in field_answers}
        if len(kinds) != 1 or (len(field_answers) > 1 and kinds != {AnswerKind.VALUE}):
            message = f"the answers to field {field_of_a_sequence.field} mix kinds or repeat"
            raise InvalidInputError(_ANSWER_INPUT, message)
        (kind,) = kinds
        if len(field_answers) > 1 and not field_of_a_sequence.several_values:
            message = f"field {field_of_a_sequence.field} takes one value"
            raise InvalidInputError(_ANSWER_INPUT, message)
        doubted = any(given.doubt is not None for given in field_answers)
        if doubted and kind is not AnswerKind.UNKNOWN:
            # A doubt belongs to a flag only: «not visible» is an answer, not a flag (UC-02 V4.1).
            message = f"a doubt on field {field_of_a_sequence.field} comes without a flag"
            raise InvalidInputError(_ANSWER_INPUT, message)
        values: frozenset[FieldValueId] = frozenset()
        number = None
        if kind is AnswerKind.VALUE:
            values, number = field_of_a_sequence.read_values(field_answers)
        return cls(
            id=ObservationId(new_record_id(classification_timestamp)),
            sequence=field_of_a_sequence.sequence,
            field_of_a_sequence=field_of_a_sequence.id,
            field=field_of_a_sequence.field,
            track=field_of_a_sequence.track,
            classified_by=classified_by,
            assignment=assignment,
            classification_timestamp=classification_timestamp,
            answer_kind=kind,
            values=values,
            number_value=number,
            comment=comment,
            time_taken=time_taken,
            accepted_from=frozenset(
                given.model
                for given in field_answers
                if given.origin is AnswerOrigin.ACCEPTED_PROPOSAL and given.model is not None
            ),
            holds_people=not values.isdisjoint(field_of_a_sequence.people_values),
        )

    @classmethod
    def accepting(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An accepted answer keeps each of these parts.
        cls,
        field_of_a_sequence: "FieldOfASequence",
        classified_by: PersonId,
        assignment: AssignmentId,
        classification_timestamp: dt.datetime,
        *,
        proposals: "frozenset[Proposal]",
        own_values: frozenset[FieldValueId] = frozenset(),
        own_models: frozenset[ModelId] = frozenset(),
    ) -> Self:
        """Create her answer to one field of a sequence from the proposals she accepts.

        An accepted value is her own answer, and the answer names each proposal that she took and
        its model (UC-02 V5.4, D-783, D-977). Where the field takes several values and she already
        chose some herself, the answer keeps them beside the accepted ones, since the accepted
        behaviour joins the behaviours she marked (D-688).

        Steps that call it: accept_proposals 5.2.

        Args:
            field_of_a_sequence: The field of the sequence that the proposals were made on.
            classified_by: The annotator.
            assignment: The assignment the answer comes through (I-19).
            classification_timestamp: The trusted time of the answer (D-371).
            proposals: The proposals she accepts, at least one.
            own_values: The values she chose herself on this field, which a field of several
                values keeps.
            own_models: The models that her earlier answer on this field names for the values it
                keeps, which the new answer names too, since it holds those values still.

        Returns:
            The answer, with no time on screen, since she accepts it without studying the sequence.

        Raises:
            InvalidInputError: When no proposal is given, a proposal belongs to another field, or
                the proposals of a field of one value name two values or two numbers. The rule
                that takes proposals never offers such a set, so the caller broke P3.
        """
        if not proposals or any(p.field_of_a_sequence != field_of_a_sequence.id for p in proposals):
            message = (
                f"the proposals to accept are none, or belong to another field than"
                f" {field_of_a_sequence.field}"
            )
            raise InvalidInputError(_ACCEPTANCE_INPUT, message)
        named = frozenset(value for p in proposals for value in p.values)
        numbers = {p.number_value for p in proposals if p.number_value is not None}
        if len(numbers) > 1 or (len(named) > 1 and not field_of_a_sequence.several_values):
            message = (
                f"the proposals on field {field_of_a_sequence.field} name several values of one"
            )
            raise InvalidInputError(_ACCEPTANCE_INPUT, message)
        values = named | (own_values if field_of_a_sequence.several_values else frozenset())
        return cls(
            id=ObservationId(new_record_id(classification_timestamp)),
            sequence=field_of_a_sequence.sequence,
            field_of_a_sequence=field_of_a_sequence.id,
            field=field_of_a_sequence.field,
            track=field_of_a_sequence.track,
            classified_by=classified_by,
            assignment=assignment,
            classification_timestamp=classification_timestamp,
            answer_kind=AnswerKind.VALUE,
            values=values,
            number_value=next(iter(numbers), None),
            comment=None,
            time_taken=None,
            accepted_from=frozenset(p.proposed_by for p in proposals)
            | (own_models if field_of_a_sequence.several_values else frozenset()),
            holds_people=not values.isdisjoint(field_of_a_sequence.people_values),
            accepted_proposals=frozenset(p.id for p in proposals),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the answer as the body of its record.

        Returns:
            The answer's stored attributes and links as JSON values.
        """
        body: dict[str, JsonValue] = {
            "sequence": str(self.sequence),
            "field_of_a_sequence": str(self.field_of_a_sequence),
            "field": str(self.field),
            "track": None if self.track is None else str(self.track),
            "classified_by": str(self.classified_by),
            "assignment": None if self.assignment is None else str(self.assignment),
            "classification_timestamp": _instant(self.classification_timestamp),
            "answer_kind": self.answer_kind.value,
            "values": _id_list(self.values),
            "number_value": self.number_value,
            "comment": self.comment,
            "time_taken": None if self.time_taken is None else self.time_taken // _MICROSECOND,
            "accepted_from": _id_list(self.accepted_from),
            "accepted_proposals": _id_list(self.accepted_proposals),
            "time_estimated": self.time_estimated,
        }
        # The three keys of an individual answer appear only when it has them, so the body of every
        # other answer stays as the records written before them keep it (D-1093).
        if self.named_individual is not None:
            body["named_individual"] = str(self.named_individual)
        if self.picked_views:
            body["picked_views"] = _id_list(self.picked_views)
        if self.view_flanks:
            # A set has no order of its own, so the media's identifiers fix one, and one answer
            # always gives one body.
            body["view_flanks"] = [
                {"medium": medium, "flank": flank}
                for medium, flank in sorted(
                    (str(mark.medium), mark.flank.value) for mark in self.view_flanks
                )
            ]
        # Only an answer that she saved for a sequence says whether the camera was being set up, so
        # the other records, such as an accepted proposal, keep the body they had (D-421, D-1093).
        if self.marked_camera_setup is not None:
            body["marked_camera_setup"] = self.marked_camera_setup
        return body

    def version_body(self) -> dict[str, JsonValue]:
        """Write a later version of the answer as the body of the record that supersedes its first.

        The version holds the whole answer, as a change of an assignment holds the whole assignment,
        so the history reads it without the record it replaces (D-265, D-580). It names the later
        answer that replaces this one when the version records a supersession.

        Returns:
            The answer's stored attributes and links, the later answer if one replaces it, and the
            moment she opened the reply if she did; an answer she did not open names no moment.
        """
        body = {
            **self.body(),
            "superseded_by": None if self.superseded_by is None else str(self.superseded_by),
        }
        if self.reply_opened_at is not None:
            # Only the version that records the opening carries the key, so every other version
            # keeps the body it had (D-265).
            body["reply_opened_at"] = _instant(self.reply_opened_at)
        return body

    def of_camera_setup(self, *, marked: bool) -> Self:
        """Give the answer with what she said of the sequence: the setup of its camera, or not.

        Args:
            marked: Whether she marked the sequence as a camera setup (UC-02 V8.2).

        Returns:
            The same answer, whose record carries the mark.
        """
        return replace(self, marked_camera_setup=marked)

    def mark_behaviour(self, value: FieldValueId, span: Interval[dt.datetime]) -> "BehaviourSpan":
        """Mark a stretch of the answer's track with one behaviour that the answer names.

        Steps that call it: record_sequence_answers 10.

        Args:
            value: The behaviour.
            span: The stretch, from its first to its last instant.

        Returns:
            The behaviour span.

        Raises:
            InvalidInputError: When the answer does not name the behaviour, which breaks P4: a
                span belongs to the answer that names its behaviour (UC-02 V13.1).
        """
        if value not in self.values:
            message = f"a span marks behaviour {value}, which the track's answer does not name"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return BehaviourSpan.create(self, value, span)

    def mark_not_public(self, medium: MediaId) -> "NotPublicMark":
        """Mark one medium of the answer's track not public, since the answer shows a person.

        Steps that call it: record_sequence_answers 12 and record_answer 12.

        Args:
            medium: A medium that shows the person or the vehicle.

        Returns:
            The mark.
        """
        return NotPublicMark.create(medium, self)

    def mark_time_estimated(self) -> "Answer":
        """Mark the time of the answer as estimated, since she wrote it offline (UC-02 E12.2).

        The answer is its own record, so the mark is a new version of the answer that supersedes
        the first record, and the first record keeps its false mark in the history (D-265).

        Steps that call it: mark_time_estimated 3.

        Returns:
            The answer with its time marked as estimated.
        """
        return replace(self, time_estimated=True)

    def supersede(self, later: "Answer") -> "Answer":
        """Name the later answer of hers on the field that replaces this one (UC-02 E12.1).

        Superseded is a state that the consensus rule derives from her newer answer on the
        field (D-241), so the version carries no state: it names the later answer, which the
        history keeps with this one (D-235, D-265).

        Steps that call it: supersede_earlier_answer 4.

        Args:
            later: Her answer on the same field that was written after this one.

        Returns:
            The answer, naming the later one.

        Raises:
            InvalidInputError: When the two are one answer, or when the other was written first,
                which breaks P4 of supersede_earlier_answer.
        """
        if later.id == self.id or later.classification_timestamp < self.classification_timestamp:
            message = f"answer {later.id} was not written after answer {self.id}"
            raise InvalidInputError(_FIELD_INPUT, message)
        return replace(self, superseded_by=later.id)

    def draw_box(  # pylint: disable=too-many-arguments  # The class diagram fixes its parameters, and the record needs the time.
        self,
        medium: MediaId,
        box: Box,
        kind: BoxKind,
        *,
        instant: dt.timedelta | None = None,
        made_at: dt.datetime,
    ) -> "BoundingBox":
        """Draw a box of this answer's track on one frame.

        Steps that call it: record_answer 10, place_box 11.3, place_box 12.3 and place_box 13.1.

        Args:
            medium: The medium of the frame.
            box: The rectangle.
            kind: How the box was made.
            instant: How far into a clip the frame lies, or None for a photo.
            made_at: The trusted time of the act.

        Returns:
            The box.
        """
        return BoundingBox.create(self, medium, box, kind, instant=instant, made_at=made_at)

    def open_reply(self, opened_at: dt.datetime) -> "Answer":
        """Record that she opened the reply to the doubt this answer flags.

        The answer is its own record, so the opening is a new version that supersedes the first
        record and holds the whole answer (D-265, D-580). The first opening stands: an answer
        whose reply she already opened comes back as it is, since a second opening would only move
        the moment from which her answers are closed (D-717).

        Steps that call it: open_reply 3.

        Args:
            opened_at: The trusted time of the opening (D-371).

        Returns:
            The answer with its opening recorded.
        """
        if self.reply_opened_at is not None:
            return self
        return self.mark_reply_opened(opened_at)

    def mark_reply_opened(self, opened_at: dt.datetime) -> "Answer":
        """Mark the answer with the moment she opened the reply to its doubt.

        Steps that call it: open_reply 3.2.

        Args:
            opened_at: The trusted time of the opening (D-371).

        Returns:
            The answer, carrying the moment.
        """
        return replace(self, reply_opened_at=opened_at)

    def view(self) -> AnswerView:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_answered_field 3.3, get_field_outcome 3.1 and list_answers_on_field
        3.1.
        """
        raise NotImplementedError

    def is_locked(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_answer_lock 3.1.
        """
        raise NotImplementedError

    def person_or_vehicle_view(self) -> PersonOrVehicleAnswer | None:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answer_holding_person_or_vehicle 4.
        """
        raise NotImplementedError

    def comparison(self) -> AnswerComparison:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_person_answers 3.
        """
        raise NotImplementedError

    def blank(self) -> "Answer":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restrict_observation_field 8.1.1.
        """
        raise NotImplementedError

    def destroy(self) -> "RemovalRecord":
        """Destroys this object.

        Steps that call it: delete_boxes 7.1.1.
        """
        raise NotImplementedError

    def to_field_answer(self) -> FieldAnswer:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_tracks 3.3.1.
        """
        raise NotImplementedError

    def get_value(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_agreement_figures 4.1 and get_field_disagreements 4.1.
        """
        raise NotImplementedError

    def line(self) -> AnswerLine:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_sequence_view 5.1.
        """
        raise NotImplementedError


class Assignment:
    """A piece of work given to one person.

    The work is a batch, or the fields of a sequence that an expert escalates to another expert or a
    specialist.

    The kinds of Assignment are BatchAssignment and Escalation. Every assignment is one of these
    kinds.
    """

    id: AssignmentId
    issued_at: dt.datetime
    opened_at: dt.datetime | None
    time_limit: dt.timedelta | None
    kind: AssignmentKind
    last_answer_at: dt.datetime | None
    completed_at: dt.datetime | None
    state: AssignmentState
    holder: PersonId
    assigned_by: PersonId

    def is_open(self) -> bool:
        """Tell whether the holder may still work the assignment.

        An assignment closes when it is handed back, reassigned or cancelled (UC-02 E4, E9, E13).

        Steps that call it: record_sequence_answers 3, set_aside_sequence 3 and hand_back_assignment
        3.

        Returns:
            True while no closing ended the assignment.
        """
        return self.state not in CLOSED_STATES

    def open(self, opened_at: dt.datetime) -> "Assignment":
        """Record that the holder works the assignment for the first time.

        The method takes the trusted time, since a domain class never reads the clock.

        Steps that call it: record_sequence_answers 16, set_aside_sequence 4, record_answer 14 and
        set_aside_field 4.

        Args:
            opened_at: The trusted time of her first work on it (D-371).

        Returns:
            The assignment, opened and Being worked.
        """
        return self.mark_opened(opened_at)

    def mark_opened(self, opened_at: dt.datetime) -> "Assignment":
        """Set when the holder first worked the assignment, which makes it Being worked.

        Steps that call it: record_sequence_answers 16.2, set_aside_sequence 4.2, record_answer 14.2
        and set_aside_field 4.2.

        Args:
            opened_at: The trusted time of her first work on it.

        Returns:
            The assignment itself.
        """
        self.opened_at = opened_at
        if self.state is AssignmentState.ISSUED:
            self.state = AssignmentState.BEING_WORKED
        return self

    def hand_back_overdue(self, now: dt.datetime) -> "HandBack":
        """Make the hand-back that PACHA writes when her time limit has passed (UC-05 V4.1).

        Steps that call it: hand_back_overdue_assignments 3.

        Args:
            now: The trusted time that the caller read (P1 of hand_back_overdue_assignments).

        Returns:
            The hand-back, with the reason that her time ran out and no note.
        """
        return HandBack.create(self.id, now, HandBackReason.HER_TIME_RAN_OUT)

    def is_overdue(self, now: dt.datetime) -> bool:
        """Tell whether the assignment is still working and its time limit has passed.

        Only a specialist's assignment has a time limit; it counts from the issue (D-511). The
        limit passes strictly after its last instant: an assignment issued on 1 March at 10:00
        with 14 days is still hers on 15 March at 10:00 and overdue one second later.

        Args:
            now: The trusted time (D-371).

        Returns:
            True when the assignment is Issued or Being worked and its limit lies before now.
        """
        working = self.state in WORKING_STATES
        return working and self.time_limit is not None and self.issued_at + self.time_limit < now

    def refuse_unless_open(self) -> None:
        """Refuse an act of a coordinator on an assignment that no longer works.

        An assignment that is closed or Complete has nothing left to close or to replace (P4 of
        cancel_assignment, P5 of reassign_assignment). ``BatchAssignment.cancel`` and each
        ``reassign`` call it, and reassign_assignment calls it before its checks, so that the
        cause of a refusal is the closed assignment, not the person named.

        Raises:
            ValueError: When the assignment is not Issued or Being worked.
        """
        if self.state not in WORKING_STATES:
            message = (
                f"assignment {self.id} is {self.state.value}, and only an open one is closed or"
                " replaced"
            )
            raise ValueError(message)

    def close_as_cancelled(self, reason: str, closed_at: dt.datetime) -> "Cancellation":
        """Close the assignment as cancelled, which an assignment does once and only while open.

        The assignment holds its closing (A201), so it makes the cancellation. A cancelled
        batch's assignment keeps the answers its person gave, whether PACHA keeps them or not
        (UC-06 V6.2).

        Steps that call it: cancel_batch 3.3 and, through ``cancel``, cancel_assignment 3.2.

        Args:
            reason: The coordinator's reason.
            closed_at: The trusted time of the act.

        Returns:
            The cancellation.

        Raises:
            ValueError: When the assignment is neither Issued nor Being worked.
        """
        if self.state not in WORKING_STATES:
            message = f"assignment {self.id} is {self.state}, and only an open one is cancelled"
            raise ValueError(message)
        return Cancellation.create(self.id, closed_at, reason)

    def next_doubtful_field(
        self, member: PersonId, *, local_media_only: bool
    ) -> "FieldOfASequence | None":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_next_doubtful_field 3.
        """
        raise NotImplementedError

    def next_blank(self, member: PersonId) -> "FieldOfASequence | None":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_next_blank 3.
        """
        raise NotImplementedError

    def adjacent_field(
        self, field_of_a_sequence: FieldOfASequenceId, direction: Direction
    ) -> "FieldOfASequence":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_adjacent_doubtful_field 3.
        """
        raise NotImplementedError

    def review_summary(self) -> ReviewAssignmentSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_review_assignments 3.
        """
        raise NotImplementedError

    def row(self, notice_days: int) -> AssignmentRow:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_assignments 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class BoundingBox:  # pylint: disable=too-many-instance-attributes  # The record keeps each link.
    """An axis-aligned rectangle that locates one animal, person or vehicle on one medium.

    The coordinates are relative to the medium's width and height. It belongs to the observation,
    answer or proposal, with which its author drew or fixed it on a field answered per animal.

    Each version of a box is its own record, so an instance never changes (D-265). A move to
    another animal writes a new version that supersedes the one it replaces and keeps the answer
    and track it left, so a move that does not count can put the box back (D-370).

    Attributes:
        id: The version's identifier, which is its record's identifier (D-580).
        box: The rectangle.
        kind: Whether a person placed it, the detector proposed it or the filling model added it.
        score: The detector's score, or None for a box that a person placed (I-13).
        instant: How far into a clip its frame lies, or None for a photo.
        medium: The medium of its frame (A14).
        observation: The answer it belongs to (A13).
        track: The track it belongs to (A59).
        sequence: The sequence of the track.
        author: The person who made the answer, whose boxes the commands of UC-02 change.
        assignment: The assignment of the answer, which judges the box's record at its arrival.
        supersedes: The version that a move replaced, or None for a new box.
        moved_from: The answer and track that a move took it from, or None for a new box.
    """

    record_type: ClassVar[str] = "BoundingBox"

    id: BoundingBoxId
    box: Box
    kind: BoxKind
    score: float | None
    instant: dt.timedelta | None
    medium: MediaId
    observation: ObservationId
    track: TrackId
    sequence: SequenceId
    author: PersonId
    assignment: AssignmentId | None
    supersedes: BoundingBoxId | None = None
    moved_from: tuple[ObservationId, TrackId] | None = None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes its parameters, and the record needs the time.
        cls,
        observation: "Answer",
        medium: MediaId,
        box: Box,
        kind: BoxKind,
        *,
        instant: dt.timedelta | None = None,
        made_at: dt.datetime,
    ) -> Self:
        """Create a box on one frame, for the answer and the track of that answer.

        Steps that call it: record_answer 10.1, place_box 11.3.1, place_box 12.3.1 and place_box
        13.1.1.

        Args:
            observation: The answer that the box belongs to; its track receives the box.
            medium: The medium of the frame.
            box: The rectangle.
            kind: How the box was made.
            instant: How far into a clip the frame lies, or None for a photo.
            made_at: The trusted time of the act, which starts the record's identifier (D-580).

        Returns:
            The box.

        Raises:
            InvalidInputError: When the answer covers no track, since only a field answered per
                animal takes boxes.
        """
        if observation.track is None:
            message = f"answer {observation.id} covers the whole sequence, which takes no box"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return cls(
            id=BoundingBoxId(new_record_id(made_at)),
            box=box,
            kind=kind,
            score=None,
            instant=instant,
            medium=medium,
            observation=observation.id,
            track=observation.track,
            sequence=observation.sequence,
            author=observation.classified_by,
            assignment=observation.assignment,
        )

    @property
    def frame(self) -> FrameRef:
        """The frame that the box lies on."""
        return FrameRef(medium=self.medium, instant=self.instant)

    def body(self) -> dict[str, JsonValue]:
        """Write the box as the body of its record.

        The body names the assignment of the box's answer. Every record of one act shares one
        time, so the records of a new animal sort at random inside their file, and the box's
        record may arrive before the answer that it belongs to (D-1091). The assignment's row
        judges the box in either order, because her take is an earlier act and arrives first
        (D-370).

        Returns:
            The box's attributes and links as JSON values; an instant is in microseconds.
        """
        moved: JsonValue = None
        if self.moved_from is not None:
            moved = {"observation": str(self.moved_from[0]), "track": str(self.moved_from[1])}
        return {
            "sequence": str(self.sequence),
            "track": str(self.track),
            "observation": str(self.observation),
            "author": str(self.author),
            "assignment": None if self.assignment is None else str(self.assignment),
            "medium": str(self.medium),
            "box": [self.box.bbox_x, self.box.bbox_y, self.box.bbox_width, self.box.bbox_height],
            "kind": self.kind.value,
            "score": self.score,
            "instant": None if self.instant is None else self.instant // _MICROSECOND,
            "moved_from": moved,
        }

    def destroy(self) -> "RemovalRecord":
        """End the box: its removal names the box's record (D-228).

        Steps that call it: delete_boxes 6.1 and fill_stretch 6.1.

        Returns:
            The removal.
        """
        return RemovalRecord(RecordId(self.id), removes=self.record_type)

    def move_to(self, observation: "Answer", *, made_at: dt.datetime) -> "BoundingBox":
        """Give the box to another answer and its track; the box keeps its place and its kind.

        Steps that call it: give_stretch 14.1 and join_tracks 10.1 (UC-02 V7.4).

        Args:
            observation: The answer of the animal that receives the box.
            made_at: The trusted time of the act.

        Returns:
            The new version of the box, which supersedes this one.

        Raises:
            InvalidInputError: When the answer covers no track.
        """
        if observation.track is None:
            message = f"answer {observation.id} covers the whole sequence, which takes no box"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return replace(
            self,
            id=BoundingBoxId(new_record_id(made_at)),
            observation=observation.id,
            track=observation.track,
            author=observation.classified_by,
            assignment=observation.assignment,
            supersedes=self.id,
            moved_from=(self.observation, self.track),
        )

    def view(self) -> BoxView:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_tracks 3.2 and get_animal_preview 3.1.
        """
        raise NotImplementedError

    def get_medium(self) -> MediaId:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: count_media_showing_people 5.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class Track:  # pylint: disable=too-many-instance-attributes  # The commands read each part.
    """One animal, person or vehicle in a sequence.

    The track holds its boxes across the photos and the frames of the clip. A command of UC-02
    changes only the boxes, answers and spans of the annotator who acts, so the track keeps
    each with its author.

    Attributes:
        id: The track's identifier, which is its record's identifier (D-580).
        number: Its number in the sequence, from 1, as the screen lists «Animal 1».
        kind: Animal, person or vehicle, which the «Tipo de observación» answers derive (D-288).
        origin: Whether the detector found it or a person drew it.
        sequence: The sequence.
        order: The camera's order of the sequence's media, which orders the track's frames.
        boxes: Its boxes.
        answers: The current answers on its fields, each with its author.
        spans: The behaviour spans of those answers, each with its answer (A88).
    """

    record_type: ClassVar[str] = "Track"

    id: TrackId
    number: int
    kind: TrackKind
    origin: TrackOrigin
    sequence: SequenceId
    order: FrameOrder = _NO_ORDER
    boxes: tuple[BoundingBox, ...] = ()
    answers: Mapping[ObservationId, PersonId] = dataclasses.field(
        default_factory=lambda: MappingProxyType({})
    )
    spans: Mapping[RecordId, ObservationId] = dataclasses.field(
        default_factory=lambda: MappingProxyType({})
    )

    def remove(self, *, through: AssignmentId) -> "RemovalRecord":
        """End a track that she drew and that holds no box (UC-02 V7.4, D-440).

        The removal names her assignment, whose row judges the removal at its arrival, as a box
        record names it (D-370). The track's row stays with its number, so no later track of
        the sequence takes that number (I-11).

        Steps that call it: clear_proposals 4, give_stretch and join_tracks.

        Args:
            through: Her assignment, open when she acts.

        Returns:
            The removal.
        """
        return RemovalRecord(RecordId(self.id), removes=self.record_type, assignment=through)

    @classmethod
    def create(
        cls, sequence: SequenceId, number: int, origin: TrackOrigin, *, made_at: dt.datetime
    ) -> Self:
        """Create the track of a new animal, which counts as an animal until she labels it.

        A drawn track has no answer yet, and UC-02 main.3 has her label a person or a vehicle
        where the track is not an animal, so the derived kind starts as animal (D-288).

        Steps that call it: place_box 9 and give_stretch 10.

        Args:
            sequence: The sequence.
            number: The number that the track takes, the count of tracks with it (§12.6.7).
            origin: Who made the track.
            made_at: The trusted time of the act.

        Returns:
            The track.
        """
        return cls(
            id=TrackId(new_record_id(made_at)),
            number=number,
            kind=TrackKind.ANIMAL,
            origin=origin,
            sequence=sequence,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the track as the body of its record.

        Returns:
            The track's sequence, number and origin as JSON values.
        """
        return {"sequence": str(self.sequence), "number": self.number, "origin": self.origin.value}

    def add_field(self, sequence: SequenceId, rules: "AnswerRules") -> "FieldOfASequence":
        """Create the field of the sequence that covers this track for one observation field.

        Steps that call it: place_box 10 and give_stretch 11, both with «Tipo de observación».
        join_tracks and record_sequence_answers call it for any field that the track lacks.

        Args:
            sequence: The sequence.
            rules: The observation field, with what it lets an answer hold.

        Returns:
            The field of the sequence.
        """
        return FieldOfASequence.create(self, sequence, rules)

    def boxes_of(self, annotator: PersonId) -> tuple[BoundingBox, ...]:
        """Give the boxes of the annotator's current answers on this track.

        Args:
            annotator: The annotator.

        Returns:
            Her boxes, which the commands of UC-02 V7 and V14 change.
        """
        return tuple(box for box in self.boxes if box.author == annotator)

    def frames_held_by(
        self, annotator: PersonId, given: Iterable[BoundingBox]
    ) -> tuple[FrameRef, ...]:
        """Give the frames of the given boxes on which this animal already holds her box.

        An animal has one box on a frame, so a give or a join that brings her box to one of
        these frames is refused (UC-02 V7.4, D-440). Only her boxes count, since no act of hers
        can remove a proposal's box.

        Args:
            annotator: The annotator.
            given: Her boxes that the act gives this animal.

        Returns:
            The frames in the camera's order, or none when the act may go ahead.
        """
        mine = (box.frame for box in self.boxes_of(annotator))
        return self.order.shared((box.frame for box in given), mine)

    def keeps_boxes_of(self, annotator: PersonId, moved: Collection[BoundingBox]) -> bool:
        """Tell whether a box of hers stays on this animal once the act moves some away.

        Args:
            annotator: The annotator.
            moved: The new versions of the boxes that the act moves, each naming the version
                it replaces.

        Returns:
            True when at least one of her boxes stays.
        """
        replaced = {box.supersedes for box in moved}
        return any(box.id not in replaced for box in self.boxes_of(annotator))

    def delete_boxes(self, annotator: PersonId, deletion: BoxDeletion) -> "list[RemovalRecord]":
        """End her boxes within the reach she chose (UC-02 V14.3).

        Steps that call it: delete_boxes 6.

        Args:
            annotator: The annotator.
            deletion: The reach and the frame or stretch it needs.

        Returns:
            One removal per box that ends.

        Raises:
            InvalidInputError: When the reach lacks its frame or its stretch, which breaks P5.
        """
        mine = self.boxes_of(annotator)
        reach = deletion.reach
        if reach is DeletionReach.WHOLE_ANIMAL:
            return [box.destroy() for box in mine]
        if reach is DeletionReach.STRETCH:
            stretch = deletion.stretch
            if stretch is None:
                message = "a deletion of a stretch names no stretch"
                raise InvalidInputError(_FRAME_INPUT, message)
            return [box.destroy() for box in mine if self.order.within(box.frame, stretch)]
        start = deletion.from_frame
        if start is None:
            message = f"a deletion of reach {reach} names no frame"
            raise InvalidInputError(_FRAME_INPUT, message)
        if reach is DeletionReach.ONE_FRAME:
            return [box.destroy() for box in mine if box.frame == start]
        run = self.order.run_from(start, (box.frame for box in mine))
        return [box.destroy() for box in mine if box.frame in run]

    def remove_answers(self, annotator: PersonId) -> "list[RemovalRecord]":
        """End her answers on the animal and their behaviour spans, which removes its label.

        A span cannot outlive the answer it belongs to (A88), so each span of her answers ends
        with it (UC-02 V14.3).

        Steps that call it: delete_boxes 7.

        Args:
            annotator: The annotator.

        Returns:
            One removal per answer of hers, then one per span of those answers, as the sequence
            diagram appends them (messages 9 and 10).
        """
        hers = {answer for answer, author in self.answers.items() if author == annotator}
        # The removals of one act may arrive in any order (D-1091). A counted answer removal
        # ends the answer's boxes and spans with it, so the rows end alike in every order
        # (pacha.annotation.box_records).
        removals = [
            RemovalRecord(RecordId(answer), removes=Answer.record_type)
            for answer in sorted(hers, key=str)
        ]
        removals.extend(
            RemovalRecord(span, removes=BehaviourSpan.record_type)
            for span, answer in sorted(self.spans.items(), key=lambda item: str(item[0]))
            if answer in hers
        )
        return removals

    def delete_between(self, annotator: PersonId, stretch: TrackStretch) -> "list[RemovalRecord]":
        """End her boxes strictly between the two ends of a stretch she asks PACHA to fill.

        The two ends stay, since the filling model refills between them (UC-02 V14.4, D-469).

        Steps that call it: fill_stretch 6.

        Args:
            annotator: The annotator.
            stretch: The stretch.

        Returns:
            One removal per box that ends.
        """
        return [
            box.destroy()
            for box in self.boxes_of(annotator)
            if self.order.between_ends(box.frame, stretch)
        ]

    def move_boxes(
        self,
        annotator: PersonId,
        stretch: TrackStretch | None,
        answer: "Answer",
        *,
        made_at: dt.datetime,
    ) -> list[BoundingBox]:
        """Give her boxes of a stretch, or all of them, to the answer of another animal.

        Steps that call it: give_stretch 14 and join_tracks 10.

        Args:
            annotator: The annotator.
            stretch: The stretch she marked, or None for the whole track.
            answer: Her answer on the «Tipo de observación» field of the receiving track.
            made_at: The trusted time of the act.

        Returns:
            The new version of each moved box.
        """
        return [
            box.move_to(answer, made_at=made_at)
            for box in self.boxes_of(annotator)
            if stretch is None or self.order.within(box.frame, stretch)
        ]

    def get_kind(self) -> TrackKind:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: lift_not_public_mark 4, get_people_in_sequence 3,
        count_media_showing_people 4 and get_people_and_vehicles 5.
        """
        raise NotImplementedError

    def to_sighting(self) -> SightingView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_individual_detail 3.2.
        """
        raise NotImplementedError

    def to_animal(self) -> AnimalToIdentify:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_next_animal_to_identify 3.
        """
        raise NotImplementedError

    def outcome(self, member: PersonId) -> IndividualOutcome:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual_outcome 3.
        """
        raise NotImplementedError

    def view_for(self, annotator: PersonId) -> TrackView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_tracks 3.
        """
        raise NotImplementedError

    def best_view(self) -> MediaId:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_tracks 3.1.
        """
        raise NotImplementedError

    def detected_boxes(self) -> list[BoxView]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_animal_preview 3.
        """
        raise NotImplementedError

    def media_with_boxes(self) -> set[MediaId]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: count_media_showing_people 5.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class NotPublicMark:
    """The mark «no público» on one medium, which keeps the file out of published packages.

    An answer or proposal that holds a person or a vehicle sets it, as does the detector's check of
    a photo brought from outside. The mark is its own record and stays when the answer that set it
    is discarded; only a coordinator's lift ends it (D-966).

    Attributes:
        id: The mark's identifier, which is its record's identifier (D-580).
        lifted: Whether a coordinator lifted it; a new mark is never lifted.
        medium: The medium that shows the person or the vehicle.
        lifted_by: The coordinator who lifted it, or None.
        set_by: The answer that set it, or None when the detector's check of a photo brought from
            outside set it and no answer did (A61, UC-49 main-create.2).
    """

    record_type: ClassVar[str] = "NotPublicMark"

    id: NotPublicMarkId
    lifted: bool
    medium: MediaId
    lifted_by: PersonId | None
    set_by: ObservationId | None

    @classmethod
    def create(cls, medium: MediaId, set_by: Answer) -> Self:
        """Create the mark that an answer holding a person or a vehicle sets on one medium.

        Steps that call it: record_sequence_answers 12.1 and record_answer 12.1.

        Args:
            medium: The medium that shows the person or the vehicle.
            set_by: The answer that holds the person or the vehicle.

        Returns:
            The mark, not lifted.
        """
        return cls(
            id=NotPublicMarkId(new_record_id(set_by.classification_timestamp)),
            lifted=False,
            medium=medium,
            lifted_by=None,
            set_by=set_by.id,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the mark as the body of its record.

        A lifted mark names the coordinator who lifted it, so the record of a lift holds the whole
        mark plus ``lifted_by`` and supersedes the record that set the mark (D-966, D-580).

        Returns:
            The medium and the answer that set the mark, which is None for a mark that no answer
            set, and the coordinator when it is lifted.
        """
        body: dict[str, JsonValue] = {
            "medium": str(self.medium),
            "set_by": None if self.set_by is None else str(self.set_by),
        }
        if self.lifted_by is not None:
            body["lifted_by"] = str(self.lifted_by)
        return body

    def lift(self, lifted_by: PersonId) -> "NotPublicMark":
        """Lift the mark, which names the coordinator who did.

        Steps that call it: lift_not_public_mark 6.

        Args:
            lifted_by: The coordinator who lifts the mark, by a signed record.

        Returns:
            The mark, lifted. The mark that set it keeps its own record in the history.

        Raises:
            ValueError: When the mark is lifted already, since a second lift would give the mark a
                second coordinator.
        """
        if self.lifted:
            message = f"the mark {self.id} is lifted already, by {self.lifted_by}"
            raise ValueError(message)
        return replace(self, lifted=True, lifted_by=lifted_by)

    def get_medium(self) -> MediaId:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_people_in_sequence 6 and get_people_and_vehicles 8.
        """
        raise NotImplementedError


class _Following(TypedDict):
    """The three attributes that a next version of a field or a value sets for its history."""

    version: int
    record: RecordId
    supersedes: RecordId | None


def _following(
    identifier: uuid.UUID, version: int, record: RecordId, made_at: dt.datetime
) -> _Following:
    # The next version of a field or value names the record it replaces. A field or value that
    # PACHA gave has no record of its own, so its first change replaces nothing and says version
    # 2 (D-580). The new record's identifier starts with the trusted time of the act.
    return _Following(
        version=version + 1,
        record=RecordId(new_record_id(made_at)),
        supersedes=None if is_given(identifier) and version == 1 else record,
    )


@dataclass(frozen=True, slots=True)
class Deletion:
    """The last version of a field or a value, which ends the version before it (UC-43 Delete).

    A deletion is a record of the type it removes, ``ObservationField`` or ``FieldValue``, and it
    supersedes the version it ends, so the history keeps every earlier version (D-265, D-228).
    Its body names the removed field or value under the key ``removed``, the key that
    ``RemovalRecord`` uses, and holds no name or wording, so a handler tells a deletion from a
    version that holds the whole field by that key. The class diagrams give ``destroy`` the
    return type ``RemovalRecord``, whose type name cannot be the record's type here, since the
    contract's ``records`` names the type that the deletion removes.

    Attributes:
        record_type: The type of the record: that of the field or of the value it removes.
        removed: The identifier of the field or of the value that the deletion ends.
        field: The field that the deletion belongs to; the removed field itself for a field.
        version: The version's number in the record history.
        record: The identifier of the version's record.
        supersedes: The record of the version it ends; None for the first change of an entity
            that PACHA gave, which no record created (D-580).
    """

    record_type: str
    removed: ObservationFieldId | FieldValueId
    field: ObservationFieldId
    version: int
    record: RecordId
    supersedes: RecordId | None

    def body(self) -> dict[str, JsonValue]:
        """Write the deletion as the body of its record.

        Returns:
            The removed identifier, the field and the version number; a value's body also names
            the value, as every record of a value does.
        """
        body: dict[str, JsonValue] = {
            "removed": str(self.removed),
            "field": str(self.field),
            "version": self.version,
        }
        if self.record_type == FieldValue.record_type:
            body["value"] = str(self.removed)
        return body


@dataclass(frozen=True, slots=True)
class AnswerBlanking:
    """The act that blanks one answer of a restricted field: a version of the answer's record.

    The version supersedes the answer's first record and holds no text, so the shared folder can
    drop the answer's text and keep its fingerprint, which every signature of the record file
    still checks (D-953). The answer stays in Annotation's file and keeps counting (UC-43 E8).

    Attributes:
        answer: The answer that the version blanks.
        field: The observation field the answer was given to.
        record: The identifier of the version's record.
    """

    record_type: ClassVar[str] = "Answer"

    answer: ObservationId
    field: ObservationFieldId
    record: RecordId

    @property
    def supersedes(self) -> RecordId:
        """The record that the version replaces: the answer's first record (D-580)."""
        return RecordId(self.answer)

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the mark and the answer it blanks.

        Returns:
            The body, which names no value and no comment of the answer.
        """
        return {"blanked": True, "answer": str(self.answer), "field": str(self.field)}


@dataclass(frozen=True, slots=True)
class FieldSurroundings:
    """What a field's page shows that the field itself does not hold.

    Attributes:
        depends_on: The names of the fields it depends on.
        number_range: The range of a number field in the rule in force, or None.
        tolerance: The tolerance of a number field in the rule in force, or None.
        earlier_names: The names that each value held before, oldest first; a value that kept
            its name has no entry.
        scientific_names: The scientific name of each species among the values.
    """

    depends_on: tuple[str, ...]
    number_range: NumberRange | None
    tolerance: float | None
    earlier_names: Mapping[FieldValueId, tuple[str, ...]]
    scientific_names: Mapping[FieldValueId, str]


def _localised(translations: Mapping[InterfaceLanguage, str]) -> tuple[LocalisedText, ...]:
    # The order of the languages is fixed, so two computers give one page for one record.
    return tuple(
        LocalisedText(language=language, text=text)
        for language, text in sorted(translations.items())
    )


def _asked_order(value: "FieldValue") -> tuple[bool, int, str]:
    # The values marked to be seen first come before the others, each group in the order of the
    # field's list (UC-43 V4).
    return (not value.shown_first, value.position, str(value.id))


def _holding_order(value: "FieldValue") -> tuple[bool, bool, int]:
    return (bool(value.replaced_by), value.retired, value.position)


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method; D-580's versions and the derived reads add attributes.
class ObservationField:
    """Something an observation records about the animals it describes.

    Examples: the species, the sex or the behaviour. The field lists the values it may take.

    The one kind of ObservationField is NumberField.

    The field is its own record: each change makes a new version, whose record supersedes the
    version it replaces, so the history keeps every earlier name (D-265, D-580). An instance is
    one version and never changes; a change returns the next version.

    Attributes:
        id: The field's identifier, which is the identifier of its first record. A field that
            PACHA gives a new organisation has an identifier derived from the founding record.
        name: Its name with its translations; no other field holds one of them (I-72).
        description: What it records, or None.
        kind: A list of values, a number, the species or the individual; it never changes.
        several_values: Whether one answer may take several values.
        answer_granularity: One answer per animal, or time ranges along the track.
        level_of_measurement: Set from the kind (``field_rules.level_for``).
        fixed: True for the two fields that PACHA keeps, «Cuántos» and «Tipo de observación».
        retired: True once it is retired.
        readers: Who may read and answer it.
        model_on: Whether a model proposes its values; Models and datasets decides.
        camtrap_column: The Camtrap DP column of a field of PACHA's own, or None.
        models: The models that propose it.
        organisation: The organisation it belongs to (A186).
        depends_on: The fields it depends on (A66, D-805).
        dependents: The fields that depend on it (A66); derived, and no record carries it.
        values: Its values in order, retired ones included (A65); derived from the value records.
        answers: How many answers use it; derived, and no record carries it.
        version: The version's number in the record history: 1 for the creation.
        record: The identifier of the version's record.
        supersedes: The record of the version that this one replaces; None for the creation and for
            the first change of a field that PACHA gave, which no record created (D-580).
    """

    record_type: ClassVar[str] = "ObservationField"

    id: ObservationFieldId
    name: MultilingualText
    description: MultilingualText | None = None
    kind: FieldKind
    several_values: bool = False
    answer_granularity: AnswerGranularity
    level_of_measurement: LevelOfMeasurement
    fixed: bool = False
    retired: bool = False
    readers: FieldReaders = FieldReaders.EVERY_MEMBER
    model_on: bool = False
    camtrap_column: str | None = None
    models: frozenset[ModelId] = frozenset()
    organisation: OrganisationId
    depends_on: frozenset[ObservationFieldId] = frozenset()
    dependents: frozenset[ObservationFieldId] = frozenset()
    values: "tuple[FieldValue, ...]" = ()
    answers: int = 0
    version: int = 1
    record: RecordId
    supersedes: RecordId | None = None

    def __post_init__(self) -> None:
        """Refuse a field of kind number that is no NumberField, and a NumberField of another kind.

        A number field alone has a unit, so the class and the kind must agree (I-15, C9 of D-1066).

        Raises:
            ValueError: The kind is number and the class is no NumberField, or the class is
                NumberField and the kind is another.
        """
        if (self.kind is FieldKind.NUMBER) is not isinstance(self, NumberField):
            message = (
                f"the kind {self.kind.value} and the class {type(self).__name__} disagree: "
                "only a field of the kind number is a NumberField (I-15)"
            )
            raise ValueError(message)

    @property
    def has_standard_column(self) -> bool:
        """Tell whether the field has a Camtrap DP column, which only PACHA's own fields have."""
        return self.camtrap_column is not None

    @classmethod
    def create(
        cls,
        organisation: OrganisationId,
        draft: ObservationFieldDraft,
        level: LevelOfMeasurement,
        *,
        made_at: dt.datetime,
    ) -> "ObservationField":
        """Create version 1 of a new field from the draft an expert or a coordinator wrote.

        The kind decides the class: a number gives a NumberField (Q1, Q2, s13.4.1).

        Steps that call it: create_observation_field 5.

        Args:
            organisation: The organisation the field belongs to.
            draft: The draft; ``field_rules.refuse_unfit_draft`` checked it before.
            level: The level of measurement that PACHA sets from the kind.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The field's first version, whose record is the field itself.

        Raises:
            ValueError: The draft is a number field without its unit.
        """
        identifier = new_record_id(made_at)
        description = draft.description.strip()
        parts: dict[str, Any] = {
            "id": ObservationFieldId(identifier),
            "name": wording_of(draft.name, draft.original_language, draft.name_translations),
            "description": (
                wording_of(description, draft.original_language, ()) if description else None
            ),
            "kind": draft.kind,
            "several_values": bool(draft.values_per_answer),
            "answer_granularity": draft.answer_granularity,
            "level_of_measurement": level,
            "organisation": organisation,
            "depends_on": draft.depends_on,
            "record": RecordId(identifier),
        }
        if draft.kind is not FieldKind.NUMBER:
            return cls(**parts)
        if draft.unit is None:
            message = "a number field is created with its unit"
            raise ValueError(message)
        return NumberField(**parts, unit=draft.unit.strip())

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the whole field, readers included.

        A later version writes the whole field again, so a handler judges nothing else than the
        version's own body and its arrival (D-265).

        Returns:
            The body of the record.
        """
        return {
            "field": str(self.id),
            "version": self.version,
            "organisation": str(self.organisation),
            "name": wording_to_json(self.name),
            "description": None if self.description is None else wording_to_json(self.description),
            "kind": self.kind.value,
            "several_values": self.several_values,
            "answer_granularity": self.answer_granularity.value,
            "level_of_measurement": self.level_of_measurement.value,
            "unit": None,
            "retired": self.retired,
            "readers": self.readers.value,
            "depends_on": [str(each) for each in sorted(self.depends_on, key=str)],
        }

    def add_values(
        self,
        rows: list[ValueDraft],
        *,
        added_at: dt.datetime,
        first_position: int = 0,
        groups: Mapping[GroupKey, TaxonomicGroupId] = _NO_GROUPS,
    ) -> "list[FieldValue]":
        """Create one value of this field for each row of the draft, in the order of the rows.

        The species field takes a Species for each row, with the scientific name that the row
        gives and the rank that the row shows (UC-43 V2, Q2, Q6, Q7). The species joins the groups
        of its family, its order and its class that ``groups`` holds (A196), and its
        ``taxonomic_group`` is the finest group that the row names. A
        caller that gives no groups adds species that join none, since the groups enter with a
        table's import (D-768).

        Steps that call it: create_observation_field 8, add_field_values 8, update_observation_field
        7, split_value 4 and merge_values 4.

        Args:
            rows: The rows the actor gave; a row that names no text is left out.
            added_at: The trusted time at which the values enter the field (D-371).
            first_position: The place of the first new value in the field's list, from 0.
            groups: The identifier of each group of the organisation's list, by its rank and its
                compared name (``field_rules.GroupName.key``); empty for no group.

        Returns:
            The new values, in the order of the rows.
        """
        return [
            self._new_value(row, first_position + place, added_at, groups)
            for place, row in enumerate(row for row in rows if row.name.strip())
        ]

    def _new_value(
        self,
        row: ValueDraft,
        position: int,
        added_at: dt.datetime,
        groups: Mapping[GroupKey, TaxonomicGroupId],
    ) -> "FieldValue":
        # A row of the species field becomes a Species, and a row of any other list a FieldValue.
        name = wording_of(row.name, row.original_language, row.name_translations)
        definition = definition_of(row.original_language, row.definitions)
        if self.kind is not FieldKind.SPECIES:
            return FieldValue.create(
                self, name, definition, row.camtrap_term, added_at, position=position
            )
        scientific_name = " ".join((row.scientific_name or "").split())
        named = groups_of(row)
        group = finest_group(row)
        return Species.create(
            self,
            name,
            definition,
            row.camtrap_term,
            scientific_name,
            rank_of(scientific_name, named),
            row.feeding_guild,
            None if group is None else groups.get(group.key),
            added_at,
            position=position,
            groups={each.rank: groups[each.key] for each in named if each.key in groups},
        )

    def has_changed_since(self, version: RecordId) -> bool:
        """Tell whether someone saved the field after the version that a person read.

        The version in force is the field's last record that counts. A value's change makes a new
        version of the value and none of the field, so only a change of the field itself moves it
        (UC-43 E4).

        Steps that call it: update_observation_field 6.

        Args:
            version: The record of the version she read.

        Returns:
            True when the version in force is another record.
        """
        return self.record != version

    def revise_values(
        self,
        text_changes: list[TextChange],
        retired_values: set[FieldValueId],
        *,
        made_at: dt.datetime,
        joining_list: frozenset[FieldValueId] = frozenset(),
        leaving_list: frozenset[FieldValueId] = frozenset(),
    ) -> "list[FieldValue]":
        """Make the next version of each value that she renamed, defined, retired or listed.

        A value whose version would hold what it holds now gets no version, so a retirement of a
        retired value and a name written again leave no record (UC-43 main-update.1). One version
        carries every change of a value, since two versions of one act that replace the same one
        would count only one of them (D-370).

        Steps that call it: update_observation_field 8.

        Args:
            text_changes: The texts she wrote; a change of a value names it.
            retired_values: The values she retired.
            made_at: The trusted time of the act, which starts each new identifier (D-580).
            joining_list: The species that join the list of species identified individually.
            leaving_list: The species that leave it (D-284).

        Returns:
            The new versions, in the order of the field's list.
        """
        revised: list[FieldValue] = []
        for value in self.values:
            name = reworded(value.name, texts_for(text_changes, TextPurpose.NAME, value.id))
            definition = reworded(
                value.definition, texts_for(text_changes, TextPurpose.DEFINITION, value.id)
            )
            retired = value.retired or value.id in retired_values
            listed = value.identified_individually or value.id in joining_list
            listed = listed and value.id not in leaving_list
            if (name, definition, retired, listed) != (
                value.name,
                value.definition,
                value.retired,
                value.identified_individually,
            ):
                revised.append(
                    value.revise(
                        name,
                        definition,
                        retired=retired,
                        identified_individually=listed,
                        made_at=made_at,
                    )
                )
        return revised

    def revise(
        self,
        name: MultilingualText | None,
        description: MultilingualText | None,
        *,
        retired: bool,
        depends_on: set[ObservationFieldId] | None,
        made_at: dt.datetime,
    ) -> "ObservationField":
        """Make the next version of the field, which replaces the version it changes.

        Steps that call it: update_observation_field 9.

        Args:
            name: The new name with its translations, or None to keep the name.
            description: The new description, or None to keep it.
            retired: Whether the new version is retired; a retired field stays retired.
            depends_on: The fields it depends on now, or None to keep them; an empty set removes
                every dependency.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The next version, which keeps the unit of a number field.
        """
        return replace(
            self,
            name=self.name if name is None else name,
            description=self.description if description is None else description,
            retired=self.retired or retired,
            depends_on=self.depends_on if depends_on is None else frozenset(depends_on),
            **_following(self.id, self.version, self.record, made_at),
        )

    def is_in_use(self) -> bool:
        """Tell whether an answer uses the field, whichever of its values the answer names.

        Steps that call it: delete_observation_field 3.

        Returns:
            True when at least one answer to the field exists on this computer, one that still
            waits for its arrival included (UC-43 E3).
        """
        return self.answers > 0

    def destroy(self, *, made_at: dt.datetime) -> Deletion:
        """Make the deletion of the field, which takes its values with it.

        The deletion is one record. Each value of the field ends with it, since a value cannot
        exist without its field, and no record of a value is written (UC-43 Delete, Q2).

        Steps that call it: delete_observation_field 5 and 5.1.

        Args:
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The deletion, which supersedes the version in force.
        """
        return Deletion(
            record_type=self.record_type,
            removed=self.id,
            field=self.id,
            **_following(self.id, self.version, self.record, made_at),
        )

    def is_value_in_use(self, value: FieldValueId) -> bool:
        """Tell whether an answer names the value.

        Steps that call it: delete_field_value 3.

        Args:
            value: A value of this field.

        Returns:
            True when at least one answer names the value on this computer, one that still waits
            for its arrival included (UC-43 E3).

        Raises:
            ValueError: The value does not belong to the field.
        """
        return self._value(value).answers > 0

    def remove_value(self, value: FieldValueId, *, made_at: dt.datetime) -> Deletion:
        """Make the deletion of one value of the field.

        Steps that call it: delete_field_value 4.

        Args:
            value: A value of this field.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The deletion, which supersedes the version of the value in force.

        Raises:
            ValueError: The value does not belong to the field.
        """
        return self._value(value).destroy(made_at=made_at)

    def _value(self, value: FieldValueId) -> "FieldValue":
        for each in self.values:
            if each.id == value:
                return each
        message = f"the value {value} does not belong to the field {self.id}"
        raise ValueError(message)

    def retire_values(
        self, values: set[FieldValueId], replacing: "list[FieldValue]", *, made_at: dt.datetime
    ) -> "list[FieldValue]":
        """Retire the values of a merge or a split, each naming the values that replace it.

        Steps that call it: split_value 5 and merge_values 5.

        Args:
            values: The values to retire.
            replacing: The new values.
            made_at: The trusted time of the act, which starts each new identifier (D-580).

        Returns:
            The new versions of the retired values, in the order of the field's list.

        Raises:
            ValueError: A value does not belong to the field, which breaks P3.
        """
        held = {each.id for each in self.values}
        foreign = sorted(values - held, key=str)
        if foreign:
            message = (
                f"the values {', '.join(map(str, foreign))} do not belong to the field {self.id}"
            )
            raise ValueError(message)
        return [
            value.retire(replacing, made_at=made_at) for value in self.values if value.id in values
        ]

    def mark_shown_first(
        self, values: set[FieldValueId], *, made_at: dt.datetime
    ) -> "list[FieldValue]":
        """Make the next version of each value whose mark changes, so the marked ones come first.

        A value that the set names is shown first, and every other value of the field is not. A
        value that already has the mark it should have gets no version, since a version that
        changes nothing would make the history longer for no reason (UC-43 V4).

        Steps that call it: mark_values_shown_first 3.

        Args:
            values: The values that annotators see first.
            made_at: The trusted time of the act, which starts each new identifier (D-580).

        Returns:
            The new versions, in the order of the field's list.
        """
        return [
            value.show_first(shown=value.id in values, made_at=made_at)
            for value in self.values
            if value.shown_first != (value.id in values)
        ]

    def count_answers(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: restrict_observation_field 3 and get_restriction_impact 3.

        Returns:
            The answers to the field on this computer, without the models' proposals (UC-43 E8).
        """
        return self.answers

    def change_readers(self, readers: FieldReaders, *, made_at: dt.datetime) -> "ObservationField":
        """Make the next version of the field, which the given readers may read and answer.

        Steps that call it: restrict_observation_field 5, change_field_readers 3 and
        lift_field_restriction 3.

        Args:
            readers: Who may read and answer the field from the version on.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The next version, which keeps everything else of the field, a number field's unit
            included.
        """
        return replace(
            self, readers=readers, **_following(self.id, self.version, self.record, made_at)
        )

    def blank_answers(
        self, answers: Iterable[ObservationId], *, made_at: dt.datetime
    ) -> list[AnswerBlanking]:
        """Make the version that blanks each answer to the field.

        A field holds no answer, which are rows of its fields of sequences, so the caller names
        the answers that the field has (UC-43 E8).

        Steps that call it: restrict_observation_field 8.

        Args:
            answers: The answers given to this field.
            made_at: The trusted time of the act, which starts each new identifier (D-580).

        Returns:
            One version for each answer, in the order given.
        """
        return [
            AnswerBlanking(answer=answer, field=self.id, record=RecordId(new_record_id(made_at)))
            for answer in answers
        ]

    def summarise(self, *, hidden: bool) -> ObservationFieldListItem:
        """Give the field's line in the listing, with its current and retired values counted.

        A person whom the field's mark does not admit gets no count of its values, since a
        restricted field shows her only as hidden (UC-43 end state, D-360, D-955).

        Steps that call it: list_observation_fields 4.

        Args:
            hidden: Whether the field's mark does not admit the person who lists.

        Returns:
            The line.
        """
        retired = sum(value.retired for value in self.values)
        return ObservationFieldListItem(
            field=self.id,
            name=self.name.original,
            hidden=hidden,
            current_values=None if hidden else len(self.values) - retired,
            retired_values=None if hidden else retired,
        )

    def describe(self, *, hid: bool, around: "FieldSurroundings") -> ObservationFieldView:
        """Give the field's page: its attributes, its values and what surrounds it.

        A person whom the field's mark does not admit gets its names, its dependencies and the
        mark, and nothing of its values or their counts (UC-43 Retrieve, D-955).

        Steps that call it: get_observation_field 4 and get_observation_field_by_name 4.

        Args:
            hid: Whether the field's mark does not admit the person.
            around: What the page shows that the field itself does not hold.

        Returns:
            The page. The values that annotators see first come first (UC-43 V4).
        """
        number = self if isinstance(self, NumberField) else None
        shown = sorted(self.values, key=_asked_order)
        return ObservationFieldView(
            field=self.id,
            name=self.name.original,
            hidden=hid,
            name_translations=_localised(self.name.translations),
            description=(None if hid or self.description is None else self.description.original),
            kind=None if hid else self.kind,
            several_values=None if hid else self.several_values,
            answer_granularity=None if hid else self.answer_granularity,
            unit=None if hid or number is None else number.unit,
            range=None if hid else around.number_range,
            tolerance=None if hid else around.tolerance,
            depends_on=tuple(sorted(around.depends_on)),
            retired=None if hid else self.retired,
            fixed=self.fixed,
            readers=None if hid else self.readers,
            values=()
            if hid
            else tuple(
                value.to_view(
                    earlier_names=around.earlier_names.get(value.id, ()),
                    scientific_name=around.scientific_names.get(value.id),
                )
                for value in shown
            ),
        )

    def as_asked(self, name: MultilingualText, changed: "tuple[FieldValue, ...]") -> FieldAsAsked:
        """Give the field as annotators will be asked it after a change that nothing saved.

        Steps that call it: get_field_as_asked 3.

        Args:
            name: The field's name after the change.
            changed: The versions of values that the change would make, added ones included.

        Returns:
            The name and the values that are not retired, those seen first before the others.
        """
        latest = {value.id: value for value in (*self.values, *changed)}
        offered = sorted((each for each in latest.values() if not each.retired), key=_asked_order)
        return FieldAsAsked(name=name.original, values=tuple(each.to_asked() for each in offered))

    def holder_of(
        self,
        names: frozenset[str],
        *,
        worked_on: ObservationFieldId | None,
        scientific_names: Mapping[FieldValueId, str],
    ) -> NameHolder | None:
        """Say whether the field or one of its values holds a name (UC-43 E1, I-72).

        The field's own name does not count against the field that the person works on, since a
        field's name clashes with other fields only. A value that a merge or a split replaced
        comes after one that stands, so the value that holds the name today answers first.

        Steps that call it: get_name_holder 3.

        Args:
            names: The compared forms of the name (``field_rules.names_of``).
            worked_on: The field that the person works on, or None for a new field.
            scientific_names: The scientific name of each species among the values.

        Returns:
            The holder, or None when neither the field nor a value holds the name.
        """
        if self.id != worked_on and holds_name(self.name, names):
            return NameHolder(field=self.name.original, value=None, retired=self.retired)
        for value in sorted(self.values, key=_holding_order):
            scientific = scientific_names.get(value.id)
            if holds_name(value.name, names) or (
                scientific is not None and normal_wording(scientific) in names
            ):
                return NameHolder(
                    field=self.name.original, value=value.name.original, retired=value.retired
                )
        return None

    def count_answers_to_move(self, readers: FieldReaders) -> int:
        """Count the answers that new readers would place in another folder (UC-43 V7, D-955).

        Each of the three sets of readers has a folder of its own, so a change of readers moves
        every answer of the field, and the same readers move none.

        Steps that call it: get_answers_to_move 3.

        Args:
            readers: The readers after the change; every member for a lifted mark.

        Returns:
            The number of answers.
        """
        return 0 if readers is self.readers else self.answers

    def offer(self) -> TargetFieldOffer:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_target_fields 3.
        """
        raise NotImplementedError

    def get_readers(self) -> FieldReaders:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_escalation_candidates 4.1.
        """
        raise NotImplementedError

    def value_lines(self, scope: ExportScope) -> list[FieldAlphaFigure]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_field_disagreements 6.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives six; the field, the place and the version history of D-580 add the rest.
class FieldValue:
    """One value a list field may take, such as «Macho» for the sex or «Come» for «Qué hace».

    The one kind of FieldValue is Species.

    The value is its own record: each change makes a new version, whose record supersedes the
    version it replaces, so the history keeps every earlier name (D-265, D-580). An instance is
    one version and never changes.

    Attributes:
        id: The value's identifier, which is the identifier of its first record.
        field: The field that holds it (A65).
        name: Its name with its translations; no other value of the field holds one (I-72).
        definition: Its one-line definition, shown while annotating, or None (D-808).
        shown_first: Whether annotators see it before the other values (UC-43 V4).
        camtrap_term: The Camtrap DP term it exports as, or None.
        added_at: When it was added, so that only later answers vote on it (D-688).
        retired: True once it is retired.
        replaced_by: The values that a merge or a split made to replace it (A198); empty for a
            value that nobody replaced. A later version of the value keeps the link.
        identified_individually: True for a species on the organisation's list of species
            identified individually (D-284). A later version of a species is a FieldValue, so the
            mark is held here, and no other value carries it.
        position: Its place in its field's list, from 0.
        answers: How many answers name it; derived, and no record carries it.
        version: The version's number in the record history: 1 for the creation.
        record: The identifier of the version's record.
        supersedes: The record of the version that this one replaces; None for the creation and for
            the first change of a value that PACHA gave, which no record created (D-580).
    """

    record_type: ClassVar[str] = "FieldValue"

    id: FieldValueId
    field: ObservationFieldId
    name: MultilingualText
    definition: MultilingualText | None = None
    shown_first: bool = False
    camtrap_term: str | None = None
    added_at: dt.datetime
    retired: bool = False
    replaced_by: frozenset[FieldValueId] = frozenset()
    identified_individually: bool = False
    position: int
    answers: int = 0
    version: int = 1
    record: RecordId
    supersedes: RecordId | None = None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes five parameters; the place in the list is the sixth.
        cls,
        field: ObservationField,
        name: MultilingualText,
        definition: MultilingualText | None,
        camtrap_term: str | None,
        added_at: dt.datetime,
        *,
        position: int,
    ) -> Self:
        """Create version 1 of a new value of a field, which the actor added.

        Steps that call it: create_observation_field 8.2, add_field_values 8.2,
        update_observation_field 7.2, split_value 4.2, merge_values 4.2, add_field_values 8.3,
        update_observation_field 7.3, split_value 4.3 and 1 more.

        Args:
            field: The field that holds the value.
            name: The value's name with its translations.
            definition: Its one-line definition, or None.
            camtrap_term: The Camtrap DP term it exports as, or None.
            added_at: The trusted time of the act, which starts the new identifier (D-580).
            position: Its place in the field's list, from 0.

        Returns:
            The value's first version, whose record is the value itself.
        """
        identifier = new_record_id(added_at)
        return cls(
            id=FieldValueId(identifier),
            field=field.id,
            name=name,
            definition=definition,
            camtrap_term=camtrap_term or None,
            added_at=added_at,
            position=position,
            record=RecordId(identifier),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the whole value.

        Returns:
            The body of the record.
        """
        body: dict[str, JsonValue] = {
            "value": str(self.id),
            "field": str(self.field),
            "version": self.version,
            "name": wording_to_json(self.name),
            "definition": None if self.definition is None else wording_to_json(self.definition),
            "shown_first": self.shown_first,
            "camtrap_term": self.camtrap_term,
            "added_at": self.added_at.astimezone(dt.UTC).isoformat(timespec="microseconds"),
            "retired": self.retired,
            "position": self.position,
        }
        # The key appears only when a merge or a split replaced the value, so the body of every
        # other version stays as the records written before the key keep it (D-1093).
        if self.replaced_by:
            body["replaced_by"] = [str(each) for each in sorted(self.replaced_by, key=str)]
        # Only a listed species writes the key, so a record without it reads as off the list, as
        # every record written before the list had an act does (D-1093).
        if self.identified_individually:
            body["identified_individually"] = True
        return body

    def revise(
        self,
        name: MultilingualText | None,
        definition: MultilingualText | None,
        *,
        retired: bool,
        identified_individually: bool,
        made_at: dt.datetime,
    ) -> "FieldValue":
        """Make the next version of the value, which replaces the version it changes.

        The version is a record of the type FieldValue, also for a species, whose scientific name
        and rank the first record keeps and no change alters (UC-43 main-update.1).

        Steps that call it: update_observation_field 8.1.

        Args:
            name: The new name with its translations, or None to keep it.
            definition: The new one-line definition, or None to keep it.
            retired: Whether the new version is retired; a retired value stays retired.
            identified_individually: Whether the species is on the list of species identified
                individually (D-284); False for a value of another field.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The next version.
        """
        following = self._next(
            name=self.name if name is None else name,
            definition=self.definition if definition is None else definition,
            shown_first=self.shown_first,
            retired=self.retired or retired,
            made_at=made_at,
        )
        return replace(following, identified_individually=identified_individually)

    def _next(  # pylint: disable=too-many-arguments  # The four attributes that a version changes, and its time.
        self,
        *,
        name: MultilingualText,
        definition: MultilingualText | None,
        shown_first: bool,
        retired: bool,
        made_at: dt.datetime,
    ) -> "FieldValue":
        # The version is a FieldValue even when this value is a Species: the taxon belongs to the
        # first record, and no change alters it (UC-43 main-update.1).
        return FieldValue(
            id=self.id,
            field=self.field,
            name=name,
            definition=definition,
            shown_first=shown_first,
            camtrap_term=self.camtrap_term,
            added_at=self.added_at,
            retired=retired,
            replaced_by=self.replaced_by,
            identified_individually=self.identified_individually,
            position=self.position,
            **_following(self.id, self.version, self.record, made_at),
        )

    def destroy(self, *, made_at: dt.datetime) -> Deletion:
        """Make the deletion of the value, which supersedes the version in force.

        The deletion is a record of the type FieldValue also for a species, as every later
        version of a species is (UC-43 main-update.1).

        Steps that call it: delete_field_value 4.1.

        Args:
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The deletion.
        """
        return Deletion(
            record_type=FieldValue.record_type,
            removed=self.id,
            field=self.field,
            **_following(self.id, self.version, self.record, made_at),
        )

    def retire(self, replaced_by: "list[FieldValue]", *, made_at: dt.datetime) -> "FieldValue":
        """Make the next version of the value, which is retired and names its replacements.

        The version keeps the name, the definition and the answers under the value: a retired value
        stays in the history and keeps every answer as it was given, and the links of every earlier
        merge or split stay beside the new ones (A198, D-241).

        Steps that call it: split_value 5.1 and merge_values 5.1.

        Args:
            replaced_by: The new values of the merge or the split.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The next version.
        """
        return replace(
            self,
            retired=True,
            replaced_by=self.replaced_by | frozenset(each.id for each in replaced_by),
            **_following(self.id, self.version, self.record, made_at),
        )

    def show_first(self, *, shown: bool, made_at: dt.datetime) -> "FieldValue":
        """Make the next version of the value, which annotators see first or no longer first.

        Steps that call it: mark_values_shown_first 3.1.

        Args:
            shown: Whether annotators see the value before the other values.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The next version, which keeps the name, the definition and the retirement.
        """
        return self._next(
            name=self.name,
            definition=self.definition,
            shown_first=shown,
            retired=self.retired,
            made_at=made_at,
        )

    def to_view(
        self, *, earlier_names: tuple[str, ...], scientific_name: str | None
    ) -> FieldValueView:
        """Give the value as its field's page shows it.

        Steps that call it: get_observation_field 4.1, get_observation_field_by_name 4.1 and
        get_value_change_result 3.

        Args:
            earlier_names: The names that it held before, oldest first (D-580).
            scientific_name: Its scientific name when it is a species.

        Returns:
            The view, with the definition in the original language first.
        """
        definitions: tuple[LocalisedText, ...] = ()
        if self.definition is not None:
            original = LocalisedText(
                language=self.definition.original_language, text=self.definition.original
            )
            definitions = (original, *_localised(self.definition.translations))
        return FieldValueView(
            value=self.id,
            name=self.name.original,
            earlier_names=earlier_names,
            name_translations=_localised(self.name.translations),
            definitions=definitions,
            scientific_name=scientific_name,
            camtrap_term=self.camtrap_term,
            status=ValueStatus.RETIRED if self.retired else ValueStatus.CURRENT,
            shown_first=self.shown_first,
            answers=self.answers,
            identified_individually=self.identified_individually,
        )

    def to_asked(self) -> ValueAsAsked:
        """Give the value as an annotator is asked it, with its one-line definition (D-808).

        Steps that call it: get_field_as_asked 3.1.

        Returns:
            Its name and definition in their original language.
        """
        return ValueAsAsked(
            name=self.name.original,
            definition=None if self.definition is None else self.definition.original,
        )


@dataclass(frozen=True, kw_only=True)
class BehaviourSpan:
    """A stretch of one animal's track marked together with a behaviour.

    The animal shows that behaviour there.

    Attributes:
        id: The span's identifier, which is its record's identifier (D-580).
        span: The stretch, from its first to its last instant.
        observation: The answer that names the behaviour (A88).
        value: The behaviour (A89).
    """

    record_type: ClassVar[str] = "BehaviourSpan"

    id: BehaviourSpanId
    span: Interval[dt.datetime]
    observation: ObservationId
    value: FieldValueId

    @classmethod
    def create(cls, observation: Answer, value: FieldValueId, span: Interval[dt.datetime]) -> Self:
        """Create the span of one behaviour along the track of an answer.

        Steps that call it: record_sequence_answers 10.1.

        Args:
            observation: The answer that names the behaviour.
            value: The behaviour.
            span: The stretch; a span has both ends, since she marks both.

        Returns:
            The span.

        Raises:
            InvalidInputError: When the span has no end, which breaks P4 (UC-02 V13.1).
        """
        if span.end is None:
            message = f"the span of behaviour {value} has no end"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return cls(
            id=BehaviourSpanId(new_record_id(observation.classification_timestamp)),
            span=span,
            observation=observation.id,
            value=value,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the span as the body of its record.

        Returns:
            The stretch, the answer and the behaviour.
        """
        return {
            "start": _instant(self.span.start),
            "end": None if self.span.end is None else _instant(self.span.end),
            "observation": str(self.observation),
            "value": str(self.value),
        }

    def destroy(self) -> "RemovalRecord":
        """Destroys this object.

        Steps that call it: delete_boxes 7.1.1.1.
        """
        raise NotImplementedError

    def view(self) -> BehaviourSpanView:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_tracks 3.3.1.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class FieldHolders:  # pylint: disable=too-many-instance-attributes  # Each rule of an answer asks for a group of people.
    """Who may answer one field of a sequence, and who answered, flagged, locked or holds it.

    A service reads these for the acts of an expert, since her checks depend on the people around
    the field (UC-16 E8, UC-19 E1, E4, E6). A conversation reads them over every row of the
    observation field in the sequence, because a message about the field names no animal (UC-45).

    Attributes:
        readers: Who may read and answer the observation field (D-955), which a recipient of an
            escalation must be among.
        answerers: The people who answered the field, whose answers no coordinator discarded.
        flaggers: The people among them whose answer flags the field.
        final_flaggers: The flaggers whose flagged answers all lie on rows that are Final. A field
            answered per animal has one row for each animal, and the consensus rule judges each
            row on its own, so a person who flagged the rows of two animals reads only once both
            rows are Final (D-717). Only a conversation reads it.
        locked_by: The people among them whose answer is locked, since she saw the earlier
            answers (D-737).
        closed_answerers: The people among them who may change their answer no more, because it
            came through no assignment or through one that no longer runs (UC-18 E5, D-428).
        review_holds: Each person who holds the field in a review batch of her open assignment,
            with the holding of the batch.
        escalated_to: The people who hold the field through an open escalation whose holder has
            not escalated it on.
    """

    readers: FieldReaders
    answerers: frozenset[PersonId]
    flaggers: frozenset[PersonId]
    final_flaggers: frozenset[PersonId]
    locked_by: frozenset[PersonId]
    closed_answerers: frozenset[PersonId]
    review_holds: "tuple[tuple[PersonId, HeldField], ...]"
    escalated_to: frozenset[PersonId]


@dataclass(frozen=True, kw_only=True)
class AnswerRules:
    """What an observation field lets an answer hold, which its fields of a sequence follow.

    Example: «Comportamiento» takes several values of its list, and a count takes one number.

    Attributes:
        field: The observation field.
        kind: Whether it takes a list value, a number or a species.
        several_values: Whether it takes several values at once (D-688).
        values: Every value of its list (A65), retired ones included.
        people_values: The values whose Camtrap DP term is a person or a vehicle (D-966).
    """

    field: ObservationFieldId
    kind: FieldKind
    several_values: bool
    values: frozenset[FieldValueId]
    people_values: frozenset[FieldValueId]


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method; the answer's rules read the field's kind and values.
class FieldOfASequence:
    """One observation field of one sequence.

    The field covers one track when it is answered per animal. Example: the species of ST03_R1-0437,
    track 1.

    The consensus rule derives the state attributes from the answers (D-235). The last four
    attributes come from the field's observation field (A82), because an answer to the field of a
    sequence follows the rules of its observation field.

    Attributes:
        id: Its identifier, which derives from the sequence, the field and the track.
        field: The observation field (A82).
        track: The track it covers, or None for a field of the whole sequence (A83).
        kind: Whether the observation field takes a list value, a number or a species.
        several_values: Whether the observation field takes several values at once (D-688).
        values: Every value of the observation field's list (A65), retired ones included.
        people_values: The values whose Camtrap DP term is a person or a vehicle (D-966).
        proposals: The proposals that models made on this field (A80), which only accept_proposals
            reads; a service fills them when it reads the field for that act.
        holders: Who may answer the field and who answered, flagged, locked or holds it, which a
            service fills when it reads the field for the acts of an expert (UC-16, UC-19); None
            while nobody read them, so a method that needs them refuses to guess.
    """

    state: FieldState
    final_kind: FinalKind | None
    final_number: float | None
    lead: float
    answers_still_needed: int
    needs_another_expert: bool
    final_under_waiver: bool
    names_sensitive_species: bool
    disputed_blank: bool
    sequence: SequenceId
    shown_by: frozenset[PersonId]
    id: FieldOfASequenceId
    field: ObservationFieldId
    track: TrackId | None
    kind: FieldKind
    several_values: bool
    values: frozenset[FieldValueId]
    people_values: frozenset[FieldValueId]
    proposals: "tuple[Proposal, ...]" = ()
    holders: "FieldHolders | None" = None

    def _read_holders(self) -> "FieldHolders":
        # An unread field says «nobody holds or answered it» only by accident, so the methods that
        # need the holders refuse a field that nobody read them for (C7 of D-1066).
        if self.holders is None:
            message = f"field {self.id} was read without who answered or holds it"
            raise ValueError(message)
        return self.holders

    def read_values(
        self, field_answers: tuple[FieldAnswer, ...]
    ) -> tuple[frozenset[FieldValueId], float | None]:
        """Read what the field answers give: the values of a list, or the number of a number field.

        A list value travels as the text of the value's identifier, and a number as its decimal
        text, since one text field carries both (FieldAnswer.value).

        Args:
            field_answers: The field answers of kind value.

        Returns:
            The values chosen and None, or no value and the number.

        Raises:
            InvalidInputError: When a value is missing or is no identifier or number.
            UnknownIdentifierError: When a value is none of the field's values.
        """
        texts = [given.value for given in field_answers]
        if any(text is None for text in texts):
            message = f"an answer to field {self.field} of kind value gives no value"
            raise InvalidInputError(_ANSWER_INPUT, message)
        try:
            if self.kind is FieldKind.NUMBER:
                (number,) = (float(str(text)) for text in texts)
                return frozenset(), number
            chosen = frozenset(FieldValueId(uuid.UUID(str(text))) for text in texts)
        except ValueError as broken:
            message = f"an answer to field {self.field} gives a value it cannot read"
            raise InvalidInputError(_ANSWER_INPUT, message) from broken
        if not chosen <= self.values:
            message = f"an answer names a value that field {self.field} does not list"
            raise UnknownIdentifierError(message)
        return chosen, None

    def write_doubt(
        self, annotator: PersonId, doubt_text: str | None, new_answer: Answer
    ) -> "Message":
        """Write the doubt that opens the conversation of a flagged field (UC-02 V4.2).

        Steps that call it: record_sequence_answers 14.

        Args:
            annotator: The annotator who flags the field.
            doubt_text: Her doubt in her own words, or None for the ready text.
            new_answer: Her answer, which the doubt flags.

        Returns:
            The message, written at the answer's time in the role of annotator.
        """
        text = READY_DOUBT if doubt_text is None or not doubt_text.strip() else doubt_text
        return Message.create(
            self,
            annotator,
            new_answer.classification_timestamp,
            Role.ANNOTATOR,
            text,
            flagged_answer=new_answer,
        )

    def proposals_taken(self, acceptance: ProposalAcceptance) -> "set[Proposal]":
        """Give the proposals on this field that the acceptance takes (UC-02 V5.3, E6.2).

        One value takes the proposals that name it on its animal and field, from the model the
        acceptance names or from every model when it names none. The three wider scopes take every
        proposal of a field that its proposals agree on and none of a field where two proposals
        of a field of one value differ: where two models disagree, no acceptance of several values
        takes either, and she picks one herself (UC-02 E6.1). A field of several values holds no
        disagreement, since each value votes on its own (D-688).

        Steps that call it: accept_proposals 4.

        Args:
            acceptance: What she accepts.

        Returns:
            The proposals of this field that the acceptance takes, none when it names another
            animal or field or when the proposals disagree.

        Raises:
            InvalidInputError: When the acceptance lacks the part that its scope reads, which
                breaks P3: the screen offers each scope with what it needs.
        """
        scope = acceptance.scope
        needs = {
            AcceptanceScope.ONE_VALUE: (acceptance.value, acceptance.field),
            AcceptanceScope.ANIMAL_VALUES: (acceptance.track,),
            AcceptanceScope.FIELD_FOR_ALL_ANIMALS: (acceptance.field,),
            AcceptanceScope.AGREED_VALUES: (),
        }[scope]
        if any(part is None for part in needs):
            message = f"an acceptance of scope {scope.value} lacks the part that the scope reads"
            raise InvalidInputError(_ACCEPTANCE_INPUT, message)
        if scope is AcceptanceScope.ONE_VALUE:
            if acceptance.track != self.track or acceptance.field != self.field:
                return set()
            return {
                p
                for p in self.proposals
                if _names(p, str(acceptance.value))
                and (acceptance.model is None or p.proposed_by == acceptance.model)
            }
        if scope is AcceptanceScope.ANIMAL_VALUES and acceptance.track != self.track:
            return set()
        if scope is AcceptanceScope.FIELD_FOR_ALL_ANIMALS and acceptance.field != self.field:
            return set()
        agreed = (
            self.several_values or len({(p.values, p.number_value) for p in self.proposals}) <= 1
        )
        return set(self.proposals) if agreed else set()

    def can_be_answered_by(self, reading: PersonReading) -> bool:
        """Tell whether a person with this reading may still answer the field.

        An active expert answers a Final field and one that is not. An active specialist answers
        only a field that is not Final, since a specialist never corrects a Final field (UC-16 V9,
        UC-18 E6). Her reading holds the roles in force now, so a person whose role or access ended
        answers nothing (UC-16 E7). ``admits`` tells whether a restricted field lets her see it.

        Steps that call it: record_answer 4.

        Args:
            reading: Her status and the roles she holds in force now.

        Returns:
            True when she may answer.
        """
        if reading.status is not PersonStatus.ACTIVE:
            return False
        roles = reading.roles_in_force
        return Role.EXPERT in roles or (
            Role.SPECIALIST in roles and self.state is not FieldState.FINAL
        )

    def admits(self, roles: frozenset[Role]) -> bool:
        """Tell whether a person with these roles may see and answer the field (D-955).

        Example: a field kept to the coordinators admits no expert who is not a coordinator too.

        Args:
            roles: The roles she holds in force now.

        Returns:
            True for every role on an open field, and for the admitted roles on a restricted one.

        Raises:
            ValueError: When the field was read without its holders.
        """
        return may_answer(self._read_holders().readers, roles)

    def has_closed_answer_by(self, member: PersonId) -> bool:
        """Tell whether she answered the field through work that ended, or through none.

        She may change such an answer no more (UC-18 E5).

        Args:
            member: The person.

        Returns:
            True when an answer of hers on the field came through an assignment that no longer runs
            or was a correction.

        Raises:
            ValueError: When the field was read without its holders.
        """
        return member in self._read_holders().closed_answerers

    def has_locked_answer_by(self, member: PersonId) -> bool:
        """Tell whether she answered the field and saw the earlier answers, so her answer is locked.

        A changed answer would count the evidence of the earlier answers twice (UC-16 V12, D-737).

        Steps that call it: record_answer 6.

        Args:
            member: The person who answers.

        Returns:
            True when an answer of hers on this field is locked.

        Raises:
            ValueError: When the field was read without its holders, which the service fills for
                the acts of an expert.
        """
        return member in self._read_holders().locked_by

    def save_answer(
        self,
        member: PersonId,
        answer: dtos.Answer,
        her_open: Assignment | None,
        *,
        made_at: dt.datetime,
    ) -> Answer:
        """Create her answer on this field from what she gave, for the assignment she works.

        An expert's correction comes through no assignment (I-19), so ``her_open`` is None.

        The answer is a value, not visible or unknown. A list field reads the value that she
        chose, and a number field reads the count. The field never takes both (UC-16 main.3, V2,
        V3).

        Steps that call it: record_answer 8.

        Args:
            member: The expert or specialist who answers.
            answer: What she gave for the field.
            her_open: The open assignment through which she holds the field, or None for a
                correction.
            made_at: The trusted time of the answer (D-371).

        Returns:
            The answer, which counts at her weight once its record arrives.

        Raises:
            InvalidInputError: When a value, or a count, is missing, or the field takes the
                other. The screen offers no such answer, so the caller broke P3.
            UnknownIdentifierError: When the value is none of the field's values, which breaks P3.
        """
        given = FieldAnswer(
            field=self.field,
            kind=answer.kind,
            value=self._given_value(answer),
            doubt=None,
            origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
            model=None,
        )
        return Answer.create(
            self,
            member,
            None if her_open is None else her_open.id,
            made_at,
            field_answers=(given,),
            comment=answer.comment,
            time_taken=None,
        )

    def _given_value(self, answer: dtos.Answer) -> str | None:
        # A list field takes the value that she chose and a number field takes the count, so a
        # value on a number field or a count on a list field says the screen asked the wrong
        # question (UC-16 main.3).
        if answer.kind is not AnswerKind.VALUE:
            return None
        number = self.kind is FieldKind.NUMBER
        given = answer.count if number else answer.value
        wrong = answer.value if number else answer.count
        if given is None or wrong is not None:
            asked = "a count" if number else "a value"
            message = f"field {self.id} takes {asked} and no other part of an answer"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return str(given)

    def held_by(self, member: PersonId) -> bool:
        """Tell whether she holds the field now, in a review batch or by an escalation.

        An assignment that was closed holds nothing, and neither does a review batch that stopped
        holding the field (UC-19 E4).

        Steps that call it: escalate_fields 3.

        Args:
            member: The expert who may escalate it.

        Returns:
            True when she holds it through an open assignment.

        Raises:
            ValueError: When the field was read without its holders, which the service fills for
                the acts of an expert.
        """
        return member in self._read_holders().escalated_to or self.in_review_batch_of(member)

    def in_review_batch_of(self, member: PersonId) -> bool:
        """Tell whether the review batch of her open assignment holds the field.

        A field that was escalated to her is held through no review batch, and she may hold it
        through both (UC-19 main.2). A take whose record has not arrived counts here too, so
        record_answer can refuse a correction while her take waits (UC-01 E9).

        Steps that call it: escalate_fields 11 and record_answer 5.

        Args:
            member: The expert who may escalate or correct it.

        Returns:
            True when one of her open assignments holds the field in its review batch.

        Raises:
            ValueError: When the field was read without its holders, which the service fills for
                the acts of an expert.
        """
        return any(person == member for person, _ in self._read_holders().review_holds)

    def refusal_for(self, holder: PersonId, reading: PersonReading) -> RefusalReason | None:
        """Give the reason why a person cannot receive the field, or None when she can.

        The reasons come in this order: she is inactive, she lacks the expert and specialist roles,
        her roles may not read the field, she flagged it, she answered it (UC-19 E1, E6, D-955).

        Steps that call it: escalate_fields 4 and list_refused_fields 3.

        Args:
            holder: The person who would receive it.
            reading: Her status and the roles she holds in force now.

        Returns:
            The first reason that applies, or None.

        Raises:
            ValueError: When the field was read without its holders, which the service fills for
                the acts of an expert.
        """
        roles = reading.roles_in_force
        holders = self._read_holders()
        reasons = (
            (reading.status is not PersonStatus.ACTIVE, RefusalReason.PERSON_INACTIVE),
            (
                Role.EXPERT not in roles and Role.SPECIALIST not in roles,
                RefusalReason.ROLE_MISSING,
            ),
            (not may_answer(holders.readers, roles), RefusalReason.FIELD_NOT_VISIBLE),
            (holder in holders.flaggers, RefusalReason.ALREADY_FLAGGED),
            (holder in holders.answerers, RefusalReason.ALREADY_ANSWERED),
        )
        return next((reason for applies, reason in reasons if applies), None)

    def raise_doubt(
        self,
        member: PersonId,
        doubt: Doubt,
        new_escalation: "Escalation | None",
        *,
        written_at: dt.datetime,
    ) -> "Message":
        """Write her doubt into this field's conversation, as an expert.

        The message explains the escalation to the person who receives it. It keeps her words as
        she gave them, or no text when she gave none (UC-19 main.1).

        Steps that call it: escalate_fields 9.

        Args:
            member: The expert who escalates.
            doubt: Her doubt, whose reason an escalation leaves empty.
            new_escalation: The escalation that the message explains, or None when she names
                nobody.
            written_at: The trusted time of the writing (D-371).

        Returns:
            The message.
        """
        return Message.create(
            self, member, written_at, Role.EXPERT, doubt.text, escalation=new_escalation
        )

    def end_hold(self, member: PersonId, ended_at: dt.datetime) -> "HeldField":
        """End the holding of this field by her review batch, so the field leaves her batch.

        Steps that call it: escalate_fields 11.

        Args:
            member: The expert who holds the field in a review batch.
            ended_at: The trusted time of the act.

        Returns:
            The holding with its period ended.

        Raises:
            LookupError: When she holds the field in no review batch, which breaks the guard of
                step 11.
            ValueError: When the field was read without its holders.
        """
        for person, holding in self._read_holders().review_holds:
            if person == member:
                return holding.ended(ended_at)
        message = f"person {member} holds field {self.id} in no review batch"
        raise LookupError(message)

    def reading_barrier_for(
        self, person: PersonId, reading: PersonReading
    ) -> NotReadableBecause | None:
        """Tell why a person cannot read the messages about this field, or None when she can.

        The barriers come in this order, and the first that applies is the one given:

        1. She is inactive or holds no role in force now, so she reads nothing.
        2. The field is restricted and her roles are not among those it admits (D-955).
        3. By her highest role: a coordinator or an expert reads (an expert reads the messages
           once she has answered the field, which the notice of the addressee tells, not a
           barrier); a specialist reads a field escalated to her or held in a review batch she
           is named on (D-270, D-504); an annotator reads only the field she flagged, once every
           row she flagged is Final (D-275, D-717); an ML practitioner never reads.

        Steps that call it: write_message 4 and get_reading_barrier 3.

        Args:
            person: The person who would read.
            reading: Her status and the roles she holds in force now.

        Returns:
            The first barrier, or None when she may read.

        Raises:
            ValueError: When the field was read without its holders.
        """
        roles = reading.roles_in_force
        if reading.status is not PersonStatus.ACTIVE or not roles:
            return NotReadableBecause.INACTIVE_OR_ACCESS_ENDED
        holders = self._read_holders()
        if not may_answer(holders.readers, roles):
            return NotReadableBecause.RESTRICTED_FIELD_NOT_SEEN
        if Role.COORDINATOR in roles or Role.EXPERT in roles:
            return None
        if Role.SPECIALIST in roles:
            named = person in holders.escalated_to or any(
                holder == person for holder, _ in holders.review_holds
            )
            return None if named else NotReadableBecause.SPECIALIST_NOT_ESCALATED_OR_NAMED
        if Role.ANNOTATOR in roles:
            # The rows she flagged decide, since she may still answer a flagged animal whose row
            # is Open while another animal's row is Final (D-717).
            return (
                None
                if person in holders.final_flaggers
                else NotReadableBecause.ANNOTATOR_READS_ONLY_FLAGGED_FINAL_FIELD
            )
        return NotReadableBecause.ML_PRACTITIONER_NEVER_READS

    def role_writing(self, author: PersonId, reading: PersonReading) -> Role:
        """Give the role she writes a message in, which the message keeps (C55.authorRole).

        A person who answered the field reads it as an expert or a specialist does, so she writes
        in that role; any other writes in the highest of her conversation roles, a coordinator
        first (D-275, D-934).

        Steps that call it: write_message 6.

        Args:
            author: The person who writes.
            reading: Her status and the roles she holds in force now.

        Returns:
            The role.

        Raises:
            InvalidInputError: When she holds none of the roles that write in a conversation,
                which the one point that refuses an act outside a role stops before the call
                (D-190, UC-45 pre).
            ValueError: When the field was read without its holders.
        """
        roles = reading.roles_in_force
        answered = author in self._read_holders().answerers
        order: tuple[Role, ...] = (Role.EXPERT, Role.SPECIALIST) if answered else ()
        for each in (*order, Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST):
            if each in roles:
                return each
        message = f"person {author} holds no role that writes in a conversation"
        raise InvalidInputError(_AUTHOR_INPUT, message)

    def write(
        self,
        author: PersonId,
        draft: MessageDraft,
        reading: PersonReading,
        written_at: dt.datetime,
    ) -> "Message":
        """Write a message about this field, signed and dated, in the role she holds for it.

        Steps that call it: write_message 6.

        Args:
            author: The person who writes.
            draft: What she wrote: the field is this one, and the draft names the person, the
                message and the medium it concerns.
            reading: Her status and the roles she holds in force now.
            written_at: The trusted time of the writing (D-371).

        Returns:
            The message.

        Raises:
            InvalidInputError: When she holds no role that writes in a conversation.
            ValueError: When the field was read without its holders.
        """
        return Message.create(
            self,
            author,
            written_at,
            self.role_writing(author, reading),
            draft.text,
            addressed_to=draft.addressed_to,
            replies_to=draft.reply_to,
            points_to=None if draft.reference is None else draft.reference.medium,
            instant=None if draft.reference is None else draft.reference.instant,
        )

    def refuse_unless_hidden_from(self, coordinator: PersonId) -> None:
        """Refuse a choice to read the messages of a field that she can already read.

        Only open_field_messages calls it, so that open_for stays free for the three acts that
        show the answers of a field (C10 of D-1066).

        Steps that call it: open_field_messages 3.

        Args:
            coordinator: The coordinator who chooses.

        Raises:
            InvalidInputError: When the field is Final or she showed it before, because the caller
                broke P4: the messages about a Final field are visible without this act, and the
                screen offers the choice only for a hidden field (UC-45 V8.1, V8.2).
        """
        if self.state is FieldState.FINAL or self.was_shown_by(coordinator):
            message = f"field {self.id} is Final or already shown to {coordinator}"
            raise InvalidInputError(_FIELD_INPUT, message)

    def was_shown_by(self, coordinator: PersonId) -> bool:
        """Tell whether the coordinator already showed the answers of this field on purpose.

        Steps that call it: open_field_answers 3, open_sequence_answers 3 and
        open_field_disagreements 4, which skip such a field (A91).

        Args:
            coordinator: The coordinator.

        Returns:
            True when she is among the people who showed it.
        """
        return coordinator in self.shown_by

    def open_for(
        self, coordinator: PersonId, shown_at: dt.datetime, *, closes_answers: bool = False
    ) -> "ShownField":
        """Record that the coordinator chose to read this field's answers or messages early.

        The design reads the trusted time inside this step. A domain class reads no clock, so the
        service reads it once for the whole act and passes it here (D-371).

        Steps that call it: open_field_messages 3, open_field_answers 3, open_sequence_answers 3 and
        open_field_disagreements 4.

        Args:
            coordinator: The coordinator who shows the answers.
            shown_at: The trusted time of the act.
            closes_answers: Whether she shows the whole sequence, which closes her answers on it
                (D-1018).

        Returns:
            The shown field.

        Raises:
            ValueError: When she already showed this field, because the act gives one shown field
                to each field she opens and a second one would add no fact (C9 of D-1066).
        """
        if self.was_shown_by(coordinator):
            message = f"coordinator {coordinator} already showed the answers of field {self.id}"
            raise ValueError(message)
        return ShownField.create(self, coordinator, shown_at, closes_answers=closes_answers)

    def enter_review_queue(
        self, expert: PersonId, doubt: Doubt, *, entered_at: dt.datetime
    ) -> "tuple[ReviewQueueEntry, Message | None]":
        """Send the field to the review queue, with the doubt as a message when she wrote one.

        An expert's doubt from an analysis sends the field to the other experts, and her words
        join the field's conversation (UC-21 V16, D-1014).

        Steps that call it: doubt_field 3.

        Args:
            expert: The expert who doubts the answer behind her figure.
            doubt: Her doubt; the reason is the doubt from an analysis whatever it says, since the
                record's type gives it.
            entered_at: The trusted time of the act, which the service reads once (D-371).

        Returns:
            The queue entry, and the message that keeps her words, or None when she wrote none.
        """
        entry = ReviewQueueEntry.create(self.id, expert, made_at=entered_at)
        if doubt.text is None:
            return entry, None
        return entry, Message.create(self, expert, entered_at, Role.EXPERT, doubt.text)

    def summarise_need(self) -> FieldNeed:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_field_needs 3.
        """
        raise NotImplementedError

    def answered_by(self, member: PersonId) -> bool:
        """Tell whether she answered the field, on any row of it (UC-45 V1.1, D-275).

        An answer that a coordinator discarded counts as none (D-521).

        Steps that call it: get_addressee_notice 3.

        Args:
            member: The person.

        Returns:
            True when an answer of hers stands on the field.

        Raises:
            ValueError: When the field was read without its holders.
        """
        return member in self._read_holders().answerers

    def conversation_holders(self) -> "FieldHolders":
        """Give who may read the field and who answered or holds it, which a conversation reads.

        Returns:
            The holders.

        Raises:
            ValueError: When the field was read without them.
        """
        return self._read_holders()

    def describe(self, member: PersonId) -> SequenceUnderReview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_adjacent_doubtful_field 4 and get_next_doubtful_field 4.
        """
        raise NotImplementedError

    def answered_view(self, member: PersonId) -> AnsweredFieldView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answered_field 3.
        """
        raise NotImplementedError

    def outcome_for(self, member: PersonId) -> FieldOutcome:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_answered_field 3.1 and get_field_outcome 3.
        """
        raise NotImplementedError

    def describe_blank(self) -> BlankUnderSweep:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_next_blank 4.
        """
        raise NotImplementedError

    def answer_lock_for(self, member: PersonId) -> AnswerLock:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answer_lock 3.
        """
        raise NotImplementedError

    def rule_violations(self, member: PersonId, answer: Answer) -> list[BrokenRule]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_broken_consistency_rules 3.
        """
        raise NotImplementedError

    def answer_place(self) -> AnswerPlace:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answer_place 3.
        """
        raise NotImplementedError

    def answer_views(self) -> list[AnswerView]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_answers_on_field 3.
        """
        raise NotImplementedError

    def escalated_field(self, member: PersonId) -> EscalatedField:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_escalation_outcome 3.
        """
        raise NotImplementedError

    def held_by_open_batch(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_review_queue 3.1.
        """
        raise NotImplementedError

    def message_rows(self) -> list[ConversationMessage]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_conversation_messages 3.
        """
        raise NotImplementedError

    def leading_and_final_values(self) -> tuple[object, ...]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_person_answers 3.1.
        """
        raise NotImplementedError

    def standing(self) -> FieldStanding:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_field_standing 3.
        """
        raise NotImplementedError

    def blank_answers(self) -> list[Answer]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: restrict_observation_field 8.1.
        """
        raise NotImplementedError

    def get_final_species(self) -> "set[Species]":
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: record_individual_answer 9 and list_scope_species 4.
        """
        raise NotImplementedError

    def add_answer(  # pylint: disable=too-many-arguments  # The act's time joins the diagram's four parts.
        self,
        member: PersonId,
        answer: IndividualAnswer,
        assignment: AssignmentId,
        named_individual: IndividualId | None,
        *,
        made_at: dt.datetime,
    ) -> Answer:
        """Create her answer on this individual field: an individual, a new one or none.

        A not identifiable answer is an unknown, which an expert's vote counts like a value (UC-48
        V2, D-748). The answer carries the individual that it names, the views that she picked and
        the flank that she marked on each view.

        Steps that call it: record_individual_answer 12.

        Args:
            member: The expert or specialist who answers.
            answer: What she gave: the kind of answer, its individual, its views and their flanks.
            assignment: The assignment she works the field through.
            named_individual: The catalogue individual or the proposed one that the answer names;
                None for not identifiable.
            made_at: The trusted time of the answer (D-371).

        Returns:
            The answer, which counts once its record arrives.

        Raises:
            InvalidInputError: When the parts of the answer do not fit its kind, or a view that she
                picked lacks its flank, which breaks P6 or P7.
        """
        refuse_unfit_individual_answer(answer)
        return Answer(
            id=ObservationId(new_record_id(made_at)),
            sequence=self.sequence,
            field_of_a_sequence=self.id,
            field=self.field,
            track=self.track,
            classified_by=member,
            assignment=assignment,
            classification_timestamp=made_at,
            answer_kind=(
                AnswerKind.UNKNOWN
                if answer.kind is IndividualAnswerKind.NOT_IDENTIFIABLE
                else AnswerKind.VALUE
            ),
            values=frozenset(),
            number_value=None,
            comment=None,
            time_taken=None,
            accepted_from=frozenset(),
            holds_people=False,
            named_individual=named_individual,
            picked_views=answer.views,
            view_flanks=answer.flanks,
        )

    record_type: ClassVar[str] = "FieldOfASequence"

    @classmethod
    def create(cls, track: Track | None, sequence: SequenceId, rules: AnswerRules) -> Self:
        """Create the field of a sequence that covers a track, or all of it, with no answer yet.

        The identifier derives from the sequence, the observation field and the track, so two
        people who answer one track before an exchange create one field (I-24, D-1114).

        Steps that call it: place_box 10.1 and give_stretch 11.1.

        Args:
            track: The track that the field covers, or None for the whole sequence, whose type
                of observation a blank answers (UC-02 main.3).
            sequence: The sequence.
            rules: The observation field, with what it lets an answer hold.

        Returns:
            The field of the sequence, Unannotated until an answer counts on it.
        """
        covered = None if track is None else track.id
        return cls(
            state=FieldState.UNANNOTATED,
            final_kind=None,
            final_number=None,
            lead=0.0,
            answers_still_needed=0,
            needs_another_expert=False,
            final_under_waiver=False,
            names_sensitive_species=False,
            disputed_blank=False,
            sequence=sequence,
            shown_by=frozenset(),
            id=field_identifier(sequence, rules.field, covered),
            field=rules.field,
            track=covered,
            kind=rules.kind,
            several_values=rules.several_values,
            values=rules.values,
            people_values=rules.people_values,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the field of the sequence as the body of its record.

        Returns:
            Its sequence, observation field and track as JSON values.
        """
        return {
            "sequence": str(self.sequence),
            "field": str(self.field),
            "track": None if self.track is None else str(self.track),
        }

    def place_box(  # pylint: disable=too-many-arguments  # The diagram's three parameters, her answer and the time.
        self,
        annotator: PersonId,
        assignment: "BatchAssignment",
        placement: BoxPlacement,
        *,
        her_answer: Answer | None,
        made_at: dt.datetime,
    ) -> tuple[Answer | None, "BoundingBox"]:
        """Place her box on a frame of this field's track, in her answer or in one it opens.

        The field holds no answers in this code, so the service passes her current answer, which
        it read. Only the service holds the computer's key, so it writes the records.

        Steps that call it: place_box 11, place_box 12 and place_box 13.

        Args:
            annotator: The annotator.
            assignment: The assignment that an answer it opens comes through (I-19).
            placement: The frame and the rectangle.
            her_answer: Her current answer on this field, or None when she has none yet.
            made_at: The trusted time of the act.

        Returns:
            The answer that the box opened, or None when she had one, and the new box.
        """
        opened = None
        if her_answer is None:
            opened = her_answer = self.open_answer(annotator, assignment, made_at=made_at)
        new_box = her_answer.draw_box(
            placement.frame.medium,
            placement.box,
            BoxKind.PLACED,
            instant=placement.frame.instant,
            made_at=made_at,
        )
        return opened, new_box

    def remove_answers(self, annotator: PersonId) -> "list[RemovalRecord]":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: delete_boxes 7.1.
        """
        raise NotImplementedError

    def open_answer(
        self, annotator: PersonId, assignment: "BatchAssignment", *, made_at: dt.datetime
    ) -> Answer:
        """Open her answer on this field, with no value yet, to hold the boxes she gives it.

        A label always belongs to a box (UC-02 V1.6), so her first box on an animal opens the
        answer, and she gives its value later (UC-02 V7.4).

        Steps that call it: place_box 11 and place_box 12 through place_box, where the sequence
        diagram gives the opening to Answer.create (11.2 and 12.2); give_stretch 12, give_stretch
        13 and join_tracks 9.

        Args:
            annotator: The annotator.
            assignment: The assignment the answer comes through (I-19).
            made_at: The trusted time of the act.

        Returns:
            The answer, of kind value with no value chosen.
        """
        return Answer(
            id=ObservationId(new_record_id(made_at)),
            sequence=self.sequence,
            field_of_a_sequence=self.id,
            field=self.field,
            track=self.track,
            classified_by=annotator,
            assignment=assignment.id,
            classification_timestamp=made_at,
            answer_kind=AnswerKind.VALUE,
            values=frozenset(),
            number_value=None,
            comment=None,
            time_taken=None,
            accepted_from=frozenset(),
            holds_people=False,
        )

    def take_answer(
        self, answer: Answer, assignment: "BatchAssignment", *, made_at: dt.datetime
    ) -> Answer:
        """Record on this field her answer from the animal that she joins to this field's track.

        Of two animals she joins, the first keeps her label, or takes the other's when she gave
        it none (UC-02 V7.4, D-442). The new answer therefore keeps the kind, the values, the
        number, the comment and the time on screen of the answer it copies.

        Steps that call it: join_tracks.

        Args:
            answer: Her answer on the same observation field of the other animal.
            assignment: The assignment that the new answer comes through (I-19).
            made_at: The trusted time of the act.

        Returns:
            The new answer on this field.

        Raises:
            InvalidInputError: When the answer belongs to another observation field.
        """
        if answer.field != self.field:
            message = f"an answer to field {answer.field} cannot pass to field {self.field}"
            raise InvalidInputError(_ANSWER_INPUT, message)
        return replace(
            answer,
            id=ObservationId(new_record_id(made_at)),
            sequence=self.sequence,
            field_of_a_sequence=self.id,
            track=self.track,
            assignment=assignment.id,
            classification_timestamp=made_at,
        )

    def answers_of(self, annotator: PersonId) -> list[FieldAnswer]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_tracks 3.3.
        """
        raise NotImplementedError

    def get_sequence(self) -> SequenceId:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_people_and_vehicles 3.
        """
        raise NotImplementedError

    def answer_points(self, scope: ExportScope, taxon_rank: TaxonRank | None) -> list[AnswerPoint]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_agreement_figures 4.
        """
        raise NotImplementedError

    def disagreement(self, taxon_rank: TaxonRank | None) -> DisagreeingSequence:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_field_disagreements 4.
        """
        raise NotImplementedError

    def get_state(self) -> FieldState:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_sequence_listing 6.
        """
        raise NotImplementedError

    def best_proposal(self) -> ProposalSummary:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_sequence_listing 7.
        """
        raise NotImplementedError

    def view(self, coordinator: PersonId) -> FieldView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_sequence_view 5.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class AnnotationBatch(Batch):
    """A batch of whole sequences, each asked the observation fields the coordinator chose.

    A kind of Batch whose method count_sequences_left takes another signature; point O9 of
    docs/code-layout.md gives the decision (C11 of D-1066).
    """

    blind: bool
    held_off_offer: bool
    priority: int | None
    sequences: set[SequenceId]
    asked_fields: frozenset[ObservationFieldId]
    lock: PartitionLockId

    record_type: ClassVar[str] = "AnnotationBatch"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A batch has these parts.
        self,
        identifier: BatchId,
        code: BatchCode,
        survey: SurveyId | None,
        difficulty: BatchDifficulty,
        *,
        blind: bool,
        asked_fields: frozenset[ObservationFieldId],
        lock: PartitionLockId,
        cut_from: PrioritisedSetId | None = None,
    ) -> None:
        """Start an annotation batch that asks the given fields and holds no sequence yet.

        Args:
            identifier: The batch's identifier.
            code: The batch's readable code.
            survey: The survey of the batch.
            difficulty: The class of the estimate that the proposal showed.
            blind: Whether the batch hides the earlier answers and the proposals (UC-06 V7).
            asked_fields: The fields the batch asks, at least one (UC-06 postcondition).
            lock: The lock that the coordinator held when she accepted; a batch counts only
                while that lock held (UC-06 main.4, D-370).
            cut_from: The released set that the batch was cut from, which the cut ends (D-868).

        Raises:
            ValueError: When no field is asked. A batch that asks nothing has no work to give,
                so its constructor refuses it (C9 of D-1066).
        """
        if not asked_fields:
            message = "an annotation batch asks at least one observation field (UC-06)"
            raise ValueError(message)
        super().__init__(identifier, code, survey, difficulty, kind=BatchKind.ANNOTATION)
        self.blind = blind
        self.held_off_offer = False
        self.priority = None
        self.sequences = set()
        self.asked_fields = asked_fields
        self.lock = lock
        self.cut_from = cut_from

    @classmethod
    def create(
        cls,
        p: ProposedBatch,
        *,
        identifier: BatchId,
        code: BatchCode,
        lock: PartitionLockId,
        cut_from: PrioritisedSetId | None = None,
    ) -> Self:
        """Create the annotation batch of a proposed batch, with its fields and no sequence yet.

        The batch takes the difficulty class of the estimate. The proposal carries no marker for
        a difficulty that the coordinator overrode, so the override stays empty (Q5 of
        accept_partition; docs/design/annotation.md says why).

        Steps that call it: accept_partition 4 and change_batch 3.

        Args:
            p: The proposed batch, of the annotation kind.
            identifier: The identifier of the batch's record.
            code: The batch's readable code.
            lock: The lock the coordinator holds.
            cut_from: The released set that the cut takes the batch from, if any (D-868).

        Returns:
            The new batch.

        Raises:
            ValueError: When the proposed batch is a review batch, asks no field or has a
                difficulty outside 0 to 1.
        """
        if p.kind is not BatchKind.ANNOTATION:
            message = f"proposed batch {p.key} is a {p.kind} batch, not an annotation batch"
            raise ValueError(message)
        return cls(
            identifier,
            code,
            p.survey,
            difficulty_class(p.difficulty),
            blind=p.blind,
            asked_fields=p.fields,
            lock=lock,
            cut_from=cut_from,
        )

    def admit_sequences(
        self, p: ProposedBatch, *, made_at: dt.datetime, ranks: Mapping[SequenceId, int]
    ) -> "list[BatchMembership]":
        """Admit each sequence of the proposed batch, each from the moment the batch is made.

        The proposal carries no rank, so the caller reads each rank from the set that the
        coordinator's lock names (Q10 of accept_partition, UC-06 V3.2).

        Steps that call it: accept_partition 5 and change_batch 4.

        Args:
            p: The proposed batch whose sequences the batch holds.
            made_at: The trusted time at which the memberships start; the batch's own record
                gives it.
            ranks: The rank of each sequence cut from a prioritised set; empty for any other level.

        Returns:
            One membership for each sequence, in the proposal's order.

        Raises:
            ValueError: When the proposal holds no sequence, or names one twice, since a batch
                holds a sequence once and never stays empty (UC-06 V1).
        """
        return self.admit(p.sequences, made_at=made_at, label=p.key, ranks=ranks)

    def admit(
        self,
        sequences: tuple[SequenceId, ...],
        *,
        made_at: dt.datetime,
        label: str,
        ranks: Mapping[SequenceId, int] | None = None,
    ) -> "list[BatchMembership]":
        """Admit each given sequence, each from the moment the batch is made.

        A change that splits, merges or moves batches admits the sequences of the batches it
        reshapes and keeps the rank of each one cut from a prioritised set (UC-06 V3.2, V9.4).

        Steps that call it: accept_partition 5, change_batch 4.

        Args:
            sequences: The sequences the batch holds, in order.
            made_at: The trusted time at which the memberships start.
            label: What names the cut in an error message.
            ranks: The rank of each sequence cut from a prioritised set, when it has one.

        Returns:
            One membership for each sequence, in the given order.

        Raises:
            ValueError: When no sequence is given, or one is named twice, since a batch holds a
                sequence once and never stays empty (UC-06 V1).
        """
        if not sequences:
            message = f"{label} holds no sequence, and a batch is never empty"
            raise ValueError(message)
        if len(set(sequences)) != len(sequences):
            message = f"{label} names a sequence twice"
            raise ValueError(message)
        known = {} if ranks is None else ranks
        memberships = [
            BatchMembership.create(self.id, sequence, Interval(made_at, None), known.get(sequence))
            for sequence in sequences
        ]
        self.sequences.update(sequences)
        return memberships

    def body(self) -> dict[str, JsonValue]:
        """Write the batch as the body of its record.

        Returns:
            The batch's fields as JSON values.
        """
        return {
            "code": self.code,
            "survey": None if self.survey is None else str(self.survey),
            "lock": str(self.lock),
            "blind": self.blind,
            "asked_fields": _sorted_ids(self.asked_fields),
            "computed_difficulty": self.computed_difficulty.value,
            **({} if self.cut_from is None else {"cut_from": str(self.cut_from)}),
        }

    def free(
        self,
        sequences: Collection[SequenceId],
        reason: str,
        *,
        freed_at: dt.datetime,
        memberships: Collection["BatchMembership"],
    ) -> "Freeing":
        """Free the given sequences, which the batch no longer holds from then on.

        The batch holds its memberships (A231), so it makes the freeing and ends them. The
        memberships come as an argument because the batch keeps only its set of sequences, and
        the service reads the rows. A sequence that nothing holds in the batch is no sequence to
        free.

        Steps that call it: change_batch 13.

        Args:
            sequences: The sequences that leave the batch, at least one.
            reason: The coordinator's reason.
            freed_at: The trusted time of the act.
            memberships: The batch's memberships, those that ended included.

        Returns:
            The freeing, which names each membership it ends.

        Raises:
            ValueError: When a sequence is not one that the batch holds, or none is given.
        """
        leaving = set(sequences)
        ending = {m for m in memberships if m.held and m.sequence in leaving}
        if not leaving or {m.sequence for m in ending} != leaving:
            message = f"batch {self.id} does not hold each of the {len(leaving)} sequences to free"
            raise ValueError(message)
        self.sequences -= leaving
        return Freeing.create(ending, freed_at, reason)

    def free_unanswered(  # pylint: disable=too-many-arguments  # The batch reads no clock and no rows, so the service passes them.
        self,
        reason: str,
        *,
        freed_at: dt.datetime,
        memberships: Collection["BatchMembership"],
        answered: Collection[SequenceId],
        open_assignments: Collection["BatchAssignment"],
    ) -> "Freed":
        """Free every sequence that nobody has answered in the batch; cancel it if none is left.

        An answer that reaches the cloud store later from an outbox does not count (UC-06 V8.2,
        UC-02 E10). When nobody answered any sequence, the freeing frees them all and cancels the
        batch, as a cancellation does, so each assignment that is Issued or Being worked closes
        as cancelled (UC-06 V6.2, V8.2). A batch that holds only unanswered sequences is not
        cancelled when an answered one left it before, such as one that its answers completed. The
        arrival of the freeing then makes it Complete (UC-06 V10.1).

        Steps that call it: free_unanswered_sequences 3.

        Args:
            reason: The coordinator's reason.
            freed_at: The trusted time of the act.
            memberships: The batch's memberships, those that ended included.
            answered: The sequences with an answer given in this batch, those that left it
                included.
            open_assignments: The assignments of the batch that are Issued or Being worked.

        Returns:
            The freeing, and whether the batch is cancelled with it and the closings that
            follow.

        Raises:
            ValueError: When every sequence of the batch has an answer, so none is left to free,
                or, when the batch is cancelled, an assignment is not open.
        """
        held = {m.sequence for m in memberships if m.held}
        unanswered = held - set(answered)
        if not unanswered:
            message = f"every sequence of batch {self.id} has an answer, so none is left to free"
            raise ValueError(message)
        freeing = self.free(unanswered, reason, freed_at=freed_at, memberships=memberships)
        if answered:
            return Freed(freeing, cancelled=False)
        self.mark_cancelled(reason)
        closings = tuple(a.close_as_cancelled(reason, freed_at) for a in open_assignments)
        return Freed(freeing, cancelled=True, closings=closings)

    def mark_cancelled(self, reason: str) -> Batch:
        """Keep the reason of the cancellation, as every batch does (C11 of D-1066).

        Steps that call it: free_unanswered_sequences 3.3.

        Args:
            reason: The coordinator's reason.

        Returns:
            The batch.
        """
        return super().mark_cancelled(reason)

    def release(self) -> "AnnotationBatch":
        """Put the batch back on the offer after a hand-back for a media problem held it off.

        The batch goes on offer again while it is not complete and a sequence of it has fewer
        people than its consensus rule needs (UC-07 V9.2).

        Steps that call it: release_batch 3.

        Returns:
            The batch, no longer held off the offer.
        """
        self.held_off_offer = False
        return self

    def version_body(self) -> dict[str, JsonValue]:
        """Write a later version of the batch as the body of its record.

        A change of the batch is a new record that supersedes the last one, so the body names
        the batch and carries the whole batch with the flag that the change sets (D-265, D-580).

        Returns:
            The batch's fields as JSON values, with its identifier and its hold off the offer.
        """
        return {**self.body(), "batch": str(self.id), "held_off_offer": self.held_off_offer}

    def is_night(self) -> bool:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_offer_counts 3.
        """
        raise NotImplementedError

    def carries_proposals(self) -> bool:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_offer_counts 4.
        """
        raise NotImplementedError

    def summarise_offer(
        self,
        annotator: PersonId,
        filter: BatchFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> BatchOffer:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_offered_batches 3.
        """
        raise NotImplementedError

    def count_sequences_left(  # pylint: disable=arguments-renamed  # The class diagram gives this kind its own signature.
        self,
        annotator: PersonId,
    ) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_offered_batches 3.1.
        """
        raise NotImplementedError

    def next_to_answer(self, annotator: PersonId) -> Sequence:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_next_sequence 3.
        """
        raise NotImplementedError

    def summarise_open_fields(self) -> OpenFieldsNotice:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_batches_with_open_fields 3.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class ReviewBatch(Batch):
    """A batch of doubtful fields that the coordinator cuts from the review queue.

    The cut follows a species group or a survey.

    A kind of Batch, which it can replace everywhere (C11 of D-1066).
    """

    is_experts_check: bool
    species_group: str | None
    cut_by: SpeciesGroupId | None
    lock: PartitionLockId

    record_type: ClassVar[str] = "ReviewBatch"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A batch has these parts.
        self,
        identifier: BatchId,
        code: BatchCode,
        survey: SurveyId | None,
        difficulty: BatchDifficulty,
        *,
        species_group: str | None,
        lock: PartitionLockId,
        cut_by: SpeciesGroupId | None = None,
    ) -> None:
        """Start a review batch that is not an experts' check and holds no field yet.

        Args:
            identifier: The batch's identifier.
            code: The batch's readable code.
            survey: The survey of the batch.
            difficulty: The class of the estimate that the proposal showed.
            species_group: The name of the species group the cut follows, or None.
            lock: The lock that the coordinator held when she accepted (D-370).
            cut_by: The species group that the batch shows, or None for a batch of no group (A110).
        """
        super().__init__(identifier, code, survey, difficulty, kind=BatchKind.REVIEW)
        self.is_experts_check = False
        self.species_group = species_group
        self.cut_by = cut_by
        self.lock = lock

    @classmethod
    def create(
        cls,
        p: ProposedBatch,
        *,
        identifier: BatchId,
        code: BatchCode,
        lock: PartitionLockId,
        cut_by: SpeciesGroupId | None = None,
    ) -> Self:
        """Create the review batch of a proposed batch, with no field held yet.

        Steps that call it: accept_partition 8 and change_batch 7.

        Args:
            p: The proposed batch, of the review kind.
            identifier: The identifier of the batch's record.
            code: The batch's readable code.
            lock: The lock the coordinator holds.
            cut_by: The species group that the proposal names, or None when no group has its name.

        Returns:
            The new batch.

        Raises:
            ValueError: When the proposed batch is an annotation batch or has a difficulty
                outside 0 to 1.
        """
        if p.kind is not BatchKind.REVIEW:
            message = f"proposed batch {p.key} is a {p.kind} batch, not a review batch"
            raise ValueError(message)
        return cls(
            identifier,
            code,
            p.survey,
            difficulty_class(p.difficulty),
            species_group=p.species_group,
            lock=lock,
            cut_by=cut_by,
        )

    def hold_fields(self, p: ProposedBatch, *, made_at: dt.datetime) -> "list[HeldField]":
        """Hold each doubtful field of the proposed batch, each from the moment the batch is made.

        Steps that call it: accept_partition 9 and change_batch 8.

        Args:
            p: The proposed batch whose doubtful fields the batch holds.
            made_at: The trusted time at which the holdings start; the batch's own record gives it.

        Returns:
            One held field for each doubtful field, in the proposal's order.

        Raises:
            ValueError: When the proposal holds no doubtful field or names one twice.
        """
        named = tuple((doubt.sequence, doubt.field) for doubt in p.doubtful_fields)
        return self.hold(named, made_at=made_at, label=f"proposed batch {p.key}")

    def hold(
        self,
        doubts: tuple[tuple[SequenceId, ObservationFieldId], ...],
        *,
        made_at: dt.datetime,
        label: str,
    ) -> "list[HeldField]":
        """Hold each given doubtful field, each from the moment the batch is made.

        Steps that call it: accept_partition 9 and change_batch 8.

        Args:
            doubts: The sequence and the field of each doubtful field, in order.
            made_at: The trusted time at which the holdings start.
            label: What names the cut in an error message.

        Returns:
            One held field for each doubtful field, in the given order.

        Raises:
            ValueError: When none is given or one is named twice.
        """
        if not doubts:
            message = f"{label} holds no doubtful field, and a batch is never empty"
            raise ValueError(message)
        if len(set(doubts)) != len(doubts):
            message = f"{label} names a doubtful field twice"
            raise ValueError(message)
        return [
            HeldField.create(self, field, Interval(made_at, None), sequence=sequence)
            for sequence, field in doubts
        ]

    def body(self) -> dict[str, JsonValue]:
        """Write the batch as the body of its record.

        Returns:
            The batch's fields as JSON values.
        """
        return {
            "code": self.code,
            "survey": None if self.survey is None else str(self.survey),
            "lock": str(self.lock),
            "is_experts_check": self.is_experts_check,
            "species_group": self.species_group,
            "cut_by": None if self.cut_by is None else str(self.cut_by),
            "computed_difficulty": self.computed_difficulty.value,
        }

    def summarise_offer(self, expert: PersonId) -> ReviewBatchOffer:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_offered_review_batches 3.
        """
        raise NotImplementedError

    def count_fields_left(self, expert: PersonId) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_offered_review_batches 3.1.
        """
        raise NotImplementedError

    def summarise_field_needs(self) -> list[BatchFieldNeed]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_batch_field_needs 3.
        """
        raise NotImplementedError

    def final_fields(self) -> list[FinalityWarning]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_finality_warnings 3.
        """
        raise NotImplementedError

    def count_fields_answered_by(self, member: PersonId) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_review_progress 3.1.
        """
        raise NotImplementedError

    def count_fields_escalated_by(self, member: PersonId) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_review_progress 3.2.
        """
        raise NotImplementedError


class BatchMembership:
    """One stay of one sequence in one annotation batch, with its rank and its period."""

    rank: int | None
    period: Interval[dt.datetime]
    held: bool
    freed_because: MembershipEnd | None
    sequence: SequenceId
    id: RecordId
    batch: BatchId

    record_type: ClassVar[str] = "BatchMembership"

    def __init__(  # pylint: disable=too-many-arguments  # A membership has these parts.
        self,
        identifier: RecordId,
        batch: BatchId,
        sequence: SequenceId,
        period: Interval[dt.datetime],
        rank: int | None,
    ) -> None:
        """Start a membership that holds its sequence and has not been freed.

        Args:
            identifier: The identifier of the membership's record.
            batch: The annotation batch that holds the sequence.
            sequence: The sequence.
            period: When the batch holds the sequence; the end stays open until a freeing.
            rank: The sequence's rank in the prioritised set it was cut from, if any.
        """
        self.id = identifier
        self.batch = batch
        self.sequence = sequence
        self.period = period
        self.rank = rank
        self.held = period.end is None
        self.freed_because = None

    @classmethod
    def create(
        cls, batch: BatchId, sequence: SequenceId, period: Interval[dt.datetime], rank: int | None
    ) -> Self:
        """Create the membership of one sequence in one batch, with an identifier of its own.

        Steps that call it: accept_partition 5.2 and change_batch 4.2.

        Args:
            batch: The batch that holds the sequence.
            sequence: The sequence.
            period: When the batch holds it; the identifier takes the period's start as its time.
            rank: The sequence's rank in its prioritised set, or None.

        Returns:
            The membership.
        """
        return cls(RecordId(new_record_id(period.start)), batch, sequence, period, rank)

    def body(self) -> dict[str, JsonValue]:
        """Write the membership as the body of its record.

        Returns:
            The membership's fields as JSON values.
        """
        return {
            "batch": str(self.batch),
            "sequence": str(self.sequence),
            "period": interval_to_json(self.period),
            "rank": self.rank,
        }

    def holding(self) -> BatchHolding:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_sequence_view 7.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class Message:
    """One dated, signed message about one field of a sequence, in that sequence's conversation.

    Example: the doubt that opens a flag. The message is its own record (D-580).

    Attributes:
        id: The message's identifier, which is its record's identifier.
        field_of_a_sequence: The field of the sequence it concerns (A95).
        field: The observation field of that conversation, whose readers may read the message. It is
            None only for a message read back before this computer holds its conversation.
        flagged_answer: The answer whose flag it holds, or None (A102).
        replies_to: The message it answers, or None (A100).
        escalation: The escalation it explains, or None (A103).
    """

    record_type: ClassVar[str] = "Message"

    text: str | None
    written_at: dt.datetime
    author_role: Role
    instant: dt.timedelta | None
    erased: bool
    sequence: SequenceId
    author: PersonId
    addressed_to: PersonId | None
    points_to: MediaId | None
    id: MessageId
    field_of_a_sequence: FieldOfASequenceId
    field: ObservationFieldId | None
    flagged_answer: ObservationId | None
    replies_to: MessageId | None
    escalation: AssignmentId | None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        field_of_a_sequence: FieldOfASequence,
        author: PersonId,
        written_at: dt.datetime,
        author_role: Role,
        text: str | None,
        *,
        addressed_to: PersonId | None = None,
        replies_to: MessageId | None = None,
        points_to: MediaId | None = None,
        instant: dt.timedelta | None = None,
        flagged_answer: Answer | None = None,
        escalation: "Escalation | None" = None,
    ) -> Self:
        """Create a message about one field of a sequence, signed by its author.

        Steps that call it: record_sequence_answers 14.2, escalate_fields 9.2, write_message 6.2 and
        doubt_field 3.3.

        Args:
            field_of_a_sequence: The field it concerns.
            author: The person who writes it.
            written_at: The trusted time of the writing (D-371).
            author_role: The role she writes in.
            text: Her words.
            addressed_to: The person it addresses, or None.
            replies_to: The message it answers, by its identifier, or None.
            points_to: The medium it points at, or None.
            instant: The instant of a clip it points at, or None.
            flagged_answer: The answer whose flag it holds, or None.
            escalation: The escalation it explains, or None.

        Returns:
            The message, not erased.
        """
        return cls(
            id=MessageId(new_record_id(written_at)),
            text=text,
            written_at=written_at,
            author_role=author_role,
            instant=instant,
            erased=False,
            sequence=field_of_a_sequence.sequence,
            author=author,
            addressed_to=addressed_to,
            points_to=points_to,
            field_of_a_sequence=field_of_a_sequence.id,
            field=field_of_a_sequence.field,
            flagged_answer=None if flagged_answer is None else flagged_answer.id,
            replies_to=replies_to,
            escalation=None if escalation is None else escalation.id,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the message as the body of its record.

        Returns:
            The message's attributes and links as JSON values; the erasure is a record of its own.
        """
        return {
            "text": self.text,
            "written_at": _instant(self.written_at),
            "author_role": self.author_role.value,
            "instant": None
            if self.instant is None
            else self.instant // dt.timedelta(microseconds=1),
            "sequence": str(self.sequence),
            "author": str(self.author),
            "addressed_to": None if self.addressed_to is None else str(self.addressed_to),
            "points_to": None if self.points_to is None else str(self.points_to),
            "field_of_a_sequence": str(self.field_of_a_sequence),
            "field": None if self.field is None else str(self.field),
            "flagged_answer": None if self.flagged_answer is None else str(self.flagged_answer),
            "replies_to": None if self.replies_to is None else str(self.replies_to),
            "escalation": None if self.escalation is None else str(self.escalation),
        }

    def erase(
        self, coordinator: PersonId, reason: str, erased_at: dt.datetime, *, counted: bool
    ) -> "MessageErasure":
        """Erase the message's text with the coordinator's reason; the mark keeps its place.

        The message keeps its record and its fingerprint, so its author's record file still checks
        (D-953, D-957).

        Steps that call it: erase_message_text 3.

        Args:
            coordinator: The coordinator who erases.
            reason: Her reason, in her words.
            erased_at: The trusted time of the erasure (D-371).
            counted: Whether the message counts here, which a refused message does not (UC-45 E2.1).

        Returns:
            The erasure.

        Raises:
            InvalidInputError: When the text is already erased, because the caller broke P4: the
                conversation shows text_erased, and the screen offers the erasure only for a
                message that still has its text (UC-45 V7.2); or when the reason is blank.
        """
        if self.erased:
            message = f"the text of message {self.id} is already erased"
            raise InvalidInputError(_MESSAGE_INPUT, message)
        place = {key: value for key, value in self.body().items() if key != "text"}
        # The message's own record leaves the history with its verdict, so the place keeps it.
        place["counted"] = counted
        return MessageErasure.create(self.id, coordinator, erased_at, reason, place)

    def row(self) -> ConversationMessage:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_conversation_messages 3.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class ReviewQueueEntry:
    """One doubtful field waiting in the review queue, with the reason that sent it.

    Example of a reason: a random check, «Comprobación al azar». An entry that an expert's doubt
    from an analysis made is its own record. The record's arrival gives it its time, so the entry
    keeps none before then (D-265, D-371).

    Attributes:
        id: The entry's identifier, which is its record's identifier when an expert raised it.
        field_of_a_sequence: The field that waits (A104).
        reason: Why the field waits.
        entered_queue_at: The arrival time of the record that sent the field, or None before it
            arrives.
        waiting: Whether no review batch has yet got the answers that the reason needs.
        raised_by: The expert who raised the doubt, or None for a reason that the rule derives.
    """

    record_type: ClassVar[str] = "ReviewQueueEntry"

    id: RecordId
    field_of_a_sequence: FieldOfASequenceId
    reason: ReviewReason
    entered_queue_at: dt.datetime | None
    waiting: bool
    raised_by: PersonId | None

    @classmethod
    def create(
        cls, field: FieldOfASequenceId, raised_by: PersonId, *, made_at: dt.datetime
    ) -> Self:
        """Create the entry that an expert's doubt from an analysis sends to the review queue.

        Steps that call it: doubt_field 3.2.

        Args:
            field: The field that she doubts.
            raised_by: The expert who raised the doubt.
            made_at: The trusted time of the act, which the identifier takes as its time.

        Returns:
            The entry, waiting, with no time of entering the queue until its record arrives.
        """
        return cls(
            id=RecordId(new_record_id(made_at)),
            field_of_a_sequence=field,
            reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS,
            entered_queue_at=None,
            waiting=True,
            raised_by=raised_by,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the entry as the body of its record.

        The reason and the time stay out, since the reason follows from the record's type and the
        time from its arrival (C56 of the conceptual model).

        Returns:
            The field and the expert who raised the doubt.
        """
        return {
            "field_of_a_sequence": str(self.field_of_a_sequence),
            "raised_by": None if self.raised_by is None else str(self.raised_by),
        }

    def line(self) -> DoubtfulFieldLine:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_review_queue 3.
        """
        raise NotImplementedError

    def get_reason(self) -> ReviewReason:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_sequence_view 5.2.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class PrioritisedSet:
    """The sequences an expert releases, ranked for the model's learning.

    The rank follows how much the model would learn from a human answer. PACHA keeps the set until a
    coordinator first cuts it into batches, and nothing of it afterwards (D-868).

    Attributes:
        id: The set's identifier, which is its record's identifier (D-580).
        released_at: The trusted time of the release (D-371).
        sequences: The sequences, in the order released, so the last one has the last rank.
        ranked_by: The model that ranked them, which a newer current model does not replace.
        released_by: The expert who released the set.
    """

    record_type: ClassVar[str] = "PrioritisedSet"

    id: RecordId
    released_at: dt.datetime
    sequences: tuple[SequenceId, ...]
    ranked_by: ModelId
    released_by: PersonId

    def __post_init__(self) -> None:
        """Refuse a set with no sequence or with one sequence twice.

        Raises:
            InvalidInputError: When the set is empty, which breaks P2 of release_prioritised_set
                (UC-20 E8), or names a sequence twice, which would give it two ranks. The
                constructor keeps both rules true for every set (C9 of D-1066).
        """
        if not self.sequences:
            message = "a prioritised set needs at least one sequence"
            raise InvalidInputError(_SEQUENCES_INPUT, message)
        if len(set(self.sequences)) != len(self.sequences):
            message = "a prioritised set names a sequence twice, and a sequence has one rank"
            raise InvalidInputError(_SEQUENCES_INPUT, message)

    @property
    def size(self) -> int:
        """The number of sequences in the set, which is derived and never set (C57.size)."""
        return len(self.sequences)

    @classmethod
    def create(
        cls,
        sequences: list[SequenceId],
        ranked_by: ModelId,
        released_by: PersonId,
        released_at: dt.datetime,
    ) -> Self:
        """Create the set that an expert releases, in the order she gives.

        Steps that call it: release_prioritised_set 3.

        Args:
            sequences: The sequences, best first.
            ranked_by: The model that ranked them.
            released_by: The expert who releases the set.
            released_at: The trusted time of the act, which the identifier takes as its time.

        Returns:
            The set.

        Raises:
            InvalidInputError: When no sequence is given or one comes twice.
        """
        return cls(
            id=RecordId(new_record_id(released_at)),
            released_at=released_at,
            sequences=tuple(sequences),
            ranked_by=ranked_by,
            released_by=released_by,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the set as the body of its record.

        The order of the list is the rank, since the record keeps no number for each sequence.

        Returns:
            The sequences in rank order, the model, the expert and the moment of the release.
        """
        return {
            "sequences": [str(sequence) for sequence in self.sequences],
            "ranked_by": str(self.ranked_by),
            "released_by": str(self.released_by),
            "released_at": _instant(self.released_at),
        }

    def summarise(self) -> PrioritisedSetSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_latest_prioritised_set 3.
        """
        raise NotImplementedError


class ShownField:
    """A field of a sequence whose answers a coordinator showed on purpose, with the moment she did.

    For a coordinator who is also an expert, the field then leaves her review work (D-744); for one
    who still had to answer its sequence, her answers on that sequence close (D-1018).

    Attributes:
        shown_at: When she showed the answers; her own answer on the field after this time is not
            blind.
        id: The identifier of the shown field's record (D-580).
        field_of_a_sequence: The field whose answers she showed (A91).
        sequence: The field's sequence, which the record names so that a computer closes her
            answers on it even before the field's own record arrives (D-1091).
        person: The coordinator who showed them (A91). The record's author is the same person.
        closes_answers: Whether she showed the answers of the whole sequence, so her answers on
            it close (D-1018). Showing one field keeps her answers as they are (D-744).
    """

    shown_at: dt.datetime
    id: RecordId
    field_of_a_sequence: FieldOfASequenceId
    sequence: SequenceId
    person: PersonId
    closes_answers: bool

    record_type: ClassVar[str] = "ShownField"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A shown field has these parts.
        self,
        identifier: RecordId,
        field_of_a_sequence: FieldOfASequenceId,
        sequence: SequenceId,
        person: PersonId,
        shown_at: dt.datetime,
        *,
        closes_answers: bool = False,
    ) -> None:
        """Start the shown field of one field and one coordinator.

        Args:
            identifier: The identifier of the record that carries it.
            field_of_a_sequence: The field whose answers she showed.
            sequence: The field's sequence.
            person: The coordinator.
            shown_at: The trusted time of the act, with its zone.
            closes_answers: Whether the act shows the whole sequence.

        Raises:
            ValueError: When the time carries no zone, since a shown field is dated by the
                trusted clock and a bare time could be any instant (D-371).
        """
        if shown_at.utcoffset() is None:
            message = f"the shown field {identifier} is dated {shown_at}, which has no time zone"
            raise ValueError(message)
        self.id = identifier
        self.field_of_a_sequence = field_of_a_sequence
        self.sequence = sequence
        self.person = person
        self.shown_at = shown_at
        self.closes_answers = closes_answers

    @classmethod
    def create(
        cls,
        field: "FieldOfASequence",
        person: PersonId,
        shown_at: dt.datetime,
        *,
        closes_answers: bool = False,
    ) -> Self:
        """Create the shown field of a field of a sequence, with an identifier of its own.

        The class diagram types the field as an observation field, and the sequence diagrams pass
        the field of a sequence itself (``field=self``), so the step takes that object. An
        observation field alone would name no sequence and no animal.

        Steps that call it: open_field_messages 3.2, open_field_answers 3.2, open_sequence_answers
        3.2 and open_field_disagreements 4.2.

        Args:
            field: The field of a sequence whose answers she shows.
            person: The coordinator.
            shown_at: The trusted time of the act, which the identifier takes as its time.
            closes_answers: Whether the act shows the whole sequence.

        Returns:
            The shown field.
        """
        return cls(
            RecordId(new_record_id(shown_at)),
            field.id,
            field.sequence,
            person,
            shown_at,
            closes_answers=closes_answers,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the shown field as the body of its record.

        The person stays out: the record's author is the coordinator, and a handler that read
        another person from the body would let one coordinator take a field out of another's
        review work (D-190).

        Returns:
            The shown field's fields as JSON values.
        """
        return {
            "field_of_a_sequence": str(self.field_of_a_sequence),
            "sequence": str(self.sequence),
            "shown_at": _instant(self.shown_at),
            "closes_answers": self.closes_answers,
        }


# pylint: disable-next=too-many-public-methods,abstract-method,too-many-instance-attributes  # The design gives each method and attribute. Its inherited bodies are skeletons.
class BatchAssignment(Assignment):
    """An assignment of one batch to one person.

    A kind of Assignment, which it can replace everywhere (C11 of D-1066).
    """

    covered_sequences: set[SequenceId]
    id: AssignmentId
    batch: BatchId
    arrival: ArrivalKey | None
    # What the assignment reads of its batch, which the service fills as it finds the assignment:
    # the sequences no coordinator freed, the asked fields with their readers, and whether a
    # coordinator cancelled the batch. A take that only issues the assignment reads none of them.
    still_held: frozenset[SequenceId]
    asked_fields: Mapping[ObservationFieldId, FieldReaders]
    batch_cancelled: bool

    record_type: ClassVar[str] = "BatchAssignment"
    # A change supersedes the take and keeps its type, which the arrival check judges by the
    # operations that write it: a take, an end and the first answer all admit their authors.
    change_record_type: ClassVar[str] = "BatchAssignment"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An assignment has these parts.
        self,
        identifier: AssignmentId,
        holder: PersonId,
        assigned_by: PersonId,
        issued_at: dt.datetime,
        *,
        kind: AssignmentKind,
        batch: BatchId,
        covered_sequences: frozenset[SequenceId],
        time_limit: dt.timedelta | None = None,
        arrival: ArrivalKey | None = None,
    ) -> None:
        """Start an assignment that is Issued, covers some sequences and is not opened.

        Args:
            identifier: The assignment's identifier, which is its record's identifier (D-580).
            holder: The person who works the batch (A8).
            assigned_by: The person who issued the assignment (A25); the holder herself when she
                takes the batch.
            issued_at: The trusted time of the issue (D-371).
            kind: Whether the assignment is of an annotation or a review batch.
            batch: The batch it assigns (A7).
            covered_sequences: The sequences of the batch that the assignment covers, at least one.
            time_limit: A specialist's time limit, or None.
            arrival: Where the assignment's record arrived, or None while the record only waits.

        Raises:
            ValueError: When no sequence is covered, or the time limit is not positive. An
                assignment of nothing gives its holder nothing to answer, so its constructor
                refuses it (C9 of D-1066).
        """
        if not covered_sequences:
            message = f"assignment {identifier} covers no sequence, and an assignment gives work"
            raise ValueError(message)
        if time_limit is not None and time_limit <= dt.timedelta(0):
            message = (
                f"assignment {identifier} has a time limit of {time_limit}, not a positive one"
            )
            raise ValueError(message)
        self.id = identifier
        self.holder = holder
        self.assigned_by = assigned_by
        self.issued_at = issued_at
        self.opened_at = None
        self.time_limit = time_limit
        self.kind = kind
        self.last_answer_at = None
        self.completed_at = None
        self.state = AssignmentState.ISSUED
        self.batch = batch
        self.covered_sequences = set(covered_sequences)
        self.arrival = arrival
        self.still_held = frozenset()
        self.asked_fields = MappingProxyType({})
        self.batch_cancelled = False

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An assignment has these parts.
        cls,
        person: PersonId,
        assigned_by: PersonId,
        issued_at: dt.datetime,
        *,
        time_limit: dt.timedelta | None = None,
        batch: BatchId,
        identifier: AssignmentId,
        kind: AssignmentKind,
        covered_sequences: frozenset[SequenceId],
    ) -> Self:
        """Create an assignment that names the person as its holder and the issuer as its source.

        Steps that call it: take_batch 7.2, assign_batch 10.2 and reassign_assignment 8.2.1.

        Args:
            person: The person who works the batch.
            assigned_by: The person who issues it.
            issued_at: The trusted time of the issue.
            time_limit: A specialist's time limit, or None.
            batch: The batch it assigns.
            identifier: The identifier of the assignment's record.
            kind: Whether the assignment is of an annotation or a review batch.
            covered_sequences: The sequences of the batch that it covers.

        Returns:
            The assignment, Issued and not opened.

        Raises:
            ValueError: When no sequence is covered, or the time limit is not positive.
        """
        return cls(
            identifier,
            person,
            assigned_by,
            issued_at,
            kind=kind,
            batch=batch,
            covered_sequences=covered_sequences,
            time_limit=time_limit,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the assignment as the body of its record.

        The kind and the state stay out, because both are derived and never set (D-235). The
        record's author is the person who issued the assignment.

        Returns:
            The assignment's fields as JSON values.
        """
        return {
            "batch": str(self.batch),
            "holder": str(self.holder),
            "assigned_by": str(self.assigned_by),
            "issued_at": self.issued_at.astimezone(dt.UTC).isoformat(timespec="microseconds"),
            "time_limit": None
            if self.time_limit is None
            else self.time_limit // dt.timedelta(microseconds=1),
            "covered_sequences": _sorted_ids(frozenset(self.covered_sequences)),
        }

    def column(self) -> str:
        """Write what the assignment keeps in the ``covered_sequences`` column of its row.

        The column keeps the covered sequences and, beside them, the arrival of the assignment's
        record. A take counts only when its record is among the first that the batch's limit
        allows, so the module tells a take that arrived from one that waits by that arrival (UC-01
        main.4, D-370).

        Returns:
            The JSON text of the column.
        """
        return json.dumps(
            {
                "sequences": _sorted_ids(frozenset(self.covered_sequences)),
                "arrival": _arrival_to_json(self.arrival),
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def read_column(column: str) -> "tuple[frozenset[SequenceId], ArrivalKey | None]":
        """Read the ``covered_sequences`` column that ``column()`` wrote.

        Args:
            column: The column's text.

        Returns:
            The covered sequences and the arrival of the assignment's record, or None while the
            record waits.
        """
        kept = json.loads(column)
        return (
            frozenset(SequenceId(uuid.UUID(text)) for text in kept["sequences"]),
            _arrival_from_json(kept["arrival"]),
        )

    @staticmethod
    def completed_column(column: str) -> str:
        """Mark in the ``covered_sequences`` column that the assignment's completion arrived.

        The holder's own computer shows her assignment Complete before the record of its
        completion arrives, and no other computer does. Every computer counts the places of a
        batch and judges an arriving act alike, so both read this mark beside the state (D-370).

        Args:
            column: The column's text.

        Returns:
            The text with the mark, and with everything else that the column kept.
        """
        return json.dumps(
            {**json.loads(column), COMPLETED_KEY: True}, sort_keys=True, separators=(",", ":")
        )

    @staticmethod
    def completion_arrived(column: str) -> bool:
        """Tell whether the column carries the mark of ``completed_column()``.

        Args:
            column: The column's text.

        Returns:
            True once the assignment's completion arrived.
        """
        return COMPLETED_KEY in json.loads(column)

    def is_open(self) -> bool:
        """Tell whether the holder may still work the assignment and its batch.

        A batch assignment closes as any assignment does, and also when a coordinator cancels its
        batch (UC-02 E13, UC-06 V6).

        Steps that call it: record_sequence_answers 3, set_aside_sequence 3, place_box 3,
        delete_boxes 3, fill_stretch 3, give_stretch 3 and join_tracks 3.

        Returns:
            True while neither the assignment nor its batch was closed.
        """
        return super().is_open() and not self.batch_cancelled

    def holds_sequence(self, sequence: SequenceId) -> bool:
        """Tell whether the assignment still reaches the sequence, which no coordinator freed.

        Steps that call it: record_sequence_answers 4.

        Args:
            sequence: The sequence she answers.

        Returns:
            True while the batch holds the sequence, or once it freed a covered one as complete;
            False for one that a coordinator freed or that was withdrawn (UC-02 E10, V10).
        """
        return sequence in self.still_held

    def asks_every_field_of(self, answer: SequenceAnswer, roles: frozenset[Role]) -> bool:
        """Tell whether the batch asks every field that the answer names, of her roles.

        A coordinator may stop asking a field, or keep it to readers that her roles are not
        (UC-02 E15, UC-43 V5).

        Steps that call it: record_sequence_answers 5.

        Args:
            answer: Her answer to the sequence.
            roles: The roles she holds now.

        Returns:
            True when each field named is asked and her roles may answer it.
        """
        return all(
            given.field in self.asked_fields and may_answer(self.asked_fields[given.field], roles)
            for track_answer in answer.track_answers
            for given in track_answer.field_answers
        )

    def leaves_asked_field_blank(self, answer: SequenceAnswer, roles: frozenset[Role]) -> bool:
        """Tell whether a track she answers lacks an answer to a field the batch asks of her.

        Each asked field takes a value, not visible or a flag on every track she answers (UC-02
        E8). A field kept to readers that her roles are not leaves her screen, so she never owes
        it an answer (UC-02 E15.1, UC-43 V5); X3 reads the same roles.

        Steps that call it: record_sequence_answers 6.

        Args:
            answer: Her answer to the sequence.
            roles: The roles she holds now.

        Returns:
            True when some track misses an asked field that her roles may answer.
        """
        owed = {field for field, readers in self.asked_fields.items() if may_answer(readers, roles)}
        return any(
            not owed <= {given.field for given in track_answer.field_answers}
            for track_answer in answer.track_answers
        )

    def answer_field(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The answer needs each part.
        self,
        annotator: PersonId,
        a_field: FieldOfASequence,
        field_answers: tuple[FieldAnswer, ...],
        *,
        classification_timestamp: dt.datetime,
        comment: str | None,
        time_taken: dt.timedelta,
    ) -> Answer:
        """Create her answer to one field of the sequence through this assignment (A85).

        Steps that call it: record_sequence_answers 8.

        Args:
            annotator: The annotator.
            a_field: The field of the sequence, for its track.
            field_answers: What she gave for the field.
            classification_timestamp: The trusted time of the answer.
            comment: Her comment on the whole answer, or None.
            time_taken: How long the sequence was on her screen.

        Returns:
            The answer.
        """
        return Answer.create(
            a_field,
            annotator,
            self.id,
            classification_timestamp,
            field_answers=field_answers,
            comment=comment,
            time_taken=time_taken,
        )

    def change_body(self) -> dict[str, JsonValue]:
        """Write a change of the assignment as the body of the record that supersedes its take.

        The body holds the whole assignment, as the take's body does, with the identifier of the
        assignment and the moments it was opened and completed (D-580).

        Returns:
            The assignment's fields as JSON values.
        """
        return {
            **self.body(),
            "assignment": str(self.id),
            "opened_at": None if self.opened_at is None else _instant(self.opened_at),
            "completed_at": None if self.completed_at is None else _instant(self.completed_at),
        }

    # pylint: disable-next=too-many-arguments  # The class diagram fixes three parameters, and the answer needs her own answer and the time.
    def accept(
        self,
        annotator: PersonId,
        a_field: FieldOfASequence,
        proposals: "set[Proposal]",
        *,
        her_answer: Answer | None,
        made_at: dt.datetime,
    ) -> Answer | None:
        """Create her answer to one field from the proposals she accepts, through this assignment.

        A value she chose herself stays hers (UC-02 V5.4). On a field of one value, her own answer
        therefore stays and nothing is accepted, unless that answer is the empty one that her first
        box opened or an answer that she accepted earlier, which the new acceptance replaces. On a
        field of several values, such as the behaviour, the accepted value joins the values she
        marked and keeps the proposals she accepted before and the models that her answer names
        (D-688).

        Steps that call it: accept_proposals 5.

        Args:
            annotator: The annotator.
            a_field: The field of the sequence that the proposals were made on.
            proposals: The proposals the acceptance takes on that field.
            her_answer: Her current answer on the field, or None.
            made_at: The trusted time of the act, since a domain class never reads the clock.

        Returns:
            Her new answer, or None where her own value on a field of one value stays hers.
        """
        own: frozenset[FieldValueId] = frozenset()
        models: frozenset[ModelId] = frozenset()
        kept: set[Proposal] = set()
        if her_answer is not None and not opened_by_a_box(her_answer):
            if a_field.several_values:
                if her_answer.answer_kind is AnswerKind.VALUE:
                    # The values she saved keep the models that her answer names, whether she
                    # accepted them through a proposal or in her own save (UC-02 V5.4).
                    own = her_answer.values
                    models = her_answer.accepted_from
                    kept = {p for p in a_field.proposals if p.id in her_answer.accepted_proposals}
            elif not (her_answer.accepted_proposals or her_answer.accepted_from):
                # Each value tells an accepted proposal from her own choice (UC-02 V5.4), so only
                # a value she chose herself stays; an accepted one gives way to the new acceptance,
                # whether it names its proposal or only its model, as her own save does.
                return None
        return Answer.accepting(
            a_field,
            annotator,
            self.id,
            made_at,
            proposals=frozenset(proposals | kept),
            own_values=own,
            own_models=models,
        )

    def complete(self, completed_at: dt.datetime) -> "BatchAssignment":
        """End the assignment when its holder closes the batch.

        The method takes the trusted time, since a domain class never reads the clock.

        Steps that call it: end_batch 3.

        Args:
            completed_at: The trusted time of her end of the batch (D-371).

        Returns:
            The assignment, Complete.
        """
        return self.mark_completed(completed_at)

    def mark_completed(self, completed_at: dt.datetime) -> "BatchAssignment":
        """Set when the holder ended the assignment, from which its state is Complete.

        Steps that call it: end_batch 3.2.

        Args:
            completed_at: The trusted time of her end of the batch.

        Returns:
            The assignment itself.
        """
        self.completed_at = completed_at
        if self.state in {AssignmentState.ISSUED, AssignmentState.BEING_WORKED}:
            self.state = AssignmentState.COMPLETE
        return self

    def hand_back(
        self, reason: HandBackReason, note: str | None, closed_at: dt.datetime
    ) -> "HandBack":
        """Make the hand-back that her reason gives, which closes the assignment once it arrives.

        The method takes the trusted time, since a domain class never reads the clock.

        Steps that call it: hand_back_assignment 4.

        Args:
            reason: One of the six reasons that a person gives (UC-05 main.2).
            note: Her note, or None.
            closed_at: The trusted time of her act (D-371).

        Returns:
            The hand-back.

        Raises:
            InvalidInputError: When she gives the reason that her time ran out, which only PACHA
                gives at a specialist's time limit (D-511).
        """
        if reason is HandBackReason.HER_TIME_RAN_OUT:
            message = "only PACHA hands an assignment back because its time ran out"
            raise InvalidInputError(_REASON_INPUT, message)
        return HandBack.create(self.id, closed_at, reason, note=note)

    def refuse_unless_open(self) -> None:
        """Refuse an act of a coordinator on a batch assignment that no longer works.

        A batch assignment also stops working when a coordinator cancels its batch, whatever its
        own state says (P4 of cancel_assignment, P5 of reassign_assignment).

        Raises:
            ValueError: When the assignment is not Issued or Being worked, or its batch is
                cancelled.
        """
        if self.batch_cancelled:
            message = (
                f"assignment {self.id} is {self.state.value}, and its batch is cancelled"
                ", and only an open one is closed or replaced"
            )
            raise ValueError(message)
        super().refuse_unless_open()

    def reassign(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The service passes the clock and the rows (D-371).
        self,
        a_batch: "Batch",
        new_holder: PersonId,
        coordinator: PersonId,
        reason: str,
        *,
        reassigned_at: dt.datetime,
        identifier: AssignmentId,
        answers: Collection[ObservationId] | None,
    ) -> AssignmentReassignment:
        """Close the assignment as reassigned, issue its replacement and discard the answers named.

        The assignment holds its closing (A201) and its answers (s13.4.1), and its batch issues the
        new assignment (A7), so the assignment makes the reassignment and the discard and asks the
        batch for the replacement. The answers she does not name keep counting for the person who
        gave them (UC-07 V1).

        Steps that call it: reassign_assignment 8.

        Args:
            a_batch: The batch of this assignment, as the service read it.
            new_holder: The person who takes over.
            coordinator: The coordinator who replaces her predecessor.
            reason: The coordinator's reason, which the reassignment and the discard carry.
            reassigned_at: The trusted time of the act.
            identifier: The identifier of the new assignment's record.
            answers: The answers on the fields she discards, which the caller read; None when she
                discards no field, which writes no discard. An empty collection still writes one,
                since she named fields (Q11 of reassign_assignment).

        Returns:
            The reassignment, the new assignment and, when she named fields, the discard.

        Raises:
            ValueError: When the assignment is not Issued or Being worked, or its batch is
                cancelled (P5 of reassign_assignment).
        """
        self.refuse_unless_open()
        new_assignment = a_batch.issue(
            new_holder, coordinator, reassigned_at, identifier=identifier
        )
        closing = Reassignment.create(self.id, reassigned_at, reason, new_assignment)
        discard = (
            None
            if answers is None
            else self.discard_answers(reason, discarded_at=reassigned_at, answers=answers)
        )
        return AssignmentReassignment(closing, new_assignment, discard)

    def cancel(
        self,
        reason: str,
        *,
        cancelled_at: dt.datetime,
        answers: Collection[ObservationId] | None,
    ) -> AssignmentCancellation:
        """Cancel the assignment, and discard the answers that the coordinator names.

        The assignment holds its closing (A201) and its answers (s13.4.1), so it makes both the
        cancellation and the discard. The answers she does not name keep counting (UC-07 V2).

        Steps that call it: cancel_assignment 3.

        Args:
            reason: The coordinator's reason, which the cancellation and the discard carry.
            cancelled_at: The trusted time of the act.
            answers: The answers on the fields she discards, which the caller read; None when she
                discards no field, which writes no discard. An empty collection still writes one,
                since she named fields (Q5 of cancel_assignment).

        Returns:
            The cancellation and, when she named fields, the discard.

        Raises:
            ValueError: When the assignment is not Issued or Being worked, or its batch is
                cancelled (P4 of cancel_assignment).
        """
        self.refuse_unless_open()
        closing = self.close_as_cancelled(reason, cancelled_at)
        discard = (
            None
            if answers is None
            else self.discard_answers(reason, discarded_at=cancelled_at, answers=answers)
        )
        return AssignmentCancellation(closing, discard)

    def discard_answers(
        self, reason: str, *, discarded_at: dt.datetime, answers: Collection[ObservationId]
    ) -> "Discard":
        """Make the discard of the answers of this assignment that her fields name.

        An answer stays in the history, marked not counted with her reason, and any coordinator
        may count it again (UC-07 V5.2; CE-7, D-900, D-967). The assignment's own state does not
        matter to a discard, since a Complete assignment's answers are discarded too (UC-07 V5).

        Steps that call it: discard_assignment_answers 3 and, through ``cancel``, cancel_assignment
        3.3.

        Args:
            reason: The coordinator's reason.
            discarded_at: The trusted time of the act.
            answers: The answers of the assignment on the fields she discards.

        Returns:
            The discard, which names the assignment's batch.
        """
        return Discard.create(answers, discarded_at, reason, batch=self.batch)

    def summarise(self, holder: PersonId) -> AssignmentSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_open_assignment 3, get_assignment 3, list_open_assignments 3 and
        list_issued_assignments 3.
        """
        raise NotImplementedError

    def answered_sequences(self) -> list[SequenceId]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_sequences_answered_in_assignment 3.
        """
        raise NotImplementedError

    def get_closing(self) -> ClosingView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_assignment_closing 3.
        """
        raise NotImplementedError

    def preview_hand_back(self) -> HandBackPreview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_hand_back_preview 3.
        """
        raise NotImplementedError

    def summarise_closing(self) -> HandBackResult:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_hand_back_result 3.
        """
        raise NotImplementedError

    def summarise_silence(self, notice_days: int) -> SilentAssignment:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_silent_assignments 3.
        """
        raise NotImplementedError

    def get_last_answer(self) -> LastAnswer:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_last_answer 3.
        """
        raise NotImplementedError

    def summarise_answers(self) -> AnswerSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_answer_summary 3.
        """
        raise NotImplementedError

    def review_progress(self, member: PersonId) -> ReviewProgress:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_review_progress 3.
        """
        raise NotImplementedError

    def holder_id_if_open(self) -> PersonId | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_batch_progress 3.1.
        """
        raise NotImplementedError

    def closing_entry(self) -> HandBackEntry | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_batch_histories 3.1.
        """
        raise NotImplementedError

    def is_sequence_moved_out(self, sequence: SequenceId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: place_box 4, delete_boxes 4, fill_stretch 4, give_stretch 4 and
        join_tracks 4.
        """
        raise NotImplementedError

    def is_blind(self) -> bool:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_guide_parts 3.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method,too-many-instance-attributes  # Its inherited bodies are skeletons, and the fields it holds are an eleventh attribute.
class Escalation(Assignment):
    """Fields of a sequence an expert hands to another expert or a specialist.

    The expert's doubt becomes a message in each field's conversation.

    A kind of Assignment, which it can replace everywhere (C11 of D-1066).

    Attributes:
        escalated_fields: The fields of a sequence that the escalation was issued over (A94).
        handed_on: The fields among them that its holder escalated on to someone else or gave
            back, which leave the fields escalated to her (UC-19 main.2, E8).
    """

    escalated_fields: frozenset[FieldOfASequenceId]
    handed_on: frozenset[FieldOfASequenceId]

    record_type: ClassVar[str] = "Escalation"
    # The issuing of an escalation is an act of an expert alone (D-190), but its holder, who may be
    # a specialist, opens it by answering or setting aside a field, which the contracts of
    # record_answer and set_aside_field write as an «Assignment». The opening therefore has a type
    # of its own, which the arrival check judges as that contract type (C13 of D-1066).
    change_record_type: ClassVar[str] = "EscalationChange"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An escalation has these parts.
        self,
        identifier: AssignmentId,
        holder: PersonId,
        assigned_by: PersonId,
        issued_at: dt.datetime,
        *,
        escalated_fields: frozenset[FieldOfASequenceId],
        handed_on: frozenset[FieldOfASequenceId] = frozenset(),
        time_limit: dt.timedelta | None = None,
    ) -> None:
        """Start an escalation that is Issued, holds some fields and is not opened.

        Args:
            identifier: The escalation's identifier, which is its record's identifier (D-580).
            holder: The expert or specialist who works the fields.
            assigned_by: The person who issued it (A25): the expert who escalates them, or the
                coordinator who replaces the person named on an escalation.
            issued_at: The trusted time of the escalation (D-371).
            escalated_fields: The fields of a sequence that the escalation hands her, at least one.
            handed_on: The fields among them that its holder escalated on or gave back.
            time_limit: A specialist's time limit, or None.

        Raises:
            ValueError: When no field is held, a field handed on was never held, or the time
                limit is not positive. An escalation of nothing gives its holder nothing to
                answer, so its constructor refuses it (C9 of D-1066).
        """
        if not escalated_fields:
            message = f"escalation {identifier} holds no field, and an escalation gives work"
            raise ValueError(message)
        if not handed_on <= escalated_fields:
            message = f"escalation {identifier} hands on a field that it never held"
            raise ValueError(message)
        if time_limit is not None and time_limit <= dt.timedelta(0):
            message = (
                f"escalation {identifier} has a time limit of {time_limit}, not a positive one"
            )
            raise ValueError(message)
        self.id = identifier
        self.holder = holder
        self.assigned_by = assigned_by
        self.issued_at = issued_at
        self.opened_at = None
        self.time_limit = time_limit
        self.kind = AssignmentKind.ESCALATION
        self.last_answer_at = None
        self.completed_at = None
        self.state = AssignmentState.ISSUED
        self.escalated_fields = escalated_fields
        self.handed_on = handed_on

    def holds(self, field_of_a_sequence: FieldOfASequenceId) -> bool:
        """Tell whether the field is still one of the fields escalated to its holder.

        Args:
            field_of_a_sequence: The field.

        Returns:
            True while the escalation names the field and its holder has neither escalated it on
            nor given it back.
        """
        return field_of_a_sequence in self.escalated_fields - self.handed_on

    @classmethod
    def create(
        cls,
        holder: PersonId,
        assigned_by: PersonId,
        issued_at: dt.datetime,
        escalated_fields: "set[FieldOfASequence]",
        time_limit: dt.timedelta | None,
    ) -> Self:
        """Create an escalation that names the person as its holder and the expert as its source.

        Steps that call it: escalate_fields 7.

        Args:
            holder: The expert or specialist who receives the fields.
            assigned_by: The expert who escalates them.
            issued_at: The trusted time of the escalation.
            escalated_fields: The fields that she hands on.
            time_limit: A specialist's time limit, or None.

        Returns:
            The escalation, Issued and not opened.

        Raises:
            ValueError: When no field is held, or the time limit is not positive.
        """
        return cls(
            AssignmentId(new_record_id(issued_at)),
            holder,
            assigned_by,
            issued_at,
            escalated_fields=frozenset(a_field.id for a_field in escalated_fields),
            time_limit=time_limit,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the escalation as the body of its record.

        The kind and the state stay out, because both are derived and never set (D-235). The
        record's author is the issuer, ``assigned_by``.

        Returns:
            The escalation's fields as JSON values.
        """
        return {
            "holder": str(self.holder),
            "assigned_by": str(self.assigned_by),
            "issued_at": _instant(self.issued_at),
            "time_limit": None
            if self.time_limit is None
            else self.time_limit // dt.timedelta(microseconds=1),
            "escalated_fields": [*sorted(str(each) for each in self.escalated_fields)],
        }

    def change_body(self) -> dict[str, JsonValue]:
        """Write a change of the escalation as the body of the record that supersedes it.

        The body holds the whole escalation, as the first record's body does, with the identifier
        of the assignment and the moments it was opened and completed (D-580).

        Returns:
            The escalation's fields as JSON values.
        """
        return {
            **self.body(),
            "assignment": str(self.id),
            "opened_at": None if self.opened_at is None else _instant(self.opened_at),
            "completed_at": None if self.completed_at is None else _instant(self.completed_at),
        }

    def cancel(self, reason: str, *, cancelled_at: dt.datetime) -> "Cancellation":
        """Close the escalation as cancelled, which a coordinator does while it works.

        No batch asks its fields, so the cancellation discards no answer (UC-19 E10.1, UC-07 V2).

        Steps that call it: cancel_assignment 3.

        Args:
            reason: The coordinator's reason.
            cancelled_at: The trusted time of the act.

        Returns:
            The cancellation.

        Raises:
            ValueError: When the escalation is neither Issued nor Being worked (P4).
        """
        return self.close_as_cancelled(reason, cancelled_at)

    def reassign(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The service passes the clock and the rows (D-371).
        self,
        new_holder: PersonId,
        coordinator: PersonId,
        reason: str,
        *,
        fields: Collection[FieldOfASequenceId],
        time_limit: dt.timedelta | None,
        reassigned_at: dt.datetime,
    ) -> "EscalationReassignment":
        """Close the escalation as reassigned and issue a new one to the person named.

        One record holds both acts, so the new escalation takes the identifier of the
        reassignment's record (D-544). The coordinator issues it (Q8 of reassign_assignment,
        A25). The expert who escalated stays on the escalation that the reassignment closes, so
        a read that needs that expert follows the reassignment back to it (A202, UC-19 E10.1).

        Steps that call it: reassign_assignment 8.

        Args:
            new_holder: The expert or specialist who takes over.
            coordinator: The coordinator who replaces the holder.
            reason: The coordinator's reason.
            fields: The fields that the person named receives.
            time_limit: A specialist's time limit, which starts again, or None.
            reassigned_at: The trusted time of the act.

        Returns:
            The reassignment and the new escalation.

        Raises:
            ValueError: When the escalation is neither Issued nor Being worked (P5), or no field
                goes to the person named.
        """
        self.refuse_unless_open()
        identifier = RecordId(new_record_id(reassigned_at))
        successor = Escalation(
            AssignmentId(identifier),
            new_holder,
            coordinator,
            reassigned_at,
            escalated_fields=frozenset(fields),
            time_limit=time_limit,
        )
        closing = Reassignment(identifier, self.id, reassigned_at, reason, successor.id)
        return EscalationReassignment(closing, successor)

    def give_back(
        self, field_of_a_sequence: FieldOfASequenceId, reason: str, *, given_back_at: dt.datetime
    ) -> "GiveBack":
        """Give one of the fields escalated to its holder back, with her reason.

        Steps that call it: give_back_field 3.

        Args:
            field_of_a_sequence: The field that she gives back.
            reason: Her reason.
            given_back_at: The trusted time of the act, which the service reads once (D-371).

        Returns:
            The give-back.

        Raises:
            FieldNoLongerHeld: When the escalation does not hold the field for her, because she
                escalated it on or gave it back already (UC-19 E4).
        """
        if not self.holds(field_of_a_sequence):
            message = f"escalation {self.id} no longer holds field {field_of_a_sequence} for her"
            raise FieldNoLongerHeld(message)
        return GiveBack.create(self, field_of_a_sequence, given_back_at, reason)

    def record_for(self, a_field: FieldOfASequence) -> EscalationRecord:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_escalation_history 3.1.
        """
        raise NotImplementedError


class AssignmentClosing:
    """How an assignment ended before its work was done: handed back, reassigned or cancelled.

    The kinds of AssignmentClosing are Cancellation, HandBack and Reassignment. Every assignment
    closing is one of these kinds.
    """

    closed_at: dt.datetime


class HandBack(AssignmentClosing):
    """The return of an assignment unfinished, by its person or by PACHA.

    A person gives one of six reasons; PACHA returns a specialist's assignment when her time runs
    out.

    A kind of AssignmentClosing, which it can replace everywhere (C11 of D-1066).
    """

    reason: HandBackReason
    note: str | None
    id: RecordId
    assignment: AssignmentId

    record_type: ClassVar[str] = "HandBack"

    def __init__(
        self,
        identifier: RecordId,
        assignment: AssignmentId,
        closed_at: dt.datetime,
        reason: HandBackReason,
        note: str | None,
    ) -> None:
        """Start the hand-back of one assignment.

        Args:
            identifier: The identifier of the hand-back's record.
            assignment: The assignment it closes (A201).
            closed_at: When the person, or PACHA, handed it back.
            reason: The reason.
            note: Her note, or None.

        Raises:
            InvalidInputError: When another reason comes without a note, since the coordinators
                could not tell why the batch came back (UC-05 E3, I-53).
        """
        if reason is HandBackReason.ANOTHER_REASON and (note is None or not note.strip()):
            message = "a hand-back for another reason needs its note"
            raise InvalidInputError(_NOTE_INPUT, message)
        self.id = identifier
        self.assignment = assignment
        self.closed_at = closed_at
        self.reason = reason
        self.note = note

    @classmethod
    def create(
        cls,
        assignment: AssignmentId,
        closed_at: dt.datetime,
        reason: HandBackReason,
        *,
        note: str | None = None,
    ) -> Self:
        """Create the hand-back of one assignment, with an identifier of its own.

        Steps that call it: hand_back_assignment 4.2 and hand_back_overdue_assignments 3.1.

        Args:
            assignment: The assignment that the hand-back closes (A201).
            closed_at: The trusted time of the act, which the identifier takes as its time.
            reason: The reason.
            note: The note, or None.

        Returns:
            The hand-back.
        """
        return cls(RecordId(new_record_id(closed_at)), assignment, closed_at, reason, note)

    def body(self) -> dict[str, JsonValue]:
        """Write the hand-back as the body of its record.

        Returns:
            The hand-back's fields as JSON values.
        """
        return {
            "assignment": str(self.assignment),
            "closed_at": _instant(self.closed_at),
            "reason": self.reason.value,
            "note": self.note,
        }


class Reassignment(AssignmentClosing):
    """A coordinator's replacement of one person on an assignment.

    The replacement closes the assignment and issues a new one.

    A kind of AssignmentClosing, which it can replace everywhere (C11 of D-1066).
    """

    reason: str
    id: RecordId
    assignment: AssignmentId
    replacement: AssignmentId

    record_type: ClassVar[str] = "Reassignment"

    def __init__(  # pylint: disable=too-many-arguments  # A reassignment has these parts.
        self,
        identifier: RecordId,
        assignment: AssignmentId,
        closed_at: dt.datetime,
        reason: str,
        replacement: AssignmentId,
    ) -> None:
        """Start the reassignment of one assignment.

        Args:
            identifier: The identifier of the reassignment's record.
            assignment: The assignment it closes (A201).
            closed_at: When the coordinator closed it.
            reason: Her reason.
            replacement: The assignment that replaces the closed one (A202).
        """
        self.id = identifier
        self.assignment = assignment
        self.closed_at = closed_at
        self.reason = reason
        self.replacement = replacement

    @classmethod
    def create(
        cls,
        assignment: AssignmentId,
        closed_at: dt.datetime,
        reason: str,
        replacement: BatchAssignment,
    ) -> Self:
        """Create the reassignment of one assignment, with an identifier of its own.

        The class diagram passes the replacement as an object (A202). The reassignment names it by
        its identifier, since a record names nothing else.

        Steps that call it: reassign_assignment 8.3.

        Args:
            assignment: The assignment that the reassignment closes (A201).
            closed_at: The trusted time of the act, which the identifier takes as its time.
            reason: The coordinator's reason.
            replacement: The new assignment that takes the place of the closed one.

        Returns:
            The reassignment.
        """
        return cls(
            RecordId(new_record_id(closed_at)), assignment, closed_at, reason, replacement.id
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the reassignment as the body of its record.

        Returns:
            The reassignment's fields as JSON values.
        """
        return {
            "assignment": str(self.assignment),
            "closed_at": _instant(self.closed_at),
            "reason": self.reason,
            "replacement": str(self.replacement),
        }


ESCALATION_KEY: Final = "escalation"
"""The key of a reassignment's body that holds the escalation which the reassignment issues."""


@dataclass(frozen=True)
class EscalationReassignment:
    """The reassignment of an escalation and the new escalation, which one record holds.

    Attributes:
        closing: The reassignment, which closes the old escalation.
        escalation: The new escalation, whose identifier is the reassignment's.
    """

    closing: "Reassignment"
    escalation: "Escalation"

    def body(self) -> dict[str, JsonValue]:
        """Write the reassignment's body with the new escalation under its own key.

        Returns:
            The body of the reassignment's record.
        """
        return {**self.closing.body(), ESCALATION_KEY: self.escalation.body()}


class Cancellation(AssignmentClosing):
    """A coordinator's cancellation of one assignment, with her reason.

    The cancellation covers the assignment alone or with its whole batch.

    A kind of AssignmentClosing, which it can replace everywhere (C11 of D-1066).
    """

    reason: str
    id: RecordId
    assignment: AssignmentId

    record_type: ClassVar[str] = "Cancellation"

    def __init__(
        self,
        identifier: RecordId,
        assignment: AssignmentId,
        closed_at: dt.datetime,
        reason: str,
    ) -> None:
        """Start the cancellation of one assignment.

        Args:
            identifier: The identifier of the cancellation's record.
            assignment: The assignment it closes.
            closed_at: When the coordinator closed it.
            reason: Her reason.
        """
        self.id = identifier
        self.assignment = assignment
        self.closed_at = closed_at
        self.reason = reason

    @classmethod
    def create(cls, assignment: AssignmentId, closed_at: dt.datetime, reason: str) -> Self:
        """Create the cancellation of one assignment, with an identifier of its own.

        Steps that call it: cancel_batch 3.3.1 and cancel_assignment 3.2.

        Args:
            assignment: The assignment that the cancellation closes (A201).
            closed_at: The trusted time of the act, which the identifier takes as its time.
            reason: The coordinator's reason.

        Returns:
            The cancellation.
        """
        return cls(RecordId(new_record_id(closed_at)), assignment, closed_at, reason)

    def body(self) -> dict[str, JsonValue]:
        """Write the cancellation as the body of its record, without the act's mark.

        Returns:
            The cancellation's fields as JSON values.
        """
        return {
            "assignment": str(self.assignment),
            "closed_at": _instant(self.closed_at),
            "reason": self.reason,
        }


@dataclass(frozen=True, kw_only=True)
class MessageErasure:
    """A coordinator's erasure of one message's text, with her reason.

    Example of an erased text: a landowner's phone number. The words «mensaje eliminado» keep the
    message's place. The erasure is its own record, and its constructor refuses an erasure without
    a reason, since the reason is what a person reads beside the mark (D-957, C9 of D-1066).

    Attributes:
        id: The erasure's identifier, which is its record's identifier.
        message: The message whose text it erases (A203).
        erased_by: The coordinator who erased it (A99).
        erased_at: When she erased it; each backup drops the text at its next run.
        reason: Her reason, in her words.
        place: The message's body without its text, and whether the message counted. The
            message's own record loses its body on every computer (D-953), so a computer that
            joins later reads the place from here.
    """

    record_type: ClassVar[str] = "MessageErasure"

    id: RecordId
    message: MessageId
    erased_by: PersonId
    erased_at: dt.datetime
    reason: str
    place: Mapping[str, JsonValue]

    def __post_init__(self) -> None:
        """Refuse an erasure whose reason holds no word.

        Raises:
            InvalidInputError: When the reason is empty or holds only spaces.
        """
        if not self.reason.strip():
            message = f"the erasure of message {self.message} gives no reason"
            raise InvalidInputError(_REASON_INPUT, message)

    @classmethod
    def create(
        cls,
        message: MessageId,
        erased_by: PersonId,
        erased_at: dt.datetime,
        reason: str,
        place: Mapping[str, JsonValue],
    ) -> Self:
        """Create the erasure of one message's text.

        Steps that call it: erase_message_text 3.2.

        Args:
            message: The message.
            erased_by: The coordinator who erases it.
            erased_at: The trusted time of the erasure (D-371).
            reason: Her reason.
            place: The message's body without its text, which keeps the message's place in the
                conversation once every computer blanks the message's record (D-953).

        Returns:
            The erasure.

        Raises:
            InvalidInputError: When the reason holds no word.
        """
        return cls(
            id=RecordId(new_record_id(erased_at)),
            message=message,
            erased_by=erased_by,
            erased_at=erased_at,
            reason=reason,
            place=dict(place),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the erasure as the body of its record.

        Returns:
            The message, its place, the moment and the reason as JSON values; the text itself
            never travels.
        """
        return {
            "place": dict(self.place),
            "message": str(self.message),
            "erased_by": str(self.erased_by),
            "erased_at": _instant(self.erased_at),
            "reason": self.reason,
        }


class Discard:
    """A coordinator's act that stops a group of answers from counting, with her reason."""

    discarded_at: dt.datetime
    reason: str
    id: RecordId
    answers: frozenset[ObservationId]
    batch: BatchId | None

    record_type: ClassVar[str] = "Discard"

    def __init__(  # pylint: disable=too-many-arguments  # A discard has these parts.
        self,
        identifier: RecordId,
        answers: frozenset[ObservationId],
        discarded_at: dt.datetime,
        reason: str,
        batch: BatchId | None,
    ) -> None:
        """Start the discard of a group of answers.

        Args:
            identifier: The identifier of the discard's record.
            answers: The answers it stops from counting.
            discarded_at: When the coordinator discarded them.
            reason: Her reason.
            batch: The batch the answers were given in, or None for answers of several batches.
        """
        self.id = identifier
        self.answers = answers
        self.discarded_at = discarded_at
        self.reason = reason
        self.batch = batch

    @classmethod
    def create(
        cls,
        answers: Collection[ObservationId],
        discarded_at: dt.datetime,
        reason: str,
        *,
        batch: BatchId | None = None,
    ) -> Self:
        """Create the discard of a group of answers, with an identifier of its own.

        The class diagram passes the answers as objects (A200). The discard names them by their
        identifiers, since a record names nothing else and the batch reads no answer's data.

        Steps that call it: reassign_assignment 8.4, cancel_batch 3.4, discard_batch_answers 3.2,
        cancel_assignment 3.3, discard_assignment_answers 3.2 and exclude_person_answers 4.

        Args:
            answers: The answers that the discard names.
            discarded_at: The trusted time of the act, which the identifier takes as its time.
            reason: The coordinator's reason.
            batch: The batch the answers were given in, when they all come from one.

        Returns:
            The discard.
        """
        return cls(
            RecordId(new_record_id(discarded_at)), frozenset(answers), discarded_at, reason, batch
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the discard as the body of its record, without the act's mark.

        Returns:
            The discard's fields as JSON values.
        """
        return {
            "batch": None if self.batch is None else str(self.batch),
            "answers": _id_list(sorted(self.answers, key=str)),
            "discarded_at": _instant(self.discarded_at),
            "reason": self.reason,
        }


class Freeing:
    """A coordinator's act that takes sequences out of an annotation batch while it goes on.

    The act records her reason.
    """

    freed_at: dt.datetime
    reason: str
    id: RecordId
    batch: BatchId
    memberships: tuple[BatchMembership, ...]

    record_type: ClassVar[str] = "Freeing"

    def __init__(
        self,
        identifier: RecordId,
        batch: BatchId,
        memberships: tuple[BatchMembership, ...],
        freed_at: dt.datetime,
        reason: str,
    ) -> None:
        """Start the freeing of the memberships that one batch holds.

        Args:
            identifier: The identifier of the freeing's record.
            batch: The batch that the memberships belong to.
            memberships: The memberships it ends, at least one.
            freed_at: When the coordinator freed them.
            reason: Her reason.
        """
        self.id = identifier
        self.batch = batch
        self.memberships = memberships
        self.freed_at = freed_at
        self.reason = reason

    @classmethod
    def create(cls, memberships: set[BatchMembership], freed_at: dt.datetime, reason: str) -> Self:
        """Create the freeing of memberships of one batch, with an identifier of its own.

        Steps that call it: change_batch 13.2 and free_unanswered_sequences 3.2.

        Args:
            memberships: The memberships that the freeing ends (A233).
            freed_at: The trusted time of the act, which the identifier takes as its time.
            reason: The coordinator's reason.

        Returns:
            The freeing.

        Raises:
            ValueError: When no membership is given, or they belong to different batches, since a
                freeing takes the sequences out of one batch.
        """
        batches = {membership.batch for membership in memberships}
        if len(batches) != 1:
            message = f"a freeing ends memberships of one batch, not of {len(batches)}"
            raise ValueError(message)
        ordered = tuple(sorted(memberships, key=lambda membership: str(membership.id)))
        return cls(RecordId(new_record_id(freed_at)), batches.pop(), ordered, freed_at, reason)

    def body(self) -> dict[str, JsonValue]:
        """Write the freeing as the body of its record, without the act's mark.

        The body names the memberships and their sequences, since the arrival check of a freeing
        asks whether an answer reached any of those sequences first (UC-06 V8.2).

        Returns:
            The freeing's fields as JSON values.
        """
        return {
            "batch": str(self.batch),
            "memberships": [str(membership.id) for membership in self.memberships],
            "sequences": [str(membership.sequence) for membership in self.memberships],
            "freed_at": _instant(self.freed_at),
            "reason": self.reason,
        }


class HeldField:
    """One doubtful field as one review batch holds it, with the period the batch held it."""

    period: Interval[dt.datetime]
    held: bool
    id: RecordId
    review_batch: BatchId
    sequence: SequenceId
    field: ObservationFieldId

    record_type: ClassVar[str] = "HeldField"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A holding has these parts.
        self,
        identifier: RecordId,
        review_batch: BatchId,
        sequence: SequenceId,
        field: ObservationFieldId,
        period: Interval[dt.datetime],
        *,
        supersedes: RecordId | None = None,
    ) -> None:
        """Start a holding of one doubtful field by one review batch.

        Args:
            identifier: The identifier of the holding's record.
            review_batch: The review batch that holds the field.
            sequence: The sequence whose field is doubtful.
            field: The observation field that is doubtful in that sequence.
            period: When the batch holds the field; the end stays open.
            supersedes: The record of the holding that this version ends, or None for the first
                version of a holding.
        """
        self.id = identifier
        self.review_batch = review_batch
        self.sequence = sequence
        self.field = field
        self.period = period
        self.held = period.end is None
        self.supersedes = supersedes

    @classmethod
    def create(
        cls,
        review_batch: ReviewBatch,
        field: ObservationFieldId,
        period: Interval[dt.datetime],
        *,
        sequence: SequenceId,
    ) -> Self:
        """Create the holding of one doubtful field, with an identifier of its own.

        A doubtful field is one field of one sequence, so the holding names both, as the
        class diagram's association with the field of a sequence does (A93).

        Steps that call it: accept_partition 9.2 and change_batch 8.2.

        Args:
            review_batch: The batch that holds the field.
            field: The doubtful observation field.
            period: When the batch holds it; the identifier takes the period's start as its time.
            sequence: The sequence in which the field is doubtful.

        Returns:
            The held field.
        """
        return cls(RecordId(new_record_id(period.start)), review_batch.id, sequence, field, period)

    def body(self) -> dict[str, JsonValue]:
        """Write the holding as the body of its record.

        Returns:
            The holding's fields as JSON values.
        """
        return {
            "review_batch": str(self.review_batch),
            "sequence": str(self.sequence),
            "field": str(self.field),
            "period": interval_to_json(self.period),
        }

    def ended(self, ended_at: dt.datetime) -> "HeldField":
        """End the holding: the review batch stops holding the field, so it leaves the batch.

        The holding is its own record, so the end is a new version that supersedes the holding's
        record and keeps the earlier one in the history (D-265, D-580). The end never comes before
        the start, since a trusted time that went back would otherwise write a period that ends
        before it begins (D-371).

        Steps that call it: escalate_fields 11.

        Args:
            ended_at: The trusted time of the act that ends it.

        Returns:
            The holding with its period ended.
        """
        return HeldField(
            RecordId(new_record_id(ended_at)),
            self.review_batch,
            self.sequence,
            self.field,
            Interval(self.period.start, max(self.period.start, ended_at)),
            supersedes=self.id,
        )


@dataclass(frozen=True, kw_only=True)
class GiveBack:
    """A specialist's return of one field escalated to her, with her reason.

    The give-back is its own record. It ends her hold on the field, so the field returns to the
    review queue, and it counts no vote of hers (UC-19 E8, D-265, D-580).

    Attributes:
        id: The give-back's identifier, which is its record's identifier.
        escalation: The escalation that held the field for her (A234).
        field: The field of the sequence that she gives back (A235).
        given_back_at: The trusted time of the act (D-371).
        reason: Her reason, which the expert who escalated the field reads.
    """

    record_type: ClassVar[str] = "GiveBack"

    id: RecordId
    escalation: AssignmentId
    field: FieldOfASequenceId
    given_back_at: dt.datetime
    reason: str

    @classmethod
    def create(
        cls,
        escalation: Escalation,
        field_of_a_sequence: FieldOfASequenceId,
        given_back_at: dt.datetime,
        reason: str,
    ) -> Self:
        """Create the give-back of one field of an escalation, with an identifier of its own.

        Steps that call it: give_back_field 3.2.

        Args:
            escalation: The escalation that holds the field for her.
            field_of_a_sequence: The field that she gives back.
            given_back_at: The trusted time of the act, which the identifier takes as its time.
            reason: Her reason.

        Returns:
            The give-back.
        """
        return cls(
            id=RecordId(new_record_id(given_back_at)),
            escalation=escalation.id,
            field=field_of_a_sequence,
            given_back_at=given_back_at,
            reason=reason,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the give-back as the body of its record.

        The keys ``escalation``, ``field`` and ``reason`` are the ones that the Desktop shell reads
        for the notice to the expert who escalated the field (UC-19 E8.2).

        Returns:
            The give-back's fields as JSON values.
        """
        return {
            "escalation": str(self.escalation),
            "field": str(self.field),
            "given_back_at": _instant(self.given_back_at),
            "reason": self.reason,
        }


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The record of a proposal holds each of them.
class Proposal(Observation):
    """A kind of observation that a model made.

    The observation is the value that an inference run writes for one observation field of a
    sequence, with its probability.

    A kind of Observation, which it can replace everywhere (C11 of D-1066). Models and datasets
    writes the proposal's record, so the instance only reads what that record left (D-265).

    Attributes:
        id: The proposal's identifier, which is its record's identifier (D-580).
        sequence: The sequence it was made on.
        field_of_a_sequence: The field of the sequence it was made on (A80).
        field: The observation field of that field of the sequence (A82).
        track: The track it was made for, or None for a field of the whole sequence.
        values: The values the model proposes of a list field (A86); empty for a number.
        number_value: The number the model proposes, or None.
        classification_probability: How sure the model is, from 0 to 1, or None.
        model_category: The model's own name for the category, or None.
        proposed_by: The model that made it (A15).
        inference_run: The run that made it (A17).
    """

    id: ObservationId
    sequence: SequenceId
    field_of_a_sequence: FieldOfASequenceId
    field: ObservationFieldId
    track: TrackId | None
    values: frozenset[FieldValueId]
    number_value: float | None
    classification_probability: float | None
    model_category: str | None
    proposed_by: ModelId
    inference_run: InferenceRunId

    def view(self) -> ProposalView:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_answered_field 3.2.
        """
        raise NotImplementedError


class PartitionLock:
    """A coordinator's exclusive right, while she partitions, over the level she asked for.

    Two requests collide when their levels share sequences. The lock lapses 10 minutes after her
    computer stops answering (D-904: it counts from her computer's last answer, not her last click).
    The lock keeps the sequences that its level covered when she made it, so every computer judges
    a collision from the records alone, whatever the other modules hold later (D-535, D-370).
    """

    holder: PersonId
    scope: PartitionScope
    id: PartitionLockId
    sequences: frozenset[SequenceId]
    made_at: dt.datetime
    arrival: ArrivalKey | None

    record_type: ClassVar[str] = "PartitionLock"

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A lock has these parts.
        self,
        lock: PartitionLockId,
        holder: PersonId,
        scope: PartitionScope,
        sequences: frozenset[SequenceId],
        made_at: dt.datetime,
        *,
        arrival: ArrivalKey | None = None,
    ) -> None:
        """Start a lock over the sequences of a level.

        Args:
            lock: The lock's identifier, which is also its record's identifier (D-580).
            holder: The coordinator who holds it.
            scope: The level she asked for.
            sequences: The sequences that the level covers, whatever her period and filters.
            made_at: The trusted time of the lock's record (D-371).
            arrival: Where the lock's record arrived, or None while the record only waits.
        """
        self.id = lock
        self.holder = holder
        self.scope = scope
        self.sequences = sequences
        self.made_at = made_at
        self.arrival = arrival

    @classmethod
    def create(
        cls,
        lock: PartitionLockId,
        holder: PersonId,
        scope: PartitionScope,
        *,
        sequences: frozenset[SequenceId],
        made_at: dt.datetime,
    ) -> Self:
        """Create a lock that names the coordinator as its holder.

        Steps that call it: lock_partition 3.

        Args:
            lock: The lock's identifier.
            holder: The coordinator.
            scope: The level she asked for.
            sequences: The sequences that the level covers.
            made_at: The trusted time of the lock's record.

        Returns:
            The lock, still waiting for its arrival.
        """
        return cls(lock, holder, scope, sequences, made_at)

    def release(self) -> "RemovalRecord":
        """End the lock by a record of removal, since nothing is destroyed in place (D-228).

        Steps that call it: abandon_partition 3 and accept_partition 12.

        Returns:
            The removal record, which names the lock's own record.
        """
        return RemovalRecord(RecordId(self.id))

    def is_held_by(self, coordinator: PersonId) -> bool:
        """Tell whether the coordinator is the lock's holder.

        Steps that call it: accept_partition 3.

        Args:
            coordinator: The person to test.

        Returns:
            True when she holds it.
        """
        return self.holder == coordinator

    def holds_at(self, now: dt.datetime, last_marked: dt.datetime | None) -> bool:
        """Tell whether the lock still holds, since its holder's computer last answered.

        The lock's own record counts as its first mark, so a lock made a moment ago holds.

        Args:
            now: The trusted time (D-371).
            last_marked: The instant of the lock's last mark in the cloud store, or None.

        Returns:
            True while less than 10 minutes have passed since the later of the two instants.
        """
        answered = self.made_at if last_marked is None else max(self.made_at, last_marked)
        return now - answered < LOCK_LAPSE

    def blocks(
        self, coordinator: PersonId, kind: BatchKind, sequences: frozenset[SequenceId]
    ) -> bool:
        """Tell whether the lock keeps another coordinator's request of that kind out.

        An annotation request and a review request never block each other (UC-06 E3).

        Args:
            coordinator: The coordinator who asks.
            kind: The kind of her request.
            sequences: The sequences that her level covers.

        Returns:
            True when another person holds the lock, the kind is the same and the levels share
            at least one sequence.
        """
        return (
            self.holder != coordinator
            and self.scope.kind is kind
            and not self.sequences.isdisjoint(sequences)
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the lock as the body of its record.

        Returns:
            The lock's scope and sequences as JSON values; the record's author is the holder.
        """
        return {"scope": scope_to_json(self.scope), "sequences": _sorted_ids(self.sequences)}

    def column(self) -> str:
        """Write what the lock keeps in the ``scope`` column of its row.

        The column keeps the scope, and beside it the covered sequences, the lock's time and its
        arrival, so the module judges two locks without reading another module's file.

        Returns:
            The JSON text of the column.
        """
        return json.dumps(
            {
                "scope": scope_to_json(self.scope),
                "sequences": _sorted_ids(self.sequences),
                "made_at": self.made_at.astimezone(dt.UTC).isoformat(timespec="microseconds"),
                "arrival": _arrival_to_json(self.arrival),
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @classmethod
    def from_row(cls, lock: str, holder: str, column: str) -> Self:
        """Read a lock from its row.

        Args:
            lock: The ``id`` column.
            holder: The ``holder`` column.
            column: The ``scope`` column that ``column()`` wrote.

        Returns:
            The lock.
        """
        kept = json.loads(column)
        return cls(
            PartitionLockId(uuid.UUID(lock)),
            PersonId(uuid.UUID(holder)),
            scope_from_json(kept["scope"]),
            frozenset(SequenceId(uuid.UUID(text)) for text in kept["sequences"]),
            dt.datetime.fromisoformat(kept["made_at"]),
            arrival=_arrival_from_json(kept["arrival"]),
        )

    def levels(self) -> tuple[PartitionScope, ...]:
        """Split the lock's scope into its levels: each station, deployment or batch alone.

        A survey and a prioritised set are one level each. A coordinator whose request collides
        with the lock learns which of these levels she shares (UC-06 E3.1).

        Returns:
            One scope for each level, in the order of the levels' identifiers.
        """
        scope = self.scope
        if scope.level is ScopeLevel.STATIONS:
            return tuple(
                scope.model_copy(update={"stations": frozenset({station})})
                for station in sorted(scope.stations, key=str)
            )
        if scope.level is ScopeLevel.DEPLOYMENTS:
            return tuple(
                scope.model_copy(update={"deployments": frozenset({deployment})})
                for deployment in sorted(scope.deployments, key=str)
            )
        if scope.level is ScopeLevel.BATCHES:
            return tuple(
                scope.model_copy(update={"batches": frozenset({batch})})
                for batch in sorted(scope.batches, key=str)
            )
        return (scope,)

    def summarise_conflict(
        self, scope: PartitionScope, shared_levels: tuple[PartitionScope, ...]
    ) -> LockConflict:
        """Say whose lock this is, since when, what she asked for and which levels collide.

        The lock records the level and no field, since it covers the level whatever fields her
        request asks (UC-06 main.2), so it names no asked field and the window says «with every
        field» (UC-06 E3.1).

        Steps that call it: get_lock_conflict 3 and list_scope_locks 3.

        Args:
            scope: The scope that the other coordinator asks for; it keeps the signature of the
                design, and the conflict reads its levels from ``shared_levels``.
            shared_levels: The levels of this lock that share a sequence with ``scope``, which
                the service finds from the reads of the other modules.

        Returns:
            The conflict.
        """
        del scope  # The caller already compared it with each level of the lock.
        return LockConflict(
            holder=self.holder,
            since=self.made_at,
            asked_for=self.scope,
            asked_fields=frozenset(),
            shared_levels=shared_levels,
        )


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # The diagram gives three; the record, the rule version and the species field add the rest.
class SpeciesConsensusSetting:
    """The threat categories and the sensitive mark one rule version gives one species.

    Example: Endangered on both lists for the mountain tapir.

    The setting is its own record, which a coordinator or an expert writes with a split or a merge
    of values, and a coordinator changes in UC-37 (D-265, D-946).

    Attributes:
        id: The setting's identifier, which is the identifier of its record.
        rule: The rule version that holds the setting.
        species: The species it settles (A208).
        field: The species field that holds the species.
        iucn_category: The category on the IUCN list, or None.
        national_category: The category on the national list, or None.
        sensitive: Whether the version marks the species sensitive.
        record: The identifier of the setting's record.
    """

    record_type: ClassVar[str] = "SpeciesConsensusSetting"

    id: RecordId
    rule: RecordId
    species: SpeciesId
    field: ObservationFieldId
    iucn_category: ThreatCategory | None
    national_category: ThreatCategory | None
    sensitive: bool
    record: RecordId

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes five parameters; the trusted time is the sixth.
        cls,
        rule: "ConsensusRule",
        species: "Species",
        iucn_category: ThreatCategory | None,
        national_category: ThreatCategory | None,
        *,
        sensitive: bool,
        made_at: dt.datetime,
    ) -> Self:
        """Create the setting that a species takes in the rule version in force.

        Steps that call it: split_value 7.1, merge_values 7.1 and update_consensus_rule 8.4.

        Args:
            rule: The rule version in force.
            species: The new species.
            iucn_category: The category it takes on the IUCN list.
            national_category: The category it takes on the national list.
            sensitive: Whether it takes the sensitive mark.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The setting, whose record is the setting itself.
        """
        identifier = RecordId(new_record_id(made_at))
        return cls(
            id=identifier,
            rule=rule.id,
            species=SpeciesId(species.id),
            field=species.field,
            iucn_category=iucn_category,
            national_category=national_category,
            sensitive=sensitive,
            record=identifier,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the setting as the body of its record.

        Returns:
            The rule version, the species with its field, the two categories and the mark.
        """
        return {
            "rule": str(self.rule),
            "species": str(self.species),
            "field": str(self.field),
            "iucn_category": None if self.iucn_category is None else self.iucn_category.value,
            "national_category": (
                None if self.national_category is None else self.national_category.value
            ),
            "sensitive": self.sensitive,
        }


class ReliabilityParts(TypedDict):
    """The attributes that every kind of Reliability shares, which each kind's reader fills."""

    person: PersonId
    value: float
    easy_score: float | None
    hard_score: float | None
    at_bound: bool


@dataclass(frozen=True, kw_only=True)
class Reliability:
    """The probability that one person's answer is right, as one calibration learned it.

    The probability holds for one species group or one field.

    The kinds of Reliability are FieldReliability and GroupReliability. Every reliability is one of
    these kinds.

    Attributes:
        person: The person it describes (A120).
        value: The reliability that the rule uses, inside her role's range (D-708).
        easy_score: Her score on easy fields; None in the roles' starting values (D-738).
        hard_score: Her score on hard fields; None in the roles' starting values.
        at_bound: Whether a bound of her role's range holds the value (UC-47 E4).
    """

    person: PersonId
    value: float
    easy_score: float | None
    hard_score: float | None
    at_bound: bool


@dataclass(frozen=True, slots=True)
class FieldConsensusSetting:
    """The agreeing answers one rule version asks of one restricted field.

    The setting is its own record, which the coordinator signs with the restriction (D-265,
    D-955).

    Attributes:
        id: The setting's identifier, which is the identifier of its record.
        rule: The rule version that holds the setting.
        field: The restricted field it settles (A114).
        agreeing_answers: How many agreeing answers make the field Final, from 1 to 10 (I-70).
        restriction: The record of the field's version that restricts it, so the setting counts
            only while that version counts.
        record: The identifier of the setting's record.
    """

    record_type: ClassVar[str] = "FieldConsensusSetting"

    id: RecordId
    rule: RecordId
    field: ObservationFieldId
    agreeing_answers: int
    restriction: RecordId
    record: RecordId

    @classmethod
    def create(  # pylint: disable=too-many-arguments  # The diagram fixes three; the version and the time add two.
        cls,
        rule: "ConsensusRule",
        field: ObservationField,
        agreeing_answers: int,
        *,
        restriction: RecordId,
        made_at: dt.datetime,
    ) -> Self:
        """Create the setting that the rule version in force gives a restricted field.

        Steps that call it: restrict_observation_field 7.1 and update_consensus_rule 8.2.

        Args:
            rule: The rule version in force.
            field: The restricted field.
            agreeing_answers: The number she chose.
            restriction: The record of the field's version that restricts it.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The setting, whose record is the setting itself.
        """
        identifier = RecordId(new_record_id(made_at))
        return cls(
            id=identifier,
            rule=rule.id,
            field=field.id,
            agreeing_answers=agreeing_answers,
            restriction=restriction,
            record=identifier,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the setting as the body of its record.

        Returns:
            The rule version, the field, the agreeing answers and the restricting version.
        """
        return {
            "rule": str(self.rule),
            "field": str(self.field),
            "agreeing_answers": self.agreeing_answers,
            "restriction": str(self.restriction),
        }


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method; its links and the version history of D-580 add the attributes.
class Individual:
    """One animal recognised by its natural marks.

    Example: a bear recognised by its chest. The catalogue keeps the animal with a code and
    reference photos.

    The individual is its own record: each change makes a new version, whose record supersedes
    the version it replaces, so the history keeps every earlier version (D-265, D-580). An
    instance is one version and never changes; a change returns the next version.

    Attributes:
        id: The individual's identifier, which is the identifier of its first record.
        species: The species it belongs to (A72).
        code: Its code, which no other individual of the organisation ever holds, in any
            species (I-16).
        description: The description of its marks; None when the expert wrote none.
        characteristics: The characteristics it carries, from its species' list (A74, I-73).
        confirmed: True for an individual that an expert keeps in the catalogue (D-286).
        deleted_at: When an expert deleted it; None while it is in the catalogue.
        state: Proposed, Confirmed, Merged or Deleted (derived).
        last_seen: The time of its last sighting; None before its first.
        sighting_count: The tracks whose individual field became Final on it (A79, derived).
        counting_answers: The answers that name it and still count (A87, derived).
        version: The version's number in the record history: 1 for the creation.
        record: The identifier of the version's record.
        supersedes: The record of the version that this one replaces; None for the creation.
        photos: Its reference photos (A75).
        appearances: The tracks on which a sighting, or an answer that still counts, names it; a
            merge reads them to refuse two individuals that share a sequence (UC-49 E4).
    """

    record_type: ClassVar[str] = "Individual"

    id: IndividualId
    species: SpeciesId
    code: str | None
    description: str | None
    characteristics: frozenset[CharacteristicId]
    confirmed: bool = True
    deleted_at: dt.datetime | None = None
    state: IndividualState = IndividualState.CONFIRMED
    last_seen: dt.datetime | None = None
    sighting_count: int = 0
    counting_answers: int = 0
    version: int = 1
    record: RecordId
    supersedes: RecordId | None = None
    photos: "tuple[ReferencePhoto, ...]" = ()
    appearances: "frozenset[Appearance]" = frozenset()

    @classmethod
    def create(
        cls,
        species: SpeciesId,
        code: str | None,
        description: str | None,
        characteristics: set[CharacteristicId],
        *,
        made_at: dt.datetime,
    ) -> Self:
        """Create version 1 of a new individual, in the catalogue or proposed by an answer.

        An individual with a code is one that an expert keeps in the catalogue. An individual with
        no code is Proposed: an expert's answer names it, and the rule gives it a code once the
        field becomes Final on it (I-68, UC-48 V1).

        Steps that call it: create_individual 4.1 and record_individual_answer 11.1.

        Args:
            species: The species it belongs to.
            code: Its code, or None for a proposed individual.
            description: The description of its marks, or None.
            characteristics: The characteristics it carries.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The individual's first version, whose record is the individual itself.
        """
        identifier = new_record_id(made_at)
        return cls(
            id=IndividualId(identifier),
            species=species,
            code=code,
            description=description or None,
            characteristics=frozenset(characteristics),
            confirmed=code is not None,
            state=IndividualState.CONFIRMED if code is not None else IndividualState.PROPOSED,
            record=RecordId(identifier),
        )

    def add_photos(
        self, photos: tuple[PhotoUpload, ...], *, added_at: dt.datetime, act: RecordId
    ) -> "list[ReferencePhoto]":
        """Create one reference photo of this individual for each photo the expert gives.

        Steps that call it: create_individual 5 and update_individual 4.

        Args:
            photos: The photos she gives, each with the flank it shows.
            added_at: The trusted time at which they enter the catalogue (D-371).
            act: The record of the individual's version that the act makes.

        Returns:
            The new photos, in the order she gave them.
        """
        return [
            ReferencePhoto.create(self.id, upload.flank, added_at, act=act, file=upload.file)
            for upload in photos
        ]

    def has_changed_since(self, version: int) -> bool:
        """Tell whether the version shown is no longer the one the expert read (UC-49 E3).

        Steps that call it: update_individual 3.

        Args:
            version: The number of the version she read.

        Returns:
            True when another version replaced it.
        """
        return self.version != version

    def remove_photos(self, media: frozenset[MediaId], *, act: RecordId) -> "list[RemovalRecord]":
        """Remove the photos that the expert replaces, each by a removal record (D-228).

        Steps that call it: update_individual 5.

        Args:
            media: The media of the photos she replaces.
            act: The record of the individual's version that the act makes.

        Returns:
            One removal for each photo of this individual that shows one of those media.
        """
        return [photo.destroy(act=act) for photo in self.photos if photo.medium in media]

    def mark_best_photo(
        self,
        medium: MediaId,
        *,
        made_at: dt.datetime,
        act: RecordId,
        leaving: frozenset[MediaId] = frozenset(),
    ) -> "list[ReferencePhoto]":
        """Mark one photo best and every other photo of this individual not best.

        Steps that call it: update_individual 6.

        Args:
            medium: The medium of the photo she marks.
            made_at: The trusted time of the act.
            act: The record of the individual's version that the act makes.
            leaving: The media of the photos that the same act removes, which stay unmarked.

        Returns:
            A new version of each photo whose mark changes; a photo already right stays out.
        """
        return [
            photo.mark_best(best=photo.medium == medium, made_at=made_at, act=act)
            for photo in self.photos
            if photo.medium not in leaving and photo.best != (photo.medium == medium)
        ]

    def revise(
        self,
        characteristics: set[CharacteristicId] | None,
        description: str | None,
        *,
        made_at: dt.datetime,
    ) -> "Individual":
        """Make the next version, with new characteristics or a corrected description.

        Every change of the individual makes a new version, photos alone included, because the
        version number tells an expert that someone else changed it since she read it (UC-49
        E3), and the photos of an act count only while its version counts (D-370).

        Steps that call it: update_individual 7 and merge_individuals 9.

        Args:
            characteristics: The characteristics she chose now; None keeps the current ones.
            description: The corrected description; None keeps it, an empty text clears it.
            made_at: The trusted time of the act, which starts the version's identifier.

        Returns:
            The next version, whose record supersedes this version's record.
        """
        return replace(
            self,
            characteristics=(
                self.characteristics if characteristics is None else frozenset(characteristics)
            ),
            description=self.description if description is None else description or None,
            version=self.version + 1,
            record=RecordId(new_record_id(made_at)),
            supersedes=self.record,
            photos=(),
        )

    def is_counted(self) -> bool:
        """Tell whether a sighting, or an answer that still counts, names the individual.

        Steps that call it: delete_individual 3.

        Returns:
            True when an expert may not delete it (UC-49 E2, D-286).
        """
        return self.sighting_count > 0 or self.counting_answers > 0

    def get_state(self) -> IndividualState:
        """Give the individual's state: Proposed, Confirmed, Merged or Deleted.

        Steps that call it: delete_individual 4, merge_individuals 5, merge_individuals 6 and
        record_individual_answer 4.

        Returns:
            The state.
        """
        return self.state

    def delete(self, *, at: dt.datetime) -> "Individual":
        """Make the version that marks the individual deleted.

        The record, the earlier versions and the code stay, so the code is never given again
        (D-226, D-228; Object-Oriented Analysis and Design for Information Systems, §12.6.3).

        Steps that call it: delete_individual 5.

        Args:
            at: The trusted time of the deletion (D-371).

        Returns:
            The next version, deleted at that time.
        """
        return replace(
            self,
            deleted_at=at,
            state=IndividualState.DELETED,
            version=self.version + 1,
            record=RecordId(new_record_id(at)),
            supersedes=self.record,
            photos=(),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the whole individual, so it stands alone.

        Returns:
            The individual's attributes and links as JSON values.
        """
        return {
            "individual": str(self.id),
            "species": str(self.species),
            "code": self.code,
            "description": self.description,
            "characteristics": [str(c) for c in sorted(self.characteristics, key=str)],
            "deleted_at": None if self.deleted_at is None else _instant(self.deleted_at),
            "version": self.version,
        }

    def refusal_with(self, other: "Individual") -> MergeRefusal | None:
        """Tell why an expert may not merge this individual with another, or None when she may.

        One animal cannot be of two species, nor on two tracks of one sequence at once. Two
        appearances on one track do not refuse, since the merge is what settles them (UC-49 E4,
        I-17, D-450).

        Steps that call it: merge_individuals 4 and get_merge_refusal 3.

        Args:
            other: The individual that would join this one.

        Returns:
            The refusal, naming one sequence in which they appear on two tracks; None when the
            two may merge.
        """
        if self.species != other.species:
            return MergeRefusal(reason=MergeRefusalReason.DIFFERENT_SPECIES, sequence=None)
        shared = {
            mine.sequence
            for mine in self.appearances
            for theirs in other.appearances
            if mine.sequence == theirs.sequence
            and mine.track is not None
            and theirs.track is not None
            and mine.track != theirs.track
        }
        if not shared:
            return None
        # Every computer names the same sequence when several qualify.
        return MergeRefusal(
            reason=MergeRefusalReason.TOGETHER_IN_ONE_SEQUENCE,
            sequence=min(shared, key=str),
        )

    def merge_with(self, absorbed: "Individual", *, made_at: dt.datetime) -> "Merge":
        """Create the merge in which this individual keeps its code and absorbs another.

        Steps that call it: merge_individuals 7.

        Args:
            absorbed: The individual that joins this one.
            made_at: The trusted time of the merge (D-371).

        Returns:
            The merge, which remembers both individuals as they are before it.
        """
        return Merge.create(self, absorbed, made_at)

    def move_photos_to(
        self, target: "Individual", *, merge: "Merge", made_at: dt.datetime
    ) -> "list[ReferencePhoto]":
        """Move each reference photo of this individual to the one that keeps its code.

        Steps that call it: merge_individuals 8.

        Args:
            target: The individual that keeps its code, in the version that the merge makes.
            merge: The merge that moves them.
            made_at: The trusted time of the merge.

        Returns:
            A new version of each photo, in the order the photos are shown; empty when this
            individual has none.
        """
        return [
            photo.move_to(target, made_at=made_at, act=target.record, merge=merge.id)
            for photo in self.photos
        ]

    def restore_photos(
        self, merge: "Merge", shown: "tuple[ReferencePhoto, ...]", *, made_at: dt.datetime
    ) -> "list[ReferencePhoto]":
        """Take back the photos that a merge moved, wherever the catalogue shows them now.

        Steps that call it: undo_merge 4.1.

        Args:
            merge: The merge that moved them.
            shown: The reference photos that the catalogue shows, each as its last record left
                it. A later merge may have sent a photo on, so the individual that holds it
                now need not be the one that kept its code in this merge.
            made_at: The trusted time of the undoing.

        Returns:
            A new version of each photo that the merge moved and the catalogue still shows; a
            photo that an expert removed meanwhile does not come back.
        """
        return [
            photo.move_to(self, made_at=made_at, act=self.record, merge=merge.id)
            for photo in shown
            if photo.id in merge.moved
        ]

    def restore_as_before(self, merge: "Merge", *, made_at: dt.datetime) -> "Individual":
        """Make the version that carries the characteristics and description it had before a merge.

        Steps that call it: undo_merge 4.2 and undo_merge 4.3.

        Args:
            merge: The merge that is undone.
            made_at: The trusted time of the undoing.

        Returns:
            The next version, whose record supersedes this version's record.
        """
        before = merge.kept_before if self.id == merge.kept else merge.absorbed_before
        return self.revise(
            set(before.characteristics),
            # An empty text clears a description, and None would keep the merged one.
            "" if before.description is None else before.description,
            made_at=made_at,
        )

    def describe(self) -> IndividualView:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual 3 and get_individual_by_code 3.
        """
        raise NotImplementedError

    def detail(self) -> IndividualDetail:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual_detail 3.
        """
        raise NotImplementedError

    def removal(self) -> IndividualRemoval:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual_removal 3.
        """
        raise NotImplementedError

    def use(self) -> IndividualUse:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual_use 3.
        """
        raise NotImplementedError

    def summarise(self) -> IndividualSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_individuals 3.
        """
        raise NotImplementedError

    def detail_before(self, merge: MergeId) -> IndividualDetail:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_merged_individuals 4.
        """
        raise NotImplementedError

    def merges(self) -> "set[Merge]":
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_merges 3.
        """
        raise NotImplementedError

    def to_candidate(self, track: TrackId) -> IndividualCandidate:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_candidate_individuals 4.
        """
        raise NotImplementedError

    def get_sightings(self) -> set[Track]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_individual_sightings 3.
        """
        raise NotImplementedError

    def status(self) -> IndividualStatus:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_individual_status 3.
        """
        raise NotImplementedError

    def get_code(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_tracks 3.3.1.2.
        """
        raise NotImplementedError

    def card_for(self, station: StationId) -> IndividualCard:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_known_individuals 5.
        """
        raise NotImplementedError

    def seen_at(self, station: StationId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_known_individuals 5.3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class FieldReliability(Reliability):
    """The probability that one person's answer to a field other than the species is right.

    One calibration learned the probability.

    A kind of Reliability, which it can replace everywhere (C11 of D-1066).

    Attributes:
        field: The field it concerns (A122).
    """

    field: ObservationFieldId


@dataclass(frozen=True, kw_only=True)
class ValueImport:
    """The last import of a list or a table into a field.

    The import keeps the values that it added, the names refused as already in use, the rows
    refused for a missing cell and the threat categories proposed to the coordinators. The person
    who gave the table reads the import right after the command. The refused rows exist only on
    the computer that read the table, so no record carries the import (UC-43 V2.2, E1.2).

    Attributes:
        added_values: The values that the table added.
        refused_names: The names of the rows refused because a value, a field or a species already
            holds a name, which get_value_import_result shows as «already in use» (UC-43 E1.2).
        incomplete_rows: The rows refused because they lack their name or, for the species field,
            their scientific name, each with its reason. The class diagram has no attribute for
            them, and the task of get_value_import_result decides how the screen names them.
        proposals: The threat categories proposed for the species that the table added.
    """

    added_values: frozenset[FieldValueId]
    refused_names: frozenset[str]
    incomplete_rows: tuple[RefusedRow, ...]
    proposals: frozenset[ThreatCategoryProposalId]

    def summarise(
        self,
        value_names: Mapping[FieldValueId, str],
        threats: tuple[ThreatProposal, ...],
    ) -> ValueImportResult:
        """Give what the person reads after a list or a table (UC-43 V2.2).

        A row that lacked a cell is in neither list, since the contract's result names the
        rows refused as already in use alone.

        Steps that call it: get_value_import_result 3.

        Args:
            value_names: The name of each value of the field.
            threats: The threat categories of the proposals that the table made.

        Returns:
            The names added, in the order of the field's list, and those refused.
        """
        return ValueImportResult(
            added=tuple(name for value, name in value_names.items() if value in self.added_values),
            refused=tuple(sorted(self.refused_names)),
            threat_proposals=threats,
        )


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=abstract-method,too-many-instance-attributes  # Its inherited bodies are skeletons; its record adds the group.
class Species(FieldValue):
    """A value of the species field: one taxon of the organisation's species list.

    Example: Tapirus pinchaque. The value carries its rank and its class, order and family.

    A kind of FieldValue whose method create takes another signature; point O9 of
    docs/code-layout.md gives the decision (C11 of D-1066). The species is its own record,
    whose body holds the whole value and its taxon; a later version of the value is a FieldValue
    record, since no change alters the taxon (UC-43 main-update.1).

    Attributes:
        scientific_name: The taxon's scientific name, which no other species holds (UC-43 E1).
        rank: The rank that its row shows: species or genus, or the family, order or class whose
            name it repeats (UC-43 V2).
        feeding_guild: The species' feeding guild, or None.
        taxonomic_group: The finest group that its row names, of its family, order or class, or
            None while it joins none (A196).
        groups: The group of each rank above the genus that the list gives it (A196), by which
            its answers count at that rank (D-293).
        sensitive: Whether the species is on the organisation's sensitive list; a coordinator
            decides it in UC-37, so a new species is not.
    """

    record_type: ClassVar[str] = "Species"

    scientific_name: str
    rank: TaxonRank
    feeding_guild: str | None = None
    taxonomic_group: TaxonomicGroupId | None = None
    groups: Mapping[TaxonRank, TaxonomicGroupId] = MappingProxyType({})
    sensitive: bool = False

    @classmethod
    def create(  # type: ignore[override]  # noqa: PLR0913, PLR0917  # pylint: disable=arguments-differ,too-many-arguments,too-many-positional-arguments  # The class diagram fixes the parameters.
        cls,
        field: ObservationField,
        name: MultilingualText,
        definition: MultilingualText | None,
        camtrap_term: str | None,
        scientific_name: str,
        rank: TaxonRank,
        feeding_guild: str | None,
        taxonomic_group: TaxonomicGroupId | None,
        added_at: dt.datetime,
        *,
        position: int,
        groups: Mapping[TaxonRank, TaxonomicGroupId] = MappingProxyType({}),
    ) -> Self:
        """Create version 1 of a new species of the species field, which the actor added.

        Steps that call it: add_field_values 8.3, update_observation_field 7.3, split_value 4.3 and
        merge_values 4.3.

        Args:
            field: The species field.
            name: The species' common name with its translations.
            definition: Its one-line definition, or None.
            camtrap_term: The Camtrap DP term it exports as, or None.
            scientific_name: Its scientific name.
            rank: The rank that its row shows.
            feeding_guild: Its feeding guild, or None.
            taxonomic_group: The finest group that its row names, or None.
            added_at: The trusted time of the act, which starts the new identifier (D-580).
            position: Its place in the field's list, from 0.
            groups: The group of each rank above the genus that its row names.

        Returns:
            The species' first version, whose record is the species itself.
        """
        identifier = new_record_id(added_at)
        return cls(
            id=FieldValueId(identifier),
            field=field.id,
            name=name,
            definition=definition,
            camtrap_term=camtrap_term or None,
            added_at=added_at,
            position=position,
            record=RecordId(identifier),
            scientific_name=scientific_name,
            rank=rank,
            feeding_guild=feeding_guild or None,
            taxonomic_group=taxonomic_group,
            groups=groups,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the whole value and its taxon.

        Returns:
            The body of the value, with its scientific name, rank, feeding guild and groups.
        """
        return {
            **super().body(),
            "scientific_name": self.scientific_name,
            "rank": self.rank.value,
            "feeding_guild": self.feeding_guild,
            "taxonomic_group": None if self.taxonomic_group is None else str(self.taxonomic_group),
            "taxonomic_groups": {rank.value: str(group) for rank, group in self.groups.items()},
        }

    def propose(
        self,
        proposed_by: PersonId,
        list: ThreatList,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
        category: ThreatCategory,
        *,
        made_at: dt.datetime,
    ) -> "ThreatCategoryProposal":
        """Propose a threat category for this species, which the table that listed it gave.

        Steps that call it: add_field_values 9.

        Args:
            proposed_by: The person who gave the table.
            list: The IUCN list or the national list.
            category: The category that the list gives the species.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The pending proposal (D-946).
        """
        return ThreatCategoryProposal.create(self, proposed_by, list, category, made_at=made_at)

    def add_individual(
        self, code: str | None, description: str | None, characteristics: set[CharacteristicId]
    ) -> Individual:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_individual 4 and record_individual_answer 11.
        """
        raise NotImplementedError

    def lists_wording(self, wording: MultilingualText) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_characteristic 3.
        """
        raise NotImplementedError

    def add_characteristic(self, wording: MultilingualText) -> "Characteristic":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_characteristic 4.
        """
        raise NotImplementedError

    def threat(self) -> SpeciesThreat:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_species_threat 3.
        """
        raise NotImplementedError

    def get_scientific_name(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_scope_species 5.
        """
        raise NotImplementedError

    def get_sensitive(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_scope_species 6.
        """
        raise NotImplementedError

    def get_rank(self) -> TaxonRank:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_species_list_ranks 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Appearance:
    """One track of one sequence on which a sighting or a counting answer names an individual.

    Attributes:
        sequence: The sequence.
        track: The track; None for a field of the whole sequence, which no merge compares.
    """

    sequence: SequenceId
    track: TrackId | None


@dataclass(frozen=True, slots=True)
class IndividualBefore:
    """What a merge changes of an individual, as it was before the merge (UC-49 V5).

    Attributes:
        characteristics: The characteristics it carried.
        description: Its description, or None when it had none.
    """

    characteristics: frozenset[CharacteristicId]
    description: str | None

    @classmethod
    def of(cls, individual: Individual) -> Self:
        """Read an individual's characteristics and description as they are now."""
        return cls(individual.characteristics, individual.description)

    @classmethod
    def read(cls, part: object) -> Self:
        """Read it back from the part of the merge's record body that ``body`` wrote."""
        if not isinstance(part, Mapping):
            message = f"a merge's record keeps each individual's earlier state, not {part!r}"
            raise TypeError(message)
        description = part["description"]
        return cls(
            frozenset(
                CharacteristicId(uuid.UUID(str(each))) for each in _items(part["characteristics"])
            ),
            None if description is None else str(description),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write it as a part of the merge's record body."""
        return {
            "characteristics": _id_list(self.characteristics),
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class Restoration:
    """What undoing a merge writes: both individuals as before it, and the photos that return.

    Attributes:
        kept: The next version of the individual that kept its code.
        absorbed: The next version of the individual that had joined it.
        photos: The photos that go back to the absorbed individual.
    """

    kept: Individual
    absorbed: Individual
    photos: "tuple[ReferencePhoto, ...]"


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # A merge keeps both individuals' earlier state, the photos it moved and the version of D-580.
class Merge:
    """The joining of two individual records found to be one animal.

    Undoing a merge brings both codes back and keeps the merge in the history. The merge is its
    own record: undoing it writes the next version, which supersedes the one it replaces, so the
    history keeps both (D-265, D-580, D-1015).

    Attributes:
        id: The merge's identifier, which is the identifier of its first record.
        kept: The individual whose code stays (A77).
        absorbed: The individual that joins it (A78).
        merged_at: When the merge was made.
        undone_at: When an expert undid it; None while it stands.
        kept_before: The kept individual's characteristics and description before the merge.
        absorbed_before: The absorbed individual's characteristics and description before it.
        moved: The reference photos that the merge moved to the kept individual.
        version: The version's number in the record history: 1 for the merge itself.
        record: The identifier of the version's record.
        supersedes: The record of the version that this one replaces; None for the merge itself.
    """

    record_type: ClassVar[str] = "Merge"

    id: MergeId
    kept: IndividualId
    absorbed: IndividualId
    merged_at: dt.datetime
    undone_at: dt.datetime | None = None
    kept_before: IndividualBefore
    absorbed_before: IndividualBefore
    moved: frozenset[ReferencePhotoId] = frozenset()
    version: int = 1
    record: RecordId
    supersedes: RecordId | None = None

    @classmethod
    def create(cls, kept: Individual, absorbed: Individual, merged_at: dt.datetime) -> Self:
        """Create the merge of two individuals, remembering how each one was.

        Steps that call it: merge_individuals 7.2.

        Args:
            kept: The individual whose code stays.
            absorbed: The individual that joins it.
            merged_at: The trusted time of the merge (D-371).

        Returns:
            The merge, whose record is the merge itself.
        """
        identifier = new_record_id(merged_at)
        return cls(
            id=MergeId(identifier),
            kept=kept.id,
            absorbed=absorbed.id,
            merged_at=merged_at,
            kept_before=IndividualBefore.of(kept),
            absorbed_before=IndividualBefore.of(absorbed),
            moved=frozenset(photo.id for photo in absorbed.photos),
            record=RecordId(identifier),
        )

    @classmethod
    def read(
        cls, body: Mapping[str, object], *, record: RecordId, supersedes: RecordId | None
    ) -> Self:
        """Read a merge back from the body of the version that counts.

        Args:
            body: The body that ``body`` wrote.
            record: The identifier of the version's record.
            supersedes: The record of the version it replaces, or None for the merge itself.

        Returns:
            The merge as that version holds it.
        """
        undone_at = body["undone_at"]
        return cls(
            id=MergeId(uuid.UUID(str(body["merge"]))),
            kept=IndividualId(uuid.UUID(str(body["kept"]))),
            absorbed=IndividualId(uuid.UUID(str(body["absorbed"]))),
            merged_at=dt.datetime.fromisoformat(str(body["merged_at"])),
            undone_at=None if undone_at is None else dt.datetime.fromisoformat(str(undone_at)),
            kept_before=IndividualBefore.read(body["kept_before"]),
            absorbed_before=IndividualBefore.read(body["absorbed_before"]),
            moved=frozenset(
                ReferencePhotoId(uuid.UUID(str(photo))) for photo in _items(body["moved"])
            ),
            version=int(str(body["version"])),
            record=record,
            supersedes=supersedes,
        )

    def undo(self, *, at: dt.datetime) -> "Merge":
        """Make the version that records when an expert undid the merge.

        Steps that call it: undo_merge 3.

        Args:
            at: The trusted time of the undoing (D-371).

        Returns:
            The next version, undone at that time; the merge stays in the history (D-1015).
        """
        return replace(
            self,
            undone_at=at,
            version=self.version + 1,
            record=RecordId(new_record_id(at)),
            supersedes=self.record,
        )

    def restore_individuals(
        self,
        kept: Individual,
        absorbed: Individual,
        *,
        shown: "tuple[ReferencePhoto, ...]",
        made_at: dt.datetime,
    ) -> Restoration:
        """Bring both individuals back as they were before the merge.

        Steps that call it: undo_merge 4. The class diagram gives this method no ``shown``: the
        kept individual's own photos name no photo of a merge that a later merge sent on, since
        that individual shows none.

        Args:
            kept: The individual that kept its code, as the catalogue shows it now.
            absorbed: The individual that had joined it, as the catalogue shows it now.
            shown: The photos that the merge moved and the catalogue still shows, wherever.
            made_at: The trusted time of the undoing.

        Returns:
            The next version of each individual, and the photos that return.
        """
        returned = absorbed.restore_as_before(self, made_at=made_at)
        return Restoration(
            kept=kept.restore_as_before(self, made_at=made_at),
            absorbed=returned,
            photos=tuple(returned.restore_photos(self, shown, made_at=made_at)),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record: the whole merge, so it stands alone.

        Returns:
            The merge's attributes, both individuals' earlier state and the photos it moved.
        """
        return {
            "merge": str(self.id),
            "kept": str(self.kept),
            "absorbed": str(self.absorbed),
            "merged_at": _instant(self.merged_at),
            "undone_at": None if self.undone_at is None else _instant(self.undone_at),
            "kept_before": self.kept_before.body(),
            "absorbed_before": self.absorbed_before.body(),
            "moved": _id_list(self.moved),
            "version": self.version,
        }

    def individuals(self) -> set[Individual]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_merged_individuals 3.
        """
        raise NotImplementedError

    def to_entry(self) -> MergeEntry:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_merges 3.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class NumberField(ObservationField):
    """An observation field answered with a number.

    Example: «Cuántos» or «Largo de la cola» in centimetres.

    A kind of ObservationField, which it can replace everywhere (C11 of D-1066).

    Attributes:
        unit: The unit of its answers, which no later version changes (UC-43 main-update.1).
    """

    unit: str

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record, with the unit of its answers.

        Returns:
            The body of the field and its unit.
        """
        return {**super().body(), "unit": self.unit}


@dataclass(frozen=True)
class ExpertsCheckChoice:
    """When the experts' check runs and who takes part, beside its size in OrganisationSettings.

    The experts answer the same Final sequences blind to measure their own error (UC-47 V6). The
    check runs once at the start, when the organisation's Final sequences first reach
    ``final_needed``, and then at each cause in ``when`` (D-726). By default every active expert
    takes part (D-742). A coordinator's record carries the whole choice, which the conceptual
    model leaves out, so Annotation keeps it with the size in its own file (D-1114).

    Attributes:
        when: The causes beyond the start: an expert joins or leaves, every campaign, or both.
        final_needed: The Final sequences that the organisation, or a campaign's survey, must
            hold before its first check; at least 1.
        experts: The experts and specialists she chose, or None while every active expert
            takes part, as in the starting settings.
        set_at: When she set the check, or None in the starting settings. A change of another
            setting carries the check along with this instant, which tells it from a check that
            she set again with the same people. No order of records reads it (D-694).
    """

    when: frozenset[ExpertsCheckTrigger]
    final_needed: int
    experts: frozenset[PersonId] | None
    set_at: dt.datetime | None = None

    def __post_init__(self) -> None:
        """Refuse a start at no Final sequence, since a check then draws from nothing.

        Raises:
            ValueError: When ``final_needed`` is below 1 (C9 of D-1066).
        """
        if self.final_needed < 1:
            message = f"the check waits for at least 1 Final sequence, not {self.final_needed}"
            raise ValueError(message)

    @classmethod
    def starting(cls) -> Self:
        """Give the choice of an organisation whose coordinators changed nothing yet.

        Every active expert checks at the start, once 100 Final sequences exist, and whenever an
        expert joins or leaves (D-726, D-742, D-743).

        Returns:
            The starting choice.
        """
        return cls(
            frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES}), final_needed=100, experts=None
        )

    @classmethod
    def from_body(cls, body: Mapping[str, JsonValue]) -> Self:
        """Read the choice back from the part of a settings record that ``body`` writes.

        Args:
            body: The choice's JSON object.

        Returns:
            The choice.
        """
        when = body["when"]
        experts = body["experts"]
        set_at = body["set_at"]
        return cls(
            frozenset(ExpertsCheckTrigger(str(cause)) for cause in _items(when)),
            final_needed=int(str(body["final_needed"])),
            experts=None
            if experts is None
            else frozenset(PersonId(uuid.UUID(str(person))) for person in _items(experts)),
            set_at=None if set_at is None else dt.datetime.fromisoformat(str(set_at)),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the choice as JSON, each list sorted so every computer writes the same text.

        Returns:
            The causes, the Final sequences needed, the chosen experts, or None for all, and when
            a coordinator set them.
        """
        return {
            "when": [cause.value for cause in sorted(self.when)],
            "final_needed": self.final_needed,
            "experts": None if self.experts is None else _id_list(self.experts),
            "set_at": None if self.set_at is None else self.set_at.isoformat(),
        }


@dataclass(frozen=True)
class OrganisationSettings:  # pylint: disable=too-many-instance-attributes  # One per setting.
    """The settings of the organisation that Annotation owns and keeps in its own file (D-1057).

    The settings hold the idle days of an assignment, the reminders, the national threat list, the
    size of the experts' check and the calibration schedule. A change is a new record that
    supersedes the last one, so a version keeps the record it came from (D-265, D-580).

    Attributes:
        organisation: The organisation the settings belong to.
        assignment_idle_days: The days without an answer that bring the notice of a silent
            assignment, at least 1 (UC-07 V6, V7).
        reminder_field_count: The doubtful fields outside any review batch that bring a reminder.
        reminder_wait_days: The days one doubtful field may wait before a reminder.
        national_threat_list: The national red list the organisation follows, or None.
        experts_check_size: The sequences the experts answer together to measure their error, at
            least 1 (D-743).
        experts_check: When the experts' check runs and who takes part (D-726, D-742).
        calibration_clock_on: Whether the Clock prepares calibrations; derived from the schedule.
        has_active_expert: Whether an active person holds an expert grant; derived from the
            people, and no record carries it.
        calibration_schedule: When the Clock calibrates, or None while it is off (D-712).
        record: The record of the version in force, or None for the starting settings, which no
            record carries.
    """

    organisation: OrganisationId
    assignment_idle_days: int
    reminder_field_count: int
    reminder_wait_days: int
    national_threat_list: str | None
    experts_check_size: int
    experts_check: ExpertsCheckChoice
    calibration_clock_on: bool
    has_active_expert: bool
    calibration_schedule: Schedule | None
    record: RecordId | None = None

    record_type: ClassVar[str] = "OrganisationSettings"

    def __post_init__(self) -> None:
        """Refuse idle days below 1, and an experts' check of no sequence.

        A notice after zero days tells of every assignment, and a check of no sequence measures
        nothing.

        Raises:
            ValueError: When the idle days or the check's size are below 1 (UC-07 E9, C9 of
                D-1066).
        """
        if self.assignment_idle_days < 1:
            message = f"the idle days are {self.assignment_idle_days}, and they start at 1"
            raise ValueError(message)
        if self.experts_check_size < 1:
            message = f"the experts check {self.experts_check_size} sequences, and they start at 1"
            raise ValueError(message)

    @classmethod
    def starting(cls, organisation: OrganisationId) -> Self:
        """Give the settings that an organisation has before any coordinator changes one.

        The values are the initial values of the conceptual model: 14 idle days (UC-07 V7.1),
        a reminder at 50 waiting fields or after 3 days, an experts' check of 100 sequences with
        its starting choice, no national list and the Clock off (D-712).

        Args:
            organisation: The organisation.

        Returns:
            The starting settings, which no record carries.
        """
        return cls(
            organisation,
            assignment_idle_days=14,
            reminder_field_count=50,
            reminder_wait_days=3,
            national_threat_list=None,
            experts_check_size=100,
            experts_check=ExpertsCheckChoice.starting(),
            calibration_clock_on=False,
            has_active_expert=False,
            calibration_schedule=None,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the settings as the body of their record.

        The two derived settings stay out, since a record never carries what follows from other
        data (D-235).

        Returns:
            The settings' fields as JSON values.
        """
        schedule = self.calibration_schedule
        return {
            "organisation": str(self.organisation),
            "assignment_idle_days": self.assignment_idle_days,
            "reminder_field_count": self.reminder_field_count,
            "reminder_wait_days": self.reminder_wait_days,
            "national_threat_list": self.national_threat_list,
            "experts_check_size": self.experts_check_size,
            "experts_check": self.experts_check.body(),
            "calibration_schedule": None
            if schedule is None
            else {
                "frequency": schedule.frequency.value,
                "day": schedule.day,
                "hour": schedule.hour,
            },
        }

    def change_calibration_schedule(
        self, schedule: CalibrationSchedule | None
    ) -> "OrganisationSettings":
        """Give the settings with a new schedule of the Clock, or with the Clock off (D-712).

        Steps that call it: set_calibration_schedule 4.

        Args:
            schedule: When the Clock prepares a calibration, every week or every month, on a day
                and at a whole hour; None turns the Clock off, as the frequency «never» does.

        Returns:
            The revised settings, which still name the record of the version they revise.

        Raises:
            ValueError: When a schedule says never, lacks its day or its hour, or sets an hour
                with minutes (UC-47 V4.1, P2 of set_calibration_schedule).
        """
        if schedule is None:
            return replace(self, calibration_schedule=None, calibration_clock_on=False)
        if schedule.frequency is ScheduleFrequency.NEVER:
            message = "a schedule that says never turns the Clock off, so it passes None instead"
            raise ValueError(message)
        day, hour = schedule.day, schedule.hour
        if day is None or hour is None:
            message = f"a schedule {schedule.frequency} needs its day and its hour"
            raise ValueError(message)
        # The conceptual model keeps the hour alone, so a time with minutes would lose them.
        if hour != dt.time(hour.hour):
            message = f"the Clock runs on the hour, not at {hour.isoformat()}"
            raise ValueError(message)
        # The window's choice and the stored schedule name each frequency alike, apart from
        # «never», which the stored settings keep as no schedule (D-712).
        frequency = CalibrationFrequency[schedule.frequency.name]
        return replace(
            self,
            calibration_schedule=Schedule(frequency, day, hour.hour),
            calibration_clock_on=True,
        )

    def change_experts_check(
        self, setting: ExpertsCheckSetting, set_at: dt.datetime
    ) -> "OrganisationSettings":
        """Give the settings with a new experts' check: its size, when it runs and who takes part.

        The class diagram passes the size alone; the record carries the whole setting, so every
        computer runs the check alike (D-1114).

        Steps that call it: set_experts_check 4.

        Args:
            setting: The sequences that the experts check, the Final sequences needed before the
                first check, the causes that start one and the experts who take part.
            set_at: When the coordinator set it.

        Returns:
            The revised settings, which still name the record of the version they revise.

        Raises:
            ValueError: When the setting asks for no sequence or waits for no Final sequence.
        """
        choice = ExpertsCheckChoice(
            setting.triggers,
            final_needed=setting.final_sequences_needed,
            experts=setting.experts,
            set_at=set_at,
        )
        return replace(self, experts_check_size=setting.sequences, experts_check=choice)

    def change_assignment_idle_days(self, days: int) -> "OrganisationSettings":
        """Give the settings with new idle days, for the whole organisation (UC-07 V7.1).

        Steps that call it: set_assignment_idle_days 4.

        Args:
            days: The new idle days, at least 1.

        Returns:
            The revised settings, which still name the record of the version they revise.

        Raises:
            ValueError: When the days are below 1.
        """
        return replace(self, assignment_idle_days=days)

    def get_calibration_schedule(self) -> CalibrationSchedule | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_calibration_schedule 4.
        """
        raise NotImplementedError

    def get_experts_check_size(self) -> int:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_experts_check_setting 4.
        """
        raise NotImplementedError


class CloudStamp:
    """The stamp of an act's arrival, which Synchronisation and membership owns (strike S9).

    An act arrives at the later of the two notary stamps of its record file, or at a coordinator's
    witness while no notary answers (D-371, D-908).
    """


REJECTION_REASON: Final = "rejection_reason"
"""The key that only the body of a proposal's rejection holds, beside the whole proposal."""


@dataclass(frozen=True, kw_only=True)
class ThreatCategoryProposal:
    """A threat category proposed for one species in the species table.

    A coordinator accepts or rejects the proposal. An expert's table only proposes: the list of
    sensitive species stays as it was until a coordinator accepts a category in UC-37 (D-946).

    The proposal is its own record. The state, the reason of a rejection and the rule version that
    accepted it are derived from later records, so a new proposal is pending. A rejection is a
    later record of the same type: it supersedes the proposal's record and carries the whole
    proposal with her reason, so the expert's notice needs no other record (UC-37 V3).

    Attributes:
        id: The proposal's identifier, which is the identifier of its record.
        species: The species it concerns (A69).
        threat_list: The IUCN list or the national list.
        category: The category that the list gives the species.
        state: Pending, accepted or rejected; a new proposal is pending.
        rejection_reason: Why a coordinator rejected it, or None.
        proposed_by: The person who gave the table (A70).
    """

    record_type: ClassVar[str] = "ThreatCategoryProposal"

    id: ThreatCategoryProposalId
    species: SpeciesId
    threat_list: ThreatList
    category: ThreatCategory
    state: ThreatCategoryProposalState = ThreatCategoryProposalState.PENDING
    rejection_reason: str | None = None
    proposed_by: PersonId

    @classmethod
    def create(
        cls,
        species: "Species",
        proposed_by: PersonId,
        list: ThreatList,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
        category: ThreatCategory,
        *,
        made_at: dt.datetime,
    ) -> Self:
        """Create a pending proposal of a threat category for a species.

        Steps that call it: add_field_values 9.1.

        Args:
            species: The species that the table lists.
            proposed_by: The person who gave the table.
            list: The IUCN list or the national list.
            category: The category that the list gives the species.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The proposal, whose record is the proposal itself.
        """
        return cls(
            id=ThreatCategoryProposalId(new_record_id(made_at)),
            species=SpeciesId(species.id),
            threat_list=list,
            category=category,
            proposed_by=proposed_by,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the proposal, or its rejection, as the body of a record.

        The state and the rule that accepted the proposal are not in it, since the arrivals of
        later records decide them. Only a rejection's body holds the key ``rejection_reason``.

        Returns:
            The body of the record.
        """
        body: dict[str, JsonValue] = {
            "proposal": str(self.id),
            "species": str(self.species),
            "threat_list": self.threat_list.value,
            "category": self.category.value,
            "proposed_by": str(self.proposed_by),
        }
        if self.rejection_reason is not None:
            body[REJECTION_REASON] = self.rejection_reason
        return body

    def get_state(self) -> ThreatCategoryProposalState:
        """Give the proposal's state on this computer.

        The arrived records give the state, and so does her own rejection that waits (D-577).

        Steps that call it: reject_threat_category_proposal 3.

        Returns:
            Pending, Accepted or Rejected, as Annotation's file holds it.
        """
        return self.state

    def reject(self, reason: str) -> "ThreatCategoryProposal":
        """Give the proposal as her rejection leaves it, for the record that the rejection writes.

        Steps that call it: reject_threat_category_proposal 4.

        Args:
            reason: Why the coordinator rejects the category.

        Returns:
            The proposal, Rejected, with her reason.
        """
        return replace(self, state=ThreatCategoryProposalState.REJECTED, rejection_reason=reason)

    def to_view(self, proposed_by: str) -> ThreatCategoryProposalView:
        """Describe the pending proposal as the rule page lists it (UC-37 V2.1).

        Steps that call it: list_threat_category_proposals 3.

        Args:
            proposed_by: The display name of the expert who gave the table (A70).

        Returns:
            The proposal, its species, list, category, author and time. The time comes from the
            identifier, a UUID version 7 that starts with its record's trusted time, to the
            millisecond (D-580).
        """
        milliseconds = self.id.int >> _UUID_TIME_SHIFT
        return ThreatCategoryProposalView(
            proposal=self.id,
            species=self.species,
            threat_list=self.threat_list,
            category=self.category,
            proposed_by=proposed_by,
            proposed_at=_UNIX_EPOCH + dt.timedelta(milliseconds=milliseconds),
        )


@dataclass(frozen=True)
class CalibrationPrepared:
    """The record that a calibration awaits (D-265 (every act is a record); UC-47 V1.2).

    The record carries no values: the coordinator who opens the calibration has it computed
    afresh on her computer (UC-47 V1.3).

    Attributes:
        id: The identifier, which is that of its record.
        organisation: The organisation whose Clock prepared it.
        coordinators: The coordinators whom the Desktop shell tells.
    """

    record_type: ClassVar[str] = "CalibrationPrepared"

    id: RecordId
    organisation: OrganisationId
    coordinators: frozenset[PersonId]

    @classmethod
    def create(
        cls, organisation: OrganisationId, coordinators: set[PersonId], *, made_at: dt.datetime
    ) -> Self:
        """Create the record of the Clock's preparation.

        Steps that call it: prepare_calibration 3.

        Args:
            organisation: The organisation whose Clock reached its time.
            coordinators: The coordinators in force.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The preparation.
        """
        return cls(RecordId(new_record_id(made_at)), organisation, frozenset(coordinators))

    def body(self) -> dict[str, JsonValue]:
        """Write the preparation as the body of its record.

        Returns:
            The organisation and the coordinators.
        """
        return {
            "organisation": str(self.organisation),
            "coordinators": _texts(self.coordinators),
        }


@dataclass(frozen=True, kw_only=True)
class TaxonomicGroup:
    """A class, order or family of the organisation's species list.

    Examples: Mammalia, Carnivora and Felidae. Experts and specialists take their specialties from
    these groups (D-768).

    The group is its own record: the table that names it gives it, and no later act changes it.

    Attributes:
        id: The group's identifier, which is the identifier of its record.
        name: The name as the table writes it.
        rank: Class, order or family.
        organisation: The organisation whose species list holds it (A197).
    """

    record_type: ClassVar[str] = "TaxonomicGroup"

    id: TaxonomicGroupId
    name: str
    rank: TaxonRank
    organisation: OrganisationId

    @classmethod
    def create(
        cls, name: str, rank: TaxonRank, organisation: OrganisationId, *, made_at: dt.datetime
    ) -> Self:
        """Create a group that the organisation's species list lacked.

        Steps that call it: add_field_values 7.

        Args:
            name: The name of the class, the order or the family.
            rank: Which of the three it is.
            organisation: The organisation whose list takes it.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The group, whose record is the group itself.
        """
        return cls(
            id=TaxonomicGroupId(new_record_id(made_at)),
            name=" ".join(name.split()),
            rank=rank,
            organisation=organisation,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the group as the body of its record.

        Returns:
            The body of the record.
        """
        return {
            "group": str(self.id),
            "name": self.name,
            "rank": self.rank.value,
            "organisation": str(self.organisation),
        }

    def summarise(self) -> TaxonomicGroupListItem:
        """Give the group's line in the list from which a specialty is chosen (D-768).

        Steps that call it: list_taxonomic_groups 4.

        Returns:
            The line.
        """
        return TaxonomicGroupListItem(group=self.id, name=self.name, rank=self.rank)


class GroupConsensusSetting:
    """The accepted rank one rule version gives one species group.

    Example: genus for small rodents.
    """

    accepted_rank: TaxonRank

    @classmethod
    def create(
        cls, rule: "ConsensusRule", species_group: SpeciesGroup, accepted_rank: TaxonRank
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: update_consensus_rule 8.3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class Characteristic:
    """A mark or trait on the list kept for a species that helps tell individuals apart.

    Example: a torn ear edge. Each version is a record signed by its author, as for observation
    fields (D-801, D-983), so the list's history keeps every earlier wording. An instance is
    one version and never changes, so its wording stays as the constructor checked it.

    Attributes:
        id: The characteristic's identifier, which is the identifier of its first record.
        species: The species whose list holds it (A73).
        wording: The wording with its translations, never empty (D-806).
        version: The version's number: 1 for the record that creates it.
        record: The identifier of the version's record.
        supersedes: The record of the version that this one replaces; None for the creation.
    """

    record_type: ClassVar[str] = "Characteristic"

    id: CharacteristicId
    species: SpeciesId
    wording: MultilingualText
    version: int
    record: RecordId
    supersedes: RecordId | None

    def __post_init__(self) -> None:
        """Refuse an empty wording, which no list may hold (D-806).

        Raises:
            ValueError: The wording is empty or holds only spaces.
        """
        if not self.wording.original.strip():
            message = "a characteristic needs a wording"
            raise ValueError(message)

    @classmethod
    def create(cls, species: SpeciesId, wording: MultilingualText, *, made_at: dt.datetime) -> Self:
        """Create version 1 of a new characteristic on a species' list.

        Steps that call it: create_characteristic 4.1.

        Args:
            species: The species whose list holds it.
            wording: Its wording.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The characteristic's first version.
        """
        identifier = new_record_id(made_at)
        return cls(
            id=CharacteristicId(identifier),
            species=species,
            wording=wording,
            version=1,
            record=RecordId(identifier),
            supersedes=None,
        )

    def reword(self, wording: MultilingualText, *, made_at: dt.datetime) -> "Characteristic":
        """Make the next version with the corrected wording.

        Every individual that carries the characteristic shows the new wording, since an
        individual names the characteristic and never copies its text (UC-49 V4.2).

        Steps that call it: update_characteristic 4.

        Args:
            wording: The corrected wording.
            made_at: The trusted time of the act.

        Returns:
            The next version, whose record supersedes this version's record.
        """
        return replace(
            self,
            wording=wording,
            version=self.version + 1,
            record=RecordId(new_record_id(made_at)),
            supersedes=self.record,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record.

        Returns:
            The characteristic, its species, its wording and its version number.
        """
        return {
            "characteristic": str(self.id),
            "species": str(self.species),
            "wording": wording_to_json(self.wording),
            "version": self.version,
        }

    def to_view(self) -> CharacteristicView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_characteristics 3 and list_known_individuals 5.1.
        """
        raise NotImplementedError


@dataclass(frozen=True)
class StretchRefill:
    """The act of asking the filling model to refill a stretch between two boxes of a track.

    fill_stretch writes it beside the removals of her boxes inside the stretch. Models and
    datasets reacts to this record and to no removal, because delete_boxes ends boxes too and
    PACHA fills no gap by itself (UC-02 V14.4, D-469), and because a stretch that holds none of
    her boxes ends none and still asks for a fill (UC-02 V14.4). The two ends stay.

    Attributes:
        sequence: The sequence of the track.
        stretch: The track and the frames that end the stretch.
    """

    record_type: ClassVar[str] = "StretchRefill"

    sequence: SequenceId
    stretch: TrackStretch

    def body(self) -> dict[str, JsonValue]:
        """Write the stretch as the body of its record; an instant is in microseconds.

        Returns:
            The sequence, the track and the two ends.
        """
        return {
            "sequence": str(self.sequence),
            "track": str(self.stretch.track),
            "first": _frame_body(self.stretch.first),
            "last": _frame_body(self.stretch.last),
        }


def _frame_body(frame: FrameRef) -> dict[str, JsonValue]:
    instant = None if frame.instant is None else frame.instant // _MICROSECOND
    return {"medium": str(frame.medium), "instant": instant}


class RemovalRecord:
    """The record of a deletion, which names the record that it removes (D-228, D-265)."""

    removed: RecordId

    record_type: ClassVar[str] = "RemovalRecord"

    def __init__(
        self,
        removed: RecordId,
        *,
        act: RecordId | None = None,
        removes: str | None = None,
        assignment: AssignmentId | None = None,
    ) -> None:
        """Name the record that the removal ends.

        Args:
            removed: The identifier of the record that no longer counts.
            act: For a reference photo, the record of the individual's version whose act
                removes it; the removal counts only while that version counts (D-370).
            removes: For an annotator's box, answer, behaviour span or drawn track, the type of
                the removed record, which sends the removal to the handler of that work.
            assignment: For a drawn track, her assignment, which judges the removal at its
                arrival, since a track belongs to no answer (D-370).
        """
        self.removed = removed
        self.act = act
        self.removes = removes
        self.assignment = assignment

    def body(self) -> dict[str, JsonValue]:
        """Write the removal as the body of its record.

        Returns:
            The removed record's identifier, and the act of a photo's removal or the type and
            assignment of an annotator's removal, as JSON values.
        """
        if self.removes is not None and self.assignment is not None:
            return {
                "removed": str(self.removed),
                "removes": self.removes,
                "assignment": str(self.assignment),
            }
        if self.removes is not None:
            return {"removed": str(self.removed), "removes": self.removes}
        if self.act is None:
            return {"removed": str(self.removed)}
        return {"removed": str(self.removed), "act": str(self.act)}


@dataclass(frozen=True, kw_only=True)
class GroupReliability(Reliability):
    """The probability that one person's species answer is right, for one species group.

    One calibration learned the probability.

    A kind of Reliability, which it can replace everywhere (C11 of D-1066).

    Attributes:
        species_group: The species group it concerns (A121).
    """

    species_group: SpeciesGroupId


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # A photo version has these parts.
class ReferencePhoto:
    """A photo of one flank of an individual, kept in the catalogue to recognise it.

    Attributes:
        id: The photo's identifier, which is the identifier of its first record.
        individual: The individual it shows (A75).
        flank: The flank it shows.
        best: True for the photo that the catalogue's list shows; False until an expert marks
            it, while the newest photo shows (UC-49 main-update.1).
        added_at: When it entered the catalogue (D-371).
        medium: The brought photo that Media keeps without its metadata (A76, D-354).
        record: The identifier of the photo's last record.
        supersedes: The record that this version replaces; None for the new photo.
        act: The record of the individual's version whose act made this version.
        file: The file she gave, which Media reads on her computer; None after the first
            version.
        moved_by: The merge that moved the photo to this individual or took it back; None for any
            other version.
    """

    record_type: ClassVar[str] = "ReferencePhoto"

    id: ReferencePhotoId
    individual: IndividualId
    flank: Flank
    best: bool = False
    added_at: dt.datetime
    medium: MediaId
    record: RecordId
    supersedes: RecordId | None = None
    act: RecordId
    file: str | None = None
    moved_by: MergeId | None = None

    @classmethod
    def create(  # pylint: disable=too-many-arguments  # The act of D-580 and the file Media reads join the diagram's parts.
        cls,
        individual: IndividualId,
        flank: Flank,
        added_at: dt.datetime,
        *,
        act: RecordId,
        file: str,
    ) -> Self:
        """Create a new reference photo from a photo the expert gives.

        The photo points to the brought photo that Media keeps for it, whose identifier
        ``kept_photo`` derives from the photo's own, so Media's reaction to the record and the
        catalogue name the same medium on every computer (A76, D-1056).

        Steps that call it: create_individual 5.2 and update_individual 4.2.

        Args:
            individual: The individual it shows.
            flank: The flank it shows.
            added_at: When it enters the catalogue.
            act: The record of the individual's version that the act makes.
            file: The file she gave.

        Returns:
            The new photo.
        """
        identifier = new_record_id(added_at)
        return cls(
            id=ReferencePhotoId(identifier),
            individual=individual,
            flank=flank,
            added_at=added_at,
            medium=kept_photo(ReferencePhotoId(identifier)),
            record=RecordId(identifier),
            act=act,
            file=file,
        )

    def destroy(self, *, act: RecordId) -> RemovalRecord:
        """Remove the photo from the catalogue; its earlier versions stay in the history.

        Steps that call it: update_individual 5.1.

        Args:
            act: The record of the individual's version whose act removes it.

        Returns:
            The removal, which names the photo.
        """
        return RemovalRecord(RecordId(self.id), act=act)

    def mark_best(self, *, best: bool, made_at: dt.datetime, act: RecordId) -> "ReferencePhoto":
        """Make the version of the photo with its new mark.

        Steps that call it: update_individual 6.1.

        Args:
            best: Whether the catalogue's list shows this photo.
            made_at: The trusted time of the act.
            act: The record of the individual's version whose act marks it.

        Returns:
            The photo's next version, whose record supersedes its last record.
        """
        return replace(
            self,
            best=best,
            record=RecordId(new_record_id(made_at)),
            supersedes=self.record,
            act=act,
            file=None,
            moved_by=None,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as the body of its record.

        Returns:
            The photo's attributes, its individual and its act as JSON values; a version that a
            merge made also names the merge.
        """
        body: dict[str, JsonValue] = {
            "photo": str(self.id),
            "individual": str(self.individual),
            "act": str(self.act),
            "flank": self.flank.value,
            "best": self.best,
            "added_at": _instant(self.added_at),
            "medium": str(self.medium),
            "file": self.file,
        }
        # The key appears only for a move, so the body of any other version stays as the records
        # written before the merge kept it (D-1093).
        if self.moved_by is not None:
            body["moved_by"] = str(self.moved_by)
        return body

    def move_to(
        self, individual: Individual, *, made_at: dt.datetime, act: RecordId, merge: MergeId
    ) -> "ReferencePhoto":
        """Make the version of the photo that belongs to another individual.

        A merge moves the photos of the absorbed individual to the one that keeps its code, and
        undoing the merge moves them back (UC-49 V1, V5).

        Steps that call it: merge_individuals 8.1 and undo_merge 4.1.1.

        Args:
            individual: The individual that holds the photo from now on.
            made_at: The trusted time of the act.
            act: The record of that individual's version whose act moves the photo.
            merge: The merge that moves it or takes it back.

        Returns:
            The photo's next version, whose record supersedes its last record.
        """
        return replace(
            self,
            individual=individual.id,
            record=RecordId(new_record_id(made_at)),
            supersedes=self.record,
            act=act,
            file=None,
            moved_by=merge,
        )

    def to_view(self) -> PhotoView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_individual 3.1, get_individual_by_code 3.1, get_individual_detail
        3.1 and list_individuals 3.1.
        """
        raise NotImplementedError

    def view(self) -> ReferencePhotoView:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_known_individuals 5.2.
        """
        raise NotImplementedError


class ModelPrecision:
    """One model's precision for one category, as one calibration learned it.

    The category is a value that the model predicts.
    """

    precision: float
    model: ModelId

    @classmethod
    def create(
        cls, calibration: "Calibration", model: ModelId, value: FieldValueId, precision: float
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: accept_calibration 8.5.1 and return_to_calibration 6.5.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class RoleAverage:
    """One role's average reliability in a calibration.

    Each person's learned value is pulled toward this average. The calibration keeps one for the
    annotator role and one for the expert role, which a specialist reads (A123, D-722).

    Attributes:
        role: The annotator or the expert role.
        average: The share of right answers over every checked answer of the role.
        easy_average: The same over the random checks.
        hard_average: The same over the escalated checks.
        pull_strength: K, the imaginary answers at the average.
        box_miss: The role's average box miss; None until a calibration learns boxes (D-709).
        span_weight: The role's behaviour-span weight; None until a calibration learns spans.
    """

    role: Role
    average: float
    easy_average: float
    hard_average: float
    pull_strength: float
    box_miss: float | None = None
    span_weight: float | None = None


@dataclass(frozen=True, kw_only=True)
class AuditDisagreement:
    """A field of a sequence that the audit sends to the experts.

    One of the audit's two models is surer of another value than the rule on that field.

    Attributes:
        found_by: The model that found it (D-739).
        confidence: How sure that model is of its value.
        field_of_a_sequence: The field it doubts (A130).
        preferred_value: The value the model prefers (A131).
    """

    found_by: AuditModel
    confidence: float
    field_of_a_sequence: FieldOfASequenceId
    preferred_value: FieldValueId


@dataclass(frozen=True, kw_only=True)
class RuleSettings:
    """The settings that one version of the rule gives the fields, groups and species it names.

    Attributes:
        number_fields: The range and the tolerance of each number field (A238, D-803).
        restricted_fields: The agreeing answers of each restricted field (A114, D-955).
        groups: The species groups, each with its species and its accepted rank (A67, A207, D-294).
        species: The threat categories and the sensitive mark of each species (A208, D-696).
        accepted_proposals: The threat category proposals that the version takes in (A209).
    """

    number_fields: tuple[NumberFieldLimits, ...] = ()
    restricted_fields: tuple[RestrictedFieldAgreement, ...] = ()
    groups: SpeciesGroups = NO_GROUPS
    species: tuple[SpeciesThreat, ...] = ()
    accepted_proposals: frozenset[ThreatCategoryProposalId] = frozenset()

    @classmethod
    def of(cls, parameters: RuleParameters, groups: SpeciesGroups) -> Self:
        """Take the settings that a coordinator gives with the values of a new version.

        A species she marks sensitive keeps a setting even when she gives it no threat category,
        since a Data Deficient species is sensitive only by her hand (D-1000). Without the
        setting, the version would lose that mark.

        Args:
            parameters: The parameters she confirmed.
            groups: The species groups of the version, those she forms with their identifiers.

        Returns:
            The settings, in the order she gave them; the species marked sensitive by hand alone
            follow, ordered by identifier.
        """
        categorised = {threat.species for threat in parameters.threat_categories}
        by_hand = sorted(parameters.sensitive_species - categorised, key=str)
        species = (
            *(
                threat.model_copy(
                    update={"sensitive": threat.species in parameters.sensitive_species}
                )
                for threat in parameters.threat_categories
            ),
            *(
                SpeciesThreat(species=each, iucn=None, national=None, sensitive=True)
                for each in by_hand
            ),
        )
        return cls(
            number_fields=parameters.number_field_limits,
            restricted_fields=parameters.restricted_field_agreements,
            groups=groups,
            species=species,
            accepted_proposals=parameters.accepted_proposals,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the settings as the part of a version's record body that holds them.

        Returns:
            One list per kind of setting, each item as its JSON object.
        """
        proposals: list[JsonValue] = [
            str(each) for each in sorted(self.accepted_proposals, key=str)
        ]
        return {
            # JSON has no infinity, so a number field's open upper end travels as null (D-803).
            "number_fields": [
                {
                    **each.model_dump(mode="json"),
                    "range_high": None if math.isinf(each.range_high) else each.range_high,
                }
                for each in self.number_fields
            ],
            "restricted_fields": [each.model_dump(mode="json") for each in self.restricted_fields],
            "accepted_ranks": [
                {
                    "species_group": str(each.group.id),
                    "name": each.group.name,
                    "rank": each.accepted_rank.value,
                    # A set has no order, so the identifiers' order gives equal groups one body.
                    "species": _texts(each.species),
                }
                for each in self.groups.given
            ],
            "species": [each.model_dump(mode="json") for each in self.species],
            "accepted_proposals": proposals,
        }


@dataclass(frozen=True, kw_only=True)
class ConsensusRule:
    """One version of the organisation's consensus rule.

    The version holds every parameter of the rule's two algorithms as one coordinator signed
    them, with the settings of the fields, groups and species it names. Version 8, for example,
    raised the minimum of agreeing people from 3 to 4. A version is in force from its arrival
    until the next version's arrival (D-371, D-1095), so its arrival and its span live in the
    module's file, which the handler of its record writes.

    The class diagram's 18 parameters live in ``values``, the same RuleValues that the founding
    gives version 1, so one list of names serves the record, the table and the defaults.

    Attributes:
        id: The identifier of the version's record. Version 1 takes an identifier derived from the
            founding record that carries it (D-1098).
        number: The version's number; each signed version adds one to the version it replaces.
        organisation: The organisation it rules (A113).
        signed_by: The coordinator who signed it (A206).
        signed_at: When she signed it, by the trusted clock.
        values: The 18 parameters. The detector's vote holds whole millionths of a point.
        settings: The settings of the fields, groups and species it names.
    """

    record_type: ClassVar[str] = "ConsensusRule"

    id: RecordId
    number: RuleVersionNumber
    organisation: OrganisationId
    signed_by: PersonId
    signed_at: dt.datetime
    values: RuleValues
    settings: RuleSettings = RuleSettings()

    def add_number_field(
        self,
        field: ObservationField,
        range: Interval[float],  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
        tolerance: float,
    ) -> "NumberFieldSetting":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: create_observation_field 7.
        """
        raise NotImplementedError

    def add_species_settings(
        self, new_species: list[FieldValue], from_values: set[FieldValueId], *, made_at: dt.datetime
    ) -> list[SpeciesConsensusSetting]:
        """Give each new species the threat categories and the sensitive mark of what it replaces.

        A split gives each new species the setting of the one value it replaces, and a merge gives
        the new species the setting of the most threatened value it replaces. A value that the
        version gives no setting is not threatened and not sensitive. A coordinator changes the
        settings in UC-37 (UC-43 V3, D-946).

        Steps that call it: split_value 7 and merge_values 7.

        Args:
            new_species: The values that the split or merge added; only a species takes a setting.
            from_values: The values that they replace.
            made_at: The trusted time of the act, which starts each new identifier (D-580).

        Returns:
            One setting for each new species, in the order given.
        """
        taken = most_threatened(self.settings.species, from_values)
        return [
            SpeciesConsensusSetting.create(
                self,
                each,
                None if taken is None else taken.iucn,
                None if taken is None else taken.national,
                sensitive=taken is not None and taken.sensitive,
                made_at=made_at,
            )
            for each in new_species
            if isinstance(each, Species)
        ]

    def restrict_field(
        self,
        field: ObservationField,
        agreeing_answers: int,
        *,
        restriction: RecordId,
        made_at: dt.datetime,
    ) -> FieldConsensusSetting:
        """Ask the restricted field the agreeing answers that she chose.

        Steps that call it: restrict_observation_field 7.

        Args:
            field: The field that she restricts.
            agreeing_answers: The number she chose.
            restriction: The record of the field's version that restricts it.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The setting.
        """
        return FieldConsensusSetting.create(
            self, field, agreeing_answers, restriction=restriction, made_at=made_at
        )

    def get_number(self) -> RuleVersionNumber:
        """Give the version's number, which a new version compares with the one she read.

        Steps that call it: accept_calibration 3 and update_consensus_rule 5.

        Returns:
            The number.
        """
        return self.number

    def save_audit(
        self, findings: list[AuditFinding], flagged_annotators: set[PersonId]
    ) -> "Audit":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: accept_calibration 7 and decline_calibration 3.
        """
        raise NotImplementedError

    def save_calibration(
        self,
        values: CalibrationValues,
        accepted_by: PersonId,
        replaced: "Calibration | None",
        audit: "Audit | None",
    ) -> "Calibration":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: accept_calibration 8 and return_to_calibration 6.
        """
        raise NotImplementedError

    def starting_values(self) -> CalibrationValues:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: return_to_calibration 5.
        """
        raise NotImplementedError

    @classmethod
    def create(
        cls,
        organisation: OrganisationId,
        signed_by: PersonId,
        signed_at: dt.datetime,
        replaces: "ConsensusRule",
        parameters: RuleParameters,
    ) -> Self:
        """Make the version that a coordinator signs over the version in force.

        The detector's vote is a log-odds value, so the version keeps it in whole millionths of a
        point, the form in which every computer adds the vote (D-1044). A vote of 1.3900004
        points becomes 1.39.

        Steps that call it: update_consensus_rule 8.

        Args:
            organisation: The organisation it rules (A113).
            signed_by: The coordinator who signs it (A206).
            signed_at: The trusted time of the signature, which also starts its identifier
                (D-580).
            replaces: The version in force that it replaces (A205).
            parameters: The values and settings she confirmed, each inside its range.

        Returns:
            The new version, numbered one above the version it replaces. Each species group that
            she forms takes an identifier that starts with the time of the signature.

        Raises:
            InvalidInputError: The species groups break a rule of SpeciesGroups.
        """
        groups = SpeciesGroups.of(
            parameters.accepted_ranks, organisation, replaces.settings.groups, made_at=signed_at
        )
        entered = {name: getattr(parameters, name) for name in RULE_PARAMETERS}
        entered["detector_blank_weight"] = (
            fixed_points(parameters.detector_blank_weight) / MILLIONTHS
        )
        return cls(
            id=RecordId(new_record_id(signed_at)),
            number=RuleVersionNumber(replaces.number + 1),
            organisation=organisation,
            signed_by=signed_by,
            signed_at=signed_at,
            values=RuleValues(**entered),
            settings=RuleSettings.of(parameters, groups),
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the version as its record's body.

        The body names the version it replaces by number, since version 1 has no record of its
        own: the founding record carries it (D-1098). The detector's vote travels as an integer
        of millionths, so no computer reads it back through a decimal fraction (D-1044).

        Returns:
            The organisation, the number replaced, the values and the settings.
        """
        values: dict[str, JsonValue] = {
            name: getattr(self.values, name)
            for name in RULE_PARAMETERS
            if name != "detector_blank_weight"
        }
        values["detector_blank_weight_millionths"] = fixed_points(self.values.detector_blank_weight)
        return {
            "organisation": str(self.organisation),
            "replaces": self.number - 1,
            "values": values,
            **self.settings.body(),
        }

    def to_change(self) -> RuleChange:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_latest_rule_change 3.
        """
        raise NotImplementedError

    def describe(
        self, signed_by: str, replaced: "ConsensusRule | None", sensitive: frozenset[SpeciesId]
    ) -> ConsensusRuleVersion:
        """Describe the version as the rule page shows it, with the values it replaced.

        The version keeps its signer's identifier and the identifier of the version it replaced,
        so the caller reads her name and the replaced values from their own rows.

        Steps that call it: get_consensus_rule 3.

        Args:
            signed_by: The display name of the coordinator who signed it (A206).
            replaced: The version it replaced (A205); None for version 1.
            sensitive: The species it marks sensitive.

        Returns:
            Its number, parameters, signer, signing time and each value it changed.
        """
        return ConsensusRuleVersion(
            version=self.number,
            parameters=parameters_of(self.values, self.settings, sensitive),
            signed_by=signed_by,
            signed_at=self.signed_at,
            replaced=()
            if replaced is None
            else (
                *changed_values(replaced.values, self.values),
                *setting_changes(replaced.settings, self.settings),
            ),
        )

    def describe_parameters(self) -> list[RuleParameterInfo]:
        """List each parameter with its value, default, definition, effect and range (D-692).

        Steps that call it: list_rule_parameters 3.

        Returns:
            One item per parameter, in the order of RuleValues.
        """
        return describe_parameters(self.values)

    def draw(self, sequence: SequenceId, last_final_arrival: dt.datetime) -> float:
        """Derived query: computes its answer from stored data and changes nothing.

        The value hashes the sequence, this version's number and the arrival, so every computer
        draws the same sequences (D-1085, D-1092, D-1095). The sequence enters the random check
        below random_check_share, and a Final blank of it enters the blank sweep below
        blank_audit_share.

        Steps that call it: get_sequence_view 11.

        Args:
            sequence: The sequence.
            last_final_arrival: The arrival stamp of the record that made its last field Final.
                The caller picks the version in force at that arrival and calls its ``draw``,
                as the definition ``drawn`` of get_sequence_view does (D-1095).

        Returns:
            The sequence's value in the draw, from 0 up to 1.
        """
        return draw(sequence, self.number, last_final_arrival)


@dataclass(frozen=True, kw_only=True)
class Audit:
    """One run of the audit of the rule.

    PACHA keeps the run whether the coordinator accepts the calibration or keeps the values in use.
    The run's record goes to every computer, while the flagged annotators go in a record of their
    own, AuditFlags, which only coordinators read (UC-47 main.4, D-960).

    Attributes:
        id: The identifier, which is that of its record.
        organisation: The organisation whose rule it audited.
        made_at: When it was made.
        ran_under: The rule version it ran under (A236).
        disagreements: The fields it sends to the experts (A129).
    """

    record_type: ClassVar[str] = "Audit"

    id: RecordId
    organisation: OrganisationId
    made_at: dt.datetime
    ran_under: RecordId
    disagreements: tuple[AuditDisagreement, ...]

    @classmethod
    def create(
        cls, rule: ConsensusRule, made_at: dt.datetime, findings: Iterable[AuditFinding]
    ) -> Self:
        """Create the audit of a preview with one disagreement per finding.

        Steps that call it: accept_calibration 7.2 and 7.4, and decline_calibration 3.2 and 3.4.

        Args:
            rule: The rule version in force, which the audit ran under.
            made_at: The trusted time of the act, which starts the new identifier (D-580).
            findings: The preview's findings, each a field above the audit line (I-71).

        Returns:
            The audit.
        """
        return cls(
            id=RecordId(new_record_id(made_at)),
            organisation=rule.organisation,
            made_at=made_at,
            ran_under=rule.id,
            disagreements=tuple(
                AuditDisagreement(
                    found_by=finding.found_by,
                    confidence=finding.confidence,
                    field_of_a_sequence=finding.field,
                    preferred_value=finding.preferred_value,
                )
                for finding in findings
            ),
        )

    def flag_annotators(self, annotators: Collection[PersonId]) -> "AuditFlags":
        """Name the annotators that the calibration flags, in a record of their own.

        Steps that call it: accept_calibration 7.3 and decline_calibration 3.3.

        Args:
            annotators: The flagged annotators; possibly none.

        Returns:
            The flags, which name this audit.
        """
        return AuditFlags(self.id, self.ran_under, frozenset(annotators))

    def body(self) -> dict[str, JsonValue]:
        """Write the audit as the body of its record.

        Returns:
            The organisation, the rule version and each disagreement.
        """
        return {
            "organisation": str(self.organisation),
            "ran_under": str(self.ran_under),
            "disagreements": [
                {
                    "found_by": each.found_by.value,
                    "confidence": each.confidence,
                    "field_of_a_sequence": str(each.field_of_a_sequence),
                    "preferred_value": str(each.preferred_value),
                }
                for each in self.disagreements
            ],
        }


@dataclass(frozen=True)
class AuditFlags:
    """The annotators that one audit flags for agreeing with the experts too often (A118, D-960).

    The record goes in the coordinators' folder, which no annotator's computer receives, and
    the flag weighs nothing in the vote.

    Attributes:
        audit: The audit whose flags it carries.
        ran_under: The rule version the audit ran under, so the flags may arrive first.
        annotators: The flagged annotators.
    """

    record_type: ClassVar[str] = "AuditFlags"

    audit: RecordId
    ran_under: RecordId
    annotators: frozenset[PersonId]

    def body(self) -> dict[str, JsonValue]:
        """Write the flags as the body of their record.

        Returns:
            The audit and the annotators.
        """
        return {
            "audit": str(self.audit),
            "ran_under": str(self.ran_under),
            "annotators": _texts(self.annotators),
        }


@dataclass(frozen=True, kw_only=True)
class Calibration:  # pylint: disable=too-many-instance-attributes  # The links of C59.
    """The signed record that sets each person's reliability and each model's precision.

    The reliability holds per species group and field, the precision per category, and both come
    from the fields that an expert confirmed. The calibration counts from its arrival, when it is
    the first of those that replace the same one and no newer rule version arrived before it
    (D-710, UC-47 E7). Its number, one above the number it replaces, follows from that.

    Attributes:
        id: The calibration's identifier, which the preview made (UC-47 notes).
        organisation: The organisation whose rule it calibrates.
        signed_at: When the coordinator signed it.
        accepted_by: The coordinator who signed it (A117).
        computed_under: The rule version it was computed under (A115).
        replaced: The calibration it replaces (A116); None for the first.
        audit: The audit saved with it (A237); None for a return, which carries no audit.
        values: The values it sets.
    """

    record_type: ClassVar[str] = "Calibration"

    id: CalibrationId
    organisation: OrganisationId
    signed_at: dt.datetime
    accepted_by: PersonId
    computed_under: RecordId
    replaced: CalibrationId | None
    audit: RecordId | None
    values: CalibrationValues

    def get_replacement(self) -> "Calibration | None":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: accept_calibration 6.
        """
        raise NotImplementedError

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The links of C59.
        cls,
        rule: ConsensusRule,
        accepted_by: PersonId,
        signed_at: dt.datetime,
        replaced: CalibrationId | None,
        audit: "Audit | None",
        values: CalibrationValues,
        *,
        identifier: CalibrationId | None = None,
    ) -> Self:
        """Create a calibration that the coordinator signs.

        Steps that call it: accept_calibration 8.2 and return_to_calibration 6.2.

        Args:
            rule: The rule version in force, which it was computed under.
            accepted_by: The coordinator who signs it.
            signed_at: The trusted time of her signature (D-371).
            replaced: The calibration counted now; None when none is.
            audit: The audit saved with it; None for a return.
            values: The values it sets.
            identifier: The preview's identifier; None makes a new one that starts with the time.

        Returns:
            The calibration.
        """
        return cls(
            id=CalibrationId(new_record_id(signed_at)) if identifier is None else identifier,
            organisation=rule.organisation,
            signed_at=signed_at,
            accepted_by=accepted_by,
            computed_under=rule.id,
            replaced=replaced,
            audit=None if audit is None else audit.id,
            values=values,
        )

    def get_values(self) -> CalibrationValues:
        """Give the values that this calibration sets, which a return copies.

        Steps that call it: return_to_calibration 4.

        Returns:
            The values.
        """
        return self.values

    def body(self) -> dict[str, JsonValue]:
        """Write the calibration as the body of its record.

        Every computer uses these values as they are and never computes them again (TC-12).

        Returns:
            The calibration's identifier, its links and its values.
        """
        values = self.values
        return {
            "calibration": str(self.id),
            "organisation": str(self.organisation),
            "computed_under": str(self.computed_under),
            "replaced": None if self.replaced is None else str(self.replaced),
            "audit": None if self.audit is None else str(self.audit),
            "group_reliabilities": [
                {**_reliability_body(each), "species_group": str(each.species_group)}
                for each in values.group_reliabilities
            ],
            "field_reliabilities": [
                {**_reliability_body(each), "field": str(each.field)}
                for each in values.field_reliabilities
            ],
            "drawing_weights": [each.model_dump(mode="json") for each in values.drawing_weights],
            "model_precisions": [each.model_dump(mode="json") for each in values.model_precisions],
            "role_averages": [
                {
                    "role": each.role.value,
                    "average": each.average,
                    "easy_average": each.easy_average,
                    "hard_average": each.hard_average,
                    "pull_strength": each.pull_strength,
                    "box_miss": each.box_miss,
                    "span_weight": each.span_weight,
                }
                for each in values.role_averages
            ],
        }

    def to_preview(self, first_computed_at: dt.datetime | None) -> CalibrationPreview:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_calibration_preview 5.
        """
        raise NotImplementedError

    def to_result(self) -> CalibrationResult:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_calibration_result 3.
        """
        raise NotImplementedError

    def to_entry(self) -> CalibrationEntry:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_counted_calibration 3 and list_calibrations 3.
        """
        raise NotImplementedError

    def warn_return(self, target: CalibrationId | None) -> ReturnWarning:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_return_warning 3.
        """
        raise NotImplementedError


def _texts(named: Iterable[uuid.UUID]) -> list[JsonValue]:
    # A body lists people or species in the order of their identifiers, the same on every computer.
    return [str(each) for each in sorted(named, key=str)]


def _reliability_body(each: Reliability) -> dict[str, JsonValue]:
    # The two scores stay None in the roles' starting values, which learned nothing (D-711).
    return {
        "person": str(each.person),
        "value": each.value,
        "easy_score": each.easy_score,
        "hard_score": each.hard_score,
        "at_bound": each.at_bound,
    }


@dataclass(frozen=True, kw_only=True)
class NumberFieldSetting:
    """The range and the tolerance one rule version gives one number field.

    Example: 0 to 120 cm and 2 cm for «Largo de la cola».

    The setting is its own record, which a coordinator signs with the rule version (D-265, D-932).

    Attributes:
        id: The setting's identifier, which is the identifier of its record.
        rule: The rule version that holds the setting.
        field: The number field it settles (A238).
        range: The lowest and the highest answer that PACHA accepts.
        tolerance: How far an answer may lie from the weighted median and still agree.
        record: The identifier of the setting's record.
    """

    record_type: ClassVar[str] = "NumberFieldSetting"

    id: RecordId
    rule: RecordId
    field: ObservationFieldId
    range: Interval[float]
    tolerance: float
    record: RecordId

    @classmethod
    def create(
        cls,
        rule: RecordId,
        field: ObservationFieldId,
        range: Interval[float],  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
        tolerance: float,
        *,
        made_at: dt.datetime,
    ) -> Self:
        """Create the first setting of a number field in the rule version in force.

        Steps that call it: create_observation_field 7.1 and update_consensus_rule 8.1.

        Args:
            rule: The identifier of the rule version in force; ConsensusRule is no data class
                yet, so the setting names the version by its identifier.
            field: The number field.
            range: The range the actor gave.
            tolerance: The tolerance the actor gave.
            made_at: The trusted time of the act, which starts the new identifier (D-580).

        Returns:
            The setting, whose record is the setting itself.
        """
        identifier = RecordId(new_record_id(made_at))
        return cls(
            id=identifier,
            rule=rule,
            field=field,
            range=range,
            tolerance=tolerance,
            record=identifier,
        )

    def body(self) -> dict[str, JsonValue]:
        """Write the setting as the body of its record.

        Returns:
            The rule version, the field, the range and the tolerance.
        """
        return {
            "rule": str(self.rule),
            "field": str(self.field),
            "lowest": self.range.start,
            "highest": self.range.end,
            "tolerance": self.tolerance,
        }


@dataclass(frozen=True, kw_only=True)
class ValueChange:
    """The last split or merge of the values of a field.

    The change keeps the values that the split or merge retired and the values that replace them
    (D-1057).
    """

    replaced_values: frozenset[FieldValueId]
    replacing_values: frozenset[FieldValueId]

    def summarise(self, views: Mapping[FieldValueId, FieldValueView]) -> ValueChangeResult:
        """Show the values that the split or merge retired and those that replace them.

        Steps that call it: get_value_change_result 3.

        Args:
            views: The view of each value of the field, in the order of the field's list.

        Returns:
            The retired values and the new ones, each in that order.
        """
        return ValueChangeResult(
            old_values=tuple(
                view for value, view in views.items() if value in self.replaced_values
            ),
            new_values=tuple(
                view for value, view in views.items() if value in self.replacing_values
            ),
        )


class DrawingWeight:
    """One person's box weight and behaviour-span weight in a calibration.

    The two weights count her boxes and her spans in the weighted medians.
    """

    box_miss: float
    box_weight: float
    span_weight: float

    @classmethod
    def create(
        cls, calibration: Calibration, person: PersonId, box_miss: float, span_weight: float
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: accept_calibration 8.4.1 and return_to_calibration 6.4.1.
        """
        raise NotImplementedError
