"""The read-only views of every module, with the data structures they return.

A module reads another module's data only through that module's views, from its file opened
read-only, and the views' data structures sit in the kernel (D-1038, D-1057). Each data structure is
a frozen copy of the class that owns the data, so a reader never changes it.

Every view keeps an OwnerFile, the owner's SQLite file, which it opens read-only for each read, so
SQLite itself refuses a write through a view. Publication and analysis reads several files at once
through AnalysisFiles, with DuckDB (D-1050).

tools/skeletons wrote the views from the class diagrams of every module; OwnerFile, ReadOnlyView,
AnalysisFiles and copy_of are written by hand.
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

# The views name the data structure Sequence, so the abstract sequence keeps its module's name.
import collections.abc
import datetime as dt
import json
import math
import shutil
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from functools import cache
from itertools import groupby
from operator import itemgetter
from pathlib import Path, PurePosixPath
from typing import Final, Self, cast
from uuid import UUID

from pacha.shared_kernel import dtos
from pacha.shared_kernel.backup_holdings import (
    DEPLOYMENTS_HELD,
    deployments_by_place,
    holdings_text,
)
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.clock_spans import (
    CardFileTime,
    CardStay,
    TimeStatus,
    unrecoverable_stretches,
)
from pacha.shared_kernel.copied_tables import CopiedTables, copying_tables, open_tables
from pacha.shared_kernel.dtos import (
    AgreementScope,
    AnalysisFilters,
    ArchiveSource,
    AssignmentSummary,
    BackupHeld,
    CardVisit,
    CategoryMapping,
    ClassificationTask,
    ControlPhotoOffer,
    DatasetVersionMark,
    DefaultLicences,
    ExclusionCount,
    ExportRequest,
    ExportScope,
    FieldNeed,
    FieldStateChange,
    HardwareHolder,
    InferenceRequest,
    InferenceScope,
    MediaSummary,
    ModelInUse,
    ModelSummary,
    ModelTiming,
    MovedMedium,
    OpenBatchHold,
    PartitionRequest,
    PartitionScope,
    PendingItem,
    Period,
    PreparationStage,
    QueuePosition,
    RankedSequence,
    RankingCriterion,
    RankingModelSummary,
    RateRequest,
    RetrainingScopeChoice,
    SearchMatch,
    SequenceHeading,
    SequenceStateCount,
    StationPart,
    StationPositionChange,
    TrackProposalView,
)
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentKind,
    AssignmentState,
    BatchState,
    CameraState,
    ClassificationMethod,
    ControlPhotoSource,
    CorrectionGrouping,
    DeploymentState,
    EndCause,
    EvaluationLevel,
    EvidenceLevel,
    FeatureType,
    FieldKind,
    FieldReaders,
    FieldState,
    FileState,
    FinalKind,
    FolderKind,
    IndividualState,
    InferenceRunState,
    InterfaceLanguage,
    MediaFileStatus,
    MediaKind,
    MembershipEnd,
    ModelState,
    PersonStatus,
    RankingExclusionReason,
    Role,
    RoleGrantState,
    SamplingDesign,
    ScopeLevel,
    SequenceState,
    StopReason,
    StoreWrites,
    TaskKind,
    TaskState,
    TaxonRank,
    TrainingAnswer,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.field_reading import (
    final_value_name,
    may_answer,
    sequences_left_to,
)
from pacha.shared_kernel.files import (
    ColumnValue,
    Module,
    database_digest,
    from_column,
    own_file_path,
    to_column,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.held_copies import HeldCopy
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    BatchCode,
    BatchId,
    CameraId,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    EvaluationId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    PublishedPackageId,
    RecordId,
    RuleVersionNumber,
    RunId,
    SequenceId,
    SpeciesId,
    StationId,
    SurveyId,
    TaskId,
    TaxonomicGroupId,
    TrackId,
    TrainingRunId,
    VisitId,
)
from pacha.shared_kernel.model_results import RunSettings
from pacha.shared_kernel.numbering import path_on_card
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.package_lines import FIRST_VERSION, PublishedFacts, next_number
from pacha.shared_kernel.paths import inside
from pacha.shared_kernel.periods import card_days, period_window
from pacha.shared_kernel.records import (
    ArchiveId,
    Verdict,
    archive_named,
    card_named,
    decode_record,
)
from pacha.shared_kernel.review_waits import sequences_left_to_review
from pacha.shared_kernel.role_grants import role_grant_at, role_was_given
from pacha.shared_kernel.sequence_states import RowState, field_state, sequence_state
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.setting_chains import Change, SettingKind, standing_changes
from pacha.shared_kernel.values import (
    ActivePerson,
    AnnotationBatchReading,
    ArrivalKey,
    CameraNames,
    ClosedAssignment,
    CorrectionRow,
    DatasetVersionReading,
    DeploymentReading,
    DeploymentScope,
    FieldNameReading,
    Fingerprint,
    FreeingProgress,
    GroupingSurvey,
    HardwareFigures,
    Interval,
    KeptActs,
    ListedDownload,
    MediumReading,
    MediumRow,
    MultilingualText,
    PackageReading,
    PersonReading,
    PersonView,
    QueuedTask,
    ReopenedField,
    RoleHolder,
    Schedule,
    SequenceFacts,
    SequenceMediumReading,
    SequenceReading,
    SequenceRow,
    TaskInfo,
    UncountedAnswer,
    alphabetical_key,
    height_band_of_altitude,
    most_carried,
)
from pacha.shared_kernel.work import HardwareUse, Progress

_STATUS_OF_STATE: Final = {
    FileState.LOST: MediaFileStatus.MISSING,
    FileState.UNREADABLE: MediaFileStatus.DAMAGED,
    FileState.IN_THE_RECYCLE_BIN: MediaFileStatus.IN_RECYCLE_BIN,
    FileState.ERASED: MediaFileStatus.ERASED,
}
"""Why a medium cannot be shown, for each file state that a mark of the file names."""
_NEVER_COMES: Final = frozenset(
    {FileState.LOST, FileState.ERASED, FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED}
)
"""The states of a file that no computer may count on bringing down (D-956, D-968).

A retained file lies in the coordinators' folder, so no member's computer brings it.
"""
_BYTES_PER_MEGABYTE: Final = 1_000_000
"""The bytes in a megabyte, the unit that Models and datasets gives the size of weights in."""

_ACCEPTED_FILE: Final = "accepted"
"""The text of Synchronisation's file state for a file that passed the arrival check (D-581)."""
_WAITING_FILE: Final = ("waiting for stamps", "waiting for key", "waiting for act")
"""The texts of Synchronisation's states for a file that waits (UC-10 E11, V6, V7.5)."""

# The names that Synchronisation and membership gives the three folders that hold record files.
# The kernel imports no module (C14 of D-1066), so the view repeats them.
_FOLDER_NAMES: Final[Mapping[FolderKind, str]] = {
    FolderKind.SHARED_FOLDER: "shared",
    FolderKind.COORDINATORS_FOLDER: "coordinators",
    FolderKind.THIRD_FOLDER: "third",
}


class OwnerFile:
    """The SQLite file of the module that owns a view's data, which the view only reads.

    Each read opens the file read-only, so SQLite refuses any write through it, and closes it at
    the end of the read, so no reader keeps a snapshot open while the owner writes (D-1057,
    D-1038). The owner keeps the file in WAL mode, so a read never waits for a write.
    """

    def __init__(self, path: Path, *, held: sqlite3.Connection | None = None) -> None:
        """Name the owner's file, which may not exist yet.

        Args:
            path: The file's path, such as ``<data folder>/media.sqlite3``.
            held: The read-only connection that ``held_open`` keeps open for every read, or None
                to open the file at each read.
        """
        self._path = path.resolve()
        self._held = held

    @classmethod
    def of(cls, folder: Path, module: Module) -> "OwnerFile":
        """Name a module's file in PACHA's data folder.

        Args:
            folder: The data folder, which holds one file per module.
            module: The module that owns the file.

        Returns:
            The module's file, for its views.
        """
        return cls(own_file_path(folder, module))

    def exists(self) -> bool:
        """Tell whether the owner has made the file yet.

        Returns:
            True once the file lies in the data folder.
        """
        return self._path.is_file()

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """Open the file read-only for the length of a with block.

        Yields:
            A connection that reads the file and cannot write it.
        """
        if self._held is not None:
            # The block of ``held_open`` closes it, after the last read.
            yield self._held
            return
        connection = open_file(self._path, read_only=True)
        try:
            yield connection
        finally:
            connection.close()

    def rows(
        self,
        query: str,
        parameters: collections.abc.Sequence[ColumnValue] | Mapping[str, ColumnValue] = (),
    ) -> list[tuple[ColumnValue, ...]]:
        """Run one query on the file and give every row it returns.

        Args:
            query: The query, with a ``?`` or a ``:name`` for each parameter.
            parameters: The query's parameters, in their column form (files.to_column): a sequence
                for ``?``, or a mapping from each name.

        Returns:
            The rows, each a tuple of column values.
        """
        with self.reading() as connection:
            rows: list[tuple[ColumnValue, ...]] = connection.execute(query, parameters).fetchall()
        return rows

    def named_rows(
        self, query: str, parameters: collections.abc.Sequence[ColumnValue] = ()
    ) -> list[dict[str, ColumnValue]]:
        """Run one query on the file and give every row by the names of its columns.

        A view that copies a whole row into its data structure reads the row by name, so the
        query need not list the columns in the order of the structure's attributes.

        Args:
            query: The query, with a ``?`` for each parameter.
            parameters: The query's parameters, in their column form (files.to_column).

        Returns:
            The rows, each a mapping from column name to column value.
        """
        with self.reading() as connection:
            cursor = connection.execute(query, parameters)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    def digest(self) -> Fingerprint:
        """Give the digest of what the file holds, as files.database_digest computes it.

        Returns:
            The digest, equal for two files with the same tables and rows (QA-4).
        """
        with self.reading() as connection:
            return database_digest(connection)

    @contextmanager
    def held_open(self) -> Iterator["OwnerFile"]:
        """Open the file read-only once for every read of a with block.

        Opening Annotation's file takes about 1.5 ms and a read by its key about 5 microseconds, so
        a reader that asks something for each record of a replay opens the file once. No
        transaction stays open between two reads, so the reader still keeps no snapshot while the
        owner writes, and each read finds what the owner committed last (D-1057).

        Yields:
            The same file, whose reads share one connection until the block ends. The reads run on
            the thread that opened it.
        """
        with self.reading() as connection:
            yield OwnerFile(self._path, held=connection)


def _declared_training_of(
    learned: object, version: object, stations: object
) -> dtos.DeclaredTraining:
    """Read what a model declared of its training from its row, as Models' own summary gives it.

    A model's column says whether it learned from the organisation's photos: 1, 0, or empty when
    nobody knows.
    """
    if learned:
        return dtos.DeclaredTraining(
            training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
            dataset_version=None if version is None else DatasetVersionId(UUID(str(version))),
            stations=frozenset(StationId(UUID(str(each))) for each in json.loads(str(stations))),
        )
    return dtos.DeclaredTraining(
        training_answer=TrainingAnswer.NOBODY_KNOWS
        if learned is None
        else TrainingAnswer.DID_NOT_LEARN,
        dataset_version=None,
        stations=frozenset(),
    )


_HELD_BACK_STATES: Final = {
    FileState.IN_THE_RECYCLE_BIN: RankingExclusionReason.EVERY_MEDIUM_IN_PAPELERA,
    FileState.ERASED: RankingExclusionReason.EVERY_MEDIUM_ERASED,
    FileState.RETAINED: RankingExclusionReason.EVERY_MEDIUM_RETAINED,
}
"""The reason that a sequence stays out of a ranking when every medium is in one of these states.

The order of the entries settles a sequence whose media are in more than one of them.
"""


def _reasons_of(
    owner_file: "OwnerFile", sequences: collections.abc.Collection[SequenceId]
) -> dict[SequenceId, RankingExclusionReason]:
    """Give the reason that each sequence stays out of a ranking, for those that stay out.

    A withdrawn sequence is counted as withdrawn and nothing else. Then a medium that is
    unverified or unreadable counts, and last a sequence whose every medium lies in the recycle
    bin, was erased or is retained, so that each sequence has one reason (UC-20 E6, D-956, D-968).
    Media in more than one of these three states leave the sequence nothing to show, and the
    contract names no reason for the mix, so the first state in the order of ``_HELD_BACK_STATES``
    that any medium has gives the reason: «Papelera», then erased, then retained.
    """
    states: dict[str, list[FileState]] = {}
    withdrawn: set[str] = set()
    for sequence, flag, state in owner_file.rows(
        "SELECT s.id, s.withdrawn, m.file_state FROM sequence s"
        " LEFT JOIN card_medium c ON c.sequence = s.id LEFT JOIN media m ON m.id = c.id"
        " WHERE s.id IN (SELECT value FROM json_each(?))",
        (identifier_list(sequences),),
    ):
        states.setdefault(str(sequence), [])
        if flag:
            withdrawn.add(str(sequence))
        if state is not None:
            states[str(sequence)].append(FileState(str(state)))
    left_out: dict[SequenceId, RankingExclusionReason] = {}
    for sequence, held in states.items():
        reason = None
        if sequence in withdrawn:
            reason = RankingExclusionReason.WITHDRAWN_FROM_ANNOTATION
        elif FileState.UNVERIFIED in held or FileState.UNREADABLE in held:
            reason = RankingExclusionReason.MEDIUM_UNVERIFIED_OR_UNREADABLE
        elif held and all(each in _HELD_BACK_STATES for each in held):
            reason = next(why for state, why in _HELD_BACK_STATES.items() if state in held)
        if reason is not None:
            left_out[SequenceId(UUID(sequence))] = reason
    return left_out


def identifier_list(identifiers: collections.abc.Iterable[object]) -> str:
    """Write identifiers as one JSON list, which a view's statement reads with ``json_each``.

    One fixed statement then takes any number of identifiers, and no statement is built from the
    input.

    Args:
        identifiers: The identifiers, such as sequences or deployments.

    Returns:
        The list, sorted, so that equal sets give equal texts.
    """
    return json.dumps(sorted(str(identifier) for identifier in identifiers))


class ReadOnlyView:
    """What every view holds: the file of the module that owns the view's data.

    A view is a kind of ReadOnlyView and can replace it anywhere, as C11 of D-1066 allows.
    """

    def __init__(self, owner_file: OwnerFile) -> None:
        """Keep the owner's file, which the view's methods read.

        Args:
            owner_file: The file of the module that owns the view's data.
        """
        self._owner_file = owner_file


class AnalysisFiles:
    """Several modules' SQLite files, which Publication and analysis reads together with DuckDB.

    Publication and analysis runs its transaction scripts over DuckDB (D-1050), which cannot read
    a file under PACHA's own lock (D-880). Each session therefore copies what its queries read
    into DuckDB's memory, under the module's name, so one query joins the tables of two modules,
    as in ``media.sequence`` joined with ``field_register.deployment``.
    """

    def __init__(self, folder: Path, modules: collections.abc.Sequence[Module]) -> None:
        """Name the files to read.

        Args:
            folder: PACHA's data folder, which holds one file per module.
            modules: The modules whose files a query reads, one at least.

        Raises:
            ValueError: When no module is named.
        """
        if not modules:
            message = "AnalysisFiles reads the file of one module at least"
            raise ValueError(message)
        self._files: Mapping[Module, Path] = {
            module: own_file_path(folder, module).resolve() for module in modules
        }

    @contextmanager
    def reading(self) -> Iterator[CopiedTables]:
        """Open every file read-only for the length of a with block.

        Yields:
            A session in which each module's tables carry the module's name.
        """
        with copying_tables(self._files) as session:
            yield session

    def open_for_another_thread(self) -> CopiedTables:
        """Open every file read-only now, for another thread to read and then to close.

        An export's call opens its session on the core's thread, where no exchange is halfway, and
        the export's thread reads it after that call has returned. The rows are those of the
        opening, whatever the core writes in between (UC-11 main.2, D-587).

        Returns:
            The session, which the two threads must never use at the same time.
        """
        return open_tables(self._files, check_same_thread=False)

    def rows(
        self, query: str, parameters: collections.abc.Sequence[ColumnValue] = ()
    ) -> list[tuple[object, ...]]:
        """Run one query over the files and give every row it returns.

        Args:
            query: The query, with a ``?`` for each parameter.
            parameters: The query's parameters, in their column form (files.to_column).

        Returns:
            The rows, each a tuple of values as DuckDB reads them.
        """
        with self.reading() as session:
            rows: list[tuple[object, ...]] = session.execute(query, parameters).fetchall()
        return rows


def copy_of[M: FrozenModel](kind: type[M], row: Mapping[str, ColumnValue]) -> M:
    """Make a view's frozen copy from its owner's row, one column per attribute of the same name.

    The class diagrams name each column after its attribute, so a row of the owner's table fills
    the copy that the owner's class has in the views (D-1038). The row may hold more columns,
    such as the links that the copy leaves out.

    Args:
        kind: The data structure, such as ``Deployment``.
        row: The row, from column name to column value.

    Returns:
        The copy, checked by its strict model.

    Raises:
        KeyError: When the row lacks a column of one of the structure's attributes.
    """
    values = {
        name: from_column(item.annotation, row[name]) for name, item in kind.model_fields.items()
    }
    return kind.model_validate(values)


def _no_deployment(deployment: DeploymentId) -> str:
    """Say that the Field register's file lacks a deployment, for an UnknownIdentifierError."""
    return f"the Field register holds no deployment {deployment}"


# Each instant keeps a fixed text form in UTC that sorts as the instant does (files.to_column), so
# the file orders the visits by time, and two visits of one moment by identifier.
_VISITS_OF_DEPLOYMENT: Final = (
    'SELECT * FROM "visit" WHERE "deployment" = ? ORDER BY "moment", "id"'
)
# A visit as an import names it: with its deployment, the deployment's camera and state, and its
# station's code.
_CARD_VISITS: Final = (
    'SELECT v."id" AS "visit", v."action", v."moment", d."camera",'
    ' d."id" AS "deployment", d."state" AS "deployment_state", s."code" AS "station"'
    ' FROM "visit" v JOIN "deployment" d ON d."id" = v."deployment"'
    ' JOIN "station" s ON s."id" = d."station"'
)
_IN_TIME_ORDER: Final = ' ORDER BY v."moment", v."id"'
_CARD_VISITS_AT_STATION: Final = (
    _CARD_VISITS + ' WHERE d."deleted_at" IS NULL AND d."station" = ?' + _IN_TIME_ORDER
)
_CARD_VISITS_OF_DEPLOYMENT: Final = (
    _CARD_VISITS + ' WHERE d."deleted_at" IS NULL AND d."id" = ?' + _IN_TIME_ORDER
)
_CARD_VISITS_ANYWHERE: Final = _CARD_VISITS + ' WHERE d."deleted_at" IS NULL' + _IN_TIME_ORDER


class BehaviourSpan(FrozenModel):
    """A stretch of one animal's track marked together with a behaviour.

    The animal shows that behaviour there.

    The views return this frozen copy of the BehaviourSpan that Annotation owns and writes (D-1038).
    """

    span: Interval[dt.datetime]


class BlankingAct(FrozenModel):
    """The act that blanks the text of a person's display-name records (D-770).

    The act keeps the fingerprints of those records, so the record series still passes its check
    after the person is anonymised (strike S9).

    The views return this frozen copy of the BlankingAct that Synchronisation and membership owns
    and writes (D-1038).
    """

    person: PersonId


class Camera(FrozenModel):
    """One camera trap the organisation uses, known by the label written on it, such as CAM 205.

    The views return this frozen copy of the Camera that Field register owns and writes (D-1038).
    """

    identifier: str
    serial_number: str | None
    comment: str | None
    state: CameraState
    deleted_at: dt.datetime | None
    organisation: OrganisationId


class CameraIdentity(FrozenModel):
    """The make, model and serial number that the Field register keeps for one camera.

    An import compares them with what the camera wrote into a card's photos: the serial number
    tells two cameras of one station apart (D-683). When the record leaves the make or model
    empty, the import proposes the one that the photos carry (UC-14 main.2). The class diagrams
    lack the structure, because the view's Camera links its make and model without naming them;
    the planner added it on 18 November 2026 (D-1114).

    Attributes:
        make: The make's name, such as ``ACME``, or None when the record names no make.
        model: The model's name, such as ``TR-1``, or None when the record names no model.
        serial_number: The serial number, or None when the record leaves it empty.
    """

    make: str | None
    model: str | None
    serial_number: str | None


class CoveringRun(FrozenModel):
    """One inference run whose job sheet listed a sequence, as the sequence's view reads it.

    A sequence with no proposal says why from these runs (UC-52 V9, D-833). The class diagrams lack
    the structure, because a sequence's view reads only these four facts of a run.

    Attributes:
        state: Where the run stands.
        stop_reason: Why it stopped, or None when nothing stopped it.
        ran_model_in_use: Whether the detector that the run ran is current for a job now.
        covered: Whether the run finished and read the sequence, so its model judged it.
    """

    state: InferenceRunState
    stop_reason: StopReason | None
    ran_model_in_use: bool
    covered: bool


class DatasetVersion(FrozenModel):
    """A record of exactly which media and observations went into training.

    A run can therefore be repeated. The record never changes, save for a blanked value.

    The views return this frozen copy of the DatasetVersion that Models and datasets owns and writes
    (D-1038).
    """

    number: int
    name: str
    saved_at: dt.datetime
    hash: Fingerprint
    seed: int
    evidence_level: EvidenceLevel
    frames_per_second: float
    crops_per_track: int
    test_share: float
    minimum_held_back_stations: int
    people_media_included: bool
    scope_period: Interval[dt.date] | None
    labels_changed_today: int
    blanked_values: int
    has_test_stations: bool
    no_longer_in_use: bool
    training_crop_cap: int | None
    agreement_rank: TaxonRank | None
    observations: frozenset[ObservationId]
    held_back: frozenset[DeploymentId]
    generated_by: PersonId
    stations: frozenset[StationId]
    fields: frozenset[ObservationFieldId]
    media: frozenset[MediaId]
    surveys: frozenset[SurveyId]
    scope_deployments: frozenset[DeploymentId]
    excluded_media: frozenset[MediaId]
    decided_categories: frozenset[FieldValueId]


class Deployment(FrozenModel):
    """One camera at one station for one continuous period, from its placement to its retrieval.

    Example: CAM 205 at ST07.

    The views return this frozen copy of the Deployment that Field register owns and writes
    (D-1038).
    """

    code: str
    period: Interval[dt.datetime]
    utc_offset: dt.timedelta
    camera_delay: dt.timedelta | None
    capture_setting: str | None
    camera_height: float | None
    camera_tilt: float | None
    camera_heading: float | None
    detection_distance: float | None
    angle_of_view_degrees: float | None
    marked_area_square_metres: float | None
    setup_by: str | None
    no_media_reason: str | None
    state: DeploymentState
    end_cause: EndCause | None
    trap_nights: int
    covered_trap_nights: int
    feature_type: FeatureType | None
    bait_use: bool
    timestamp_issues: bool
    deleted_at: dt.datetime | None


class ExchangeLog(FrozenModel):
    """The rows of the exchanges this computer made (D-1057).

    The rows sit in the file of Synchronisation and membership, which only that module writes. The
    methods Synchronisation.last_exchange and last_success return them (Object-Oriented Analysis and
    Design for Information Systems, §13.6).

    The views return this frozen copy of the ExchangeLog that Synchronisation and membership owns
    and writes (D-1038).

    Attributes:
        identifier: The row's identifier, which names one exchange of this computer.
        started_at: When the exchange began, by the trusted clock, which orders the exchanges.
    """

    identifier: UUID
    started_at: dt.datetime


class FieldValue(FrozenModel):
    """One value a list field may take, such as «Macho» for the sex or «Come» for «Qué hace».

    The views return this frozen copy of the FieldValue that Annotation owns and writes (D-1038).
    """

    name: MultilingualText
    definition: MultilingualText | None
    shown_first: bool
    camtrap_term: str | None
    added_at: dt.datetime
    retired: bool


class Individual(FrozenModel):
    """One animal recognised by its natural marks.

    Example: a bear recognised by its chest. The catalogue keeps the animal with a code and
    reference photos.

    The views return this frozen copy of the Individual that Annotation owns and writes (D-1038).
    """

    code: str | None
    description: str | None
    confirmed: bool
    deleted_at: dt.datetime | None
    state: IndividualState
    last_seen: dt.datetime | None
    sighting_count: int


class InferenceRun(FrozenModel):
    """One run of one model per job over a selection or a card just imported.

    The models are those in use or a model that the actor names in their place; a person selects
    what the run covers unless it covers a card just imported. The run keeps its date and outcome.

    The views return this frozen copy of the InferenceRun that Models and datasets owns and writes
    (D-1038).
    """

    state: InferenceRunState
    period: Interval[dt.datetime] | None
    stop_reason: str | None
    uses_usual_settings: bool
    uses_brighter_copy: bool
    media_not_read: int
    batch: BatchId | None
    deployments: frozenset[DeploymentId]
    survey: SurveyId | None
    cards: frozenset[CardId]
    covered_sequences: frozenset[SequenceId]
    started_by: PersonId | None


class Message(FrozenModel):
    """One dated, signed message about one field of a sequence, in that sequence's conversation.

    Example: the doubt that opens a flag.

    The views return this frozen copy of the Message that Annotation owns and writes (D-1038).
    """

    text: str | None
    written_at: dt.datetime
    author_role: Role
    instant: dt.timedelta | None
    erased: bool
    sequence: SequenceId
    author: PersonId
    addressed_to: PersonId | None
    points_to: MediaId | None


class MediumFile(FrozenModel):
    """The file of one card medium as Media's import kept it, which the upload sends (D-574).

    Attributes:
        medium: The medium.
        card: The card that holds it.
        store_path: The file's path in the local store, such as ``CAM03_R4/DCIM/IMG_0042.JPG``:
            the card's folder, then the path as the camera named it (TC-11, D-227).
        fingerprint: The SHA-256 of the file, which its import computed (D-584).
        carries_gps: True when the file holds GPS coordinates, so its original goes only to the
            coordinators' folder (D-881).
        shared_copy_fingerprint: The SHA-256 of the copy without tags of such a photo, or None
            when the file has no shared copy.
        coordinators_only: True for a file marked «retener», whose original goes to the
            coordinators' folder and to no other place (UC-10 V7.2, D-956).
        held_back: True for a retained file that may not go up yet. The upload sends nothing of
            it, and it holds back the ``CardUpload`` record of its card.
    """

    medium: MediaId
    card: CardId
    store_path: str
    fingerprint: Fingerprint
    carries_gps: bool
    shared_copy_fingerprint: Fingerprint | None
    coordinators_only: bool = False
    held_back: bool = False


class NightPlace(FrozenModel):
    """Where the sun is read for a deployment's station, to tell a night medium (D-874).

    Attributes:
        position: The station's generalised position, rounded to about 1 km, so the figure never
            tells the exact place (D-672, D-874).
        band: The station's 500 m height band, or None while the station has no altitude.
    """

    position: dtos.Position
    band: dtos.HeightBand | None


class CardFiles(FrozenModel):
    """One card whose import finished, with the files that the upload may send (D-574).

    Attributes:
        card: The card.
        files: The card's media that one person imported and that may go up, by path: the
            available ones and those marked «retener»; empty when the card holds none of hers.
    """

    card: CardId
    files: tuple[MediumFile, ...]


class Observation(FrozenModel):
    """One classification of one observation field of a sequence.

    The classification covers one track when the field is answered per animal, and is a person's
    answer or a model's proposal. Camtrap DP's observation differs: the export writes the values of
    a field of a sequence as Camtrap DP observations (D-1054).

    The views return this frozen copy of the Observation that Annotation owns and writes (D-1038).
    """

    classification_method: ClassificationMethod
    classification_timestamp: dt.datetime
    arrived_at: dt.datetime | None
    number_value: float | None
    sequence: SequenceId


class OrganisationSettings(FrozenModel):
    """The settings of the organisation that Annotation owns and keeps in its own file (D-1057).

    The settings hold the idle days of an assignment, the reminders, the national threat list, the
    size of the experts' check and the calibration schedule.

    The views return this frozen copy of the OrganisationSettings that Annotation owns and writes
    (D-1038).
    """

    organisation: OrganisationId
    assignment_idle_days: int
    reminder_field_count: int
    reminder_wait_days: int
    national_threat_list: str | None
    experts_check_size: int
    calibration_clock_on: bool
    has_active_expert: bool
    calibration_schedule: Schedule | None


class Person(FrozenModel):
    """A person of the organisation who works with PACHA, in any role.

    The roles are annotator, expert, specialist, coordinator and ML practitioner.

    The views return this frozen copy of the Person that Synchronisation and membership owns and
    writes (D-1038).
    """

    display_name: str | None
    full_name: str | None
    contact: str | None
    status: PersonStatus
    anonymised: bool
    language: InterfaceLanguage
    last_batch_size: int | None
    last_review_batch_size: int | None
    median_time_with_proposals: dt.timedelta | None
    median_time_without_proposals: dt.timedelta | None
    awaiting_role: bool
    specialties: frozenset[TaxonomicGroupId]


class Proposal(FrozenModel):
    """A kind of observation that a model made.

    The observation is the value that an inference run writes for one observation field of a
    sequence, with its probability.

    The views return this frozen copy of the Proposal that Annotation owns and writes (D-1038).
    """

    classification_probability: float | None
    model_category: str | None
    proposed_by: ModelId
    inference_run: InferenceRunId


class RemovalRecord(FrozenModel):
    """The record of a deletion, which names the record that it removes (D-228, D-265).

    The views return this frozen copy of the RemovalRecord that Annotation owns and writes (D-1038).
    """

    removed: RecordId


class RoleGrant(FrozenModel):
    """One role given to one person for a span of time.

    The views return this frozen copy of the RoleGrant that Synchronisation and membership owns and
    writes (D-1038).
    """

    role: Role
    validity: Interval[dt.datetime]
    removed_at: dt.datetime | None
    escalation_days: int | None
    review_batch_days: int | None
    state: RoleGrantState


class Sequence(FrozenModel):
    """One firing of the camera: the burst of media it produced.

    The grouping interval groups the burst. Example: ST03_R1-0437.

    The views return this frozen copy of the Sequence that Media owns and writes (D-1038).
    """

    captured_at: dt.datetime
    withdrawn: bool
    incomplete: bool
    in_repair: bool
    complete: bool
    confidence: float | None
    is_night: bool
    disagrees_with_comparison_model: bool


class Visit(FrozenModel):
    """One visit of the field team to a deployment.

    The visit is a placement, revision, retrieval, swap or relocation, read from one Epicollect
    entry or typed by hand.

    The views return this frozen copy of the Visit that Field register owns and writes (D-1038).
    """

    moment: dt.datetime
    action: VisitAction
    camera_found: bool
    camera_on: bool | None
    photo_dates: Interval[dt.date] | None
    clock_found_wrong: bool | None
    camera_time_before_correction: dt.datetime | None
    added_by_hand: bool
    clock_disagrees: bool
    clock_offset_on_arrival: dt.timedelta | None
    card_taken_out: CardId | None
    card_put_in: CardId | None


FINAL_SPECIES: Final = (
    'SELECT DISTINCT sp."scientific_name", sp."sensitive" FROM "field_of_a_sequence" f'
    ' JOIN "observation_field" fld ON fld."id" = f."field"'
    ' JOIN "field_of_a_sequence_final_values" v ON v."field_of_a_sequence" = f."id"'
    ' JOIN "species" sp ON sp."id" = v."field_value"'
    ' WHERE fld."kind" = ? AND f."state" = ?'
    ' AND f."sequence" IN (SELECT "value" FROM json_each(?))'
    ' ORDER BY sp."scientific_name", sp."sensitive"'
)
"""The statement that lists the species that Final fields name, over Annotation's file.

A species field gives its species only once it is Final, and the species row keeps the mark that
the organisation's list gives it (UC-11 V1.1, D-949). The statement takes the kind of a species
field, the state Final and the sequences as one JSON list. Annotation's list of an export's
species and ``AnswerView.species_at_final`` both run it, so the two never disagree.
"""


BLANKED_ANSWERS: Final = 'SELECT "id" FROM "answer" WHERE "blanked" = 1 ORDER BY "id"'
"""The read of the answers that an act blanked, which each export and each retry makes.

A retry compares what it gives (UC-11 E6.2). It runs on the core's thread, so a partial index
holds the blanked answers alone and the read stays short however many answers a season holds
(QA-6, D-1059).
"""

TAKEN_OUT_MEDIA: Final = (
    'SELECT "id", "file_state" FROM "media"'
    " WHERE \"file_state\" IN ('erased', 'in the recycle bin', 'retained') ORDER BY \"id\""
)
"""The read of the media whose file a person took out of use, which each export and retry makes.

A partial index holds these media alone, so the read stays short on the core's thread (QA-6,
D-956, D-1059). SQLite reads that index only when the statement names the states as the index does,
so they stand in its text.
"""


# Annotation keeps a reason beside the refusal of a former expert's correction, for its history. The
# refusal alone decides whether a coordinator may count it, since a revoked key may have signed it
# (UC-10 E18), so the reason stays out here.
UNCOUNTED_ANSWERS: Final = (
    'SELECT a."id" AS "answer", a."classified_by" AS "author", b."code" AS "batch",'
    ' CASE WHEN a."refused_on_arrival" IS NOT 1 THEN a."not_counted_reason" END AS "reason",'
    ' o."arrived_at", r."id" AS "replaced_by",'
    ' o."sequence", f."field"'
    ' FROM "answer" a JOIN "observation" o ON o."id" = a."id"'
    ' LEFT JOIN "field_of_a_sequence" f ON f."id" = o."field_of_a_sequence"'
    ' LEFT JOIN "batch_assignment" ba ON ba."id" = a."assignment"'
    ' LEFT JOIN "batch" b ON b."id" = ba."batch"'
    ' LEFT JOIN "assignment_closing" c ON c."assignment" = a."assignment"'
    ' LEFT JOIN "reassignment" r ON r."id" = c."id"'
    ' WHERE a."counted" = 0 AND o."arrived_at" IS NOT NULL'
)
"""The statement that lists the answers that arrived and do not count, over Annotation's file.

An answer without an assignment has no batch, and may still not count. One closing alone ends an
assignment, so the joins give each answer one row. ``AnswerView.uncounted_answers`` runs the
statement each time a coordinator opens her home, so it reads no answer that counts.
"""


_ON_NO_ENDED_TRACK: Final = (
    "NOT EXISTS (SELECT 1 FROM removal_record r"
    " WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
)

FIELD_IN_FORCE: Final = f"f.arrived_at IS NOT NULL AND {_ON_NO_ENDED_TRACK}"
"""The condition for a row ``f`` of ``field_of_a_sequence`` to count on every computer.

A row counts once its record arrived, since one that waits is on its author's computer alone
(D-370), and until a removal that arrived ends its track. Annotation joins the condition when it
counts the places of a batch and when it reads the fields that a discard reopens. ``AnswerView``
and ``FieldOfASequenceView`` join it when they count a deployment's work, so a change of what
counts reaches the figures of a deployment too.
"""

FIELD_IN_A_REPORT: Final = (
    f"(f.arrived_at IS NOT NULL OR f.state <> '{FieldState.UNANNOTATED.value}')"
    f" AND {_ON_NO_ENDED_TRACK}"
)
"""The condition for a row ``f`` of ``field_of_a_sequence`` to count in an exchange's report.

An answer may reach this computer before the record of its field does (D-1091), and the field then
has a state that the person sees, so the row counts at once. A row that says nothing and waits is an
animal that she drew and has not sent yet. It stays out, or her own work would hide that the
exchange made the field Final on another animal (UC-10 main.2). Annotation joins the condition when
it notes the states, and ``FieldView.changed_by`` when it reads the state now.
"""


def field_of_the_animal(field: str) -> str:
    """Write the SQL expression that gives the field on which another field's rows count.

    Two tracks that a match made one animal count on one of them, and the answers of the animal lie
    on the fields of that track (UC-37 main.1, D-1114). Annotation joins the expression, and so does
    ``AssignmentView`` when it names the fields of an escalation.

    Args:
        field: The column of the statement that names the other field.

    Returns:
        The expression, which takes no parameter. It gives the same field when its track joined no
        other, or when the field has no row yet.
    """
    return (
        "COALESCE((SELECT stays.id"  # noqa: S608  # nosec B608  # The name of a column.
        " FROM field_of_a_sequence joined"
        " JOIN removal_record r ON r.removed = joined.track"
        " JOIN field_of_a_sequence stays"
        "  ON stays.track = r.counts_on AND stays.field = joined.field"
        f" WHERE joined.id = {field}), {field})"
    )


_ANSWERS_IN_FORCE: Final = (
    "SELECT COUNT(*) FROM field_of_a_sequence f"  # noqa: S608  # nosec B608  # Joins a constant only.
    " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
    " WHERE f.sequence IN (SELECT value FROM json_each(?)) AND a.state = ? AND a.counted = 1"
    f" AND o.arrived_at IS NOT NULL AND {FIELD_IN_FORCE}"
)


# A person's newest answer that says whether the camera was being set up speaks for her, and an
# answer that waits, was replaced or lost its count marks nothing (D-370, D-421, D-521).
_MARKS_A_SETUP: Final = (
    "a.marked_camera_setup = 1 AND a.state = ?1 AND a.counted = 1"
    " AND o.arrived_at IS NOT NULL AND NOT EXISTS ("
    "SELECT 1 FROM field_of_a_sequence g JOIN observation p ON p.field_of_a_sequence = g.id"
    " JOIN answer b ON b.id = p.id WHERE g.sequence = f.sequence"
    " AND b.classified_by = a.classified_by AND b.marked_camera_setup = 0"
    " AND b.state = ?1 AND b.counted = 1 AND p.arrived_at IS NOT NULL"
    " AND p.classification_timestamp > o.classification_timestamp)"
)
_CAMERA_SETUPS: Final = (
    "SELECT DISTINCT f.sequence"  # noqa: S608  # nosec B608  # Joins a constant only.
    " FROM answer a JOIN observation o ON o.id = a.id"
    f" JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE {_MARKS_A_SETUP}"
)
# CROSS JOIN fixes the order from the sequence on. A plan that starts from the marked answers reads
# every mark of the organisation for each answer of a replay.
_IS_A_CAMERA_SETUP: Final = (
    "SELECT 1 FROM field_of_a_sequence f"  # noqa: S608  # nosec B608  # Joins a constant only.
    " CROSS JOIN observation o ON o.field_of_a_sequence = f.id CROSS JOIN answer a ON a.id = o.id"
    f" WHERE f.sequence = ?2 AND {_MARKS_A_SETUP} LIMIT 1"
)


class AnswerView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read AnswerView: Field register; Media; Models and datasets; Publication
    and analysis; Synchronisation and membership. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def find_answers(
        self,
        scope: RetrainingScopeChoice,
        target_fields: set[ObservationFieldId],
        evidence_level: EvidenceLevel,
    ) -> set[dtos.AnswerView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_preview 2.
        """
        raise NotImplementedError

    def todays_labels(self, tracks: set[TrackId]) -> set[dtos.AnswerView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_rescored_evaluation 3.1.
        """
        raise NotImplementedError

    def corrections_of(
        self, model: ModelId, period: Interval[dt.datetime] | None
    ) -> set[dtos.AnswerView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_correction_summary 3.
        """
        raise NotImplementedError

    def corrections_by(
        self, model: ModelId, period: Interval[dt.datetime] | None, grouping: CorrectionGrouping
    ) -> set[CorrectionRow]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_correction_groups 2.
        """
        raise NotImplementedError

    def sequences_of_camera_setup(self) -> frozenset[SequenceId]:
        """Name the sequences that a person's answer in force marks as the setup of a camera.

        Media offers their files as control photos (UC-02 V8.2, UC-14 E4.1). Annotation alone knows
        which answers count, so Media asks this view at each record that may change several of them
        (D-1057).

        Returns:
            The sequences that a current and counted answer marks.
        """
        rows = self._owner_file.rows(_CAMERA_SETUPS, (AnswerState.CURRENT.value,))
        return frozenset(SequenceId(UUID(str(sequence))) for (sequence,) in rows)

    def is_camera_setup(self, sequence: SequenceId) -> bool:
        """Tell whether a person's answer in force marks one sequence as the setup of a camera.

        Media asks it at each answer, which changes the mark of its own sequence alone (D-1057).

        Args:
            sequence: The sequence.

        Returns:
            True when ``sequences_of_camera_setup`` names the sequence.
        """
        marked = (AnswerState.CURRENT.value, str(sequence))
        return bool(self._owner_file.rows(_IS_A_CAMERA_SETUP, marked))

    def answer_count(self, sequences: collections.abc.Collection[SequenceId]) -> int:
        """Count the answers in force on some sequences, which a deletion stops counting (UC-13 E3).

        The class diagram passes the deployment. Media's file alone tells which sequences lie in
        it, so the Field register's adapter finds them and passes them, as it does for
        ``species_at_final`` (D-1057, D-1114).

        Steps that call it: get_deployment_deletion_warning 5.

        Args:
            sequences: The sequences of the deployment.

        Returns:
            One for each person's answer to each field. An answer that counts nowhere is left
            out: one that waits, that its author replaced, that lost its count or whose track
            was removed.
        """
        ((count,),) = self._owner_file.rows(
            _ANSWERS_IN_FORCE, (identifier_list(sequences), AnswerState.CURRENT.value)
        )
        return int(str(count))

    def species_at_final(self, sequences: collections.abc.Collection[SequenceId]) -> list[str]:
        """List the species that the Final fields of some sequences name.

        The class diagram passes the survey. Annotation's file holds neither the survey's
        deployments nor the media taken in its period, and a view reads its own module's file
        alone (D-1057), so the Field register's adapter finds the sequences and passes them
        (D-1114).

        Steps that call it: get_survey 4.1 and get_survey_by_name 3.1.

        Args:
            sequences: The sequences of the survey.

        Returns:
            The scientific name of each species, once, in alphabetical order.
        """
        rows = self._owner_file.rows(
            FINAL_SPECIES,
            (FieldKind.SPECIES.value, FieldState.FINAL.value, identifier_list(sequences)),
        )
        # A species that a coordinator deleted and added again has two rows with one name, whose
        # marks may differ (UC-43 Delete), so the statement gives that name twice.
        return list(dict.fromkeys(str(name) for name, _ in rows))

    def uncounted_answers(self) -> list[UncountedAnswer]:
        """List every answer that arrived and does not count, whatever its reason.

        The class diagrams lack the method. The coordinators' home and the list of late acts
        group these answers with the refused acts, so Synchronisation and membership chooses which
        of them a coordinator may still count (CE-7, D-1114).

        Returns:
            The answers in no fixed order, since whoever groups them sorts each group. An answer
            that still waits stays out, since no computer judged it yet.
        """
        rows = self._owner_file.named_rows(UNCOUNTED_ANSWERS)
        return [copy_of(UncountedAnswer, row) for row in rows]

    def blanked_answers(self) -> tuple[ObservationId, ...]:
        """List the answers that an act blanked.

        Publication and analysis reads it when an export starts and before a retry compares
        (UC-11 E6.2).

        Returns:
            The answers, in the order of their identifiers.
        """
        rows = self._owner_file.rows(BLANKED_ANSWERS)
        return tuple(ObservationId(UUID(str(answer))) for (answer,) in rows)


# The expert who escalated the fields of the assignment «a», for the statements of AssignmentView;
# NULL for the assignment of a batch. A replacement writes one record, so the new escalation and the
# closing of the replaced one share that record's identifier (D-544). The walk therefore steps from
# an escalation to the assignment that the closing of the same identifier closed, and ends at the
# escalation without one, which the expert issued. The walk always ends, because a record closes
# only an assignment that an earlier record issued.
_ESCALATING_EXPERT: Final = (
    "(WITH RECURSIVE line(id) AS (SELECT a.id"
    " UNION SELECT c.assignment FROM line JOIN assignment_closing c ON c.id = line.id)"
    " SELECT origin.assigned_by FROM line JOIN escalation x ON x.id = line.id"
    " JOIN assignment origin ON origin.id = x.id"
    " WHERE NOT EXISTS (SELECT 1 FROM assignment_closing c WHERE c.id = x.id))"
)


def _listed_once_for_each_animal(fields: str) -> str:
    """Write the SQL expression that lists some fields as JSON, one field for each animal.

    An escalation may name the fields of two tracks that a match made one animal, before the match
    or after it. The Desktop shell writes one notice for each field listed, and a person is told
    once of an animal (UC-19 E5.1, E10.1, UC-37).

    Args:
        fields: The SELECT that gives the fields, in a column named ``field``.

    Returns:
        The expression, whose list has the order of the identifiers.
    """
    return (
        "(SELECT json_group_array(field ORDER BY field) FROM"  # noqa: S608  # nosec B608  # Joins constants only.
        f" (SELECT DISTINCT {field_of_the_animal('listed.field')} AS field"
        f" FROM ({fields}) listed))"
    )


_FIELDS_LEFT_OF_THE_CLOSING: Final = _listed_once_for_each_animal(
    "SELECT value AS field FROM json_each(c.fields_left)"
)
_FIELDS_OF_THE_REPLACEMENT: Final = _listed_once_for_each_animal(
    "SELECT field_of_a_sequence AS field FROM escalation_escalated_fields"
    " WHERE escalation = r.replacement"
)


# A field may leave several review batches in turn. A doubt returns to the review queue when an
# expert passes it to nobody or its holder gives it back, and the next batch takes it (UC-19 V1,
# E8). Three keys find the batch that the escalated row left:
#
# 1. A holding that ended at or before the issue comes first, because a later batch may take a
#    field that the holder gave back (UC-19 E8). The holding ended at the issue when the escalation
#    took the field out of the batch. It ended earlier when an expert passed on a field that was
#    escalated to her (UC-19 main.2), or when a coordinator replaced the holder (UC-19 E10).
# 2. A holding that an escalation of the same row ended comes next. A holding covers every animal
#    of its field, so while one animal is escalated, a later batch may hold the field for another
#    animal and lose it too (UC-16 V13). The act that escalates a row out of a batch ends the
#    holding at the instant of the issue, so the equal instants tell which animal left the batch.
# 3. The holding that ended last comes next. The start cannot order the holdings, because the
#    batches of one experts' check hold a field from one instant (UC-47 V6).
#
# A batch that still holds the field ranks last, because SQLite sorts NULL below every end. Every
# instant is UTC text in the one form of to_column, so the instants compare as text.
ESCALATED_BATCH: Final = (
    "SELECT h.review_batch FROM escalation_escalated_fields e"
    " JOIN field_of_a_sequence f ON f.id = e.field_of_a_sequence"
    " JOIN field_of_a_sequence named ON named.sequence = f.sequence AND named.field = f.field"
    " JOIN held_field h ON h.field_of_a_sequence = named.id"
    " JOIN batch review ON review.id = h.review_batch"
    " WHERE e.escalation = a.id"
    " ORDER BY json_extract(h.period, '$.end') <= a.issued_at DESC,"
    " EXISTS (SELECT 1 FROM escalation_escalated_fields x JOIN assignment i ON i.id = x.escalation"
    " WHERE x.field_of_a_sequence = f.id"
    " AND i.issued_at = json_extract(h.period, '$.end')) DESC,"
    " json_extract(h.period, '$.end') DESC, review.code LIMIT 1"
)
"""The statement that finds the review batch that the fields of the escalation «a» left.

An escalation has no batch of its own, so a screen names it by that review batch (UC-42 main.2).
The batch may have held the escalated field through the row of another animal (UC-16 V4). When the
fields left two batches at one instant, the lower code names the escalation. The statement stands
inside another one, which names the assignment «a». Both lists of ``AssignmentView``, ``open_of``
and ``held_by``, use it, and so does Annotation's report, so all of them name the same batch.
"""

_ASSIGNMENTS_OF_A_HOLDER: Final = (
    "SELECT a.id, b.id, b.code, a.kind, a.state,"  # noqa: S608  # nosec B608  # Joins a constant only.
    " json_array_length(t.covered_sequences, '$.sequences')"
    " FROM assignment a LEFT JOIN batch_assignment t ON t.id = a.id"
    f" JOIN batch b ON b.id = COALESCE(t.batch, ({ESCALATED_BATCH}))"
    " WHERE a.holder = ?"
)
_OPEN_ASSIGNMENTS: Final = (
    f"{_ASSIGNMENTS_OF_A_HOLDER} AND a.state IN (?, ?) ORDER BY a.issued_at, a.id"
)
_EVERY_ASSIGNMENT: Final = f"{_ASSIGNMENTS_OF_A_HOLDER} ORDER BY a.issued_at DESC, a.id DESC"


def _assignment_summary(row: tuple[ColumnValue, ...], holder: PersonId) -> AssignmentSummary:
    """Read an assignment of a holder from the columns of ``_ASSIGNMENTS_OF_A_HOLDER``."""
    assignment, batch, code, kind, state, covered = row
    return AssignmentSummary(
        assignment=AssignmentId(UUID(str(assignment))),
        batch=BatchId(UUID(str(batch))),
        code=BatchCode(str(code)),
        kind=AssignmentKind(str(kind)),
        state=AssignmentState(str(state)),
        sequences_left=None,
        media_size=None,
        holder=holder,
        sequence_count=None if covered is None else int(str(covered)),
    )


class AssignmentView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read AssignmentView: Media; Models and datasets; Synchronisation and
    membership; Desktop shell. Each method reads the owner's SQLite file, opened read-only, and
    never writes it (D-1038, D-1057).
    """

    def open_of(self, person: PersonId) -> list[AssignmentSummary]:
        """List the assignments that a person holds open, of a batch or of escalated fields.

        An assignment is open from its issue until its end, so one whose record still waits for
        its arrival counts too. When a coordinator's assignment arrives, no computer checks its
        holder's status again. A coordinator who could set the holder inactive before the arrival
        would leave an inactive person with an open assignment (UC-36 E3).

        Steps that call it: update_person 3 and step 3.1 of the queries that give a person's open
        load.

        Args:
            person: The holder.

        Returns:
            One summary for each Issued or Being worked assignment, oldest issue first. An
            escalation names the review batch that its fields left, and it has no sequence count.
            An escalation whose fields no review batch ever held is left out, since an expert
            escalates only a field that she holds (UC-19 pre). Two values are None in every
            summary: ``sequences_left``, which a rule of Annotation's domain computes, and
            ``media_size``, which only Media's file holds.
        """
        rows = self._owner_file.rows(
            _OPEN_ASSIGNMENTS,
            (
                to_column(person),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
            ),
        )
        return [_assignment_summary(row, person) for row in rows]

    def held_by(self, person: PersonId) -> list[AssignmentSummary]:
        """List every assignment that a person holds or held, in any state (UC-36 main-retrieve.2).

        The contract of get_person reads ``open_of``, while the use case shows her assignments
        with their states, a Complete one among them, so the use case decides (D-1114).

        Steps that call it: get_person 3.2.

        Args:
            person: The holder.

        Returns:
            One summary for each assignment, newest issue first, so the work of today stands above
            that of past years. An escalation is listed and left out as in ``open_of``, and
            ``sequences_left`` and ``media_size`` are None for the same reasons.
        """
        rows = self._owner_file.rows(_EVERY_ASSIGNMENT, (to_column(person),))
        return [_assignment_summary(row, person) for row in rows]

    def open_load(self, person: PersonId) -> int:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_person_by_contact 3.1, get_person_by_full_name 3.1,
        list_active_coordinators 3.1 and get_people_listing 3.1.
        """
        raise NotImplementedError

    def get_batch_sequences(self, assignment: AssignmentId) -> set[SequenceId]:
        """List the sequences that the batch of an assignment holds now.

        A membership that a coordinator freed no longer holds its sequence (UC-02 E10).

        Steps that call it: get_media_wait 2.

        Args:
            assignment: The assignment.

        Returns:
            The sequences; empty for an assignment that Annotation's file lacks.
        """
        rows = self._owner_file.rows(
            "SELECT m.sequence FROM batch_assignment b JOIN batch_membership m"
            " ON m.batch = b.batch WHERE b.id = ? AND m.held = 1 AND m.freed_because IS NULL",
            (to_column(assignment),),
        )
        return {SequenceId(UUID(str(row[0]))) for row in rows}

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        """Give each field that a member's open review assignments hold, with its sequence.

        The design returns the fields alone and reads each sequence through
        FieldOfASequenceView; one statement gives both, from the same row.

        Steps that call it: count_fields_waiting_for_media 2.

        Args:
            member: The member.

        Returns:
            The fields that her Issued or Being worked review batches hold, by field.
        """
        rows = self._owner_file.rows(
            "SELECT f.id, f.sequence FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " JOIN held_field h ON h.review_batch = b.batch AND h.held = 1"
            " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
            " WHERE a.holder = ? AND a.state IN (?, ?)",
            (
                to_column(member),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
            ),
        )
        return {
            FieldOfASequenceId(UUID(str(row[0]))): SequenceId(UUID(str(row[1]))) for row in rows
        }

    def is_open(self, person: PersonId, batch: BatchId) -> bool:
        """Tell whether a person holds an assignment of a batch that counted and has not ended.

        Annotation keeps a take's arrival beside its covered sequences, and a take that has not
        arrived yet has none: the assignment shows only once the take counts (UC-01 main.4, E9).
        A take that lost on arrival has no row at all.

        Steps that call it: list_media_shortfalls 3, and Media's preparation of an assignment's
        media (UC-01 main.4).

        Args:
            person: The holder.
            batch: The batch, of either kind.

        Returns:
            True while such an assignment is Issued or Being worked.
        """
        rows = self._owner_file.rows(
            "SELECT 1 FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ? AND b.batch = ? AND a.state IN (?, ?)"
            " AND json_extract(b.covered_sequences, '$.arrival') IS NOT NULL",
            (
                to_column(person),
                to_column(batch),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
            ),
        )
        return bool(rows)

    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Give the expert who escalated the fields of an assignment (UC-19 main.1).

        A coordinator who replaces the person named issues the new escalation, so the read follows
        each replacement back to the escalation that the expert issued (A202, UC-19 E10.1). The
        class diagrams lack the method, as they lack ``closed_by`` and ``settled_by``; the change
        that tells the Desktop shell whom each notice concerns added the three (D-1114).

        Args:
            escalation: The assignment that holds the escalated fields.

        Returns:
            The expert, or None when Annotation's file holds no such escalation.
        """
        rows = self._owner_file.rows(
            f"SELECT {_ESCALATING_EXPERT}"  # noqa: S608  # nosec B608  # Joins a constant only.
            " FROM assignment a WHERE a.id = ?",
            (to_column(escalation),),
        )
        expert = rows[0][0] if rows else None
        return None if expert is None else PersonId(UUID(str(expert)))

    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Give the assignment that a cancellation, a reassignment or a hand-back closed.

        A closing that lost to an earlier one has no row (UC-05 E2.1), so the assignment and its
        people never change. Each list names an animal once, by the field on which its answers
        count now, so a later match of two tracks may change the lists (UC-37).

        Args:
            record: The closing's record.

        Returns:
            The assignment with its people, or None when the record closed none.
        """
        rows = self._owner_file.rows(
            f"SELECT {_ESCALATING_EXPERT},"  # noqa: S608  # nosec B608  # Joins a constant only.
            f" a.id, a.holder, {_FIELDS_LEFT_OF_THE_CLOSING}, r.replacement, n.holder,"
            f" {_FIELDS_OF_THE_REPLACEMENT}"
            " FROM assignment_closing c JOIN assignment a ON a.id = c.assignment"
            " LEFT JOIN reassignment r ON r.id = c.id"
            " LEFT JOIN assignment n ON n.id = r.replacement WHERE c.id = ?",
            (to_column(record),),
        )
        return _closed_assignment(rows[0]) if rows else None

    def settled_by(self, record: RecordId) -> tuple[ClosedAssignment, ...]:
        """List the escalations that a record left with nothing for their holder to answer.

        Args:
            record: The record, such as the answer that made the last field Final (UC-19 E7).

        Returns:
            Each escalation that became Complete through it, in the order of their identifiers.
        """
        rows = self._owner_file.rows(
            f"SELECT {_ESCALATING_EXPERT},"  # noqa: S608  # nosec B608  # Joins a constant only.
            " a.id, a.holder, NULL, NULL, NULL, NULL FROM escalation e"
            " JOIN assignment a ON a.id = e.id WHERE e.settled_by = ? ORDER BY a.id",
            (to_column(record),),
        )
        return tuple(_closed_assignment(row) for row in rows)


def _closed_assignment(row: tuple[ColumnValue, ...]) -> ClosedAssignment:
    """Read a closed assignment from the columns that ``closed_by`` and ``settled_by`` select."""
    expert, assignment, holder, fields, successor, successor_holder, successor_fields = row
    return ClosedAssignment(
        assignment=AssignmentId(UUID(str(assignment))),
        holder=PersonId(UUID(str(holder))),
        escalating_expert=None if expert is None else PersonId(UUID(str(expert))),
        fields=_fields_listed(fields),
        successor=None if successor is None else AssignmentId(UUID(str(successor))),
        successor_holder=None
        if successor_holder is None
        else PersonId(UUID(str(successor_holder))),
        successor_fields=_fields_listed(successor_fields),
    )


def _fields_listed(listed: ColumnValue) -> tuple[FieldOfASequenceId, ...]:
    """Read a JSON list of fields of a sequence; a column without a value lists none."""
    if listed is None:
        return ()
    return tuple(FieldOfASequenceId(UUID(field)) for field in json.loads(str(listed)))


_PLACES_REACHED: Final = (
    "SELECT id, name, last_run_at FROM backup_place WHERE last_run_at IS NOT NULL ORDER BY name, id"
)


class BackupView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read BackupView: Synchronisation and membership; Desktop shell. Each
    method reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def __init__(
        self, owner_file: OwnerFile, people: "PeopleView", deployments: "DeploymentView"
    ) -> None:
        """Keep Media's file and the views of the people and of the deployments.

        Args:
            owner_file: Media's file, which holds the backup places and the copies on them.
            people: Synchronisation's view of the people, which tells when a person's files were
                erased, since only its file keeps the notes (D-1057).
            deployments: The Field register's view of its deployments, which gives the code of
                each deployment, since only its file keeps them (D-1057).
        """
        super().__init__(owner_file)
        self._people = people
        self._deployments = deployments

    def holding_person_files(self, person: PersonId) -> list[BackupHeld]:
        """List the backups that may still hold a person's two files (UC-36 main-delete.2, D-958).

        A backup drops the erased files at its next run, so it keeps hers until a run ends at or
        after their erasure. Before the erasure, every place that a run reached is listed. The
        contract of the warning names only the places whose last run is older than the last version
        of her files, and so leaves out a disk that a later run gave that version. UC-36
        main-update.1a says that each backup keeps them, so the use case decides (D-1114).

        The list may name a place that holds nothing of hers: one whose last run came before she
        joined stays listed until its next run.

        Steps that call it: get_person_removal 3 and get_anonymisation_warning 3.

        Args:
            person: The person, whose row a deletion may have taken away.

        Returns:
            One item for each such place, in the order of the places' names, as
            list_backups_kept gives a place. A place that no run reached holds no backup, so it is
            left out. A place recorded lost stays, with nothing held.
        """
        erased_at = self._people.person_files_erased_at(person)
        reached = [
            (BackupPlaceId(UUID(str(place))), str(name), _instant_of(last_run_at))
            for place, name, last_run_at in self._owner_file.rows(_PLACES_REACHED)
        ]
        listed = [
            (place, name, last_run_at)
            for place, name, last_run_at in reached
            if erased_at is None or last_run_at < erased_at
        ]
        held = deployments_by_place(
            self._owner_file.rows(
                DEPLOYMENTS_HELD,
                (FileState.ERASED.value, identifier_list(place for place, _, _ in listed)),
            )
        )
        codes = {
            deployment: self._deployments.get_code(deployment)
            for deployments in held.values()
            for deployment in deployments
        }
        return [
            BackupHeld(
                backup=place,
                place=name,
                holds=holdings_text(codes[deployment] for deployment in held.get(place, ())),
                backed_up_on=last_run_at.date(),
            )
            for place, name, last_run_at in listed
        ]

    def deployments_left_by(self, loss: RecordId, place: BackupPlaceId) -> int:
        """Count the deployments that a lost place left without a verified copy (UC-15 V6.2).

        Media counts them when it handles the record of the loss, so a backup made since then
        changes no answer. The class diagrams lack the method; the change that tells the Desktop
        shell whom each notice concerns added it (D-1114).

        Args:
            loss: The record that recorded the place lost.
            place: The backup place.

        Returns:
            The number of deployments; 0 when Media's file holds no such loss.
        """
        rows = self._owner_file.rows(
            "SELECT deployments_left FROM lost_backup_place WHERE record = ? AND backup_place = ?",
            (to_column(loss), to_column(place)),
        )
        return int(str(rows[0][0])) if rows else 0


HELD_SEQUENCES: Final = (
    "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1"
    " UNION"
    " SELECT s.sequence FROM held_field h"
    " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
    " WHERE h.review_batch = ? AND h.held = 1"
)
"""The statement that lists the sequences a batch holds now, over Annotation's file.

An annotation batch holds sequences by membership, and a review batch holds the sequences of its
doubtful fields. A sequence or field that left the batch keeps its row with ``held = 0``
(UC-06 V5). The statement takes the batch's identifier twice. Annotation's service and
``BatchView.sequences_of`` both run it, so the two never disagree on what a batch holds.
"""


# The batches of some sequences, by the two ways that HELD_SEQUENCES gives for a batch to hold one.
# UNION drops the repeated pairs, so a review batch counts a sequence once, however many of its
# fields it holds.
_OPEN_BATCH_HOLDS: Final = (
    "SELECT b.code, COUNT(*) FROM ("
    "SELECT m.batch, m.sequence FROM batch_membership m"
    " WHERE m.held = 1 AND m.sequence IN (SELECT value FROM json_each(?))"
    " UNION"
    " SELECT h.review_batch, f.sequence FROM field_of_a_sequence f"
    " JOIN held_field h ON h.field_of_a_sequence = f.id"
    " WHERE h.held = 1 AND f.sequence IN (SELECT value FROM json_each(?))"
    ") held JOIN batch b ON b.id = held.batch WHERE b.state = ? GROUP BY b.id ORDER BY b.code"
)


# HELD_SEQUENCES for several batches, so that a scope of any size takes one statement.
_SEQUENCES_OF_BATCHES: Final = (
    "SELECT sequence FROM batch_membership"
    " WHERE batch IN (SELECT value FROM json_each(?)) AND held = 1"
    " UNION"
    " SELECT s.sequence FROM held_field h"
    " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
    " WHERE h.review_batch IN (SELECT value FROM json_each(?)) AND h.held = 1"
)
# A set that an annotation batch was cut from is over (UC-06 V3.2, D-533).
_SEQUENCES_OF_SET: Final = (
    "SELECT each.value FROM prioritised_set AS s, json_each(s.sequences) AS each"
    " WHERE s.id = ?"
    " AND NOT EXISTS (SELECT 1 FROM annotation_batch WHERE cut_from = s.id)"
)


class BatchView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read BatchView: Field register; Media; Models and datasets. Each method
    reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def holding(self, uncovered: set[SequenceId]) -> "set[BatchView]":
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_sequences_without_result 5.
        """
        raise NotImplementedError

    def codes_of(self, batches: set[BatchId]) -> list[str]:
        """Give the codes of batches, deleted ones included.

        A run keeps the name of what it covered after a coordinator deletes the batch.

        Steps that call it: list_inference_runs 3.8, and list_sequences_blocking_regroup 5 through
        Media's ChangeViews.code_of.

        Args:
            batches: The batches.

        Returns:
            One code for each batch that the file holds, in the order of the codes.
        """
        rows = self._owner_file.rows(
            "SELECT code FROM batch WHERE id IN (SELECT value FROM json_each(?)) ORDER BY code",
            (identifier_list(batches),),
        )
        return [str(code) for (code,) in rows]

    def open_batch_holds(
        self, sequences: collections.abc.Collection[SequenceId]
    ) -> list[OpenBatchHold]:
        """Count, for each open batch, how many of some sequences it holds (UC-13 E3, D-671).

        The class diagram passes the deployment, whose sequences only Media's file tells, so the
        Field register's adapter finds them and passes them (D-1057, D-1114).

        Steps that call it: get_deployment_deletion_warning 6.

        Args:
            sequences: The sequences of the deployment.

        Returns:
            One item for each open batch, of either kind, that holds one of the sequences, in
            the order of the batches' codes.
        """
        listed = identifier_list(sequences)
        rows = self._owner_file.rows(_OPEN_BATCH_HOLDS, (listed, listed, BatchState.OPEN.value))
        return [
            OpenBatchHold(batch=BatchCode(str(code)), sequence_count=int(str(count)))
            for code, count in rows
        ]

    def open_batches_holding(self, sequence: SequenceId) -> set[BatchCode]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: regroup_sequences 5, get_media_move_warning 4 and
        list_sequences_blocking_regroup 5.
        """
        raise NotImplementedError

    def open_batches_needing_here(
        self, media: set[MediaId], coordinator: PersonId
    ) -> list[BatchCode]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_free_space_previews 5.
        """
        raise NotImplementedError

    def scope_sequences(self, scope: PartitionScope) -> set[SequenceId]:
        """List the sequences of a batches level or of a released set, with one statement.

        Annotation's file holds these two levels. A level of a survey, of stations or of
        deployments takes its deployments from the Field register's file and its sequences from
        Media's file, so Media's reader answers it (D-1038, UC-06 E5.1). A released set that a
        cut ended holds none, since the cut left its sequences to the batches it made.

        Steps that call it: list_unverified_sequences 2.

        Args:
            scope: A batches level, or the level of a released set.

        Returns:
            Its sequences.

        Raises:
            ValueError: When the level is of another kind, which the caller resolves itself.
        """
        if scope.level is ScopeLevel.BATCHES:
            listed = identifier_list(scope.batches)
            rows = self._owner_file.rows(_SEQUENCES_OF_BATCHES, (listed, listed))
        elif scope.level is ScopeLevel.PRIORITISED_SET and scope.prioritised_set is not None:
            rows = self._owner_file.rows(_SEQUENCES_OF_SET, (str(scope.prioritised_set),))
        else:
            message = f"Annotation's file holds no sequences of a {scope.level.value} level"
            raise ValueError(message)
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def sequences_of(self, batch: BatchId) -> set[SequenceId]:
        """List the sequences that a batch holds now.

        Media's view adds up the size of a batch's media through this read, because only
        Annotation's file knows which sequences a batch holds (D-1057). The class diagrams lack
        the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it: MediaView.total_size.

        Args:
            batch: The batch, of either kind.

        Returns:
            The sequences it holds; none for a batch that the file lacks.
        """
        rows = self._owner_file.rows(HELD_SEQUENCES, (to_column(batch), to_column(batch)))
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def sequences_ever_in(self, batch: BatchId) -> set[SequenceId]:
        """List every sequence that a batch has held, those that left it included.

        A sequence or field that left a batch keeps its row with ``held = 0`` (UC-06 V5), so the
        list covers every sequence whose media a take of the batch brought. Media removes those
        files once the assignment ends (UC-01 main.4). The class diagrams lack the method, as
        they lack ``sequences_of``; the change that prepares an assignment's media added it
        (D-1114).

        Steps that call it: Media's preparation of an assignment's media (UC-01 main.4).

        Args:
            batch: The batch, of either kind.

        Returns:
            The sequences; none for a batch that the file lacks.
        """
        rows = self._owner_file.rows(
            "SELECT sequence FROM batch_membership WHERE batch = ?"
            " UNION"
            " SELECT s.sequence FROM held_field h"
            " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
            " WHERE h.review_batch = ?",
            (to_column(batch), to_column(batch)),
        )
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def annotation_batches(self) -> list[AnnotationBatchReading]:
        """List every annotation batch that nobody deleted, with all it ever held.

        A person may run the models again on a complete or a cancelled batch (UC-33 V2.1), and
        its memberships have ended by then, so the reading keeps the ended ones, as
        ``sequences_ever_in`` does. A review batch holds doubtful fields and no whole sequences,
        so it stays out. The class diagrams lack the method; the task that lists what an
        inference run may cover added it (D-1114).

        Steps that call it: get_inference_options 5.

        Returns:
            The batches, in no set order.
        """
        rows = self._owner_file.rows(
            "SELECT b.id, b.code, b.coordinators_only, m.sequence FROM annotation_batch a"
            " JOIN batch b ON b.id = a.id LEFT JOIN batch_membership m ON m.batch = b.id"
            " WHERE b.deleted_at IS NULL"
        )
        facts: dict[str, tuple[ColumnValue, ColumnValue]] = {}
        held: dict[str, set[SequenceId]] = {}
        for batch, code, coordinators_only, sequence in rows:
            facts[str(batch)] = (code, coordinators_only)
            sequences = held.setdefault(str(batch), set())
            # The outer join gives a batch without memberships one row that names no sequence.
            if sequence is not None:
                sequences.add(SequenceId(UUID(str(sequence))))
        return [
            AnnotationBatchReading(
                batch=BatchId(UUID(batch)),
                code=BatchCode(str(code)),
                coordinators_only=bool(coordinators_only),
                sequences=frozenset(held[batch]),
            )
            for batch, (code, coordinators_only) in facts.items()
        ]


class BlankingView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read BlankingView: Media. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).
    """

    def __init__(self, owner_file: OwnerFile, outbox: OwnerFile) -> None:
        """Keep the owner's file and the file of its outbox, which holds the acts not yet sent.

        Args:
            owner_file: The file of Synchronisation and membership.
            outbox: The file of the outbox, ``OUTBOX_FILE``.
        """
        super().__init__(owner_file)
        self._outbox = outbox

    def blanked_since(self, last_run_at: dt.datetime) -> set[BlankingAct]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_backup_removals 6.
        """
        raise NotImplementedError

    def get_blanking_time(self, field: ObservationFieldId) -> dt.datetime:
        """Give the time of the last act that blanked answers of a field.

        A coordinator reads the backups right after she blanks, while her act may still wait in
        the outbox, so the waiting acts count with the arrived ones (UC-43 E8.3, D-953). The last
        act decides, since a backup that ran before it still holds the answers that it blanked.

        Steps that call it: list_backups_holding_field_answers 2.

        Args:
            field: The observation field.

        Returns:
            The trusted time at which the act was made (D-371).

        Raises:
            UnknownIdentifierError: When no act blanked an answer of the field, against P2.
        """
        arrived = self._owner_file.rows(
            # The type and the mark are Annotation's record of a blanked answer (D-953).
            'SELECT "time" FROM "record" WHERE "type" = \'Answer\' AND "verdict" = ?'
            " AND json_extract(\"body\", '$.blanked') = 1"
            " AND json_extract(\"body\", '$.field') = ?",
            (to_column(Verdict.COUNTS), str(field)),
        )
        times = [dt.datetime.fromisoformat(str(time)) for (time,) in arrived]
        times.extend(self._waiting_times(field))
        if not times:
            message = f"no act blanked an answer of the field {field}"
            raise UnknownIdentifierError(message)
        return max(times)

    def _waiting_times(self, field: ObservationFieldId) -> Iterator[dt.datetime]:
        for (line,) in self._outbox.rows('SELECT "line" FROM "outbox_records"'):
            record = decode_record(cast("bytes", line))
            blanks = record.type == "Answer" and record.body.get("blanked") is True
            if blanks and record.body.get("field") == str(field):
                yield record.time


class CameraView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read CameraView: Media; Synchronisation and membership. Each method reads
    the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def get_camera(self, visit: VisitId) -> Camera:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_card_import_preview 4.
        """
        raise NotImplementedError

    def get_serial_number(self, deployment: DeploymentId) -> str:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_files_of_other_camera 3.
        """
        raise NotImplementedError

    def identity_of(self, deployment: DeploymentId) -> CameraIdentity:
        """Give the make, model and serial number of the camera that a deployment placed.

        The class diagrams give get_camera, whose Camera names no make and no model, and
        get_serial_number, whose text cannot be empty; the planner added this method on 18
        November 2026 (D-1114).

        Steps that call it, through Media's CardVisits.get_camera: get_card_import_preview 4 and
        list_files_of_other_camera 3, as in the class diagrams. Seven more call it at no step that
        the class diagrams name: get_archive_import_result, get_archive_proposal,
        get_arrival_photo_question, get_clock_check, get_time_correction_result, import_archive
        and list_files_outside_period.

        Args:
            deployment: The deployment, which the Field register holds.

        Returns:
            The camera record's three fields, each None when the record leaves it empty.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.named_rows(
            'SELECT mk."name" AS "make", md."name" AS "model", c."serial_number"'
            ' FROM "deployment" d JOIN "camera" c ON c."id" = d."camera"'
            ' LEFT JOIN "camera_make" mk ON mk."id" = c."camera_make"'
            ' LEFT JOIN "camera_model" md ON md."id" = c."camera_model" WHERE d."id" = ?',
            (to_column(deployment),),
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        return copy_of(CameraIdentity, rows[0])

    def any_registered(self) -> bool:
        """Tell whether the register holds a camera, whichever way it entered.

        The coordinators' home then stops asking for the camera register (UC-46 main.4, D-813).
        The class diagrams lack the method (D-1114).

        Returns:
            True once one camera has a row, deleted cameras included.
        """
        return bool(self._owner_file.rows('SELECT 1 FROM "camera" LIMIT 1'))


class CardView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read CardView: Annotation; Field register; Models and datasets;
    Publication and analysis; Synchronisation and membership. Each method reads the owner's SQLite
    file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def name_of(self, card: CardId) -> str:
        """Give the label of a card.

        Steps that call it: list_inference_runs 3.5.

        Args:
            card: A card that Media holds.

        Returns:
            Its label.

        Raises:
            UnknownIdentifierError: When Media holds no such card.
        """
        names = self.names_of({card})
        if not names:
            message = f"Media holds no card {card}"
            raise UnknownIdentifierError(message)
        return names[0]

    def names_of(self, cards: collections.abc.Set[CardId]) -> list[str]:
        """Give the labels of cards with one read, whatever their number.

        The class diagrams give ``name_of`` alone, which would take one statement for each card,
        so the task that reports the inference runs added this read (D-1114).

        Steps that call it: list_inference_runs 3.5.

        Args:
            cards: The cards.

        Returns:
            One label for each card that Media holds, in the order of the labels.
        """
        rows = self._owner_file.rows(
            "SELECT label FROM card WHERE id IN (SELECT value FROM json_each(?)) ORDER BY label",
            (identifier_list(cards),),
        )
        return [str(label) for (label,) in rows]

    def is_imported(self, card: CardId) -> bool:
        """Tell whether Media has imported a card, so that a visit may name it.

        A visit typed by hand links only a card that Media holds (UC-13 V11.2). The class
        diagrams lack the method; the planner added it on 18 November 2026 (D-1114).

        Args:
            card: The card.

        Returns:
            True when Media's file holds the card, from the first record of its import on.
        """
        rows = self._owner_file.rows('SELECT 1 FROM "card" WHERE "id" = ?', (to_column(card),))
        return bool(rows)

    def imported_cards(self) -> list[dtos.CardOption]:
        """List every imported card with its deployment and the days that it covers.

        A card without a medium was never imported, as in the list of imports (UC-52 V1.1), so
        it stays out. The class diagrams lack the method; the task that lists what an inference
        run may cover added it (D-1114).

        Steps that call it: get_inference_options 3.

        Returns:
            The cards, in no set order.
        """
        rows = self._owner_file.rows(
            'SELECT c."id", c."label", c."deployment", c."period", MAX(m."timestamp")'
            ' FROM "card" c JOIN "card_medium" m ON m."card" = c."id" GROUP BY c."id"'
        )
        return [
            dtos.CardOption(
                card=CardId(UUID(str(card))),
                label=str(label),
                deployment=DeploymentId(UUID(str(deployment))),
                period=card_days(_instants_of(str(period)), _instant_of(last_file)),
            )
            for card, label, deployment, period, last_file in rows
        ]

    def any_imported(self) -> bool:
        """Tell whether Media has imported a card, from an archive or on its own.

        The coordinators' home then stops asking for the archive of cards (UC-46 main.4, D-813).
        A card without a medium was never imported, as ``imported_cards`` reads it. The class
        diagrams lack the method (D-1114).

        Returns:
            True once one card holds a medium.
        """
        return bool(self._owner_file.rows('SELECT 1 FROM "card_medium" LIMIT 1'))

    def binned_erased_or_retained(self) -> tuple[tuple[MediaId, FileState], ...]:
        """List the media whose file a person took out of use, so no package carries it.

        Publication and analysis reads it when an export starts and before a retry compares
        (D-956, D-968).

        Returns:
            Each medium in the recycle bin, erased or retained with its state, in the order of
            the identifiers.
        """
        rows = self._owner_file.rows(TAKEN_OUT_MEDIA)
        return tuple((MediaId(UUID(str(medium))), FileState(str(state))) for medium, state in rows)


class CloudFileView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read CloudFileView: Models and datasets. Each method reads the owner's
    SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def file_exists(self, m: ModelId) -> bool:
        """Tell whether the shared folder still holds a model's weights files.

        Synchronisation and membership keeps what the shared folder listed at its last move of
        the weights, and a record that the file left for good outranks that listing (D-895).

        Steps that call it: delete_retired_weight_files 3.

        Args:
            m: The model.

        Returns:
            True while the last listing holds a file of the model and no record says it left.
        """
        return self._listed_size(m) is not None

    def file_size(self, model: ModelId) -> int:
        """Give the bytes that a model's weights files take in the shared folder.

        Steps that call it: get_weights_deletion_preview 3.1 and get_model_removal 3.

        Args:
            model: The model.

        Returns:
            The sum of the sizes of its files at the last listing; 0 when the folder holds none.
        """
        return self._listed_size(model) or 0

    def _listed_size(self, model: ModelId) -> int | None:
        """Sum the listed files of a model that no record calls gone; None when there are none."""
        rows = self._owner_file.rows(
            'SELECT SUM(f."size") FROM "weights_file" f WHERE f."model" = ? AND NOT EXISTS'
            ' (SELECT 1 FROM "model_weights" w WHERE w."model" = f."model" AND w."gone" = 1)',
            (to_column(model),),
        )
        # SQLite's SUM gives NULL over no row and an integer over the integer sizes.
        total = rows[0][0]
        return total if isinstance(total, int) else None


class ComputerKeyView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ComputerKeyView: Models and datasets. Each method reads the owner's
    SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """


# A removal drops the person's row and keeps her identifier, so the two tables answer apart (D-228).
_ACCESS_LOST: Final = (
    'SELECT 1 FROM "folder_refusal"'
    ' UNION ALL SELECT 1 FROM "computer_key" k WHERE k."computer_key" = ?'
    ' AND (EXISTS (SELECT 1 FROM "person_removal" r WHERE r."id" = k."person")'
    ' OR EXISTS (SELECT 1 FROM "person" p WHERE p."id" = k."person" AND p."status" = ?))'
    " LIMIT 1"
)


class ComputerView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ComputerView: Media. Synchronisation and membership, the owner,
    reads the rule of lost access here too, so the rule exists once. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whose computer a key signs for, revoked keys included.

        Synchronisation and membership registers each key with its person (D-580). Media asks
        it so that a batch that a coordinator assigns reaches the holder's computer (UC-07
        main.4).

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The person; None while the key's registration has not arrived.
        """
        rows = self._owner_file.rows(
            'SELECT "person" FROM "computer_key" WHERE "computer_key" = ? ORDER BY "id" LIMIT 1',
            (to_column(key),),
        )
        return None if not rows else PersonId(UUID(str(rows[0][0])))

    def has_lost_access(self, key: ComputerKeyId) -> bool:
        """Tell whether the person of this computer has lost her access to the organisation.

        She loses it once one of three facts holds (D-769, D-929):

        - Her removal has arrived here (UC-36 main-delete.2).
        - Her inactive status has arrived here (UC-36 main-update.2).
        - An exchange of this computer met the storage's refusal of the shared folder.

        The rule reads what holds now. A role granted to her again makes her active (UC-36 V3),
        and an exchange that reaches the folder again clears the refusal. A key whose
        registration has not arrived names nobody, so there only the refusal counts.

        Args:
            key: This computer's key, by its full fingerprint.

        Returns:
            True while one of the three facts holds.
        """
        rows = self._owner_file.rows(_ACCESS_LOST, (to_column(key), PersonStatus.INACTIVE.value))
        return bool(rows)


class ConsensusRuleView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ConsensusRuleView: Publication and analysis; Synchronisation and
    membership. Each method reads the owner's SQLite file, opened read-only, and never writes it
    (D-1038, D-1057).
    """

    def version(self) -> RuleVersionNumber:
        """Give the version of the consensus rule that rules the organisation now.

        An export names this version in its release record, so a reader knows which rule weighed
        the answers behind the package (D-587, TC-12).

        Steps that call it: export_package 11.

        Returns:
            The number of the version in force, the one whose span has no end.

        Raises:
            UnknownIdentifierError: When Annotation's file holds no rule in force, because the
                organisation's founding record has not reached this computer (D-1098).
        """
        # Annotation's subscriber clears `organisation_ruled` on the version that a newer one
        # replaces, so the one row that still names the organisation is the version in force.
        rows = self._owner_file.rows(
            'SELECT "number" FROM "consensus_rule" WHERE "organisation_ruled" IS NOT NULL'
        )
        if not rows:
            message = "Annotation's file holds no consensus rule in force yet"
            raise UnknownIdentifierError(message)
        ((number,),) = rows
        return RuleVersionNumber(int(str(number)))


# The held media that stand at another station today, by version: a moved medium stands in the
# deployment of its latest record, and a deployment at the station of its latest record. A record's
# trusted time orders two records of one row, and its identifier breaks a tie (D-371, D-1091).
# MATERIALIZED makes SQLite pick the held rows of the moved media first. Otherwise it indexes every
# held row of a season at each move, which takes three times as long on the core's thread (QA-6).
_MOVED_ELSEWHERE: Final = """
WITH held AS MATERIALIZED (
    SELECT dataset_version, medium, station_when_saved
    FROM held_medium WHERE medium IN (SELECT value FROM json_each(?1))
), now AS (
    SELECT medium, deployment, ROW_NUMBER() OVER (
        PARTITION BY medium ORDER BY recorded_at DESC, record DESC
    ) AS latest
    FROM moved_medium WHERE medium IN (SELECT value FROM json_each(?1))
), place AS (
    SELECT deployment, station, ROW_NUMBER() OVER (
        PARTITION BY deployment ORDER BY recorded_at DESC, record DESC
    ) AS latest
    FROM deployment_station
)
SELECT held.dataset_version, json_group_array(held.medium),
    (SELECT json_group_array(id) FROM evaluation WHERE dataset_version = held.dataset_version)
FROM held
JOIN now ON now.medium = held.medium AND now.latest = 1
JOIN place ON place.deployment = now.deployment AND place.latest = 1
WHERE place.station <> held.station_when_saved
AND held.dataset_version NOT IN (SELECT version FROM version_removal WHERE counted)
GROUP BY held.dataset_version
ORDER BY held.dataset_version
"""


class DatasetVersionView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read DatasetVersionView: Annotation; Media. Each method reads the owner's
    SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def carrying(self, field: ObservationFieldId) -> list[DatasetVersionReading]:
        """Give every dataset version that carries a field.

        Steps that call it: get_restriction_impact 4.

        Args:
            field: The observation field.

        Returns:
            Every version that carries the field, in the order of their names, whether it is
            still in use or not, since its values stay readable until they are blanked (D-953).
        """
        rows = self._owner_file.rows(
            'SELECT v."name" FROM "dataset_version" v WHERE EXISTS (SELECT 1 FROM "carried_field" c'
            ' WHERE c."dataset_version" = v."id" AND c."field" = ?) ORDER BY v."name", v."number"',
            (str(field),),
        )
        return [DatasetVersionReading(name=str(name)) for (name,) in rows]

    def marks_for(self, media: set[MediaId]) -> list[DatasetVersionMark]:
        """Mark each version that holds one of the media now at another station.

        The mark names the version, every evaluation made on it and those media (UC-14 V3.2,
        V12.3; D-681). A medium that stands at the station where the version found it marks
        nothing, whichever deployment holds it. A version whose removal counts gets no mark.

        Steps that call it: get_media_move_result 5, through Media's ChangeViews.dataset_marks.

        Args:
            media: The media that a coordinator moved.

        Returns:
            One mark for each such version, in the order of the versions' identifiers.
        """
        return [
            DatasetVersionMark(
                dataset_version=DatasetVersionId(UUID(str(version))),
                evaluations=frozenset(
                    EvaluationId(UUID(each)) for each in json.loads(str(evaluations))
                ),
                media_now_elsewhere=frozenset(
                    MediaId(UUID(each)) for each in json.loads(str(moved))
                ),
            )
            for version, moved, evaluations in self._owner_file.rows(
                _MOVED_ELSEWHERE, (identifier_list(media),)
            )
        ]

    def referencing(self, media: set[MediaId]) -> list[DatasetVersion]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_free_space_previews 6.
        """
        raise NotImplementedError

    def media_for_level(
        self, dataset_version: DatasetVersionId, level: EvaluationLevel | None
    ) -> set[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_unreadable_media 2.
        """
        raise NotImplementedError


# pylint: disable-next=too-many-public-methods  # The design gives each read, and night_place_of.
class DeploymentView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read DeploymentView: Media; Models and datasets; Publication and analysis.
    Each method reads the owner's SQLite file, opened read-only, and never writes it (D-1038,
    D-1057).
    """

    def names_of(self, deployments: set[DeploymentId]) -> list[str]:
        """Give the codes of deployments, which name them on screen.

        Steps that call it: list_inference_runs 3.6.

        Args:
            deployments: The deployments.

        Returns:
            One code for each deployment that the register holds, in the order of the codes.
        """
        rows = self._owner_file.rows(
            "SELECT code FROM deployment WHERE id IN (SELECT value FROM json_each(?))"
            " ORDER BY code",
            (identifier_list(deployments),),
        )
        return [str(code) for (code,) in rows]

    def get_deployment(self, visit: VisitId) -> Deployment:
        """Give the deployment of a visit, with its period, its UTC offset and its state.

        Media reads it before it imports the card that the visit took out, to refuse a
        deployment that another computer deleted or changed (UC-14 E17). A deleted deployment is
        therefore given with its deletion time.

        Steps that call it: import_card 3 and get_archive_proposal 4.

        Args:
            visit: The visit, which the Field register holds (UC-14 main.2).

        Returns:
            The visit's deployment, as the Field register's file holds it.

        Raises:
            UnknownIdentifierError: When the file holds no such visit, because the caller broke
                the precondition that the visit exists.
        """
        rows = self._owner_file.named_rows(
            'SELECT d.* FROM "deployment" d JOIN "visit" v ON v."deployment" = d."id"'
            ' WHERE v."id" = ?',
            (to_column(visit),),
        )
        if not rows:
            message = f"the Field register holds no visit {visit}"
            raise UnknownIdentifierError(message)
        return copy_of(Deployment, rows[0])

    def find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Give a deployment by its identifier, with its period, its UTC offset and its code.

        The class diagrams read the period, the code and the state one method each, with no
        body yet; the planner added this method on 18 November 2026, so one read gives them all
        (D-1114). A deleted deployment comes with its deletion time, as in get_deployment.

        Steps that call it, through Media's CardVisits.find_deployment, at the step where the
        class diagrams read the deployment's state, period or code: get_backup_result 4,
        get_card_import_result 4, get_clock_check 5, get_lost_place_effect 4,
        get_media_move_result 4, get_time_correction_result 5, list_files_in_other_deployment 4
        and list_files_outside_period 3. Three more call it at no step that the class diagrams
        name: correct_clock, get_archive_import_result and get_backup_plan.

        Args:
            deployment: The deployment, which the Field register holds.

        Returns:
            The deployment, as the Field register's file holds it.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.named_rows(
            'SELECT * FROM "deployment" WHERE "id" = ?', (to_column(deployment),)
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        return copy_of(Deployment, rows[0])

    def moment_card_left(
        self,
        deployment: DeploymentId,
        card: CardId,
        visit: VisitId | None,
        *,
        after: dt.datetime,
    ) -> dt.datetime | None:
        """Give the moment of the visit that took a card out of a deployment.

        The visit that the card's row in Media names gives it, when it is a visit of the
        deployment. Else the earliest visit of the deployment that names the card gives it.

        A move can leave neither. The row then names no visit, or a visit of another
        deployment, and no visit names the card (MC4 and MV6 in docs/design/media.md). A visit
        of the deployment after ``after`` then gives the moment, since the nights run from the
        last confirmed time to the next visit (D-981). The placement and the relocation that
        started the deployment took no card out of it, so neither gives one (row FRC-1 of
        docs/design/field-register.md), but a starting visit retyped as a retrieval or a swap
        does (D-649). Each visit takes one card (D-651), so the earliest visit that names no
        card comes first. A visit that names another card gives the moment only when no other
        fits, as when two cards were swapped and only one has moved back. The class diagrams
        lack the method; the task of the stretches' days added it (D-1114).

        Args:
            deployment: The deployment that holds the card's media.
            card: The card.
            visit: The visit that the card's row names, or None.
            after: The card's last confirmed time in the deployment, or the deployment's start
                when the card has none.

        Returns:
            The visit's moment as the register holds it now, or None when no visit of the
            deployment fits.
        """
        # IS answers 0 for an empty column, where = answers NULL. With =, a visit that names no
        # card would sort last, and a deployment without a starting visit would lose its
        # relocations.
        rows = self._owner_file.rows(
            'SELECT "moment" FROM "visit" WHERE "deployment" = ?1'
            ' AND ("id" IS ?2 OR "card_taken_out" IS ?3'
            ' OR ("moment" > ?4 AND "action" <> ?5 AND NOT ("action" = ?6 AND "id" IS'
            ' (SELECT "starting_visit" FROM "deployment" WHERE "id" = ?1))))'
            ' ORDER BY "id" IS ?2 DESC, "card_taken_out" IS ?3 DESC,'
            ' "card_taken_out" IS NULL DESC, "moment", "id" LIMIT 1',
            (
                to_column(deployment),
                None if visit is None else to_column(visit),
                to_column(card),
                to_column(after),
                to_column(VisitAction.PLACEMENT),
                to_column(VisitAction.RELOCATION),
            ),
        )
        return None if not rows else dt.datetime.fromisoformat(str(rows[0][0]))

    def get_state(self, deployment: DeploymentId) -> DeploymentState:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_card_import_result 4, get_media_move_result 4, get_backup_result 4
        and get_lost_place_effect 4.
        """
        raise NotImplementedError

    def get_period(self, deployment: DeploymentId) -> Interval[dt.datetime]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_clock_check 5, get_time_correction_result 5 and
        list_files_outside_period 3.
        """
        raise NotImplementedError

    def get_code(self, deployment: DeploymentId) -> str:
        """Give the readable code of a deployment, such as ``ST22 CAM 207 2026-10-19``.

        A code names a deployment without its station's place, which an annotator may not read
        (QA-0), so Annotation's offer names the deployments of each batch by their codes
        (UC-01 main.2, D-1114). A deleted deployment keeps its code, since the sequences that
        came from it still name it.

        Steps that call it: list_files_in_other_deployment 4 and, through Annotation's
        PartitionReads.deployment_code, list_offered_batches 3 and get_offer_counts 3.

        Args:
            deployment: The deployment, which the Field register holds.

        Returns:
            The deployment's code, as the Field register's file holds it.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT "code" FROM "deployment" WHERE "id" = ?', (to_column(deployment),)
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        ((code,),) = rows
        return str(code)

    def get_deployments(self, deployments: set[DeploymentId] | DeploymentScope) -> list[Deployment]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_backup_plan 3 and list_media_not_on_this_computer 2.
        """
        raise NotImplementedError

    def deployments_at(self, stations: set[StationId]) -> set[DeploymentId]:
        """List the deployments that stood at any of the stations, deleted ones left out.

        A partition of stations covers every sequence of their deployments (UC-06 main.2, D-535).
        The class diagrams lack the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it: the partition's commands and queries, through Annotation's
        PartitionReads.sequences_of.

        Args:
            stations: The stations of the level.

        Returns:
            The deployments; none for a station that the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "deployment" WHERE "deleted_at" IS NULL'
            ' AND "station" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(stations),),
        )
        return {DeploymentId(UUID(str(deployment))) for (deployment,) in rows}

    def live_among(self, deployments: set[DeploymentId]) -> set[DeploymentId]:
        """Keep the deployments that the file holds and no coordinator deleted.

        A deleted deployment's media stop counting while the deletion stands (D-390), so no level
        of a partition covers its sequences. The class diagrams lack the method; the task that
        serves the partition's reads added it (D-1114).

        Steps that call it: the partition's commands and queries, through Annotation's
        PartitionReads.sequences_of.

        Args:
            deployments: The deployments of a level of deployments.

        Returns:
            The live ones among them; none for a deployment that the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "deployment" WHERE "deleted_at" IS NULL'
            ' AND "id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(deployments),),
        )
        return {DeploymentId(UUID(str(deployment))) for (deployment,) in rows}

    def live_deployments(self) -> list[dtos.DeploymentOption]:
        """List every deployment that nobody deleted, with its station's code and its surveys.

        An ML practitioner sees a deployment only by its code (D-675), so the row names no place
        and no field team. A deleted survey stays out of the row, since no list offers it. The
        class diagrams lack the method; the task that lists what an inference run may cover added
        it (D-1114).

        Steps that call it: get_inference_options 4.

        Returns:
            The deployments, in no set order.
        """
        rows = self._owner_file.rows(
            'SELECT d."id", d."code", st."code", s."id" FROM "deployment" d'
            ' JOIN "station" st ON st."id" = d."station"'
            ' LEFT JOIN "survey_deployments" sd ON sd."deployment" = d."id"'
            ' LEFT JOIN "survey" s ON s."id" = sd."survey" AND s."deleted_at" IS NULL'
            ' WHERE d."deleted_at" IS NULL'
        )
        codes: dict[str, tuple[str, str]] = {}
        surveys: dict[str, set[SurveyId]] = {}
        for deployment, code, station, survey in rows:
            codes[str(deployment)] = (str(code), str(station))
            grouping = surveys.setdefault(str(deployment), set())
            # A coordinator may leave a deployment out of every survey (D-611, D-785).
            if survey is not None:
                grouping.add(SurveyId(UUID(str(survey))))
        return [
            dtos.DeploymentOption(
                deployment=DeploymentId(UUID(deployment)),
                code=code,
                station=station,
                surveys=frozenset(surveys[deployment]),
            )
            for deployment, (code, station) in codes.items()
        ]

    def deployments_of_camera(self, camera: CameraId) -> set[DeploymentId]:
        """List the deployments of a camera that no coordinator deleted.

        Media's view of a camera's last card reads the cards of these deployments, since Media's
        file keeps no camera (UC-12 V6.1). A deleted deployment's media stop counting while the
        deletion stands (UC-13 E3, D-390), so its cards propose no name. The class diagrams lack
        the method; task M-NAMES added it (D-1114).

        Steps that call it: get_make_model_proposal 3 and get_make_model_mismatch 3, through
        MediaView.camera_names_of_last_card.

        Args:
            camera: The camera.

        Returns:
            The deployments; none for a camera that the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "deployment" WHERE "deleted_at" IS NULL AND "camera" = ?',
            (to_column(camera),),
        )
        return {DeploymentId(UUID(str(deployment))) for (deployment,) in rows}

    def readings_of(self, deployments: set[DeploymentId]) -> dict[DeploymentId, DeploymentReading]:
        """Read the surveys, the station, the camera and the place's offset of each deployment.

        A partition groups sequences by station and names each batch by the survey that counts
        its sequences (UC-06 main.2, A109, D-348). Several surveys may group one deployment, each
        counting the days of its own period (D-609), so the reading lists them all with their
        periods, in one order on every computer. A coordinator may also leave a deployment out of
        every survey (D-611, D-785), and its reading then lists none. The class diagrams lack the
        method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it: get_partition_proposal and the other partition queries, through
        Annotation's PartitionReads.facts_of.

        Args:
            deployments: The deployments, each of which the file holds.

        Returns:
            The reading of every deployment.

        Raises:
            UnknownIdentifierError: When the file lacks a deployment, because the caller broke
                the precondition that each exists.
        """
        rows = self._owner_file.rows(
            'SELECT d."id", d."station", st."code", d."camera", d."utc_offset",'
            ' s."id", s."period", s."deleted_at" IS NOT NULL FROM "deployment" d'
            ' JOIN "station" st ON st."id" = d."station"'
            ' LEFT JOIN "survey_deployments" sd ON sd."deployment" = d."id"'
            ' LEFT JOIN "survey" s ON s."id" = sd."survey"'
            ' WHERE d."id" IN (SELECT "value" FROM json_each(?))'
            ' ORDER BY d."id", s."deleted_at" IS NOT NULL,'
            ' json_extract(s."period", \'$.start\'), s."id"',
            (identifier_list(deployments),),
        )
        readings = _deployment_readings(rows)
        missing = deployments - readings.keys()
        if missing:
            message = f"no deployment has the identifier {min(map(str, missing))}"
            raise UnknownIdentifierError(message)
        return readings

    def place_of(self, deployment: DeploymentId) -> dtos.DeploymentView:
        """Read a deployment with its station, camera, locality, habitat, height and coordinates.

        The height is the station's altitude to the nearest 100 m, a half rounding up. Only a
        coordinator reads the exact place (UC-52 step 4, D-354, D-874). A station with no altitude
        has no height, and one with no position has no coordinates: the view leaves each empty
        and keeps the rest, since a card can reach the computer before its visit's entry does
        (UC-21 E2, UC-52 E3). The class diagrams name no method for the place, so this view adds
        one (D-1114).

        Steps that call it: get_sequence_view 2, through Annotation's ConsultReads.place_of.

        Args:
            deployment: A deployment that the file holds.

        Returns:
            Its place.

        Raises:
            UnknownIdentifierError: When the file lacks the deployment.
        """
        rows = self._owner_file.rows(
            'SELECT d."station", d."camera", st."position", st."altitude_metres", l."name",'
            ' h."name" FROM "deployment" d JOIN "station" st ON st."id" = d."station"'
            ' LEFT JOIN "locality" l ON l."id" = st."locality"'
            ' LEFT JOIN "habitat" h ON h."id" = st."habitat" WHERE d."id" = ?',
            (str(deployment),),
        )
        if not rows:
            message = f"no deployment has the identifier {deployment}"
            raise UnknownIdentifierError(message)
        ((station, camera, position, altitude, locality, habitat),) = rows
        return dtos.DeploymentView(
            deployment=deployment,
            station=StationId(UUID(str(station))),
            camera=CameraId(UUID(str(camera))),
            locality_name="" if locality is None else str(locality),
            habitat_name="" if habitat is None else str(habitat),
            height=None if altitude is None else _height_to_a_hundred_metres(float(str(altitude))),
            coordinates=None
            if position is None
            else dtos.Position.model_validate_json(str(position)),
        )

    def height_band_of(self, deployment: DeploymentId) -> dtos.HeightBand | None:
        """Read the 500 m height band of the station where a deployment stood (UC-02 main.2).

        The annotation screen shows every member the band and never the exact altitude, which
        only coordinators read (D-874). A station without an altitude has no band, and the screen
        then shows the station code, date and time alone. The class diagrams lack the method;
        task Q-A3 added it on 27 November 2026 (D-1114).

        Steps that call it: get_next_sequence 2, through Annotation's PartitionReads.

        Args:
            deployment: A deployment that the file holds.

        Returns:
            The band, or None while the station has no altitude.

        Raises:
            UnknownIdentifierError: When the file lacks the deployment, because the caller broke
                the precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT st."altitude_metres" FROM "deployment" d'
            ' JOIN "station" st ON st."id" = d."station" WHERE d."id" = ?',
            (str(deployment),),
        )
        if not rows:
            message = f"no deployment has the identifier {deployment}"
            raise UnknownIdentifierError(message)
        ((altitude,),) = rows
        return height_band_of_altitude(None if altitude is None else float(str(altitude)))

    def night_place_of(self, deployment: DeploymentId) -> NightPlace | None:
        """Read where a deployment's station stood for the sun: position and height (D-874).

        Media measures with it whether each medium was taken at night. The class diagrams lack the
        method; task M-NIGHT added it on 31 December 2026 (D-1114).

        Steps that call it: import_card 15, correct_clock 8 and move_media 8.

        Args:
            deployment: A deployment that the file holds, or one that has not arrived yet.

        Returns:
            The place, or None while the station has no position or the deployment is unknown,
            so that the medium counts as neither day nor night.
        """
        rows = self._owner_file.rows(
            'SELECT st."generalised_position", st."altitude_metres" FROM "deployment" d'
            ' JOIN "station" st ON st."id" = d."station" WHERE d."id" = ?',
            (str(deployment),),
        )
        if not rows or rows[0][0] is None:
            return None
        ((position, altitude),) = rows
        return NightPlace(
            position=dtos.Position.model_validate_json(str(position)),
            band=height_band_of_altitude(None if altitude is None else float(str(altitude))),
        )

    def sampling_designs_of(self, scope: ExportScope) -> dict[SamplingDesign, frozenset[SurveyId]]:
        """Group the surveys that an export's scope reaches by their sampling design (D-766).

        Camtrap DP holds one sampling design in each package, so the surveys of one design go into
        one package. The scope reaches the surveys that it chose and every survey that holds one of
        the deployments that it chose by itself, since such a deployment goes into the package of
        each design that holds it (UC-11 main.1, D-761). A deleted survey stays out, and so does a
        survey with no design, which the export's check of the metadata names (UC-11 E4).

        Steps that call it: export_package 2.

        Args:
            scope: The surveys and the deployments that the coordinator chose.

        Returns:
            The surveys of each design that the scope reaches, in the order of the designs' names.
        """
        # A survey is reached by its own identifier or by a deployment that it holds, and the
        # lists travel as parameters of one fixed statement (identifier_list).
        rows = self._owner_file.rows(
            'SELECT DISTINCT "id", "sampling_design" FROM "survey"'
            ' WHERE "deleted_at" IS NULL AND "sampling_design" IS NOT NULL'
            ' AND ("id" IN (SELECT "value" FROM json_each(?))'
            ' OR "id" IN (SELECT "survey" FROM "survey_deployments"'
            ' WHERE "deployment" IN (SELECT "value" FROM json_each(?))))',
            (identifier_list(scope.surveys), identifier_list(scope.deployments)),
        )
        designs: dict[SamplingDesign, set[SurveyId]] = {}
        for survey, design in rows:
            designs.setdefault(SamplingDesign(str(design)), set()).add(SurveyId(UUID(str(survey))))
        return {design: frozenset(designs[design]) for design in sorted(designs)}

    def missing_in(self, scope: ExportScope) -> tuple[frozenset[SurveyId], frozenset[DeploymentId]]:
        """Name the surveys and the deployments of an export's scope that the file does not hold.

        A deleted survey or deployment still has its row, so it counts as held: it reaches nothing,
        and the caller's precondition is that the coordinator picked what the screen lists.

        Steps that call it: get_export_preview, list_export_problems and get_analysis_input_files,
        which refuse a scope that names what does not exist (UC-11 main.1).

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The surveys, then the deployments, that the file lacks; both empty when it holds all.
        """
        surveys = {
            str(row[0])
            for row in self._owner_file.rows(
                'SELECT "id" FROM "survey" WHERE "id" IN (SELECT "value" FROM json_each(?))',
                (identifier_list(scope.surveys),),
            )
        }
        deployments = {
            str(row[0])
            for row in self._owner_file.rows(
                'SELECT "id" FROM "deployment" WHERE "id" IN (SELECT "value" FROM json_each(?))',
                (identifier_list(scope.deployments),),
            )
        }
        return (
            frozenset(survey for survey in scope.surveys if str(survey) not in surveys),
            frozenset(item for item in scope.deployments if str(item) not in deployments),
        )

    def offsets_in_scope(self, scope: ExportScope) -> dict[DeploymentId, dt.timedelta]:
        """Give the deployments that an export's scope reaches, each with the offset of its clock.

        The scope reaches a deployment that the coordinator chose by itself and each deployment of
        a survey that the coordinator chose. A deployment that a coordinator deleted stays out, and
        so does a deployment of a deleted survey (D-390). The offset lets the caller cut the
        scope's period at the deployment's own midnights (D-764).

        Steps that call it: count_media_showing_people 2 and list_media_not_on_this_computer 2,
        through Annotation's MediaReads and Media's CardVisits.

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The offset from UTC of each deployment's clock, by deployment.
        """
        # The two lists travel as parameters of one fixed statement (identifier_list).
        rows = self._owner_file.rows(
            'SELECT d."id", d."utc_offset" FROM "deployment" d WHERE d."deleted_at" IS NULL'
            ' AND (d."id" IN (SELECT "value" FROM json_each(?))'
            ' OR d."id" IN (SELECT sd."deployment" FROM "survey_deployments" sd'
            ' JOIN "survey" s ON s."id" = sd."survey"'
            ' WHERE s."deleted_at" IS NULL AND sd."survey" IN (SELECT "value" FROM json_each(?))))',
            (identifier_list(scope.deployments), identifier_list(scope.surveys)),
        )
        return {
            DeploymentId(UUID(str(deployment))): dt.timedelta(microseconds=int(str(offset)))
            for deployment, offset in rows
        }

    def in_scope(self, scope: ExportRequest | AnalysisFilters) -> list[Deployment]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_export_preview 2, get_analysis_input_files 2, get_analysis 2,
        get_map_by_metric 2, get_activity_pattern 3, get_species_inventory 3,
        list_height_band_metrics 2, get_human_disturbance 3 and 2 more.
        """
        raise NotImplementedError

    def deployments_of_survey(self, rate_request: RateRequest) -> list[Deployment]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_detection_rate_report 3 and list_detection_rate_reports 3.
        """
        raise NotImplementedError


class EpicollectEntryView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read EpicollectEntryView: Synchronisation and membership. Each method
    reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def any_connection(self) -> bool:
        """Tell whether a coordinator ever connected a project of Epicollect5.

        The coordinators' home then stops asking for the connection (UC-46 main.4, D-813). The
        class diagrams lack the method (D-1114).

        Returns:
            True once one connection has a row, whatever its state, since a coordinator who
            disconnects a project prepared the organisation all the same.
        """
        return bool(self._owner_file.rows('SELECT 1 FROM "epicollect_connection" LIMIT 1'))

    def imported_by(self, person: PersonId) -> int:
        """Count the entries of Epicollect5 that a person imported (UC-36 main-retrieve.2, A193).

        Steps that call it: get_person 3.3.

        Args:
            person: The person.

        Returns:
            The entries whose row names her, those that later left Epicollect5 among them, since
            she imported them all the same.
        """
        ((count,),) = self._owner_file.rows(
            "SELECT COUNT(*) FROM epicollect_entry WHERE imported_by = ?", (to_column(person),)
        )
        return int(str(count))


FIELDS_ASKED: Final = (
    "batch_membership m"
    " JOIN annotation_batch a ON a.id = m.batch AND a.arrived = 1"
    " JOIN batch b ON b.id = m.batch"
    f" AND b.state IN ('{BatchState.OPEN.value}', '{BatchState.COMPLETE.value}')"
    " JOIN annotation_batch_asked_fields q ON q.annotation_batch = m.batch"
    f" AND m.arrived = 1 AND (m.held = 1 OR m.freed_because = '{MembershipEnd.COMPLETE.value}')"
)
"""The joined tables that give each field ``q`` that a batch asks of a sequence ``m`` now.

A batch asks its fields of the sequences that it holds and of those that it freed as complete, and
it stops asking once it is cancelled or deleted. A stay or a batch that waits asks nothing yet,
since it is on its author's computer alone (D-370), as ``pacha.annotation.batch_recount`` judges it.
Annotation's draw of the random check joins the same tables, so both agree on what is asked.
"""

# What a sequence's state follows from, one row for each state of a field and one, without a state,
# for each field that a batch asks. One statement reads both, so they show the same moment.
_STATES_AND_ASKED_FIELDS: Final = (
    "SELECT f.sequence, f.field, f.state, f.final_blank"  # noqa: S608  # nosec B608  # Joins a constant only.
    " FROM field_of_a_sequence f"
    f" WHERE f.sequence IN (SELECT value FROM json_each(?)) AND {FIELD_IN_FORCE}"
    " UNION ALL"
    f" SELECT m.sequence, q.observation_field, NULL, NULL FROM {FIELDS_ASKED}"
    " WHERE m.sequence IN (SELECT value FROM json_each(?))"
)


class FieldOfASequenceView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read FieldOfASequenceView: Field register; Media. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def state_counts(
        self, sequences: collections.abc.Collection[SequenceId]
    ) -> list[SequenceStateCount]:
        """Count some sequences by annotation state (UC-13 Retrieve, step 1).

        The class diagram gives the method to SequenceView and passes the deployment.
        SequenceView reads Media's file, and Annotation's file keeps the states, so the method
        lies here. The Field register's adapter finds the deployment's sequences (D-1057, D-1114).

        Steps that call it: get_deployment 4.2, get_restore_outcome 4.2 and get_active_deployment
        4.2.

        Args:
            sequences: The sequences of the deployment, each once.

        Returns:
            One count for each state that a sequence has, in the order Unannotated, Open and
            Complete. The counts add up to the number of sequences, since a sequence that
            Annotation's file lacks is Unannotated.
        """
        listed = identifier_list(sequences)
        rows = self._owner_file.rows(_STATES_AND_ASKED_FIELDS, (listed, listed))
        states: dict[str, dict[ObservationFieldId, list[RowState]]] = {}
        asked: dict[str, set[ObservationFieldId]] = {}
        for sequence, named, state, blank in rows:
            field = ObservationFieldId(UUID(str(named)))
            if state is None:
                asked.setdefault(str(sequence), set()).add(field)
            else:
                rows_of_field = states.setdefault(str(sequence), {}).setdefault(field, [])
                rows_of_field.append(RowState(FieldState(str(state)), final_blank=bool(blank)))
        counts = Counter(
            sequence_state(asked.get(sequence, set()), states.get(sequence, {}))
            for sequence in map(str, sequences)
        )
        return [
            SequenceStateCount(state=state, count=counts[state])
            for state in SequenceState
            if counts[state]
        ]

    def get_sequence(self, field: FieldOfASequenceId) -> SequenceId:
        """Give the sequence that a field of a sequence belongs to.

        Steps that call it: count_fields_waiting_for_media 3 and list_field_missing_media 2.

        Args:
            field: The field.

        Returns:
            Its sequence.

        Raises:
            UnknownIdentifierError: When Annotation's file holds no such field.
        """
        rows = self._owner_file.rows(
            'SELECT "sequence" FROM "field_of_a_sequence" WHERE "id" = ?', (to_column(field),)
        )
        if not rows:
            message = f"no field of a sequence has the identifier {field}"
            raise UnknownIdentifierError(message)
        return SequenceId(UUID(str(rows[0][0])))


class FieldValueView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read FieldValueView: Models and datasets. Each method reads the owner's
    SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def retired_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that the organisation retired from their field (UC-43).

        Models and datasets reads it to warn that a model still proposes a retired value (UC-26 E3).

        Steps that call it: list_retired_values_proposed 3.

        Args:
            values: The values to look up.

        Returns:
            The retired ones among them.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "field_value" WHERE "retired" = 1'
            ' AND "id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(values),),
        )
        return {FieldValueId(UUID(str(row[0]))) for row in rows}

    def closest_to(self, category: FieldValueId, job: ObservationFieldId) -> FieldValueId:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_proposed_category_mappings 3 and list_unmatched_categories 3.
        """
        raise NotImplementedError

    def sensitive_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that name a species which the rule in force marks as sensitive (D-949).

        A value that is no species of the list is left out. Models and datasets reads it to flag a
        guess that names a sensitive species.

        Args:
            values: The values to look up.

        Returns:
            The sensitive species among them.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "species" WHERE "sensitive" = 1'
            ' AND "id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(values),),
        )
        return {FieldValueId(UUID(str(row[0]))) for row in rows}

    def animal_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that stand for an animal, by their Camtrap DP term «animal».

        Models and datasets reads it to learn which of a detector's categories hold animals, so
        that a species model reads only those boxes (UC-33 V1).

        Args:
            values: The values to look up.

        Returns:
            The values among them whose term is «animal».
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "field_value" WHERE "camtrap_term" = \'animal\''
            ' AND "id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(values),),
        )
        return {FieldValueId(UUID(str(row[0]))) for row in rows}


# The rows that count of each field whose state some exchanges changed together, one per track for a
# field per animal. A field that left a state and returned to it over them changed nothing that the
# person sees. The names of the Final values come in the order of the values' identifiers, as
# Annotation's own reads give them.
_CHANGED_BY: Final = (
    "WITH noted AS (SELECT DISTINCT sequence, field,"  # noqa: S608  # nosec B608  # Joins a constant only.
    " FIRST_VALUE(state_before) OVER in_order AS state_before,"
    " LAST_VALUE(state_after) OVER in_order AS state_after"
    " FROM field_state_change WHERE exchange IN (SELECT value FROM json_each(?))"
    " WINDOW in_order AS (PARTITION BY sequence, field ORDER BY started_at"
    "  ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING))"
    " SELECT f.sequence, f.field, o.readers, f.state,"
    " f.answers_still_needed, f.final_kind, f.final_number,"
    " (SELECT json_group_array(json_extract(v.name, '$.original') ORDER BY v.id)"
    "  FROM field_of_a_sequence_final_values l JOIN field_value v ON v.id = l.field_value"
    "  WHERE l.field_of_a_sequence = f.id)"
    " FROM noted c"
    " JOIN field_of_a_sequence f ON f.sequence = c.sequence AND f.field = c.field"
    " JOIN observation_field o ON o.id = f.field"
    f" WHERE c.state_before <> c.state_after AND {FIELD_IN_A_REPORT}"
    " ORDER BY f.sequence, f.field, f.rowid"
)


class _ChangedRow(FrozenModel):
    """One row of a field that an exchange changed, one per track for a field per animal.

    Attributes:
        readers: Who may read the field (D-955).
        state: The row's state now.
        still_needed: The answers that it still needs.
        final_value: The words of its Final value, or None when it has none to show.
    """

    readers: FieldReaders
    state: FieldState
    still_needed: int
    final_value: str | None

    @classmethod
    def read(cls, row: tuple[ColumnValue, ...]) -> Self:
        """Read a row of ``_CHANGED_BY``."""
        _, _, readers, state, needed, kind, number, values = row
        return cls(
            readers=FieldReaders(str(readers)),
            state=FieldState(str(state)),
            still_needed=int(str(needed)),
            final_value=final_value_name(
                None if kind is None else FinalKind(str(kind)),
                None if number is None else float(str(number)),
                json.loads(str(values)),
            ),
        )


def _state_change(
    sequence: SequenceId,
    field: ObservationFieldId,
    rows: collections.abc.Sequence[_ChangedRow],
    *,
    hides_the_value: bool,
) -> FieldStateChange:
    """Give one line of an exchange's report from the rows of a changed field."""
    state = field_state([row.state for row in rows])
    if state is not FieldState.FINAL:
        needed = max(row.still_needed for row in rows)
        need = FieldNeed(field=field, state=state, answers_still_needed=needed)
        return FieldStateChange(
            sequence=sequence,
            observation_field=field,
            state=state,
            final_value=None,
            still_needed=need,
        )
    # Two animals of one sequence may reach the same value, which the line shows once.
    named = dict.fromkeys(row.final_value for row in rows if row.final_value is not None)
    return FieldStateChange(
        sequence=sequence,
        observation_field=field,
        state=state,
        final_value=None if hides_the_value or not named else ", ".join(named),
        still_needed=None,
    )


class FieldView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read FieldView: Models and datasets; Publication and analysis;
    Synchronisation and membership; Desktop shell. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def changed_by(
        self,
        exchanges: collections.abc.Collection[ExchangeLog],
        reader: PersonId,
        roles: AbstractSet[Role],
    ) -> list[FieldStateChange]:
        """List the fields whose state differs before and after some exchanges of this computer.

        The exchanges follow one another, and the list compares the state before the first one with
        the state after the last. Annotation notes the states of each exchange when it judges the
        fields (pacha.annotation.exchange_notes). A field answered per animal has one row for each
        track, and it comes once, with the state over the rows that count (D-269). Once removals
        have ended every animal of a field, nobody answers it any more, and it stays out. The list
        follows the reading rules of Annotation's own reads, so it needs the reader and her roles,
        which the class diagrams lack (D-1114):

        - A field restricted from her roles stays out, since even its mention would tell her that
          it changed (D-955).
        - A field on a sequence that she still has to answer or to review shows its state and no
          Final value, so that her own work stays independent (UC-16 main.2, D-1018).

        Steps that call it: get_exchange_report 3.

        Args:
            exchanges: The exchanges that the report covers.
            reader: The person who reads the report.
            roles: The roles that she holds now.

        Returns:
            Each changed field with its state now, in the order of the sequences and the fields. A
            Final field shows its value, and any other field shows what it still needs.
        """
        named = identifier_list(exchange.identifier for exchange in exchanges)
        rows = self._owner_file.rows(_CHANGED_BY, (named,))
        left = {
            sequence
            for statement in (sequences_left_to(reader, roles), sequences_left_to_review(reader))
            for (sequence,) in self._owner_file.rows(*statement)
        }
        changes = []
        for (sequence, field), tracks in groupby(rows, key=itemgetter(0, 1)):
            found = [_ChangedRow.read(row) for row in tracks]
            if may_answer(found[0].readers, roles):
                changes.append(
                    _state_change(
                        SequenceId(UUID(str(sequence))),
                        ObservationFieldId(UUID(str(field))),
                        found,
                        hides_the_value=sequence in left,
                    )
                )
        return changes

    def any_species(self) -> bool:
        """Tell whether the organisation gave a species, in a table or one by one.

        The coordinators' home then stops asking for the species table (UC-46 main.4, D-813). A
        founding creates the field «Especie» without a value. The class diagrams lack the method
        (D-1114).

        Returns:
            True once Annotation's file holds one species.
        """
        return bool(self._owner_file.rows('SELECT 1 FROM "species" LIMIT 1'))

    def reopened_by(self, record: RecordId) -> tuple[ReopenedField, ...]:
        """List the fields that a record took out of Final, with the authors to tell (D-943).

        Annotation notes them when it judges the fields, so an answer that arrived since then
        changes no answer. The class diagrams lack the method; the change that tells the Desktop
        shell whom each notice concerns added it (D-1114).

        Args:
            record: The record, such as a late answer or a discard.

        Returns:
            Each field, in the order of their identifiers; empty when the record reopened none.
        """
        rows = self._owner_file.rows(
            "SELECT field_of_a_sequence, authors FROM reopened_field WHERE record = ?"
            " ORDER BY field_of_a_sequence",
            (to_column(record),),
        )
        return tuple(
            ReopenedField(
                FieldOfASequenceId(UUID(str(field))),
                frozenset(PersonId(UUID(author)) for author in json.loads(str(authors))),
            )
            for field, authors in rows
        )

    def species_field(self) -> ObservationFieldId:
        """Reads data that another module offers through this read-only view.

        Steps that call it: set_comparison_model 2 and get_comparison_setting 2.
        """
        raise NotImplementedError

    def model_fields(self) -> frozenset[ObservationFieldId]:
        """Give the fields whose model runs after the detector (UC-33 main.2, D-980).

        The species field's model always runs, and the model of another field runs only while a
        coordinator has turned it on. A retired field asks no value, so it gets no model. The
        class diagrams lack the method (D-1114).

        Returns:
            The species field and every turned-on field that is not retired.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "observation_field" WHERE "retired" = 0'
            ' AND ("kind" = ? OR "model_on" = 1)',
            (FieldKind.SPECIES.value,),
        )
        return frozenset(ObservationFieldId(UUID(str(row[0]))) for row in rows)

    def names_of(self, version: DatasetVersionId) -> list[str]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_version_listing 3.5 and
        list_dataset_versions_no_longer_in_use 3.5.
        """
        raise NotImplementedError

    def observation_tags(self, request: ExportRequest) -> frozenset[ObservationFieldId]:
        """Name the fields that an export writes as tags, since Camtrap DP has no column for them.

        A field is a candidate when it has no standard column, every member may read it and
        someone has begun to answer it. A field that a coordinator restricted stays out of every
        package (UC-11 main.2, D-360). The view reads Annotation's file alone, and the sequences
        of the request's scope lie in Media's file, so the export keeps from this list the fields
        that its observations carry (A229).

        Steps that call it: export_package 7.

        Args:
            request: The export's request. Annotation's file does not know which of its sequences
                lie in the request's scope, so the view reads none of the request.

        Returns:
            The fields, each once.
        """
        del request  # Only Media's file holds the scope's sequences; the export narrows the list.
        rows = self._owner_file.rows(
            'SELECT DISTINCT o."id" FROM "observation_field" o'
            ' JOIN "field_of_a_sequence" f ON f."field" = o."id"'
            ' WHERE o."has_standard_column" = 0 AND o."readers" = ? AND f."state" <> ?',
            (to_column(FieldReaders.EVERY_MEMBER), to_column(FieldState.UNANNOTATED)),
        )
        return frozenset(ObservationFieldId(UUID(str(field))) for (field,) in rows)

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Name who may read a field's answers, as this computer holds the field now.

        Synchronisation and membership files each new answer by these readers (UC-43 V5.2,
        D-955). The row follows another computer's mark once that mark arrived, and the author's
        own mark from the moment she saved it (D-577).

        Args:
            field: The field that an answer names.

        Returns:
            The field's readers, or None for a field that this computer does not hold.
        """
        rows = self._owner_file.rows(
            'SELECT "readers" FROM "observation_field" WHERE "id" = ?', (to_column(field),)
        )
        return FieldReaders(str(rows[0][0])) if rows else None

    def names_and_readers_of(
        self, fields: collections.abc.Set[ObservationFieldId]
    ) -> list[FieldNameReading]:
        """Name the fields that models serve, with who may read each.

        A field that a coordinator retired keeps its name, since a model may still serve it. The
        class diagrams lack the method; the task that lists the jobs of the models added it
        (D-1114).

        Steps that call it: get_inference_options 8.

        Args:
            fields: The fields.

        Returns:
            One reading for each field that this computer holds, in no set order.
        """
        rows = self._owner_file.rows(
            'SELECT "id", json_extract("name", \'$.original\'), "readers" FROM "observation_field"'
            ' WHERE "id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(fields),),
        )
        return [
            FieldNameReading(
                field=ObservationFieldId(UUID(str(field))),
                name=str(name),
                readers=FieldReaders(str(readers)),
            )
            for field, name, readers in rows
        ]

    def field_of(self, answer: ObservationId) -> ObservationFieldId | None:
        """Name the observation field that an answer answers.

        A behaviour span names its answer and no field, so Synchronisation and membership reads
        here whether a field's restriction covers the span (UC-02 V13.1, D-360).

        Args:
            answer: The answer, by its identifier.

        Returns:
            The field, or None for an answer that this computer does not hold.
        """
        rows = self._owner_file.rows(
            'SELECT f."field" FROM "observation" o'
            ' JOIN "field_of_a_sequence" f ON f."id" = o."field_of_a_sequence" WHERE o."id" = ?',
            (to_column(answer),),
        )
        return ObservationFieldId(UUID(str(rows[0][0]))) if rows else None

    def version_counts(self, version: RecordId) -> bool:
        """Tell whether a field's version arrived on this computer and counts.

        Synchronisation and membership names the computer that makes the third folder from the
        first counted version that admits experts and specialists (D-955). Annotation judges a
        version once, at its arrival: it forgets a change of readers whose author was no
        coordinator then (QA-5), and marks a version that a rival overtook as not counted
        (UC-43 E10, D-370). A version that only waits shows to its author alone (D-577).

        A version may arrive before the version that it replaces, and it keeps its mark when that
        earlier version then loses. Annotation leaves both out of the field, so the view follows
        the versions back to the one that replaces none: the field's creation, or the first change
        of a field that PACHA gave (D-580).

        Args:
            version: The record of the field's version.

        Returns:
            True when the version and every version before it arrived and count; False when one of
            them waits, lost, was forgotten or never reached this computer.
        """
        # UNION drops a row that the walk already gave, so a forged version that replaces itself
        # cannot keep the walk going.
        rows = self._owner_file.rows(
            'WITH RECURSIVE "counted" ("supersedes") AS ('
            'SELECT "supersedes" FROM "field_version"'
            ' WHERE "id" = ? AND "arrived_stamp" IS NOT NULL AND "counts" = 1'
            ' UNION SELECT before."supersedes" FROM "counted"'
            ' JOIN "field_version" before ON before."id" = "counted"."supersedes"'
            ' WHERE before."arrived_stamp" IS NOT NULL AND before."counts" = 1)'
            ' SELECT 1 FROM "counted" WHERE "supersedes" IS NULL',
            (to_column(version),),
        )
        return bool(rows)

    def has_reached(self, arrival: ArrivalKey, history: ArrivedRecords) -> bool:
        """Tell whether Annotation handled every record that arrived up to a place in the history.

        A handler that fails, as on a full disk, leaves Annotation behind until its next catch-up
        from its checkpoint (D-1091). ``version_counts`` answers False meanwhile for a version
        that may count, so Synchronisation and membership asks here before it trusts that answer.

        A record may also land before the checkpoint, which then stays past the record until
        Annotation replays. The count beside the checkpoint tells of such a record, as it does to
        the bus (C52 of D-1079).

        Args:
            arrival: The arrival key of the last record that the caller asks about.
            history: The records that arrived on this computer.

        Returns:
            True when the checkpoint lies at the arrival or past it and no record landed before
            the checkpoint since Annotation saved it.
        """
        rows = self._owner_file.rows(
            'SELECT "stamp", "record", "arrived" FROM "subscriber_checkpoint"'
            ' WHERE "subscriber" = ?',
            (Module.ANNOTATION.value,),
        )
        if not rows:
            return False
        stamp, record, arrived = rows[0]
        checkpoint = ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(UUID(str(record))))
        return arrival <= checkpoint and history.count_through(checkpoint) == arrived

    def counted_by_decision(self, field: ObservationFieldId) -> dict[RecordId, dt.datetime]:
        """Give the answers to a field that a coordinator's decision counted (CE-7).

        Synchronisation and membership states the instant in the copy that carries such an answer
        into another folder, whose readers may not hold the decision (UC-10 V7, D-694).

        Args:
            field: The observation field.

        Returns:
            Each answer with the instant from which its last such decision counts it, whether or
            not a later act took the count away again.
        """
        rows = self._owner_file.rows(
            'SELECT a."id", a."counted_later_at" FROM "answer" a'
            ' JOIN "observation" o ON o."id" = a."id"'
            ' JOIN "field_of_a_sequence" f ON f."id" = o."field_of_a_sequence"'
            ' WHERE f."field" = ? AND a."counted_later_at" IS NOT NULL',
            (to_column(field),),
        )
        return {
            RecordId(UUID(str(answer))): dt.datetime.fromisoformat(str(since))
            for answer, since in rows
        }

    def values_at_level(self, request: ExportRequest) -> list[FieldValue]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_export_preview 3 and get_analysis_input_files 3.
        """
        raise NotImplementedError

    def behaviour_spans_of(
        self, species: SpeciesId, filters: AnalysisFilters
    ) -> list[BehaviourSpan]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_behaviour_and_structure 2.
        """
        raise NotImplementedError

    def restricted_fields(self) -> tuple[ObservationFieldId, ...]:
        """List the fields whose values not every member reads.

        Publication and analysis reads it before a retry of a stopped export (UC-11 E6.2).

        Returns:
            The fields, in the order of their identifiers.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "observation_field" WHERE "readers" <> ? ORDER BY "id"',
            (FieldReaders.EVERY_MEMBER.value,),
        )
        return tuple(ObservationFieldId(UUID(str(field))) for (field,) in rows)


class IndividualView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read IndividualView: Publication and analysis. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def individuals_of(self, species: SpeciesId, filters: AnalysisFilters) -> list[Individual]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_individual_histories 2.
        """
        raise NotImplementedError


# The run after an import is the one that no person started (D-856). Only the computer that
# started it keeps its task, and the later record orders two runs of one card (D-371).
_RUN_AFTER_IMPORT: Final = (
    'SELECT "inference_run"."id", "run_task"."task" FROM "inference_run"'
    ' JOIN "run_task" ON "run_task"."run" = "inference_run"."id"'
    ' WHERE "inference_run"."started_by" IS NULL'
    ' AND EXISTS (SELECT 1 FROM json_each("inference_run"."cards") WHERE "value" = ?)'
    ' ORDER BY "inference_run"."recorded_at" DESC, "inference_run"."record" DESC LIMIT 1'
)
_MODELS_OF_RUN: Final = (
    'SELECT "model"."id", "model"."name", "model"."version", "model"."jobs",'
    ' "model_use"."untested_when_run" FROM "model_use"'
    ' JOIN "model" ON "model"."id" = "model_use"."model"'
    ' WHERE "model_use"."inference_run" = ? ORDER BY "model"."name", "model"."id"'
)
_SEQUENCES_OF_RUN: Final = 'SELECT COUNT(*) FROM "run_sequence" WHERE "inference_run" = ?'
# A run over deployments, a survey or batches names no card, so the sequences that it was sent
# also tie it to a card (UC-33 main step 1). The later record orders two runs, which every
# computer does alike (D-694).
_STATE_OF_LATEST_RUN: Final = (
    'SELECT "state" FROM "inference_run"'
    ' WHERE EXISTS (SELECT 1 FROM json_each("inference_run"."cards") WHERE "value" = ?)'
    ' OR "id" IN (SELECT "run_sequence"."inference_run" FROM json_each(?) AS wanted'
    ' CROSS JOIN "run_sequence" ON "run_sequence"."sequence" = wanted."value")'
    ' ORDER BY "recorded_at" DESC, "record" DESC LIMIT 1'
)


class InferenceRunView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read InferenceRunView: Media. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).
    """

    def classification_of(self, card: CardId) -> ClassificationTask:
        """Give the run of the models in use that PACHA started here after a card's import.

        PACHA runs the models in use over every card right after its import, on the computer
        that imported it (D-833). Only that computer keeps the task that lists the run, so a run
        of another computer gives nothing here. A card imported again gets a new run, and the
        later one counts (UC-14 V1.4).

        Steps that call it: get_card_import_result 5.

        Args:
            card: The card.

        Returns:
            The run's task, its models with the mark «sin probar» that each had at the run's
            start (D-851), and the number of sequences sent to the run.

        Raises:
            LookupError: When PACHA started no run here after the card's import, as in an
                organisation with no current model. The case is real, so it breaks no
                precondition, and the caller shows an empty run (MQ18 of Media's design).
        """
        rows = self._owner_file.rows(_RUN_AFTER_IMPORT, (to_column(card),))
        if not rows:
            message = f"this computer ran no model over the card {card} after its import"
            raise LookupError(message)
        run, task = rows[0][0], rows[0][1]
        models = self._owner_file.rows(_MODELS_OF_RUN, (run,))
        sequences = self._owner_file.rows(_SEQUENCES_OF_RUN, (run,))[0][0]
        return ClassificationTask(
            task=TaskId(UUID(str(task))),
            models=tuple(
                ModelInUse(
                    model=ModelId(UUID(str(model))),
                    # The use case names a model with its version, as in «MegaDetector v6».
                    name=f"{name!s} {version!s}",
                    # A run serves a model's first job by identifier, as the run picks it.
                    job=ObservationFieldId(UUID(min(json.loads(str(jobs))))),
                    untested=bool(untested),
                )
                for model, name, version, jobs, untested in models
            ),
            sequence_count=int(str(sequences)),
        )

    def reading_on_this_computer(
        self, media: set[MediaId], this_computer: ComputerKeyId
    ) -> list[InferenceRun]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_free_space_previews 7.
        """
        raise NotImplementedError

    def stages_of(self, sequence: SequenceId) -> list[PreparationStage]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_preparation_progress 2.
        """
        raise NotImplementedError

    def state_after(self, card: CardId, sequences: AbstractSet[SequenceId]) -> InferenceRunState:
        """Give the state of the latest run of the models over a card.

        A run covers a card when it names the card, or when it was sent one of the card's
        sequences. The latest such run counts, whether PACHA started it after the card's import
        or a person started it later (UC-52 V1.2).

        Steps that call it: list_imports 5.

        Args:
            card: The card.
            sequences: The sequences of the card, which only Media's file holds.

        Returns:
            The state of the latest run that covered the card.

        Raises:
            LookupError: When no run covered the card. The case is real, so Media's list of
                imports shows the card with no run (QR6 in docs/design/media.md).
        """
        wanted = (to_column(card), to_column(set(sequences)))
        rows = self._owner_file.rows(_STATE_OF_LATEST_RUN, wanted)
        if not rows:
            message = f"no run of the models covered the card {card}"
            raise LookupError(message)
        return InferenceRunState(str(rows[0][0]))

    def scope_media(self, scope: InferenceScope) -> set[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_inference_missing_media 2.
        """
        raise NotImplementedError


class MeasurementLogView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read MeasurementLogView: Models and datasets. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def timings_of(self, models: set[ModelId]) -> set[ModelTiming]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_model_comparison 4.
        """
        raise NotImplementedError

    def minutes_per_1000(self, models: set[ModelId], computer: ComputerKeyId) -> set[ModelTiming]:
        """Give the latest timing of each model that one computer measured (IFR-10, D-1059).

        A timing says how fast one computer is, so another computer's rows do not count (UC-26
        E4).

        Steps that call it: get_model_comparison 4 and list_model_timings 2.

        Args:
            models: The models.
            computer: The computer whose timings count.

        Returns:
            One timing for each model that the computer timed.
        """
        if not self._owner_file.exists():
            return set()
        named = to_column(models)
        # The rows come oldest first, so the latest timing of a model overwrites the earlier ones.
        latest = {
            str(model): dt.timedelta(microseconds=int(str(per_1000)))
            for model, per_1000 in self._owner_file.rows(LATEST_TIMINGS, (str(computer), named))
        }
        return {
            ModelTiming(model=ModelId(UUID(model)), minutes_per1000_media=value)
            for model, value in latest.items()
        }


LATEST_TIMINGS: Final = (
    'SELECT "model", "per_1000_media" FROM "measurement_event"'
    ' WHERE "computer" = ? AND "model" IN (SELECT "value" FROM json_each(?))'
    ' AND "per_1000_media" IS NOT NULL ORDER BY "measured_at", "record"'
)
"""The query of ``MeasurementLogView.minutes_per_1000``: a computer's timings, oldest first."""

FINISHED_CARDS: Final = (
    'SELECT k."id" FROM "card" k WHERE k."id" IN (SELECT "value" FROM json_each(?))'
    ' AND NOT EXISTS (SELECT 1 FROM "card_medium" o LEFT JOIN "sequence" s'
    ' ON s."id" = o."sequence" WHERE o."card" = k."id" AND s."id" IS NULL)'
    ' ORDER BY k."label"'
)
"""The first query of ``MediaView.finished_cards``: which of the named cards finished.

The check runs once per named card, over that card's media through the index by card. The
upload names only the cards that changed since it last looked, so a season already up costs no
read of its 390,000 media (QA-6).
"""

CARD_FILES: Final = (
    'SELECT c."id", c."card", c."store_path", m."fingerprint", c."carries_gps",'
    ' c."shared_copy_fingerprint", m."file_state" = ?,'
    ' m."file_state" = ? AND (NOT EXISTS (SELECT 1 FROM "file_state_change" f'
    ' WHERE f."media" = c."id" AND f."file_state" = ? AND f."counts" AND f."act" IS NULL)'
    ' OR EXISTS (SELECT 1 FROM "card_medium" x JOIN "media" y ON y."id" = x."id"'
    ' WHERE x."store_path" = c."store_path" AND x."id" <> c."id" AND y."file_state" <> ?))'
    ' FROM "card_medium" c JOIN "media" m ON m."id" = c."id"'
    ' WHERE c."card" IN (SELECT "value" FROM json_each(?))'
    ' AND m."imported_by" = ? AND m."file_state" IN (?, ?)'
    ' ORDER BY c."store_path"'
)
"""The second query of ``MediaView.finished_cards``: a person's media of some cards for the store.

A retained file goes up to the coordinators' folder alone. It is held back while its mark waits
for the arrival check, since a refused act changes nothing (D-190). It is held back too while
another medium in use has its path, whose file it would replace (SC22 in docs/design/media.md).
"""


def _card_file(row: tuple[ColumnValue, ...]) -> MediumFile:
    """Give one row of CARD_FILES as the upload reads it."""
    medium, card, path, fingerprint, gps, shared, coordinators_only, held_back = row
    return MediumFile(
        medium=MediaId(UUID(str(medium))),
        card=CardId(UUID(str(card))),
        store_path=str(path),
        fingerprint=Fingerprint(str(fingerprint)),
        carries_gps=bool(gps),
        shared_copy_fingerprint=None if shared is None else Fingerprint(str(shared)),
        coordinators_only=bool(coordinators_only),
        held_back=bool(held_back),
    )


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class MediaView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read MediaView: Annotation; Field register; Models and datasets;
    Publication and analysis; Synchronisation and membership. Each method reads the owner's SQLite
    file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def __init__(
        self,
        owner_file: OwnerFile,
        batches: BatchView,
        deployments: DeploymentView,
        *,
        local_store: Path,
    ) -> None:
        """Keep Media's file, the views of batches and deployments, and the local store's folder.

        Args:
            owner_file: Media's file, which holds each medium with its size and its sequence.
            batches: Annotation's view of its batches, which tells the sequences each batch
                holds, since only Annotation's file keeps them (D-1057).
            deployments: The Field register's view of its deployments, which tells the
                deployments of each camera and the visit that took a card out, since only the
                register's file keeps them (D-1057).
            local_store: The folder of Media's local store on this computer, which holds the
                file of each medium at the path that its import recorded (TC-11).
        """
        super().__init__(owner_file)
        self._batches = batches
        self._deployments = deployments
        self._local_store = local_store

    def get_scope_sequences(self, scope: AgreementScope) -> list[SequenceId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: open_field_disagreements 2 and get_partition_proposal 3.
        """
        raise NotImplementedError

    def media_of_sequences(
        self, sequences: collections.abc.Sequence[SequenceId]
    ) -> list[SequenceMediumReading]:
        """List the media of sequences with one read, whatever their number.

        The class diagrams give no read of several sequences with each medium's size and state, so
        the task that plans the inference runs added it (D-1114).

        Steps that call it: get_inference_plan 3 and get_room_for_run 3.

        Args:
            sequences: The sequences.

        Returns:
            Their media, in no set order, the erased ones and those in «Papelera» included.
        """
        rows = self._owner_file.rows(
            "SELECT c.id, c.sequence, m.size_bytes, m.file_state FROM card_medium AS c"
            " JOIN media AS m ON m.id = c.id"
            " WHERE c.sequence IN (SELECT value FROM json_each(?))",
            (identifier_list(sequences),),
        )
        return [
            SequenceMediumReading(
                medium=MediaId(UUID(str(medium))),
                sequence=SequenceId(UUID(str(sequence))),
                size_bytes=int(str(size)),
                state=FileState(str(state)),
            )
            for medium, sequence, size, state in rows
        ]

    def media_order(self, sequence: SequenceId) -> tuple[MediaId, ...]:
        """Give the media of a sequence in the camera's order: by time, then by file name.

        The file name breaks a tie between two photos of one second, since a camera numbers its
        files in the order it takes them (D-1094).

        Args:
            sequence: The sequence.

        Returns:
            Its media, first taken first; empty for a sequence that Media's file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "card_medium" WHERE "sequence" = ?'
            ' ORDER BY "timestamp", "file_name", "id"',
            (str(sequence),),
        )
        return tuple(MediaId(UUID(str(row[0]))) for row in rows)

    def total_size(self, batch: BatchId) -> int:
        """Add up the sizes of the media of the sequences that a batch holds.

        A take compares this size with the room that the computer has above the 2 GB it keeps
        free (UC-01 E5, D-593). Each medium lies in one sequence, so the sum counts each file
        once.

        Steps that call it: get_open_assignment 3.4, get_room_check 3, get_assignment 3.4,
        list_open_assignments 3.4, list_room_warnings 2 and list_issued_assignments 3.2.

        Args:
            batch: The batch, of either kind.

        Returns:
            The size in bytes; 0 for a batch whose sequences have no media in Media's file.
        """
        sequences = sorted(str(sequence) for sequence in self._batches.sequences_of(batch))
        # json_each turns the list into rows, so one fixed statement takes any number of
        # sequences and no statement is built from the input.
        rows = self._owner_file.rows(
            'SELECT COALESCE(SUM(m."size_bytes"), 0) FROM "media" m'
            ' JOIN "card_medium" c ON c."id" = m."id"'
            ' WHERE c."sequence" IN (SELECT "value" FROM json_each(?))',
            (json.dumps(sequences),),
        )
        (total,) = rows[0]
        return int(str(total))

    def local_size(self, batch: BatchId) -> int:
        """Add up the sizes of a batch's media whose files lie in this computer's local store.

        A medium counts at the size that Media's file records, so a batch whose every file lies
        here gives ``total_size``. For example, a batch of 1.8 GB whose local store keeps 1.2 GB
        gives 1.2 GB (UC-02 V12.3).

        Steps that call it: get_space_freed 3 and get_hand_back_result 4; the helper heldHere of
        list_offered_review_batches reads it too (D-1120).

        Args:
            batch: The batch, of either kind.

        Returns:
            The size in bytes; 0 for a batch with no medium in the local store.
        """
        sequences = sorted(str(sequence) for sequence in self._batches.sequences_of(batch))
        # json_each turns the list into rows, as in total_size, so no statement is built from the
        # input.
        rows = self._owner_file.rows(
            'SELECT m."size_bytes", c."store_path" FROM "media" m'
            ' JOIN "card_medium" c ON c."id" = m."id"'
            ' WHERE c."sequence" IN (SELECT "value" FROM json_each(?))',
            (json.dumps(sequences),),
        )
        return sum(int(str(size)) for size, path in rows if self._file_lies_here(str(path)))

    def _file_lies_here(self, store_path: str) -> bool:
        """Tell whether the local store keeps a file at the path that a medium's import recorded.

        The store copies a file under a hidden name and renames it only once its fingerprint
        checks, so a file at the path is the medium's whole file (D-584). An empty path names
        the store itself, which is no file. A path that is absolute, or that this computer's
        system reads outside the store or climbing out with «..», names no file inside the
        store, as Media's own store refuses such a path.
        """
        return self._local_path(store_path) is not None

    def _local_path(self, store_path: str) -> Path | None:
        """Give the file that the local store keeps at an import's path, or None for no file."""
        found = self._inside_store(store_path)
        return found if found is not None and found.is_file() else None

    def _inside_store(self, store_path: str) -> Path | None:
        """Give the place of an import's path in the local store, or None for a path outside.

        ``inside`` reads the path as this computer's system does, so a path that leaves the store
        there gives None. An empty path names the store itself, which is no card's folder or file.
        """
        try:
            place = inside(self._local_store, store_path)
        except ValueError:
            return None
        return None if place == self._local_store else place

    def finished_cards(
        self, person: PersonId, among: collections.abc.Collection[CardId]
    ) -> list[CardFiles]:
        """Give the cards among some whose import finished, each with a person's media.

        A medium marked «retener» before its upload comes too, for the coordinators' folder
        alone, since this computer holds its only copy (UC-10 V7.2, D-956). One that may not go
        up yet comes marked as held back, so its card does not count as whole in the store.

        An import finishes when it groups the card, which writes each sequence that the card's
        media name. A medium that names a sequence without a row therefore marks a card whose
        import still runs or stopped, and none of that card's files leaves the computer
        (D-574; MI19 in docs/design/media.md).

        Args:
            person: The person whose imports the upload sends, the person of this computer.
            among: The cards to read, such as those whose media changed since the last upload.

        Returns:
            The finished cards by label, each with the available and the retained media that the
            person imported, by path; a card that holds none of hers comes with no files.
        """
        named = json.dumps(sorted(str(card) for card in among))
        finished = [str(card) for (card,) in self._owner_file.rows(FINISHED_CARDS, (named,))]
        files: dict[str, list[MediumFile]] = {card: [] for card in finished}
        retained, erased = FileState.RETAINED.value, FileState.ERASED.value
        states = (retained, retained, retained, erased)
        wanted = (json.dumps(finished), str(person), FileState.AVAILABLE.value, retained)
        rows = self._owner_file.rows(CARD_FILES, (*states, *wanted))
        for row in rows:
            files[str(row[1])].append(_card_file(row))
        return [
            CardFiles(card=CardId(UUID(card)), files=tuple(media)) for card, media in files.items()
        ]

    def holds_card_folder(self, medium: MediumFile) -> bool:
        """Tell whether this computer's local store keeps the folder of a medium's card.

        A computer that never imported a card has no folder for it, so one look at the folder
        replaces a look at each of the card's files, such as 2,412 for one card. The method
        reads the disk alone.

        Args:
            medium: A medium of the card, with the path that its import recorded.

        Returns:
            True when the card's folder, the first part of the path, lies in the local store.
        """
        folder = self._inside_store(medium.store_path.split("/", 1)[0])
        return folder is not None and folder.is_dir()

    def holds_file(self, medium: MediumFile) -> bool:
        """Tell whether this computer's local store keeps a medium's file.

        Only the computer that imported a card holds its files, while Media's rows reach every
        computer, so a second computer of the same person uploads nothing (D-574). The method
        reads the disk alone, so any thread may call it.

        Args:
            medium: The medium, with the path that its import recorded.

        Returns:
            True when a file lies at the medium's path.
        """
        return self._local_path(medium.store_path) is not None

    def local_content(self, medium: MediumFile) -> bytes | None:
        """Read the bytes of a medium's file from this computer's local store.

        The method reads the disk alone, so the upload's own thread calls it (D-1059).

        Args:
            medium: The medium, with the path that its import recorded.

        Returns:
            The bytes, or None when the local store keeps no file at that path, as after a
            person freed its space.
        """
        path = self._local_path(medium.store_path)
        return None if path is None else path.read_bytes()

    def get_sequence(self, sequence: SequenceId) -> Sequence:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_comment_preview 2.
        """
        raise NotImplementedError

    def get_media(self, a_sequence: SequenceId) -> list[dtos.MediaView]:
        """Give the media of a sequence in the camera's order, with their kinds and file states.

        The order is that of ``media_order``: by time, then by file name (D-1094).

        Steps that call it: get_next_sequence 4.

        Args:
            a_sequence: The sequence.

        Returns:
            Its media, first taken first; empty for a sequence that Media's file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT c."id", m."kind", c."timestamp", m."file_state" FROM "card_medium" c'
            ' JOIN "media" m ON m."id" = c."id" WHERE c."sequence" = ?'
            ' ORDER BY c."timestamp", c."file_name", c."id"',
            (str(a_sequence),),
        )
        return [
            dtos.MediaView(
                medium=MediaId(UUID(str(row[0]))),
                kind=MediaKind(str(row[1])),
                taken_at=dt.datetime.fromisoformat(str(row[2])),
                state=None if row[3] is None else FileState(str(row[3])),
            )
            for row in rows
        ]

    def count_scope_sequences(self, scope: PartitionScope) -> int:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_batch_size_range 2.
        """
        raise NotImplementedError

    def get_media_states(self, request: PartitionRequest) -> list[dtos.MediaView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_left_out_groups 3.
        """
        raise NotImplementedError

    def get_period(self, batch: BatchId) -> Period:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_created_batches 3.1, list_batches_after_change 3.1,
        list_batches_to_distribute 3.1 and list_offered_batches 3.2.
        """
        raise NotImplementedError

    def get_cards(self, sequences: list[SequenceId]) -> set[CardId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_reopened_fields_reminder 3.
        """
        raise NotImplementedError

    def free_room_of(self, person: PersonId) -> int:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_room_warnings 3.
        """
        raise NotImplementedError

    def summaries(self, sequence: SequenceId) -> list[MediaSummary]:
        """Give the media of a sequence in the camera's order, each with why it cannot be shown.

        A medium shows no status while its file is whole and lies in this computer's local store.
        A medium whose file is lost, damaged, in the recycle bin or erased gives that status
        whatever the store holds, because the coordinator's mark decides first (D-956, D-968). A
        file that the record keeps and the store lacks reads «not on this computer».

        Steps that call it: get_next_blank 4.1, get_adjacent_doubtful_field 4.1 and
        get_next_doubtful_field 4.1.

        Args:
            sequence: The sequence.

        Returns:
            Its media, first taken first; empty for a sequence that Media's file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT c."id", m."kind", c."timestamp", m."file_state", c."store_path", c."duration"'
            ' FROM "card_medium" c JOIN "media" m ON m."id" = c."id" WHERE c."sequence" = ?'
            ' ORDER BY c."timestamp", c."file_name", c."id"',
            (str(sequence),),
        )
        return [
            MediaSummary(
                medium=MediaId(UUID(str(medium))),
                kind=MediaKind(str(kind)),
                taken_at=dt.datetime.fromisoformat(str(taken_at)),
                status=self._status_of(FileState(str(state)), str(path)),
                duration=None if length is None else dt.timedelta(microseconds=int(str(length))),
            )
            for medium, kind, taken_at, state, path, length in rows
        ]

    def holds_here(self, sequence: SequenceId) -> bool:
        """Tell whether the local store keeps every file that a sequence can still show here.

        A lost file, an erased one, one in the bin and a retained one may never come to this
        computer, so they hold no sequence back (UC-02 E14, D-956, D-968).

        Steps that call it: get_next_sequence, to give first a sequence whose photos are here
        (UC-02 E3.1, E11.1), get_next_doubtful_field 3, when the person works without the cloud
        store (UC-16 E4.1), and get_sequence_view, to tell a coordinator that media are
        unavailable (UC-52 E3).

        Args:
            sequence: The sequence.

        Returns:
            True for a sequence with at least one such file, when every one lies in the store.
        """
        media = self._owner_file.rows(
            'SELECT c."store_path", m."file_state" FROM "card_medium" c'
            ' JOIN "media" m ON m."id" = c."id" WHERE c."sequence" = ?',
            (str(sequence),),
        )
        paths = [str(path) for path, state in media if FileState(str(state)) not in _NEVER_COMES]
        return bool(paths) and all(self._file_lies_here(path) for path in paths)

    def _status_of(self, state: FileState, store_path: str) -> MediaFileStatus | None:
        """Give why a medium cannot be shown on this computer, or None when it can."""
        marked = _STATUS_OF_STATE.get(state)
        if marked is not None:
            return marked
        return None if self._file_lies_here(store_path) else MediaFileStatus.NOT_ON_THIS_COMPUTER

    def rankable(self, sequences: list[SequenceId]) -> set[SequenceId]:
        """Give the sequences that a ranking may take, among the ones asked.

        A sequence stays out of the ranking for one of the reasons of UC-20 E6: withdrawn from
        annotation, a medium that is unverified or unreadable, or every medium in the recycle bin,
        erased or retained (D-956, D-968).

        Steps that call it: get_sequence_ranking 4.

        Args:
            sequences: The sequences to test.

        Returns:
            The sequences that no reason of ``excluded_sequences`` leaves out. A sequence that
            Media does not hold has no reason to stay out, so the answer keeps it.
        """
        left_out = _reasons_of(self._owner_file, sequences)
        return {each for each in sequences if each not in left_out}

    def excluded_sequences(self, sequences: list[SequenceId]) -> list[ExclusionCount]:
        """Count the sequences left out of a ranking for each reason (UC-20 E6.1).

        The reasons come from the file states that Media owns (D-956, D-968). The service reads
        the sequences of the scope through the Field register's view, since only that view knows
        which deployments a survey and a station hold, and asks this view about them.

        Steps that call it: list_excluded_sequence_counts 2.

        Args:
            sequences: The sequences of the scope.

        Returns:
            One count for each reason, in the order of the reasons; a reason that left nothing out
            counts 0.
        """
        found = _reasons_of(self._owner_file, sequences)
        return [
            ExclusionCount(
                reason=reason,
                count=sum(1 for each in found.values() if each is reason),
            )
            for reason in RankingExclusionReason
        ]

    def heading(self, sequence: SequenceId, member: PersonId) -> SequenceHeading:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_conversation 4.
        """
        raise NotImplementedError

    def sequence_of(self, medium: MediaId) -> SequenceId:
        """Read the sequence that a medium lies in.

        Steps that call it: get_answer_holding_person_or_vehicle 2 and lift_not_public_mark 2.

        Args:
            medium: The medium, which Media's file holds (UC-11 V5.1).

        Returns:
            Its sequence; each medium lies in one.

        Raises:
            UnknownIdentifierError: When Media's file holds no such medium, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT "sequence" FROM "card_medium" WHERE "id" = ?', (to_column(medium),)
        )
        if not rows:
            message = f"no medium {medium} exists"
            raise UnknownIdentifierError(message)
        return SequenceId(UUID(str(rows[0][0])))

    def sequences_of(self, request: InferenceRequest) -> set[SequenceId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_answered_sequences 2 and list_sequence_counts_by_level 2.
        """
        raise NotImplementedError

    def file_state(self, medium: MediaId) -> FileState:
        """Give where the file of a medium stands, a photo brought from outside included.

        Media keeps the state on the medium's own row, which a photo of the catalogue has
        although no card holds it (UC-49 main-create.2).

        Steps that call it: get_individual 3.1.1, get_individual_by_code 3.1.1,
        list_candidate_individuals 4.1, list_known_individuals 5.2.1 and
        get_next_animal_to_identify 3.1.

        Args:
            medium: The medium.

        Returns:
            Its state; available for a medium that Media's file does not hold yet, since no
            record has said otherwise.
        """
        rows = self._owner_file.rows(
            'SELECT "file_state" FROM "media" WHERE "id" = ?', (to_column(medium),)
        )
        return FileState(str(rows[0][0])) if rows else FileState.AVAILABLE

    def erase_reason(self, medium: MediaId) -> str | None:
        """Give why a coordinator erased the file of a medium (D-956).

        Steps that call it: get_individual 3.1.1.

        Args:
            medium: The medium.

        Returns:
            The coordinator's reason, or None for a file that nobody erased.
        """
        rows = self._owner_file.rows(
            'SELECT "file_state_reason" FROM "media" WHERE "id" = ? AND "file_state" = ?',
            (to_column(medium), FileState.ERASED.value),
        )
        reason = rows[0][0] if rows else None
        return None if reason is None else str(reason)

    def media_of(self, track: TrackId) -> list[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_individual_detail 3.2.1, list_individual_sightings 4,
        get_people_in_sequence 4 and get_people_and_vehicles 6.
        """
        raise NotImplementedError

    def station_of(self, sequence: SequenceId) -> StationId:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_known_individuals 4.
        """
        raise NotImplementedError

    def sequences_in_scope(self, scope: ExportScope) -> set[SequenceId]:
        """Give the sequences that hold a medium of an export's scope.

        A medium that lies in «Papelera» or is erased goes into no package, so it does not put its
        sequence in the scope (D-956, D-968).

        Steps that call it: count_media_showing_people 2, list_scope_species 2,
        get_agreement_figures 2, get_field_disagreements 2 and get_sequence_listing 2. The Field
        register calls it too, for the species of a survey (get_survey, get_survey_by_name).

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The sequences of the media in the scope.
        """
        # Each sequence becomes an identifier once, however many media it holds, since a season
        # brings up to 390,000 files and a survey's screen waits for this read (QA-6).
        held = {sequence for _, sequence in self._media_in_scope(scope)}
        return {SequenceId(UUID(sequence)) for sequence in held}

    def count_in_scope(self, media: frozenset[MediaId], scope: ExportScope) -> int:
        """Count how many of the media lie in an export's scope.

        Steps that call it: count_media_showing_people 6.

        Args:
            media: The media to test.
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            How many of the media the scope holds; a medium that Media does not hold counts none.
        """
        return len({str(medium) for medium in media} & {m for m, _ in self._media_in_scope(scope)})

    def _media_in_scope(self, scope: ExportScope) -> list[tuple[str, str]]:
        """List the media of the scope, each with its sequence, as the file writes their UUIDs.

        The period cuts each deployment at its own clock's midnights, and the media of a
        deployment taken inside it stay (D-764).
        """
        offsets = self._deployments.offsets_in_scope(scope)
        if not offsets:
            return []
        rows = self._owner_file.rows(
            'SELECT cm."id", cm."sequence", cm."timestamp", cm."deployment"'
            ' FROM "card_medium" cm JOIN "media" m ON m."id" = cm."id"'
            ' WHERE m."file_state" NOT IN (?, ?)'
            ' AND cm."deployment" IN (SELECT "value" FROM json_each(?))',
            (
                FileState.IN_THE_RECYCLE_BIN.value,
                FileState.ERASED.value,
                identifier_list(offsets),
            ),
        )
        if scope.period is None:
            return [(str(medium), str(sequence)) for medium, sequence, _, _ in rows]
        windows = {
            str(deployment): period_window(scope.period, offset)
            for deployment, offset in offsets.items()
        }
        found = []
        for medium, sequence, moment, deployment in rows:
            first, last = windows[str(deployment)]
            if first <= dt.datetime.fromisoformat(str(moment)) <= last:
                found.append((str(medium), str(sequence)))
        return found

    def describe(self, sequence: SequenceId) -> SequenceFacts:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_sequence_listing 4.
        """
        raise NotImplementedError

    def describe_in_full(self, sequence: SequenceId) -> SequenceFacts:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_sequence_view 2.
        """
        raise NotImplementedError

    def imported_by(self, person: PersonId) -> int:
        """Count the media that a person imported (UC-36 main-retrieve.2, A27).

        A photo that she brought to an individual's record counts beside those of the cards. A
        medium whose file was erased or lost keeps its row and counts, because the import stays
        her act.

        Steps that call it: get_person 3.3.

        Args:
            person: The person.

        Returns:
            The media whose row names her.
        """
        ((count,),) = self._owner_file.rows(
            "SELECT COUNT(*) FROM media WHERE imported_by = ?", (to_column(person),)
        )
        return int(str(count))

    def waiting(self, exchange: ExchangeLog) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_exchange_report 4.
        """
        raise NotImplementedError

    def media_paths(
        self,
        subject: ModelId
        | DatasetVersionId
        | TrainingRunId
        | EvaluationId
        | SequenceId
        | InferenceRunId
        | RetrainingScopeChoice,
    ) -> list[Path]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: set_current_model 10, start_training_run 10, retry_training_run 6,
        start_experiment_series 9, start_evaluation 12, restart_evaluation_training 5,
        retry_evaluation 5, recompute_proposals 8 and 2 more.
        """
        raise NotImplementedError

    def free_room(self) -> float:
        """Give the room that this computer's user may still write on the disk of the local store.

        The weights of a model live in the data folder, and Media's local store of photos lies
        in the same folder, so one reading serves both. The disk is the one of the nearest folder
        that exists, because the store's folder appears with the first import (TC-11).

        Steps that call it: import_external_model 6, get_weights_room 2, get_training_room 3 and
        get_room_for_run 3.

        Returns:
            The free room in megabytes of 1,000,000 bytes, the unit of the weights' size.
        """
        folder = self._local_store
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return shutil.disk_usage(folder).free / _BYTES_PER_MEGABYTE

    def unverified_media(self, dataset_version: DatasetVersionId) -> set[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: start_evaluation 2.
        """
        raise NotImplementedError

    def erased_media(self, dataset_version: DatasetVersionId) -> set[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: start_evaluation 3.
        """
        raise NotImplementedError

    def find_media(self, scope: RetrainingScopeChoice) -> set[dtos.MediaView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_preview 4.
        """
        raise NotImplementedError

    def read_media(self, media: set[dtos.MediaView]) -> set[Path]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_export 3.1.
        """
        raise NotImplementedError

    def moved_media(self, version: DatasetVersionId) -> set[MovedMedium]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_evaluation_review 3.2.
        """
        raise NotImplementedError

    def unreadable_media(self, version: DatasetVersionId) -> set[MediaId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_training_run_check 4.
        """
        raise NotImplementedError

    def size_to_receive(self, version: DatasetVersionId) -> float:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_training_room 2.
        """
        raise NotImplementedError

    def size_of(self, scope: RetrainingScopeChoice) -> float:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_room_for_run 2.
        """
        raise NotImplementedError

    def absent_and_moved_of(self, version: DatasetVersionId) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_version_listing 3.7 and
        list_dataset_versions_no_longer_in_use 3.7.
        """
        raise NotImplementedError

    def media_count(self, deployment: DeploymentId) -> int:
        """Count the photos and videos that the deployment holds.

        Every medium counts whatever the state of its file, since a file in the recycle bin or
        erased keeps its record and its link to the deployment (D-956). The Field register reads
        the count to warn before a deletion and to decide what an undo may change.

        Steps that call it: undo_last_camera_event 7, delete_deployment 3, get_undo_preview 3.2,
        get_undo_refusal 3.1, get_deployment 4.1, get_reopen_offer 3.1, get_restore_outcome 4.1 and
        get_active_deployment 4.1.

        Args:
            deployment: The deployment.

        Returns:
            The number of its media, zero while none is imported.
        """
        return self._counted(deployment, None, None)

    def first_medium_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time of the deployment's first medium whose time Media confirmed.

        The Field register lets no new start fall after that photo or clip (UC-13 E6). A card's
        first photos are right, so their times are confirmed. A clock that fails later can date
        its photos years early, and such a time sets no date until Media confirms it (D-664).
        Example: a card's photos start on 4 March 2025, and 214 later ones read 1 January 2019,
        unconfirmed; the answer is 4 March. When no control photo, visit's answer or arrival
        photo shows the clock's error, Media confirms the 214 times too (UC-14 E2.1), and the
        answer is 1 January 2019. The state of the file changes nothing, since an erased file
        keeps its record (D-956). A photo whose card has no row sets no date: only its erasure
        kept it when a person cancelled the import, which leaves the deployment as it was (UC-14
        V15.3; MI37 in docs/design/media.md).

        Steps that call it: update_deployment 9.

        Args:
            deployment: The deployment.

        Returns:
            The corrected time of that medium, or None while no medium of the deployment has a
            confirmed time.
        """
        # Each instant keeps a fixed text form in UTC that sorts as the instant does
        # (files.to_column), so the smallest text is the earliest time.
        ((earliest,),) = self._owner_file.rows(
            'SELECT MIN("timestamp") FROM "card_medium" WHERE "deployment" = ?'
            ' AND "time_confirmed" = 1 AND "card" IN (SELECT "id" FROM "card")',
            (to_column(deployment),),
        )
        return None if earliest is None else dt.datetime.fromisoformat(str(earliest))

    def last_confirmed_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time of the deployment's last medium whose time Media confirmed.

        The camera worked at least until that photo or clip, so the Field register lets no
        failure of the camera start earlier (D-664). The class diagram returns a time; the
        planner gave None to a deployment without such a medium on 18 November 2026 (D-1114).
        A photo whose card has no row counts no more than it does for ``first_medium_time``.

        Steps that call it: update_deployment 10 and get_allowed_event_dates 4. The Field
        register also reads it when it adds a visit by hand (UC-13 V11).

        Args:
            deployment: The deployment.

        Returns:
            The corrected time of that medium, or None while no medium of the deployment has a
            confirmed time.
        """
        # Each instant keeps a fixed text form in UTC that sorts as the instant does
        # (files.to_column), so the largest text is the latest time.
        ((latest,),) = self._owner_file.rows(
            'SELECT MAX("timestamp") FROM "card_medium" WHERE "deployment" = ?'
            ' AND "time_confirmed" = 1 AND "card" IN (SELECT "id" FROM "card")',
            (to_column(deployment),),
        )
        return None if latest is None else dt.datetime.fromisoformat(str(latest))

    def camera_names_of_last_card(self, camera: CameraId) -> CameraNames | None:
        """Give the make, model and serial number that the photos of a camera's last card name.

        The last card is the one whose latest medium was imported last, among the cards of the
        camera's deployments that no coordinator deleted, since a card's import time is that of
        its last medium (C36). Each name is the one that most of the card's media carry, by the
        rule that the import's preview uses (values.most_carried, D-623). Example: of 40 photos
        of ST11_R2, 38 name BUSHNELL and 2 name nothing, so the make is BUSHNELL.

        Steps that call it: get_make_model_proposal 3 and get_make_model_mismatch 3.

        Args:
            camera: The camera, which the Field register holds.

        Returns:
            The names with the card's label, or None when no card of the camera's deployments
            holds a medium or its media name nothing (UC-12 V6.1).
        """
        deployments = self._deployments.deployments_of_camera(camera)
        # Each instant keeps a fixed text form in UTC that sorts as the instant does
        # (files.to_column), so the largest text is the latest import. The card's identifier
        # breaks a tie, so every computer reads the same card. One query reads the card and its
        # media, so both come from the same state of the file.
        rows = self._owner_file.rows(
            'WITH "last_card" AS (SELECT "card"."id" AS "id", "card"."label" AS "label"'
            ' FROM "card" JOIN "card_medium" ON "card_medium"."card" = "card"."id"'
            ' JOIN "media" ON "media"."id" = "card_medium"."id"'
            ' WHERE "card"."deployment" IN (SELECT "value" FROM json_each(?))'
            ' GROUP BY "card"."id"'
            ' ORDER BY MAX("media"."imported_at") DESC, "card"."id" DESC LIMIT 1)'
            ' SELECT "last_card"."label", "camera_make", "camera_model", "camera_serial_number"'
            ' FROM "card_medium" JOIN "last_card" ON "card_medium"."card" = "last_card"."id"',
            (identifier_list(deployments),),
        )
        make, model, serial_number = (
            most_carried(None if row[column] is None else str(row[column]) for row in rows)
            for column in (1, 2, 3)
        )
        if make is None and model is None and serial_number is None:
            return None
        return CameraNames(
            camera_make=make, camera_model=model, serial_number=serial_number, card=str(rows[0][0])
        )

    def photo_count(self, deployment: DeploymentId) -> int:
        """Count the photos that the deployment holds, whatever the state of their files.

        Steps that call it: get_deployment_deletion_warning 3.

        Args:
            deployment: The deployment.

        Returns:
            The number of photos, zero while none is imported.
        """
        return self._counted(deployment, MediaKind.STILL, None)

    def video_count(self, deployment: DeploymentId) -> int:
        """Count the videos that the deployment holds, whatever the state of their files.

        Steps that call it: get_deployment_deletion_warning 4.

        Args:
            deployment: The deployment.

        Returns:
            The number of videos, zero while none is imported.
        """
        return self._counted(deployment, MediaKind.CLIP, None)

    def media_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the photos and videos of a deployment whose time falls inside a period.

        The period runs up to its end and leaves the end out, so a medium taken at the end belongs
        to the next period (UC-13 E12, D-667).

        Steps that call it: get_period_without_work_check 3.1.

        Args:
            deployment: The deployment.
            period: The period; an open end counts every medium from the start.

        Returns:
            The number of media, zero when none falls inside.
        """
        return self._counted(deployment, None, period)

    def photo_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the photos of a deployment whose time falls inside a period.

        The class diagram gives the check of a period one count of media, while its result has
        two figures, photos and videos, so the view counts each kind apart (UC-13 E12.1,
        FRQ3-2 of docs/design/field-register.md).

        Steps that call it: get_period_without_work_check 3.1.

        Args:
            deployment: The deployment.
            period: The period, as media_count_in reads it.

        Returns:
            The number of photos.
        """
        return self._counted(deployment, MediaKind.STILL, period)

    def video_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the videos of a deployment whose time falls inside a period.

        Steps that call it: get_period_without_work_check 3.1.

        Args:
            deployment: The deployment.
            period: The period, as media_count_in reads it.

        Returns:
            The number of videos.
        """
        return self._counted(deployment, MediaKind.CLIP, period)

    def _counted(
        self,
        deployment: DeploymentId,
        kind: MediaKind | None,
        period: Interval[dt.datetime] | None,
    ) -> int:
        """Count a deployment's media, narrowed to a kind and to the times inside a period.

        Each instant keeps a fixed text form in UTC that sorts as the instant does
        (files.to_column), so the text of a time compares as the time does. A narrowing that
        the caller does not give reads a null parameter, which the statement ignores, so one
        fixed statement serves every count.
        """
        start = None if period is None else to_column(period.start)
        end = None if period is None or period.end is None else to_column(period.end)
        ((count,),) = self._owner_file.rows(
            'SELECT COUNT(*) FROM "card_medium" AS m JOIN "media" AS f ON f."id" = m."id"'
            ' WHERE m."deployment" = ? AND (? IS NULL OR f."kind" = ?)'
            ' AND (? IS NULL OR m."timestamp" >= ?) AND (? IS NULL OR m."timestamp" < ?)',
            (
                to_column(deployment),
                None if kind is None else to_column(kind),
                None if kind is None else to_column(kind),
                start,
                start,
                end,
                end,
            ),
        )
        return int(count or 0)

    def unrecoverable_spans(
        self, deployment: DeploymentId, period: Interval[dt.datetime] | None
    ) -> list[Period]:
        """Give the days of each stretch of a deployment whose times the import could not rebuild.

        The import marks «hora no recuperable» the files after a failure of the camera's clock at
        an unknown moment, and the nights of each stretch stay out of the effort (D-981).
        ``clock_spans.unrecoverable_stretches`` states where a stretch opens and closes. The view
        counts every file, whatever its state, since an erased file keeps its record (D-956).

        Steps that call it: get_import_preview 4, list_import_doubts 2,
        list_deployments_with_issues 3.1, get_camera_operation_matrix 3.1 and
        list_timestamp_issue_deployments 3.1.

        Args:
            deployment: The deployment, which the Field register holds.
            period: The period that cuts the stretches, or None for the whole deployment.

        Returns:
            The first and the last day of each stretch at the deployment's place, in the order
            of time. A stretch within one day holds no night, so none is given.

        Raises:
            UnknownIdentifierError: When a file is marked and the register holds no such
                deployment.
        """
        found = unrecoverable_stretches(self._card_stays(deployment))
        if not found:
            return []
        offset = dt.timezone(self._deployments.find_deployment(deployment).utc_offset)
        lower = None if period is None else period.start
        upper = None if period is None else period.end
        spans: list[Period] = []
        for stretch in found:
            start = stretch.start if lower is None else max(stretch.start, lower)
            end = stretch.end if upper is None else min(stretch.end, upper)
            first, last = start.astimezone(offset).date(), end.astimezone(offset).date()
            # A stretch within one day, or wholly outside the period, holds no night.
            if last > first:
                spans.append(Period(start=first, end=last))
        return spans

    def _card_stays(self, deployment: DeploymentId) -> list[CardStay]:
        """Give each card of a deployment as a stay, once one of its cards holds a marked file.

        The dates of each card come from the register's file. The period in a card's row is the one
        of its import, which a later move of the card or a corrected visit leaves wrong.
        """
        cards = self._files_by_card(deployment)
        if not cards:
            return []
        placed = self._deployments.find_deployment(deployment).period.start
        stays: list[CardStay] = []
        for card, (visit, files) in cards.items():
            confirmed_times = (file.time for file in files if file.status is TimeStatus.CONFIRMED)
            left = self._deployments.moment_card_left(
                deployment, card, visit, after=max(confirmed_times, default=placed)
            )
            stays.append(CardStay(period=Interval(placed, left), files=tuple(files)))
        return stays

    def _files_by_card(
        self, deployment: DeploymentId
    ) -> dict[CardId, tuple[VisitId | None, list[CardFileTime]]]:
        """Read the files of each card of a deployment that holds a file marked unrecoverable.

        A card with no marked file still tells the last confirmed time before the next card, so
        the read gives every card of the deployment once one card holds a mark. Each card comes
        with the visit that its row names.
        """
        rows = self._owner_file.rows(
            'SELECT m."card", c."taken_out_at", m."store_path", m."file_name",'
            ' m."camera_timestamp", m."timestamp", m."time_confirmed", m."time_unrecoverable"'
            ' FROM "card_medium" m JOIN "card" c ON c."id" = m."card"'
            ' WHERE m."deployment" = ?1 AND EXISTS (SELECT 1 FROM "card_medium" x'
            ' WHERE x."deployment" = ?1 AND x."time_unrecoverable" = 1)'
            ' ORDER BY m."timestamp", m."id"',
            (to_column(deployment),),
        )
        cards: dict[CardId, tuple[VisitId | None, list[CardFileTime]]] = {}
        for card_text, visit, path, name, camera_time, time, confirmed, unrecoverable in rows:
            if unrecoverable:
                status = TimeStatus.UNRECOVERABLE
            elif confirmed:
                status = TimeStatus.CONFIRMED
            else:
                status = TimeStatus.UNCONFIRMED
            named = None if visit is None else VisitId(UUID(str(visit)))
            _, files = cards.setdefault(CardId(UUID(str(card_text))), (named, []))
            files.append(
                CardFileTime(
                    path=path_on_card(str(path), str(name)),
                    camera_time=dt.datetime.fromisoformat(str(camera_time)),
                    time=dt.datetime.fromisoformat(str(time)),
                    status=status,
                )
            )
        return cards

    def nights_in_recycle_bin(self, deployment: DeploymentId) -> int:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_effort_report 3.1.
        """
        raise NotImplementedError


class MemoryCardView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read MemoryCardView: Media. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).
    """


class MessageView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read MessageView: Media. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def erased_since(self, last_run_at: dt.datetime) -> set[Message]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_backup_removals 4.
        """
        raise NotImplementedError

    def get_erasure_time(self, message: MessageId) -> dt.datetime:
        """Give the moment a coordinator first erased a message's text (D-957).

        Steps that call it: list_backups_not_cleaned 2.

        Args:
            message: The message.

        Returns:
            The time of the earliest erasure.

        Raises:
            UnknownIdentifierError: When no coordinator erased its text, because the caller
                broke P2.
        """
        # Two coordinators may erase one message, and a backup run after the first one no longer
        # writes the text.
        rows = self._owner_file.rows(
            'SELECT "erased_at" FROM "message_erasure" WHERE "message" = ?', (str(message),)
        )
        if not rows:
            error = f"no coordinator erased the text of message {message}"
            raise UnknownIdentifierError(error)
        return min(dt.datetime.fromisoformat(str(erased_at)) for (erased_at,) in rows)


class ModelView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ModelView: Annotation; Media. Each method reads the owner's SQLite
    file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def is_current_for(self, model: ModelId, field: ObservationFieldId) -> bool:
        """Tell whether a model is the one in use for a job (D-852).

        The class diagram draws a view of one model, so its method names no model. This view reads
        the whole file, so the caller names the model too.

        Steps that call it: count_proposals_naming 3.

        Args:
            model: The model, such as the one that made a proposal.
            field: The job, an observation field.

        Returns:
            True when the model is the job's current model.
        """
        rows = self._owner_file.rows(
            'SELECT 1 FROM "job_setting" WHERE "job" = ? AND "current_model" = ?',
            (str(field), str(model)),
        )
        return bool(rows)

    def current_is_untested(self) -> bool:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_sequence_listing 9 and get_sequence_view 9.
        """
        raise NotImplementedError


# The current detector of each job, as the run after an import picks one; a counted removal takes
# a model out of every list (D-127; UC-28 V1.2).
_DETECTORS_IN_USE: Final = (
    'SELECT "job_setting"."current_model" FROM "job_setting"'
    ' JOIN "detector" ON "detector"."id" = "job_setting"."current_model"'
    ' WHERE "detector"."id" NOT IN (SELECT "model" FROM "model_removal" WHERE "counted")'
)
# The worker runs one detector of a run, the current or named one with the lowest identifier, so a
# comparison detector in a run's uses judged nothing (pacha.models.runs.run_detector). A finished
# run covers only the sequences with a medium that the worker read. A recompute is left out,
# since everyone but the person who asked for it keeps the result of the usual settings (D-835).
_RUNS_OVER_A_SEQUENCE: Final = (
    'SELECT r."state", r."stop_reason",'  # noqa: S608  # nosec B608  # Joins a constant only.
    ' (SELECT MIN(u."model") FROM "model_use" u JOIN "detector" d ON d."id" = u."model"'
    ' WHERE u."inference_run" = r."id" AND u."role" IN (\'current\', \'named\'))'
    f" IN ({_DETECTORS_IN_USE}),"
    ' EXISTS (SELECT 1 FROM json_each(r."covered_sequences") c WHERE c."value" = s."sequence")'
    ' FROM "run_sequence" s JOIN "inference_run" r ON r."id" = s."inference_run"'
    ' WHERE s."sequence" = ? AND r."uses_usual_settings" = 1'
    ' ORDER BY r."recorded_at", r."record"'
)


class ModelsView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ModelsView: Annotation; Publication and analysis; Synchronisation and
    membership. Each method reads the owner's SQLite file, opened read-only, and never writes it
    (D-1038, D-1057).
    """

    def get_model_untested(self, request: PartitionRequest) -> bool:
        """Tell whether the current model of a field that the request asks is marked untested.

        A batch carries the proposals of the current model of each field it asks, and the screen
        says «sin probar» beside the bands, the order and the difficulty while that model is
        untested (UC-06 main.1, D-851).

        Steps that call it: get_partition_proposal 4.

        Args:
            request: The partition request, whose fields name the models meant.

        Returns:
            True when one of those fields has a current model marked untested.
        """
        rows = self._owner_file.rows(
            'SELECT 1 FROM "job_setting" j JOIN "model" m ON m."id" = j."current_model"'
            ' WHERE m."untested" = 1 AND j."job" IN (SELECT "value" FROM json_each(?)) LIMIT 1',
            (identifier_list(request.fields),),
        )
        return bool(rows)

    def current_models_of(
        self, fields: collections.abc.Iterable[ObservationFieldId]
    ) -> dict[ObservationFieldId, ModelId]:
        """Give the current model of each of some fields; a field with none is left out.

        A job is the field that its models fill, so the current model of a field is the one of
        its job. A model that an expert removed is no longer current. The partition's filter by a
        proposed value reads it, since only the current model's proposals count (UC-06 main.1).

        Steps that call it: get_partition_proposal 4, list_left_out_groups 1 and
        get_held_sequences 2, through Annotation's PartitionReads.

        Args:
            fields: The fields.

        Returns:
            The current model of each field that has one.
        """
        rows = self._owner_file.rows(
            'SELECT "job", "current_model" FROM "job_setting"'
            ' WHERE "current_model" IS NOT NULL'
            ' AND "job" IN (SELECT "value" FROM json_each(?))'
            ' AND "current_model" NOT IN (SELECT "model" FROM "model_removal" WHERE "counted")',
            (identifier_list(fields),),
        )
        return {
            ObservationFieldId(UUID(str(job))): ModelId(UUID(str(model))) for job, model in rows
        }

    def is_untested(self, model: ModelId) -> bool:
        """Tell whether a model is marked untested, so that the screens say «sin probar».

        The answered field names each proposal's model, which may no longer be current, so the
        mark is read per model (D-851).

        Steps that call it: the result of get_answered_field, for each proposal.

        Args:
            model: The model that made a proposal.

        Returns:
            True when the file holds the model with the mark.
        """
        rows = self._owner_file.rows(
            'SELECT 1 FROM "model" WHERE "id" = ? AND "untested" = 1', (str(model),)
        )
        return bool(rows)

    def automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the categories that each current model labels by itself, with their thresholds.

        A category counts while the model's acceptance marks it automated and no expert withdrew
        it, since a withdrawal changes no column (UC-25 V7, D-839). A model that was never
        accepted has none, such as an imported model marked untested (D-851).

        Steps that call it: list_sequence_counts_by_level, for the level of models alone.

        Returns:
            The threshold of each automated category, by current model; a model with no
            automated category is left out.
        """
        return self._automated_of(compared=False)

    def comparison_automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the categories that each comparison model automated, with their thresholds.

        A comparison model covers a category that it automated, so its disagreement leaves a
        field to a person (UC-21 V12.1).

        Steps that call it: list_sequence_counts_by_level, for the level of models alone.

        Returns:
            The threshold of each automated category, by comparison model.
        """
        return self._automated_of(compared=True)

    def _automated_of(self, *, compared: bool) -> dict[ModelId, dict[FieldValueId, float]]:
        """Read the automated categories of the current or of the comparison models."""
        rows = self._owner_file.rows(
            'SELECT d."model", c."category", c."threshold" FROM'
            ' (SELECT CASE WHEN ? THEN "comparison_model" ELSE "current_model" END AS "model"'
            '  FROM "job_setting") j'
            ' JOIN "model_decision" d ON d."model" = j."model"'
            ' JOIN "accepted_category" c ON c."acceptance" = d."id"'
            ' WHERE c."automated" = 1 AND c."threshold" IS NOT NULL'
            ' AND j."model" NOT IN (SELECT "model" FROM "model_removal" WHERE "counted")'
            ' AND c."id" NOT IN (SELECT "accepted_category" FROM "automation_withdrawal")',
            (compared,),
        )
        found: dict[ModelId, dict[FieldValueId, float]] = {}
        for model, category, threshold in rows:
            thresholds = found.setdefault(ModelId(UUID(str(model))), {})
            thresholds[FieldValueId(UUID(str(category)))] = float(str(threshold))
        return found

    def run_settings(
        self, runs: collections.abc.Iterable[InferenceRunId]
    ) -> dict[InferenceRunId, RunSettings]:
        """Give how each inference run was made, for the proposals and boxes that name it.

        Steps that call it: get_answered_field, list_sequence_counts_by_level, accept_proposals,
        get_sequence_listing, and every read that shows the detector's boxes.

        Args:
            runs: The runs.

        Returns:
            The settings of each run that the file holds; an unknown run is left out.
        """
        rows = self._owner_file.rows(
            'SELECT r."id", r."state", r."uses_usual_settings", r."started_by",'
            ' (SELECT u."detection_threshold" FROM "model_use" u'
            '  JOIN "detector" d ON d."id" = u."model" WHERE u."inference_run" = r."id")'
            ' FROM "inference_run" r WHERE r."id" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(runs),),
        )
        return {
            InferenceRunId(UUID(str(run))): RunSettings(
                finished=InferenceRunState(str(state)) is InferenceRunState.FINISHED,
                usual_settings=bool(usual),
                started_by=None if asker is None else PersonId(UUID(str(asker))),
                detection_threshold=None if threshold is None else float(str(threshold)),
            )
            for run, state, usual, asker, threshold in rows
        }

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        """Give the detection threshold that was in force for a detector at a moment.

        An answered sequence keeps the boxes of its first answer, so it reads the threshold in
        force then (UC-26 V3.4). A change counts from its arrival, and while it waits, from the
        moment it was made (D-1091).

        Steps that call it: every read that shows the detector's boxes.

        Args:
            detector: The detector.
            at: The moment, or None for the threshold in force now.

        Returns:
            The threshold, or None while no expert had set one.
        """
        rows = self._owner_file.rows(
            'SELECT "record", "superseded", "made_at", "arrived_at", "refused", "threshold"'
            ' FROM "setting_record" WHERE "setting" = ? AND "subject" = ?',
            (SettingKind.DETECTION_THRESHOLD.value, str(detector)),
        )
        changes: list[Change[float]] = []
        for record, superseded, made_at, arrived_at, refused, threshold in rows:
            identifier = RecordId(UUID(str(record)))
            made = dt.datetime.fromisoformat(str(made_at))
            arrived = None if arrived_at is None else dt.datetime.fromisoformat(str(arrived_at))
            if at is not None and (arrived or made) > at:
                continue
            changes.append(
                Change(
                    identifier,
                    None if superseded is None else RecordId(UUID(str(superseded))),
                    made,
                    None if arrived is None else ArrivalKey(arrived, identifier),
                    bool(refused),
                    float(str(threshold)),
                )
            )
        standing = standing_changes(changes)
        return standing[-1].value if standing else None

    def current_is_untested(self) -> bool:
        """Tell whether a current model that proposes answers is marked untested.

        The listing and the view of a sequence say «sin probar» beside the proposals while the
        model that makes them is untested (UC-52 main.2, D-851). A detector draws boxes and makes
        no proposal, so its mark says nothing about them. The class diagrams give
        ``ModelView.currentIsUntested`` no job to ask about, so the view answers for every job
        whose current model is no detector.

        Steps that call it: get_sequence_listing 9 and get_sequence_view 9, through Annotation's
        ConsultReads.

        Returns:
            True when the current model of a job, other than a detector, is marked «sin probar».
        """
        rows = self._owner_file.rows(
            'SELECT 1 FROM "job_setting" j JOIN "model" m ON m."id" = j."current_model"'
            ' WHERE m."untested" = 1 AND m."id" NOT IN (SELECT "id" FROM "detector") LIMIT 1',
            (),
        )
        return bool(rows)

    def a_run_follows_an_import(self) -> bool:
        """Tell whether an import made now starts a run of the models in use (D-833).

        The run after an import needs a current detector, whose boxes the classifiers read, and
        writes their proposals (IR2 and IR4 of docs/design/models-and-datasets.md).

        Steps that call it: get_sequence_view 9, through Annotation's ConsultReads.

        Returns:
            True when a job has a current detector.
        """
        return bool(self._owner_file.rows(f"{_DETECTORS_IN_USE} LIMIT 1", ()))

    def runs_over(self, sequence: SequenceId) -> list[CoveringRun]:
        """Give the inference runs with the usual settings whose job sheets listed a sequence.

        Steps that call it: get_sequence_view 9, through Annotation's ConsultReads.

        Args:
            sequence: The sequence.

        Returns:
            The runs, ordered by their latest records, so the run that changed last comes last.
        """
        rows = self._owner_file.rows(_RUNS_OVER_A_SEQUENCE, (str(sequence),))
        return [
            CoveringRun(
                state=InferenceRunState(str(state)),
                stop_reason=None if reason is None else StopReason(str(reason)),
                ran_model_in_use=bool(in_use),
                covered=bool(covered),
            )
            for state, reason, in_use, covered in rows
        ]

    def current_species_model(self) -> ModelSummary | None:
        """Give the species model that the first job with a classifier has as current.

        The file keeps no mark that names the species job, so the first job, in the order of the
        jobs' identifiers, whose current model is a classifier stands for it, as Models' own
        reading of the current detector does (D-127).

        Steps that call it: get_sequence_ranking 2.

        Returns:
            Its summary, or None while no job has a classifier as its current model (UC-20 E1).
        """
        rows = self._owner_file.rows(
            'SELECT job_setting.current_model FROM "job_setting"'
            ' JOIN "classifier" ON classifier.id = job_setting.current_model'
            " WHERE job_setting.current_model NOT IN (SELECT model FROM model_removal"
            " WHERE counted) ORDER BY job_setting.job LIMIT 1",
            (),
        )
        return self._summary_of(str(rows[0][0])) if rows else None

    def comparison_model(self) -> ModelSummary | None:
        """Give the model that the current species model is compared with, when one is set.

        Steps that call it: get_sequence_ranking 3.

        Returns:
            Its summary, or None when the job of the current species model has no comparison
            model (D-965).
        """
        rows = self._owner_file.rows(
            'SELECT job_setting.comparison_model FROM "job_setting"'
            ' JOIN "classifier" ON classifier.id = job_setting.current_model'
            " WHERE job_setting.current_model NOT IN (SELECT model FROM model_removal"
            " WHERE counted) ORDER BY job_setting.job LIMIT 1",
            (),
        )
        return None if not rows or rows[0][0] is None else self._summary_of(str(rows[0][0]))

    def _summary_of(  # pylint: disable=too-many-locals  # One column of the row for each field.
        self, model: str
    ) -> ModelSummary:
        """Read the summary of a model that the file holds, as Models and datasets gives it."""
        rows = self._owner_file.rows(
            "SELECT model.id, model.state, model.name, model.version, model.model_size,"
            " model.provenance, model.licence, model.local_use_only, model.mapped_value,"
            " model.learned_from_own_photos, model.declared_version,"
            " model.stations_may_have_seen, model.architecture, detector.detection_threshold,"
            " (SELECT MIN(recorded_at) FROM model_record WHERE model_record.model = model.id)"
            " FROM model LEFT JOIN detector USING (id) WHERE model.id = ?",
            (model,),
        )
        if not rows:
            message = f"no model {model} is registered"
            raise UnknownIdentifierError(message)
        (
            identifier,
            state,
            name,
            version,
            size,
            provenance,
            licence,
            local_only,
            mapped,
            learned,
            declared_version,
            stations,
            architecture,
            threshold,
            registered,
        ) = rows[0]
        return ModelSummary(
            model=ModelId(UUID(str(identifier))),
            model_name=str(name),
            model_version=str(version),
            model_size=str(size),
            state=ModelState(str(state)),
            registered_on=dt.datetime.fromisoformat(str(registered)).date(),
            # An optional column of a row that another task wrote reads as an empty text.
            provenance=str(provenance or ""),
            licence=str(licence or ""),
            local_use_only=bool(local_only),
            mapping=tuple(
                CategoryMapping(
                    model_category=category, mapped_value=FieldValueId(UUID(str(value)))
                )
                for category, value in sorted(json.loads(str(mapped)).items())
            ),
            declared_training=_declared_training_of(learned, declared_version, stations),
            training_can_start=architecture is not None,
            detection_threshold=None if threshold is None else float(threshold),
        )

    def usual_detection_threshold(self) -> float | None:
        """Give the detection threshold that the expert set for the current detector.

        D-965 makes the threshold a setting of each detector, so a species model has none. The
        detector is the one of the first job, in the order of the jobs' identifiers, whose current
        model is a detector (D-127).

        Steps that call it: the result of get_sequence_ranking, for its detection_threshold.

        Returns:
            The threshold, or None while no current detector has one set; the screen then shows
            the usual 0.2.
        """
        rows = self._owner_file.rows(
            'SELECT detector.detection_threshold FROM "job_setting"'
            ' JOIN "detector" ON detector.id = job_setting.current_model'
            " WHERE detector.id NOT IN (SELECT model FROM model_removal WHERE counted)"
            " ORDER BY job_setting.job LIMIT 1",
            (),
        )
        return None if not rows or rows[0][0] is None else float(rows[0][0])

    def ranking_scores(
        self,
        sequences: list[SequenceId],
        criterion: RankingCriterion | None,
        *,
        with_proposals_only: bool,
    ) -> list[RankedSequence]:
        """Rank the sequences that carry a stored result of the current models.

        The file of Models and datasets keeps which sequences a run covered, but no table keeps
        the probability that a run gave to a sequence: the proposal records that carry it await
        the task that turns a species model's guesses into proposals. No sequence therefore has a
        result to rank yet, and the answer is empty, which the service reports as «no stored
        result» (UC-20 E3). This method gives the same answer for every criterion.

        Steps that call it: get_sequence_ranking 5.

        Args:
            sequences: The rankable sequences.
            criterion: What the ranking favours, or None for the model's uncertainty.
            with_proposals_only: Whether to keep only the sequences that hold a proposal.

        Returns:
            The sequences with a stored result, best rank first; none while no table keeps one.
        """
        del sequences, criterion, with_proposals_only  # No stored result can match them yet.
        return []

    def summary(self, ranked_by: ModelId) -> RankingModelSummary:
        """Give the name of a model and whether it was never tested.

        Steps that call it: get_sequence_ranking 2 and get_latest_prioritised_set 3.1.

        Args:
            ranked_by: The model, which a ranking or a released set names.

        Returns:
            Its identifier, name and untested mark.

        Raises:
            UnknownIdentifierError: When no such model is registered.
        """
        rows = self._owner_file.rows(
            "SELECT name, untested FROM model WHERE id = ?", (str(ranked_by),)
        )
        if not rows:
            message = f"no model {ranked_by} is registered"
            raise UnknownIdentifierError(message)
        return RankingModelSummary(model=ranked_by, name=str(rows[0][0]), untested=bool(rows[0][1]))

    def started_by(self, person: PersonId) -> int:
        """Count the training runs and the inference runs that a person started (A26, A141).

        The class diagram draws one method, ``started_by_and_accepted_by``, for this count and the
        next, while the result of get_person names the two apart (D-1114).

        Steps that call it: get_person 3.4.

        Args:
            person: The person.

        Returns:
            Her runs, whatever their state. The run that PACHA makes after an import names nobody,
            so it counts for nobody (D-856).
        """
        started_by = to_column(person)
        ((count,),) = self._owner_file.rows(
            "SELECT (SELECT COUNT(*) FROM training_run WHERE started_by = ?)"
            " + (SELECT COUNT(*) FROM inference_run WHERE started_by = ?)",
            (started_by, started_by),
        )
        return int(str(count))

    def accepted_by(self, person: PersonId) -> int:
        """Count the acceptances of models that a person signed (UC-36 main-retrieve.2, A250).

        Steps that call it: get_person 3.4.

        Args:
            person: The person.

        Returns:
            Her decisions that accepted a model. A rejection is a decision without an acceptance,
            so it does not count.
        """
        ((count,),) = self._owner_file.rows(
            "SELECT COUNT(*) FROM acceptance a JOIN model_decision d ON d.id = a.id"
            " WHERE d.decided_by = ?",
            (to_column(person),),
        )
        return int(str(count))

    def proposals_in(self, filters: AnalysisFilters) -> list[Proposal]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_model_only_analysis 2.
        """
        raise NotImplementedError


class ObservationView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ObservationView: Media; Publication and analysis. Each method reads
    the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def answers_of(self, sequence: SequenceId) -> set[Observation]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: regroup_sequences 4, correct_clock 7, get_media_move_warning 3,
        list_changed_sequences 4 and list_sequences_blocking_regroup 4.
        """
        raise NotImplementedError

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Give the people who answered a sequence, whether or not their answers count (UC-14 V1.4).

        The read leaves out only the answers that the arrival check refused, each until a
        coordinator counts it. An answer that waits, arrived after its assignment or batch closed,
        was replaced or was discarded still names its author. A model's guess names nobody.

        Media marks a sequence as answered by the same rule, so the mark and the names agree. They
        differ once an annotator removes the sequence's only answer (UC-02 V14.3): Annotation then
        deletes the answer, and Media keeps its hold on the sequence (MC1 in docs/design/media.md).

        The class diagrams read the answers through ``answers_of``, whose observations carry no
        person, so this read has a method of its own (D-1114).

        Steps that call it: list_changed_sequences 4, through Media's ChangeViews.authors_of.

        Args:
            sequence: The sequence.

        Returns:
            The people; empty for a sequence that nobody answered.
        """
        # The mark of the arrival check is empty while the answer waits, so «IS NOT 1» keeps it.
        rows = self._owner_file.rows(
            'SELECT DISTINCT a."classified_by" FROM "observation" o'
            ' JOIN "answer" a ON a."id" = o."id"'
            ' WHERE o."sequence" = ? AND a."refused_on_arrival" IS NOT 1',
            (str(sequence),),
        )
        return frozenset(PersonId(UUID(str(person))) for (person,) in rows)

    def media_marked_not_public(self) -> tuple[MediaId, ...]:
        """List the media that carry the mark not public now.

        Publication and analysis reads it before a retry of a stopped export (UC-11 E6.2).

        Returns:
            The media, in the order of their identifiers.
        """
        rows = self._owner_file.rows(
            'SELECT "medium" FROM "not_public_mark" WHERE "lifted" = 0 ORDER BY "medium"'
        )
        return tuple(MediaId(UUID(str(medium))) for (medium,) in rows)


COMMITMENT_TEXT: Final = (
    'SELECT "text" FROM "confidentiality_commitment"'
    ' WHERE "organisation" = ? AND "arrived_at" IS NOT NULL AND "refused" = 0'
    ' ORDER BY "arrived_at" DESC, "record" DESC LIMIT 1'
)
"""The statement that gives an organisation's commitment text, over Synchronisation's file.

The latest record in the order that every computer shares gives the text: the later notary
stamp of its file, then the record's identifier (D-694, D-1091). A record that waits has no
place in that order yet, and the row of a record that the arrival check refused gives no text
(D-370). The statement takes the organisation's identifier. Synchronisation's service and
``OrganisationView.commitment_text`` both run it, so the two never disagree on the text.
"""


class OrganisationView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read OrganisationView: Annotation; Desktop shell; Field register; Media;
    Models and datasets; Publication and analysis; Synchronisation and membership. Each method
    reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def commitment_text(self, organisation: OrganisationId) -> str:
        """Give the text of the confidentiality commitment that each member accepts at sign-up.

        Steps that call it: get_sign_up_prefill 3, through the statement ``COMMITMENT_TEXT``.

        Args:
            organisation: The organisation whose commitment it is.

        Returns:
            The text of the latest ConfidentialityCommitment record of the organisation that
            arrived and counts; empty while none did (D-694, D-959).
        """
        rows = self._owner_file.rows(COMMITMENT_TEXT, (str(organisation),))
        return "" if not rows else str(rows[0][0])

    def get_settings(self) -> OrganisationSettings:
        """Reads data that another module offers through this read-only view.

        Steps that call it: generate_dataset_version 4.
        """
        raise NotImplementedError

    def current(self) -> OrganisationId:
        """Give the organisation that this computer founded or joined.

        Steps that call it: set_acceptance_targets 4, set_species_minimums 4, import_external_model
        8, create_camera 2, update_camera 2, create_cameras 2, create_deployment 2, record_habitat 2
        and 11 more.

        Returns:
            The organisation's identifier.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since every act that reads the organisation needs one.
            ValueError: When the file holds two organisations, which no act writes, because a
                data folder belongs to one organisation.
        """
        rows = self._owner_file.rows('SELECT "id" FROM "organisation"')
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((identifier,),) = rows
        return OrganisationId(UUID(str(identifier)))

    def inference_time_limit(self) -> dt.timedelta:
        """Give the longest time that a plan of inference runs may take before it warns.

        Steps that call it: get_inference_plan 4.

        Returns:
            The organisation's setting.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation.
        """
        return self._duration('SELECT "inference_time_limit" FROM "organisation"')

    def inference_frame_stride(self) -> int | None:
        """Give the coordinator's frame stride for clips.

        Steps that call it: get_inference_plan 4.

        Returns:
            The stride, or None while the coordinator set none.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation.
        """
        rows = self._owner_file.rows('SELECT "inference_frame_stride" FROM "organisation"')
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((stride,),) = rows
        return None if stride is None else int(str(stride))

    def recycle_bin_days(self) -> int:
        """Give the days that a file waits in «Papelera», still restorable, before PACHA erases it.

        The Field register reads the setting to erase the notes that a coordinator's «no» sent
        to the bin (UC-51 V6, D-968).

        Returns:
            The organisation's setting, which starts at 30.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the setting belongs to one.
        """
        rows = self._owner_file.rows('SELECT "recycle_bin_days" FROM "organisation"')
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((days,),) = rows
        return int(str(days))

    def far_distance_setting(self) -> float:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_coordinate_problems 3.
        """
        raise NotImplementedError

    def get_default_grouping_interval(self) -> dt.timedelta:
        """Give the interval that groups the files of an archive's cards into sequences.

        A new sequence starts when this much time passes after the previous firing (D-260). The
        founding of the organisation sets 30 seconds, and the organisation's coordinator may set
        another.

        Steps that call it: import_archive 2.

        Returns:
            The organisation's interval.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the interval belongs to one.
            ValueError: When the file holds two organisations, which no act writes, because a
                data folder belongs to one organisation.
        """
        return self._duration('SELECT "default_grouping_interval" FROM "organisation"')

    def get_arrival_tolerance(self) -> dt.timedelta:
        """Give how far a camera's clock may lie from a visit's time and still count as right.

        An import compares the arrival photo's time with its visit's time, and asks the
        coordinator about a photo beyond the tolerance (UC-14 E19, D-1036). The founding of the
        organisation sets 30 minutes, and a coordinator may change it later.

        Steps that call it, through Media's CardVisits.arrival_photo_tolerance:
        get_arrival_photo_question 4, and get_card_import_preview and get_clock_check, which read
        the clock on arrival.

        Returns:
            The organisation's tolerance.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the tolerance belongs to one.
            ValueError: When the file holds two organisations, which no act writes, because a
                data folder belongs to one organisation.
        """
        return self._duration('SELECT "arrival_photo_tolerance" FROM "organisation"')

    def default_licences(self) -> DefaultLicences:
        """Give the licences that every export of the organisation starts with (UC-11 V4).

        Steps that call it: set_default_licences 2 and get_default_licences 2.

        Returns:
            The data licence and the media licence that the latest counted licence record set,
            each an empty text while the organisation has set none.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the licences belong to one.
        """
        rows = self._owner_file.rows(
            'SELECT "default_data_licence", "default_media_licence" FROM "organisation"'
        )
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((data_licence, media_licence),) = rows
        # The columns stay empty until a licence record counts; the screen pre-fills an empty
        # text as no licence, which DefaultLicences carries as a text (UC-11 main.1).
        return DefaultLicences(
            data_licence="" if data_licence is None else str(data_licence),
            media_licence="" if media_licence is None else str(media_licence),
        )

    def allows_clip_sound(self) -> bool:
        """Tell whether the organisation lets a clip leave a package for publication with sound.

        Steps that call it: export_package, when it decides which media files leave (D-1006).

        Returns:
            True when a coordinator's signed choice allows the sound; False until one does, which
            is the state of every new organisation.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the choice belongs to one.
        """
        return self._choice('SELECT "allows_clip_sound" FROM "organisation"')

    def includes_people_media(self) -> bool:
        """Tell whether the organisation lets the files of media showing people into a package.

        Steps that call it: export_package, when it decides which media files leave (D-961).

        Returns:
            True when a coordinator's signed choice allows the files, in a package not for
            publication; False until one does, which is the state of every new organisation.

        Raises:
            UnknownIdentifierError: When this computer has founded or joined no organisation,
                since the choice belongs to one.
        """
        return self._choice('SELECT "includes_people_media" FROM "organisation"')

    def _duration(self, query: str) -> dt.timedelta:
        """Read one of the organisation's durations from its row, such as a tolerance."""
        rows = self._owner_file.rows(query)
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((duration,),) = rows
        # The columns admit no NULL, so from_column gives the duration that the hint names.
        return cast("dt.timedelta", from_column(dt.timedelta, duration))

    def _choice(self, query: str) -> bool:
        """Read one of the organisation's yes-or-no choices from its row, off while it is unset."""
        rows = self._owner_file.rows(query)
        if not rows:
            message = "this computer has founded or joined no organisation yet"
            raise UnknownIdentifierError(message)
        ((choice,),) = rows
        return bool(choice)


class OutboxView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read OutboxView: Desktop shell; Publication and analysis. Each method
    reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057). The
    owner is Synchronisation and membership, and its outbox keeps a SQLite file of its own,
    ``OUTBOX_FILE``, which an update never rebuilds (S2 of D-1061), so the view's file is that one
    and no module's own file.
    """

    def size(self) -> int:
        """Count the records that wait in the outbox to be sent.

        A record that a written record file already carries still counts, since it stays in the
        outbox until the store holds the file (D-577). The restart warning names the count
        (UC-10 V5.2).

        Steps that call it: get_update_offer 3.

        Returns:
            The number of waiting records.
        """
        ((waiting,),) = self._owner_file.rows('SELECT COUNT(*) FROM "outbox_records"')
        return int(str(waiting))


# The value that Synchronisation writes for an exchange that ended without a failure. The kernel
# imports no module (D-1057), so the core's export tests write that module's own value and read it
# here. The kernel's ExchangeOutcome names what a screen shows, with other values.
_COMPLETED_EXCHANGE: Final = "completed"


def _named_exchange(rows: list[tuple[ColumnValue, ...]]) -> ExchangeLog | None:
    """Read the one row of an exchange that a query found, or None when it found none."""
    if not rows:
        return None
    ((identifier, started_at),) = rows
    return ExchangeLog(
        identifier=UUID(str(identifier)),
        started_at=dt.datetime.fromisoformat(str(started_at)),
    )


class ExchangeLogView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    Publication and analysis reads it before a package for publication (UC-11 E7), and Annotation
    when it notes the fields that an exchange changed (UC-10 main.2). The owner is Synchronisation
    and membership.
    """

    def that_brought(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange that first brought a record to this computer.

        An answer may arrive in an answer copy before its own file does, and it counts from the
        copy (UC-43 V7.4), so the copies that carry it count here too. The class diagrams lack the
        method; the change that lists the fields of an exchange's report added it (D-1114).

        Steps that call it: Annotation's judgement of the fields that a record touched.

        Args:
            record: The record.

        Returns:
            The exchange, or None when no exchange of this computer brought the record.
        """
        rows = self._owner_file.rows(
            "SELECT l.id, l.started_at FROM record r JOIN brought_file b ON b.file = r.file"
            " JOIN exchange_log l ON l.id = b.exchange WHERE r.id = ?"
            " OR r.id IN (SELECT copy FROM carried_answer WHERE identifier = ?)"
            " ORDER BY l.started_at LIMIT 1",
            (to_column(record), to_column(record)),
        )
        return _named_exchange(rows)

    def that_counted(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange since which a late act counts here by a coordinator's decision (CE-7).

        The arrival check refused the act when its file came, so the exchange of that file changed
        nothing. The act counts once this computer holds both the act and the decision, and a
        decision that came too late itself needs the one that counts it. The last exchange that
        brought one of them is the answer. A computer that reads the act only from copies holds no
        decision, and there the first copy that states one counts the act (UC-10 V7). The class
        diagrams lack the method; the change that lists the fields of an exchange's report added
        it (D-1114).

        Steps that call it: Annotation's judgement of the fields that a counted late act touched.

        Args:
            record: The act.

        Returns:
            The exchange, or None when no exchange of this computer brought what counts the act.
        """
        named = (to_column(record),)
        by_decision = self._owner_file.rows(
            "WITH RECURSIVE needed (id) AS (SELECT id FROM late_count WHERE id = ?"
            " UNION SELECT c.decision FROM needed n JOIN late_count c ON c.id = n.id)"
            " SELECT l.id, l.started_at FROM needed n JOIN record r ON r.id = n.id"
            " JOIN brought_file b ON b.file = r.file JOIN exchange_log l ON l.id = b.exchange"
            " ORDER BY l.started_at DESC LIMIT 1",
            named,
        )
        return _named_exchange(
            by_decision
            or self._owner_file.rows(
                "SELECT l.id, l.started_at FROM carried_answer c JOIN record r ON r.id = c.copy"
                " JOIN brought_file b ON b.file = r.file JOIN exchange_log l ON l.id = b.exchange"
                " WHERE c.identifier = ? AND c.counted_from IS NOT NULL"
                " ORDER BY l.started_at LIMIT 1",
                named,
            )
        )

    def last_exchange_completed(self) -> bool:
        """Tell whether the last exchange that this computer logged completed.

        Steps that call it: export_package, when the package is for publication (B2).

        Returns:
            True for an exchange that ended without a failure; False after any failure, and
            before the first exchange.
        """
        rows = self._owner_file.rows(
            'SELECT "outcome" FROM "exchange_log" ORDER BY "started_at" DESC, "finished_at" DESC'
            " LIMIT 1"
        )
        return bool(rows) and rows[0][0] == _COMPLETED_EXCHANGE


class PackageView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read PackageView: Annotation; Publication and analysis. Each method reads
    the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def carrying(self, field: ObservationFieldId) -> list[PackageReading]:
        """Give every published package whose observation tags hold a field.

        Steps that call it: get_restriction_impact 5.

        Args:
            field: The observation field.

        Returns:
            Every package whose observation tags hold the field, in the order of their titles,
            since PACHA cannot recall one (UC-43 E8, D-953).
        """
        rows = self._owner_file.rows(
            'SELECT p."title", p."version_number" FROM "published_package" p'
            ' WHERE EXISTS (SELECT 1 FROM json_each(p."observation_tags") t WHERE t.value = ?)'
            ' ORDER BY p."title", p."version_number", p."id"',
            (str(field),),
        )
        return [PackageReading(name=" ".join((str(title), str(number)))) for title, number in rows]

    def next_version_number(
        self, earlier_package: PublishedPackageId | None, design: SamplingDesign | None
    ) -> str:
        """Give the version number that the next package of a line takes (UC-11 V2.2).

        The line of a package is the packages that name each other through «new version of»,
        whichever way. Each sampling design keeps its own numbers on a line (D-766): the next
        number is the minor number after the highest one that the line holds for the design, so
        1.1 follows 1.0 and 2.1 follows 2.0. A package that names no earlier package starts a
        line at 1.0, and so does a design that the line holds no package of.

        Steps that call it: export_package 8 and get_next_package_version 2.

        Args:
            earlier_package: The package that the new one is a version of, or None for a first one.
            design: The design of the new package; None takes the earlier package's own design.

        Returns:
            The number, two whole numbers joined by a point.

        Raises:
            UnknownIdentifierError: When the file holds no package of that identifier, because the
                caller broke the precondition that the earlier package exists.
        """
        if earlier_package is None:
            return FIRST_VERSION
        rows = self._owner_file.rows(
            'SELECT "id", "version_number", "sampling_design", "new_version_of"'
            ' FROM "published_package"'
        )
        packages = {
            str(row[0]): PublishedFacts(
                str(row[1]), str(row[2]), None if row[3] is None else str(row[3])
            )
            for row in rows
        }
        if str(earlier_package) not in packages:
            message = f"Publication's file holds no package {earlier_package}"
            raise UnknownIdentifierError(message)
        wanted = None if design is None else str(to_column(design))
        return next_number(str(earlier_package), wanted, packages)


class PartitionView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read PartitionView: Media. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).
    """


class PendingWorkView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read PendingWorkView: Desktop shell. Each method reads the owner's SQLite
    file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def pending_of(self, member: PersonId, role: Role) -> list[PendingItem]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_pending_work 3.
        """
        raise NotImplementedError


class StoreRoomView(ReadOnlyView):
    """Synchronisation and membership's view of whether the cloud store takes writes and answers.

    The local API's enforcement point reads it before every act. While the store refuses writes,
    counts as full or does not answer, the point refuses every act that the table of acts
    ``STORE_ACTS`` does not let through, and saves nothing for it (CE-4, D-594, D-891, D-1057).
    """

    def writes(self) -> StoreWrites:
        """Read the state that this computer's last exchange found.

        Returns:
            The kept state; Accepted before the first exchange that read the store.
        """
        rows = self._owner_file.rows('SELECT "writes" FROM "store_room"')
        return StoreWrites.ACCEPTED if not rows else StoreWrites(str(rows[0][0]))

    def answers(self, key: ComputerKeyId) -> bool:
        """Tell whether the cloud store answered the last exchange of a key (CE-4, D-583).

        Args:
            key: This computer's key in force.

        Returns:
            False once an exchange of the key met a store that does not answer, until a later one
            finds that it does; True before the key's first exchange.
        """
        return not self._owner_file.rows(
            'SELECT 1 FROM "store_silence" WHERE "computer_key" = ?', (key,)
        )


# The acts of one author and one arrival stamp that a coordinator may count, asked by one of them.
# The records of a file share its arrival stamp, so one notice covers one author and one stamp
# (D-1114). No index of the records starts with their author or their stamp, so SQLite, left to
# itself, reads every arrived record for each act that the shell asks about: 640,000 of them after
# one season. CROSS JOIN makes SQLite read the few refused acts first and find the record of each
# one by its identifier (QA-4).
KEPT_BESIDE: Final = (
    'SELECT other."reason" FROM "refused_act" asked'
    ' JOIN "record" act ON act."id" = asked."id"'
    ' CROSS JOIN "refused_act" kept ON kept."coordinator_may_count" = 1'
    ' CROSS JOIN "record" other ON other."id" = kept."id" AND other."author" = act."author"'
    ' AND other."arrived_at" = act."arrived_at"'
    ' WHERE asked."id" = ? AND asked."coordinator_may_count" = 1 ORDER BY other."id"'
)


class RefusedActView(ReadOnlyView):
    """Synchronisation and membership's view of the refused acts that a coordinator may count.

    The Desktop shell reads it while it handles a refused record, to tell the coordinators
    (UC-10 E9.1, D-1057). The arrival check judges every record that an exchange received before
    any module handles one, so a group is whole when the shell asks (D-370).
    """

    def kept_beside(self, act: RecordId) -> KeptActs | None:
        """Give the acts kept with one refused act: the same author and the same arrival stamp.

        Args:
            act: The refused act's record.

        Returns:
            The acts, itself among them; None when no coordinator can count this one.
        """
        rows = self._owner_file.rows(KEPT_BESIDE, (to_column(act),))
        return None if not rows else KeptActs(acts=len(rows), cause=str(rows[0][0]))


# The grants of one role in an organisation whose records arrived and count before a key, each
# with the arrival of its removal's record when that came before the key too. The exchange keeps
# every arrived record in the module's file, with its arrival, before any module handles it
# (D-1091). A removal names the grant's record as the one it supersedes and carries its instant
# (D-265). A deletion takes the person's row away and leaves her records and grants (D-228), so the
# records alone say who belonged to the organisation.
_GRANTS_BY_ARRIVAL: Final = (
    'SELECT g."person", g."validity", g."removed_at", (SELECT min(x."arrived_at") FROM "record" x'
    ' WHERE x."superseded_record" = g."id" AND x."verdict" = ?'
    """ AND json_extract(x."body", '$.removed_at') IS NOT NULL"""
    ' AND (x."arrived_at", x."id") <= (?, ?)) FROM "role_grant" g'
    ' JOIN "record" r ON r."id" = g."id" WHERE g."role" = ? AND r."verdict" = ?'
    ' AND (r."arrived_at", r."id") <= (?, ?)'
    """ AND g."person" IN (SELECT json_extract(p."body", '$.person') FROM "record" p"""
    """ WHERE p."type" = 'Person' AND json_extract(p."body", '$.organisation') = ?"""
    ' AND p."verdict" = ? AND (p."arrived_at", p."id") <= (?, ?))'
)
# A deleted person holds her roles until the record of her removal arrived.
_NOT_REMOVED_BY_THEN: Final = (
    """ AND g."person" NOT IN (SELECT json_extract(d."body", '$.person') FROM "record" d"""
    """ WHERE d."type" = 'PersonRemoval' AND d."verdict" = ?"""
    ' AND (d."arrived_at", d."id") <= (?, ?))'
)
_ROLE_ON_ARRIVAL: Final = _GRANTS_BY_ARRIVAL + _NOT_REMOVED_BY_THEN
# Every counted record of a person names the one organisation that she belongs to (D-776).
_ORGANISATION_ON_RECORD: Final = (
    """SELECT json_extract("body", '$.organisation') FROM "record" WHERE "type" = 'Person'"""
    """ AND "verdict" = ? AND json_extract("body", '$.person') = ? LIMIT 1"""
)
# The arrival of the first note that counts, for each of a person's files. No code fills the table
# ``person_file_erasure``, so the arrived records alone tell.
_FIRST_ERASURES: Final = (
    "SELECT min(arrived_at) FROM record"
    " WHERE type = 'PersonFileErasure' AND verdict = ? AND json_extract(body, '$.person') = ?"
    " GROUP BY json_extract(body, '$.folder')"
)
# Her names lie in the shared folder and her contact in the coordinators' folder (D-770).
_FILES_OF_A_PERSON: Final = 2
# The people's records that name a status and count, in arrival order up to a key, so the last one
# of each person tells her status then. A person's record without a status changes other data.
_STATUS_ON_ARRIVAL: Final = (
    """SELECT json_extract("body", '$.person'), json_extract("body", '$.status')"""
    """ FROM "record" WHERE "type" = 'Person' AND "verdict" = ?"""
    """ AND json_extract("body", '$.status') IS NOT NULL"""
    ' AND ("arrived_at", "id") <= (?, ?) ORDER BY "arrived_at", "id"'
)


# pylint: disable-next=too-many-public-methods  # Each method is one reading of the same people.
class PeopleView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read PeopleView: Annotation; Desktop shell; Field register; Media; Models
    and datasets; Publication and analysis. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).

    A role counts only while its grant is in force at the trusted time, which the cloud store
    states and no computer's clock decides (D-371). A specialist therefore loses her role at her
    end date in every module and at the enforcement point (D-278, D-190).
    """

    def __init__(self, owner_file: OwnerFile, clock: TrustedClock) -> None:
        """Keep Synchronisation's file and the clock that dates a reading of a dated grant.

        Args:
            owner_file: The file of Synchronisation and membership, which owns the people.
            clock: The time that PACHA trusts, which the core already holds (D-371).
        """
        super().__init__(owner_file)
        self._clock = clock

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whose computer a key signs for, as the computers' view gives her.

        Annotation asks it to write PACHA's hand-back at a specialist's time limit under the
        person of this computer, whose key signs the record (UC-05 V4.1, D-580).

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The person; None while the key's registration has not arrived.
        """
        return ComputerView(self._owner_file).person_of(key)

    def get_person(self, person: PersonId) -> PersonReading:
        """Read a person's status and the roles she holds in force at the trusted time.

        Steps that call it: take_batch 2, assign_batch 3, reassign_assignment 3, record_answer 2,
        write_message 3, list_refused_people 3, get_answer_lock 4, list_review_assignments 3.1 and
        14 more.

        Args:
            person: The person, whom the organisation holds (UC-01 pre).

        Returns:
            Her status and the roles that ``roles_in_force`` reads for her.

        Raises:
            UnknownIdentifierError: When Synchronisation's file holds no such person, because the
                caller broke the precondition that she exists.
            TimeSourceError: When she holds a grant with an end date and the clock states no
                time; the error is the clock's own, and the local API answers 503.
        """
        rows = self._owner_file.rows(
            'SELECT "status" FROM "person" WHERE "id" = ?', (to_column(person),)
        )
        if not rows:
            message = f"no person {person} exists in this organisation"
            raise UnknownIdentifierError(message)
        (status,) = rows[0]
        return PersonReading(
            status=PersonStatus(str(status)),
            roles_in_force=frozenset(self.roles_in_force(person)),
        )

    def active_holders(self, roles: frozenset[Role]) -> list[RoleHolder]:
        """Read the active people who hold one of the roles in force, one entry for each role.

        Annotation asks it to list who may take an escalated field (UC-19 E1), since the owner's
        file alone knows each person's standing and grants. The entries come in the order of the
        people's display names, then of their identifiers, so a screen lists them the same way on
        every computer.

        Args:
            roles: The roles that make a person a candidate, such as expert and specialist.

        Returns:
            One holder for each active person and each of her roles in force that is among the
            ones asked.

        Raises:
            TimeSourceError: When a grant has an end date and the clock states no time; the error
                is the clock's own, and the local API answers 503.
        """
        rows = self._owner_file.rows(
            'SELECT "id", "display_name" FROM "person" WHERE "status" = ?',
            (PersonStatus.ACTIVE.value,),
        )
        holders = [
            RoleHolder(
                person=PersonId(UUID(str(identifier))),
                display_name="" if name is None else str(name),
                role=role,
            )
            for identifier, name in rows
            for role in self.roles_in_force(PersonId(UUID(str(identifier)))) & roles
        ]
        return sorted(holders, key=lambda one: (one.display_name, str(one.person), one.role.value))

    def get_active_people(self) -> list[ActivePerson]:
        """Read every active person with the roles she holds now, for the distribution of batches.

        The class diagram returns the ``Person`` class, which holds no identifier and no roles,
        so a screen could not tell the people apart or know who may take a batch. The view
        returns an ``ActivePerson`` for each one instead (UC-07 main.2). A specialist's access end
        and time limit come from her specialist grant in force; any other person has neither.

        Steps that call it: list_assignable_people 2.

        Returns:
            The active people, in the order of their identifiers.

        Raises:
            TimeSourceError: When someone holds a grant with an end date and the clock states no
                time; the error is the clock's own, and the local API answers 503.
        """
        people = self._owner_file.rows(
            'SELECT "id", "specialties" FROM "person" WHERE "status" = ? ORDER BY "id"',
            (PersonStatus.ACTIVE.value,),
        )
        # The clock states one time for the whole reading, so it is asked at most once.
        now = cache(self._clock.now)
        found: list[ActivePerson] = []
        for person, specialties in people:
            roles: set[Role] = set()
            access_end: dt.date | None = None
            time_limit: dt.timedelta | None = None
            grants = self._owner_file.rows(
                'SELECT "role", "validity", "removed_at", "review_batch_days" FROM "role_grant"'
                ' WHERE "person" = ? ORDER BY "id" DESC',
                (str(person),),
            )
            for role, validity_column, removed_column, days in grants:
                if not _in_force(validity_column, removed_column, now):
                    continue
                # The latest specialist grant in force gives her end date and time limit.
                if role == Role.SPECIALIST.value and Role.SPECIALIST not in roles:
                    end = _instants_of(str(validity_column)).end
                    access_end = None if end is None else end.astimezone(dt.UTC).date()
                    time_limit = None if days is None else dt.timedelta(days=int(str(days)))
                roles.add(Role(str(role)))
            found.append(
                ActivePerson(
                    person=PersonId(UUID(str(person))),
                    roles_in_force=frozenset(roles),
                    specialties=frozenset(
                        TaxonomicGroupId(UUID(str(group))) for group in json.loads(str(specialties))
                    ),
                    access_end=access_end,
                    time_limit=time_limit,
                )
            )
        return found

    def has_lost_specialist_access(self, person: PersonId) -> bool:
        """Tell whether the person held a specialist grant and none of them counts any more.

        ``roles_in_force`` drops a grant that ended, so a specialist whose access ended reads like
        a person who never held the role. UC-07 E2 tells the coordinator the difference, and this
        reading gives it: a specialist grant exists, and its end date passed or a coordinator
        removed it (D-278).

        Steps that call it: list_refused_people 3.

        Args:
            person: The person, whom the organisation holds (UC-07 pre).

        Returns:
            True when she has at least one specialist grant and none is in force at the trusted
            time; False for a person who never held the role or holds it now.

        Raises:
            TimeSourceError: When a specialist grant has an end date that no removal ended and the
                clock states no time; the error is the clock's own, and the local API answers 503.
        """
        grants = self._owner_file.rows(
            'SELECT "validity", "removed_at" FROM "role_grant" WHERE "person" = ? AND "role" = ?',
            (to_column(person), Role.SPECIALIST.value),
        )
        # The clock states one time for the whole reading, so it is asked at most once.
        now = cache(self._clock.now)
        return bool(grants) and not any(
            _in_force(validity, removed, now) for validity, removed in grants
        )

    def organisation_of(self, person: PersonId) -> OrganisationId:
        """Read the organisation that a person belongs to.

        Steps that call it: create_observation_field 2, add_field_values 2, set_calibration_schedule
        2, set_experts_check 2, update_consensus_rule 2, set_assignment_idle_days 2,
        get_calibration_schedule 2 and get_experts_check_setting 2.

        Args:
            person: The person, whom the organisation holds (UC-07 pre).

        Returns:
            The organisation of her row in Synchronisation's file.

        Raises:
            UnknownIdentifierError: When Synchronisation's file holds no such person, because the
                caller broke the precondition that she exists.
        """
        rows = self._owner_file.rows(
            'SELECT "organisation" FROM "person" WHERE "id" = ?', (to_column(person),)
        )
        if not rows:
            message = f"no person {person} exists in this organisation"
            raise UnknownIdentifierError(message)
        (organisation,) = rows[0]
        return OrganisationId(UUID(str(organisation)))

    def organisation_on_record(self, person: PersonId) -> OrganisationId | None:
        """Read the organisation that a person's arrived records name, even after her deletion.

        ``organisation_of`` reads her row, which a deletion takes away. Her records stay (D-228),
        so a computer that replays them reads the same organisation as one that handled them
        before the deletion (C52 of D-1079). Annotation asks it when an expert joins or leaves
        (UC-47 V6, D-726).

        Args:
            person: The person.

        Returns:
            Her organisation, or None when no record of hers arrived and counts.
        """
        rows = self._owner_file.rows(
            _ORGANISATION_ON_RECORD, (to_column(Verdict.COUNTS), to_column(person))
        )
        return OrganisationId(UUID(str(rows[0][0]))) if rows else None

    def with_role(self, organisation: OrganisationId, role: Role) -> set[PersonId]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: prepare_calibration 2.
        """
        raise NotImplementedError

    def with_role_on_arrival(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Read the people of an organisation who held a role when a record arrived.

        Annotation's consensus rule reads the experts and specialists on hand when each answer
        arrived, which decide the waiver of an absent expert (D-273, D-947). A grant counts once
        its own record had arrived before the given key, and its removal once the removal's
        record had. Every computer orders the records by the same keys, so a grant whose record
        arrives after an answer changes nothing for that answer (D-694, D-1091). A person's own
        record and the record of her deletion count from their arrival in the same way, so a
        deletion that arrives later changes no earlier reading (UC-36). The grant's instants and
        the removal's instant are then read at the key's stamp, as ``role_grant_at`` decides,
        and the reading needs no clock.

        Args:
            organisation: The organisation.
            role: The role, such as expert.
            arrival: The record's arrival key, such as an answer's.

        Returns:
            The people whose grant of the role counted at the arrival.
        """
        counted_before = (to_column(Verdict.COUNTS), to_column(arrival.stamp), str(arrival.record))
        rows = self._owner_file.rows(
            _ROLE_ON_ARRIVAL,
            (
                *counted_before,
                role.value,
                *counted_before,
                to_column(organisation),
                *counted_before,
                *counted_before,
            ),
        )
        return frozenset(
            PersonId(UUID(str(person)))
            for person, validity, removed_at, removal_arrived in rows
            if role_grant_at(
                _instants_of(str(validity)),
                _instant_of(removed_at) if removal_arrived and removed_at is not None else None,
                arrival.stamp,
            ).in_force
        )

    def with_role_on_arrival_or_before(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Read the people of an organisation who held a role when a record arrived, or earlier.

        A coordinator may count an act that arrived after its author's role or access had ended,
        and never the act of a person whose roles never allowed it (CE-7, UC-10 E23). This reading
        tells the two authors apart. The end of a grant, its removal and the deletion of the
        person therefore take nobody away. A grant whose removal arrived before its first instant
        never gave the role.

        Args:
            organisation: The organisation.
            role: The role, such as expert.
            arrival: The record's arrival key, such as a correction's (D-1091).

        Returns:
            The people whose grant of the role counted at the arrival or at some instant before.
        """
        counted_before = (to_column(Verdict.COUNTS), to_column(arrival.stamp), str(arrival.record))
        rows = self._owner_file.rows(
            _GRANTS_BY_ARRIVAL,
            (
                *counted_before,
                role.value,
                *counted_before,
                to_column(organisation),
                *counted_before,
            ),
        )
        return frozenset(
            PersonId(UUID(str(person)))
            for person, validity, _, removal_arrived in rows
            if role_was_given(
                _instants_of(str(validity)).start,
                None if removal_arrived is None else _instant_of(removal_arrived),
                arrival.stamp,
            )
        )

    def inactive_on_arrival(self, arrival: ArrivalKey) -> frozenset[PersonId]:
        """Read the people whom a coordinator had set inactive when a record arrived.

        A person starts active, and each record that names a status counts from its own arrival,
        so every computer reads the same people at the same key (D-694, D-1091, UC-36). Annotation
        asks it for the experts' check, in which only active experts take part (D-742).

        Args:
            arrival: The record's arrival key, such as the one of an expert's leaving.

        Returns:
            The people whose latest status by then was inactive.
        """
        rows = self._owner_file.rows(
            _STATUS_ON_ARRIVAL,
            (to_column(Verdict.COUNTS), to_column(arrival.stamp), str(arrival.record)),
        )
        latest = {str(person): str(status) for person, status in rows}
        return frozenset(
            PersonId(UUID(person))
            for person, status in latest.items()
            if status == PersonStatus.INACTIVE.value
        )

    def mark_guide_closed(self, person: PersonId) -> None:
        """Asks this service to act.

        Steps that call it: close_guide 2.
        """
        raise NotImplementedError

    def may_read(self, member: PersonId, readers: FieldReaders) -> bool:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_observation_fields 3, get_observation_field 3 and
        get_observation_field_by_name 3.
        """
        raise NotImplementedError

    def active_roles(self) -> list[RoleGrant]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_rule_feasibility_warning 4.
        """
        raise NotImplementedError

    def list_active_members(self) -> list[PersonView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_people_who_may_read 3.
        """
        raise NotImplementedError

    def list_active_experts_and_specialists(self) -> list[PersonView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_escalation_candidates 3.
        """
        raise NotImplementedError

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: delete_dataset_version 4, set_acceptance_targets 2, set_species_minimums
        2, list_evaluations 2, update_survey 4, get_camera 3, list_cameras 3, get_deployment 3 and 8
        more. The local API's enforcement point reads it before every act that asks for a role
        (D-190).

        A grant holds from the second of its first instant to its last instant, and no more from
        the instant a coordinator removed it (D-278, D-1114), as ``role_grant_at`` decides. The
        stored column ``state`` never decides, because no handler writes Expired when an end date
        passes.

        Args:
            person: The person whose roles the caller needs.

        Returns:
            The roles of her grants in force at the trusted time; empty for a person whom the
            file does not know.

        Raises:
            TimeSourceError: When she holds a grant with an end date and the clock states no
                time; the error is the clock's own, and the local API answers 503.
        """
        rows = self._owner_file.rows(
            'SELECT "role", "validity", "removed_at" FROM "role_grant" WHERE "person" = ?',
            (to_column(person),),
        )
        held: set[Role] = set()
        # The clock states one time for the whole reading, so it is asked at most once.
        now = cache(self._clock.now)
        for role, validity_column, removed_column in rows:
            if _in_force(validity_column, removed_column, now):
                held.add(Role(str(role)))
        return held

    def author_of(self, version: DatasetVersionId) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_version_listing 3.4 and
        list_dataset_versions_no_longer_in_use 3.4.
        """
        raise NotImplementedError

    def display_name_of(self, person: PersonId) -> str:
        """Read the name that PACHA shows beside a person's work.

        The name is always the one that she wrote herself, never the full name that a coordinator
        typed, so every role may read it (D-928).

        Steps that call it: get_evaluation_deletion 3, list_inference_runs 3.4,
        get_next_doubtful_field 4, get_answered_field 4, get_escalation_outcome 3 and
        list_review_assignments 3. The Field register also reads it for the members that a survey
        credits (UC-35 main-retrieve.2).

        Args:
            person: The person.

        Returns:
            Her display name, which D-810 asks every person file to carry; empty while this
            computer holds no file of hers, and once a coordinator anonymised or deleted her.

        Raises:
            UnknownIdentifierError: When Synchronisation's file holds neither such a person nor
                her removal, because the caller broke the precondition that she exists.
        """
        # A deletion takes her row and keeps her removal (D-228), so one table at most names her.
        # A survey may still credit a deleted member, since delete_person reads only the records
        # that she signed, never those that name her (X1 of its contract). An error here would
        # close the whole survey.
        asked = to_column(person)
        rows = self._owner_file.rows(
            'SELECT "display_name" FROM "person" WHERE "id" = ?'
            ' UNION ALL SELECT NULL FROM "person_removal" WHERE "id" = ?',
            (asked, asked),
        )
        if not rows:
            message = f"no person {person} exists in this organisation"
            raise UnknownIdentifierError(message)
        ((name,),) = rows
        return "" if name is None else str(name)

    def anonymised_or_erased_since(self, last_run_at: dt.datetime) -> set[Person]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_backup_removals 5.
        """
        raise NotImplementedError

    def role_removed_since(self, given_on: dt.datetime) -> bool:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_backup_password_reason 3.
        """
        raise NotImplementedError

    def person_files_erased_at(self, person: PersonId) -> dt.datetime | None:
        """Give the instant from which neither of a person's two files stands (D-770, D-884).

        Anonymising or deleting her signs one note of erasure for her file in the shared folder
        and one for her file in the coordinators' folder. A file is erased when its first note
        that counts arrives (D-370).

        Called by BackupView.holding_person_files, for steps 3 of get_person_removal and of
        get_anonymisation_warning (D-1114).

        Args:
            person: The person, whose row a deletion may have taken away.

        Returns:
            The later of the two arrivals; None until a note of each file arrived and counts,
            since one of her files still stands until then.
        """
        first_notes = self._owner_file.rows(
            _FIRST_ERASURES,
            (to_column(Verdict.COUNTS), to_column(person)),
        )
        if len(first_notes) < _FILES_OF_A_PERSON:
            return None
        return max(_instant_of(arrived_at) for (arrived_at,) in first_notes)

    def anonymised_people(self) -> tuple[PersonId, ...]:
        """List the people who were anonymised.

        Publication and analysis reads it before a retry of a stopped export (UC-11 E6.2).

        Returns:
            The people, in the order of their identifiers.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "person" WHERE "anonymised" = 1 ORDER BY "id"'
        )
        return tuple(PersonId(UUID(str(person))) for (person,) in rows)

    def stored_access(self) -> tuple[tuple[object, ...], ...]:
        """Give every role grant, computer key and standing of a person, as the file holds them.

        Publication and analysis compares them before a retry of a stopped export, since each of
        them changes who may do what (UC-11 E6.2). The rows serve a comparison only.

        Returns:
            The rows of the grants, then of the keys, then of the standings, each in a fixed order.
        """
        return (
            *self._owner_file.rows(
                'SELECT "id", "role", "person", "state", "validity", "removed_at"'
                ' FROM "role_grant" ORDER BY "id"'
            ),
            *self._owner_file.rows(
                'SELECT "computer_key", "revoked" FROM "computer_key" ORDER BY "computer_key"'
            ),
            *self._owner_file.rows('SELECT "id", "status" FROM "person" ORDER BY "id"'),
        )


class ProposalView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read ProposalView: Models and datasets. Each method reads the owner's
    SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def count_sequences(self, run: InferenceRunId) -> int:
        """Count the sequences that hold a proposal of a run (A17).

        Steps that call it: list_inference_runs 3.2.

        Args:
            run: The run.

        Returns:
            The number of sequences.
        """
        rows = self._owner_file.rows(
            "SELECT count(DISTINCT o.sequence) FROM proposal AS p"
            " JOIN observation AS o ON o.id = p.id WHERE p.inference_run = ?",
            (to_column(run),),
        )
        ((count,),) = rows
        return int(str(count))

    def track_proposals(self, run: InferenceRunId, sequence: SequenceId) -> list[TrackProposalView]:
        """List what a run proposed on each track of a sequence (A15, A17).

        A proposal on a field of the whole sequence has no track, so it stays out.

        Steps that call it: list_recomputed_proposals 3.

        Args:
            run: The run.
            sequence: The sequence.

        Returns:
            The proposals in the order of the tracks, the likeliest value of each field first.
        """
        rows = self._owner_file.rows(
            "SELECT s.track, s.field, v.field_value, p.classification_probability, p.proposed_by"
            " FROM proposal AS p JOIN observation AS o ON o.id = p.id"
            " JOIN field_of_a_sequence AS s ON s.id = o.field_of_a_sequence"
            " JOIN observation_values AS v ON v.observation = o.id"
            " JOIN track AS t ON t.id = s.track"
            " WHERE p.inference_run = ? AND o.sequence = ?"
            " ORDER BY t.number, s.field, p.classification_probability DESC, v.field_value",
            (to_column(run), to_column(sequence)),
        )
        return [
            TrackProposalView(
                track=TrackId(UUID(str(track))),
                field=ObservationFieldId(UUID(str(field))),
                value=str(value),
                probability=float(str(probability)),
                models=frozenset({ModelId(UUID(str(model)))}),
            )
            for track, field, value, probability, model in rows
        ]


class RecordFileView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read RecordFileView: Publication and analysis. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def used(self) -> list[str]:
        """Name the record files that this computer has read and that count (D-587).

        An export lists them in its release record, so a person can tell which files stood behind
        the package. A file counts once it passed the arrival check; a file that the check
        rejected, and a copy of one already held, stand for no records of their own (D-601).

        Steps that call it: export_package 12.

        Returns:
            The fingerprint of each accepted file, each once, in the order of the fingerprints.
        """
        rows = self._owner_file.rows(
            'SELECT DISTINCT "fingerprint" FROM "received_file"'
            ' WHERE "state" = ? AND "fingerprint" IS NOT NULL ORDER BY "fingerprint"',
            (_ACCEPTED_FILE,),
        )
        return [str(row[0]) for row in rows]


class _WaitingCopy(FrozenModel):
    """A copy of a record file that the owner has not counted yet.

    Attributes:
        fingerprint: The file's own fingerprint, or None while the file waits for its key, since
            no check has read it yet.
        entry: The entry that the copy gets when no other copy stands for its file.
    """

    fingerprint: Fingerprint | None
    entry: HeldCopy


class RecordView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read RecordView: Media. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def __init__(self, owner_file: OwnerFile, held_file: OwnerFile) -> None:
        """Keep the owner's file and the file where it keeps the bytes of the record files.

        Args:
            owner_file: The file of Synchronisation and membership.
            held_file: The file of the kept record files, ``HELD_FILE`` of that module.
        """
        super().__init__(owner_file)
        self._held_file = held_file

    def held_copies(self, folder: FolderKind) -> list[HeldCopy]:
        """List the record files of one folder of the cloud store that this computer holds.

        The list gives each file that the arrival check accepted, with one entry whatever number
        of copies lies in the store (D-601). It also gives each file that waits for its stamps, for
        its key or for an act, since a backup copies every record file as it is and may hold the
        last copy of a file that the store loses meanwhile (D-972, UC-15 main.2).

        A file may still hold a text that an act took, such as that of an erased message: a file
        that waits, or an accepted one with an answer that this computer still needs. Its entry then
        stands for the version without the text, because no backup made after the act may hold the
        text (UC-15, D-953, D-957). A file whose own act did not come within a day is rejected and
        has no entry until the act comes (UC-10 V7.5).

        Only an exchange that completed leaves the list whole and without the taken texts. After an
        update, or after an exchange that stopped or was cut off, the list is out of date until
        another exchange completes (S2 of D-1061). The list holds no person file: UC-10 E26 decides
        when a computer keeps one, and no code keeps one yet (D-884, D-958).

        Args:
            folder: The folder whose files to list.

        Returns:
            One entry for each file, ordered by name. ``HeldCopyBytes`` reads its bytes.
        """
        names, waiting = self._files_of(folder)
        copies = self._accepted_copies(folder, names)
        listed = {copy.sha256 for copy in copies}
        for waits in waiting:
            # A copy of an accepted file adds nothing to it (D-601). A file that waits for its key
            # has no fingerprint yet, so its bytes alone show that two copies are one file. Copies
            # with other bytes each keep an entry, since no check tells yet which one will count.
            if waits.fingerprint not in names and waits.entry.sha256 not in listed:
                listed.add(waits.entry.sha256)
                copies.append(waits.entry)
        return sorted(copies, key=lambda copy: copy.name)

    def _files_of(self, folder: FolderKind) -> tuple[dict[Fingerprint, str], list[_WaitingCopy]]:
        """Read the rows of a folder's files, ordered by path.

        One statement reads both kinds of file, so a file that the owner accepts meanwhile shows
        as accepted or as waiting, and never as neither.

        Returns:
            The first name of each accepted file by the file's own fingerprint, and each copy that
            waits.
        """
        held_in = _FOLDER_NAMES[folder]
        rows = self._owner_file.rows(
            'SELECT "state", "path", "fingerprint", "content_sha256",'
            ' length(CAST(COALESCE("blanked_content", "content") AS BLOB)) FROM "received_file"'
            ' WHERE "folder" = ? AND "state" IN (?, ?, ?, ?) ORDER BY "path"',
            (held_in, _ACCEPTED_FILE, *_WAITING_FILE),
        )
        names: dict[Fingerprint, str] = {}
        waiting: list[_WaitingCopy] = []
        for state, path, fingerprint, sha256, size in rows:
            name = str(PurePosixPath(str(path)).relative_to(held_in))
            own = None if fingerprint is None else Fingerprint(str(fingerprint))
            if state == _ACCEPTED_FILE and own is not None:
                names.setdefault(own, name)
            elif sha256 is not None:
                entry = HeldCopy(
                    folder=folder, name=name, size=int(str(size)), sha256=Fingerprint(str(sha256))
                )
                waiting.append(_WaitingCopy(fingerprint=own, entry=entry))
        return names, waiting

    def _accepted_copies(
        self, folder: FolderKind, names: Mapping[Fingerprint, str]
    ) -> list[HeldCopy]:
        """Give the entry of each accepted file, from the file that keeps the accepted bytes."""
        if not names:
            # A computer has no file of kept bytes before its first exchange, so the read would
            # fail there.
            return []
        # The owner keeps a file's bytes before it accepts the file, so an accepted file lacks its
        # row here only once it stopped counting. One row gives the size and the hash, so both
        # describe the same bytes even while the owner rewrites the file.
        rows = self._held_file.rows(
            'SELECT "fingerprint", "content_sha256",'
            ' length(COALESCE("blanked_content", "content")) FROM "held_file"'
        )
        return [
            HeldCopy(
                folder=folder,
                name=names[Fingerprint(str(fingerprint))],
                size=int(str(size)),
                sha256=Fingerprint(str(sha256)),
            )
            for fingerprint, sha256, size in rows
            if fingerprint in names
        ]


class SearchView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read SearchView: Desktop shell. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).
    """

    def names_containing(self, name_part: str, roles: set[Role]) -> list[SearchMatch]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_matches 3.
        """
        raise NotImplementedError


CARD_SEQUENCES: Final = (
    'SELECT s."id", c."id", c."label" FROM "sequence" s'
    ' JOIN "card_medium" m ON m."sequence" = s."id" JOIN "card" c ON c."id" = m."card"'
    ' WHERE m."card" IN (SELECT DISTINCT "card" FROM "card_medium"'
    '  WHERE "sequence" IN (SELECT "value" FROM json_each(?)))'
    ' GROUP BY s."id" ORDER BY m."card", s."captured_at", s."id"'
)
"""The statement that lists the sequences of some cards in the camera's order, over Media's file.

It takes a JSON list of sequences and lists every sequence of their cards, each with its card and
the card's label. ``sequence_codes`` names each one from these rows. Media's note of a medium in
repair and ``SequenceView.rows_of`` both run it, so the two never name one sequence two ways.
"""


def sequence_codes(
    rows: collections.abc.Iterable[tuple[ColumnValue, ...]],
) -> dict[str, str]:
    """Name each sequence by its card's label and its place among the card's sequences (UC-52).

    For example, the 133rd sequence of the card «ST07_R2» is «ST07_R2-0133».

    Args:
        rows: The rows of ``CARD_SEQUENCES``, in its order.

    Returns:
        The code of each sequence, by its identifier.
    """
    named: Counter[str] = Counter()
    codes: dict[str, str] = {}
    for sequence, card, label in rows:
        named[str(card)] += 1
        codes[str(sequence)] = f"{label!s}-{named[str(card)]:04d}"
    return codes


class SequenceView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read SequenceView: Field register; Models and datasets; Publication and
    analysis; Desktop shell. Each method reads the owner's SQLite file, opened read-only, and never
    writes it (D-1038, D-1057).
    """

    def sequences_of(self, card: CardId) -> set[dtos.SequenceView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_card_model_result 4.
        """
        raise NotImplementedError

    def in_scope(self, scope: RetrainingScopeChoice) -> set[dtos.SequenceView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_sequences_without_result 2 and list_existing_results 2.
        """
        raise NotImplementedError

    def unanswered(self) -> set[dtos.SequenceView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_threshold_preview 3.
        """
        raise NotImplementedError

    def scope_media(self, scope: RetrainingScopeChoice) -> set[dtos.SequenceView]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_inference_plan 2.
        """
        raise NotImplementedError

    def sequences_in(self, scope: AnalysisFilters) -> list[Sequence]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_analysis 3, get_detections_over_time 2, get_scope_comparison 2,
        get_scope_comparison 3, get_map_by_metric 3, get_activity_pattern 2, get_species_inventory
        2, list_height_band_metrics 3 and 5 more.
        """
        raise NotImplementedError

    def sequences_of_survey(self, rate_request: RateRequest) -> list[Sequence]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_detection_rate_report 2, get_detection_rate_report_files 2 and
        list_detection_rate_reports 2.
        """
        raise NotImplementedError

    def sequences_of_survey_at_levels(self, rate_request: RateRequest) -> list[Sequence]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_detection_counts_by_level 2.
        """
        raise NotImplementedError

    def of_deployments(self, deployments: set[DeploymentId]) -> set[SequenceId]:
        """List the sequences whose media the deployments hold, whatever their state.

        A partition of a survey, of stations or of deployments covers every sequence of the
        level, whatever its period and filters (UC-06 main.2, D-535). A medium moved to another
        deployment counts where it lies now (UC-14 V3.2). The class diagrams lack the method; the
        planner added it on 18 November 2026 (D-1114).

        Steps that call it: the partition's commands and queries, through Annotation's
        PartitionReads.sequences_of. The Field register calls it too, for the annotation work on a
        deployment (get_deployment, get_active_deployment, get_restore_outcome,
        get_deployment_deletion_warning).

        Args:
            deployments: The deployments of the level.

        Returns:
            The sequences; none for a deployment whose media the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT DISTINCT "sequence" FROM "card_medium"'
            ' WHERE "deployment" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(deployments),),
        )
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def of_cards(self, cards: set[CardId]) -> set[SequenceId]:
        """List the sequences whose media came from some cards (UC-33 E6, UC-52).

        Args:
            cards: The cards.

        Returns:
            The sequences; none for a card that the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT DISTINCT "sequence" FROM "card_medium"'
            ' WHERE "card" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(cards),),
        )
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def cards_of(self, sequences: collections.abc.Set[SequenceId]) -> dict[SequenceId, CardId]:
        """Name the card that the media of each sequence came from.

        The media of a sequence all come from one card, since each card is grouped apart. The
        class diagrams lack the method; the task that lists what an inference run may cover added
        it (D-1114).

        Steps that call it: get_inference_options 6.

        Args:
            sequences: The sequences.

        Returns:
            The card of each; no entry for a sequence without media, which a regrouping replaced
            or whose card this computer has not received.
        """
        rows = self._owner_file.rows(
            'SELECT DISTINCT "sequence", "card" FROM "card_medium"'
            ' WHERE "sequence" IN (SELECT "value" FROM json_each(?))',
            (identifier_list(sequences),),
        )
        return {SequenceId(UUID(str(sequence))): CardId(UUID(str(card))) for sequence, card in rows}

    def code_in_repair(self, record: RecordId, medium: MediaId) -> str | None:
        """Give the code of the sequence of a medium that a record sent to repair (UC-02 E1.2).

        Media notes the code when it handles the record, since a medium of the same card that
        arrives later may change it. The class diagrams lack the method; the change that tells
        the Desktop shell whom each notice concerns added it (D-1114).

        Args:
            record: The record that sent the medium to repair.
            medium: The medium.

        Returns:
            The code, such as «ST07_R2-0133», or None when Media's file holds no such repair.
        """
        rows = self._owner_file.rows(
            "SELECT sequence_code FROM medium_in_repair WHERE record = ? AND medium = ?",
            (to_column(record), to_column(medium)),
        )
        return str(rows[0][0]) if rows else None

    def rows_of(self, sequences: set[SequenceId]) -> dict[SequenceId, SequenceRow]:
        """Read what Consult sequences shows of each sequence: its code, media and import.

        The code names the card's label and the place of the sequence among the card's sequences
        in the camera's order, counting from 1 (UC-52 main.2).

        Steps that call it: get_sequence_listing and get_sequence_view, through Annotation's
        ConsultReads.describe.

        Args:
            sequences: The sequences, each of which the file holds with its media.

        Returns:
            The row of every sequence.

        Raises:
            UnknownIdentifierError: When the file lacks a sequence or its media.
        """
        rows = self._owner_file.rows(
            'SELECT s."id", s."captured_at", s."confidence", m."deployment", m."card",'
            ' m."id", f."file_state", m."time_unrecoverable", m."is_night", f."file_state_reason",'
            ' f."imported_at", f."imported_by" FROM "sequence" s'
            ' JOIN "card_medium" m ON m."sequence" = s."id" JOIN "media" f ON f."id" = m."id"'
            ' WHERE s."id" IN (SELECT "value" FROM json_each(?))'
            ' ORDER BY s."id", m."timestamp", m."id"',
            (identifier_list(sequences),),
        )
        order = self._owner_file.rows(CARD_SEQUENCES, (identifier_list(sequences),))
        found = _sequence_rows(rows, sequence_codes(order))
        missing = sequences - found.keys()
        if missing:
            message = f"no sequence with media has the identifier {min(map(str, missing))}"
            raise UnknownIdentifierError(message)
        return found

    def readings_of(self, sequences: set[SequenceId]) -> dict[SequenceId, SequenceReading]:
        """Read what a partition cuts and leaves out by, for each sequence.

        The partition groups by card, orders by the time of capture and leaves out a sequence
        that is withdrawn or has a medium it cannot show (UC-06 main.2). The first medium gives
        the deployment and the card. The class diagrams lack the method; the planner added it on
        18 November 2026 (D-1114).

        Steps that call it: get_partition_proposal and the other partition queries, through
        Annotation's PartitionReads.facts_of.

        Args:
            sequences: The sequences, each of which the file holds with its media.

        Returns:
            The reading of every sequence.

        Raises:
            UnknownIdentifierError: When the file lacks a sequence or its media, because the
                caller broke the precondition that each exists.
        """
        rows = self._owner_file.rows(
            'SELECT s."id", s."captured_at", s."withdrawn", s."confidence", m."deployment",'
            ' m."card", c."label", f."file_state", m."time_unrecoverable", m."is_night"'
            ' FROM "sequence" s'
            ' JOIN "card_medium" m ON m."sequence" = s."id"'
            ' JOIN "media" f ON f."id" = m."id"'
            ' JOIN "card" c ON c."id" = m."card"'
            ' WHERE s."id" IN (SELECT "value" FROM json_each(?))'
            ' ORDER BY s."id", m."timestamp", m."id"',
            (identifier_list(sequences),),
        )
        readings = _sequence_readings(rows)
        missing = sequences - readings.keys()
        if missing:
            message = f"no sequence with media has the identifier {min(map(str, missing))}"
            raise UnknownIdentifierError(message)
        return readings


GENERALISED_KM: Final = 1
"""About how many kilometres a station's position is rounded to inside PACHA (D-672, D-874)."""
PROTECTED_KM: Final = 11
"""About how many kilometres a protected station's position is rounded to (D-672, D-949)."""

# The stations where the media that carry a species' namings stand now. A medium carries a naming
# when it sat in the sequence at the naming or came there later, and it stands where its latest
# placement says. A naming that a replaced mapping gave holds no longer, so a mark that started now
# would protect nothing with it. Such a naming still counts when it already protected a station,
# which stays protected (D-949) and which the rule page names (UC-37 E5).
# pacha.field_register.station_protection derives the protection by the same rules.
_STATIONS_OF_A_SPECIES: Final = """
WITH RECURSIVE leading(species) AS (
  SELECT ?
  UNION
  SELECT earlier.species
  FROM leading JOIN species_version AS earlier ON earlier.merged_into = leading.species
)
SELECT DISTINCT station.code, station.protected_since IS NOT NULL
FROM species_naming AS naming
JOIN medium_placement AS member ON member.sequence = naming.sequence
JOIN medium_placement AS stay ON stay.medium = member.medium
JOIN deployment ON deployment.id = stay.deployment
JOIN station ON station.id = deployment.station
WHERE naming.species IN (SELECT species FROM leading)
  AND (naming.held_until IS NULL OR naming.protects_from IS NOT NULL)
  AND station.generalised_position IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = member.medium AND later.since <= naming.named_at
      AND (later.since, later.record) > (member.since, member.record)
  )
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = stay.medium
      AND (later.since, later.record) > (stay.since, stay.record)
  )
ORDER BY station.code
"""

# The stations that one more naming would protect. «named» lists the species of the naming and each
# one into which a merge turned it, and «protects» gives the first moment from which a mark of one
# of them makes the naming protect. The naming then protects where the media that carry it stand at
# that moment and wherever they move later. pacha.field_register.station_protection derives the
# protection by the same rules once the naming counts, and a test compares the two.
_STATIONS_OF_A_NAMING: Final = """
WITH RECURSIVE named(species, since) AS (
  SELECT ?1, ''
  UNION
  SELECT later.merged_into, MAX(named.since, later.arrived_at)
  FROM named JOIN species_version AS later ON later.species = named.species
  WHERE later.merged_into IS NOT NULL
),
protects(since) AS (
  SELECT MIN(MAX(?3, named.since, mark.starts))
  FROM named JOIN species_mark AS mark ON mark.species = named.species
  WHERE mark.ends IS NULL OR mark.ends > MAX(?3, named.since, mark.starts)
)
SELECT DISTINCT station.code
FROM protects
JOIN medium_placement AS member ON member.sequence = ?2
JOIN medium_placement AS stay
  ON stay.medium = member.medium AND (stay.since, stay.record) >= (member.since, member.record)
JOIN deployment ON deployment.id = stay.deployment
JOIN station ON station.id = deployment.station
WHERE protects.since IS NOT NULL
  AND station.protected_since IS NULL
  AND station.generalised_position IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = member.medium AND later.since <= ?3
      AND (later.since, later.record) > (member.since, member.record)
  )
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = stay.medium AND later.since <= protects.since
      AND (later.since, later.record) > (stay.since, stay.record)
  )
ORDER BY station.code
"""


class StationView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read StationView: Annotation; Media; Models and datasets; Publication and
    analysis; Synchronisation and membership. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def protected(self) -> frozenset[StationId]:
        """List the stations that a sensitive species protects on this computer (D-949).

        Synchronisation and membership blanks the records that still hold such a station's
        position at about 1 km (UC-10 V8, D-998).

        Returns:
            The protected stations, none on a computer that holds no station yet.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "station" WHERE "protected_since" IS NOT NULL', ()
        )
        return frozenset(StationId(UUID(str(station))) for (station,) in rows)

    def is_protected_at(self, deployment: DeploymentId) -> bool:
        """Tell whether the station of a deployment is protected on this computer (D-949).

        The contract of get_media_move_result reads the station's protection, and no diagram gives
        the read a method. Media knows the deployment and not its station, so the read takes the
        deployment (D-1114). Media calls it through ChangeViews.station_protected.

        Args:
            deployment: The deployment, which the Field register holds.

        Returns:
            True once the station has a protection date.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment. A plain False would
                say that nothing protects the place.
        """
        rows = self._owner_file.rows(
            'SELECT s."protected_since" IS NOT NULL FROM "deployment" d'
            ' JOIN "station" s ON s."id" = d."station" WHERE d."id" = ?',
            (str(deployment),),
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        return bool(rows[0][0])

    def positions_under(self, species: SpeciesId) -> list[StationPositionChange]:
        """List the stations that a species would protect if its mark as sensitive started now.

        The stations are those where a medium stands now whose sequence an answer, a guess or a
        mapping gave the species, or a species that a merge turned into it (D-949, UC-28 V4.2,
        UC-43 V3.2). A mapping's naming that a later mapping ended counts only when it already
        protected a station. A station without a position shows none to anyone, so it stays out.

        Steps that call it: get_rule_preview 4.

        Args:
            species: The species.

        Returns:
            Each station by its code, in the order of the codes, with the precision of its position
            inside PACHA now, about 1 or 11 km, and under the mark, always about 11 km.
        """
        rows = self._owner_file.rows(_STATIONS_OF_A_SPECIES, (str(species),))
        return [
            StationPositionChange(
                station=str(code),
                from_km=PROTECTED_KM if protected else GENERALISED_KM,
                to_km=PROTECTED_KM,
            )
            for code, protected in rows
        ]

    def positions_if_named(
        self, species: SpeciesId, sequence: SequenceId, named_at: dt.datetime
    ) -> list[StationPositionChange]:
        """List the stations that an answer which does not count would protect if it counted.

        The Field register keeps no species of an answer that the arrival check refused. Once a
        coordinator counts the answer, a sensitive species that it names protects the station of its
        sequence (D-949, CE-7). Her preview names that station first. The class diagrams lack the
        method (D-1114).

        Args:
            species: The species that the answer names.
            sequence: The sequence that it answers.
            named_at: When its author gave it, from which the species is named.

        Returns:
            Each station that nothing protects yet, by its code, from about 1 km to about 11 km;
            none for a species without a mark that lasts at that moment or comes later.
        """
        rows = self._owner_file.rows(
            _STATIONS_OF_A_NAMING,
            (str(species), str(sequence), to_column(named_at)),
        )
        return [
            StationPositionChange(station=str(code), from_km=GENERALISED_KM, to_km=PROTECTED_KM)
            for (code,) in rows
        ]

    def find_stations(self, scope: RetrainingScopeChoice) -> "set[StationView]":
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_preview 3.
        """
        raise NotImplementedError

    def localities_of(self, version: DatasetVersionId) -> list[StationPart]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_dataset_version_listing 3.6 and
        list_dataset_versions_no_longer_in_use 3.6.
        """
        raise NotImplementedError

    def find_station(self, code: str) -> StationId | None:
        """Give the station with a code, which a card folder's name carries (UC-14 V9.2).

        The code must match as the register writes it, since the register gives every station
        a code that no other station holds, such as ST41-2 beside ST41. The class diagrams lack
        the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it: get_archive_proposal, get_folder_station and import_archive, through
        Media's CardVisits.find_station.

        Args:
            code: The station's code, such as ``ST03``.

        Returns:
            The station, or None when no station has the code.
        """
        rows = self._owner_file.rows(
            'SELECT "id" FROM "station" WHERE "code" = ? ORDER BY "id" LIMIT 1', (code,)
        )
        return None if not rows else StationId(UUID(str(rows[0][0])))

    def protected_codes(self) -> tuple[tuple[StationId, str], ...]:
        """List the protected stations, each with the random code that replaces its position.

        Publication and analysis reads it before a retry of a stopped export (UC-11 E6.2).

        Returns:
            The stations with their codes, in the order of the stations' identifiers.
        """
        rows = self._owner_file.rows(
            'SELECT "id", "random_code" FROM "station" WHERE "protected_since" IS NOT NULL'
            ' ORDER BY "id"'
        )
        return tuple((StationId(UUID(str(station))), str(code)) for station, code in rows)


class StorageAccountView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read StorageAccountView: Desktop shell; Models and datasets;
    Synchronisation and membership. Each method reads the owner's SQLite file, opened read-only, and
    never writes it (D-1038, D-1057).
    """

    def __init__(
        self,
        owner_file: OwnerFile,
        people: "PeopleView",
        folders_of: Callable[[collections.abc.Set[Role]], collections.abc.Set[FolderKind]],
    ) -> None:
        """Keep the people and the rule that gives each role its folders.

        Args:
            owner_file: The file of Synchronisation and membership.
            people: The view of the roles in force.
            folders_of: The folders that a set of roles holds (D-354, D-955). Synchronisation and
                membership owns the table, so the composition hands it to the view.
        """
        super().__init__(owner_file)
        self._people = people
        self._folders_of = folders_of

    def folders_opened(self, member: PersonId) -> set[FolderKind]:
        """Name the folders that a person's storage account opens (D-955).

        Steps that call it: get_job_kit_refusal 2 and get_inference_plan.

        Args:
            member: The person.

        Returns:
            The folders of the person's roles in force; none for a person without a role.
        """
        return set(self._folders_of(self._people.roles_in_force(member)))


class SurveyView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read SurveyView: Annotation; Media; Models and datasets; Publication and
    analysis. Each method reads the owner's SQLite file, opened read-only, and never writes it
    (D-1038, D-1057).
    """

    def station_code(self, sequence: SequenceId) -> str:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_answered_doubts 3.2 and list_unreplied_final_doubts 3.2.
        """
        raise NotImplementedError

    def name_of(self, survey: SurveyId | None) -> str:
        """Give the name of a survey.

        Steps that call it: list_inference_runs 3.7.

        Args:
            survey: A survey that the Field register holds.

        Returns:
            Its name.

        Raises:
            UnknownIdentifierError: When the register holds no such survey, or none is named.
        """
        rows = self._owner_file.rows(
            'SELECT "name" FROM "survey" WHERE "id" = ?', (to_column(survey),)
        )
        if not rows:
            message = f"the Field register holds no survey {survey}"
            raise UnknownIdentifierError(message)
        ((name,),) = rows
        return str(name)

    def get_deployments(self, survey: SurveyId) -> set[DeploymentId]:
        """List the deployments that a survey groups, deleted ones left out.

        A partition of a survey covers every sequence of these deployments, whatever its period
        and filters (UC-06 main.2, D-535).

        Steps that call it: list_imports 2, and the partition's commands and queries through
        Annotation's PartitionReads.sequences_of.

        Args:
            survey: The survey.

        Returns:
            The deployments; none for a survey that the file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT sd."deployment" FROM "survey_deployments" sd'
            ' JOIN "deployment" d ON d."id" = sd."deployment"'
            ' WHERE sd."survey" = ? AND d."deleted_at" IS NULL',
            (to_column(survey),),
        )
        return {DeploymentId(UUID(str(deployment))) for (deployment,) in rows}

    def code_of(self, survey: SurveyId) -> str:
        """Give a survey's code, which starts the readable code of each batch cut from it (D-348).

        The class diagrams lack the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it: accept_partition, through Annotation's PartitionReads.survey_code.

        Args:
            survey: The survey, which the file holds.

        Returns:
            The code, such as ``S26``.

        Raises:
            UnknownIdentifierError: When the file lacks the survey, because the caller broke the
                precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT "code" FROM "survey" WHERE "id" = ?', (to_column(survey),)
        )
        if not rows:
            message = f"no survey {survey} exists in this organisation"
            raise UnknownIdentifierError(message)
        (code,) = rows[0]
        return str(code)

    def survey_name_of(self, deployment: DeploymentId) -> str | None:
        """Give the name of a survey that groups a deployment, so a coordinator knows it.

        A deployment belongs to several surveys or to none (A2), and the screens that show it
        name one survey. The read gives the first in alphabetical order, with case and accents
        ignored, of the surveys that no coordinator deleted, so every computer shows the same one
        (MV3 in docs/design/media.md). The class diagrams lack the method; the task that served
        Media's reads added it (D-1114).

        Steps that call it: get_archive_proposal and list_files_in_other_deployment 4, through
        Media's CardVisits.survey_name_of.

        Args:
            deployment: The deployment, which the Field register holds.

        Returns:
            The survey's name, such as ``Monitoring 2026``, or None when no survey groups the
            deployment.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT d."id", s."name", s."id" FROM "deployment" d'
            ' LEFT JOIN "survey_deployments" sd ON sd."deployment" = d."id"'
            ' LEFT JOIN "survey" s ON s."id" = sd."survey" AND s."deleted_at" IS NULL'
            ' WHERE d."id" = ?',
            (to_column(deployment),),
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        named = [(str(name), str(survey)) for _, name, survey in rows if name is not None]
        if not named:
            return None
        # SQLite compares code points, which puts every capital before every lower-case letter and
        # «Ámbito» after «Bosque», so Python sorts the names alphabetically (MV3 in
        # docs/design/media.md). The name as written, then the identifier, break a tie, so every
        # computer picks the same survey.
        first = min(named, key=lambda pair: (alphabetical_key(pair[0]), *pair))
        return first[0]

    def exist(self, filters: AnalysisFilters) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_opened_view 3.
        """
        raise NotImplementedError


class SyncView(ReadOnlyView):
    """A read-only view of Synchronisation and membership's file, which gives no read yet.

    The backup of the record files is to read here whether the last exchange left the list of
    those files up to date (HC14 in docs/design/synchronisation-and-membership.md). No read tells
    which media the cloud store holds, since each computer notes only its own uploads, so Media
    answers that from its own rows (D-1114; row RQ8 in docs/design/media.md).
    """


class TaskView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read TaskView: Desktop shell; Media; Models and datasets. Each method
    reads the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def holder_of_hardware(self) -> HardwareHolder | None:
        """Reads data that another module offers through this read-only view.

        Steps that call it: start_training_run 2, cancel_training_run 8, start_experiment_series 4,
        start_evaluation 4, cancel_evaluation 6, recompute_proposals 5, start_inference_run 4,
        cancel_inference_run 7 and 1 more.
        """
        raise NotImplementedError

    def next_queued(self) -> QueuedTask | None:
        """Reads data that another module offers through this read-only view.

        Steps that call it: cancel_training_run 10, cancel_evaluation 8 and cancel_inference_run 9.
        """
        raise NotImplementedError

    def progress_of(self, evaluation: EvaluationId) -> float | None:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_evaluation_status 3.1.
        """
        raise NotImplementedError

    def hardware_and_speed(self) -> HardwareFigures:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_training_run_check 3.
        """
        raise NotImplementedError

    def task_of(self, run: RunId) -> TaskInfo:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_latest_training_run 3.1, get_training_run 2.1, list_training_runs
        3.1, get_inference_run 2.1 and list_active_inference_runs 3.1.
        """
        raise NotImplementedError

    def computer_of(self, run: RunId) -> str | None:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_training_run_report 2.2 and get_interrupted_run_view 2.1.
        """
        raise NotImplementedError

    def estimated_end_of(self, run: RunId) -> dt.datetime | None:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_training_progress 2.1.
        """
        raise NotImplementedError

    def queue_position_of(self, run: RunId) -> QueuePosition:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_queue_position 3.
        """
        raise NotImplementedError

    def gpu_and_speed(self) -> HardwareFigures:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_evaluation_options 3.
        """
        raise NotImplementedError

    def estimated_duration_of(self, evaluation: EvaluationId) -> dt.timedelta:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_latest_evaluation 3.1 and get_evaluation_summary 2.1.
        """
        raise NotImplementedError

    def place_and_progress_of(self, evaluation: EvaluationId) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_evaluations 4.4.
        """
        raise NotImplementedError

    def progress_and_computer_of(self, run: RunId) -> tuple[object, ...]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: list_inference_runs 3.3.
        """
        raise NotImplementedError

    def import_task_of(self, card: CardId | str | ArchiveSource) -> TaskId:
        """Give the task of the latest import of a card or an archive on this computer (UC-50).

        A card's import names its card when its task joins the list. An archive's import names
        its archive then, and each card as its copy starts, so a card of an archive gives the
        archive's task (UC-14 V9.4). A card or an archive imported twice gives the task of the
        later import (UC-14 V1, V10.2).

        Steps that call it: get_card_import_result 6 and get_archive_import_result 4.

        Args:
            card: The card, by its identifier or by its label, such as ST03_R1, which names
                the same card on every computer; or an archive, by its location and top folder.

        Returns:
            The task.

        Raises:
            UnknownIdentifierError: When no import on this computer names the card or the
                archive.
            ValueError: When the label is no folder name, such as a drive root.
        """
        task, _ = self._latest_import(card)
        return task

    def import_started_at(self, card: CardId | str) -> dt.datetime:
        """Give when the latest import of a card on this computer started, an archive's included.

        An import starts when its task joins the list, before it records any file (QA-9), so
        Media counts from then the files that the import recorded or copied again (UC-14 V1.3).
        The class diagrams lack the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it, through Media's ChangeViews.import_started_at: get_card_import_result,
        for the counts of MQ16 in docs/design/media.md; list_changed_sequences, for MQ9; and
        get_archive_import_result, which shows only the cards that an import here names (MQ20).

        Args:
            card: The card, by its identifier or by its label, such as ST03_R1.

        Returns:
            The start, by PACHA's trusted time (D-371).

        Raises:
            UnknownIdentifierError: When no import on this computer names the card.
            ValueError: When the label is no folder name, such as a drive root.
        """
        _, started = self._latest_import(card)
        return started

    def _latest_import(self, subject: CardId | str | ArchiveSource) -> tuple[TaskId, dt.datetime]:
        """Find the latest import task that names a card or an archive, and when it started."""
        named: ArchiveId | CardId
        if isinstance(subject, ArchiveSource):
            named, what = archive_named(subject), f"the archive {subject.top_folder}"
        else:
            named = card_named(subject) if isinstance(subject, str) else subject
            what = f"the card {subject}"
        rows = self._owner_file.rows(
            'SELECT t."id", t."started_at" FROM "background_task" AS t'
            ' JOIN "task_works_on" AS w ON w."task" = t."id"'
            ' WHERE t."kind" IN (?, ?) AND w."works_on" = ?'
            ' ORDER BY t."started_at" DESC, t."id" DESC LIMIT 1',
            (TaskKind.IMPORT.value, TaskKind.ARCHIVE_IMPORT.value, to_column(named)),
        )
        if not rows:
            message = f"this computer lists no import of {what}"
            raise UnknownIdentifierError(message)
        ((task, started),) = rows
        # The column admits no NULL, so from_column gives the time that the hint names.
        return (
            TaskId(UUID(str(task))),
            cast("dt.datetime", from_column(dt.datetime, started)),
        )

    def standing_of(self, task: TaskId) -> tuple[TaskKind, TaskState] | None:
        """Give what a task of the list of background work is, and where it stands.

        Steps that call it: restart_photo_transfer 1.

        Args:
            task: The task.

        Returns:
            Its kind and its state, or None when this computer's list holds no such task.
        """
        rows = self._owner_file.rows(
            'SELECT "kind", "state" FROM "background_task" WHERE "id" = ?', (to_column(task),)
        )
        return (TaskKind(str(rows[0][0])), TaskState(str(rows[0][1]))) if rows else None

    def waits_or_runs(self, task: TaskId) -> bool:
        """Tell whether a task of the list waits or runs, as the list shows it.

        A restart's recovery and a person's command write the new state in ``task_change`` and
        leave the row of ``background_task``, so the change comes first, as in ``last_long_run``
        (UC-50 V1, V3). A task that is Stopping still runs until its module stops it.

        Steps that call it: get_inference_plan 3.

        Args:
            task: The task.

        Returns:
            True for a task that is Queued, Running or Stopping; False for any other task and for
            one that the list lacks.
        """
        rows = self._owner_file.rows(
            "SELECT 1 FROM background_task AS t"
            " LEFT JOIN task_change AS c ON c.task = t.id"
            " WHERE t.id = ? AND coalesce(c.state, t.state) IN (?, ?, ?)",
            (
                to_column(task),
                TaskState.QUEUED.value,
                TaskState.RUNNING.value,
                TaskState.STOPPING.value,
            ),
        )
        return bool(rows)

    def last_long_run(self) -> TaskId | None:
        """Give the task that a new long run would wait behind (D-255, D-1079).

        Waiting long runs keep their order of arrival, so the latest one is last. Without a
        waiting one, the run that holds the hardware is last (S7 of D-1061).

        Steps that call it: get_inference_plan 3.

        Returns:
            The task, or None when a new long run would start at once.
        """
        rows = self._owner_file.rows(
            "SELECT t.id FROM background_task AS t"
            " LEFT JOIN task_change AS c ON c.task = t.id"
            " WHERE t.hardware = ?1 AND coalesce(c.state, t.state) IN (?2, ?3, ?4)"
            " ORDER BY coalesce(c.state, t.state) = ?2 DESC, t.started_at DESC, t.id DESC LIMIT 1",
            (
                HardwareUse.LONG_RUN.value,
                TaskState.QUEUED.value,
                TaskState.RUNNING.value,
                TaskState.STOPPING.value,
            ),
        )
        return TaskId(UUID(str(rows[0][0]))) if rows else None

    def report_of(self, task: TaskId) -> tuple[Progress, dt.datetime] | None:
        """Give how far a task got and when its module last reported it.

        Steps that call it: get_inference_run 2 and list_inference_runs 3.

        Args:
            task: The task.

        Returns:
            The progress and the time of the report, or None when the list holds no report of
            the task.
        """
        rows = self._owner_file.rows(
            "SELECT units_done, units_total, elapsed, reported_at FROM progress_record"
            " WHERE id = ?",
            (to_column(task),),
        )
        if not rows:
            return None
        done, total, elapsed, reported = rows[0]
        progress = Progress(
            int(str(done)),
            None if total is None else int(str(total)),
            cast("dt.timedelta", from_column(dt.timedelta, elapsed)),
        )
        return progress, cast("dt.datetime", from_column(dt.datetime, reported))

    def unfinished_downloads(self) -> list[ListedDownload]:
        """Give each download of this computer's list that has not finished and names its work.

        Media brings the photos of a take in a download that names the take, so it goes on with
        the same task after an outage and leaves a cancelled one stopped (UC-50 V1, V3). The
        download of a new version names nothing, so it stays out. The class diagrams lack the
        method, which task M-RUN added (D-1114).

        Steps that call it, through Media's CardWork.unfinished_downloads: AssignmentMedia.start.

        Returns:
            The downloads in the order they started, with the state that Media last reported.
        """
        rows = self._owner_file.rows(
            'SELECT t."id", w."works_on", t."state" FROM "background_task" AS t'
            ' JOIN "task_works_on" AS w ON w."task" = t."id"'
            ' WHERE t."kind" = ? AND t."state" <> ? ORDER BY t."started_at", t."id"',
            (TaskKind.DOWNLOAD.value, TaskState.FINISHED.value),
        )
        return [
            ListedDownload(
                task=TaskId(UUID(str(task))),
                works_on=UUID(str(works_on)),
                state=TaskState(str(state)),
            )
            for task, works_on, state in rows
        ]

    def freeing_of(self, this_computer: ComputerKeyId) -> FreeingProgress:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_free_space_result 2.
        """
        raise NotImplementedError


class TaxonomicGroupView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read TaxonomicGroupView: Synchronisation and membership. Each method reads
    the owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """


class TimeLimitView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read TimeLimitView: Annotation. Each method reads the owner's SQLite file,
    opened read-only, and never writes it (D-1038, D-1057).

    A specialist's grant gives days only while it is in force at the trusted time, as it gives her
    the role (D-278).
    """

    def __init__(self, owner_file: OwnerFile, clock: TrustedClock) -> None:
        """Keep Synchronisation's file and the clock that dates a reading of a dated grant.

        Args:
            owner_file: The file of Synchronisation and membership, which owns the grants.
            clock: The time that PACHA trusts, which the core already holds (D-371).
        """
        super().__init__(owner_file)
        self._clock = clock

    def get_escalation_days(self, holder: PersonId | None) -> int | None:
        """Read the days that a specialist's role grant gives her to answer an escalation.

        Only a specialist's grant carries a time limit for escalations (D-270). An expert, and a
        person who is named to nobody, receive an escalation with no limit.

        Steps that call it: escalate_fields 6.

        Args:
            holder: The person who receives the escalation, or None when nobody does.

        Returns:
            The days of her latest specialist grant that is in force at the trusted time, or None
            when she holds no such grant or that grant names no days.

        Raises:
            TimeSourceError: When she holds a specialist grant with an end date and the clock states
                no time; the error is the clock's own, and the local API answers 503.
        """
        if holder is None:
            return None
        rows = self._owner_file.rows(
            'SELECT "escalation_days", "validity", "removed_at" FROM "role_grant"'
            ' WHERE "person" = ? AND "role" = ? ORDER BY "id" DESC',
            (to_column(holder), Role.SPECIALIST.value),
        )
        # The clock states one time for the whole reading, so it is asked at most once.
        now = cache(self._clock.now)
        for days, validity_column, removed_column in rows:
            if _in_force(validity_column, removed_column, now):
                return None if days is None else int(str(days))
        return None


class VerdictView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read VerdictView: Annotation; Models and datasets. Each method reads the
    owner's SQLite file, opened read-only, and never writes it (D-1038, D-1057).
    """

    def get_verdict(self, take: RecordId) -> Verdict:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_take_result 3, get_batch_change_result 3 and get_partition_result 3.
        """
        raise NotImplementedError

    def verdict_of(self, deletion: RemovalRecord) -> Verdict:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_weights_deletion 3.
        """
        raise NotImplementedError


class VisitView(ReadOnlyView):
    """A read-only view of the data that another module owns.

    The following modules read VisitView: Media. Each method reads the owner's SQLite file, opened
    read-only, and never writes it (D-1038, D-1057).
    """

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Give a visit with its deployment, the deployment's camera, state and station code.

        Steps that call it: import_card 2 and get_time_correction_result 4.

        Args:
            visit: The visit, which the Field register holds (UC-14 main.2).

        Returns:
            The visit, such as the retrieval of CAM 205 at ST07 that took a card out.

        Raises:
            UnknownIdentifierError: When the file holds no such visit, because the caller broke
                the precondition that the visit exists.
        """
        rows = self._owner_file.named_rows(_CARD_VISITS + ' WHERE v."id" = ?', (to_column(visit),))
        if not rows:
            message = f"the Field register holds no visit {visit}"
            raise UnknownIdentifierError(message)
        return copy_of(CardVisit, rows[0])

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Give the visit that took a card out in a deployment, which a move of media reads.

        The class diagrams return a VisitId. The field team's entry may arrive after the move, so
        the read gives None while the deployment holds no such visit (MC4 in
        docs/design/media.md).

        Steps that call it: move_media 4.

        Args:
            deployment: The deployment that the card moves to, which the Field register holds.
            card: The card.

        Returns:
            The visit, the earliest when two name the card, or None while none names it.

        Raises:
            UnknownIdentifierError: When the file holds no such deployment, because the caller
                broke the precondition that it exists.
        """
        rows = self._owner_file.rows(
            'SELECT d."id", v."id" FROM "deployment" d LEFT JOIN "visit" v'
            ' ON v."deployment" = d."id" AND v."card_taken_out" = ?'
            ' WHERE d."id" = ? ORDER BY v."moment", v."id" LIMIT 1',
            (to_column(card), to_column(deployment)),
        )
        if not rows:
            raise UnknownIdentifierError(_no_deployment(deployment))
        (_, visit) = rows[0]
        return None if visit is None else VisitId(UUID(str(visit)))

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Give every visit of a deployment, with its answers on the camera's clock, in time order.

        The answers are whether the team found the clock wrong and the camera's time before the
        correction, which tell an import how far the clock had drifted (D-1036).

        Steps that call it: correct_clock 4 and get_clock_check 4. The import of a card reads
        it too, for its clock readings (UC-14 E4, E19).

        Args:
            deployment: The deployment.

        Returns:
            The visits by their moment, two of the same moment by identifier; none for a
            deployment that the file lacks.
        """
        rows = self._owner_file.named_rows(_VISITS_OF_DEPLOYMENT, (to_column(deployment),))
        return [copy_of(Visit, row) for row in rows]

    def get_visits_by_id(self, deployment: DeploymentId) -> dict[VisitId, Visit]:
        """Give every visit of a deployment by its identifier, in time order.

        The view's Visit carries no identifier, and an import names each visit whose clock it
        reads (MQ1 in docs/design/media.md). The class diagrams lack the method; the task that
        served Media's reads added it (D-1114).

        Steps that call it, through Media's CardVisits.get_visits_by_id:
        get_arrival_photo_question, and get_card_import_preview and get_clock_check, which read
        the clock on arrival.

        Args:
            deployment: The deployment.

        Returns:
            The visits by their identifiers, ordered as get_visits orders them; none for a
            deployment that the file lacks.
        """
        rows = self._owner_file.named_rows(_VISITS_OF_DEPLOYMENT, (to_column(deployment),))
        return {VisitId(UUID(str(row["id"]))): copy_of(Visit, row) for row in rows}

    def find_visits(self, station: StationId, first_photo_time: dt.datetime) -> list[CardVisit]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_card_import_preview 3 and get_archive_proposal 3.
        """
        raise NotImplementedError

    def find_visits_without_answer(self, card_folder: str) -> list[Visit]:
        """Reads data that another module offers through this read-only view.

        Steps that call it: get_arrival_photo_question 2.
        """
        raise NotImplementedError

    def find_card_visits(
        self, station: StationId | None, deployment: DeploymentId | None
    ) -> list[CardVisit]:
        """Give the visits that may have taken a card out, for the import to pick the one that did.

        The class diagrams give find_visits, which takes the card's first photo's time. Media
        reads that time in each visit's own UTC offset, so it picks the visit itself, and this
        method gives the candidates (MQ1 and MQ2 in docs/design/media.md, D-1114). A deployment
        that a coordinator deleted holds no card, so its visits stay out (D-390).

        Steps that call it, through Media's CardVisits.find_visits: get_card_import_preview 3 and
        get_archive_proposal 3, as in the class diagrams. Five more call it at no step that the
        class diagrams name: get_arrival_photo_question, get_clock_check,
        get_time_correction_result, import_archive and list_files_outside_period.

        Args:
            station: The station that the folder's name matches, or None.
            deployment: The deployment that the coordinator named, or None.

        Returns:
            The visits at the station when one is given, else those of the deployment, else
            those of every deployment, each in time order; two of one moment by identifier.
        """
        parameters: tuple[ColumnValue, ...] = ()
        if station is not None:
            query, parameters = _CARD_VISITS_AT_STATION, (to_column(station),)
        elif deployment is not None:
            query, parameters = _CARD_VISITS_OF_DEPLOYMENT, (to_column(deployment),)
        else:
            query = _CARD_VISITS_ANYWHERE
        rows = self._owner_file.named_rows(query, parameters)
        return [copy_of(CardVisit, row) for row in rows]

    def entry_control_photos(self, deployment: DeploymentId) -> list[ControlPhotoOffer]:
        """Give one offer per control photo that an entry of the deployment's visits attaches.

        A coordinator gives each offer's real time from the field form (UC-14 E4.1), and a visit
        with such a photo took its control photos with a phone (D-1094). The register keeps no
        file name and no time of an entry's photo until a card's import links its medium, so the
        offer names the medium once linked and the photo's identifier before. The offer shows the
        camera's time, because the catalog defines time_shown as the time that the camera wrote
        and the clock check compares it with the real time. Until someone reads the photographed
        screen, the offer shows the visit's time (MV1 in docs/design/media.md). The class diagrams
        lack the method; the planner added it on 18 November 2026 (D-1114).

        Steps that call it, through Media's CardVisits.entry_control_photos:
        get_arrival_photo_question, and get_card_import_preview and get_clock_check, which read
        the clock on arrival; get_clock_check also lists the offers.

        Args:
            deployment: The deployment.

        Returns:
            The offers, in the order of their visits' moments; none for a deployment that the
            file lacks.
        """
        rows = self._owner_file.rows(
            'SELECT c."id", c."medium", c."camera_time", v."id", v."moment"'
            ' FROM "control_photo" c JOIN "visit" v ON v."id" = c."visit"'
            ' WHERE v."deployment" = ? AND c."source" = ?'
            ' ORDER BY v."moment", v."id", c."id"',
            (to_column(deployment), to_column(ControlPhotoSource.VISIT_ENTRY)),
        )
        return [
            ControlPhotoOffer(
                control_photo=str(photo) if medium is None else MediaId(UUID(str(medium))),
                source=ControlPhotoSource.VISIT_ENTRY,
                visit=VisitId(UUID(str(visit))),
                time_shown=dt.datetime.fromisoformat(str(moment if camera is None else camera)),
            )
            for photo, medium, camera, visit, moment in rows
        ]


def _deployment_readings(
    rows: collections.abc.Iterable[tuple[ColumnValue, ...]],
) -> dict[DeploymentId, DeploymentReading]:
    """Gather the rows of each deployment, one per survey in the order of preference."""
    places: dict[DeploymentId, tuple[ColumnValue, ...]] = {}
    surveys: dict[DeploymentId, list[GroupingSurvey]] = {}
    for deployment, *place, survey, period, deleted in rows:
        key = DeploymentId(UUID(str(deployment)))
        places.setdefault(key, tuple(place))
        groupings = surveys.setdefault(key, [])
        # A coordinator may leave a deployment out of every survey (D-611, D-785),
        # and the outer join then gives it one row without a survey.
        if survey is not None:
            days = json.loads(str(period))
            groupings.append(
                GroupingSurvey(
                    survey=SurveyId(UUID(str(survey))),
                    starts=dt.date.fromisoformat(days["start"]),
                    ends=None if days["end"] is None else dt.date.fromisoformat(days["end"]),
                    deleted=bool(deleted),
                )
            )
    return {
        deployment: DeploymentReading(
            surveys=tuple(surveys[deployment]),
            station=StationId(UUID(str(station))),
            station_code=str(code),
            camera=CameraId(UUID(str(camera))),
            utc_offset=dt.timedelta(microseconds=int(str(offset))),
        )
        for deployment, (station, code, camera, offset) in places.items()
    }


def _height_to_a_hundred_metres(altitude: float) -> float:
    """Round an altitude to the nearest 100 m, a half rounding up (UC-52 step 4, D-874).

    Python's ``round`` takes a half to the even hundred, so it would give 2600 m for 2650 m and
    2800 m for 2750 m. Every half must round up instead.
    """
    return math.floor(altitude / 100 + 0.5) * 100.0


def _sequence_rows(
    rows: collections.abc.Iterable[tuple[ColumnValue, ...]], codes: Mapping[str, str]
) -> dict[SequenceId, SequenceRow]:
    """Gather the rows of each sequence, one per medium in time order, into its row."""
    media: dict[SequenceId, list[MediumRow]] = {}
    first: dict[SequenceId, tuple[ColumnValue, ...]] = {}
    for row in rows:
        sequence = SequenceId(UUID(str(row[0])))
        first.setdefault(sequence, row)
        unrecoverable, night, reason = row[7:10]
        media.setdefault(sequence, []).append(
            MediumRow(
                medium=MediaId(UUID(str(row[5]))),
                state=FileState(str(row[6])),
                is_night=None if unrecoverable or night is None else bool(night),
                erase_reason=None if reason is None else str(reason),
            )
        )
    return {
        sequence: SequenceRow(
            sequence=sequence,
            code=codes[str(sequence)],
            deployment=DeploymentId(UUID(str(deployment))),
            card=CardId(UUID(str(card))),
            captured_at=dt.datetime.fromisoformat(str(captured_at)),
            confidence=None if confidence is None else float(str(confidence)),
            media=tuple(media[sequence]),
            imported_at=dt.datetime.fromisoformat(str(imported_at)),
            imported_by=PersonId(UUID(str(imported_by))),
        )
        for sequence, (
            _,
            captured_at,
            confidence,
            deployment,
            card,
            _medium,
            _state,
            _unrecoverable,
            _night,
            _reason,
            imported_at,
            imported_by,
        ) in first.items()
    }


def _sequence_readings(
    rows: collections.abc.Iterable[tuple[ColumnValue, ...]],
) -> dict[SequenceId, SequenceReading]:
    """Gather the rows of each sequence, one per medium in time order, into its reading."""
    media: dict[SequenceId, list[MediumReading]] = {}
    first: dict[SequenceId, tuple[ColumnValue, ...]] = {}
    for row in rows:
        sequence = SequenceId(UUID(str(row[0])))
        first.setdefault(sequence, row)
        state, unrecoverable, night = row[7:]
        # A time that cannot be rebuilt says nothing of day or night (D-981, D-986).
        is_night = None if unrecoverable or night is None else bool(night)
        media.setdefault(sequence, []).append(
            MediumReading(state=FileState(str(state)), is_night=is_night)
        )
    return {
        sequence: SequenceReading(
            sequence=sequence,
            deployment=DeploymentId(UUID(str(deployment))),
            card=CardId(UUID(str(card))),
            card_label=str(label),
            captured_at=dt.datetime.fromisoformat(str(captured_at)),
            media=tuple(media[sequence]),
            withdrawn=bool(withdrawn),
            confidence=None if confidence is None else float(str(confidence)),
        )
        for sequence, (_, captured_at, withdrawn, confidence, deployment, card, label, *_) in (
            first.items()
        )
    }


def _in_force(
    validity_column: object, removed_column: object, now: Callable[[], dt.datetime]
) -> bool:
    """Tell whether a grant counts at the trusted time, reading the clock only when it must.

    Args:
        validity_column: The grant's first and last instants, as the column keeps them.
        removed_column: The instant of the grant's removal, or None.
        now: Gives the trusted time, which only a grant with an end date that no removal ended
            asks for.

    Returns:
        True when ``role_grant_at`` finds the grant in force.
    """
    validity = _instants_of(str(validity_column))
    removed_at = None if removed_column is None else _instant_of(removed_column)
    if validity.end is not None and removed_at is None:
        at = now()
    else:
        # An open or a removed grant keeps its state after its start and its removal. Both
        # instants came from the trusted clock before their records reached this file, so the
        # view reads the grant at the later of the two, and a person whose grants stay open needs
        # no time source (D-371).
        at = validity.start if removed_at is None else max(validity.start, removed_at)
    return role_grant_at(validity, removed_at, at).in_force


def _instants_of(column: str) -> Interval[dt.datetime]:
    """Read an interval of instants in the form that ``files.to_column`` writes it."""
    span = json.loads(column)
    end = span["end"]
    return Interval(_instant_of(span["start"]), None if end is None else _instant_of(end))


def _instant_of(column: object) -> dt.datetime:
    """Read an instant in the form that ``files.to_column`` writes it, in UTC."""
    return dt.datetime.fromisoformat(str(column))


def deployments_of_scope(
    scope: PartitionScope, surveys: SurveyView, deployments: DeploymentView
) -> set[DeploymentId]:
    """Give the deployments of a survey, stations or deployments level of a partition.

    Annotation's partition and Media's list of unverified sequences read the same level, so one
    rule serves both (UC-06 main.1, E5.1).

    Args:
        scope: The level.
        surveys: The Field register's view of the surveys.
        deployments: The Field register's view of the deployments.

    Returns:
        The deployments; a deleted one covers nothing.

    Raises:
        InvalidInputError: When a survey level names no survey, which the screen assures.
    """
    if scope.level is ScopeLevel.SURVEY:
        if scope.survey is None:
            field, problem = "scope", "a level of a survey names its survey"
            raise InvalidInputError(field, problem)
        return surveys.get_deployments(scope.survey)
    if scope.level is ScopeLevel.STATIONS:
        at_stations = deployments.deployments_at(set(scope.stations))
        if scope.survey is None:
            return at_stations
        # A station hosts the deployments of several surveys over the years, and the
        # coordinator asked for the stations of one of them (UC-06 main.1).
        return at_stations & surveys.get_deployments(scope.survey)
    return deployments.live_among(set(scope.deployments))
