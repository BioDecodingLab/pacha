"""The operations of the Field register, one method of FieldRegister each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import dataclasses
import datetime as dt
import enum
import hashlib
import itertools
import json
import uuid
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Final

import peewee

from pacha.field_register.bodies import NotesAnswerBody, ReferenceDistanceBody, plain_body
from pacha.field_register.camera_views import (
    code_only_place,
    free_identifier_like,
    names_disagree,
    registration_outcome,
    standing_last,
    state_after_undo,
    station_place,
)
from pacha.field_register.deployment_views import (
    camera_settings_of,
    detection_geometry_of,
    effort_exclusions,
    generalised_place,
    group_of,
    nights_between_not_counted,
    period_gone_with_camera,
    reopen_offered,
    restore_conflict_list,
    undo_changes,
)
from pacha.field_register.domain import (
    Camera,
    CameraEvent,
    CameraMake,
    CameraMakeId,
    CameraModel,
    CameraModelId,
    CameraSpelling,
    Carcass,
    Contributor,
    ControlPhoto,
    Deployment,
    Entry,
    EpicollectConnection,
    EpicollectEntry,
    Habitat,
    KeptAnswer,
    MappedQuestion,
    MemoryCard,
    Owner,
    PeriodWithoutWork,
    Purpose,
    ReferenceDistance,
    StandingRestore,
    Station,
    Survey,
    Visit,
    read_camera_label,
)
from pacha.field_register.entries import (
    EntryDeployment,
    EntryVisit,
    build_deployment,
    entries_around,
    entries_in,
    visit_moment,
)
from pacha.field_register.errors import (
    CameraEditedMeanwhile,
    CameraEventNotAllowedFromState,
    CameraHasLaterDeployment,
    CameraIdentifierInUse,
    CameraNotAvailable,
    CoordinatesInvalid,
    DatesConflict,
    DatesExcludeImportedMedia,
    DeploymentAlreadyRegistered,
    DeploymentEditedMeanwhile,
    EntryAlreadyRegistered,
    EventDateOutsideAllowedDates,
    LastEventChanged,
    LastVerifiedWorkingTooEarly,
    NewerDeploymentHoldsMedia,
    PeriodEndsBeforeStart,
    PeriodWithoutWorkNotAllowed,
    RestoreConflictUnresolved,
    RestoreUndoBlocked,
    SurveyEditedMeanwhile,
    SurveyNameInUse,
    VisitAlreadyRegistered,
    WarningNotConfirmed,
)
from pacha.field_register.import_doubts import (
    EntryDoubt,
    Naming,
    Place,
    ProposedStation,
    RecordedRun,
    ShownDeployment,
    SwappedIn,
    WalkPlaces,
    entry_doubt_id,
    held_only,
    proposed_stations,
    stretch_doubt_id,
    walk_import,
)
from pacha.field_register.import_views import (
    STATION_JOIN_DEFAULTS,
    StationJoin,
    answer_text,
    card_lists,
    compare_questions,
    file_problem,
    is_readable_export,
    name_key,
    place_at_station,
    planned_camera_id,
    planned_visit_id,
)
from pacha.field_register.imports import (
    ENDING_ACTIONS,
    NEEDED_MEANINGS,
    PlannedDeployment,
    doubt_id,
    rebuilt_period,
    visit_doubt_id,
)
from pacha.field_register.named_cameras import (
    CameraLabels,
    Walked,
    carry_over,
    date_the_earlier,
    naming_of,
    refuse_split_swaps,
    refuse_unresolved,
    share_swap_doubts,
)
from pacha.field_register.ports import RegisterPorts
from pacha.field_register.reactions import worked_without_data
from pacha.field_register.reads import EditedObject, TableRegistrations
from pacha.field_register.records import (
    NOTES_ANSWER,
    REFERENCE_DISTANCE,
    Entity,
    RecordWriter,
    Removal,
    dated_event,
    entity_of,
    whole_body_of,
)
from pacha.field_register.recycle_bin import OUT_OF_USE
from pacha.field_register.rules import (
    LOSING_EVENTS,
    RETRIEVALS,
    DatedEvent,
    PeriodFit,
    StationDeployment,
    UndoBlocker,
    UndoChange,
    allowed_dates,
    camera_worked_at,
    close_names,
    coordinate_problem,
    day_outside,
    deployment_code,
    distance_km,
    end_of_day,
    events_that_stand,
    extent_of,
    falls_outside,
    fit_of,
    free_name_like,
    generalise_protected,
    grouping_digest,
    in_history_order,
    keyed,
    last_event,
    local_date,
    name_after_fixes,
    next_number,
    nights_between,
    nights_in,
    nights_inside,
    overlaps,
    owner_code,
    proposed_previous,
    restore_conflicts,
    shown_period,
    stay_in,
    survey_code,
    unique_code,
    working_nights,
    written_since,
)
from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    CameraSpellingRow,
    CarcassRow,
    ContributorRow,
    DeploymentRow,
    EpicollectConnectionRow,
    EpicollectEntryRow,
    HabitatRow,
    KeptAnswerRow,
    MappedQuestionRow,
    MemoryCardRow,
    OwnerRow,
    PeriodWithoutWorkRow,
    PurposeRow,
    PurposeVisitsRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
    VisitRow,
)
from pacha.field_register.tables import CameraRow as CameraTable
from pacha.field_register.visit_answers import COMPARED_ANSWERS, VisitAnswers, compare_answers
from pacha.shared_kernel.dtos import (
    AllowedDates,
    AnalysisFiles,
    AnalysisFilters,
    AnswerChoice,
    BuiltDeployment,
    CameraDetails,
    CameraEventRecord,
    CameraEventView,
    CameraGrouping,
    CameraOperationMatrix,
    CameraProfile,
    CameraRow,
    CameraStatus,
    CameraSummary,
    CarcassView,
    CardVisit,
    ChangedQuestion,
    ConflictFix,
    ContributorEntry,
    ContributorView,
    CoordinateProblem,
    DateConflict,
    DatesToCheck,
    DeletedCameraOffer,
    DeletedDeploymentOffer,
    DeletedEntrySuggestion,
    DeletedSurveyItem,
    DeploymentChange,
    DeploymentDeletionWarning,
    DeploymentDetail,
    DeploymentEffort,
    DeploymentFilter,
    DeploymentGroupView,
    DeploymentIssue,
    DeploymentRebuild,
    DeploymentRestoreConflict,
    DeploymentSnapshot,
    DeploymentStatus,
    DeploymentSummary,
    DeploymentToAdd,
    EffortReport,
    EffortScope,
    EntryAnswer,
    EntryOffer,
    EpicollectConnectionView,
    ExistingRegistration,
    FormLists,
    FormQuestion,
    GroupingCorrection,
    ImportConfirmation,
    ImportDoubt,
    ImportPreview,
    ImportRequest,
    MakeModelMismatch,
    MakeModelProposal,
    NewDeployment,
    NewStation,
    NewVisit,
    OpenBatchHold,
    Period,
    PeriodCheck,
    Position,
    ProposedPreviousDeployment,
    QuestionMatch,
    RegisteredEntry,
    RegisterErasurePreview,
    RegistrationOutcome,
    ReopenOffer,
    RestoreConflict,
    RestoreFix,
    RestoreFixes,
    RestoreOutcome,
    RestoreUndoPreview,
    ResultChangePreview,
    SharedDeployment,
    StationEffort,
    StationGrouping,
    StationPlace,
    SurveyArea,
    SurveyChanges,
    SurveyData,
    SurveyDeletionWarning,
    SurveyDeployment,
    SurveyDetail,
    SurveyEffort,
    SurveyListItem,
    SurveyPeriod,
    SurveyPeriodCheck,
    SurveyRestoreConflict,
    SurveyRestoreUndoPreview,
    TimestampIssueDeployment,
    TrapNightsChange,
    UndoPreview,
    UndoRefusal,
    VisitAnswerChange,
    VisitChanges,
    VisitCorrection,
    VisitDeletion,
    VisitView,
)
from pacha.shared_kernel.enumerations import (
    AnswerSource,
    BlockReason,
    CameraEventKind,
    CameraListKind,
    CameraState,
    ConflictFixKind,
    ContributorKind,
    ControlPhotoSource,
    CoordinateProblemKind,
    DateConflictKind,
    DeletedEntryAction,
    DeploymentState,
    DeploymentWarning,
    DoubtKind,
    EndCause,
    EpicollectConnectionState,
    EvidenceLevel,
    FileState,
    GroupingKind,
    PeriodOrigin,
    QuestionChange,
    RegisterFileProblem,
    RegisterNotesAnswer,
    RestoreConflictKind,
    RetrievalResult,
    Role,
    SamplingDesign,
    SuggestionReason,
    SurveyState,
    UndoRefusalReason,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import OwnRows, from_column, to_column
from pacha.shared_kernel.identifiers import (
    CameraEventId,
    CameraId,
    CardId,
    DeploymentId,
    EpicollectEntryId,
    ImportDoubtId,
    MediaId,
    OrganisationId,
    OwnerId,
    PersonId,
    PurposeId,
    RecordId,
    StationId,
    SurveyId,
    VisitId,
)
from pacha.shared_kernel.records import Record, card_named
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import GENERALISED_KM, PROTECTED_KM


@dataclasses.dataclass
class _NamedLists:
    """The makes, models and owners that one act finds on their lists or adds there (D-623).

    Two rows of one list may name the same new make, so the act adds each name once and keeps
    what it added, in the order that its records need.

    Attributes:
        organisation: The organisation that a new make or owner belongs to.
        owner_codes: The codes that owners already hold, which a new owner's code avoids.
        created: The makes, models and owners that the act adds.
        makes: The makes of the act by name.
        models: The models of the act by make and name.
        owners: The owners of the act by name.
    """

    organisation: OrganisationId
    owner_codes: set[str]
    created: list[Entity] = dataclasses.field(default_factory=list)
    makes: dict[str, CameraMake] = dataclasses.field(default_factory=dict)
    models: dict[tuple[str, str], CameraModel] = dataclasses.field(default_factory=dict)
    owners: dict[str, Owner] = dataclasses.field(default_factory=dict)


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class FieldRegister:
    """Runs the 98 operations of the catalog that the Field register owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(self, own: OwnRows, ports: RegisterPorts) -> None:
        """Wire the service to the module's own file and to what it needs outside the file.

        Args:
            own: The module's own file, open for writing. The service only reads it; the
                subscriber writes each row from its record (D-1050, D-1056).
            ports: The outbox, the clock, this computer's key and the other modules' reads.
        """
        self._own = own
        self._ports = ports
        self._writer = RecordWriter(ports.outbox, ports.clock, ports.key, own)
        self._reads = ports.reads
        # The identifiers that each coordinator's last table registered, which
        # list_registration_outcomes reads (pacha.field_register.reads, UC-12 V3.2).
        self._tables = TableRegistrations()

    def add_visit_by_hand(
        self, coordinator: PersonId, deployment: DeploymentId, visit: NewVisit
    ) -> None:
        """Creates a visit that no Epicollect entry reported.

        The visit is a revision, retrieval, swap or relocation, and it changes the deployment as an
        Epicollect visit does. The deployment that a swap or a relocation starts joins the surveys
        of the one it ends, except a deleted one, as the planner ruled under D-1114 and D-228.
        Use-case steps: UC-13 V11.1.

        Preconditions:
            P4: A swap names the camera it brings, and a relocation names its new station or adds
                one as new (UC-13 V11.1, UC-13 V11.2).

        Postconditions:
            Q1: If the visit names a new station: a new station exists in PACHA's list.
            Q2: If the visit names a new station: the new station carries the code she gave.
            Q3: If the visit names a new station: the new station belongs to the organisation.
            Q4: If the visit names a new station: the station keeps the name of its location.
            Q5: If the visit names a new station: the station keeps its coordinates, which only
                coordinators see (D-354).
            Q6: A new visit exists, typed by hand (D-649, D-665).
            Q7: The visit is dated at the time she gave.
            Q8: The visit records the action she chose.
            Q9: The visit belongs to the deployment.
            Q10: The visit keeps whether the camera was on when the team arrived.
            Q11: If visit.clock_found_wrong is given: the visit keeps whether the team found the
                clock wrong (D-1036).
            Q12: If visit.camera_time_before_correction is given: the visit keeps the time the
                camera showed before the correction (D-1036).
            Q13: If visit.card_out is given and the card is already imported: the visit names the
                card it took out; the card waits for its import (UC-14).
            Q14: If visit.card_in is given and the card is already imported: the visit names the
                card it put in.
            Q15: If the visit is a revision and the camera was off or the visit is a retrieval and
                the camera was off: a period without work exists that the sampling effort leaves out
                (D-648, D-666).
            Q16: If the visit is a revision and the camera was off or the visit is a retrieval and
                the camera was off: the period runs from the last moment the camera is known to have
                worked to the visit.
            Q17: If the visit is a revision and the camera was off or the visit is a retrieval and
                the camera was off: the period belongs to the deployment.
            Q18: If the visit is a revision and the camera was off or the visit is a retrieval and
                the camera was off: the period names the visit that found the camera off.
            Q19: If the visit is a retrieval or a swap: a retrieval event exists for the camera
                taken out (D-649).
            Q20: If the visit is a retrieval or a swap: the retrieval or swap gives the camera a
                retrieval event with the result of the visit.
            Q21: If the visit is a retrieval or a swap: the event carries the date of the visit.
            Q22: If the visit is a retrieval or a swap: the event belongs to the camera the visit
                takes out.
            Q23: If the visit is a retrieval or a swap: the event names the visit that gave it.
            Q24: If the visit is a retrieval or a swap: the retrieval event ends the deployment.
            Q25: If the visit is a retrieval, a swap or a relocation: the deployment ends at the
                visit.
            Q26: If the visit is a swap: a deployment starts for the camera the swap brings (D-613).
            Q27: If the visit is a swap: the new deployment carries a readable code that no other
                live deployment holds (I-81).
            Q28: If the visit is a swap: the new deployment starts at the visit.
            Q29: If the visit is a swap: the new deployment takes the offset of the one that ended
                (D-649).
            Q30: If the visit is a swap: the new deployment names the camera the swap brings.
            Q31: If the visit is a swap: the new deployment stands at the same station.
            Q32: If the visit is a swap: the new deployment follows the old one in the station's
                deployment group.
            Q33: If the visit is a swap: the swap visit started the new deployment.
            Q34: If the visit is a relocation: a deployment starts for the camera at its new point
                (D-649).
            Q35: If the visit is a relocation: the new deployment carries a readable code that no
                other live deployment holds (I-81).
            Q36: If the visit is a relocation: the new deployment starts at the visit.
            Q37: If the visit is a relocation: the new deployment takes the offset of the one that
                ended (D-649).
            Q38: If the visit is a relocation: the new deployment names the same camera.
            Q39: If the visit is a relocation: the new deployment stands at the new point.
            Q40: If the visit is a relocation: the relocation visit started the new deployment.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Station (D-265, D-580).
            Visit (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).
            CameraEvent (D-265, D-580).
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V11.1).
            visit: A camera or station that the visit names exists; a card it names may still wait
                for its import (UC-13 V11.1, UC-13 V11.2).

        Raises:
            CameraNotAvailable: The camera is not Registered: it is deployed elsewhere, faulty, lost
                or retired (UC-13 E1, D-612).
            DatesConflict: The visit falls before the deployment's placement or after its end, or a
                date is later than today (UC-13 E2, D-665).
            VisitAlreadyRegistered: A registered visit has the same camera, station, day and action
                (UC-13 E15, D-654, D-678).
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            current = self._find_deployment(deployment)
            camera = self._find_camera(current.camera)
            brought = None
            if visit.action is VisitAction.SWAP and visit.camera_brought is not None:
                brought = self._find_registered_camera(visit.camera_brought)
            station = None if visit.station is None else self._find_station(visit.station)
            self._refuse_date_conflicts(
                DatesToCheck(
                    camera=current.camera,
                    deployment=deployment,
                    start=None,
                    end=None,
                    visit_moment=visit.moment,
                )
            )
            self._refuse_repeated_visit(current, camera, visit)
            last_working = self._last_known_working(current)
            here = self._find_station(current.station)
            taken = _live_codes()
            deleted = self._deleted_among(current.surveys)
        scene = _Scene(current, camera, brought, station, here, last_working, taken, deleted)
        self._append_seen(coordinator, *self._visit_records(visit, scene, organisation))

    def answer_register_notes_line(
        self, coordinator: PersonId, answer: RegisterNotesAnswer
    ) -> None:
        """Records the coordinator's signed answer to the yearly question on the field register.

        The question concerns the register's typed notes and recorded audio; a no sends them to
        «Papelera».

        Use-case steps: UC-51 V6.3.

        Preconditions:
            P2: No coordinator has answered the yearly line yet (UC-51 V6.1, UC-51 V6.3).

        Postconditions:
            Q1: If the answer is Erase: each typed note and recording goes to the recycle bin, where
                it stays restorable.
            Q2: If the answer is Erase: each note and recording keeps the time it entered the bin.

        Effects outside PACHA's files:
            Thirty days after a no, the notes and recordings are erased from the bin, and each
            backup drops them at its next run (UC-51 V6.2, UC-51 post, D-968).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            RegisterNotesAnswer (D-265, D-580, UC-51 V6.3).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-51
                pre, QA-5).
            answer: The contract states no precondition on this argument.
        """
        binned: list[KeptAnswer] = []
        at = None
        if answer is RegisterNotesAnswer.ERASE:
            at = self._ports.clock.now()
            with self._own.bound():
                kept = sorted(self._find_kept_answers(), key=lambda item: item.id)
            # An answer already in the bin keeps its time, so its 30 days do not start again, and
            # an erased one never comes back to the bin (D-968).
            binned = [
                item.send_to_bin(FileState.IN_THE_RECYCLE_BIN, at)
                for item in kept
                if item.file_state not in OUT_OF_USE
            ]
        body = NotesAnswerBody(
            answer=answer, binned_at=at, kept_answers=tuple(item.id for item in binned)
        )
        self._writer.append_bodies(coordinator, (NOTES_ANSWER, plain_body(body)))

    def change_retrieval_result(
        self, coordinator: PersonId, camera: CameraId, event: CameraEventId, result: RetrievalResult
    ) -> None:
        """Changes the result of a retrieval event between working and failed.

        The camera takes the state the new result gives. Use-case steps: UC-12 V8.3.

        Preconditions:
            P4: The event is a retrieval, and its result differs from the new result (UC-12 V8.1,
                UC-12 V8.3, D-636).

        Postconditions:
            Q1: A correcting event exists, and the history keeps the first result (D-626).
            Q2: The first new event is the correction of the typed result.
            Q3: The correction is dated today by PACHA's clock.
            Q4: The correction belongs to the camera.
            Q5: The correction undoes the retrieval with the first result.
            Q6: A retrieval with the corrected result exists.
            Q7: The new retrieval carries the corrected result.
            Q8: The new retrieval keeps the date of the first one.
            Q9: The new retrieval belongs to the camera.
            Q10: The ended deployment is ended by the retrieval with the corrected result.
            Q11: If the new result is retrieved and failed: a period without work exists that the
                sampling effort leaves out (D-666, D-784).
            Q12: If the new result is retrieved and failed: the period runs from the last moment the
                camera is known to have worked to the retrieval.
            Q13: If the new result is retrieved and failed: the period belongs to the ended
                deployment.
            Q14: If the new result is retrieved and working: the period without work that the failed
                retrieval added is removed.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            CameraEvent (D-265, D-580).
            Deployment (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V8.3).
            event: A camera event with this identifier exists and belongs to the camera (UC-12
                V8.3).
            result: The corrected result, which differs from the retrieval's (UC-12 V8.1, D-636).

        Raises:
            LastEventChanged: The camera's last event is not the event the window named (UC-12 E5,
                D-612).
            CameraHasLaterDeployment: The camera has a deployment that is not deleted and starts
                after the event, whether or not it holds photos or videos (UC-12 E9, D-625, D-910).
            ValueError: The event is no retrieval that ended a deployment, or it already carries
                the new result (P4).
        """
        new_kind = _retrieval_kind(result)
        with self._own.bound():
            scene = self._event_scene(camera, event)
            the_event, ended = scene.event, scene.ended
            failed = set() if ended is None else self._find_failed_retrieval_periods(ended.id)
            # The retrieval's own visit carries the result typed wrong, so it cannot show the
            # camera working; a photo with a confirmed time still can, even one of the team that
            # took the camera down after that visit (D-784, D-664).
            last_working = (
                None
                if ended is None
                else self._last_known_working(ended, visits_before=ended.period.end)
            )
        scene.refuse_unless_last(event)
        if the_event.kind not in RETRIEVALS or the_event.kind is new_kind or ended is None:
            message = f"the event {the_event.kind.value} is no retrieval to change to {result}"
            raise ValueError(message)
        scene.refuse_later()
        # The new retrieval keeps the first one's date and visit, so the history shows one
        # retrieval whose result was corrected (D-626).
        retrieval = dataclasses.replace(
            CameraEvent.create(new_kind, the_event.date, scene.camera), visit=the_event.visit
        )
        changed: list[Entity] = [
            scene.correction(),
            retrieval,
            ended.replace_ending_event(retrieval),
        ]
        end = ended.period.end
        if new_kind is CameraEventKind.RETRIEVED_AND_FAILED and end is not None:
            changed.append(
                _failed_retrieval_period(Interval(min(last_working or end, end), end), ended)
            )
        if new_kind is CameraEventKind.RETRIEVED_AND_WORKING:
            changed.extend(Removal("PeriodWithoutWork", idle.id) for idle in _in_id_order(failed))
        self._append_seen(coordinator, *changed)

    def confirm_import(self, coordinator: PersonId, confirmation: ImportConfirmation) -> None:
        """Creates the visits and deployments of the previewed import.

        Use-case steps: UC-13 V9.3, UC-13 E15.2, UC-13 E11.1.

        The command plans with ``import_doubts.walk_import``, as get_import_preview and
        list_import_doubts do, so all three name each deployment and each doubt alike (row FR7-1
        of docs/design/field-register.md). It refuses the whole confirmation, and records
        nothing, when a precondition breaks.

        Preconditions:
            P2: Every camera that a resolution names exists and is not deleted (UC-13 V9.3).
            P3: Every doubt of a confirmed deployment has a resolution she chose, because PACHA
                never fixes a visit silently (UC-13 V9.3, UC-13 E14, D-652).

        A resolution that names a camera moves visits between deployments, so the command walks
        the entries again with her cameras and records what that walk builds (named_cameras).
        A swap that brings a camera ends one deployment and starts another at its station, as
        add_visit_by_hand records it (D-613, D-649); she confirms both or neither.

        Postconditions:
            Q1: If the camera is new to PACHA: a new camera exists for each camera that the
                confirmed deployments name and PACHA did not know (UC-12 V9).
            Q2: If the camera is new to PACHA: the camera carries the label read from the register.
            Q3: If the camera is new to PACHA: the camera belongs to the organisation.
            Q4: If the camera is new to PACHA: a registration event exists for each new camera.
            Q5: If the camera is new to PACHA: the first event of the camera is its registration.
            Q6: If the camera is new to PACHA: the event is dated today by PACHA's clock.
            Q7: If the camera is new to PACHA: the event belongs to the new camera.
            Q8: If the station is new to PACHA: a new station exists for each station that the
                confirmed deployments name and PACHA did not know (D-620).
            Q9: If the station is new to PACHA: the station carries the code read from the register.
            Q10: If the station is new to PACHA: the station belongs to the organisation.
            Q11: One deployment exists for each deployment she confirmed.
            Q12: The deployment carries a readable code that no other live deployment holds (I-81).
            Q13: The deployment runs from its first visit to its last, as the five rules of D-652
                build it.
            Q14: The deployment takes the time zone she gave.
            Q15: The deployment names its camera.
            Q16: The deployment stands at its station.
            Q17: The deployment joins each survey she chose for the import (D-785).
            Q18: One visit exists for each visit of a confirmed deployment (D-649).
            Q19: The visit keeps the time the team typed, or the time the phone created the entry.
            Q20: The visit keeps its action.
            Q21: The visit belongs to its deployment.
            Q22: If v.camera_on is given: the visit keeps whether the camera was on.
            Q23: If v.clock_found_wrong is given: the visit keeps whether the team found the clock
                wrong (D-1036).
            Q24: If v.camera_time_before_correction is given: the visit keeps the time the camera
                showed before the correction (D-1036).
            Q25: If the visit has an Epicollect entry: one entry exists for each visit read from
                Epicollect.
            Q26: If the visit has an Epicollect entry: the entry keeps its Epicollect identifier.
            Q27: If the visit has an Epicollect entry: the entry keeps when the phone created it.
            Q28: If the visit has an Epicollect entry: the entry keeps when it was uploaded.
            Q29: If the visit has an Epicollect entry: the entry keeps when PACHA imported it.
            Q30: If the visit has an Epicollect entry: the entry keeps the station name as typed.
            Q31: If the visit has an Epicollect entry: the entry names the visit read from it.
            Q32: If the visit has an Epicollect entry: the entry names who imported it.
            Q33: If the visit found the camera off at a revision, or at a retrieval: a period
                without work exists for each visit that found the camera off (D-648, D-666).
            Q34: If the visit found the camera off at a revision, or at a retrieval: the period runs
                from the last moment the camera is known to have worked to the visit.
            Q35: If the visit found the camera off at a revision, or at a retrieval: the period
                belongs to the deployment.
            Q36: If the visit found the camera off at a revision, or at a retrieval: the period
                names the visit that found the camera off.
            Q37: If the visit is a retrieval: a retrieval event exists for each retrieval visit
                (D-649).
            Q38: If the visit is a retrieval: the retrieval gives the camera a retrieval event with
                its result.
            Q39: If the visit is a retrieval: the event carries the date of the visit.
            Q40: If the visit is a retrieval: the event belongs to the camera.
            Q41: If the visit is a retrieval: the event names the visit that gave it.
            Q42: If the visit is a retrieval: the retrieval event ends its deployment.
            Q43: If the visit marks purposes: the visit names each purpose the field team marked
                (D-655).
            Q44: If no purpose of that name exists yet: a new purpose exists on the list the form
                offers.
            Q45: If no purpose of that name exists yet: the purpose carries the name on the form's
                list.
            Q46: If no purpose of that name exists yet: the purpose belongs to the organisation.
            Q47: If the visit marks a carcass: a carcass exists for each visit that found or
                supplied one (D-655).
            Q48: If the visit marks a carcass: the carcass keeps whether the team supplied it.
            Q49: If the visit marks a carcass: the carcass belongs to its visit.
            Q50: If the visit marks a carcass with an animal: the carcass keeps its animal.
            Q51: If the visit marks a carcass with a weight: the carcass keeps its weight.
            Q52: If the visit marks a carcass with a state: the carcass keeps its state.
            Q53: If the answer is kept as written: one kept answer exists for each answer that PACHA
                keeps as written (D-650).
            Q54: If the answer is kept as written: the answer keeps the question as the form words
                it.
            Q55: If the answer is kept as written: the answer belongs to its visit.
            Q56: If the answer is typed, not recorded as audio: the answer keeps its text.
            Q57: If the entry names control photos: a ControlPhoto exists for each control photo
                that the entry names (D-1036, D-1086).
            Q58: If the entry names control photos: the control photo comes from the visit's entry.
            Q59: If the entry names control photos: the control photo belongs to its visit.
            Q60: If the correction restores the deleted camera: a deleted camera that she confirmed
                to restore returns to the lists (D-789).
            Q61: If the correction names a camera: a spelling exists for each grouping she corrected
                (D-647).
            Q62: If the correction names a camera: the spelling carries the label the register used.
            Q63: If the correction names a camera: the spelling belongs to the camera she chose.
            Q64: If the resolution gives an end date: a doubt she resolved with an end date ends the
                open deployment on that date (D-652).

        Effects outside PACHA's files:
            The visit's GPS reading, the station's name and altitude, the field team's names and the
            answers kept as written go to the coordinators' folder, never to the shared folder
            (UC-13 V9.4, D-650, D-874).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).
            CameraEvent (D-265, D-580).
            Station (D-265, D-580).
            Deployment (D-265, D-580).
            Visit (D-265, D-580).
            EpicollectEntry (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).
            Purpose (D-265, D-580).
            Carcass (D-265, D-580).
            KeptAnswer (D-265, D-580).
            ControlPhoto (D-265, D-580).
            CameraSpelling (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            confirmation: Every survey, camera, station and memory card that the confirmation names
                exists, and every confirmed deployment is one of the preview (UC-13 V9.3, D-647).

        Raises:
            EntryAlreadyRegistered: An entry of a confirmed deployment is already registered (UC-13
                E11, D-647, D-654).
            ValueError: A confirmed deployment is none of the preview's, or a resolution names a
                deleted camera, which P2 forbids. One of its doubts has no resolution, which P3
                forbids, or its resolution does not fit the doubt's case (row FRC-3). She
                confirmed one side of a swap, or her cameras give a doubt that the preview did
                not show (rows FRN-1 to FRN-13).
            shared_kernel.errors.UnknownIdentifierError: A resolution names a camera that the
                register lacks (P2).
        """
        organisation = self._ports.organisations.current()
        request = confirmation.request
        walk, confirmation = self._resolved_walk(confirmation)
        confirmed = _confirmed_of(walk, confirmation)
        with self._own.bound():
            views = self._walked(walk, request.utc_offset).views
            found = self._import_reads(confirmed, confirmation)
        act = _ImportAct(
            organisation=organisation,
            now=self._ports.clock.now(),
            coordinator=coordinator,
            confirmation=confirmation,
            found=found,
            stations=_station_keys(walk, views, confirmation),
        )
        created = act.entities(confirmed)
        # The values that only coordinators read go to their folder, never to the shared folder
        # (UC-13 V9.4, D-650, D-874); the design sends them before the records.
        for shown in confirmed:
            for visit in shown.planned.built.visits:
                entry = visit.entry
                self._ports.coordinators_folder.keep_private_values(
                    entry.gps_reading,
                    (entry.station_name, entry.altitude_metres),
                    list(entry.team_names),
                    [answer.text for answer in entry.kept_answers],
                )
        self._append_seen(coordinator, *created)

    def confirm_visit_changes(self, coordinator: PersonId, visit_changes: VisitChanges) -> None:
        """Applies the confirmed visit changes and rebuilds the deployments they touch.

        The changes come from a later import, from the daily check or from the coordinator's own
        correction: the answers she accepted, the visits she deleted and the answers she
        corrected. Use-case steps: UC-13 V14.4, UC-13 V16.4.

        Preconditions:
            P3: She chooses one source for every answer that both Epicollect and she changed (UC-13
                V14.2).
            P4: Every correction names an existing visit and no deleted camera, and corrects no
                answer that a choice of the same changes names (UC-13 V14.1, D-656). The changes
                leave no camera in two deployments at once, except a deployment that stays open
                beside one that started after it (I-06, D-652).

        Postconditions:
            Q1: If the answer is the date and time: the visit takes the time she chose.
            Q2: If the answer is the action: the visit takes the action she chose.
            Q3: If the answer is whether the camera was on: the visit takes the answer she chose on
                whether the camera was on.
            Q4: If the answer is whether the clock was found wrong: the visit takes the answer she
                chose on the clock.
            Q5: If the answer is the time before the correction: the visit takes the time she chose
                that the camera showed before the correction.
            Q6: If the answer is kept as written: the kept answer takes the text she chose.
            Q7: If the suggestion to delete the visit is accepted or kept by her: a visit she
                deleted stops counting in its deployment; its record of removal stays (D-228,
                D-678).
            Q8: If the deleted visit took the card out: a card she agreed to move is recorded at the
                repeating visit.
            Q9: If the deleted visit put the card in: a card she agreed to move is recorded at the
                repeating visit.
            Q10: If she keeps a visit whose entry no longer exists: a visit she keeps is marked as
                no longer in Epicollect, and the daily check does not offer it again.
            Q11: Each rebuilt deployment takes the dates she confirmed.
            Q12: If she corrected an answer of a visit: the visit takes the value she gave.
            Q13: If a choice names a visit with an Epicollect entry: the entry keeps Epicollect's
                present answers as its imported answers, whether she accepted or refused each
                (D-647).
            Q14: If the visit's camera changes: the visit moves to the deployment of that camera at
                the same station whose period holds the visit's moment, or, with the doubt's fix
                accepted, to the camera's open deployment (A42, D-652).
            Q15: If the visit's answers change: the visit keeps who confirmed the change and when
                (UC-13 V14.5).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Visit (D-265, D-580).
            KeptAnswer (D-265, D-580).
            EpicollectEntry (D-265, D-580).
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            visit_changes: Every visit that a choice, a deletion or a card move names exists, and
                every doubt has its resolution (UC-13 V14.4, UC-13 V16.4).

        Raises:
            LookupError: A correction names a visit or a camera that the register does not hold.
            ValueError: She accepted an answer of the form that no visit can take, a correction
                names a deleted camera or an answer that a choice names too, a visit moves
                where no deployment holds it and she did not accept the doubt's fix, or new
                dates would leave one camera in two deployments at once (I-06).
        """
        with self._own.bound():
            changes = self._visit_change_act(visit_changes)
            _refuse_unaccepted_moves(changes, visit_changes)
            ends = {r.doubt: r.end_date for r in visit_changes.doubt_resolutions if r.end_date}
            touched = [self._find_deployment(deployment) for deployment in changes.touched]
            rebuilt = [
                after
                for current, after in self._rebuild_each(touched, changes, ends)
                if after != current
            ]
            confirmed = self._changed_visits(changes)
        self._append_seen(
            coordinator, *changes.removals, *changes.visits.values(), confirmed=confirmed
        )
        self._append_seen(coordinator, *changes.others, *changes.imported.values(), *rebuilt)

    def connect_epicollect_project(
        self, coordinator: PersonId, project_name: str, client_id: str, client_secret: str
    ) -> None:
        """Connects the organisation to its Epicollect project, for reading only.

        The connection uses the client application's credentials.

        Use-case steps: UC-13 V8.1.

        Preconditions:
            P2: The organisation has no Epicollect connection yet (UC-13 V8.1).

        Postconditions:
            Q1: The organisation has a connection to the project, in the state Connected.

        Effects outside PACHA's files:
            PACHA checks the access against Epicollect5 (UC-13 V8.2, D-354, D-363, relation L24).
            PACHA keeps the client secret in the computer's secure store (UC-13 V8.2, D-354, D-677).
            PACHA keeps the client secret in the coordinators' folder (UC-13 V8.2, D-354, D-677).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            EpicollectConnection (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            project_name: The contract states no precondition on this argument.
            client_id: The contract states no precondition on this argument.
            client_secret: The contract states no precondition on this argument.
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            if self._find_connection() is not None:
                message = "the organisation has a connection already; V13 replaces its client app"
                raise ValueError(message)
        # PACHA checks the access first, so a refused client app keeps no secret and records no
        # connection (B1, UC-13 E9). The secret stays out of every record (D-677).
        self._ports.epicollect.check_access(client_id, client_secret)
        connection = EpicollectConnection.create(
            organisation, project_name, EpicollectConnectionState.CONNECTED
        )
        self._ports.secrets.keep_secret(client_id, client_secret)
        self._ports.coordinators_folder.keep_secret(client_id, client_secret)
        self._writer.append(coordinator, connection)

    def correct_register_camera_grouping(
        self, coordinator: PersonId, spelling: str, camera: CameraId
    ) -> None:
        """Moves a spelling that the Epicollect register used to the camera it belongs to.

        The move changes all the visits of that spelling at once.

        Use-case steps: UC-12 V9.2.

        Postconditions:
            Q1: If the spelling is already recorded for another camera: the spelling that the
                register used now belongs to the camera.
            Q2: If no camera records the spelling yet: a spelling exists for the camera, so the next
                register finds it (D-620).
            Q3: If no camera records the spelling yet: the new spelling carries the text the
                register used.
            Q4: If no camera records the spelling yet: the new spelling belongs to the camera.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            CameraSpelling (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            spelling: The camera's name as the field register wrote it, such as «CAMCT22».
            camera: A camera with this identifier exists and is not deleted (UC-12 V9.2, D-647).
        """
        with self._own.bound():
            a_camera = self._find_camera(camera)
            spellings = self._find_spellings(spelling)
        others = [found for found in spellings if found.camera != a_camera.id]
        if others:
            # Every camera that records the spelling gives it up, so the next register groups all
            # its visits under this camera alone (D-647, D-620).
            moved = [found.replace_camera(a_camera) for found in others]
        elif not spellings:
            moved = [CameraSpelling.create(spelling, a_camera)]
        else:
            return
        self._append_seen(coordinator, *moved)

    def create_camera(self, coordinator: PersonId, details: CameraDetails) -> None:
        """Creates a camera in the organisation.

        The camera has its identifier, make, model, owner, serial number and comment.

        The identifier is the only detail that the coordinator must give. Use-case steps: UC-12
        Create, step 1, UC-12 V3.new.1.

        Preconditions:
            P3: A make, model or owner that is new is not close to one already recorded, or she kept
                her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 Create, step
                1, D-623).

        Postconditions:
            Q1: A new camera exists.
            Q2: The camera carries the label written on it.
            Q3: The camera belongs to the organisation.
            Q4: If details.serial_number is given: the camera keeps the serial number she gave.
            Q5: If details.comment is given: the camera keeps the comment she gave.
            Q6: If details.camera_make is given and no make of that name is recorded: a new make
                exists on the list the coordinator extends.
            Q7: If details.camera_make is given and no make of that name is recorded: the new make
                carries the name she typed.
            Q8: If details.camera_make is given and no make of that name is recorded: the new make
                belongs to the organisation.
            Q9: If details.camera_model is given and no model of that name is recorded for its make:
                a new model exists on the list, under its make.
            Q10: If details.camera_model is given and no model of that name is recorded for its
                make: the new model carries the name she typed.
            Q11: If details.camera_model is given and no model of that name is recorded for its
                make: the new model belongs to its make.
            Q12: If details.owner is given and no owner of that name is recorded: a new owner exists
                on the list.
            Q13: If details.owner is given and no owner of that name is recorded: the new owner
                carries the name she typed.
            Q14: If details.owner is given and no owner of that name is recorded: the new owner gets
                the short code that starts its cameras' names.
            Q15: If details.owner is given and no owner of that name is recorded: the new owner
                belongs to the organisation.
            Q16: If details.camera_make is given: the camera takes the make she gave.
            Q17: If details.camera_model is given: the camera takes the model she gave.
            Q18: If details.owner is given: the camera takes the owner she gave.
            Q19: A registration event exists, from which the camera's first state follows.
            Q20: The first event of the camera is its registration.
            Q21: The event is dated today by PACHA's clock.
            Q22: The event belongs to the new camera.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).
            CameraMake (D-265, D-580).
            CameraModel (D-265, D-580).
            Owner (D-265, D-580).
            CameraEvent (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            details: A camera that names a model also names its make (UC-12 Create, step 1, D-623).

        Raises:
            CameraIdentifierInUse: Another camera that is not deleted holds the identifier (UC-12
                E1, I-03, D-789).
            ValueError: The details name a model without its make, which P2 forbids (D-623).
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            holders = CameraTable.select().where(
                (CameraTable.identifier == details.identifier) & CameraTable.deleted_at.is_null()
            )
            if holders.exists():
                message = f"another camera holds the identifier {details.identifier}"
                raise CameraIdentifierInUse(message)
            make = None if details.camera_make is None else self._find_make(details.camera_make)
            model = None
            if details.camera_make is not None and details.camera_model is not None:
                model = self._find_model(details.camera_make, details.camera_model)
            owner = None if details.owner is None else self._find_owner(details.owner)
            owner_codes = {row.code for row in OwnerRow.select(OwnerRow.code)}
        created: list[Entity] = []
        if details.camera_make is not None and make is None:
            make = CameraMake.create(details.camera_make, organisation)
            created.append(make)
        if details.camera_model is not None and model is None:
            if make is None:
                message = "a camera that names a model also names its make (D-623)"
                raise ValueError(message)
            model = CameraModel.create(details.camera_model, make)
            created.append(model)
        if details.owner is not None and owner is None:
            owner = Owner.create(
                details.owner, owner_code(details.owner, owner_codes), organisation
            )
            created.append(owner)
        camera = Camera.create(
            details.identifier,
            organisation,
            serial_number=details.serial_number,
            comment=details.comment,
            camera_make=make,
            camera_model=model,
            owner=owner,
        )
        today = self._ports.clock.now().date()
        registration = CameraEvent.create(CameraEventKind.REGISTERED, today, camera)
        self._append_seen(coordinator, *created, camera, registration)

    def create_cameras(self, coordinator: PersonId, rows: list[CameraRow]) -> None:
        """Creates one camera for each row of the list whose identifier no camera holds.

        The operation refuses the other rows.

        Use-case steps: UC-12 V3.1.

        Preconditions:
            P3: A make, model or owner that is new is not close to one already recorded, or she kept
                her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 V3.1,
                D-623).

        Postconditions:
            Q1: One new camera exists for each row whose identifier no camera holds.
            Q2: Each camera carries the identifier of its row.
            Q3: Each camera belongs to the organisation.
            Q4: If r.camera_make is given and no make of that name is recorded: a new make exists on
                the list the coordinator extends.
            Q5: If r.camera_make is given and no make of that name is recorded: the new make carries
                the name she typed.
            Q6: If r.camera_make is given and no make of that name is recorded: the new make belongs
                to the organisation.
            Q7: If r.camera_model is given and no model of that name is recorded for its make: a new
                model exists on the list, under its make.
            Q8: If r.camera_model is given and no model of that name is recorded for its make: the
                new model carries the name she typed.
            Q9: If r.camera_model is given and no model of that name is recorded for its make: the
                new model belongs to its make.
            Q10: If r.owner is given and no owner of that name is recorded: a new owner exists on
                the list.
            Q11: If r.owner is given and no owner of that name is recorded: the new owner carries
                the name she typed.
            Q12: If r.owner is given and no owner of that name is recorded: the new owner gets the
                short code that starts its cameras' names.
            Q13: If r.owner is given and no owner of that name is recorded: the new owner belongs to
                the organisation.
            Q14: If r.camera_make is given: the camera takes the make she gave.
            Q15: If r.camera_model is given: the camera takes the model she gave.
            Q16: If r.owner is given: the camera takes the owner she gave.
            Q17: A registration event exists for each new camera.
            Q18: Each new camera starts with its registration event.
            Q19: The event is dated today by PACHA's clock.
            Q20: The event belongs to its camera.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).
            CameraMake (D-265, D-580).
            CameraModel (D-265, D-580).
            Owner (D-265, D-580).
            CameraEvent (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            rows: A row that names a model also names its make (UC-12 V3.1, D-623).

        Raises:
            ValueError: A row names a model without its make, which P2 forbids (D-623).
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            held = self._identifiers_held(rows)
            lists = _NamedLists(organisation, self._owner_codes())
            named: list[
                tuple[CameraRow, tuple[CameraMake | None, CameraModel | None, Owner | None]]
            ] = []
            for row in rows:
                # A row repeated in the list meets the camera that its first copy registers, so
                # no two cameras that are not deleted share an identifier (I-03).
                if row.identifier in held:
                    continue
                held.add(row.identifier)
                named.append(
                    (row, self._named(lists, row.camera_make, row.camera_model, row.owner))
                )
        today = self._ports.clock.now().date()
        created: list[Entity] = []
        for row, (make, model, owner) in named:
            new_camera = Camera.create(
                row.identifier, organisation, camera_make=make, camera_model=model, owner=owner
            )
            created += [
                new_camera,
                CameraEvent.create(CameraEventKind.REGISTERED, today, new_camera),
            ]
        if created:
            self._writer.append(coordinator, *lists.created, *created)
        self._tables.note(coordinator, frozenset(row.identifier for row, _ in named))

    def create_deployment(self, coordinator: PersonId, new_deployment: NewDeployment) -> None:
        """Creates a deployment of a camera at a station, with its start, surveys and settings.

        Use-case steps: UC-13 Create, step 1, UC-13 V1.1, UC-13 E4.2, UC-13 E5.2.

        Postconditions:
            Q1: If she adds the station as new: a new station exists in PACHA's list.
            Q2: If she adds the station as new: the new station carries the code she gave.
            Q3: If she adds the station as new: the new station belongs to the organisation.
            Q4: If she adds the station as new: the station keeps the name of its location.
            Q5: If she adds the station as new: the station keeps its coordinates, which only
                coordinators see (D-354).
            Q6: A new deployment exists, Active, and its camera becomes Deployed.
            Q7: The deployment carries a readable code that no other live deployment holds (I-81).
            Q8: The deployment starts at the date and time she gave and has no end yet.
            Q9: The deployment carries the place's offset from UTC.
            Q10: The deployment names its camera.
            Q11: The deployment stands at its station.
            Q12: The deployment belongs to each survey she chose.
            Q13: If someone is named as having set it up: the deployment keeps who set it up, in the
                coordinators' folder.
            Q14: When the camera settings are given: the deployment keeps the camera's delay.
            Q15: When the camera settings are given: the deployment keeps the capture setting.
            Q16: When the detection geometry is given: the deployment keeps the detection distance.
            Q17: When the detection geometry is given: the deployment keeps the camera height.
            Q18: When the detection geometry is given: the deployment keeps the camera tilt.
            Q19: When the detection geometry is given: the deployment keeps the camera heading.
            Q20: When the detection geometry is given with an angle of view: the deployment keeps
                the angle of view.
            Q21: When the detection geometry is given with a marked area: the deployment keeps the
                area marked in front of the camera.
            Q22: A placement visit exists as the first visit of the deployment (D-665).
            Q23: The placement is dated at the start of the deployment.
            Q24: The first visit is the placement.
            Q25: The visit belongs to the new deployment.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Station (D-265, D-580).
            Deployment (D-265, D-580).
            Visit (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            new_deployment: The camera exists and is not deleted (UC-13 Create, step 1, UC-13 V4.1).
                She names a station from PACHA's list or adds one as new, never both, and a listed
                station exists (UC-13 Create, step 1). The deployment names one or more surveys, and
                each exists and is not deleted (UC-13 Create, step 1, D-609).

        Raises:
            CameraNotAvailable: The camera is not Registered: it is deployed elsewhere, faulty, lost
                or retired (UC-13 E1, D-612).
            DatesConflict: A date is later than today or the period overlaps another deployment of
                the camera (UC-13 E2, I-06).
            CoordinatesInvalid: The coordinates are missing, or latitude or longitude is out of
                range (UC-13 E4).
            WarningNotConfirmed: A coordinate far from the other deployments of its surveys, or
                dates outside the periods of its surveys, with no confirmation (UC-13 E4, UC-13 E5,
                D-609).
            DeploymentAlreadyRegistered: A deployment that is not deleted already holds this camera
                at this station from this start (UC-13 E15, D-654).
        """
        request = new_deployment
        organisation = self._ports.organisations.current()
        with self._own.bound():
            surveys = self._find_surveys(set(request.surveys))
            station = None if request.station is None else self._find_station(request.station)
            # The same camera at the same station from the same start is the placement that she
            # types again, so this answer comes before the camera's state and the overlap, which
            # such a deployment also breaks (UC-13 E15, D-654).
            if station is not None and self._find_deployment_at(
                request.camera, station.id, request.start
            ):
                message = (
                    f"{self._find_camera(request.camera).identifier} already stands at "
                    f"{station.code} from then"
                )
                raise DeploymentAlreadyRegistered(message)
            camera = self._find_registered_camera(request.camera)
            self._refuse_date_conflicts(
                DatesToCheck(
                    camera=request.camera,
                    deployment=None,
                    start=request.start,
                    end=None,
                    visit_moment=None,
                )
            )
            self._check_new_place(request)
            taken = _live_codes()
        created: list[Entity] = []
        if station is None:
            station = _new_station(request.new_station, organisation)
            created.append(station)
        settings, geometry = request.camera_settings, request.detection_geometry
        deployment = Deployment.create(
            deployment_code(
                station.code,
                camera.identifier,
                local_date(request.start, request.utc_offset),
                taken,
            ),
            Interval(request.start, None),
            request.utc_offset,
            camera,
            station,
            surveys=surveys,
            setup_by="; ".join(sorted(request.set_up_by)) or None,
            camera_delay=settings.camera_delay,
            capture_setting=settings.capture_setting,
            detection_distance=None if geometry is None else geometry.distance,
            camera_height=None if geometry is None else geometry.height,
            camera_tilt=None if geometry is None else geometry.tilt,
            camera_heading=None if geometry is None else geometry.heading,
            angle_of_view_degrees=None if geometry is None else geometry.angle_of_view_degrees,
            marked_area_square_metres=(
                None if geometry is None else geometry.marked_area_square_metres
            ),
        )
        placement = Visit.create(request.start, VisitAction.PLACEMENT, deployment)
        self._append_seen(coordinator, *created, deployment, placement)

    def create_survey(self, coordinator: PersonId, survey: SurveyData) -> None:
        """Creates a survey with its name, period, design and contributors.

        Use-case steps: UC-35 main-create.1.

        Preconditions:
            P3: Each contributor is a member or a typed name, exactly one, and carries a role (UC-35
                main-create.1, D-607, I-83).

        Postconditions:
            Q1: A new survey exists.
            Q2: The survey carries the name she gave.
            Q3: The survey carries the short code that starts the readable code of its batches
                (D-348).
            Q4: The survey carries its period.
            Q5: The survey belongs to the organisation.
            Q6: The survey carries its sampling design.
            Q7: One contributor exists for each entry she gave.
            Q8: The contributor carries the role she gave.
            Q9: A member counts as a person, and an unmarked typed name counts as a person's
                (D-928).
            Q10: The contributor is credited in the survey.
            Q11: If the entry is a typed name: the contributor keeps the typed name.
            Q12: If the entry is a member: the contributor is the member she chose.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Survey (D-265, D-580).
            Contributor (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: Every member named as a contributor exists in the organisation (UC-35
                main-create.1, D-607).

        Raises:
            SurveyNameInUse: Another survey that is not deleted carries the name (UC-35 E1, I-82).
            PeriodEndsBeforeStart: The end of the period comes before its start (UC-35 E4).
        """
        with self._own.bound():
            in_use = SurveyRow.select().where(
                (SurveyRow.name == survey.name) & SurveyRow.deleted_at.is_null()
            )
            if in_use.exists():
                message = f"another survey is called {survey.name}"
                raise SurveyNameInUse(message)
            if survey.period.end < survey.period.start:
                message = f"the period ends on {survey.period.end}, before {survey.period.start}"
                raise PeriodEndsBeforeStart(message)
            taken = {row.code for row in SurveyRow.select(SurveyRow.code)}
        new_survey = Survey.create(
            survey.name,
            survey_code(survey.name, survey.period, taken),
            Interval(survey.period.start, survey.period.end),
            self._ports.organisations.current(),
            survey.design,
        )
        contributors = [
            Contributor.create(
                entry.role, _kind_of(entry), new_survey, entry.typed_name, entry.member
            )
            for entry in survey.contributors
        ]
        self._append_seen(coordinator, new_survey, *contributors)

    def delete_camera(
        self, coordinator: PersonId, camera: CameraId, *, warning_confirmed: bool
    ) -> None:
        """Deletes a camera and keeps its record for restoring.

        Deployments that name the camera keep the reference.

        Use-case steps: UC-12 Delete, step 1, UC-12 E3.2.

        Postconditions:
            Q1: The camera keeps the time of its deletion and leaves the lists; the record stays for
                restoring (D-228).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 Delete, step 1,
                UC-12 E3.2).
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            WarningNotConfirmed: Deployments that are not deleted name the camera and the warning is
                not confirmed (UC-12 E3, D-617, D-228).
        """
        with self._own.bound():
            a_camera = self._find_camera(camera)
            naming = self._live_deployments(camera)
        if naming and not warning_confirmed:
            message = f"{len(naming)} deployments name the camera {a_camera.identifier}"
            raise WarningNotConfirmed(message)
        self._append_camera(coordinator, a_camera.mark_deleted(self._ports.clock.now()))

    def delete_deployment(
        self,
        coordinator: PersonId,
        deployment: DeploymentId,
        *,
        reopen_replaced_deployment: bool,
        warning_confirmed: bool,
    ) -> None:
        """Deletes a deployment, and reopens the one it replaced when the coordinator asks.

        The deployment's record stays for restoring. Use-case steps: UC-13 Delete, step 1, UC-13
        V17.2, UC-13 E3.2.

        Preconditions:
            P3: She asks to reopen the replaced deployment only when the offer exists (UC-13 V17.1,
                UC-13 V17.2, D-670).

        Postconditions:
            Q1: The deployment keeps the time of its deletion and leaves the lists; its media keep
                their link and stop counting while the deletion stands (D-228, D-390).
            Q2: If she accepted the offer to reopen the replaced deployment: the replaced deployment
                has no ending event, so it is Active again.
            Q3: If she accepted the offer to reopen the replaced deployment: the reopened deployment
                has no end.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 Delete,
                step 1, UC-13 V17.2, UC-13 E3.2).
            reopen_replaced_deployment: The contract states no precondition on this argument.
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            WarningNotConfirmed: The deployment holds media and the warning is not confirmed (UC-13
                E3, D-671, D-390).
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
            # The media keep their link to a deleted deployment and stop counting, so the
            # coordinator confirms the warning of UC-13 E3 first (D-390, D-671).
            if self._ports.media.media_count(deployment) > 0 and not warning_confirmed:
                message = f"{current.code} holds media, and the warning of UC-13 E3 waits"
                raise WarningNotConfirmed(message)
            replaced = self._find_previous_deployment(deployment)
        changed: list[Entity] = [current.mark_deleted(self._ports.clock.now())]
        if reopen_replaced_deployment and replaced is not None:
            changed.append(replaced.reopen(Interval(replaced.period.start, None)))
        self._append_seen(coordinator, *changed)

    def delete_survey(
        self, coordinator: PersonId, survey: SurveyId, *, warning_confirmed: bool
    ) -> None:
        """Deletes a survey and keeps its record for restoring.

        The survey's deployments keep the reference and stop counting through it.

        Use-case steps: UC-35 main-delete.1, UC-35 E2.2.

        Postconditions:
            Q1: The survey keeps the time of its deletion and leaves the lists; its deployments keep
                the reference (D-228, D-608).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Survey (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 main-delete.1,
                UC-35 E2.2).
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            WarningNotConfirmed: The survey groups deployments and the warning is not confirmed
                (UC-35 E2, D-608, D-609).
        """
        with self._own.bound():
            a_survey = self._find_survey(survey)
            grouped = self._live_deployments_of(survey)
        if grouped and not warning_confirmed:
            message = f"the survey {a_survey.name} groups {len(grouped)} deployments"
            raise WarningNotConfirmed(message)
        self._append_survey(coordinator, a_survey.mark_deleted(self._ports.clock.now()))

    def disconnect_epicollect_project(self, coordinator: PersonId) -> None:
        """Disconnects the organisation from its Epicollect project.

        The deployments already imported stay.

        Use-case steps: UC-13 V13.1.

        Preconditions:
            P2: The organisation has an Epicollect connection (UC-13 V13.1).

        Postconditions:
            Q1: The connection is Disconnected.

        Effects outside PACHA's files:
            PACHA removes the old secret from every coordinator's secure store (UC-13 V13.2, D-354,
            D-677).
            PACHA removes the old secret from the coordinators' folder (UC-13 V13.2, D-354, D-677).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            EpicollectConnection (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
        """
        with self._own.bound():
            connection = self._connection_in_force()
        # The deployments already imported stay as they are (UC-13 V13.2), so only the
        # connection changes, and the secret leaves this computer and the coordinators' folder.
        self._ports.secrets.remove_secret()
        self._ports.coordinators_folder.remove_secret()
        disconnected = connection.change_state(EpicollectConnectionState.DISCONNECTED)
        self._writer.append(coordinator, disconnected)

    def get_active_deployment(
        self, coordinator: PersonId, camera: CameraId
    ) -> DeploymentDetail | None:
        """Returns the deployment that the camera has now, if any.

        Use-case steps: UC-13 Create, step 2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-13 Create, step 2).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            code: x.code (C2.code).
            camera: x.camera.id (A1).
            camera_state: x.camera.state (C1.state, derived).
            station: x.station.id (A31).
            place: x.station as a StationPlace: its code, generalised position and height band to
                every role; the exact coordinates, location name, height to 100 m and habitat to a
                coordinator only (D-354, D-672, D-874).
            start: x.period.start (C2.period).
            end: x.period.end (C2.period), empty while Active.
            end_cause: x.endCause (C2.endCause, derived).
            utc_offset: x.utcOffset (C2.utcOffset).
            state: x.state (C2.state, derived).
            survey_efforts: x.surveys (A2), each with its name and the trap-nights the deployment
                counts inside the survey's period (D-609).
            trap_nights: x.trapNights (C2.trapNights, derived).
            camera_settings: x.cameraDelay and x.captureSetting (C2.cameraDelay, C2.captureSetting).
            detection_geometry: x.detectionDistance, cameraHeight, cameraTilt, cameraHeading,
                angleOfViewDegrees and markedAreaSquareMetres (C2), empty when not measured.
            group: the deployment group through x.previous and x.next (A34), empty when the
                deployment stands alone.
            media_count: the number of media of the deployment (BC5 view).
            sequence_counts: the sequences of the deployment by annotation state: Unannotated, Open,
                Complete (BC1 view).
            visits: x.visits (A42) in order, each as a VisitView; a visit from Epicollect shows its
                answers, and an expert or specialist sees the standard answers without GPS, altitude
                or field team names (D-650, D-672).
            effort_exclusions: x.periodsWithoutWork (A45), the nights worked without data and the
                nights marked hora no recuperable (D-668, D-981).
            purposes: the names of the purposes of x.visits (A47, D-655).
            carcass: the carcass of x.visits (A48), with supplied, animal, weight and state (D-655).
            set_up_by: x.setupBy (C2.setupBy), coordinators only.
            no_media_reason: x.noMediaReason (C2.noMediaReason).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_camera(camera)
            active = self._find_active_deployment(camera)
            return None if active is None else self._detail_of(active, {Role.COORDINATOR})

    def get_allowed_event_dates(self, coordinator: PersonId, camera: CameraId) -> AllowedDates:
        """Returns the earliest and latest dates that a new event of the camera may take.

        For a camera not found, the result adds the earliest last date verified working.

        Use-case steps: UC-12 E4.1, UC-12 E10.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 E4.1, UC-12
                E10.1).

        Returns:
            Each field of the result and the data it comes from:
            earliest: the later of the camera's last event (C30.date) and the start of its current
                deployment (C2.period), D-622.
            latest: today by the trusted clock (D-637).
            earliest_last_verified_working: the later of the current deployment's start and the time
                of its last medium with a confirmed time (BC5 view), empty without an open
                deployment (UC-12 E10.1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_camera(camera)
            return self._allowed_dates(camera)

    def get_camera(self, member: PersonId, camera: CameraId) -> CameraProfile:
        """Returns one camera with its state, events and deployments.

        The owner, the comment and an event's typed reason go to coordinators only.

        Use-case steps: UC-12 Create, step 2, UC-12 Update, step 2, UC-12 Retrieve, step 1, UC-12
        V1.2, UC-12 V4.4, UC-12 V5.4, UC-12 V6.3, UC-12 V7.3, UC-12 V8.4, UC-12 E2.1, UC-12 E5.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-12 pre).
            camera: A camera with this identifier exists (UC-12 Create, step 2, UC-12 Update, step
                2, UC-12 Retrieve, step 1, UC-12 V1.2, UC-12 V4.4, UC-12 V5.4, UC-12 V6.3, UC-12
                V7.3, UC-12 V8.4, UC-12 E2.1, UC-12 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            identifier: a.identifier (C1.identifier).
            camera_make: a.cameraMake.name (A37, C31.name).
            camera_model: a.cameraModel.name (A38, C32.name).
            owner: a.owner.name (A40, C33.name), coordinators only (D-635).
            serial_number: a.serialNumber (C1.serialNumber).
            comment: a.comment (C1.comment), coordinators only (D-635).
            state: a.state (C1.state, derived).
            events: a.events (A35) in order, each with kind, date, reason (coordinators only) and
                whether it is a correction.
            deployments: a.deployments (A1) in order, each as a DeploymentSummary; non-coordinators
                see the station's code only.
        """
        roles = self._ports.people.roles_in_force(member)
        with self._own.bound():
            a_camera = self._find_camera(camera)
            profile = self._profile(a_camera, roles)
        # Her next change of the camera compares with the version she reads here, so a change
        # that another coordinator saved meanwhile is shown first (UC-12 E5).
        self._reads.note_read(member, camera, a_camera.record)
        return profile

    def get_camera_holding_identifier(
        self, coordinator: PersonId, identifier: str
    ) -> CameraSummary | None:
        """Returns the camera that already holds the identifier, a live one first, if any.

        Use-case steps: UC-12 E1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            identifier: The identifier is the text she typed for a camera, and it may belong to no
                camera (UC-12 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            camera: h->first().id, the hidden identifier of the camera's record (C1; D-348).
            identifier: h->first().identifier (C1.identifier).
            camera_make: h->first().cameraMake.name (A37).
            camera_model: h->first().cameraModel.name (A38).
            owner: h->first().owner.name (A40), a coordinator is the only caller.
            state: h->first().state (C1.state, derived).
            station: the code of the station of its Active deployment, empty when none.
            deleted: h->first().deletedAt->notEmpty() (C1.deletedAt).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            holders = self._find_cameras_holding({identifier})
            first = min(holders, key=_holder_order, default=None)
            return None if first is None else self._camera_summary(first, roles)

    def get_camera_operation_matrix(
        self, expert: PersonId, scope: EffortScope, period: Period | None
    ) -> CameraOperationMatrix:
        """Returns which cameras ran on which nights, with the gaps and timestamp issues.

        Use-case steps: UC-22 V1.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-22 pre).
            scope: The survey and every deployment of the scope exist (UC-22 V1.1).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            rows: one row per deployment of the scope, a mark per day: working, failed, worked
                without data, hora no recuperable or not deployed; a row cut by the survey's dates
                or the period is marked partial (C2, C25, D-668, D-751, D-981).
            effort_gaps: each stretch left out of the effort, with its kind, since when and why
                (C25, D-664, D-666).
            timestamp_issues: each deployment span whose time cannot be trusted (C2.timestampIssues,
                D-981).
            clock_corrections: each deployment's clock offset from its visits
                (C19.clockOffsetOnArrival, D-1036).
            deployments_without_media: the deployments with a recorded reason for having no media
                (C2.noMediaReason, D-668).
        """
        raise NotImplementedError

    def get_camera_status(self, coordinator: PersonId, camera: CameraId) -> CameraStatus:
        """Returns the camera's state and the station where it stands.

        Use-case steps: UC-13 Delete, step 2, UC-13 E1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            camera: A camera with this identifier exists (UC-13 Delete, step 2, UC-13 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            camera: camera, the argument.
            state: a.state (C1.state, derived).
            station: the code of the station of the camera's Active deployment (A1, A31), empty when
                none.
            since: the start of the Active deployment, else the date of the camera's last event
                (C30.date), empty without either.
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            return self._camera_status(camera)

    def get_card_visit(self, coordinator: PersonId, card_folder: str) -> CardVisit:
        """Returns the visit that the card folder belongs to.

        Use-case steps: UC-14 V7.1.

        Preconditions:
            P2: A registered visit holds the card; otherwise the card's visits are not in PACHA yet
                (UC-14 V7.1, UC-14 V11.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, UC-13 pre).
            card_folder: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            visit: v.id (C19).
            action: v.action (C19.action).
            moment: v.moment (C19.moment).
            camera: v.deployment.camera.id (A42, A1).
            deployment: v.deployment.id (A42).
            deployment_state: v.deployment.state (C2.state, derived).
            station: v.deployment.station.code (A31, C22.code).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When no visit holds the card, against
                P2; the card's visits are then not in PACHA yet (UC-14 V11), and the local API
                answers 404.
            ValueError: When the folder has no name of its own, such as a drive root, so it names
                no card (``shared_kernel.records.folder_label``).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            visit = self._find_visit_of_card(card_folder)
            deployment = self._find_deployment(visit.deployment)
            station = self._find_station(deployment.station)
        return visit.card_visit(deployment, station)

    def get_close_recorded_name(
        self, coordinator: PersonId, kind: CameraListKind, name: str
    ) -> str | None:
        """Returns the recorded make, model or owner that is close to the typed name, if any.

        Example: Reconyx for Reconix.

        Use-case steps: UC-12 E6.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            kind: The contract states no precondition on this argument.
            name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            name: the recorded name that is close to the typed name: a make (C31.name), a model of
                the typed make (C32.name) or an owner (C33.name), by kind (D-623).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            return self._find_close_name(kind, name)

    def get_deployment(self, member: PersonId, deployment: DeploymentId) -> DeploymentDetail:
        """Returns one deployment with its place, effort, visits and media counts.

        The exact place, the habitat and the field team names go to coordinators only.

        Use-case steps: UC-13 Update, step 2, UC-13 Retrieve, step 1, UC-13 V2.2, UC-13 V5.2, UC-13
        V7.2, UC-13 V12.2, UC-13 E7.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-13 pre).
            deployment: A deployment with this identifier exists (UC-13 Update, step 2, UC-13
                Retrieve, step 1, UC-13 V2.2, UC-13 V5.2, UC-13 V7.2, UC-13 V12.2, UC-13 E7.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            code: x.code (C2.code).
            camera: x.camera.id (A1).
            camera_state: x.camera.state (C1.state, derived).
            station: x.station.id (A31).
            place: x.station as a StationPlace: its code, generalised position and height band to
                every role; the exact coordinates, location name, height to 100 m and habitat to a
                coordinator only (D-354, D-672, D-874).
            start: x.period.start (C2.period).
            end: x.period.end (C2.period), empty while Active.
            end_cause: x.endCause (C2.endCause, derived).
            utc_offset: x.utcOffset (C2.utcOffset).
            state: x.state (C2.state, derived).
            survey_efforts: x.surveys (A2), each with its name and the trap-nights the deployment
                counts inside the survey's period (D-609).
            trap_nights: x.trapNights (C2.trapNights, derived).
            camera_settings: x.cameraDelay and x.captureSetting (C2.cameraDelay, C2.captureSetting).
            detection_geometry: x.detectionDistance, cameraHeight, cameraTilt, cameraHeading,
                angleOfViewDegrees and markedAreaSquareMetres (C2), empty when not measured.
            group: the deployment group through x.previous and x.next (A34), empty when the
                deployment stands alone.
            media_count: the number of media of the deployment (BC5 view).
            sequence_counts: the sequences of the deployment by annotation state: Unannotated, Open,
                Complete (BC1 view).
            visits: x.visits (A42) in order, each as a VisitView; a visit from Epicollect shows its
                answers, and an expert or specialist sees the standard answers without GPS, altitude
                or field team names (D-650, D-672).
            effort_exclusions: x.periodsWithoutWork (A45), the nights worked without data and the
                nights marked hora no recuperable (D-668, D-981).
            purposes: the names of the purposes of x.visits (A47, D-655).
            carcass: the carcass of x.visits (A48), with supplied, animal, weight and state (D-655).
            set_up_by: x.setupBy (C2.setupBy), coordinators only.
            no_media_reason: x.noMediaReason (C2.noMediaReason).
        """
        roles = self._ports.people.roles_in_force(member)
        with self._own.bound():
            current = self._find_deployment(deployment)
            detail = self._detail_of(current, roles)
        # Her next change of the deployment compares with the version she reads here, so a change
        # that another coordinator saved meanwhile is shown first (UC-13 E7).
        self._reads.note_read(member, deployment, current.record)
        return detail

    def get_deployment_deletion_warning(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> DeploymentDeletionWarning:
        """Returns what stops counting while the deployment is deleted.

        The result counts the photos, videos and answers that leave analyses and exports, and the
        sequences of the deployment that each open batch holds.

        Use-case steps: UC-13 E3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            photo_count: the photos of the deployment (BC5 view).
            video_count: the videos of the deployment (BC5 view).
            answer_count: the answers on the deployment's sequences (BC1 view).
            open_batch_holds: for each open batch, its code and how many of the deployment's
                sequences it holds (BC1 view, D-671).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_deployment(deployment)
        media, work = self._ports.media, self._ports.work
        return DeploymentDeletionWarning(
            photo_count=media.photo_count(deployment),
            video_count=media.video_count(deployment),
            answer_count=work.answer_count(deployment),
            open_batch_holds=tuple(sorted(work.open_batch_holds(deployment), key=_by_batch)),
        )

    def get_deployment_group(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> DeploymentGroupView:
        """Returns the deployment group of the deployment: the deployments of one station.

        The result adds the recording nights that the group adds up and the nights between its
        deployments that do not count.

        Use-case steps: UC-13 V1.4.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V1.4).

        Returns:
            Each field of the result and the data it comes from:
            deployments: the chain a.previous and a.next (A34), each as a DeploymentSummary, in time
                order.
            recording_nights: the sum of the recording nights of the group (D-198, D-669).
            nights_between_not_counted: the nights between one deployment of the group and the next,
                which do not count (UC-13 V1.4).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            group = self._group_of(self._find_deployment(deployment))
            return self._group_view(group, roles)

    def get_deployment_status(self, member: PersonId, deployment: DeploymentId) -> DeploymentStatus:
        """Returns the deployment as it is now: its state, its dates and whether it was deleted.

        Use-case steps: UC-14 E17.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-14 pre).
            deployment: A deployment with this identifier exists (UC-14 E17.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: a.id.
            code: a.code (C2.code).
            camera: a.camera.id (A1).
            state: a.state (C2.state, derived).
            deleted: a.deletedAt->notEmpty() (C2.deletedAt).
            start: a.period.start (C2.period).
            end: a.period.end (C2.period), empty while Active.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When the register holds no deployment
                with this identifier, against P2, so the local API answers 404.
        """
        del member  # Every member who imports reads the deployment as it is now (UC-14 pre).
        # A deployment reads its surveys from their link table, so the file must be bound.
        with self._own.bound():
            return self._find_deployment(deployment).status()

    def get_effort_report(
        self,
        expert: PersonId,
        scope: EffortScope,
        period: Period | None,
        evidence_level: EvidenceLevel,
    ) -> EffortReport | None:
        """Returns the trap-nights of the scope and period.

        The result counts them per deployment, per station and per survey.

        Use-case steps: UC-22 main.1.

        Preconditions:
            P3: The scope names a survey or at least one deployment; a scope in which no deployment
                counts a night inside the period is no error, and the query answers None (UC-22 E1,
                UC-22 main.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-22 pre).
            scope: The survey and every deployment of the scope exist (UC-22 main.1).
            period: The contract states no precondition on this argument.
            evidence_level: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            scope: scope, the argument.
            period: period, the argument; without one a survey counts its own dates and deployments
                the dates of their surveys (D-609).
            evidence_level: evidence_level, the argument (D-175, D-204).
            deployments: per deployment: period, nights and trap-nights, less periods without work,
                nights worked without data, hora no recuperable and media in the recycle bin or
                erased (C2.trapNights, D-648, D-668, D-981, D-1009).
            stations: per station: the figures of its deployments, each night once when two cameras
                ran together (D-395).
            total: the sum over the stations and the survey, without the not-found deployments.
            not_found_deployments: the deployments of a camera not found whose end is not recorded
                yet, reported apart (UC-22 E2, D-395).
            methods: the methods in plain words (D-757).
        """
        raise NotImplementedError

    def get_effort_report_files(
        self,
        expert: PersonId,
        scope: EffortScope,
        period: Period | None,
        evidence_level: EvidenceLevel,
    ) -> AnalysisFiles:
        """Returns the files that hold the effort report of the scope and period.

        Use-case steps: UC-22 V2.1.

        Preconditions:
            P3: An effort report exists for the scope and period (UC-22 V2.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-22 pre).
            scope: The survey and every deployment of the scope exist (UC-22 V2.1).
            period: The contract states no precondition on this argument.
            evidence_level: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            pdf: the report as a PDF, with every station at about 11 km (UC-22 V2.3, D-814, D-951).
            spreadsheet: the report as a spreadsheet to reuse, with every station at about 11 km
                (D-814, D-951).
            stamp: the stamp of both files: date, survey, evidence level, methods, the versions of
                the consensus rule and the calibration, and the Final fields read (D-814, D-757).
        """
        raise NotImplementedError

    def get_epicollect_connection(self, coordinator: PersonId) -> EpicollectConnectionView:
        """Returns the state of the Epicollect connection.

        The result says whether PACHA is connected, which project, when entries were last read, and
        why access failed.

        Use-case steps: UC-13 V13.2, UC-13 E9.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            state: the connection record's state, Connected or Disconnected (strike S11).
            project_name: the connection record's project name.
            last_read_at: when PACHA last read entries from the project (UC-13 E9.1).
            failure: AccessRefused or Unreachable after the last read, empty when it worked (UC-13
                E9.1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            connection = self._find_connection()
        if connection is None:
            return EpicollectConnectionView(
                state=EpicollectConnectionState.DISCONNECTED,
                project_name=None,
                last_read_at=None,
                failure=None,
            )
        read = self._ports.epicollect.read_state()
        return EpicollectConnectionView(
            state=connection.state,
            project_name=connection.project_name,
            last_read_at=read.last_read_at,
            failure=read.failure,
        )

    def get_existing_registration(
        self,
        coordinator: PersonId,
        camera: CameraId,
        station: StationId,
        day: dt.date,
        action: VisitAction,
    ) -> ExistingRegistration | None:
        """Returns the visit already recorded for the camera, station, day and action, if any.

        The result may instead be an Epicollect entry not yet registered.

        Use-case steps: UC-13 E15.1.

        Effects outside PACHA's files:
            Looks up the Epicollect5 entry that already registers the visit; it changes nothing
            (UC-13 E15.1, D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-13 E15.1).
            station: A station with this identifier exists (UC-13 E15.1).
            day: The contract states no precondition on this argument.
            action: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            registered_visit: v.id, the registered visit with the same camera, station, day and
                action (A42, C19), empty when none.
            registered_by: v.entry.importedBy.id (A192, A193), empty for a visit typed by hand.
            registered_at: v.entry.importedAt (C79.importedAt).
            entry_not_registered: the identifier of the Epicollect entry that matches and that PACHA
                has not registered, read from Epicollect (D-654).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        found = self._ports.epicollect.find_entry(camera, station, day, action)
        with self._own.bound():
            visit = self._find_visit(camera, station, day, action)
            entry = None if visit is None else self._find_entry_of(visit.id)
            # The project may hold the entry that PACHA already registered; only an entry that
            # the register lacks is one to offer instead (UC-13 E15.1, D-654).
            unregistered = None if found is None or self._find_entries({found}) else found
        if visit is None and unregistered is None:
            return None
        return ExistingRegistration(
            registered_visit=None if visit is None else visit.id,
            registered_by=None if entry is None else entry.imported_by,
            registered_at=None if entry is None else entry.imported_at,
            entry_not_registered=unregistered,
        )

    def get_form_lists(self, coordinator: PersonId) -> FormLists:
        """Returns PACHA's lists of cameras, stations and cards for the Epicollect form.

        The lists suit the form's search questions, and the result adds the questions on the clock
        that PACHA proposes for the form.

        Use-case steps: UC-13 V15.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            cameras: the identifiers of the cameras that are not deleted (C1.identifier, D-657).
            stations: the codes of the stations (C22.code, D-657).
            cards: the identifiers of the memory cards, built once from the register's card ids
                (C118.identifier, D-657).
            other_card_spellings: the other spellings of a card that the register used.
            proposed_questions: the two optional questions on the clock: ClockFoundWrong and
                CameraTimeBeforeCorrection (D-1036).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            cameras = sorted(self._live_camera_identifiers())
            stations = sorted(station.code for station in self._find_stations())
            cards = card_lists(card.identifier for card in self._find_memory_cards())
        return FormLists(
            cameras=tuple(cameras),
            stations=tuple(stations),
            cards=cards.cards,
            other_card_spellings=cards.other_spellings,
            proposed_questions=_CLOCK_QUESTIONS,
        )

    def get_import_preview(self, coordinator: PersonId, request: ImportRequest) -> ImportPreview:
        """Returns the visits and deployments that an Epicollect or register import would create.

        Use-case steps: UC-13 V6.1, UC-13 V9.1.

        Preconditions:
            P3: A register file, when given, is an export of the Epicollect project in CSV or JSON,
                and it is not damaged (UC-13 E10, UC-13 V6.1, D-676).
            P4: The form's questions match the saved mapping, or she matched the changed ones again
                (UC-13 E8, UC-13 V6.1, UC-13 V9.1).

        Effects outside PACHA's files:
            Reads the entries of the Epicollect5 project for the preview; it changes nothing (UC-13
            V6.1, UC-13 V9.1, D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            request: Every survey of the request exists, and a time zone is given (UC-13 V6.1, UC-13
                V9.1).

        Returns:
            Each field of the result and the data it comes from:
            deployments: the deployments built from the entries by the five rules of D-652, each
                with its visits and doubts (C2, C19).
            cameras: each camera label grouped from its spellings, with whether PACHA proposes it as
                new (C1, C34, D-647, D-789).
            stations: each station grouped from its typed name and GPS reading, with whether PACHA
                proposes it as new, and a doubt when the name matches and the reading is far (C22,
                D-620).
            cards: each card label grouped from its spellings, with whether PACHA proposes it as new
                (C118, D-657).

        Raises:
            ValueError: The register file is no readable export in CSV or JSON, which P3 forbids,
                or the form lacks the action, the time or the camera, which P4 forbids (UC-13 E8,
                E10, D-650, D-676).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        self._refuse_unreadable_file(request.register_file)
        with self._own.bound():
            mapped = self._find_mapping()
        self._refuse_missing_needed_questions(request.register_file, mapped)
        walk = self._walk(request)
        plan = walk.offered()
        with self._own.bound():
            preview = self._preview(plan, request.utc_offset, walk.proposed)
        # She confirms the deployments without doubts at once, and a swap has two sides.
        sides = share_swap_doubts(plan, preview.deployments)
        return preview.model_copy(update={"deployments": sides})

    def get_make_model_mismatch(
        self, coordinator: PersonId, camera: CameraId
    ) -> MakeModelMismatch | None:
        """Returns the make, model or serial number in which the photos disagree with the record.

        Use-case steps: UC-12 E7.1.

        Preconditions:
            P3: The photos name a make, model or serial number, and one of them differs from the
                record (UC-12 E7.1, D-623).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 E7.1).

        Returns:
            Each field of the result and the data it comes from:
            camera: camera, the argument.
            recorded_make: a.cameraMake.name (A37).
            recorded_model: a.cameraModel.name (A38).
            recorded_serial_number: a.serialNumber (C1.serialNumber).
            photos_make: the make the photos name (BC5 view).
            photos_model: the model the photos name (BC5 view).
            photos_serial_number: the serial number the photos name (BC5 view).
            card: the label of the card whose photos name them.
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            a_camera = self._find_camera(camera)
            make, model, _ = self._names_of(a_camera)
        photos = self._ports.photo_names.camera_names_of_last_card(camera)
        recorded = (make, model, a_camera.serial_number)
        if photos is None or not names_disagree(recorded, photos):
            return None
        return MakeModelMismatch(
            camera=camera,
            recorded_make=make,
            recorded_model=model,
            recorded_serial_number=a_camera.serial_number,
            photos_make=photos.camera_make,
            photos_model=photos.camera_model,
            photos_serial_number=photos.serial_number,
            card=photos.card,
        )

    def get_make_model_proposal(
        self, coordinator: PersonId, camera: CameraId
    ) -> MakeModelProposal | None:
        """Returns the make, model and serial number that the camera's photos suggest.

        Use-case steps: UC-12 V6.1.

        Preconditions:
            P3: The camera's make or model is empty, or its serial number is, so the photos can add
                something; a name that differs goes to get_make_model_mismatch (UC-12 V6.1, UC-12
                E7).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            camera: camera, the argument.
            camera_make: the make the photos name (BC5 view, D-623).
            camera_model: the model the photos name (BC5 view, D-623).
            serial_number: the serial number the photos name, when the camera writes one (D-351).
            card: the label of the card whose photos name them.
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            a_camera = self._find_camera(camera)
            make, model, _ = self._names_of(a_camera)
            photos = self._ports.photo_names.camera_names_of_last_card(camera)
            if photos is None:
                return None
            # A name that the photos write in capitals proposes the recorded spelling, so the
            # lists keep one spelling per make and model (D-623).
            proposal = MakeModelProposal(
                camera=camera,
                camera_make=None if make else _listed(CameraMakeRow, photos.camera_make),
                camera_model=None if model else _listed(CameraModelRow, photos.camera_model),
                serial_number=None if a_camera.serial_number else photos.serial_number,
                card=photos.card,
            )
        names = (proposal.camera_make, proposal.camera_model, proposal.serial_number)
        return None if all(name is None for name in names) else proposal

    def get_period_without_work_check(
        self, coordinator: PersonId, deployment: DeploymentId, period: Period
    ) -> PeriodCheck:
        """Returns whether a period without work fits inside the deployment.

        The result adds how many photos and videos the period would cover.

        Use-case steps: UC-13 E12.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 E12.1).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            outside_deployment: true when the deployment's period (C2.period) does not include the
                period (I-09).
            overlapping_deployment: the other deployment of the camera that the period overlaps (A1,
                I-06), empty when none.
            photo_count: the photos inside the period (BC5 view, D-667).
            video_count: the videos inside the period (BC5 view, D-667).
            nights_left_out: the nights the period covers, which leave the effort (D-667).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            current = self._find_deployment(deployment)
            now = self._ports.clock.now()
            outside = falls_outside(period, current.period, current.utc_offset, now)
            if fit_of(period, current.period, current.utc_offset, now) is PeriodFit.NO_NIGHT:
                # A period whose last day does not come after its first holds no instant, so it
                # meets no deployment, covers no medium and leaves no night out (UC-13 E12). Its
                # days still lie inside the deployment or outside it, which the contract reports
                # whatever the nights, so the screen warns of days outside before the coordinator
                # corrects the end (UC-13 E12.1).
                return PeriodCheck(
                    outside_deployment=outside,
                    overlapping_deployment=None,
                    photo_count=0,
                    video_count=0,
                    nights_left_out=0,
                )
            # Each figure reads the days as typed, whatever their fit, so a period that runs past
            # the end names the camera's next deployment, which I-06 keeps clear of the days
            # inside this one (UC-13 E12.1).
            stay = stay_in(period, current.period, current.utc_offset)
            overlapped = self._overlapped_by(current.camera, stay, current.id)
            return PeriodCheck(
                outside_deployment=outside,
                overlapping_deployment=(
                    None if overlapped is None else self._deployment_summary(overlapped, roles)
                ),
                photo_count=self._ports.media.photo_count_in(deployment, stay),
                video_count=self._ports.media.video_count_in(deployment, stay),
                nights_left_out=nights_in(stay, current.utc_offset),
            )

    def get_proposed_previous_deployment(
        self, coordinator: PersonId, camera: CameraId, station: StationId, start: dt.datetime
    ) -> ProposedPreviousDeployment:
        """Returns the deployment that the new one most likely continues at the station.

        The result adds the station's other deployments.

        Use-case steps: UC-13 V1.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-13 V1.2).
            station: A station with this identifier exists (UC-13 V1.2).
            start: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            new_deployment: the deployment of the camera at the station that starts at start (A1,
                A31).
            proposed: the station's deployment that ended last before start, of the same camera when
                the station holds two, or the one that ended last when the camera is neither (D-669,
                D-979).
            station_deployments: the station's deployments (A31), each as a DeploymentSummary.
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            self._find_camera(camera)
            self._find_station(station)
            just_recorded = self._find_deployment_at(camera, station, start)
            if just_recorded is None:
                # The contract has no precondition for it, yet the result names the deployment
                # just recorded, so a call without one answers 404 as an unknown identifier does.
                message = f"no deployment of camera {camera} at station {station} starts at {start}"
                raise UnknownIdentifierError(message)
            others = sorted(
                (x for x in self._live_deployments_at(station) if x.id != just_recorded.id),
                key=_by_start,
            )
            chosen = proposed_previous(
                camera, start, [StationDeployment(x.id, x.camera, x.period) for x in others]
            )
            return ProposedPreviousDeployment(
                new_deployment=just_recorded.id,
                proposed=next(
                    (self._deployment_summary(x, roles) for x in others if x.id == chosen), None
                ),
                station_deployments=tuple(self._deployment_summary(x, roles) for x in others),
            )

    def get_register_erasure_preview(self, coordinator: PersonId) -> RegisterErasurePreview:
        """Returns what erasing the notes of the register would remove.

        The erasure touches visits, typed notes and recordings.

        Use-case steps: UC-51 V6.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-51
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            visits: the visits that hold at least one kept answer (A51).
            typed_notes: the kept answers that hold typed text (C29.text).
            recordings: the kept answers that hold a recording (C29.recording).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            kept = [k for k in self._find_kept_answers() if k.file_state not in OUT_OF_USE]
        return RegisterErasurePreview(
            visits=len({k.visit for k in kept}),
            typed_notes=sum(1 for k in kept if k.text),
            recordings=sum(1 for k in kept if k.recording is not None),
        )

    def get_register_file_problem(
        self, coordinator: PersonId, register_file: str
    ) -> RegisterFileProblem:
        """Returns why the register file cannot be read.

        Use-case steps: UC-13 E10.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            register_file: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            problem: NotAnEpicollectExport, ExcelMatrix (PACHA reads no Excel matrix in version 1,
                D-676) or Damaged (UC-13 E10.1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        return self._file_problem(register_file)

    def get_reopen_offer(self, coordinator: PersonId, deployment: DeploymentId) -> ReopenOffer:
        """Returns whether the deployment that this one replaced can be reopened.

        Use-case steps: UC-13 V17.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V17.1).

        Returns:
            Each field of the result and the data it comes from:
            replaced_deployment: a.previous (A34) as a DeploymentSummary, empty when the deployment
                replaced none.
            offer_available: true when the deployment holds no media, replaced the other deployment
                the same day at the same station, and the replaced camera had no event since the
                swap (D-670).
            replaced_camera_status: the camera's state and station, as get_camera_status gives them
                (UC-13 E1.1, V17.1).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            current = self._find_deployment(deployment)
            replaced = self._find_previous_deployment(deployment)
            media = self._ports.media.media_count(deployment)
            last = None if replaced is None else last_event(self._camera_events(replaced.camera))
            status = None if replaced is None else self._camera_status(replaced.camera)
            free = replaced is None or self._find_active_deployment(replaced.camera) is None
            shown = None if replaced is None else self._deployment_summary(replaced, roles)
        offered = reopen_offered(
            deployment=current,
            media_count=media,
            replaced=replaced,
            last_event_of_replaced_camera=None if last is None else last.id,
            replaced_camera_free=free,
        )
        return ReopenOffer(
            replaced_deployment=shown, offer_available=offered, replaced_camera_status=status
        )

    def get_restore_outcome(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> RestoreOutcome:
        """Returns what the restoring of a deployment did.

        The result gives the deployment, whether the restore can be undone, what the undo would
        change, and what blocks the undo.

        Use-case steps: UC-13 V10.2, UC-13 E13.3.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V10.2,
                UC-13 E13.3).

        Returns:
            Each field of the result and the data it comes from:
            deployment: detailOf(a), the DeploymentDetail of the restored deployment.
            undo_available: true when nothing recorded since depends on the restore (D-674).
            undo_changes: the changes the undo makes: deleted again, the end and the code it had
                before the fixes (D-711).
            undo_blocked_by: the acts that block the undo, such as a period without work recorded
                since (D-674).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            current = self._find_deployment(deployment)
            detail = self._detail_of(current, {Role.COORDINATOR})
            standing = None
            if current.standing_restore is not None:
                standing = StandingRestore.from_text(current.standing_restore)
            blocked = standing is not None and self._deployment_restore_has_dependents(deployment)
        if standing is None:
            # A deployment that no restore stands behind has nothing to undo (UC-13 V10.2).
            return RestoreOutcome(
                deployment=detail, undo_available=False, undo_changes=(), undo_blocked_by=()
            )
        return RestoreOutcome(
            deployment=detail,
            undo_available=not blocked,
            undo_changes=undo_changes(standing, current),
            # BlockReason names one act, the period without work of V10.3, so every record made
            # after the restore shows as that act (FRQ3-9 of docs/design/field-register.md).
            undo_blocked_by=(BlockReason.PERIOD_WITHOUT_WORK_RECORDED,) if blocked else (),
        )

    def get_restore_undo_preview(
        self, coordinator: PersonId, camera: CameraId
    ) -> RestoreUndoPreview:
        """Returns what undoing the restore of the camera would change, or what blocks the undo.

        Use-case steps: UC-12 V4.undo.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V4.undo.1).

        Returns:
            Each field of the result and the data it comes from:
            changes: the camera is deleted again, and the identifier it had before the fix returns
                (D-674, D-711).
            blocked_by: the first record made since the restore that depends on it, empty when
                nothing does (D-674).

        Raises:
            LookupError: No restore of the camera stands, because none happened or an undo
                reversed it.
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            a_camera = self._find_camera(camera)
            before = a_camera.record_before_restore()
            blocked_by = self._camera_restore_blocker(camera)
        changes = [keyed(UndoChange.DELETED_AGAIN)]
        if before.identifier != a_camera.identifier:
            changes.append(keyed(UndoChange.IDENTIFIER_RETURNS, before.identifier))
        return RestoreUndoPreview(changes=tuple(changes), blocked_by=blocked_by)

    def get_result_change_preview(
        self, coordinator: PersonId, camera: CameraId
    ) -> ResultChangePreview:
        """Returns what changing the result of the camera's last retrieval would change.

        The change touches the camera's state and the nights that leave or return to the effort.

        Use-case steps: UC-12 V8.1.

        Preconditions:
            P3: The camera's last event is a retrieval, and the camera has no deployment later than
                it (UC-12 V8.1, UC-12 E9).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V8.1).

        Returns:
            Each field of the result and the data it comes from:
            event: last.id, the retrieval event (A35).
            new_result: the other result: failed for a working retrieval, working for a failed one
                (D-626).
            new_state: Faulty or Registered, as the new result says (C1.state, derived; D-612).
            nights_leaving_effort: the nights of the period without work that the new result adds
                (D-784), empty otherwise.
            nights_returning_to_effort: the nights of the period without work that the new result
                removes (D-784), empty otherwise.

        Raises:
            CameraHasLaterDeployment: The camera has a deployment from the retrieval's day on,
                which blocks the change too (UC-12 E9, D-625, D-910).
            ValueError: The last event that stands is no retrieval that ended a deployment, which
                P3 forbids.
            LookupError: The register holds no such camera, or no event of the camera stands on
                this computer yet.
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            # P2 names a camera that the screen listed, so _find_camera answers a missing one
            # with 404 before its history is read.
            self._find_camera(camera)
            last = standing_last(self._camera_events(camera))
            scene = self._event_scene(camera, last.id)
            ended = scene.ended
            if last.kind not in RETRIEVALS or ended is None:
                message = f"the last event {last.kind.value} is no retrieval with a result"
                raise ValueError(message)
            working = last.kind is CameraEventKind.RETRIEVED_AND_WORKING
            # A working retrieval turned failed adds the period from the last moment the camera
            # is known to have worked; its own visit, typed wrong, shows nothing (D-784, D-664).
            leaving = None
            if working and ended.period.end is not None:
                end = ended.period.end
                start = min(self._last_known_working(ended, visits_before=end), end)
                leaving = nights_in(Interval(start, end), ended.utc_offset)
            returning = self._failed_nights(ended, last.kind)
        scene.refuse_later()
        return ResultChangePreview(
            event=last.id,
            new_result=RetrievalResult.RETRIEVED_FAILED
            if working
            else RetrievalResult.RETRIEVED_WORKING,
            new_state=CameraState.FAULTY if working else CameraState.REGISTERED,
            nights_leaving_effort=leaving,
            nights_returning_to_effort=returning,
        )

    def get_survey(self, member: PersonId, survey: SurveyId) -> SurveyDetail:
        """Returns one survey with its area, contributors, deployments and trap-nights.

        What a role sees follows the survey's rules.

        Use-case steps: UC-35 main-update.2, UC-35 main-retrieve.1, UC-35 V2.4, UC-35 V3.4, UC-35
        E5.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-35 pre).
            survey: A survey with this identifier exists (UC-35 main-update.2, UC-35
                main-retrieve.1, UC-35 V2.4, UC-35 V3.4, UC-35 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            survey: a.id.
            code: a.code (C4.code).
            name: a.name (C4.name).
            period: a.period (C4.period).
            design: a.samplingDesign (C4.samplingDesign).
            state: Deleted when a.deletedAt is set, else Live (C4.deletedAt).
            area: a.area (C4.area, derived) exact for coordinators; a.generalisedArea
                (C4.generalisedArea, derived) for experts and specialists; empty for annotators and
                ML practitioners (QA-0, D-354, D-791).
            contributors: a.contributors (A52): name, kind, whether the member has an account, the
                role and, for coordinators only, the member; experts and specialists see
                institutions and members' display names only, never a person typed by hand
                (D-928).
            deployments: a.deployments (A2) with code, state and the nights each counts inside the
                survey's period (D-609); empty for annotators and ML practitioners (D-791, D-675).
            trap_nights: a.trapNights (C4.trapNights, derived).
            species: the species with a field at Final in the survey's sequences, to date (BC1 view,
                D-607).
        """
        with self._own.bound():
            a_survey = self._find_survey(survey)
            detail = self._describe(a_survey, self._ports.people.roles_in_force(member))
        # The version she reads is the one that her next change must find (UC-35 E5).
        self._reads.note_read(member, survey, a_survey.current_record())
        return detail

    def get_survey_by_name(self, coordinator: PersonId, name: str) -> SurveyDetail:
        """Returns the survey that carries the name, which is unique in the organisation.

        Deleted surveys do not count. Use-case steps: UC-35 main-create.2, UC-35 E1.1.

        Preconditions:
            P2: A survey that is not deleted carries the name (UC-35 main-create.2, UC-35 E1.1,
                I-82).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            survey: a.id.
            code: a.code (C4.code).
            name: a.name (C4.name).
            period: a.period (C4.period).
            design: a.samplingDesign (C4.samplingDesign).
            state: Live, since the survey is not deleted.
            area: a.area (C4.area, derived), exact because a coordinator asks.
            contributors: a.contributors (A52), each account with its member.
            deployments: a.deployments (A2).
            trap_nights: a.trapNights (C4.trapNights, derived).
            species: the species with a field at Final, to date (BC1 view).
        """
        with self._own.bound():
            a_survey = self._find_survey_by_name(name)
            if a_survey is None:
                # P2: she typed the name of a listed survey, so the local API answers 404.
                message = f"no survey that is not deleted is called {name}"
                raise UnknownIdentifierError(message)
            # Only a coordinator asks by name, so the area is exact (UC-35 main-create.2).
            detail = self._describe(a_survey, {Role.COORDINATOR})
        self._reads.note_read(coordinator, a_survey.id, a_survey.current_record())
        return detail

    def get_survey_deletion_warning(
        self, coordinator: PersonId, survey: SurveyId
    ) -> SurveyDeletionWarning:
        """Returns how many deployments the survey groups.

        The result also names those that still count in another survey.

        Use-case steps: UC-35 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            deployments: the deployments of a (A2) that are not deleted.
            counted_elsewhere: each of those that belongs to another survey that is not deleted,
                with its code, that survey's name and the nights it counts there (D-608, D-609).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_survey(survey)
            grouped = sorted(self._live_deployments_of(survey), key=_by_code)
            elsewhere = [
                SharedDeployment(
                    deployment=deployment.id,
                    code=deployment.code,
                    other_survey=other.name,
                    nights=self._nights_inside(deployment, other.period),
                )
                for deployment in grouped
                for other in self._other_live_surveys(deployment.id, survey)
            ]
        return SurveyDeletionWarning(deployments=len(grouped), counted_elsewhere=tuple(elsewhere))

    def get_survey_period(self, expert: PersonId, survey: SurveyId) -> Period:
        """Returns the period of a survey.

        Use-case steps: UC-23 E7.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            survey: A survey with this identifier exists (UC-23 E7.1).

        Returns:
            Each field of the result and the data it comes from:
            start: a.period.start (C4.period).
            end: a.period.end (C4.period).
        """
        raise NotImplementedError

    def get_survey_period_check(
        self,
        coordinator: PersonId,
        start: dt.datetime,
        end: dt.datetime | None,
        surveys: set[SurveyId],
    ) -> SurveyPeriodCheck:
        """Returns whether the deployment's dates fall inside each survey's period.

        The result adds how many of its nights fall outside all of these periods.

        Use-case steps: UC-13 E5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            start: The contract states no precondition on this argument.
            end: The contract states no precondition on this argument.
            surveys: Every survey exists (UC-13 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            survey_periods: each survey of the argument with its id, name and period (C4.name,
                C4.period).
            nights_outside_all_surveys: the nights between start and end that fall outside every
                survey's period (D-609).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            found = sorted(self._find_surveys(surveys), key=_by_name)
            outside = self._nights_outside(start, end, surveys)
        return SurveyPeriodCheck(
            survey_periods=tuple(
                SurveyPeriod(survey=x.id, survey_name=x.name, period=shown_period(x.period))
                for x in found
            ),
            nights_outside_all_surveys=outside,
        )

    def get_survey_restore_undo_preview(
        self, coordinator: PersonId, survey: SurveyId
    ) -> SurveyRestoreUndoPreview:
        """Returns what undoing the restore of the survey will change.

        When an act blocks the undo, the result names that act instead.

        Use-case steps: UC-35 V2.4a.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 V2.4a).

        Returns:
            Each field of the result and the data it comes from:
            changes: the survey is deleted again, and the name it had before the fix returns (D-674,
                D-711).
            blocked_by: the first act since the restore that blocks the undo: a change of the
                survey, an added or removed deployment, or an exported package (UC-35 V2.4, D-674).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            a_survey = self._find_survey(survey)
            before = a_survey.record_before_restore()
            grouped = self._live_deployments_of(survey)
            nights = self._trap_nights(a_survey.period, {deployment.id for deployment in grouped})
            blocked_by = self._restore_blocker(a_survey)
        changes = [keyed(UndoChange.DELETED_AGAIN)]
        if before.name != a_survey.name:
            changes.append(keyed(UndoChange.NAME_RETURNS, before.name))
        changes.append(keyed(UndoChange.DEPLOYMENTS_STOP_COUNTING, len(grouped)))
        changes.append(keyed(UndoChange.TRAP_NIGHTS_STOP_COUNTING, nights))
        return SurveyRestoreUndoPreview(changes=tuple(changes), blocked_by=blocked_by)

    def get_survey_state(self, coordinator: PersonId, survey: SurveyId) -> SurveyState:
        """Returns whether the survey is live or deleted.

        Use-case steps: UC-35 main-delete.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists (UC-35 main-delete.2).

        Returns:
            Each field of the result and the data it comes from:
            state: Deleted when a.deletedAt is set, else Live (C4.deletedAt).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            a_survey = self._find_survey(survey)
        return SurveyState.LIVE if a_survey.deleted_at is None else SurveyState.DELETED

    def get_trap_nights_change(
        self, coordinator: PersonId, survey: SurveyId, changes: SurveyChanges
    ) -> TrapNightsChange:
        """Returns how the changes would alter the survey's trap-nights.

        The result gives the trap-nights before and after the whole change.

        Use-case steps: UC-35 E3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 E3.1).
            changes: Every deployment that the changes add or remove exists (UC-35 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            before: a.trapNights (C4.trapNights, derived).
            after: the trap-nights the survey would count after the new period and the added and
                removed deployments, once for the whole save (UC-35 E3.1, D-609).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            return self._trap_nights_change(self._find_survey(survey), changes)

    def get_undo_preview(self, coordinator: PersonId, camera: CameraId) -> UndoPreview:
        """Returns what undoing the camera's last event would change.

        The result gives the event, the state it returns to, a deployment it reopens and a newer
        deployment it deletes.

        Use-case steps: UC-12 V5.1, UC-12 V7.1.

        Preconditions:
            P3: The camera has no deployment later than its last event, and no newer deployment of
                another camera at the station holds media (UC-12 V5.2, UC-12 E8, UC-12 E9).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V5.1, UC-12
                V7.1).

        Returns:
            Each field of the result and the data it comes from:
            event: last.id, the camera's last event that no correction undid (A35, A36).
            event_kind: last.kind (C30.kind).
            returns_to_state: the state the camera had before that event (C1.state, derived).
            reopens_deployment: true when the event ended a deployment (A253, D-624).
            nights_returned_to_effort: the nights of the period without work that a retrieval with a
                failure added, empty for other events (D-666, D-784).
            newer_deployment: the newer deployment of another camera at the station that the undo
                also deletes (D-625), empty when none.
            offers_result_change: true when the event is a retrieval (D-626, D-636).

        Raises:
            CameraHasLaterDeployment: The camera has a deployment from the event's day on (UC-12
                E9, D-625), so get_undo_refusal says why.
            NewerDeploymentHoldsMedia: A newer deployment of another camera at the station holds
                photos or videos (UC-12 E8, D-625).
            ValueError: The last event that stands is the registration, which no undo takes back.
            LookupError: The register holds no such camera, or no event of the camera stands on
                this computer yet.
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            # P2 names a camera that the screen listed, so _find_camera answers a missing one
            # with 404 before its history is read.
            self._find_camera(camera)
            events = self._camera_events(camera)
            last = standing_last(events)
            scene = self._event_scene(camera, last.id)
            ended = scene.ended
            replacing = None if ended is None else self._find_replacing_deployment(ended.id)
            held = 0 if replacing is None else self._ports.media.media_count(replacing.id)
            failed = self._failed_nights(ended, last.kind)
            deployed = ended is not None or self._find_active_deployment(camera) is not None
            newer = None if replacing is None else self._deployment_summary(replacing, roles)
        # The preview refuses as the undo itself would, in the same order: the registration,
        # a later deployment of the camera, then a newer deployment that holds media (UC-12 V5.2).
        if last.kind is CameraEventKind.REGISTERED:
            message = "the registration is no event that an undo takes back"
            raise ValueError(message)
        scene.refuse_later()
        if replacing is not None and held > 0:
            message = f"{replacing.code} holds {held} photos or videos"
            raise NewerDeploymentHoldsMedia(message)
        return UndoPreview(
            event=last.id,
            event_kind=last.kind,
            returns_to_state=state_after_undo(events, last, deployed_after=deployed),
            reopens_deployment=ended is not None,
            nights_returned_to_effort=failed,
            newer_deployment=newer,
            offers_result_change=last.kind in RETRIEVALS,
        )

    def get_undo_refusal(self, coordinator: PersonId, camera: CameraId) -> UndoRefusal:
        """Returns why the camera's last event cannot be undone.

        Use-case steps: UC-12 E8.1, UC-12 E9.1.

        Preconditions:
            P3: The camera has a deployment later than its last event, or a newer deployment of
                another camera at the station holds media (UC-12 E8.1, UC-12 E9.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 E8.1, UC-12
                E9.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: LaterDeployment when the camera has a deployment after the event (E9, D-625,
                D-910), else NewerDeploymentHoldsMedia (E8).
            later_deployment: the later deployment, or the newer deployment of another camera, as a
                DeploymentSummary.
            ended_deployment: the deployment that the event ended (A253), whose retrieval result she
                can correct in UC-13 (D-784).
            offers_result_change: true when the event is a retrieval and the refusal is E8 (D-626).

        Raises:
            ValueError: Nothing blocks the undo, which P3 forbids; get_undo_preview answers then.
            LookupError: The register holds no such camera, or no event of the camera stands on
                this computer yet.
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            # P2 names a camera that the screen listed, so _find_camera answers a missing one
            # with 404 before its history is read.
            self._find_camera(camera)
            last = standing_last(self._camera_events(camera))
            scene = self._event_scene(camera, last.id)
            replacing = self._replacing_with_media(scene.ended)
            ended = None if scene.ended is None else self._deployment_summary(scene.ended, roles)
            if scene.later is not None:
                reason, blocking = UndoRefusalReason.LATER_DEPLOYMENT, scene.later
            elif replacing is not None:
                reason, blocking = UndoRefusalReason.NEWER_DEPLOYMENT_HOLDS_MEDIA, replacing
            else:
                message = f"nothing blocks the undo of the last event of {scene.camera.identifier}"
                raise ValueError(message)
            later = self._deployment_summary(blocking, roles)
        # Only a retrieval has a result to change, and a later deployment of the camera blocks
        # that change too, so only the refusal of E8 offers it (UC-12 E8, E9, D-626).
        offers = (
            last.kind in RETRIEVALS and reason is UndoRefusalReason.NEWER_DEPLOYMENT_HOLDS_MEDIA
        )
        return UndoRefusal(
            reason=reason,
            later_deployment=later,
            ended_deployment=ended,
            offers_result_change=offers,
        )

    def join_deployment_group(
        self, coordinator: PersonId, deployment: DeploymentId, previous: DeploymentId
    ) -> None:
        """Links a deployment to the one it continues.

        Both deployments stand at the same station, and their recording time adds up. Use-case
        steps: UC-13 V1.3.

        Preconditions:
            P4: The two deployments stand at the same station, differ, and neither is already linked
                on that side (UC-13 V1.2, UC-13 V1.3, I-08).

        Postconditions:
            Q1: The new deployment names the deployment before it, and both belong to one deployment
                group.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V1.3).
            previous: A deployment with this identifier exists and is not deleted (UC-13 V1.3,
                D-669, D-979).
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
            before = self._find_deployment(previous)
        self._append_seen(coordinator, current.add_previous(before))

    def list_camera_restore_conflicts(
        self, coordinator: PersonId, camera: CameraId
    ) -> list[RestoreConflict]:
        """Lists what stops a deleted camera from coming back, each with a proposed fix.

        Use-case steps: UC-12 V4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is deleted (UC-12 V4.1).

        Returns:
            Each field of the result and the data it comes from:
            conflict: #IdentifierTaken when a camera that is not deleted now holds the identifier
                (I-03, D-674).
            proposed_fix: the fix of another identifier, with a free identifier near the old one
                (D-674).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_camera(camera)
            return self._camera_restore_conflicts(camera)

    def list_cameras(
        self, member: PersonId, state: CameraState | None, owner: OwnerId | None
    ) -> list[CameraSummary]:
        """Lists the cameras of the organisation that are not deleted.

        A state and an owner, when given, narrow the list.

        Use-case steps: UC-12 Delete, step 2, UC-12 Listing, step 1.

        Preconditions:
            P3: Only a coordinator filters by owner (UC-12 Listing, step 1, D-616, D-635).

        Args:
            member: A person with this identifier exists in the organisation (UC-12 pre).
            state: The contract states no precondition on this argument.
            owner: When an owner is given, it exists (UC-12 Delete, step 2, UC-12 Listing, step 1).

        Returns:
            Each field of the result and the data it comes from:
            camera: c.id, the hidden identifier of the camera's record (C1; D-348).
            identifier: c.identifier (C1.identifier).
            camera_make: c.cameraMake.name (A37).
            camera_model: c.cameraModel.name (A38).
            owner: c.owner.name (A40), coordinators only (D-635).
            state: c.state (C1.state, derived).
            station: the code of the station of the camera's Active deployment (A1, A31), empty when
                none.
            deleted: c.deletedAt->notEmpty() (C1.deletedAt); false for every camera of this list.

        Raises:
            shared_kernel.errors.InvalidInputError: A member who is no coordinator filters by
                owner, which P3 forbids.
        """
        roles = self._ports.people.roles_in_force(member)
        if owner is not None and Role.COORDINATOR not in roles:
            # Only a coordinator sees the owners, so a filter by owner would show them (D-635).
            field, message = "owner", "only a coordinator filters the cameras by owner"
            raise InvalidInputError(field, message)
        with self._own.bound():
            found = sorted(self._find_cameras(state, owner), key=_by_identifier)
            return [self._camera_summary(a_camera, roles) for a_camera in found]

    def list_card_entries(
        self, coordinator: PersonId, station: StationId, first_photo_time: dt.datetime
    ) -> list[EntryOffer]:
        """Lists the Epicollect entries that fit the card's first photo.

        Use-case steps: UC-14 V11.1.

        Effects outside PACHA's files:
            Reads the Epicollect5 entries of the station; it changes nothing (UC-14 V11.1, D-363,
            relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, UC-13 pre).
            station: A station with this identifier exists (UC-14 V11.1).
            first_photo_time: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            entry: the entry's Epicollect identifier (C79.identifier).
            action: the visit action the entry records (C19.action).
            moment: the time typed in the entry, or the time the phone created it (C19.moment).
            camera_label: the camera label typed in the entry.
            station_label: the station name typed in the entry (C79.stationName).
            registered: true when PACHA already holds the entry (A192, D-654).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When the register holds no station
                with this identifier, against P2, so the local API answers 404.
        """
        with self._own.bound():
            self._find_station(station)
            # The proposal shows each visit at the moment that registering it would record, so
            # a typed time takes the offset of register_deployment_from_entries (UC-13 V9.1).
            utc_offset = self._last_utc_offset(coordinator)
            read = self._ports.epicollect.read_entries_of_station(station, first_photo_time, None)
            return self._offers_of(entries_around(read, first_photo_time, utc_offset), utc_offset)

    def list_changed_questions(
        self, coordinator: PersonId, register_file: str | None
    ) -> list[ChangedQuestion]:
        """Lists the form questions that differ from the saved mapping.

        Use-case steps: UC-13 E8.1.

        Effects outside PACHA's files:
            Reads the questions of the Epicollect5 form to compare them with the mapping; it changes
            nothing (UC-13 E8.1, D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            register_file: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            question: the question's title as the form or file words it (strike S11,
                MappedQuestion).
            change: New for a question the mapping lacks, Renamed for a changed title, Missing for a
                mapped question the form lacks (UC-13 E8.1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        questions = self._ports.epicollect.read_questions(register_file)
        with self._own.bound():
            mapping = self._find_mapping()
        return self._compare_questions(questions, mapping)

    def list_coordinate_problems(
        self, coordinator: PersonId, coordinates: Position | None, surveys: set[SurveyId]
    ) -> list[CoordinateProblem]:
        """Lists the problems of a station position against the surveys' areas.

        Use-case steps: UC-13 E4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            coordinates: The contract states no precondition on this argument.
            surveys: Every survey exists (UC-13 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: Missing without coordinates, Invalid out of range, FarFromOtherDeployments beyond
                the organisation's distance setting (UC-13 E4.1).
            distance: the distance to the nearest other deployment of the surveys, for the far case
                only.
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            return self._coordinate_problems(coordinates, surveys)

    def list_date_conflicts(self, coordinator: PersonId, dates: DatesToCheck) -> list[DateConflict]:
        """Lists the clashes between the given dates and the camera's other deployments.

        Use-case steps: UC-13 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            dates: The camera exists, and a deployment named exists (UC-13 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: EndBeforeStart, DateInFuture (later than today by the trusted clock),
                OverlapsOtherDeployment (I-06), VisitBeforePlacement or VisitAfterEnd (UC-13 E2.1).
            conflicting_deployment: the other deployment of the camera that the period overlaps, as
                a DeploymentSummary, empty for the other kinds.
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            found = self._date_conflicts(dates)
            overlapped = None
            if dates.start is not None:
                wanted = Interval(dates.start, dates.end)
                overlapped = self._overlapped_by(dates.camera, wanted, dates.deployment)
            # The commands only need to know that a clash exists; the screen names the deployment
            # that the period overlaps (UC-13 E2.1).
            return [
                DateConflict(
                    kind=conflict.kind,
                    conflicting_deployment=(
                        self._deployment_summary(overlapped, roles)
                        if conflict.kind is DateConflictKind.OVERLAPS_OTHER_DEPLOYMENT
                        and overlapped is not None
                        else None
                    ),
                )
                for conflict in found
            ]

    def list_deleted_cameras(self, coordinator: PersonId) -> list[DeletedCameraOffer]:
        """Lists the deleted cameras that can be restored, each marked when the restore needs a fix.

        Use-case steps: UC-12 V4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            camera: summaryOf(c), a CameraSummary with deleted = true.
            needs_fix: restoreConflicts(c)->notEmpty(): another camera that is not deleted now uses
                the identifier (D-674).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            deleted = sorted(self._find_deleted_cameras(), key=_latest_deleted_camera)
            return [
                DeletedCameraOffer(
                    camera=self._camera_summary(a_camera, roles),
                    needs_fix=bool(self._camera_restore_conflicts(a_camera.id)),
                )
                for a_camera in deleted
            ]

    def list_deleted_deployments(self, coordinator: PersonId) -> list[DeletedDeploymentOffer]:
        """Lists the deployments that were deleted and can be restored.

        A deployment whose restore needs a fix carries a mark.

        Use-case steps: UC-13 V10.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            deployment: summaryOf(x), a DeploymentSummary.
            needs_fix: restoreConflicts(x)->notEmpty(): the camera is deployed elsewhere, faulty,
                lost or retired, the period overlaps another deployment, or another deployment uses
                the code (D-674).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            deleted = sorted(self._find_deleted_deployments(), key=_latest_deleted_deployment)
            return [
                DeletedDeploymentOffer(
                    deployment=self._deployment_summary(x, roles),
                    needs_fix=bool(self._deployment_restore_conflicts(x)),
                )
                for x in deleted
            ]

    def list_deleted_surveys(self, coordinator: PersonId) -> list[DeletedSurveyItem]:
        """Lists the surveys that were deleted and can be restored.

        A survey whose restore needs a fix carries a mark.

        Use-case steps: UC-35 V2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            survey: s.id.
            code: s.code (C4.code).
            name: s.name (C4.name).
            deleted_at: s.deletedAt (C4.deletedAt).
            needs_fix: true when a survey that is not deleted now uses the name (I-82, D-674).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            deleted = sorted(self._find_deleted_surveys(), key=_newest_deletion_first)
            return [
                DeletedSurveyItem(
                    survey=a_survey.id,
                    code=a_survey.code,
                    name=a_survey.name,
                    deleted_at=_deletion_of(a_survey),
                    needs_fix=bool(self._survey_restore_conflicts(a_survey.id)),
                )
                for a_survey in deleted
            ]

    def list_deployment_rebuilds(
        self, coordinator: PersonId, visit_changes: VisitChanges
    ) -> list[DeploymentRebuild]:
        """Lists the deployments that the visit changes would rebuild, each before and after.

        Use-case steps: UC-13 V14.2, UC-13 V16.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            visit_changes: Every visit that a choice, a deletion or a card move names exists (UC-13
                V14.2, UC-13 V16.2).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id, a deployment that one of the changed visits belongs to, that one
                moves to (A42), or that a visit with a new time started (D-649).
            before: its start, end, cards and trap-nights now (C2.period, C2.trapNights).
            after: the same, built again from the visits that remain, by the five rules (D-652).
            doubts: the doubts of the rebuilt deployment, each with its proposed fix (UC-13 V14.3,
                V16.3).

        Raises:
            LookupError: A correction names a visit or a camera that the register does not hold.
            ValueError: She accepted the form's answer for a visit's station or card, which
                confirm_visit_changes cannot record, or for a visit without an entry, or a
                camera label that names no camera. A correction that names a deleted camera or
                an answer that a choice names too is refused as well, and so are new dates that
                would leave one camera in two deployments at once (I-06).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            changes = self._visit_change_act(visit_changes)
            ends = {r.doubt: r.end_date for r in visit_changes.doubt_resolutions if r.end_date}
            rebuilds: list[DeploymentRebuild] = []
            touched = self._affected_deployments(visit_changes) | {
                self._find_deployment(deployment) for deployment in changes.touched
            }
            for current, after in self._rebuild_each(touched, changes, ends):
                rebuilds.append(
                    DeploymentRebuild(
                        deployment=current.id,
                        before=self._snapshot(current, changes, after=False),
                        after=self._snapshot(after, changes, after=True),
                        doubts=(
                            *changes.doubts.get(current.id, ()),
                            *self._rebuild_doubts(after, ends),
                        ),
                    )
                )
        return rebuilds

    def list_deployment_restore_conflicts(
        self, coordinator: PersonId, deployment: DeploymentId
    ) -> list[DeploymentRestoreConflict]:
        """Lists what stops a deleted deployment from coming back, each with a proposed fix.

        Use-case steps: UC-13 E13.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is deleted (UC-13 E13.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: CameraUnavailable, PeriodOverlap or IdentifierTaken (the code), by the three
                conflicts of E13 (UC-13 E13).
            camera_status: the camera's state and station when the camera is deployed elsewhere,
                faulty, lost or retired.
            conflicting_deployment: the deployment whose period overlaps, as a DeploymentSummary.
            proposed_fix: an end of the restored deployment before the conflict, or another code
                (D-674).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            found = self._find_deployment(deployment)
            if found.deleted_at is None:
                # P2 offers only a deleted deployment. One that came back has no conflict, since
                # nothing stops it from being there (UC-13 V10).
                return []
            return self._deployment_restore_conflicts(found)

    def list_deployments(
        self,
        member: PersonId,
        filter: DeploymentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[DeploymentSummary]:
        """Lists the deployments that match the filter, each under every survey it belongs to.

        Use-case steps: UC-13 Listing, step 1.

        Args:
            member: A person with this identifier exists in the organisation (UC-13 pre).
            filter: Every survey, camera and purpose that the filter names exists (UC-13 Listing,
                step 1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            code: x.code (C2.code).
            camera: x.camera.id (A1).
            station: x.station.id (A31).
            place: the place of x.station: its code, generalised position and height band to every
                role; the exact coordinates, location name, height and habitat to a coordinator only
                (D-354, D-672).
            start: x.period.start (C2.period).
            end: x.period.end (C2.period), empty while Active.
            state: x.state (C2.state, derived).
            trap_nights: x.trapNights (C2.trapNights, derived).
        """
        roles = self._ports.people.roles_in_force(member)
        with self._own.bound():
            found = sorted(self._find_deployments(filter), key=_by_start)
            return [self._shown_summary(x, roles) for x in found]

    def list_deployments_naming_camera(
        self, coordinator: PersonId, camera: CameraId
    ) -> list[DeploymentSummary]:
        """Lists the deployments that use the camera.

        The warning of a deletion then says how many there are and which one is open.

        Use-case steps: UC-12 E3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            code: x.code (C2.code).
            camera: x.camera.id (A1).
            station: x.station.id (A31).
            place: the place of x.station: its code, generalised position and height band to every
                role; the exact coordinates, location name, height and habitat to a coordinator only
                (D-354, D-672).
            start: x.period.start (C2.period).
            end: x.period.end (C2.period), empty while Active.
            state: x.state (C2.state, derived).
            trap_nights: x.trapNights (C2.trapNights, derived).
        """
        roles = self._ports.people.roles_in_force(coordinator)
        with self._own.bound():
            self._find_camera(camera)
            named = sorted(self._live_deployments(camera), key=_by_start)
            return [self._deployment_summary(deployment, roles) for deployment in named]

    def list_deployments_to_add(
        self,
        coordinator: PersonId,
        survey: SurveyId,
        filter: DeploymentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[DeploymentToAdd]:
        """Lists the deployments that the coordinator may add to the survey.

        Each deployment comes with the nights it would count inside the survey's period.

        Use-case steps: UC-35 V3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 V3.1).
            filter: Every survey, camera and purpose that the filter names exists (UC-35 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            code: x.code (C2.code).
            nights_counted: the nights of x inside the survey's period, without periods without work
                and the other nights that leave the effort (D-609, D-648, D-668, D-981).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            a_survey = self._find_survey(survey)
            grouped = self._grouped_by(survey)
            found = [x for x in self._find_deployments(filter) if x.id not in grouped]
            return [
                DeploymentToAdd(
                    deployment=deployment.id,
                    code=deployment.code,
                    nights_counted=self._nights_inside(deployment, a_survey.period),
                )
                for deployment in sorted(found, key=_by_code)
            ]

    def list_deployments_with_issues(
        self, expert: PersonId, filters: AnalysisFilters
    ) -> list[DeploymentIssue]:
        """Lists the deployments of the scope that lack coordinates or carry timestamp issues.

        Each deployment comes with its spans marked «hora no recuperable».

        Use-case steps: UC-21 E2.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, camera, card and deployment that the filters name exists (UC-21
                E2.1).

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            missing_coordinates: x.station.position->isEmpty() (A31, C22.position).
            unrecoverable_spans: the spans of x whose time import cannot rebuild, marked hora no
                recuperable (C2.timestampIssues, D-981).
        """
        raise NotImplementedError

    def list_form_questions(self, coordinator: PersonId) -> list[FormQuestion]:
        """Lists the questions of the connected Epicollect form.

        Use-case steps: UC-13 V8.2.

        Preconditions:
            P2: The organisation has an Epicollect connection (UC-13 V8.2).

        Effects outside PACHA's files:
            Reads the questions of the Epicollect5 form; it changes nothing (UC-13 V8.2, D-363,
            relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            position: the question's position in the form (Epicollect form definition).
            title: the question's title as the form words it.
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        questions = self._ports.epicollect.read_questions(None)
        return sorted(questions, key=lambda q: (q.position, q.title))

    def list_import_doubts(
        self, coordinator: PersonId, request: ImportRequest
    ) -> list[ImportDoubt]:
        """Lists the import's entries that PACHA cannot place without the coordinator's decision.

        Each entry comes with a reason and a proposed fix.

        Use-case steps: UC-13 E14.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            request: Every survey of the request exists, and a time zone is given (UC-13 E14.1).

        Returns:
            Each field of the result and the data it comes from:
            doubt: the doubt's identifier in this import.
            kind: the doubt's kind: NewStationFarFromName, MissingRetrieval, SameCameraAtTwoPlaces,
                MoveToNewStation, VisitWithoutDeployment, PlacementNotInRegister,
                EntryWithoutCameraLabel, SwapWithoutCameraBrought or UnrecoverableTimes (D-652,
                D-981).
            reason: why the visits cannot all be true, or what a deployment lacks (UC-13 E14.1).
            proposed_fix: the fix PACHA proposes and never applies silently (D-652).
            built_deployment: the built deployment the doubt marks, when it marks one.
            visit: the visit the doubt marks, when it marks one.

        Raises:
            ValueError: The register file is no readable export in CSV or JSON, or the form lacks
                the action, the time or the camera, which P3 and P4 of get_import_preview forbid
                (UC-13 E8, E10, D-650, D-676).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        self._refuse_unreadable_file(request.register_file)
        with self._own.bound():
            mapped = self._find_mapping()
        self._refuse_missing_needed_questions(request.register_file, mapped)
        walk = self._walk(request)
        with self._own.bound():
            built = self._preview(walk.offered(), request.utc_offset, walk.proposed).deployments
        return self._doubts_of(list(built))

    def list_possible_camera_events(
        self, coordinator: PersonId, camera: CameraId
    ) -> set[CameraEventKind]:
        """Lists the event kinds that the camera's state allows next.

        Use-case steps: UC-12 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: the transitions that C1.state allows from the camera's state (Registered,
                Deployed, Faulty, Lost, Retired), each kind once; a retrieval opens the visit form
                of UC-13 (UC-12 Update, step 1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            return self._find_camera(camera).possible_events()

    def list_registered_entries(
        self, coordinator: PersonId, entries: set[EpicollectEntryId]
    ) -> list[RegisteredEntry]:
        """Lists the Epicollect entries that PACHA already holds.

        Use-case steps: UC-13 E11.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            entries: Each identifier is an entry of the confirmation that PACHA refused as already
                registered (UC-13 E11.1).

        Returns:
            Each field of the result and the data it comes from:
            entry: e, the entry's identifier (C79.identifier).
            registered_by: entryRecord(e).importedBy.id (A193).
            registered_at: entryRecord(e).importedAt (C79.importedAt).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            found = sorted(self._find_entries(entries), key=lambda e: (e.imported_at, str(e.id)))
        return [
            RegisteredEntry(entry=e.id, registered_by=e.imported_by, registered_at=e.imported_at)
            for e in found
        ]

    def list_registration_outcomes(
        self, coordinator: PersonId, identifiers: list[str]
    ) -> list[RegistrationOutcome]:
        """Lists what happened to each identifier of a table registration.

        Each identifier was created, skipped or refused.

        A skipped identifier was either proposed for restore or left out. Use-case steps: UC-12
        V3.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            identifiers: Each identifier is one of the rows she gave to create_cameras (UC-12 V3.2).

        Returns:
            Each field of the result and the data it comes from:
            identifier: i, the identifier of the row.
            outcome: Registered when a camera of the table now holds it, RestoreProposed when a
                deleted camera of the same owner holds it, Refused when a live camera held it
                before, LeftOut when she left the row out (UC-12 V3.2, D-789).
            holder: the summary of the camera that holds the identifier, empty when none.
        """
        roles = self._ports.people.roles_in_force(coordinator)
        registered = self._tables.registered_by(coordinator)
        with self._own.bound():
            holders = self._find_cameras_holding(set(identifiers))
            outcomes = []
            for identifier in identifiers:
                own = [holder for holder in holders if holder.identifier == identifier]
                outcome = registration_outcome(
                    live_holder=any(holder.deleted_at is None for holder in own),
                    deleted_holder=any(holder.deleted_at is not None for holder in own),
                    registered_by_table=identifier in registered,
                )
                first = min(own, key=_holder_order, default=None)
                holder = None if first is None else self._camera_summary(first, roles)
                outcomes.append(
                    RegistrationOutcome(identifier=identifier, outcome=outcome, holder=holder)
                )
            return outcomes

    def list_survey_restore_conflicts(
        self, coordinator: PersonId, survey: SurveyId
    ) -> list[SurveyRestoreConflict]:
        """Lists what stops a deleted survey from coming back, each with a proposed fix.

        Use-case steps: UC-35 V2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is deleted (UC-35 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: NameTaken when a survey that is not deleted now uses the name; a survey meets this
                one conflict (UC-35 V2.2, I-82).
            proposed_name: a free name near the old one (D-674).
            resolvable: true when a fix resolves the conflict, else PACHA refuses the restore
                (D-674).
        """
        del coordinator  # The local API offers the act only to a coordinator (P1, D-190).
        with self._own.bound():
            self._find_survey(survey)
            return self._survey_restore_conflicts(survey)

    def list_surveys(self, member: PersonId) -> list[SurveyListItem]:
        """Lists the surveys of the organisation with their periods and deployment counts.

        Use-case steps: UC-35 main-list.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-35 pre).

        Returns:
            Each field of the result and the data it comes from:
            survey: s.id.
            code: s.code (C4.code).
            name: s.name (C4.name).
            period: s.period (C4.period).
            deployments_count: the deployments of s (A2) that are not deleted.
        """
        del member  # Every member sees the list (UC-35 main-list); the view needs no role.
        with self._own.bound():
            live = SurveyRow.select().where(SurveyRow.deleted_at.is_null()).order_by(SurveyRow.name)
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            surveys = [entity_of(Survey, row) for row in live]
            return [
                SurveyListItem(
                    survey=a_survey.id,
                    code=a_survey.code,
                    name=a_survey.name,
                    period=shown_period(a_survey.period),
                    deployments_count=len(self._live_deployments_of(a_survey.id)),
                )
                for a_survey in surveys
            ]

    def list_timestamp_issue_deployments(
        self, expert: PersonId, survey: SurveyId, period: Period | None
    ) -> set[TimestampIssueDeployment]:
        """Lists the deployments of the survey whose timestamps cannot be trusted over some spans.

        Use-case steps: UC-23 E3.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            survey: A survey with this identifier exists (UC-23 E3.1).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            deployment: x.id.
            unrecoverable_spans: the spans of x, inside the period when one is given, whose time
                import cannot rebuild (C2.timestampIssues, D-981).
        """
        raise NotImplementedError

    def list_unregistered_entries(
        self, coordinator: PersonId, station: StationId, period: Period
    ) -> list[EntryOffer]:
        """Lists the Epicollect entries of the station and period that no deployment uses yet.

        Use-case steps: UC-14 V9.3, UC-14 V11.2.

        Effects outside PACHA's files:
            Reads the Epicollect5 entries of the station; it changes nothing (UC-14 V9.3, UC-14
            V11.2, D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, UC-13 pre).
            station: A station with this identifier exists (UC-14 V9.3, UC-14 V11.2).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            entry: the entry's Epicollect identifier (C79.identifier).
            action: the visit action the entry records (C19.action).
            moment: the time typed in the entry, or the time the phone created it (C19.moment).
            camera_label: the camera label typed in the entry.
            station_label: the station name typed in the entry (C79.stationName).
            registered: false for every entry of this list (D-654).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When the register holds no station
                with this identifier, against P2, so the local API answers 404.
        """
        with self._own.bound():
            self._find_station(station)
            utc_offset = self._last_utc_offset(coordinator)
            # The port reads the local days of the period, from the midnight that starts the
            # first to the one that ends the last; entries_in then judges each entry's own day.
            zone = dt.timezone(utc_offset)
            window = Interval(
                dt.datetime.combine(period.start, dt.time(), tzinfo=zone),
                dt.datetime.combine(period.end + dt.timedelta(days=1), dt.time(), tzinfo=zone),
            )
            read = self._ports.epicollect.read_entries_of_station(station, None, window)
            inside = entries_in(read, period.start, period.end, utc_offset)
            return [o for o in self._offers_of(inside, utc_offset) if not o.registered]

    def list_visit_answer_changes(
        self, coordinator: PersonId, request: ImportRequest
    ) -> list[VisitAnswerChange]:
        """Lists the visits whose Epicollect answers changed since the last import.

        Use-case steps: UC-13 V14.1.

        Effects outside PACHA's files:
            Reads the entries of the Epicollect5 project to compare their answers; it changes
            nothing (UC-13 V14.1, D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            request: Every survey of the request exists, and a time zone is given (UC-13 V14.1).

        Returns:
            Each field of the result and the data it comes from:
            visit: a.visit.id, the registered visit (C19).
            question: the question whose answer changed.
            held_answer: the answer PACHA holds.
            epicollect_answer: the answer Epicollect now has, empty when Epicollect did not change
                it.
            coordinator_answer: the answer she corrected in PACHA, empty when she did not (D-656).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            registered = {e.id: e for e in self._find_registered_entries(request)}
        read = [e for e in self._ports.epicollect.read_entries(request) if e.id in registered]
        with self._own.bound():
            return self._changed_answers(read, registered)

    def list_visits_deleted_in_epicollect(
        self, coordinator: PersonId
    ) -> list[DeletedEntrySuggestion]:
        """Lists the visits whose Epicollect entries no longer exist.

        Each visit comes with a suggestion to delete or keep it.

        Use-case steps: UC-13 V16.1.

        Effects outside PACHA's files:
            Asks Epicollect5 whether each entry still exists; it changes nothing (UC-13 V16.1,
            D-363, relation L24).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).

        Returns:
            Each field of the result and the data it comes from:
            visit: v as a VisitView (C19).
            suggestion: DeleteVisit when another registered visit repeats it (same camera, station,
                day and action), else KeepVisit (D-678).
            reason: RepeatedByRegisteredVisit or NotRepeatedByAnyVisit (D-678).
            repeating_visit: the registered visit that repeats it, empty when none.
            card_to_move: the label of the card the visit holds, to move to the repeating visit only
                if she agrees (UC-13 V16.1).
        """
        del coordinator  # The local API offers the screen only to a coordinator (P1, D-190).
        with self._own.bound():
            # The check reads only the visits whose entry is still in force: a visit she kept
            # once is marked, so the daily check never offers it again (UC-13 V16.4, D-678).
            visits = sorted(self._find_visits_with_entries(), key=lambda v: (v.moment, str(v.id)))
            entries = {v.id: self._find_entry_of(v.id) for v in visits}
        gone = [
            v
            for v in visits
            if (entry := entries[v.id]) is not None
            and not self._ports.epicollect.has_entry(entry.identifier)
        ]
        with self._own.bound():
            return [self._suggestion_for(visit) for visit in gone]

    def record_camera_event(
        self, coordinator: PersonId, camera: CameraId, event: CameraEventRecord
    ) -> None:
        """Creates a dated camera event that is neither a retrieval nor a swap.

        The event is one of these: not found at a visit, fails a check before going out, repaired,
        written off, withdrawn from use, recovered or recovered damaged.

        Use-case steps: UC-12 Update, step 1, UC-13 V2.1.

        Preconditions:
            P3: The event is one that Manage cameras records: neither a retrieval, nor a swap, nor a
                correction, nor the registration (UC-12 Update, step 1, UC-13 V11.1).
            P4: An event that loses the camera carries the last date it was verified working (UC-12
                Update, step 1, UC-13 V2.1, D-910).

        Postconditions:
            Q1: A new camera event exists.
            Q2: The event records what happened.
            Q3: The event carries the date she chose within the dates allowed.
            Q4: The event belongs to the camera.
            Q5: If event.kind is notFoundAtAVisit, lost or stolen: the event keeps the last date the
                camera was verified working.
            Q6: If event.reason is given: the event keeps the reason she typed.
            Q7: If event.kind is notFoundAtAVisit, lost or stolen: the event ends the camera's open
                deployment.
            Q8: If event.kind is notFoundAtAVisit, lost or stolen: the deployment ends on the last
                date the camera was verified working, not on the date of the event.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            CameraEvent (D-265, D-580).
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 Update, step 1,
                UC-13 V2.1).
            event: The kind, the date and, for a loss, the last date verified working; a reason
                is optional.

        Raises:
            CameraEventNotAllowedFromState: The camera's state does not allow this kind of event
                next (UC-12 E2, D-612).
            EventDateOutsideAllowedDates: The date is before the camera's last event, before the
                start of its current deployment when that is later, or after today (UC-12 E4, D-622,
                D-637).
            LastVerifiedWorkingTooEarly: The last date verified working is earlier than the later of
                the deployment's start and the time of its last photo or video with a confirmed time
                (UC-12 E10, UC-13 E2, UC-13 E6, D-664).
            CameraEditedMeanwhile: Someone else changed the camera after the version she read (UC-12
                E5, CE-5).
        """
        _refuse_event_outside_manage_cameras(event)
        losing = event.kind in LOSING_EVENTS
        working = event.last_verified_working
        with self._own.bound():
            a_camera = self._find_camera(camera)
            allowed = self._allowed_dates(camera)
            open_deployment = self._find_active_deployment(camera)
        if event.kind not in a_camera.possible_events():
            message = f"the camera {a_camera.identifier} is {a_camera.state.value}"
            raise CameraEventNotAllowedFromState(message)
        if not allowed.earliest <= event.date <= allowed.latest:
            message = f"the dates allowed run from {allowed.earliest} to {allowed.latest}"
            raise EventDateOutsideAllowedDates(message)
        if (
            losing
            and working is not None
            and working < (allowed.earliest_last_verified_working or working)
        ):
            message = "the last date verified working falls before the earliest date allowed"
            raise LastVerifiedWorkingTooEarly(message)
        if self._reads.changed_since(coordinator, camera, a_camera.current_record()):
            message = f"someone else changed the camera {a_camera.identifier} after she read it"
            raise CameraEditedMeanwhile(message)
        new_event = CameraEvent.create(
            event.kind,
            event.date,
            a_camera,
            last_verified_working=working if losing else None,
            reason=event.reason,
        )
        recorded: list[Entity] = [new_event]
        if losing and working is not None and open_deployment is not None:
            # The deployment ends on the last date verified working, not on the event's date,
            # so the nights after it count in no effort (D-910, D-395).
            end = end_of_day(working, open_deployment.utc_offset)
            recorded.append(
                open_deployment.end_with(new_event, Interval(open_deployment.period.start, end))
            )
        self._append_seen(coordinator, *recorded)

    def record_deployment_without_media(
        self, coordinator: PersonId, deployment: DeploymentId, reason: str
    ) -> None:
        """Records that the deployment produced no media, with the reason.

        Use-case steps: UC-13 V5.1.

        Preconditions:
            P3: The deployment is Ended, so a retrieval or a recorded end came first (UC-13 V5.1).

        Postconditions:
            Q1: The deployment keeps the reason it has no media; it never becomes Ingested.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V5.1).
            reason: The contract states no precondition on this argument.
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
        self._append_seen(coordinator, current.change_no_media_reason(reason))

    def record_habitat(self, coordinator: PersonId, station: StationId, habitat: str) -> None:
        """Records the habitat of a station.

        The coordinators' folder keeps the name and the shared folder the number.

        Use-case steps: UC-13 V7.1.

        Postconditions:
            Q1: If no habitat of that name exists yet: a new habitat exists on the list.
            Q2: If no habitat of that name exists yet: the new habitat gets the unnamed number that
                every member sees.
            Q3: If no habitat of that name exists yet: the new habitat carries the name she typed,
                which only coordinators see.
            Q4: If no habitat of that name exists yet: the new habitat belongs to the organisation.
            Q5: If the station has no habitat yet: the station takes the habitat.
            Q6: If the station has a habitat: the station takes the habitat in place of its earlier
                one.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Habitat (D-265, D-580).
            Station (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            station: A station with this identifier exists (UC-13 V7.1).
            habitat: The contract states no precondition on this argument.
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            found = self._find_habitat(habitat)
            a_station = self._find_station(station)
            number = self._next_habitat_number()
        created: tuple[Habitat, ...] = ()
        the_habitat = found
        if the_habitat is None:
            the_habitat = Habitat.create(number, habitat, organisation)
            created = (the_habitat,)
        if a_station.habitat is None:
            changed = a_station.add_habitat(the_habitat)
        else:
            changed = a_station.replace_habitat(the_habitat)
        self._writer.append(coordinator, *created, changed)

    def record_period_without_work(
        self,
        coordinator: PersonId,
        deployment: DeploymentId,
        period: Period,
        reason: str | None,
        *,
        warning_confirmed: bool,
    ) -> None:
        """Creates a period without work in the deployment, with its reason.

        The camera did not work during the period. Use-case steps: UC-13 V7.1, UC-13 E12.2.

        Preconditions:
            P3: A period that she keeps over imported photos or videos carries its reason (UC-13
                E12.2, C25.reason, D-667).

        Postconditions:
            Q1: A period without work exists, which the sampling effort leaves out (D-667).
            Q2: The period covers the days she gave.
            Q3: The period belongs to the deployment.
            Q4: If a reason is given: the period keeps the reason she typed.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 V7.1,
                UC-13 E12.2).
            period: The contract states no precondition on this argument.
            reason: The contract states no precondition on this argument.
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            PeriodWithoutWorkNotAllowed: The period is outside the deployment, overlaps another
                deployment of the camera, or overlaps another period without work (UC-13 E12, D-667,
                I-09).
            WarningNotConfirmed: The period covers imported photos or videos and the warning is not
                confirmed (UC-13 E12, D-667).
        """
        with self._own.bound():
            a_dep = self._find_deployment(deployment)
            stay = self._fitting_stay(a_dep, period)
        covered = self._ports.media.media_count_in(deployment, stay)
        if covered > 0 and not warning_confirmed:
            message = f"{covered} photos and videos fall inside the period (UC-13 E12)"
            raise WarningNotConfirmed(message)
        new_period = PeriodWithoutWork.create(stay, a_dep, reason=reason)
        self._writer.append(coordinator, new_period)

    def record_reference_distance(
        self, coordinator: PersonId, medium: MediaId, distance: float
    ) -> None:
        """Records the known distance, in metres, at which a photo of the deployment was taken.

        The distance calibrates the camera.

        Use-case steps: UC-13 V7.1.

        Postconditions:
            Q1: A record of the Field register keeps the medium and the distance, in metres, at
                which the photo was taken. Media sets the medium's referenceDistanceMetres in its
                own file when it applies the record (D-1088).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            ReferenceDistance (D-265, D-580, D-1088).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            medium: A medium with this identifier exists (UC-13 V7.1).
            distance: The contract states no precondition on this argument. A distance that is
                not a finite number of metres above zero answers 422, since the window takes only
                such a number and no use-case step meets the refusal.
        """
        new_reference = ReferenceDistance.create(medium, distance)
        body = plain_body(ReferenceDistanceBody.of(new_reference))
        self._writer.append_bodies(coordinator, (REFERENCE_DISTANCE, body))

    def register_deployment_from_entries(
        self, coordinator: PersonId, station: StationId, entries: set[EpicollectEntryId]
    ) -> None:
        """Creates the deployment that the chosen Epicollect entries describe.

        The deployment comes with its visits, as in an import of the register. Use-case steps: UC-14
        V11.2, UC-14 V9.3.

        Postconditions:
            Q1: If the camera is new to PACHA: a new camera exists when the entries name one that
                PACHA did not know (UC-12 V9).
            Q2: If the camera is new to PACHA: the camera carries the label read from the register.
            Q3: If the camera is new to PACHA: the camera belongs to the organisation.
            Q4: If the camera is new to PACHA: a registration event exists for the new camera.
            Q5: If the camera is new to PACHA: the first event of the camera is its registration.
            Q6: If the camera is new to PACHA: the event is dated today by PACHA's clock.
            Q7: If the camera is new to PACHA: the event belongs to the new camera.
            Q8: A new deployment exists for the entries she chose.
            Q9: The deployment carries a readable code that no other live deployment holds (I-81).
            Q10: The deployment runs from its first visit to its last, as the five rules of D-652
                build it.
            Q11: The deployment takes the time zone of the last answer she gave (UC-13 V9.1).
            Q12: The deployment names its camera.
            Q13: The deployment stands at its station.
            Q14: One visit exists for each entry she chose (D-649).
            Q15: The visit keeps the time the team typed, or the time the phone created the entry.
            Q16: The visit keeps its action.
            Q17: The visit belongs to the deployment.
            Q18: If v.camera_on is given: the visit keeps whether the camera was on.
            Q19: One entry exists for each visit.
            Q20: The entry keeps its Epicollect identifier.
            Q21: The entry keeps when the phone created it.
            Q22: The entry keeps when it was uploaded.
            Q23: The entry keeps when PACHA imported it.
            Q24: The entry keeps the station name as typed.
            Q25: The entry names the visit read from it.
            Q26: The entry names who imported it.
            Q27: If the visit found the camera off at a revision, or at a retrieval: a period
                without work exists for each visit that found the camera off (D-648, D-666).
            Q28: If the visit found the camera off at a revision, or at a retrieval: the period runs
                from the last moment the camera is known to have worked to the visit.
            Q29: If the visit found the camera off at a revision, or at a retrieval: the period
                belongs to the deployment.
            Q30: If the visit found the camera off at a revision, or at a retrieval: the period
                names the visit that found the camera off.
            Q31: If the visit is a retrieval: a retrieval event exists for each retrieval visit
                (D-649).
            Q32: If the visit is a retrieval: the retrieval gives the camera a retrieval event with
                its result.
            Q33: If the visit is a retrieval: the event carries the date of the visit.
            Q34: If the visit is a retrieval: the event belongs to the camera.
            Q35: If the visit is a retrieval: the event names the visit that gave it.
            Q36: If the visit is a retrieval: the retrieval event ends the deployment.

        Effects outside PACHA's files:
            The visit's GPS reading, the station's name and altitude, the field team's names and the
            answers kept as written go to the coordinators' folder (UC-13 V9.4, D-650, D-874).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).
            CameraEvent (D-265, D-580).
            Deployment (D-265, D-580).
            Visit (D-265, D-580).
            EpicollectEntry (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-14
                pre, QA-5, UC-13 pre).
            station: A station with this identifier exists (UC-14 V9.3, UC-14 V11.2).
            entries: Every identifier names an entry of the Epicollect register (UC-14 V9.3, UC-14
                V11.2, D-363).

        Raises:
            EntryAlreadyRegistered: An entry is already registered (UC-13 E11, D-647, D-654).
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            a_station = self._find_station(station)
            self._refuse_registered_entries(entries)
            utc_offset = self._last_utc_offset(coordinator)
            built = build_deployment(
                self._ports.epicollect.read_chosen_entries(entries), utc_offset
            )
            camera = self._camera_for_label(built.camera_label)
            taken = _live_codes()
        now = self._ports.clock.now()
        created: list[Entity] = []
        if camera is None:
            camera = Camera.create(built.camera_label, organisation)
            created += [camera, CameraEvent.create(CameraEventKind.REGISTERED, now.date(), camera)]
        day = local_date(built.start, utc_offset)
        deployment = Deployment.create(
            deployment_code(a_station.code, camera.identifier, day, taken),
            Interval(built.start, None),
            utc_offset,
            camera,
            a_station,
        )
        created += _built_records(built, deployment, camera, now, coordinator)
        self._writer.append(coordinator, *created)

    def replace_epicollect_client_app(
        self, coordinator: PersonId, client_id: str, client_secret: str
    ) -> None:
        """Replaces the client application that the Epicollect connection uses.

        Use-case steps: UC-13 V13.1.

        Preconditions:
            P2: The organisation has an Epicollect connection (UC-13 V13.1).

        Postconditions:
            Q1: The connection is Connected with the new client app.

        Effects outside PACHA's files:
            PACHA checks the new access against Epicollect5 (UC-13 V13.2, D-354, D-677, relation
            L24).
            PACHA replaces the old secret in every coordinator's secure store: at once on her
            computer, and at the next update on each other (UC-13 V13.2, D-354, D-677).
            PACHA replaces the old secret in the coordinators' folder (UC-13 V13.2, D-354, D-677).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            EpicollectConnection (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            client_id: The contract states no precondition on this argument.
            client_secret: The contract states no precondition on this argument.
        """
        with self._own.bound():
            connection = self._connection_in_force()
        # The new client app must open the project before it replaces the old one, so a refused
        # app leaves the old secret in place (B1, UC-13 E9).
        self._ports.epicollect.check_access(client_id, client_secret)
        self._ports.secrets.replace_secret(client_id, client_secret)
        self._ports.coordinators_folder.replace_secret(client_id, client_secret)
        connected = connection.change_state(EpicollectConnectionState.CONNECTED)
        self._writer.append(coordinator, connected)

    def restore_camera(
        self, coordinator: PersonId, camera: CameraId, fixes: list[ConflictFix]
    ) -> None:
        """Restores a deleted camera after the coordinator applies the proposed fixes.

        PACHA proposes a fix for each conflict, and the coordinator accepts or changes it. Use-case
        steps: UC-12 V4.3, UC-12 V3.confirm.1.

        Postconditions:
            Q1: The camera leaves the deleted list and returns in the state it had before the
                deletion (D-674).
            Q2: If a fix gives another identifier: the camera takes the other identifier she
                accepted, when a new camera now uses its own.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is deleted (UC-12 V4.3, UC-12
                V3.confirm.1).
            fixes: Every fix names the new identifier it gives (UC-12 V4.3, D-674).

        Raises:
            RestoreConflictUnresolved: A conflict recorded since the deletion remains after the
                fixes (UC-12 V4.2, D-674, D-789).
            ValueError: The camera is not deleted, which P2 forbids.
        """
        with self._own.bound():
            a_camera = self._find_camera(camera)
            identifier = name_after_fixes(a_camera.identifier, [f.new_identifier for f in fixes])
            holders = self._find_cameras_holding({identifier})
        if any(other.id != a_camera.id and other.deleted_at is None for other in holders):
            message = f"another camera holds {identifier}, so the restore needs another identifier"
            raise RestoreConflictUnresolved(message)
        restored = a_camera.restore(None, identifier=identifier)
        self._append_camera(coordinator, restored)

    def restore_deployment(
        self, coordinator: PersonId, deployment: DeploymentId, fixes: RestoreFixes | None
    ) -> None:
        """Restores a deleted deployment after the coordinator applies the proposed fixes.

        PACHA proposes a fix for each conflict. Use-case steps: UC-13 V10.1, UC-13 E13.2.

        Postconditions:
            Q1: The deployment leaves the deleted list, in the state it had before the deletion, and
                its media count again (D-674, D-390).
            Q2: If the fixes give the deployment an end: the deployment ends on the date she gave
                when a conflict required it.
            Q3: If the fixes give another code: the deployment takes the other code she accepted,
                when another deployment now uses its code.
            Q4: If the fixes give the deployment an end: a retrieval event exists for the end she
                gave.
            Q5: If the fixes give the deployment an end: the end is the camera's retrieval event,
                with the result she gave.
            Q6: If the fixes give the deployment an end: the event carries the date of the end.
            Q7: If the fixes give the deployment an end: the event belongs to the deployment's
                camera.
            Q8: If the fixes give the deployment an end: the event ends the restored deployment.
            Q9: If the fixes give the deployment an end with the result retrieved and failed: a
                period without work exists that the sampling effort leaves out (D-666).
            Q10: If the fixes give the deployment an end with the result retrieved and failed: the
                period runs from the last moment the camera is known to have worked to the end.
            Q11: If the fixes give the deployment an end with the result retrieved and failed: the
                period belongs to the deployment.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).
            CameraEvent (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is deleted (UC-13 V10.1, UC-13
                E13.2).
            fixes: The contract states no precondition on this argument.

        Raises:
            RestoreConflictUnresolved: A conflict recorded since the deletion remains after the
                fixes (UC-13 E13, D-674).
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
            camera = self._find_camera(current.camera)
            ended_at = None if fixes is None else fixes.ended_at
            code = None if fixes is None else fixes.new_readable_code
            after = Interval(current.period.start, ended_at or current.period.end)
            self._refuse_restore_conflicts(
                current, camera, after, name_after_fixes(current.code, [code])
            )
            last_working = self._last_known_working(current)
        event, idle = None, None
        if fixes is not None and ended_at is not None:
            kind = _retrieval_kind(fixes.retrieval_result)
            event = CameraEvent.create(kind, local_date(ended_at, current.utc_offset), camera)
            if kind is CameraEventKind.RETRIEVED_AND_FAILED:
                idle = _failed_retrieval_period(Interval(last_working, ended_at), current)
        restored = current.restore(None, after if event else None, code, event)
        with self._own.bound():
            restored = dataclasses.replace(
                restored,
                standing_restore=_standing_restore(current, event, idle).to_text(),
                restore_basis=self._restore_basis(restored, event, idle),
            )
        self._append_seen(coordinator, *(e for e in (event, idle) if e is not None), restored)

    def restore_survey(
        self, coordinator: PersonId, survey: SurveyId, fixes: list[RestoreFix]
    ) -> None:
        """Restores a deleted survey after the coordinator applies the proposed fixes.

        The fix answers a name conflict, and the coordinator accepts or changes it. Use-case steps:
        UC-35 V2.3.

        Postconditions:
            Q1: The survey leaves the deleted list, and its deployments count through it again;
                those deleted since stay out (D-674, D-390).
            Q2: If a fix gives another name: the survey takes the other name she accepted, when a
                new survey now uses its name.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Survey (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is deleted (UC-35 V2.3).
            fixes: The contract states no precondition on this argument.

        Raises:
            RestoreConflictUnresolved: A conflict recorded since the deletion remains after the
                fixes (UC-35 V2.2, UC-35 E1, D-674).
            ValueError: The survey is not deleted, which P2 forbids.
        """
        with self._own.bound():
            a_survey = self._find_survey(survey)
            name = name_after_fixes(a_survey.name, [fix.survey_name for fix in fixes])
            holder = self._find_survey_by_name(name)
            grouped = grouping_digest(self._grouped_by(survey))
        if holder is not None and holder.id != a_survey.id:
            message = f"another survey is called {name}, so the restore needs another name"
            raise RestoreConflictUnresolved(message)
        self._append_survey(coordinator, a_survey.restore(None, name, grouped=grouped))

    def save_form_mapping(self, coordinator: PersonId, matches: set[QuestionMatch]) -> None:
        """Saves which Epicollect question fills which deployment field.

        Later imports from the same form use the mapping at once.

        Use-case steps: UC-13 V6.1, UC-13 V8.3, UC-13 E8.2.

        Preconditions:
            P2: The mapping matches the answers that the deployments need: the action, its date and
                time, and the camera (UC-13 E8, UC-13 V8.3, D-650).

        Postconditions:
            Q1: One mapped question exists for each match: the form's question and the meaning it
                fills.
            Q2: If a mapping exists: the earlier mapped questions of the organisation are replaced.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            MappedQuestion (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            matches: The contract states no precondition on this argument.
        """
        missing = NEEDED_MEANINGS - {match.meaning for match in matches}
        if missing:
            # P2: the screen saves only a mapping that fills every answer a deployment needs, so
            # the local API answers a gap with 422 at the matches.
            lacking = ", ".join(sorted(meaning.value for meaning in missing))
            message = f"the mapping lacks {lacking}, which every deployment needs (D-650)"
            raise InvalidInputError(_MATCHES_INPUT, message)
        organisation = self._ports.organisations.current()
        with self._own.bound():
            removals = [Removal("MappedQuestion", line.id) for line in self._find_mapping()]
        # The new mapping replaces the earlier one whole, and each earlier line leaves its record
        # of removal (Q2, D-228). Sorting the matches gives every computer the same order.
        lines = [
            MappedQuestion.create(match.question, match.meaning, organisation)
            for match in sorted(matches, key=lambda m: (m.question, m.meaning))
        ]
        self._writer.append(coordinator, *removals, *lines)

    def undo_camera_restore(self, coordinator: PersonId, camera: CameraId) -> None:
        """Undoes the restore of a camera and its fixes in one act.

        The undo works until something recorded since depends on the restore.

        Use-case steps: UC-12 V4.undo.3.

        Preconditions:
            P3: The camera was restored, and no undo has reversed that restore (UC-12 V4.4, UC-12
                V4.undo.1).

        Postconditions:
            Q1: The camera is deleted again, with the time of its first deletion.
            Q2: If the restore changed the identifier: the camera takes back the identifier it had
                before the fixes.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V4.undo.3).

        Raises:
            RestoreUndoBlocked: A record made after the restore depends on it (UC-12 V4.undo.2,
                D-674, D-711).
            LookupError: No restore of the camera stands, which P3 forbids.
        """
        with self._own.bound():
            a_camera = self._find_camera(camera)
            before = a_camera.record_before_restore()
            blocked = self._camera_restore_has_dependents(camera)
        if blocked:
            message = f"something recorded since the restore of {a_camera.identifier} depends on it"
            raise RestoreUndoBlocked(message)
        undone = a_camera.undo_restore(before.deleted_at, before.identifier)
        self._append_camera(coordinator, undone)

    def undo_deployment_restore(self, coordinator: PersonId, deployment: DeploymentId) -> None:
        """Undoes the restore of a deployment and its fixes in one act.

        The undo works until something recorded since depends on the restore.

        Use-case steps: UC-13 V10.undo.3, UC-13 E13.undo.3.

        Preconditions:
            P3: The deployment was restored, and no undo has reversed that restore (UC-13
                V10.undo.1, UC-13 E13.undo.1).

        Postconditions:
            Q1: The deployment is deleted again, with the time of its first deletion.
            Q2: If the restore gave it an end: the deployment takes back the end it had before the
                fixes.
            Q3: If the restore changed its code: the deployment takes back the code it had before
                the fixes.
            Q4: If the restore gave it an end: the deployment loses the ending event that the
                restore gave it.
            Q5: If the restore gave it an end: a correcting event undoes the retrieval that the
                restore recorded, and both stay in the camera's history (D-612).
            Q6: If the restore gave it an end: the new event is a correction.
            Q7: If the restore gave it an end: the correction is dated today by PACHA's clock.
            Q8: If the restore gave it an end: the correction belongs to the deployment's camera.
            Q9: If the restore gave it an end: the correction undoes the retrieval that the restore
                recorded.
            Q10: If the restore gave it an end with the result retrieved and failed: the period
                without work that the restore added is removed, and its nights return to the effort.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).
            CameraEvent (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13
                V10.undo.3, UC-13 E13.undo.3).

        Raises:
            RestoreUndoBlocked: A record made after the restore depends on it (UC-13 V10.undo.2,
                UC-13 E13.undo.2, D-674, D-711).
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
            before = current.record_before_restore()
            if self._deployment_restore_has_dependents(deployment):
                message = f"a record made after the restore of {current.code} depends on it"
                raise RestoreUndoBlocked(message)
            restore_event = self._find_restore_event(deployment)
            restore_period = self._find_restore_period(deployment)
            camera = self._find_camera(current.camera)
        undone: list[Entity] = []
        if restore_event is not None:
            today = local_date(self._ports.clock.now(), current.utc_offset)
            correction = CameraEventKind.CORRECTION
            undone.append(CameraEvent.create(correction, today, camera, corrected=restore_event))
        if restore_period is not None:
            undone.append(Removal("PeriodWithoutWork", restore_period.id))
        self._append_seen(coordinator, *undone, before)

    def undo_last_camera_event(
        self, coordinator: PersonId, camera: CameraId, event: CameraEventId
    ) -> None:
        """Undoes the last event of a camera and returns it to its earlier state.

        Use-case steps: UC-12 V5.3, UC-12 V7.2.

        Preconditions:
            P4: The event is not itself a correction, because an undo cannot be undone (UC-12 V5.4,
                D-624, I-05).

        Postconditions:
            Q1: A correcting event exists, and both events stay in the camera's history (D-612).
            Q2: The new event is a correction.
            Q3: The correction is dated today by PACHA's clock.
            Q4: The correction belongs to the camera.
            Q5: The correction undoes the last event.
            Q6: If the event ended a deployment: the deployment that the event ended has no ending
                event, so it is open again.
            Q7: If the event ended a deployment: the reopened deployment has no end.
            Q8: If a newer deployment without photos or videos replaced the camera at the station:
                the newer deployment of another camera at the same station is deleted and can be
                restored.
            Q9: If the event was a retrieval with a failure: the period without work that the
                retrieval with a failure added is removed, and its nights return to the effort.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            CameraEvent (D-265, D-580).
            Deployment (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 V5.3, UC-12
                V7.2).
            event: A camera event with this identifier exists and belongs to the camera (UC-12 V5.3,
                UC-12 V7.2).

        Raises:
            LastEventChanged: The camera's last event is not the event the window named (UC-12 E5,
                D-612).
            CameraHasLaterDeployment: The camera has a deployment that is not deleted and starts
                after the event, whether or not it holds photos or videos (UC-12 E9, D-625, D-910).
            NewerDeploymentHoldsMedia: A newer deployment of another camera at the same station
                holds photos or videos (UC-12 E8, D-625).
            ValueError: The event is the camera's registration, which no undo takes back.
        """
        with self._own.bound():
            scene = self._event_scene(camera, event)
            ended = scene.ended
            replacing = None if ended is None else self._find_replacing_deployment(ended.id)
            held = 0 if replacing is None else self._ports.media.media_count(replacing.id)
            failed = (
                self._find_failed_retrieval_periods(ended.id)
                if ended is not None and scene.event.kind is CameraEventKind.RETRIEVED_AND_FAILED
                else set()
            )
        scene.refuse_unless_last(event)
        if scene.event.kind is CameraEventKind.REGISTERED:
            message = "the registration is no event that an undo takes back"
            raise ValueError(message)
        scene.refuse_later()
        if replacing is not None and held > 0:
            message = f"{replacing.code} holds {held} photos or videos"
            raise NewerDeploymentHoldsMedia(message)
        undone: list[Entity] = [scene.correction()]
        if ended is not None:
            undone.append(ended.reopen(Interval(ended.period.start, None)))
        if replacing is not None:
            # The newer deployment holds no media, so it goes to the deleted ones, where the
            # coordinator can restore it (D-625, UC-13 V10).
            undone.append(replacing.mark_deleted(self._ports.clock.now()))
        undone.extend(Removal("PeriodWithoutWork", idle.id) for idle in _in_id_order(failed))
        self._append_seen(coordinator, *undone)

    def undo_survey_restore(self, coordinator: PersonId, survey: SurveyId) -> None:
        """Undoes the restore of a survey and its fixes in one act.

        The undo works until a change, an added or removed deployment, or an export depends on the
        restore.

        Use-case steps: UC-35 V2.4c.

        Preconditions:
            P3: The survey was restored, and no undo has reversed that restore (UC-35 V2.4a).

        Postconditions:
            Q1: The survey is deleted again, with the time of its first deletion.
            Q2: If the restore changed the name: the survey takes back the name it had before the
                fix.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Survey (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-35
                pre, QA-5).
            survey: A survey with this identifier exists and is not deleted (UC-35 V2.4c).

        Raises:
            RestoreUndoBlocked: A record made after the restore depends on it (UC-35 V2.4b, D-674,
                D-711).
            LookupError: No restore of the survey stands, which P3 forbids.
        """
        with self._own.bound():
            a_survey = self._find_survey(survey)
            before = a_survey.record_before_restore()
            blocked = self._survey_restore_has_dependents(survey)
        if blocked:
            message = f"something recorded since the restore of {a_survey.name} depends on it"
            raise RestoreUndoBlocked(message)
        self._append_survey(coordinator, a_survey.undo_restore(before.deleted_at, before.name))

    def update_camera(
        self, coordinator: PersonId, camera: CameraId, details: CameraDetails
    ) -> None:
        """Changes the details of a camera.

        Use-case steps: UC-12 Update, step 1, UC-12 V6.2, UC-12 E7.2.

        Preconditions:
            P4: A make, model or owner that is new is not close to one already recorded, or she kept
                her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 Update, step
                1, UC-12 E7.2, D-623).

        Postconditions:
            Q1: If details.identifier differs from the camera's identifier: the camera carries the
                corrected identifier.
            Q2: If details.identifier differs from the camera's identifier: a spelling exists, so
                the register's later visits that name the earlier identifier still match the camera.
            Q3: If details.identifier differs from the camera's identifier: the earlier identifier
                stays as a spelling of the camera.
            Q4: If details.identifier differs from the camera's identifier: the spelling belongs to
                the camera.
            Q5: If details.serial_number is given: the camera keeps the serial number she gave.
            Q6: If details.comment is given: the camera keeps the comment she gave.
            Q7: If details.camera_make is given and no make of that name is recorded: a new make
                exists on the list the coordinator extends.
            Q8: If details.camera_make is given and no make of that name is recorded: the new make
                carries the name she typed.
            Q9: If details.camera_make is given and no make of that name is recorded: the new make
                belongs to the organisation.
            Q10: If details.camera_model is given and no model of that name is recorded for its
                make: a new model exists on the list, under its make.
            Q11: If details.camera_model is given and no model of that name is recorded for its
                make: the new model carries the name she typed.
            Q12: If details.camera_model is given and no model of that name is recorded for its
                make: the new model belongs to its make.
            Q13: If details.owner is given and no owner of that name is recorded: a new owner exists
                on the list.
            Q14: If details.owner is given and no owner of that name is recorded: the new owner
                carries the name she typed.
            Q15: If details.owner is given and no owner of that name is recorded: the new owner gets
                the short code that starts its cameras' names.
            Q16: If details.owner is given and no owner of that name is recorded: the new owner
                belongs to the organisation.
            Q17: If details.camera_make is given: the camera takes the make she gave.
            Q18: If details.camera_model is given: the camera takes the model she gave.
            Q19: If details.owner is given: the camera takes the owner she gave.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Camera (D-265, D-580).
            CameraSpelling (D-265, D-580).
            CameraMake (D-265, D-580).
            CameraModel (D-265, D-580).
            Owner (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-12
                pre, QA-5).
            camera: A camera with this identifier exists and is not deleted (UC-12 Update, step 1,
                UC-12 V6.2).
            details: A camera that names a model also names its make (UC-12 Update, step 1, D-623).

        Raises:
            CameraIdentifierInUse: Another camera that is not deleted holds the identifier (UC-12
                E1, I-03).
            CameraEditedMeanwhile: Someone else changed the camera after the version she read (UC-12
                E5, CE-5).
            ValueError: The details name a model without its make, which P3 forbids (D-623).
        """
        organisation = self._ports.organisations.current()
        with self._own.bound():
            a_camera = self._find_camera(camera)
            current = a_camera.current_record()
            lists = _NamedLists(organisation, self._owner_codes())
            make, model, owner = self._named(
                lists, details.camera_make, details.camera_model, details.owner
            )
            holders = self._find_cameras_holding({details.identifier})
        if any(other.id != a_camera.id and other.deleted_at is None for other in holders):
            message = f"another camera holds the identifier {details.identifier}"
            raise CameraIdentifierInUse(message)
        if self._reads.changed_since(coordinator, camera, current):
            message = f"someone else changed the camera {a_camera.identifier} after she read it"
            raise CameraEditedMeanwhile(message)
        spellings: list[Entity] = []
        if details.identifier != a_camera.identifier:
            spellings.append(CameraSpelling.create(a_camera.identifier, a_camera))
        revised = a_camera.revise(
            details.identifier, details.serial_number, details.comment, make, model, owner
        )
        # A model belongs to its make (D-623), so another make without a model drops the model
        # of the earlier make instead of pairing it with a make it does not belong to.
        if make is not None and model is None and make.id != a_camera.camera_make:
            revised = dataclasses.replace(revised, camera_model=None)
        self._append_camera(coordinator, *lists.created, *spellings, revised)

    def update_deployment(
        self, coordinator: PersonId, deployment: DeploymentId, change: DeploymentChange
    ) -> None:
        """Changes the details of a deployment.

        Use-case steps: UC-13 Update, step 1, UC-13 V5.1, UC-13 V7.1, UC-13 E4.2, UC-13 E5.2.

        Preconditions:
            P4: An end comes with its result, because the end is the camera's retrieval event (UC-13
                Update, step 1, D-621).

        Postconditions:
            Q1: If change.camera is given: the deployment names the camera she corrected.
            Q2: If change.station is given: the deployment stands at the station she corrected.
            Q3: If change.start or change.end is given: the deployment takes the start or the end
                she gave.
            Q4: If change.utc_offset is given: the deployment takes the corrected offset from UTC.
            Q5: If change.surveys is given: the deployment joins each survey she added.
            Q6: If change.surveys is given: the deployment leaves each survey she removed.
            Q7: If change.set_up_by is given: the deployment keeps who set it up.
            Q8: When the camera settings are given: the deployment keeps the camera's delay.
            Q9: When the camera settings are given: the deployment keeps the capture setting.
            Q10: When the detection geometry is given: the deployment keeps the detection distance.
            Q11: When the detection geometry is given: the deployment keeps the camera height.
            Q12: When the detection geometry is given: the deployment keeps the camera tilt.
            Q13: When the detection geometry is given: the deployment keeps the camera heading.
            Q14: When the detection geometry is given with an angle of view: the deployment keeps
                the angle of view.
            Q15: When the detection geometry is given with a marked area: the deployment keeps the
                area marked in front of the camera.
            Q16: If the change ends an Active deployment (an end and a result are given, and it has
                no ending event yet): a retrieval event exists, which leaves the camera Registered
                or Faulty (D-612).
            Q17: If the change ends an Active deployment (an end and a result are given, and it has
                no ending event yet): the end is the camera's retrieval event, with the result she
                gave.
            Q18: If the change ends an Active deployment (an end and a result are given, and it has
                no ending event yet): the event carries the date of the end.
            Q19: If the change ends an Active deployment (an end and a result are given, and it has
                no ending event yet): the event belongs to the deployment's camera.
            Q20: If the change ends an Active deployment (an end and a result are given, and it has
                no ending event yet): the retrieval event ends the deployment.
            Q21: If the result given is retrieved and failed, and the change ends an Active
                deployment or corrects to failed the result of an ended one (D-784): a period
                without work exists that the sampling effort leaves out (D-666).
            Q22: If the result given is retrieved and failed, and the change ends an Active
                deployment or corrects to failed the result of an ended one (D-784): the period runs
                from the last moment the camera is known to have worked to the end.
            Q23: If the result given is retrieved and failed, and the change ends an Active
                deployment or corrects to failed the result of an ended one (D-784): the period
                belongs to the deployment.
            Q24: If the deployment has an ending event, and change.retrieval_result differs from its
                result: the retrieval that ended the deployment takes the corrected result; the
                history keeps the first one (D-784, D-626).
            Q25: If the change corrects to retrieved and working the result of an ended deployment:
                the period without work that the failed retrieval added is removed, and its nights
                return to the effort (D-784).

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Deployment (D-265, D-580).
            CameraEvent (D-265, D-580).
            PeriodWithoutWork (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-13
                pre, QA-5).
            deployment: A deployment with this identifier exists and is not deleted (UC-13 Update,
                step 1, UC-13 V5.1, UC-13 V7.1).
            change: A camera, station or survey that the change names exists, and a camera is not
                deleted (UC-13 Update, step 1).

        Raises:
            CameraNotAvailable: The camera is not Registered: it is deployed elsewhere, faulty, lost
                or retired (UC-13 E1).
            DatesConflict: The end comes before the start, a date is later than today, or the period
                overlaps another deployment of the camera (UC-13 E2, I-06).
            CoordinatesInvalid: The coordinates are missing, or latitude or longitude is out of
                range (UC-13 E4).
            DatesExcludeImportedMedia: The new start is later than the first medium with a confirmed
                time, or the new end is earlier than the last one (UC-13 E6, D-664).
            WarningNotConfirmed: A far coordinate, dates outside the periods of its surveys, or a
                change of the trap-nights that a survey already counts, with no confirmation (UC-13
                E4, UC-13 E5, UC-35 E3, D-792).
            DeploymentEditedMeanwhile: Someone else changed the deployment after the version she
                read (UC-13 E7, CE-5).
        """
        with self._own.bound():
            current = self._find_deployment(deployment)
            camera = self._camera_of_change(current, change)
            station = self._find_station(change.station or current.station)
            period = Interval(
                change.start or current.period.start, change.end or current.period.end
            )
            self._refuse_date_conflicts(
                DatesToCheck(
                    camera=camera.id,
                    deployment=deployment,
                    start=period.start,
                    end=period.end,
                    visit_moment=None,
                )
            )
            self._check_changed_place(current, change, station, period)
            self._refuse_edited_meanwhile(coordinator, current)
            scene = _Change(
                current,
                camera,
                station,
                period,
                self._last_known_working(current),
                self._find_ending_event(deployment),
                self._find_failed_retrieval_periods(deployment),
                None if change.surveys is None else self._find_surveys(set(change.surveys)),
            )
        self._append_seen(coordinator, *_change_records(change, scene))

    def update_survey(
        self, member: PersonId, survey: SurveyId, changes: SurveyChanges, *, warning_confirmed: bool
    ) -> None:
        """Changes a survey's name, period, design, contributors or deployments.

        Use-case steps: UC-35 main-update.1, UC-35 V3.3, UC-35 E3.2.

        Preconditions:
            P4: An expert changes only the design (UC-35 main-update.1, D-606).

        Postconditions:
            Q1: If changes.name is given: the survey carries the new name.
            Q2: If changes.period is given: the survey carries the new period.
            Q3: If changes.design is given: the survey carries the new design.
            Q4: If changes.contributors is given: the survey's earlier contributors are replaced.
            Q5: If changes.contributors is given: one contributor exists for each entry she gave.
            Q6: If changes.contributors is given: the contributor carries the role she gave.
            Q7: If changes.contributors is given: a member counts as a person, and an unmarked typed
                name counts as a person's (D-928).
            Q8: If changes.contributors is given: the contributor is credited in the survey.
            Q9: If changes.contributors is given and the entry is a typed name: the contributor
                keeps the typed name.
            Q10: If changes.contributors is given and the entry is a member: the contributor is the
                member she chose.
            Q11: If changes.deployments_to_add is not empty: the survey groups each deployment she
                added.
            Q12: If changes.deployments_to_remove is not empty: the survey no longer groups each
                deployment she removed.

        Arrival:
            The record is an act judged on arrival like every other (D-370).

        Records:
            Survey (D-265, D-580).
            Contributor (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the coordinator or expert role
                (UC-35 pre).
            survey: A survey with this identifier exists and is not deleted (UC-35 main-update.1,
                UC-35 V3.3).
            changes: Every deployment that the change adds or removes exists, and a deployment to
                add is not deleted (UC-35 main-update.1, UC-35 V3.3, D-228). Every member named as a
                contributor exists in the organisation (UC-35 main-update.1, D-607).
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            SurveyNameInUse: Another survey that is not deleted carries the name (UC-35 E1, I-82).
            PeriodEndsBeforeStart: The end of the period comes before its start (UC-35 E4).
            WarningNotConfirmed: The change alters the trap-nights of a survey that already counts
                some, and the warning is not confirmed (UC-35 E3, D-792, D-609).
            SurveyEditedMeanwhile: Someone else changed the survey after the version she read (UC-35
                E5, CE-5).
            ValueError: The changes add and remove the same deployment.
        """
        with self._own.bound():
            a_survey = self._find_survey(survey)
            current = a_survey.current_record()
            holder = None if changes.name is None else self._find_survey_by_name(changes.name)
            # The design reads the change only for a coordinator (D-606). An expert changes only
            # the design (P4), which moves no night, so the service reads it for everyone and
            # the warning of UC-35 E3 still never reaches an expert.
            change = self._trap_nights_change(a_survey, changes)
            earlier = self._find_contributors(survey) if changes.contributors is not None else set()
        if holder is not None and holder.id != a_survey.id:
            message = f"another survey is called {changes.name}"
            raise SurveyNameInUse(message)
        if changes.period is not None and changes.period.end < changes.period.start:
            message = f"the period ends on {changes.period.end}, before {changes.period.start}"
            raise PeriodEndsBeforeStart(message)
        if change.before > 0 and change.before != change.after and not warning_confirmed:
            message = f"the survey's trap-nights would go from {change.before} to {change.after}"
            raise WarningNotConfirmed(message)
        if self._reads.changed_since(member, survey, current):
            message = f"someone else changed the survey {a_survey.name} after she read it"
            raise SurveyEditedMeanwhile(message)
        now = self._ports.clock.now()
        # The survey keeps its contributors as a whole: each earlier one leaves a record of its
        # removal, and each entry she gave becomes a new contributor (UC-35 V5, D-228).
        removed = [contributor.destroy(now) for contributor in sorted(earlier, key=_by_id)]
        revised = a_survey.revise(
            changes.name,
            _days_of(changes.period),
            changes.design,
            set(changes.deployments_to_add),
            set(changes.deployments_to_remove),
        )
        created = [
            Contributor.create(entry.role, _kind_of(entry), revised, entry.typed_name, entry.member)
            for entry in changes.contributors or ()
        ]
        self._append_survey(member, *removed, *created, revised)

    def _append_camera(self, coordinator: PersonId, *entities: Entity) -> None:
        """Append an act that changes a camera, and note its record as what she last saw.

        Her own change is the version she has read, so her next change meets no refusal from
        UC-12 E5 unless someone else changes the camera between the two.
        """
        for record in self._writer.append(coordinator, *entities):
            if record.type == "Camera":
                camera = CameraId(uuid.UUID(str(record.body["id"])))
                self._note_written(coordinator, camera, record)

    def _named(
        self, lists: _NamedLists, make: str | None, model: str | None, owner: str | None
    ) -> tuple[CameraMake | None, CameraModel | None, Owner | None]:
        """Find each name on its list, or add it there (D-623); read inside the file's binding.

        Raises:
            ValueError: A model comes without its make, which every caller forbids (D-623).
        """
        if model is not None and make is None:
            message = "a camera that names a model also names its make (D-623)"
            raise ValueError(message)
        the_make = None if make is None else self._listed_make(lists, make)
        the_model = None
        if make is not None and model is not None and the_make is not None:
            the_model = lists.models.get((make, model)) or self._find_model(make, model)
            if the_model is None:
                the_model = CameraModel.create(model, the_make)
                lists.created.append(the_model)
            lists.models[make, model] = the_model
        the_owner = None
        if owner is not None:
            the_owner = lists.owners.get(owner) or self._find_owner(owner)
            if the_owner is None:
                the_owner = Owner.create(
                    owner, owner_code(owner, lists.owner_codes), lists.organisation
                )
                lists.owner_codes.add(the_owner.code)
                lists.created.append(the_owner)
            lists.owners[owner] = the_owner
        return the_make, the_model, the_owner

    def _listed_make(self, lists: _NamedLists, name: str) -> CameraMake:
        """Find a make on the list, or add it there (D-623)."""
        found = lists.makes.get(name) or self._find_make(name)
        if found is None:
            found = CameraMake.create(name, lists.organisation)
            lists.created.append(found)
        lists.makes[name] = found
        return found

    def _owner_codes(self) -> set[str]:
        """Give the codes that the recorded owners hold."""
        return {row.code for row in OwnerRow.select(OwnerRow.code)}

    def _live_deployments(self, camera: CameraId) -> list[Deployment]:
        """Give the deployments that name a camera and are not deleted (UC-12 E3, D-617).

        The derived query live_deployments of the class diagram reads the module's file, which
        the frozen Camera cannot reach, so the service answers it for the camera.
        """
        rows = DeploymentRow.select().where(
            (DeploymentRow.camera == str(camera)) & DeploymentRow.deleted_at.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(Deployment, row) for row in rows]

    def _named_since(self, camera: CameraId, restore: RecordId) -> bool:
        """Tell whether an event, a deployment or a spelling naming a camera followed its restore.

        Each row keeps the record that last wrote it, so the answer depends only on the records
        that this computer holds, and two computers that hold the same records agree (D-674).
        """
        rows = (
            CameraEventRow.select(CameraEventRow.record).where(
                CameraEventRow.camera == str(camera)
            ),
            DeploymentRow.select(DeploymentRow.record).where(DeploymentRow.camera == str(camera)),
            CameraSpellingRow.select(CameraSpellingRow.record).where(
                CameraSpellingRow.camera == str(camera)
            ),
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return any(
            written_since(_record_of(row.record), restore) for query in rows for row in query
        )

    def _find_make(self, name: str) -> CameraMake | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_camera 3, update_camera 5 and create_cameras 4.
        """
        row = CameraMakeRow.get_or_none(CameraMakeRow.name == name)
        return None if row is None else entity_of(CameraMake, row)

    def _find_model(self, make: str, name: str) -> CameraModel | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_camera 4, update_camera 6 and create_cameras 5.
        """
        row = (
            CameraModelRow.select()
            .join(CameraMakeRow, on=CameraModelRow.camera_make == CameraMakeRow.id)
            .where((CameraMakeRow.name == make) & (CameraModelRow.name == name))
            .first()
        )
        return None if row is None else entity_of(CameraModel, row)

    def _identifiers_held(self, rows: list[CameraRow]) -> set[str]:
        """Give the identifiers of a table that no new camera may take.

        A camera that is not deleted holds its identifier (I-03). A row that brings the
        identifier of a deleted camera of the same owner waits for the proposal to restore that
        camera with its history, so the table registers nothing for it until she chooses
        (UC-12 V3.2, D-789).
        """
        holders = self._find_cameras_holding({row.identifier for row in rows})
        held = {c.identifier for c in holders if c.deleted_at is None}
        return held | {
            row.identifier
            for row in rows
            if any(
                c.deleted_at is not None
                and c.identifier == row.identifier
                and self._same_owner(c, row.owner)
                for c in holders
            )
        }

    def _same_owner(self, camera: Camera, name: str | None) -> bool:
        """Tell whether a camera belongs to the owner that a row names; no owner matches none.

        A name that no owner of the list carries is a new owner, which no camera has yet.
        """
        if name is None:
            return camera.owner is None
        found = self._find_owner(name)
        return found is not None and camera.owner == found.id

    def _find_owner(self, name: str) -> Owner | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_camera 5, update_camera 7 and create_cameras 6.
        """
        row = OwnerRow.get_or_none(OwnerRow.name == name)
        return None if row is None else entity_of(Owner, row)

    def _find_cameras_holding(self, identifiers: set[str]) -> set[Camera]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_camera 6, update_camera 8, create_cameras 3, restore_camera 3,
        get_camera_holding_identifier 2 and list_registration_outcomes 2. Deleted holders count
        too, since UC-12 E1 names a deleted camera that holds an identifier; each guard keeps
        the holders that are not deleted.
        """
        holders = CameraTable.select().where(CameraTable.identifier.in_(sorted(identifiers)))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Camera, row) for row in holders}

    def _find_camera(self, camera: CameraId) -> Camera:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_camera 3, record_camera_event 2, delete_camera 2, restore_camera
        2, undo_camera_restore 2, undo_last_camera_event 2, change_retrieval_result 2,
        correct_register_camera_grouping 2 and 18 more.
        """
        row = CameraTable.get_or_none(CameraTable.id == str(camera))
        if row is None:
            # The screens name only a camera that they showed, so the local API answers a
            # missing one with 404, as _find_deployment does (UC-12 Retrieve, step 1).
            message = f"no camera {camera} exists in this register"
            raise UnknownIdentifierError(message)
        return entity_of(Camera, row)

    def _allowed_dates(self, camera: CameraId) -> AllowedDates:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: record_camera_event 5 and get_allowed_event_dates 3. The earliest
        last date verified working is the later of the open deployment's start and its last
        medium with a confirmed time; a later medium whose time is not confirmed sets nothing
        (UC-12 E10, D-664).
        """
        last = last_event(self._camera_events(camera))
        open_deployment = self._find_active_deployment(camera)
        start, earliest_working = None, None
        if open_deployment is not None:
            offset = open_deployment.utc_offset
            start = local_date(open_deployment.period.start, offset)
            confirmed = self._ports.confirmed_times.last_confirmed_time(open_deployment.id)
            moments = [open_deployment.period.start, *([] if confirmed is None else [confirmed])]
            earliest_working = local_date(max(moments), offset)
        dates = allowed_dates(None if last is None else last.date, start, self._today_of(camera))
        return AllowedDates(
            earliest=dates.start,
            latest=dates.end,
            earliest_last_verified_working=earliest_working,
        )

    def _find_active_deployment(self, camera: CameraId) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_camera_event 6. A camera has at most one Active deployment
        that is not deleted (D-198).
        """
        row = DeploymentRow.get_or_none(
            (DeploymentRow.camera == str(camera))
            & DeploymentRow.deleted_at.is_null()
            & (DeploymentRow.state == DeploymentState.ACTIVE.value)
        )
        return None if row is None else entity_of(Deployment, row)

    def _camera_events(self, camera: CameraId) -> list[DatedEvent]:
        """Read every event of a camera, corrections included, in the form that orders them."""
        rows = CameraEventRow.select().where(CameraEventRow.camera == str(camera))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [dated_event(row) for row in rows]

    def _find_event(self, event: CameraEventId) -> CameraEvent:
        """Read one camera event by its identifier.

        Raises:
            UnknownIdentifierError: When the register holds no such event, since the caller chose
                it from the camera's history (P3 of undo_last_camera_event and
                change_retrieval_result).
        """
        row = CameraEventRow.get_or_none(CameraEventRow.id == str(event))
        if row is None:
            message = f"no camera event {event} exists in this register"
            raise UnknownIdentifierError(message)
        return entity_of(CameraEvent, row)

    def _today_of(self, camera: CameraId) -> dt.date:
        """Give today by PACHA's clock at the camera's place (D-637).

        The place is that of the camera's deployment that starts last among those not deleted;
        a camera never placed takes the offset of the register's latest deployment, as
        _last_utc_offset does, and UTC while the register holds none.
        """
        live = DeploymentRow.deleted_at.is_null()
        offset = _latest_offset(live & (DeploymentRow.camera == str(camera)))
        if offset is None:
            offset = _latest_offset(live) or dt.timedelta(0)
        return local_date(self._ports.clock.now(), offset)

    def _event_scene(self, camera: CameraId, event: CameraEventId) -> "_EventScene":
        """Read what an undo or a changed result checks before it writes (UC-12 V5, V8)."""
        the_event = self._find_event(event)
        ended = self._find_deployment_ended_by(event)
        return _EventScene(
            camera=self._find_camera(camera),
            last=last_event(self._camera_events(camera)),
            event=the_event,
            ended=ended,
            later=self._later_deployment(camera, the_event.date, ended),
            today=self._today_of(camera),
        )

    def _later_deployment(
        self, camera: CameraId, day: dt.date, ended: Deployment | None
    ) -> Deployment | None:
        """Find a deployment of the camera, not deleted, that starts on the event's day or later.

        The deployment that the event ended does not count. A deployment of the event's own day
        counts, since a camera retrieved in the morning and placed elsewhere that afternoon
        would otherwise have two Active deployments after the undo (UC-12 E9, D-625).
        """
        rows = DeploymentRow.select().where(
            (DeploymentRow.camera == str(camera)) & DeploymentRow.deleted_at.is_null()
        )
        later = [
            deployment
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            for deployment in (entity_of(Deployment, row) for row in rows)
            if (ended is None or deployment.id != ended.id)
            and local_date(deployment.period.start, deployment.utc_offset) >= day
        ]
        return min(later, key=lambda deployment: deployment.period.start, default=None)

    def _camera_restore_has_dependents(self, camera: CameraId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: undo_camera_restore 4.
        """
        row = CameraTable.get_by_id(str(camera))
        kept = entity_of(Camera, row).last_restore
        if kept is None:
            return False
        # The camera's own last record must still be the restore, which superseded the record
        # that the restore kept; a change made since supersedes the restore instead (D-580).
        # Without a shared record on the row, no restore's record exists to compare the links
        # with, so the undo waits for that record to arrive.
        replaced = None if kept.record is None else str(kept.record)
        if row.superseded_record != replaced or row.record is None:
            return True
        return self._named_since(camera, RecordId(uuid.UUID(row.record)))

    def _find_deployment_ended_by(self, event: CameraEventId) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_last_camera_event 5 and change_retrieval_result 5.
        """
        row = DeploymentRow.get_or_none(DeploymentRow.ending_event == str(event))
        return None if row is None else entity_of(Deployment, row)

    def _find_replacing_deployment(self, deployment: DeploymentId) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_last_camera_event 6. The replacing deployment follows the ended
        one at its station, with another camera, and is not deleted (D-625).
        """
        ended = DeploymentRow.get_by_id(str(deployment))
        row = DeploymentRow.get_or_none(
            (DeploymentRow.previous == str(deployment))
            & (DeploymentRow.station == ended.station)
            & (DeploymentRow.camera != ended.camera)
            & DeploymentRow.deleted_at.is_null()
        )
        return None if row is None else entity_of(Deployment, row)

    def _find_failed_retrieval_periods(self, deployment: DeploymentId) -> set[PeriodWithoutWork]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_last_camera_event 8, change_retrieval_result 7 and
        update_deployment 15.
        """
        rows = PeriodWithoutWorkRow.select().where(
            (PeriodWithoutWorkRow.deployment == str(deployment))
            & (PeriodWithoutWorkRow.origin == PeriodOrigin.FAILED_RETRIEVAL.value)
        )
        return {entity_of(PeriodWithoutWork, row) for row in rows}

    def _find_spellings(self, text: str) -> list[CameraSpelling]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: correct_register_camera_grouping 3. Two cameras may record one text,
        such as the old label of two cameras renamed in turn, so every spelling of the text
        comes back, in the order of its identifier.
        """
        rows = CameraSpellingRow.select().where(CameraSpellingRow.text == text)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return sorted(
            (entity_of(CameraSpelling, row) for row in rows), key=lambda found: str(found.id)
        )

    def _find_surveys(self, surveys: set[SurveyId] | None) -> set[Survey]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_deployment 5, get_survey_period_check 2 and list_surveys 2.
        """
        wanted = [str(survey) for survey in surveys or ()]
        rows = SurveyRow.select().where(SurveyRow.id.in_(wanted))
        return {entity_of(Survey, row) for row in rows}

    def _find_station(self, station: StationId) -> Station:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_deployment 6, update_deployment 6, record_habitat 4,
        add_visit_by_hand 7, register_deployment_from_entries 3, get_proposed_previous_deployment 2,
        list_card_entries 2 and list_unregistered_entries 2.
        """
        row = StationRow.get_or_none(StationRow.id == str(station))
        if row is None:
            # P2 of list_card_entries and its neighbours names a station that the screen showed
            # (UC-14 V11.1), so the local API answers a missing one with 404.
            message = f"no station {station} exists in this register"
            raise UnknownIdentifierError(message)
        return entity_of(Station, row)

    def _date_conflicts(self, dates: DatesToCheck) -> list[DateConflict]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_deployment 7, update_deployment 7, add_visit_by_hand 8 and
        list_date_conflicts 3.
        """
        found: list[DateConflictKind] = []
        moments = [m for m in (dates.start, dates.end, dates.visit_moment) if m is not None]
        if any(moment > self._ports.clock.now() for moment in moments):
            found.append(DateConflictKind.DATE_IN_FUTURE)
        if dates.start is not None and dates.end is not None and dates.end < dates.start:
            found.append(DateConflictKind.END_BEFORE_START)
        if dates.visit_moment is not None and dates.deployment is not None:
            period = self._find_deployment(dates.deployment).period
            if dates.visit_moment < period.start:
                found.append(DateConflictKind.VISIT_BEFORE_PLACEMENT)
            if period.end is not None and dates.visit_moment > period.end:
                found.append(DateConflictKind.VISIT_AFTER_END)
        if dates.start is not None:
            wanted = Interval(dates.start, dates.end)
            if self._overlapped_by(dates.camera, wanted, dates.deployment) is not None:
                found.append(DateConflictKind.OVERLAPS_OTHER_DEPLOYMENT)
        # The summary of the conflicting deployment belongs to the queries of UC-13, which the
        # window calls; a command only needs to know that a conflict exists.
        return [DateConflict(kind=kind, conflicting_deployment=None) for kind in found]

    def _coordinate_problems(
        self, coordinates: Position | None, surveys: set[SurveyId]
    ) -> list[CoordinateProblem]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_deployment 8, update_deployment 8 and list_coordinate_problems 2.
        """
        if coordinates is None:
            return [CoordinateProblem(kind=CoordinateProblemKind.MISSING, distance=None)]
        problem = coordinate_problem(coordinates)
        if problem is not None:
            return [CoordinateProblem(kind=problem, distance=None)]
        links = SurveyDeploymentsRow.select().where(
            SurveyDeploymentsRow.survey.in_([str(survey) for survey in surveys])
        )
        live = DeploymentRow.select().where(
            DeploymentRow.id.in_([link.deployment for link in links])
            & DeploymentRow.deleted_at.is_null()
        )
        stations = StationRow.select().where(StationRow.id.in_([row.station for row in live]))
        places = [entity_of(Station, row).position for row in stations]
        distances = [distance_km(coordinates, place) for place in places if place is not None]
        nearest = min(distances, default=None)
        if nearest is not None and nearest > self._ports.far_from_others_km:
            kind = CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS
            return [CoordinateProblem(kind=kind, distance=nearest)]
        return []

    def _nights_outside(
        self, start: dt.datetime, end: dt.datetime | None, surveys: set[SurveyId]
    ) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_deployment 9, update_deployment 11 and get_survey_period_check 4.

        A survey's period and a deployment's nights are the place's days (D-609), so the caller
        gives the start at the deployment's offset from UTC, and the end reads at that offset too.
        An open deployment counts its nights up to today, as UC-13 E5 counts 8 to 11 January for a
        deployment still running.
        """
        periods = [
            Period(start=survey.period.start, end=survey.period.end or dt.date.max)
            for survey in self._find_surveys(surveys)
        ]
        offset = start.utcoffset() or dt.timedelta(0)
        last = self._ports.clock.now() if end is None else end
        days = nights_between(local_date(start, offset), local_date(last, offset))
        return sum(1 for day in days if day_outside(day, periods))

    def _find_deployment_at(
        self, camera: CameraId, station: StationId, start: dt.datetime
    ) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_deployment 10.
        """
        rows = DeploymentRow.select().where(
            (DeploymentRow.camera == str(camera))
            & (DeploymentRow.station == str(station))
            & DeploymentRow.deleted_at.is_null()
        )
        found = (entity_of(Deployment, row) for row in rows)
        return next((item for item in found if item.period.start == start), None)

    def _find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_deployment 2, delete_deployment 2, join_deployment_group 2,
        join_deployment_group 3, restore_deployment 2, undo_deployment_restore 2,
        record_deployment_without_media 2, record_period_without_work 2 and 12 more.
        """
        row = DeploymentRow.get_or_none(DeploymentRow.id == str(deployment))
        if row is None:
            # P2 of get_deployment_status and its neighbours names a deployment that the screen
            # showed (UC-14 E17.1), so the local API answers a missing one with 404.
            message = f"no deployment {deployment} exists in this register"
            raise UnknownIdentifierError(message)
        return entity_of(Deployment, row)

    def _surveys_change_trap_nights(self, deployment: DeploymentId, surveys: set[SurveyId]) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: update_deployment 12.
        """
        current = self._find_deployment(deployment)
        changed = set(current.surveys) ^ surveys
        last = current.period.end or self._ports.clock.now()
        days = nights_between(
            local_date(current.period.start, current.utc_offset),
            local_date(last, current.utc_offset),
        )
        periods = [
            Period(start=survey.period.start, end=survey.period.end or dt.date.max)
            for survey in self._find_surveys(changed)
        ]
        # A survey counts a deployment's nights inside its period, so a survey added or removed
        # changes what it counts only when one of the nights falls inside it (UC-35 E3, D-792).
        return any(not day_outside(day, [p]) for p in periods for day in days)

    def _find_ending_event(self, deployment: DeploymentId) -> CameraEvent | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_deployment 14.
        """
        ending = self._find_deployment(deployment).ending_event
        if ending is None:
            return None
        return entity_of(CameraEvent, CameraEventRow.get_by_id(str(ending)))

    def _find_previous_deployment(self, deployment: DeploymentId) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_deployment 4.
        """
        previous = self._find_deployment(deployment).previous
        return None if previous is None else self._find_deployment(previous)

    def _deployment_restore_has_dependents(self, deployment: DeploymentId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: undo_deployment_restore 4.
        """
        current = self._find_deployment(deployment)
        return self._restore_basis(current, None, None) != current.restore_basis

    def _find_restore_event(self, deployment: DeploymentId) -> CameraEvent | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_deployment_restore 5.
        """
        standing = self._find_deployment(deployment).standing_restore
        event = None if standing is None else StandingRestore.from_text(standing).restore_event
        row = None if event is None else CameraEventRow.get_or_none(CameraEventRow.id == str(event))
        return None if row is None else entity_of(CameraEvent, row)

    def _find_restore_period(self, deployment: DeploymentId) -> PeriodWithoutWork | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_deployment_restore 6.
        """
        standing = self._find_deployment(deployment).standing_restore
        idle = None if standing is None else StandingRestore.from_text(standing).restore_period
        row = (
            None
            if idle is None
            else PeriodWithoutWorkRow.get_or_none(PeriodWithoutWorkRow.id == str(idle))
        )
        return None if row is None else entity_of(PeriodWithoutWork, row)

    def _find_habitat(self, name: str) -> Habitat | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_habitat 3.

        Only a computer with the coordinators' folder holds the names, and record_habitat runs on
        a coordinator's computer only (QA-5).
        """
        row = HabitatRow.get_or_none(HabitatRow.name == name)
        return None if row is None else entity_of(Habitat, row)

    def _next_habitat_number(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: record_habitat 6.
        """
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return next_number([row.number for row in HabitatRow.select(HabitatRow.number)])

    def _find_visit(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> Visit | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: add_visit_by_hand 9 and get_existing_registration 2.
        """
        rows = (
            VisitRow.select(VisitRow, DeploymentRow.utc_offset)
            .join(DeploymentRow, on=VisitRow.deployment == DeploymentRow.id)
            .where(
                (DeploymentRow.camera == str(camera))
                & (DeploymentRow.station == str(station))
                & DeploymentRow.deleted_at.is_null()
                & (VisitRow.action == action.value)
            )
            .objects()
        )
        for row in rows:
            # Peewee's objects() puts the joined deployment's offset on the visit's row.
            microseconds = getattr(row, "utc_offset")  # noqa: B009  # VisitRow declares no utc_offset.
            offset = dt.timedelta(microseconds=int(microseconds))
            visit = entity_of(Visit, row)
            if local_date(visit.moment, offset) == day:
                return visit
        return None

    def _build_deployments(
        self,
        *,
        request: ImportRequest | None = None,
        entries: set[EpicollectEntryId] | None = None,
        station: StationId | None = None,
    ) -> list[BuiltDeployment]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: confirm_import 3, register_deployment_from_entries 5, get_import_preview
        4 and list_import_doubts 2.
        """
        raise NotImplementedError

    def _find_camera_by_label(self, label: str) -> Camera | None:
        """Find the camera that is not deleted and carries a label, as the register reads it.

        Steps that call it: confirm_import 4 and, through _camera_for_label,
        register_deployment_from_entries 6.
        """
        found = CameraTable.get_or_none(
            (CameraTable.identifier == label) & CameraTable.deleted_at.is_null()
        )
        return None if found is None else entity_of(Camera, found)

    def _find_station_by_code(self, code: str) -> Station | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: confirm_import 5.
        """
        found = StationRow.get_or_none(StationRow.code == code)
        return None if found is None else entity_of(Station, found)

    def _find_entries(self, entries: set[EpicollectEntryId]) -> set[EpicollectEntry]:
        """Find the entries among these that the register holds, so they are registered.

        Steps that call it: confirm_import 6, register_deployment_from_entries 4 and
        list_registered_entries 2.
        """
        rows = EpicollectEntryRow.select().where(
            EpicollectEntryRow.id.in_([str(entry) for entry in entries])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(EpicollectEntry, row) for row in rows}

    def _connection_in_force(self) -> EpicollectConnection:
        """Give the organisation's connection, which V13 replaces or disconnects (its P2).

        Raises:
            LookupError: The organisation has no connection, which P2 forbids.
        """
        connection = self._find_connection()
        if connection is None:
            message = "the organisation has no Epicollect connection (UC-13 V13.1)"
            raise LookupError(message)
        return connection

    def _camera_for_label(self, label: str) -> Camera | None:
        """Find the live camera that a register's label names, by identifier or by spelling.

        A spelling that a coordinator corrected once serves every later import (D-620, D-647).
        """
        camera = self._find_camera_by_label(label)
        if camera is not None:
            return camera
        spelling = CameraSpellingRow.get_or_none(CameraSpellingRow.text == label)
        if spelling is None:
            return self._camera_read_as(label)
        found = self._find_camera(CameraId(uuid.UUID(spelling.camera)))
        return found if found.deleted_at is None else None

    def _camera_read_as(self, label: str) -> Camera | None:
        """Basic query: returns stored data and changes nothing.

        An entry's label is read by its owner and number, so a camera registered or spelt as
        «CAM CT 22» answers to «CAM 22» too (D-620). Steps that call it: _camera_for_label.
        """
        spellings = {read_camera_label(row.text): row.camera for row in CameraSpellingRow.select()}
        for row in CameraTable.select().where(CameraTable.deleted_at.is_null()):
            if read_camera_label(row.identifier) == label:
                return entity_of(Camera, row)
        if label not in spellings:
            return None
        found = self._find_camera(CameraId(uuid.UUID(spellings[label])))
        return found if found.deleted_at is None else None

    def _import_reads(
        self,
        confirmed: list[ShownDeployment],
        confirmation: ImportConfirmation,
    ) -> "_ImportFound":
        """Read what the confirmed deployments find in the register: cameras, stations, purposes.

        Steps 4, 5, 7, 8 and 9 of confirm_import's sequence diagram read here.
        """
        corrections = confirmation.grouping_corrections
        restored = [
            camera.restore(None)
            for g in corrections
            if g.camera is not None and g.restore_deleted_camera
            for camera in [self._find_camera(g.camera)]
            if camera.deleted_at is not None
        ]
        named = {camera.id: camera for camera in restored}
        cameras: dict[str, Camera] = {}
        for label in {s.planned.built.camera_label for s in confirmed}:
            camera = _corrected(corrections, GroupingKind.CAMERA, label, self._camera_for_label)
            if isinstance(camera, uuid.UUID):
                camera = named.get(CameraId(camera)) or self._find_camera(CameraId(camera))
            if camera is not None:
                cameras[label] = camera
        # Every station that a deployment may stand at: the listed ones and those that her
        # corrections name, which P2 asks to exist (UC-13 V9.3).
        listed = {st.id: st for st in (entity_of(Station, row) for row in StationRow.select())}
        for g in corrections:
            if g.kind is GroupingKind.STATION and g.station is not None:
                listed.setdefault(g.station, self._find_station(g.station))
        names = {p for s in confirmed for v in s.planned.built.visits for p in v.entry.purposes}
        last_time = self._ports.confirmed_times.last_confirmed_time
        return _ImportFound(
            cameras=cameras,
            listed=listed,
            purposes={name: found for name in names if (found := self._find_purpose(name))},
            open_deployments={
                camera: _OpenDeployment(deployment=d, last_confirmed=last_time(d.id))
                for camera, d in _open_deployments({c.id for c in cameras.values()}).items()
            },
            recorded=_live_deployments({c.id for c in cameras.values()}),
            taken=frozenset(_live_codes()),
            corrected=[*restored, *self._new_spellings(corrections, named)],
        )

    def _new_spellings(
        self, corrections: tuple[GroupingCorrection, ...], named: Mapping[CameraId, Camera]
    ) -> list[CameraSpelling]:
        """Create a spelling for each label she grouped to a camera, if none records it yet.

        A label that another camera's spelling holds moves through
        correct_register_camera_grouping, which UC-12 V9.2 calls (D-620, D-647).
        """
        spelt = {
            read_camera_label(row.text) for row in CameraSpellingRow.select(CameraSpellingRow.text)
        }
        # Two spellings of one camera that she corrected together need one spelling (D-620).
        corrected = {
            read_camera_label(g.typed_label): (g.typed_label, g.camera)
            for g in corrections
            if g.kind is GroupingKind.CAMERA and g.camera is not None
        }
        return [
            CameraSpelling.create(text, named.get(camera) or self._find_camera(camera))
            for label, (text, camera) in corrected.items()
            if label not in spelt
        ]

    def _visit_change_act(self, visit_changes: VisitChanges) -> "_VisitChangeAct":
        """Give the objects that one set of visit changes gives, as preview and command share it.

        The moves come last, because a visit moves by the moment that every other change gives
        it.
        """
        changes = _VisitChangeAct()
        self._take_chosen_answers(changes, visit_changes.answer_choices)
        self._take_corrections(changes, visit_changes)
        self._take_deletions(changes, visit_changes.visit_deletions)
        for visit, camera in changes.cameras.items():
            self._move_visit(changes, visit, camera)
        self._move_starts(changes)
        return changes

    def _meanings(self) -> dict[str, VisitAnswerKind]:
        """Give the meaning of each question, by the form's wording and by the meaning's name.

        list_visit_answer_changes names an answer that no line maps by its meaning.
        """
        named = {meaning.value: meaning for meaning in COMPARED_ANSWERS}
        return named | {line.question: line.meaning for line in self._find_mapping()}

    def _take_chosen_answers(
        self,
        changes: "_VisitChangeAct",
        choices: tuple[AnswerChoice, ...],
    ) -> None:
        """Apply each answer she chose from the form; her own answers are those PACHA holds.

        Each visit that a choice names keeps Epicollect's present answers as its imported
        answers, whichever source she chose, so that a later import brings only what changed
        since (D-647).

        Raises:
            InvalidInputError: She took the form's answer to a mapped question that no visit
                keeps, such as its station, or for a visit that has no entry, or a camera label
                that names no camera.
        """
        meanings = self._meanings()
        read = self._take_imported(changes, {choice.visit for choice in choices})
        for choice in choices:
            if choice.chosen_source is AnswerSource.COORDINATOR:
                continue
            meaning = meanings.get(choice.question)
            if not (
                meaning is None or meaning is VisitAnswerKind.CAMERA or meaning in _VISIT_ANSWERS
            ):
                # A new station or card moves the visit to other objects, and the contract
                # records no such move. Without this refusal, PACHA would ignore an answer she
                # accepted and not tell her (UC-13 V14, D-656).
                message = (
                    f"the form's answer to {choice.question} changes the visit's "
                    f"{meaning.value}, which confirm_visit_changes cannot record"
                )
                raise InvalidInputError(_CHANGES_INPUT, message)
            visit = changes.visit(choice.visit, self._find_visit_by_id)
            changes.touched.add(visit.deployment)
            answer = read.get(visit.id)
            if answer is None:
                message = f"the visit {visit.id} has no Epicollect entry to take an answer from"
                raise InvalidInputError(_CHANGES_INPUT, message)
            if meaning is VisitAnswerKind.CAMERA:
                changes.cameras[visit.id] = self._camera_named_by(answer)
                continue
            if meaning is not None:
                offset = self._typed_offset(changes.imported[visit.id], visit)
                changes.visits[visit.id] = _VISIT_ANSWERS[meaning](visit, answer, offset)
                continue
            kept = self._find_kept_answer(visit.id, choice.question)
            if kept is not None:
                text = {a.question: a.text for a in answer.kept_answers}.get(choice.question)
                changed = kept.change_text(text)
                changes.others.append(changed)
                if changed.text != kept.text:
                    # The visit's own record carries who confirmed the change, so it is written
                    # even when only a kept answer changes.
                    changes.visits[visit.id] = visit
                    changes.reworded.add(visit.id)

    def _take_imported(
        self, changes: "_VisitChangeAct", visits: set[VisitId]
    ) -> dict[VisitId, Entry]:
        """Keep Epicollect's present answers as the imported ones of each visit a choice names.

        Returns:
            The entry of each of those visits as Epicollect holds it now, without the visits
            added by hand and those whose entry left Epicollect.
        """
        entries = {
            visit: entry for visit in visits if (entry := self._find_entry_of(visit)) is not None
        }
        # Without a choice there is nothing to read, so a correction alone works offline.
        if not entries:
            return {}
        found = self._ports.epicollect.read_chosen_entries({entry.id for entry in entries.values()})
        by_entry = {answer.id: answer for answer in found}
        read: dict[VisitId, Entry] = {}
        for visit_id, entry in entries.items():
            if (answer := by_entry.get(entry.id)) is None:
                continue
            offset = self._typed_offset(entry, self._find_visit_by_id(visit_id))
            read[visit_id] = answer
            changes.imported[visit_id] = entry.take_imported(
                _epicollect_answers(answer, offset), offset
            )
        return read

    def _typed_offset(self, entry: EpicollectEntry, visit: Visit) -> dt.timedelta:
        """Give the offset from UTC that places the times typed in a visit's entry.

        The entry keeps the offset that placed them when it was registered. A move to a deployment
        with another offset would otherwise read as a change of the typed time (D-647). An entry
        without it takes the offset of the deployment that holds the visit.
        """
        if entry.imported_utc_offset is not None:
            return entry.imported_utc_offset
        return self._find_deployment(visit.deployment).utc_offset

    def _camera_named_by(self, entry: Entry) -> Camera:
        """Give the camera that an entry's label names (D-620, D-647).

        Raises:
            InvalidInputError: No camera carries the label, so she records it first.
        """
        camera = self._camera_for_label(entry.camera_label)
        if camera is None:
            message = f"no camera carries the label {entry.camera_label}; record it first"
            raise InvalidInputError(_CHANGES_INPUT, message)
        return camera

    def _take_corrections(self, changes: "_VisitChangeAct", visit_changes: VisitChanges) -> None:
        """Apply the answers that the coordinator corrected herself (UC-13 V14.1, D-656).

        Raises:
            UnknownIdentifierError: A correction names a visit or a camera that is not there.
            InvalidInputError: A correction names a deleted camera, or an answer that a choice
                of the same changes names too.
        """
        meanings = self._meanings()
        chosen = {(c.visit, meanings.get(c.question)) for c in visit_changes.answer_choices}
        for correction in visit_changes.visit_corrections:
            row = VisitRow.get_or_none(VisitRow.id == str(correction.visit))
            if row is None:
                message = f"no visit {correction.visit} exists in this register"
                raise UnknownIdentifierError(message)
            visit = changes.visit(correction.visit, self._find_visit_by_id)
            twice = [
                meaning.value
                for meaning, value in _corrected_answers(correction)
                if value is not None and (visit.id, meaning) in chosen
            ]
            if twice:
                message = f"a choice and a correction both name the {', '.join(twice)}"
                raise InvalidInputError(_CHANGES_INPUT, message)
            if correction.camera is not None:
                camera = self._find_camera(correction.camera)
                if camera.deleted_at is not None:
                    message = "a correction names a deleted camera"
                    raise InvalidInputError(_CHANGES_INPUT, message)
                changes.cameras[visit.id] = camera
            changes.touched.add(visit.deployment)
            changes.visits[visit.id] = visit.revise(
                moment=correction.moment,
                action=correction.action,
                camera_on=correction.camera_on,
                clock_found_wrong=correction.clock_found_wrong,
                camera_time_before_correction=correction.camera_time_before_correction,
            )

    def _move_visit(self, changes: "_VisitChangeAct", visit_id: VisitId, camera: Camera) -> None:
        """Move a visit whose camera changes to that camera's deployment at its station.

        Without a deployment there that holds its moment, the visit gets the doubt
        VisitWithoutDeployment, whose fix joins it to the camera's open deployment (UC-13 E14.1,
        D-652). PACHA records that fix only when she accepts it.
        """
        if visit_id in changes.deleted:
            return
        visit = changes.visit(visit_id, self._find_visit_by_id)
        left = self._find_deployment(visit.deployment)
        if camera.id == left.camera:
            return
        rows = DeploymentRow.select().where(
            (DeploymentRow.camera == str(camera.id)) & DeploymentRow.deleted_at.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        theirs = sorted((entity_of(Deployment, row) for row in rows), key=_by_start)
        moment = visit.moment
        holding = [d for d in theirs if d.station == left.station and _holds(d.period, moment)]
        target = holding[-1] if holding else None
        if target is None:
            # A visit made before the open deployment began cannot belong to it.
            target = next(
                (d for d in reversed(theirs) if d.period.end is None and _holds(d.period, moment)),
                None,
            )
            doubt = _visit_without_deployment(visit_id, camera.id, target)
            changes.doubts.setdefault(left.id, []).append(doubt)
        if target is not None:
            changes.visits[visit_id] = dataclasses.replace(visit, deployment=target.id)
            changes.touched.add(target.id)

    def _changed_visits(self, changes: "_VisitChangeAct") -> set[VisitId]:
        """Name the visits whose answers the act changes, a kept answer included (D-650)."""
        changed = {
            visit.id
            for visit in changes.visits.values()
            if visit != self._find_visit_by_id(visit.id)
        }
        return changed | (changes.reworded - changes.deleted)

    def _take_deletions(
        self, changes: "_VisitChangeAct", deletions: tuple[VisitDeletion, ...]
    ) -> None:
        """Delete the visits she deleted and mark the kept ones whose entry left Epicollect."""
        for deletion in deletions:
            if not deletion.delete:
                entry = self._find_entry_of(deletion.visit)
                if entry is not None and not self._ports.epicollect.has_entry(entry.identifier):
                    changes.others.append(
                        entry.change_no_longer_in_epicollect(no_longer_in_epicollect=True)
                    )
                continue
            gone = changes.visit(deletion.visit, self._find_visit_by_id)
            changes.touched.add(gone.deployment)
            changes.deleted.add(gone.id)
            changes.visits.pop(gone.id, None)
            changes.removals.append(Removal("Visit", gone.id))
            if deletion.move_card_to is not None:
                receiver = changes.visit(deletion.move_card_to, self._find_visit_by_id)
                changes.visits[receiver.id] = receiver.revise(
                    card_taken_out=gone.card_taken_out, card_put_in=gone.card_put_in
                )

    def _move_starts(self, changes: "_VisitChangeAct") -> None:
        """Start each deployment that a visit started at that visit's new time (D-649, D-613).

        A move typed by hand keeps its visit in the deployment that it ends. Without this, a
        new time would move only that end, and one camera could stand in two places (I-06).
        """
        for visit in changes.visits.values():
            if visit.moment == self._find_visit_by_id(visit.id).moment:
                continue
            rows = DeploymentRow.select().where(
                (DeploymentRow.starting_visit == str(visit.id)) & DeploymentRow.deleted_at.is_null()
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            for started in [entity_of(Deployment, row) for row in rows]:
                changes.starts[started.id] = visit.moment
                changes.touched.add(started.id)

    def _rebuild_each(
        self,
        deployments: Iterable[Deployment],
        changes: "_VisitChangeAct",
        ends: Mapping[ImportDoubtId, dt.datetime],
    ) -> list[tuple[Deployment, Deployment]]:
        """Pair each deployment with how the changes leave it, for the preview and the command.

        Raises:
            InvalidInputError: The new dates would leave one camera in two deployments at once
                (I-06).
        """
        pairs = [
            (current, self._rebuilt(current, changes, ends))
            for current in sorted(deployments, key=lambda deployment: str(deployment.id))
        ]
        _refuse_new_overlaps(pairs)
        return pairs

    def _rebuilt(
        self,
        deployment: Deployment,
        changes: "_VisitChangeAct",
        ends: Mapping[ImportDoubtId, dt.datetime],
    ) -> Deployment:
        """Give a deployment with the end that its remaining visits and her end date give.

        The contract derives the state from the visits, and only a visit that takes the camera
        out, or her date, ends a deployment (D-649, D-652). An end that no visit of its own
        gave, such as a theft's or an imported move's, stays. A deployment whose starting visit
        took a new time starts at that time.
        """
        if (start := changes.starts.get(deployment.id)) is not None:
            deployment = dataclasses.replace(
                deployment, period=Interval(start, deployment.period.end)
            )
        rows = VisitRow.select().where(VisitRow.deployment == str(deployment.id))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        stored = [entity_of(Visit, row) for row in rows]
        visits = [
            v for v in changes.visits_of(deployment.id, stored) if not _moved_in(v, deployment)
        ]
        end = ends.get(doubt_id(DoubtKind.MISSING_RETRIEVAL, deployment.id))
        period = rebuilt_period(
            deployment.period,
            [(v.action, v.moment) for v in visits],
            end,
            visit_gave_end=self._visit_gave_end(deployment, stored),
        )
        ending = max(
            (v for v in visits if v.action in ENDING_ACTIONS),
            key=lambda v: (v.moment, str(v.id)),
            default=None,
        )
        if ending is not None:
            event = self._find_visit_event(ending.id)
            # A visit that moved here keeps the event of the camera it named before, which this
            # deployment's camera never gave (point FR7-11).
            if event is not None and event.camera != deployment.camera:
                event = None
            return _ended_at(deployment, period, ending, event)
        if period.end is None:
            return dataclasses.replace(
                deployment,
                period=period,
                state=DeploymentState.ACTIVE,
                end_cause=None,
                ending_event=None,
            )
        if end is not None:
            return _ended_on(dataclasses.replace(deployment, period=period), end)
        return dataclasses.replace(deployment, period=period)

    def _visit_gave_end(self, deployment: Deployment, stored: Sequence[Visit]) -> bool:
        """Tell whether one of the deployment's own visits gave its end, so losing it reopens it."""
        if deployment.ending_event is not None:
            row = CameraEventRow.get_by_id(str(deployment.ending_event))
            return row.visit is not None and VisitId(uuid.UUID(row.visit)) in {v.id for v in stored}
        # A move typed by hand, or a visit that she retyped, ends a deployment without an event and
        # stays in it. The end that an imported move gave came from a visit of the next deployment.
        return any(v.action in ENDING_ACTIONS and not _moved_in(v, deployment) for v in stored)

    def _find_visit_event(self, visit: VisitId) -> CameraEvent | None:
        """Give the retrieval event that a visit gave its camera, if it gave one (D-649)."""
        found = CameraEventRow.get_or_none(CameraEventRow.visit == str(visit))
        return None if found is None else entity_of(CameraEvent, found)

    def _find_purpose(self, name: str) -> Purpose | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: confirm_import 7.
        """
        found = PurposeRow.get_or_none(PurposeRow.name == name)
        return None if found is None else entity_of(Purpose, found)

    def _affected_deployments(self, visit_changes: VisitChanges) -> set[Deployment]:
        """Find the deployments whose visits a choice, a deletion or a card move changes.

        Steps that call it: list_deployment_rebuilds 2.
        """
        visits = {choice.visit for choice in visit_changes.answer_choices}
        for deletion in visit_changes.visit_deletions:
            if deletion.delete:
                visits.add(deletion.visit)
                if deletion.move_card_to is not None:
                    visits.add(deletion.move_card_to)
        touched = {self._find_visit_by_id(visit).deployment for visit in visits}
        return {self._find_deployment(deployment) for deployment in touched}

    def _find_visit_by_id(self, visit: VisitId) -> Visit:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: confirm_visit_changes 3, confirm_visit_changes 5 and
        confirm_visit_changes 6.
        """
        return entity_of(Visit, VisitRow.get(VisitRow.id == str(visit)))

    def _find_kept_answer(self, visit: VisitId, question: str) -> KeptAnswer | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: confirm_visit_changes 4.
        """
        found = KeptAnswerRow.get_or_none(
            (KeptAnswerRow.visit == str(visit)) & (KeptAnswerRow.question == question)
        )
        return None if found is None else entity_of(KeptAnswer, found)

    def _find_entry_of(self, visit: VisitId) -> EpicollectEntry | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: confirm_visit_changes 7. get_deployment also calls it, through
        _visit_view_for, for each visit that it shows.
        """
        found = EpicollectEntryRow.get_or_none(EpicollectEntryRow.visit == str(visit))
        return None if found is None else entity_of(EpicollectEntry, found)

    def _last_utc_offset(self, coordinator: PersonId) -> dt.timedelta:
        """Give the time zone of the coordinator's last answer (UC-13 V9.1).

        The register's rows keep no author, so the answer is the offset of the deployment that
        starts last among those not deleted, which UTC replaces while the register holds none.

        Steps that call it: register_deployment_from_entries 7.
        """
        del coordinator  # No row names the coordinator who gave an offset.
        return _latest_offset(DeploymentRow.deleted_at.is_null()) or dt.timedelta(0)

    def _find_kept_answers(self) -> set[KeptAnswer]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: answer_register_notes_line 2 and get_register_erasure_preview 2.
        """
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(KeptAnswer, row) for row in KeptAnswerRow.select()}

    def _find_connection(self) -> EpicollectConnection | None:
        """Find the organisation's connection in the state Connected, if one stands.

        A disconnected project keeps its row as history, so the organisation may connect again
        (UC-13 V8.1, V13.2).

        Steps that call it: replace_epicollect_client_app 3, disconnect_epicollect_project 3,
        get_epicollect_connection 2 and get_import_preview 2.
        """
        found = EpicollectConnectionRow.get_or_none(
            (EpicollectConnectionRow.organisation == str(self._ports.organisations.current()))
            & (EpicollectConnectionRow.state == EpicollectConnectionState.CONNECTED.value)
        )
        return None if found is None else entity_of(EpicollectConnection, found)

    def _find_mapping(self) -> list[MappedQuestion]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: save_form_mapping 3 and list_changed_questions 2.
        """
        rows = MappedQuestionRow.select().where(
            MappedQuestionRow.organisation == str(self._ports.organisations.current())
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(MappedQuestion, row) for row in rows]

    def _find_survey_by_name(self, name: str) -> Survey | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_survey 3, update_survey 5, restore_survey 3 and
        get_survey_by_name 2. Only a survey that is not deleted holds its name (I-82), so a
        deleted survey may share it.
        """
        rows = SurveyRow.select().where((SurveyRow.name == name) & SurveyRow.deleted_at.is_null())
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return next((entity_of(Survey, row) for row in rows), None)

    def _find_survey(self, survey: SurveyId) -> Survey:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_survey 2, delete_survey 2, restore_survey 2, undo_survey_restore
        2, get_survey 2, get_survey_deletion_warning 2, get_survey_period 2,
        get_survey_restore_undo_preview 2 and 5 more.
        """
        row = SurveyRow.get_or_none(SurveyRow.id == str(survey))
        if row is None:
            # P2 of get_survey and its neighbours names a survey that the list showed (UC-35
            # main-retrieve.1), so the local API answers a missing one with 404.
            message = f"no survey {survey} exists in this register"
            raise UnknownIdentifierError(message)
        return entity_of(Survey, row)

    def _find_contributors(self, survey: SurveyId) -> set[Contributor]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_survey 8. A contributor that an earlier change removed stays
        out (D-228).
        """
        rows = ContributorRow.select().where(
            (ContributorRow.survey == str(survey)) & ContributorRow.removed_at.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Contributor, row) for row in rows}

    def _survey_restore_has_dependents(self, survey: SurveyId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: undo_survey_restore 4.
        """
        row = SurveyRow.get_by_id(str(survey))
        kept = entity_of(Survey, row).last_restore
        if kept is None:
            return False
        # The survey's own last record must still be the restore, which superseded the record
        # that the restore kept; a change made since supersedes the restore instead (D-580). A
        # deployment added or removed since changes the digest (UC-35 V2.4).
        replaced = None if kept.record is None else str(kept.record)
        return row.superseded_record != replaced or (
            grouping_digest(self._grouped_by(survey)) != kept.grouped
        )

    def _append_survey(self, person: PersonId, *entities: Entity) -> None:
        """Append an act that changes a survey, and note its record as what she last saw.

        Her own change is the version she has read, so her next change meets no refusal from
        UC-35 E5 unless someone else changes the survey between the two.
        """
        for record in self._writer.append(person, *entities):
            if record.type == "Survey":
                survey = SurveyId(uuid.UUID(str(record.body["id"])))
                self._note_written(person, survey, record)

    def _grouped_by(self, survey: SurveyId) -> set[DeploymentId]:
        """Give the deployments that a survey groups, deleted ones included (A2, D-228)."""
        links = SurveyDeploymentsRow.select().where(SurveyDeploymentsRow.survey == str(survey))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {DeploymentId(uuid.UUID(link.deployment)) for link in links}

    def _live_deployments_of(self, survey: SurveyId) -> list[Deployment]:
        """Give the deployments that a survey groups and that are not deleted (UC-35 E2).

        The derived query of the class diagram reads the module's file, which the frozen Survey
        cannot reach, so the service answers it for the survey.
        """
        return self._live_deployments_among(self._grouped_by(survey))

    def _live_deployments_among(self, deployments: set[DeploymentId]) -> list[Deployment]:
        """Give those of the deployments that are not deleted, which alone count (D-390)."""
        # A survey groups one season's deployments or a few, far fewer than the 32,766 values
        # that SQLite binds in one statement, so the identifiers go in as a list.
        rows = DeploymentRow.select().where(
            DeploymentRow.id.in_(sorted(str(item) for item in deployments))
            & DeploymentRow.deleted_at.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(Deployment, row) for row in rows]

    def _trap_nights_change(self, a_survey: Survey, changes: SurveyChanges) -> TrapNightsChange:
        """Count the survey's trap-nights before and after the whole change (UC-35 E3.1, D-609).

        The delegated query trap_nights_after of the class diagram needs the deployments' nights,
        which the frozen Survey cannot read, so the service answers it.
        """
        grouped = self._grouped_by(a_survey.id)
        after_grouped = (grouped | changes.deployments_to_add) - changes.deployments_to_remove
        return TrapNightsChange(
            before=self._trap_nights(a_survey.period, grouped),
            after=self._trap_nights(_days_of(changes.period) or a_survey.period, after_grouped),
        )

    def _trap_nights(self, period: Interval[dt.date], deployments: set[DeploymentId]) -> int:
        """Count the worked nights of the deployments that fall inside a survey's period.

        A deleted deployment counts nothing (D-390), and each other one counts its nights inside
        the period (_nights_inside), so a total across surveys counts each night once (D-609).
        """
        live = self._live_deployments_among(deployments)
        return sum(self._nights_inside(deployment, period) for deployment in live)

    def _nights_inside(self, deployment: Deployment, period: Interval[dt.date]) -> int:
        """Count the worked nights of one deployment that fall inside a survey's period (D-609).

        The nights that the effort leaves out do not count: a period without work (D-648), the
        period of a lost or unreadable card, and that of a card gone with a lost camera (D-668).
        The nights marked «hora no recuperable» wait for the task that marks them (FRQ3-4 of
        docs/design/field-register.md). An open deployment counts up to today, as FR1-9 does.
        """
        return nights_inside(self._worked_nights(deployment), period)

    def _worked_nights(self, deployment: Deployment) -> list[dt.date]:
        """Give the nights of a deployment on which the camera worked and the effort counts.

        Each night is the local day on whose evening it starts. A deployment's trap-nights are
        the number of these nights (C2.trapNights), and the register derives them whenever
        a query asks, because no record keeps them.
        """
        offset = deployment.utc_offset
        end = deployment.period.end or self._ports.clock.now()
        idle = PeriodWithoutWorkRow.select().where(
            PeriodWithoutWorkRow.deployment == str(deployment.id)
        )
        days = [
            _local_days(entity_of(PeriodWithoutWork, row).period, offset)
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            for row in idle
        ]
        days += [_local_days(x.period, offset) for x in worked_without_data(deployment.id)]
        if deployment.stay_without_media is not None:
            days.append(_local_days(deployment.stay_without_media, offset))
        gone = period_gone_with_camera(deployment, self._visits_of(deployment))
        if gone is not None:
            days.append(_local_days(gone, offset))
        first = local_date(deployment.period.start, offset)
        return working_nights(first, local_date(end, offset), days)

    def _deleted_among(self, surveys: frozenset[SurveyId]) -> frozenset[SurveyId]:
        """Give the surveys of a set that this computer holds as deleted (D-228).

        A survey whose row has not arrived is left out of the answer, since no deletion is known.
        """
        rows = SurveyRow.select(SurveyRow.id).where(
            SurveyRow.id.in_([str(survey) for survey in surveys])
            & SurveyRow.deleted_at.is_null(is_null=False)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return frozenset(SurveyId(uuid.UUID(row.id)) for row in rows)

    def _other_live_surveys(self, deployment: DeploymentId, survey: SurveyId) -> list[Survey]:
        """Give the surveys other than one that group a deployment and are not deleted (D-609)."""
        links = SurveyDeploymentsRow.select(SurveyDeploymentsRow.survey).where(
            (SurveyDeploymentsRow.deployment == str(deployment))
            & (SurveyDeploymentsRow.survey != str(survey))
        )
        rows = (
            SurveyRow.select()
            .where(SurveyRow.id.in_(links) & SurveyRow.deleted_at.is_null())
            .order_by(SurveyRow.name)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(Survey, row) for row in rows]

    def _marked_deployments(self, purposes: frozenset[PurposeId]) -> set[DeploymentId]:
        """Give the deployments with a visit that the field team marked with a purpose (D-655)."""
        visits = PurposeVisitsRow.select(PurposeVisitsRow.visit).where(
            PurposeVisitsRow.purpose.in_(sorted(str(purpose) for purpose in purposes))
        )
        rows = VisitRow.select(VisitRow.deployment).where(VisitRow.id.in_(visits))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {DeploymentId(uuid.UUID(row.deployment)) for row in rows}

    def _restore_blocker(self, a_survey: Survey) -> str | None:
        """Name the act since a survey's restore that blocks its undo; None while none does.

        The restore keeps only a digest of the deployments it grouped (SurveyRestore), so one
        deployment added or removed since shows as the one whose removal or return gives that
        digest back. Several regroupings since show as one change of the deployments, and a
        change of the survey with the same deployments as a change of the survey (UC-35 V2.4).
        """
        kept = a_survey.last_restore
        if kept is None or not self._survey_restore_has_dependents(a_survey.id):
            return None
        grouped = self._grouped_by(a_survey.id)
        if grouping_digest(grouped) == kept.grouped:
            return keyed(UndoBlocker.SURVEY_CHANGED)
        for deployment in sorted(grouped):
            if grouping_digest(grouped - {deployment}) == kept.grouped:
                added = self._find_deployment(deployment).code
                return keyed(UndoBlocker.DEPLOYMENT_ADDED, added)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in DeploymentRow.select(DeploymentRow.id, DeploymentRow.code):
            other = DeploymentId(uuid.UUID(row.id))
            if other not in grouped and grouping_digest(grouped | {other}) == kept.grouped:
                return keyed(UndoBlocker.DEPLOYMENT_REMOVED, row.code)
        return keyed(UndoBlocker.DEPLOYMENTS_CHANGED)

    def _describe(self, a_survey: Survey, roles: set[Role]) -> SurveyDetail:
        """Give a survey as a member with these roles may see it (UC-35 main-retrieve.2).

        The delegated query describe of the class diagram needs the deployments, stations and
        contributors, which the frozen Survey cannot read, so the service answers it.
        """
        sight = _sight_of(roles)
        grouped = sorted(self._live_deployments_of(a_survey.id), key=_by_code)
        counted = [
            SurveyDeployment(
                deployment=deployment.id,
                code=deployment.code,
                state=deployment.state,
                nights_counted=self._nights_inside(deployment, a_survey.period),
            )
            for deployment in grouped
        ]
        state = SurveyState.LIVE if a_survey.deleted_at is None else SurveyState.DELETED
        return SurveyDetail(
            survey=a_survey.id,
            code=a_survey.code,
            name=a_survey.name,
            period=shown_period(a_survey.period),
            design=_design_of(a_survey),
            state=state,
            area=self._area_of(grouped, sight),
            contributors=self._contributor_views(a_survey.id, sight),
            # Annotators and ML practitioners see no list of deployments (D-791, D-675).
            deployments=None if sight is _Sight.NONE else tuple(counted),
            trap_nights=sum(item.nights_counted for item in counted),
            species=tuple(self._ports.answers.species_at_final(a_survey.id)),
        )

    def _area_of(self, grouped: list[Deployment], sight: "_Sight") -> SurveyArea | None:
        """Give the rectangle of a survey's stations as a member with this sight may see it.

        A coordinator sees the rectangle of the exact positions (C4.area). An expert or a
        specialist sees that of the generalised positions (C4.generalisedArea), at about 11 km
        for a protected station, never drawn from exact coordinates (QA-0, D-354, D-672, D-949).
        The area stays empty while no station has a position.
        """
        if sight is _Sight.NONE:
            return None
        stations = self._stations_of(grouped)
        if sight is _Sight.EXACT:
            exact = {s.position for s in stations if s.position is not None}
            return _area(exact, 0.0)
        shown: set[Position] = set()
        precision: float = GENERALISED_KM
        for station in stations:
            if station.generalised_position is None:
                continue
            if station.protected_since is None:
                shown.add(station.generalised_position)
            else:
                shown.add(generalise_protected(station.generalised_position))
                precision = PROTECTED_KM
        return _area(shown, precision)

    def _stations_of(self, deployments: list[Deployment]) -> list[Station]:
        """Give the stations at which some deployments stand, each once."""
        wanted = sorted({str(deployment.station) for deployment in deployments})
        rows = StationRow.select().where(StationRow.id.in_(wanted))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(Station, row) for row in rows]

    def _contributor_views(self, survey: SurveyId, sight: "_Sight") -> tuple[ContributorView, ...]:
        """Give a survey's contributors as a member with this sight may see them (D-928).

        A coordinator sees every contributor, with the member behind each account. A change of
        the contributors names that member again. Every other member sees institutions and the
        display names of members, never the name of a person typed by hand or a member's
        identifier. A person's typed name whose record for coordinators has not reached this
        computer yet shows to nobody.
        """
        views: list[ContributorView] = []
        for contributor in self._find_contributors(survey):
            if contributor.member is not None:
                name = self._ports.people.display_name_of(contributor.member)
                is_account = True
            elif contributor.name is not None and (
                sight is _Sight.EXACT or contributor.kind is ContributorKind.INSTITUTION
            ):
                name, is_account = contributor.name, False
            else:
                continue
            views.append(
                ContributorView(
                    name=name,
                    kind=contributor.kind,
                    is_account=is_account,
                    role=contributor.role,
                    member=contributor.member if sight is _Sight.EXACT else None,
                )
            )
        return tuple(sorted(views, key=lambda view: (view.name, view.role)))

    def _find_cameras(self, state: CameraState | None, owner: OwnerId | None) -> set[Camera]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_cameras 2 and get_form_lists 2. Only cameras that are not
        deleted count, and a state or an owner, when given, narrows them.
        """
        query = CameraTable.select().where(CameraTable.deleted_at.is_null())
        if state is not None:
            query = query.where(CameraTable.state == to_column(state))
        if owner is not None:
            query = query.where(CameraTable.owner == str(owner))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Camera, row) for row in query}

    def _find_close_name(self, kind: CameraListKind, name: str) -> str | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_close_recorded_name 2.
        """
        table = _NAMED_LISTS[kind]
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        recorded = {row.name for row in table.select(table.name)}
        return next(iter(close_names(name, recorded)), None)

    def _find_deleted_cameras(self) -> set[Camera]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_deleted_cameras 2.
        """
        rows = CameraTable.select().where(CameraTable.deleted_at.is_null(is_null=False))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Camera, row) for row in rows}

    def _profile(self, a_camera: Camera, roles: set[Role]) -> CameraProfile:
        """Give a camera with its events and deployments as a member with these roles sees it.

        Only a coordinator sees the owner, the comment and an event's typed reason (D-635). The
        events follow the order in which the camera's last event is found: the registration,
        then date, then the time each record was made, so every computer lists them alike.
        Each correction names the event it undid, and each event says whether it stands, since
        an event recorded again on an earlier day sorts before the one it replaced (UC-12 E4).
        """
        coordinator = Role.COORDINATOR in roles
        make, model, owner = self._names_of(a_camera)
        rows = list(CameraEventRow.select().where(CameraEventRow.camera == str(a_camera.id)))
        kept = {row.id: entity_of(CameraEvent, row) for row in rows}
        dated = [dated_event(row) for row in rows]
        standing = events_that_stand(dated)
        events = tuple(
            CameraEventView(
                kind=event.kind,
                date=event.date,
                reason=kept[str(event.id)].reason if coordinator else None,
                correcting=event.kind is CameraEventKind.CORRECTION,
                event=event.id,
                corrected=event.corrected,
                stands=event.id in standing,
            )
            for event in in_history_order(dated)
        )
        deployments = sorted(self._live_deployments(a_camera.id), key=_by_start)
        return CameraProfile(
            identifier=a_camera.identifier,
            camera_make=make,
            camera_model=model,
            owner=owner if coordinator else None,
            serial_number=a_camera.serial_number,
            comment=a_camera.comment if coordinator else None,
            state=a_camera.state,
            events=events,
            deployments=tuple(self._deployment_summary(x, roles) for x in deployments),
        )

    def _camera_summary(self, a_camera: Camera, roles: set[Role]) -> CameraSummary:
        """Give one line of a list of cameras; only a coordinator sees the owner (D-635)."""
        make, model, owner = self._names_of(a_camera)
        active = self._find_active_deployment(a_camera.id)
        station = None if active is None else self._find_station(active.station).code
        return CameraSummary(
            camera=a_camera.id,
            identifier=a_camera.identifier,
            camera_make=make,
            camera_model=model,
            owner=owner if Role.COORDINATOR in roles else None,
            state=a_camera.state,
            station=station,
            deleted=a_camera.deleted_at is not None,
        )

    def _names_of(self, a_camera: Camera) -> tuple[str | None, str | None, str | None]:
        """Give the names of a camera's make, model and owner, each None when not recorded."""
        return (
            _name_of(CameraMakeRow, a_camera.camera_make),
            _name_of(CameraModelRow, a_camera.camera_model),
            _name_of(OwnerRow, a_camera.owner),
        )

    def _deployment_summary(self, deployment: Deployment, roles: set[Role]) -> DeploymentSummary:
        """Give one deployment as get_camera shows it to a member with these roles.

        A coordinator sees the station's whole place. Any other role sees the station's code
        only, never its position, band or coordinates (UC-12 Retrieve step 2, D-635). The other
        callers are coordinator-only queries, so only get_camera meets another role here.
        """
        station = self._find_station(deployment.station)
        coordinator = Role.COORDINATOR in roles
        return DeploymentSummary(
            deployment=deployment.id,
            code=deployment.code,
            camera=deployment.camera,
            station=deployment.station,
            place=self._place_of(station) if coordinator else code_only_place(station.code),
            start=deployment.period.start,
            end=deployment.period.end,
            state=deployment.state,
            trap_nights=len(self._worked_nights(deployment)),
        )

    def _place_of(self, station: Station) -> StationPlace:
        """Give a station's place as a coordinator sees it, its habitat named (D-354)."""
        habitat = None
        if station.habitat is not None:
            habitat = HabitatRow.get_by_id(str(station.habitat)).name
        return station_place(
            station.code,
            generalised=station.generalised_position,
            altitude_metres=station.altitude_metres,
            exact=station.position,
            location_name=station.location_name,
            habitat=habitat,
        )

    def _camera_status(self, camera: CameraId) -> CameraStatus:
        """Give a camera's state and where it stands, or when it last changed (UC-13 E1.1).

        A camera with an Active deployment stands at that deployment's station since the local
        day it started. Any other camera shows the date of its last event that stands, which
        the registration gives every camera.
        """
        a_camera = self._find_camera(camera)
        active = self._find_active_deployment(camera)
        if active is not None:
            station = self._find_station(active.station).code
            started = local_date(active.period.start, active.utc_offset)
            return CameraStatus(camera=camera, state=a_camera.state, station=station, since=started)
        last = last_event(self._camera_events(camera))
        since = None if last is None else last.date
        return CameraStatus(camera=camera, state=a_camera.state, station=None, since=since)

    def _place_for(self, station: Station, roles: set[Role]) -> StationPlace:
        """Give a station's place as a member with these roles sees it; the widest role wins.

        A coordinator sees the whole place, an expert or a specialist the code, the generalised
        position and the height band, and any other member the code only (D-354, D-672, D-675).
        """
        match _sight_of(roles):
            case _Sight.EXACT:
                return self._place_of(station)
            case _Sight.GENERALISED:
                return generalised_place(
                    station.code,
                    generalised=station.generalised_position,
                    protected=station.protected_since is not None,
                    altitude_metres=station.altitude_metres,
                )
            case _Sight.NONE:
                return code_only_place(station.code)

    def _shown_summary(self, deployment: Deployment, roles: set[Role]) -> DeploymentSummary:
        """Give one deployment as the list of UC-13 shows it to a member with these roles.

        It differs from _deployment_summary, which UC-12's camera page shows, in the place: an
        expert or a specialist sees the generalised position there too (D-672).
        """
        summary = self._deployment_summary(deployment, roles)
        place = self._place_for(self._find_station(deployment.station), roles)
        return summary.model_copy(update={"place": place})

    def _live_deployments_at(self, station: StationId) -> list[Deployment]:
        """Give the deployments at a station that are not deleted."""
        rows = DeploymentRow.select().where(
            (DeploymentRow.station == str(station)) & DeploymentRow.deleted_at.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [entity_of(Deployment, row) for row in rows]

    def _overlapped_by(
        self, camera: CameraId, period: Interval[dt.datetime], own: DeploymentId | None
    ) -> Deployment | None:
        """Find the camera's other deployment, not deleted, that a period overlaps (I-06).

        Args:
            camera: The camera.
            period: The period that the coordinator typed.
            own: The deployment that the period belongs to, which never overlaps itself.

        Returns:
            The earliest such deployment, or None.
        """
        others = DeploymentRow.select().where(
            (DeploymentRow.camera == str(camera))
            & DeploymentRow.deleted_at.is_null()
            & (DeploymentRow.id != str(own))
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found = [entity_of(Deployment, row) for row in others]
        return min((x for x in found if overlaps(period, x.period)), key=_by_start, default=None)

    def _group_of(self, deployment: Deployment) -> list[Deployment]:
        """Give the deployment group of a deployment, itself included, in the order of time."""
        station = {x.id: x for x in self._live_deployments_at(deployment.station)}
        station[deployment.id] = deployment
        return group_of(deployment.id, station.values())

    def _group_view(self, group: Sequence[Deployment], roles: set[Role]) -> DeploymentGroupView:
        """Show a deployment group with the nights it records and the nights between (D-198)."""
        return DeploymentGroupView(
            deployments=tuple(self._shown_summary(x, roles) for x in group),
            recording_nights=sum(len(self._worked_nights(x)) for x in group),
            nights_between_not_counted=nights_between_not_counted(group),
        )

    def _detail_of(self, deployment: Deployment, roles: set[Role]) -> DeploymentDetail:
        """Give one deployment as a member with these roles reads it (UC-13 Retrieve, D-672).

        Only a coordinator sees the exact place, the habitat, the answers that the field team
        typed and who set the camera up. An expert or a specialist reads the visits' standard
        answers without them (D-650).
        """
        station = self._find_station(deployment.station)
        a_camera = self._find_camera(deployment.camera)
        coordinator = Role.COORDINATOR in roles
        key = str(deployment.id)
        surveys = sorted(self._find_surveys(set(deployment.surveys)), key=_by_name)
        idle_rows = PeriodWithoutWorkRow.select().where(PeriodWithoutWorkRow.deployment == key)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        idle = [entity_of(PeriodWithoutWork, row) for row in idle_rows]
        visits = self._visits_of(deployment)
        group = self._group_of(deployment)
        return DeploymentDetail(
            deployment=deployment.id,
            code=deployment.code,
            camera=deployment.camera,
            camera_state=a_camera.state,
            station=deployment.station,
            place=self._place_for(station, roles),
            start=deployment.period.start,
            end=deployment.period.end,
            end_cause=deployment.end_cause,
            utc_offset=deployment.utc_offset,
            state=deployment.state,
            survey_efforts=tuple(
                SurveyEffort(
                    survey=x.id,
                    survey_name=x.name,
                    trap_nights=self._nights_inside(deployment, x.period),
                )
                for x in surveys
            ),
            trap_nights=len(self._worked_nights(deployment)),
            camera_settings=camera_settings_of(deployment),
            detection_geometry=detection_geometry_of(deployment),
            group=self._group_view(group, roles) if len(group) > 1 else None,
            media_count=self._ports.media.media_count(deployment.id),
            sequence_counts=tuple(self._ports.work.sequence_counts(deployment.id)),
            visits=tuple(
                self._visit_view_for(x, deployment, coordinator=coordinator) for x in visits
            ),
            effort_exclusions=effort_exclusions(
                idle,
                worked_without_data(deployment.id),
                deployment.utc_offset,
                period_gone_with_camera(deployment, visits),
                _stay_without_media(deployment),
            ),
            purposes=self._purposes_of(visits),
            carcass=self._carcass_of(visits),
            set_up_by=self._set_up_by(deployment) if coordinator else None,
            no_media_reason=deployment.no_media_reason,
        )

    def _visits_of(self, deployment: Deployment) -> list[Visit]:
        """Give a deployment's visits in the order of their time, the earliest first."""
        rows = VisitRow.select().where(VisitRow.deployment == str(deployment.id))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return sorted((entity_of(Visit, row) for row in rows), key=lambda x: (x.moment, str(x.id)))

    def _visit_view_for(
        self, visit: Visit, deployment: Deployment, *, coordinator: bool
    ) -> VisitView:
        """Show a visit; the answers that the team typed go to a coordinator only (D-650, D-672).

        Every role sees whether the visit's entry has left Epicollect, since the register keeps
        a visit that the coordinator kept after the entry's deletion and marks it so (UC-13 V16.5,
        D-678).
        """
        entry = self._find_entry_of(visit.id)
        shown = _visit_view(
            visit,
            deployment.camera,
            no_longer_in_epicollect=entry is not None and entry.no_longer_in_epicollect,
        )
        shown = _with_last_change(shown, coordinator=coordinator)
        if not coordinator:
            return shown
        rows = KeptAnswerRow.select().where(KeptAnswerRow.visit == str(visit.id))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        answers = sorted((row.question, row.text or "") for row in rows)
        return shown.model_copy(
            update={
                "answers": tuple(
                    EntryAnswer(question=question, answer=text, kept_as_written=True)
                    for question, text in answers
                )
            }
        )

    def _purposes_of(self, visits: Sequence[Visit]) -> frozenset[str]:
        """Give the names of the purposes that the visits mark (D-655)."""
        wanted = [str(visit.id) for visit in visits]
        links = PurposeVisitsRow.select(PurposeVisitsRow.purpose).where(
            PurposeVisitsRow.visit.in_(wanted)
        )
        named = PurposeRow.select(PurposeRow.name).where(PurposeRow.id.in_(links))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return frozenset(row.name for row in named)

    def _carcass_of(self, visits: Sequence[Visit]) -> CarcassView | None:
        """Give the carcass of the latest visit that has one, or None (D-655)."""
        for visit in reversed(visits):
            row = CarcassRow.get_or_none(CarcassRow.visit == str(visit.id))
            if row is not None:
                weight = None if row.weight is None else f"{row.weight:g}"
                return CarcassView(
                    supplied=row.supplied, animal=row.animal, weight=weight, state=row.state
                )
        return None

    def _set_up_by(self, deployment: Deployment) -> frozenset[str]:
        """Give the names of who set the camera up, as the register keeps them joined (D-672)."""
        if deployment.setup_by is None:
            return frozenset()
        return frozenset(deployment.setup_by.split("; "))

    def _deployment_restore_conflicts(
        self, deployment: Deployment
    ) -> list[DeploymentRestoreConflict]:
        """Name what keeps a deleted deployment from coming back, each with a fix (D-674).

        The rule that restore_deployment applies after the fixes reads the deployment as it
        stands, so the list is empty exactly when a restore without fixes succeeds.
        """
        a_camera = self._find_camera(deployment.camera)
        # The deployment is deleted, so it is not among its camera's live deployments.
        others = self._live_deployments(deployment.camera)
        taken = _live_codes()
        kinds = restore_conflicts(
            deployment.period,
            deployment.code,
            camera_registered=a_camera.state is CameraState.REGISTERED,
            camera_periods=[x.period for x in others],
            taken=taken,
        )
        blocking = self._overlapped_by(deployment.camera, deployment.period, deployment.id)
        return restore_conflict_list(
            kinds,
            deployment=deployment,
            taken_codes=taken,
            camera_status=self._camera_status(deployment.camera),
            blocking=(
                None if blocking is None else self._deployment_summary(blocking, {Role.COORDINATOR})
            ),
        )

    def _replacing_with_media(self, ended: Deployment | None) -> Deployment | None:
        """Give the newer deployment at the ended one's station when it holds media (UC-12 E8)."""
        replacing = None if ended is None else self._find_replacing_deployment(ended.id)
        if replacing is None or self._ports.media.media_count(replacing.id) == 0:
            return None
        return replacing

    def _failed_nights(self, ended: Deployment | None, kind: CameraEventKind) -> int | None:
        """Count the nights of the periods without work that a failed retrieval added (D-666).

        The undo or the changed result removes those periods, so their nights return to the
        effort (D-784). Any other event added none, and the count stays empty.
        """
        if ended is None or kind is not CameraEventKind.RETRIEVED_AND_FAILED:
            return None
        periods = self._find_failed_retrieval_periods(ended.id)
        return sum(nights_in(idle.period, ended.utc_offset) for idle in periods)

    def _camera_restore_blocker(self, camera: CameraId) -> str | None:
        """Name what blocks the undo of a camera's restore; None while nothing does (D-674).

        A change of the camera since the restore supersedes the restore's record; otherwise an
        event, a deployment or a spelling written since names the camera.
        """
        if not self._camera_restore_has_dependents(camera):
            return None
        row = CameraTable.get_by_id(str(camera))
        kept = entity_of(Camera, row).last_restore
        replaced = None if kept is None or kept.record is None else str(kept.record)
        if row.superseded_record != replaced or row.record is None:
            return keyed(UndoBlocker.CAMERA_CHANGED)
        return keyed(UndoBlocker.CAMERA_NAMED)

    def _find_deployments(
        self,
        filter: DeploymentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> set[Deployment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_deployments 2 and list_deployments_to_add 3.
        """
        query = DeploymentRow.select().where(DeploymentRow.deleted_at.is_null())
        if filter.survey is not None:
            links = SurveyDeploymentsRow.select(SurveyDeploymentsRow.deployment).where(
                SurveyDeploymentsRow.survey == str(filter.survey)
            )
            query = query.where(DeploymentRow.id.in_(links))
        if filter.camera is not None:
            query = query.where(DeploymentRow.camera == str(filter.camera))
        if filter.state is not None:
            query = query.where(DeploymentRow.state == to_column(filter.state))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found = {entity_of(Deployment, row) for row in query}
        if filter.period is not None:
            today = self._ports.clock.now()
            found = {x for x in found if _stands_within(x, filter.period, today)}
        if filter.purposes:
            # The purposes narrow by the visits that the field team marked (UC-35 V3.1, D-655).
            marked = self._marked_deployments(filter.purposes)
            found = {x for x in found if x.id in marked}
        return found

    def _find_deleted_deployments(self) -> set[Deployment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_deleted_deployments 2.
        """
        rows = DeploymentRow.select().where(DeploymentRow.deleted_at.is_null(is_null=False))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Deployment, row) for row in rows}

    def _find_stations(self) -> set[Station]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_form_lists 3.
        """
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Station, row) for row in StationRow.select()}

    def _find_memory_cards(self) -> set[MemoryCard]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_form_lists 4.
        """
        organisation = self._ports.organisations.current()
        rows = MemoryCardRow.select().where(MemoryCardRow.organisation == str(organisation))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {MemoryCard(identifier=row.identifier, organisation=organisation) for row in rows}

    def _compare_questions(
        self, questions: list[FormQuestion], mapping: list[MappedQuestion]
    ) -> list[ChangedQuestion]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_changed_questions 4.
        """
        return compare_questions(questions, {line.question for line in mapping})

    def _doubts_of(self, built: list[BuiltDeployment]) -> list[ImportDoubt]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_import_doubts 3.
        """
        return [doubt for deployment in built for doubt in deployment.doubts]

    def _find_registered_entries(self, request: ImportRequest) -> set[EpicollectEntry]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_visit_answer_changes 2.
        """
        del request  # The project gives the request's entries; the register gives all it holds.
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(EpicollectEntry, row) for row in EpicollectEntryRow.select()}

    def _changed_answers(
        self, entries: list[Entry], registered: Mapping[EpicollectEntryId, EpicollectEntry]
    ) -> list[VisitAnswerChange]:
        """Compare each registered entry that Epicollect changed with the visit PACHA holds.

        Epicollect stamps an entry's upload anew when the field team edits it, so an entry whose
        upload comes after the one PACHA registered changed in Epicollect (D-656). Each answer
        that builds the visit then compares three ways: as the last confirmed import read it,
        as PACHA holds it and as Epicollect holds it now. An entry without imported answers, which
        an earlier version registered before its visit arrived, takes the held ones.

        Steps that call it: list_visit_answer_changes 4.
        """
        mapped = {line.meaning: line.question for line in self._find_mapping()}
        changes: list[VisitAnswerChange] = []
        for read in sorted(entries, key=lambda e: e.identifier):
            stored = registered[read.id]
            if read.uploaded_at <= stored.uploaded_at:
                continue
            row = VisitRow.get_or_none(VisitRow.id == str(stored.visit))
            # An entry keeps its row after she deletes its visit (UC-13 V16.5).
            if row is None:
                continue
            visit = entity_of(Visit, row)
            deployment = self._find_deployment(visit.deployment)
            held = VisitAnswers(
                moment=visit.moment,
                action=visit.action,
                camera_on=visit.camera_on,
                clock_found_wrong=visit.clock_found_wrong,
                camera_time_before_correction=visit.camera_time_before_correction,
                camera=self._find_camera(deployment.camera).identifier,
            )
            changes += [
                VisitAnswerChange(
                    visit=visit.id,
                    question=mapped.get(difference.meaning, difference.meaning.value),
                    held_answer=difference.held,
                    epicollect_answer=difference.epicollect,
                    coordinator_answer=difference.coordinator,
                )
                for difference in compare_answers(
                    self._answer_texts(stored.imported_answers() or held),
                    self._answer_texts(held),
                    self._answer_texts(
                        _epicollect_answers(read, self._typed_offset(stored, visit))
                    ),
                )
            ]
        return changes

    def _answer_texts(self, answers: VisitAnswers) -> dict[VisitAnswerKind, str]:
        """Write each compared answer as the screen shows it, so that equal answers match.

        The register reaches a camera through its identifier or through a spelling that a
        coordinator corrected once, which serves every later import (D-647), so two labels of one
        camera are no change of camera.
        """
        camera = self._camera_for_label(answers.camera)
        return {
            VisitAnswerKind.DATE_AND_TIME: answer_text(answers.moment),
            VisitAnswerKind.ACTION: answer_text(answers.action),
            VisitAnswerKind.CAMERA_ON: answer_text(answers.camera_on),
            VisitAnswerKind.CLOCK_FOUND_WRONG: answer_text(answers.clock_found_wrong),
            VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION: answer_text(
                answers.camera_time_before_correction
            ),
            VisitAnswerKind.CAMERA: answers.camera if camera is None else camera.identifier,
        }

    def _find_visits_with_entries(self) -> set[Visit]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_visits_deleted_in_epicollect 2.
        """
        rows = (
            VisitRow.select(VisitRow)
            .join(EpicollectEntryRow, on=EpicollectEntryRow.visit == VisitRow.id)
            .join(DeploymentRow, on=VisitRow.deployment == DeploymentRow.id)
            .where(~EpicollectEntryRow.no_longer_in_epicollect & DeploymentRow.deleted_at.is_null())
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Visit, row) for row in rows}

    def _file_problem(self, register_file: str | None) -> RegisterFileProblem:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_register_file_problem 2.
        """
        return file_problem(Path(register_file or ""))

    def _live_camera_identifiers(self) -> list[str]:
        """Give the identifier of every camera that is not deleted (C1.identifier, D-657)."""
        rows = CameraTable.select(CameraTable.identifier).where(CameraTable.deleted_at.is_null())
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return [row.identifier for row in rows]

    def _refuse_missing_needed_questions(
        self, register_file: str | None, mapped: list[MappedQuestion]
    ) -> None:
        """Refuse an import whose form or file lacks a question that every deployment needs.

        A new question leaves the import as it is, since its answers are kept as written; a
        missing action, date and time or camera leaves PACHA unable to build any deployment, so
        the import reads nothing until she matches another question (UC-13 E8, D-650).

        Raises:
            ValueError: A mapped question of a needed answer is missing, which P4 forbids.
        """
        missing = {
            change.question
            for change in self._compare_questions(
                self._ports.epicollect.read_questions(register_file), mapped
            )
            if change.change is QuestionChange.MISSING
        }
        needed = sorted(line.question for line in mapped if line.meaning in NEEDED_MEANINGS)
        if lacking := [question for question in needed if question in missing]:
            message = f"the form lacks {lacking}, which every deployment needs (UC-13 E8, D-650)"
            raise ValueError(message)

    def _refuse_unreadable_file(self, register_file: str | None) -> None:
        """Refuse a register file that is no export of the project, before reading anything.

        Raises:
            ValueError: The file is no readable export in CSV or JSON, which P3 forbids (D-676).
        """
        if register_file is not None and not is_readable_export(Path(register_file)):
            message = f"{register_file} is no export of the project in CSV or JSON"
            raise ValueError(message)

    def _walk(self, request: ImportRequest) -> "_Walk":
        """Read the request's entries and build every deployment they describe (UC-13 E14.1).

        A deployment that a placement opens keeps plan_import's identifier while no relocation
        or swap cuts it, and the walk adds the swaps, relocations, continued recorded deployments
        and entries that no placement opens, each with its doubt (point QFR4-13 of
        docs/design/field-register.md). A continued deployment's last working moment counts its
        own visits and confirmed media, as add_visit_by_hand counts them (D-664, D-666). A move
        that cuts a run of registered entries names the recorded deployment that holds them.
        """
        entries = self._ports.epicollect.read_entries(request)
        return self._walk_entries(entries, request.utc_offset, Naming())

    def _walk_entries(
        self, entries: list[Entry], utc_offset: dt.timedelta, naming: Naming
    ) -> "_Walk":
        """Build the deployments of entries read, with the cameras that her resolutions name.

        Steps that call it: _walk, and confirm_import again when a resolution names a camera.
        """
        with self._own.bound():
            registered = self._find_entries({e.id for e in entries})
            holders = _holders(registered)
            cameras = {label: self._camera_for_label(label) for label in naming.labels_of(entries)}
            running = _open_deployments({c.id for c in cameras.values() if c is not None})
            stations = [entity_of(Station, row) for row in StationRow.select()]
            codes = {station.id: station.code for station in stations}
            recorded = {
                label: RecordedRun(
                    deployment=d.id,
                    start=d.period.start,
                    station=d.station,
                    station_code=codes[d.station],
                    last_working=self._last_known_working(d),
                )
                for label, camera in cameras.items()
                if camera is not None and (d := running.get(camera.id)) is not None
            }
        held = frozenset(entry.identifier for entry in registered)
        # One set of new stations places the walk, the preview and the records alike (D-620).
        proposed = proposed_stations(entries, utc_offset, stations, STATION_JOIN_DEFAULTS)
        shown = walk_import(
            entries,
            utc_offset,
            WalkPlaces(stations=stations, limits=STATION_JOIN_DEFAULTS, proposed=proposed),
            recorded,
            held=held,
            naming=naming,
        )
        return _Walk(
            entries=entries,
            cameras={label: c.id for label, c in cameras.items() if c is not None},
            shown=_held_cuts(shown, held, holders, {r.deployment for r in recorded.values()}),
            held=held,
            stations=tuple(stations),
            recorded=tuple(recorded.values()),
            proposed=proposed,
        )

    def _resolved_walk(
        self, confirmation: ImportConfirmation
    ) -> tuple["_Walk", ImportConfirmation]:
        """Give the walk that her confirmation records, with the confirmation that fits it.

        The first walk is the one that the preview showed. When a resolution names a camera,
        the entries are walked again with her cameras, and her confirmation moves to what that
        walk builds. Steps that call it: confirm_import 3.

        Raises:
            ValueError: A confirmed entry is registered already, or the confirmation does not
                fit what the preview showed or what her cameras build.
            UnknownIdentifierError: A resolution names a camera that the register lacks.
        """
        request = confirmation.request
        walk = self._walk(request)
        confirmed = _confirmed_of(walk, confirmation)
        with self._own.bound():
            self._refuse_registered_entries(
                {v.entry.id for s in confirmed for v in s.planned.built.visits}
            )
            before = self._walked(walk, request.utc_offset)
            _refuse_unshown(confirmation.confirmed_deployments, before.views)
            refuse_unresolved([before.views[s.planned.id] for s in confirmed], confirmation)
            refuse_split_swaps(before.shown, confirmation.confirmed_deployments)
            confirmation = date_the_earlier(before, confirmation)
            places = WalkPlaces(
                stations=walk.stations, limits=STATION_JOIN_DEFAULTS, proposed=walk.proposed
            )
            labels = self._camera_labels(walk, confirmation)
            naming = naming_of(before, confirmation, labels, places)
        if naming == Naming():
            return walk, confirmation
        # Her cameras move visits between deployments, so the walk builds them again.
        walk = self._walk_entries(walk.entries, request.utc_offset, naming)
        with self._own.bound():
            after = self._walked(walk, request.utc_offset)
            # A visit that she moves may join entries that the register holds already. The
            # preview showed no such deployment, so those entries are checked here (X1).
            moved = {v.entry.identifier for s in confirmed for v in s.planned.built.visits}
            self._refuse_registered_entries(
                {
                    v.entry.id
                    for s in after.shown
                    if not moved.isdisjoint(s.entry_ids)
                    for v in s.planned.built.visits
                }
            )
            return walk, carry_over(confirmation, before, after)

    def _walked(self, walk: "_Walk", utc_offset: dt.timedelta) -> Walked:
        """Give the offered deployments of a walk with the preview of each.

        Steps that call it: confirm_import 3.
        """
        shown = walk.offered()
        preview = self._preview(shown, utc_offset, walk.proposed)
        return Walked(shown=shown, views={v.built_deployment: v for v in preview.deployments})

    def _camera_labels(self, walk: "_Walk", confirmation: ImportConfirmation) -> CameraLabels:
        """Give the label under which the walk follows each camera that a resolution names.

        A camera that the import already follows keeps its label, so a visit that she moves to
        it joins its deployments. A label stands for the camera that her grouping of it gives,
        since confirm_import records the camera of that grouping (D-647). Steps that call it:
        confirm_import 8.

        Raises:
            ValueError: A resolution names a deleted camera, which takes no new work (D-228),
                unless a correction restores it (Q60). Or her grouping gives the camera's own
                label to another camera, so PACHA cannot follow the named one.
            UnknownIdentifierError: A resolution names a camera that the register lacks.
        """
        corrections = confirmation.grouping_corrections
        # The walk knows each camera by the label that its entries read as (D-620). A typed
        # text beside it, such as «CAMCT5» beside «CAM 5», would name one camera twice.
        typed = Naming().labels_of(walk.entries)
        known = {
            label: found
            for label in typed
            if (found := self._grouped_camera(corrections, label)) is not None
        }
        restored = {c.camera for c in corrections if c.restore_deleted_camera}
        named: dict[CameraId, str] = {}
        for resolution in confirmation.doubt_resolutions:
            if resolution.camera is None:
                continue
            camera = self._find_camera(resolution.camera)
            if camera.deleted_at is not None and camera.id not in restored:
                message = f"the camera {camera.identifier} is deleted: name another one"
                raise ValueError(message)
            labels = sorted(label for label, found in known.items() if found == camera.id)
            label = labels[0] if labels else camera.identifier
            if not labels and self._grouped_camera(corrections, label) != camera.id:
                message = (
                    f"your grouping gives the label {label} to another camera, so PACHA cannot "
                    f"follow the camera {label} apart from it: record its visits by hand"
                )
                raise ValueError(message)
            named[camera.id] = label
        return CameraLabels(named=named, known=known)

    def _grouped_camera(
        self, corrections: tuple[GroupingCorrection, ...], label: str
    ) -> CameraId | None:
        """Give the camera that confirm_import records for a label; None for a new one."""
        found = _corrected(corrections, GroupingKind.CAMERA, label, self._camera_for_label)
        if found is None:
            return None
        return CameraId(found) if isinstance(found, uuid.UUID) else found.id

    def _preview(
        self,
        shown: list[ShownDeployment],
        utc_offset: dt.timedelta,
        proposed: Mapping[str, ProposedStation],
    ) -> ImportPreview:
        """Show the planned deployments with their visits, doubts and groupings (D-647, D-652).

        Steps that call it: get_import_preview 4 and list_import_doubts 2.
        """
        cameras = {
            label: self._camera_for_label(label)
            for label in {s.planned.built.camera_label for s in shown}
        }
        listed = [entity_of(Station, row) for row in StationRow.select()]
        # A recorded deployment that the visits continue stands at its own station, wherever
        # its first imported visit stands (QFR4-4).
        places = {
            one.planned.id: (
                _entry_station(one.planned.built.visits[0].entry, listed, proposed)
                if one.recorded is None
                else StationJoin(station=one.recorded.station)
            )
            for one in shown
            if one.follows is None
        }
        places = _with_swapped_in(shown, places)
        brought = {
            one.follows.entry: _camera_id_of(one.planned.built.camera_label, cameras)
            for one in shown
            if one.follows is not None
        }
        recorded = _open_deployments({c.id for c in cameras.values() if c is not None})
        deployments = []
        for one in shown:
            planned = one.planned
            camera = cameras[planned.built.camera_label]
            # The camera's first later placement shows the recorded deployment's missing
            # retrieval, as confirm_import reads it, so only that placement carries the doubt.
            # A first visit of another action continues or ends the recorded deployment, which
            # then carries its own doubts (import_doubts.walk_import).
            running = None if camera is None else recorded.get(camera.id)
            if running is not None and (
                one.recorded is not None or running.period.start < planned.built.start
            ):
                del recorded[running.camera]
                if not one.opens_afresh:
                    running = None
            else:
                running = None
            view = _built_view(
                one,
                utc_offset,
                camera=camera,
                running=running,
                station_doubt=_far_station_doubt(planned, places[planned.id]),
                brought=brought,
            )
            deployments.append(self._with_unrecoverable_times(view, one.recorded))
        return ImportPreview(
            deployments=tuple(deployments),
            cameras=_camera_groupings(
                cameras,
                [v.entry for s in shown for v in s.planned.built.visits],
                self._find_deleted_cameras(),
            ),
            stations=_station_groupings(
                [s for s in shown if s.follows is None], places, listed, proposed
            ),
            # Entry carries no answer on the cards, so the preview groups none (QFR4-3).
            cards=(),
        )

    def _with_unrecoverable_times(
        self, view: BuiltDeployment, recorded: RecordedRun | None
    ) -> BuiltDeployment:
        """Add one doubt for each stretch of a recorded deployment that has no times to trust.

        Only a recorded deployment holds media, so one that the import builds anew carries no
        such doubt. The register records nothing for this doubt, whatever she answers, since
        Media keeps the mark on the files (UC-13 E14.1, D-981).
        """
        if recorded is None:
            return view
        stretches = self._ports.confirmed_times.unrecoverable_spans(recorded.deployment, None)
        doubts = tuple(
            _unrecoverable_times(view.built_deployment, stretch) for stretch in stretches
        )
        return view.model_copy(update={"doubts": view.doubts + doubts})

    def _snapshot(
        self, deployment: Deployment, changes: "_VisitChangeAct", *, after: bool
    ) -> DeploymentSnapshot:
        """Show a deployment's dates, cards and trap-nights, before or after the visit changes."""
        rows = VisitRow.select().where(VisitRow.deployment == str(deployment.id))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        visits = [entity_of(Visit, row) for row in rows]
        if after:
            visits = changes.visits_of(deployment.id, visits)
        end = deployment.period.end or self._ports.clock.now()
        days = _local_days(Interval(deployment.period.start, end), deployment.utc_offset)
        return DeploymentSnapshot(
            start=deployment.period.start,
            end=deployment.period.end,
            cards=frozenset(
                str(card) for v in visits for card in (v.card_taken_out, v.card_put_in) if card
            ),
            trap_nights=self._nights_inside(deployment, days),
        )

    def _rebuild_doubts(
        self, rebuilt: Deployment, ends: Mapping[ImportDoubtId, dt.datetime]
    ) -> tuple[ImportDoubt, ...]:
        """Give the doubt of a rebuilt deployment that a later placement of its camera follows.

        A rebuilt deployment that keeps no end while its camera has a later deployment misses
        its retrieval, and she gives its end date (UC-13 V14.3, V16.3, D-652).
        """
        doubt = doubt_id(DoubtKind.MISSING_RETRIEVAL, rebuilt.id)
        if rebuilt.period.end is not None or doubt in ends:
            return ()
        start = local_date(rebuilt.period.start, rebuilt.utc_offset)
        if self._later_deployment(rebuilt.camera, start, rebuilt) is None:
            return ()
        return (_missing_retrieval(doubt, rebuilt.id),)

    def _suggestion_for(self, visit: Visit) -> DeletedEntrySuggestion:
        """Suggest deleting a visit whose entry left Epicollect when another visit repeats it.

        Another registered visit repeats it when it has the same camera, station, day and
        action (D-678); she moves the card only if she agrees (UC-13 V16.1).
        """
        deployment = self._find_deployment(visit.deployment)
        day = local_date(visit.moment, deployment.utc_offset)
        repeating = next(
            (
                other
                for other in self._visits_like(deployment, visit.action, day)
                if other.id != visit.id
            ),
            None,
        )
        card = visit.card_taken_out or visit.card_put_in
        return DeletedEntrySuggestion(
            visit=_with_last_change(_visit_view(visit, deployment.camera), coordinator=True),
            suggestion=(
                DeletedEntryAction.KEEP_VISIT
                if repeating is None
                else DeletedEntryAction.DELETE_VISIT
            ),
            reason=(
                SuggestionReason.NOT_REPEATED_BY_ANY_VISIT
                if repeating is None
                else SuggestionReason.REPEATED_BY_REGISTERED_VISIT
            ),
            repeating_visit=None if repeating is None else repeating.id,
            card_to_move=None if repeating is None or card is None else str(card),
        )

    def _visits_like(
        self, deployment: Deployment, action: VisitAction, day: dt.date
    ) -> list[Visit]:
        """Give the visits of the camera and station that share an action and a local day."""
        rows = (
            VisitRow.select(VisitRow)
            .join(DeploymentRow, on=VisitRow.deployment == DeploymentRow.id)
            .where(
                (DeploymentRow.camera == str(deployment.camera))
                & (DeploymentRow.station == str(deployment.station))
                & DeploymentRow.deleted_at.is_null()
                & (VisitRow.action == action.value)
            )
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found = [entity_of(Visit, row) for row in rows]
        return sorted(
            (v for v in found if local_date(v.moment, deployment.utc_offset) == day),
            key=lambda v: (v.moment, str(v.id)),
        )

    def _find_deleted_surveys(self) -> set[Survey]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_deleted_surveys 2.
        """
        rows = SurveyRow.select().where(SurveyRow.deleted_at.is_null(is_null=False))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        return {entity_of(Survey, row) for row in rows}

    def _find_visit_of_card(self, card_folder: str) -> Visit:
        """Basic query: returns stored data and changes nothing.

        The visit holds the card once Media's record of the card names it (reactions.CardTakenOut).
        ``card_named`` applies Media's rule for a folder's name (C36), so a path and a bare name
        such as CAM03_R5 find the same visit.

        Steps that call it: get_card_visit 2.
        """
        card = card_named(card_folder)
        row = VisitRow.get_or_none(VisitRow.card_taken_out == str(card))
        if row is None:
            # P2 of get_card_visit names a card that a registered visit holds; a card without one
            # has visits that are not in PACHA yet. The local API answers it with 404, so the
            # screen tells it apart from a fault and offers the station's entries (UC-14 V11.1).
            message = f"no visit of this register holds the card {card}"
            raise UnknownIdentifierError(message)
        return entity_of(Visit, row)

    def _offers_of(self, entries: list[Entry], utc_offset: dt.timedelta) -> list[EntryOffer]:
        """Derived query: computes its answer from stored data and changes nothing.

        The design passes the entries' identifiers; the offer also needs each entry's action,
        typed time and labels, which only the Epicollect port's reading holds, so the step takes
        the entries themselves (QFR-4 in docs/design/field-register.md).

        Steps that call it: list_card_entries 4 and list_unregistered_entries 4.
        """
        held = self._find_entries({entry.id for entry in entries})
        registered = {EpicollectEntryId(entry.identifier) for entry in held}
        return [
            EntryOffer(
                entry=entry.id,
                action=entry.action,
                moment=visit_moment(entry, utc_offset),
                camera_label=entry.camera_label,
                station_label=entry.station_name,
                registered=entry.id in registered,
            )
            for entry in entries
        ]

    def _find_scope_deployments(self, filters: AnalysisFilters) -> set[Deployment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_deployments_with_issues 2.
        """
        raise NotImplementedError

    def _scope_deployments(self, scope: EffortScope) -> set[Deployment]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_camera_operation_matrix 2 and get_effort_report 2.
        """
        raise NotImplementedError

    def _station_efforts(self, rows: list[DeploymentEffort]) -> set[StationEffort]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_effort_report 4.
        """
        raise NotImplementedError

    def _effort_report(
        self, scope: EffortScope, period: Interval[dt.datetime], evidence_level: EvidenceLevel
    ) -> EffortReport:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_effort_report_files 2.
        """
        raise NotImplementedError

    def _render_files(self, report: EffortReport) -> AnalysisFiles:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_effort_report_files 3.
        """
        raise NotImplementedError

    def _camera_restore_conflicts(self, camera: CameraId) -> list[RestoreConflict]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_camera_restore_conflicts 3. A camera that is not deleted and
        holds the identifier now is the one conflict, and the fix proposes a free identifier
        near the old one, such as CAM 203-b (I-03, D-674).
        """
        a_camera = self._find_camera(camera)
        taken = {c.identifier for c in self._find_cameras(None, None) if c.id != camera}
        if a_camera.identifier not in taken:
            return []
        fix = ConflictFix(
            kind=ConflictFixKind.ANOTHER_IDENTIFIER,
            new_identifier=free_identifier_like(a_camera.identifier, taken),
        )
        return [RestoreConflict(conflict=RestoreConflictKind.IDENTIFIER_TAKEN, proposed_fix=fix)]

    def _survey_restore_conflicts(self, survey: SurveyId) -> list[SurveyRestoreConflict]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_survey_restore_conflicts 3.
        """
        a_survey = self._find_survey(survey)
        holder = self._find_survey_by_name(a_survey.name)
        if holder is None or holder.id == a_survey.id:
            return []
        live = SurveyRow.select(SurveyRow.name).where(SurveyRow.deleted_at.is_null())
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        taken = {row.name for row in live}
        # A survey meets one conflict only, its name, and a free name always resolves it (I-82).
        proposed = free_name_like(a_survey.name, taken)
        conflict = SurveyRestoreConflict(
            kind=RestoreConflictKind.NAME_TAKEN, proposed_name=proposed, resolvable=True
        )
        return [conflict]

    def _visit_records(
        self, visit: NewVisit, scene: "_Scene", organisation: OrganisationId
    ) -> list[Entity]:
        """Create the objects of a visit typed by hand, in the order their links need."""
        created: list[Entity] = []
        station = scene.station
        if visit.new_station is not None:
            station = _new_station(visit.new_station, organisation)
            created.append(station)
        new_visit = Visit.create(
            visit.moment,
            visit.action,
            scene.deployment,
            camera_on=visit.camera_on,
            clock_found_wrong=visit.clock_found_wrong,
            camera_time_before_correction=visit.camera_time_before_correction,
            card_taken_out=self._imported(visit.card_out),
            card_put_in=self._imported(visit.card_in),
        )
        created.append(new_visit)
        created.extend(self._ending(visit, scene, new_visit, station))
        return created

    def _ending(
        self, visit: NewVisit, scene: "_Scene", new_visit: Visit, station: Station | None
    ) -> list[Entity]:
        """Create what the visit ends or starts: an idle period, an event and deployments.

        The station is where a relocation moves the camera, listed or added with the visit.
        """
        found: list[Entity] = []
        day = local_date(visit.moment, scene.deployment.utc_offset)
        if not visit.camera_on and visit.action in _FINDS_OFF:
            period = Interval(scene.last_working, visit.moment)
            found.append(PeriodWithoutWork.create(period, scene.deployment, found_at=new_visit))
        event = None
        if visit.action in _RETRIEVES:
            kind = (
                CameraEventKind.RETRIEVED_AND_WORKING
                if visit.camera_on
                else CameraEventKind.RETRIEVED_AND_FAILED
            )
            event = CameraEvent.create(kind, day, scene.camera, visit=new_visit)
            found.append(event)
        if visit.action in _END_CAUSE:
            found.append(_ended(scene.deployment, visit, event))
        start = Interval(visit.moment, None)
        # Each new deployment joins the surveys of the one it ends, so that every survey keeps
        # counting the station's nights after the change (D-613, D-609). A survey deleted here
        # cannot take new work, so the new deployment leaves it out (D-228).
        if scene.brought is not None:
            code = deployment_code(scene.here.code, scene.brought.identifier, day, scene.taken)
            swapped_in = Deployment.create(
                code,
                start,
                scene.deployment.utc_offset,
                scene.brought,
                scene.here,
                previous=scene.deployment,
                starting_visit=new_visit,
            )
            found.append(swapped_in.add_surveys_of(scene.deployment, deleted=scene.deleted_surveys))
        if visit.action is VisitAction.RELOCATION and station is not None:
            code = deployment_code(station.code, scene.camera.identifier, day, scene.taken)
            moved = Deployment.create(
                code,
                start,
                scene.deployment.utc_offset,
                scene.camera,
                station,
                starting_visit=new_visit,
            )
            found.append(moved.add_surveys_of(scene.deployment, deleted=scene.deleted_surveys))
        return found

    def _find_registered_camera(self, camera: CameraId) -> Camera:
        """Find a camera that may start a deployment, which only a Registered one may (UC-13 E1).

        A camera that is deployed elsewhere, faulty, lost or retired raises CameraNotAvailable
        (D-612).
        """
        found = self._find_camera(camera)
        if found.state is not CameraState.REGISTERED:
            message = f"the camera {found.identifier} is {found.state.value}"
            raise CameraNotAvailable(message)
        return found

    def _refuse_date_conflicts(self, dates: DatesToCheck) -> None:
        """Raise DatesConflict, naming every conflict, when the dates break a rule (UC-13 E2)."""
        if conflicts := self._date_conflicts(dates):
            raise DatesConflict(", ".join(c.kind.value for c in conflicts))

    def _refuse_repeated_visit(self, current: Deployment, camera: Camera, visit: NewVisit) -> None:
        """Refuse a visit whose camera, station, day and action a registered visit already has.

        The day is the visit's local date at the deployment's offset (UC-13 E15, D-654, D-678).
        """
        day = local_date(visit.moment, current.utc_offset)
        if self._find_visit(current.camera, current.station, day, visit.action) is not None:
            message = f"a {visit.action.value} of {camera.identifier} on {day} is registered"
            raise VisitAlreadyRegistered(message)

    def _check_new_place(self, request: NewDeployment) -> None:
        """Refuse bad coordinates, then unconfirmed warnings (UC-13 E4, UC-13 E5, D-609)."""
        problems = []
        if request.new_station is not None:
            problems = self._coordinate_problems(
                request.new_station.coordinates, set(request.surveys)
            )
        kinds = {problem.kind for problem in problems}
        if kinds & {CoordinateProblemKind.MISSING, CoordinateProblemKind.INVALID}:
            raise CoordinatesInvalid(", ".join(sorted(kind.value for kind in kinds)))
        warned = request.acknowledged_warnings
        far = CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS in kinds
        # The nights are the place's days, so the start goes in at the place's offset (D-609).
        start = request.start.astimezone(dt.timezone(request.utc_offset))
        outside = self._nights_outside(start, None, set(request.surveys)) > 0
        if (far and DeploymentWarning.FAR_COORDINATES not in warned) or (
            outside and DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS not in warned
        ):
            message = "a warning of UC-13 E4 or E5 waits for the coordinator's confirmation"
            raise WarningNotConfirmed(message)

    def _refuse_registered_entries(self, entries: set[EpicollectEntryId]) -> None:
        """Refuse entries that the register already holds, from any computer (UC-13 E11)."""
        if registered := self._find_entries(entries):
            names = ", ".join(sorted(entry.identifier for entry in registered))
            message = f"the entries {names} are already registered"
            raise EntryAlreadyRegistered(message)

    def _last_known_working(
        self, deployment: Deployment, *, visits_before: dt.datetime | None = None
    ) -> dt.datetime:
        """Give the last moment the deployment's camera is known to have worked (D-664, D-666).

        The camera worked at the deployment's start, at each visit that found it working, from
        each revision that found it off and restarted it (D-648), and at the last medium whose
        time Media confirmed. The latest of these counts, so two periods never overlap (I-09).
        An instant «visits_before» leaves out the visits from that instant on, such as a
        retrieval whose result was typed wrong (D-784). The confirmed medium still counts, even
        one taken after that instant, because its time comes from the camera and no visit typed it.
        """
        rows = VisitRow.select().where(VisitRow.deployment == str(deployment.id))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        visits = [
            visit
            for visit in (entity_of(Visit, row) for row in rows)
            if visits_before is None or visit.moment < visits_before
        ]
        moments = [
            deployment.period.start,
            *(
                visit.moment
                for visit in visits
                if camera_worked_at(visit.action, camera_on=visit.camera_on)
            ),
        ]
        confirmed = self._ports.confirmed_times.last_confirmed_time(deployment.id)
        if confirmed is not None:
            moments.append(confirmed)
        return max(moments)

    def _append_seen(
        self, coordinator: PersonId, *entities: Entity, confirmed: Collection[VisitId] = ()
    ) -> None:
        """Append one act's records and note each deployment's record as what she last saw.

        Every command of the service appends through here, so any act of hers that writes a
        deployment, a visit added by hand included, gives her the version it wrote. Her next
        change of that deployment therefore raises no DeploymentEditedMeanwhile unless someone
        else writes the deployment between the two (UC-13 E7, CE-5).
        """
        for record in self._writer.append(coordinator, *entities, confirmed=confirmed):
            if record.type == "Deployment":
                deployment = DeploymentId(uuid.UUID(str(record.body["id"])))
                self._note_written(coordinator, deployment, record)

    def _note_written(self, person: PersonId, edited: EditedObject, record: Record) -> None:
        """Note the shared record that a person's own act wrote for an object.

        PACHA may take the act back, since it never reached the cloud store (UC-01 E6). The note
        then returns to the record that this one supersedes, or to an earlier one that she read.
        """
        self._reads.note_change(
            person,
            edited,
            over=record.superseded_record,
            version=record.identifier,
            by=record.identifier,
        )

    def _refuse_edited_meanwhile(self, coordinator: PersonId, current: Deployment) -> None:
        """Raise DeploymentEditedMeanwhile when another record wrote the deployment after hers.

        The guard compares records, so a change that someone else makes and then reverts still
        counts (D-580). A state that the register derives writes no record, so it
        counts as no change. A coordinator who saw no version on this computer since its start
        has nothing to compare, so her change goes through (UC-13 E7.1).
        """
        if self._reads.changed_since(coordinator, current.id, current.current_record()):
            message = f"someone else changed {current.code} after the version she read"
            raise DeploymentEditedMeanwhile(message)

    def _camera_of_change(self, current: Deployment, change: DeploymentChange) -> Camera:
        """Give the deployment's camera after the change; a new camera must be Registered.

        A change that names the deployment's own camera changes nothing, so that camera, which
        this deployment keeps Deployed, raises no CameraNotAvailable (UC-13 E1).
        """
        if change.camera is None or change.camera == current.camera:
            return self._find_camera(current.camera)
        return self._find_registered_camera(change.camera)

    def _check_changed_place(
        self,
        current: Deployment,
        change: DeploymentChange,
        station: Station,
        period: Interval[dt.datetime],
    ) -> None:
        """Refuse what UC-13 E4, E6 and E5 refuse, in the order of the contract's X3, X4 and X5."""
        problems = self._coordinate_problems(station.position, set(current.surveys))
        kinds = {problem.kind for problem in problems}
        if kinds & {CoordinateProblemKind.MISSING, CoordinateProblemKind.INVALID}:
            raise CoordinatesInvalid(", ".join(sorted(kind.value for kind in kinds)))
        self._refuse_excluded_media(current, change)
        far = CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS in kinds
        self._refuse_unconfirmed_warnings(
            current, change, period, far=far and change.station is not None
        )

    def _refuse_excluded_media(self, current: Deployment, change: DeploymentChange) -> None:
        """Raise DatesExcludeImportedMedia when the dates leave out imported media (UC-13 E6).

        A later photo whose time is not confirmed sets nothing, so the start reads the first
        confirmed time and the end the last one (D-664).
        """
        first = self._ports.media.first_medium_time(current.id)
        last = self._ports.confirmed_times.last_confirmed_time(current.id)
        late_start = change.start is not None and first is not None and change.start > first
        early_end = change.end is not None and last is not None and change.end < last
        if late_start or early_end:
            message = f"the media of {current.code} run from {first} to {last}"
            raise DatesExcludeImportedMedia(message)

    def _refuse_unconfirmed_warnings(
        self,
        current: Deployment,
        change: DeploymentChange,
        period: Interval[dt.datetime],
        *,
        far: bool,
    ) -> None:
        """Raise WarningNotConfirmed for a warning of the change that she did not confirm.

        The nights are the place's days, so the start goes in at the place's offset, and the
        surveys are those the deployment keeps after the change (D-609, UC-13 E5, UC-35 E3).
        """
        offset = change.utc_offset or current.utc_offset
        start = period.start.astimezone(dt.timezone(offset))
        kept = set(current.surveys) if change.surveys is None else set(change.surveys)
        dated = change.start is not None or change.end is not None
        raised = {
            DeploymentWarning.FAR_COORDINATES: far,
            DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS: (
                dated and self._nights_outside(start, period.end, kept) > 0
            ),
            DeploymentWarning.SURVEY_TRAP_NIGHTS_CHANGE: (
                change.surveys is not None and self._surveys_change_trap_nights(current.id, kept)
            ),
        }
        if any(on and kind not in change.acknowledged_warnings for kind, on in raised.items()):
            message = "a warning of UC-13 E4, UC-13 E5 or UC-35 E3 waits for her confirmation"
            raise WarningNotConfirmed(message)

    def _refuse_restore_conflicts(
        self, current: Deployment, camera: Camera, after: Interval[dt.datetime], code: str
    ) -> None:
        """Raise RestoreConflictUnresolved when a conflict remains after the fixes (UC-13 E13).

        An end before the start or later than now resolves nothing, since no deployment can end
        there (UC-13 E2).
        """
        end = after.end
        if (
            end is not None
            and end != current.period.end
            and not (after.start <= end <= self._ports.clock.now())
        ):
            message = f"{current.code} cannot end on {end}, outside its start and today"
            raise RestoreConflictUnresolved(message)
        others = DeploymentRow.select().where(
            (DeploymentRow.camera == str(current.camera))
            & DeploymentRow.deleted_at.is_null()
            & (DeploymentRow.id != str(current.id))
        )
        remaining = restore_conflicts(
            after,
            code,
            camera_registered=camera.state is CameraState.REGISTERED,
            camera_periods=[entity_of(Deployment, row).period for row in others],
            taken=_live_codes(),
        )
        if remaining:
            message = f"{current.code} still conflicts: " + ", ".join(k.value for k in remaining)
            raise RestoreConflictUnresolved(message)

    def _restore_basis(
        self,
        deployment: Deployment,
        event: CameraEvent | None,
        idle: PeriodWithoutWork | None,
    ) -> str:
        """Give the digest of what a restore leaves, which a later record changes (D-674, D-711).

        The digest covers the deployment as a person's act sets it, its visits, its periods
        without work, the deployments that continue it, its camera's events and its media count.
        A later visit, event, period, link, import or change of the deployment therefore depends on
        the restore, since a deleted deployment takes no new media (UC-13 V10, E13). The restore
        passes the event and the period that it is about to record.
        """
        key = str(deployment.id)
        visits = VisitRow.select(VisitRow.id).where(VisitRow.deployment == key)
        periods = PeriodWithoutWorkRow.select(PeriodWithoutWorkRow.id).where(
            PeriodWithoutWorkRow.deployment == key
        )
        events = CameraEventRow.select(CameraEventRow.id).where(
            CameraEventRow.camera == str(deployment.camera)
        )
        followers = DeploymentRow.select(DeploymentRow.id).where(DeploymentRow.previous == key)
        basis = {
            "deployment": _edited_text(deployment),
            "visits": sorted(row.id for row in visits),
            "periods": sorted({row.id for row in periods} | ({str(idle.id)} if idle else set())),
            "events": sorted({row.id for row in events} | ({str(event.id)} if event else set())),
            "followers": sorted(row.id for row in followers),
            "media": self._ports.media.media_count(deployment.id),
        }
        return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()

    def _imported(self, card: CardId | None) -> CardId | None:
        """Give the card a visit links, which only an imported card is (UC-13 V11.2, UC-14)."""
        if card is None or not self._ports.cards.is_imported(card):
            return None
        return card

    def _fitting_stay(self, a_dep: Deployment, period: Period) -> Interval[dt.datetime]:
        """Give the instants of a period without work, or refuse a period that does not fit.

        The days must lie inside the deployment and cover a night (rules.fit_of). The instants
        must then meet no other live deployment of the camera, which another computer may have
        recorded since the coordinator typed the days, and no other period without work of the
        deployment (UC-13 E12, D-667, I-09). The refusal says which.

        Raises:
            PeriodWithoutWorkNotAllowed: The period breaks one of those rules.
        """
        days = f"{period.start} to {period.end}"
        fit = fit_of(period, a_dep.period, a_dep.utc_offset, self._ports.clock.now())
        if fit is not PeriodFit.INSIDE:
            message = f"the period from {days} of {a_dep.code} {fit.value}"
            raise PeriodWithoutWorkNotAllowed(message)
        stay = stay_in(period, a_dep.period, a_dep.utc_offset)
        others = DeploymentRow.select().where(
            (DeploymentRow.camera == str(a_dep.camera))
            & DeploymentRow.deleted_at.is_null()
            & (DeploymentRow.id != str(a_dep.id))
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        met = sorted(
            row.code for row in others if overlaps(stay, entity_of(Deployment, row).period)
        )
        if met:
            message = f"the period from {days} overlaps the deployment {', '.join(met)}"
            raise PeriodWithoutWorkNotAllowed(message)
        periods = PeriodWithoutWorkRow.select().where(
            PeriodWithoutWorkRow.deployment == str(a_dep.id)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        if any(overlaps(stay, entity_of(PeriodWithoutWork, row).period) for row in periods):
            message = f"the period from {days} overlaps another period without work of {a_dep.code}"
            raise PeriodWithoutWorkNotAllowed(message)
        return stay


# The actions whose visit, finding the camera off, starts a period without work (D-648, D-666).
_FINDS_OFF: Final = frozenset({VisitAction.REVISION, VisitAction.RETRIEVAL})
# The actions that take the deployment's camera out and record its retrieval event (D-649).
_RETRIEVES: Final = frozenset({VisitAction.RETRIEVAL, VisitAction.SWAP})
# The cause with which each action ends the deployment; a retrieval's cause is its event's kind
# (Deployment.endCause, D-649).
_END_CAUSE: Final[Mapping[VisitAction, EndCause | None]] = MappingProxyType(
    {
        VisitAction.RETRIEVAL: None,
        VisitAction.SWAP: EndCause.SWAPPED,
        VisitAction.RELOCATION: EndCause.RELOCATED,
    }
)


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field per read that the act makes first.
class _Scene:
    """What add_visit_by_hand read before it creates the visit's objects.

    Attributes:
        deployment: The deployment that the visit belongs to.
        camera: The deployment's camera.
        brought: The camera that a swap brings; None for every other action.
        station: The station that a relocation moves to, when it names a listed one.
        here: The deployment's own station.
        last_working: The last moment the deployment's camera is known to have worked.
        taken: The codes of the deployments that are not deleted.
        deleted_surveys: The deployment's surveys that this computer holds as deleted.
    """

    deployment: Deployment
    camera: Camera
    brought: Camera | None
    station: Station | None
    here: Station
    last_working: dt.datetime
    taken: set[str]
    deleted_surveys: frozenset[SurveyId]


class _Sight(enum.Enum):
    """How much of a survey's places and people a member sees, by the member's roles."""

    EXACT = "exact"
    GENERALISED = "generalised"
    NONE = "none"


_NAMED_LISTS: Final[
    Mapping[CameraListKind, type[CameraMakeRow] | type[CameraModelRow] | type[OwnerRow]]
] = MappingProxyType(
    {
        CameraListKind.MAKE: CameraMakeRow,
        CameraListKind.MODEL: CameraModelRow,
        CameraListKind.OWNER: OwnerRow,
    }
)
"""The table of each list whose names a new name must not repeat in another spelling (D-623).

The operation receives no make, so a new model is compared with the models of every make.
"""


def _sight_of(roles: set[Role]) -> _Sight:
    """Give what a member with these roles sees of a survey; the widest role wins.

    A coordinator sees the exact area and every contributor (D-607); an expert or a specialist
    the generalised area and the deployments (D-672); an annotator or an ML practitioner neither
    (D-791, D-675).
    """
    if Role.COORDINATOR in roles:
        return _Sight.EXACT
    if roles & {Role.EXPERT, Role.SPECIALIST}:
        return _Sight.GENERALISED
    return _Sight.NONE


def _area(positions: set[Position], precision: float) -> SurveyArea | None:
    """Give the smallest rectangle that holds some positions, or None when there are none.

    SurveyArea carries positions only, so the rectangle of C4.area travels as two corners: the
    south-west one, then the north-east one. A single station gives two equal corners.
    """
    extent = extent_of(positions)
    if extent is None:
        return None
    corners = (
        Position(latitude=extent.south, longitude=extent.west),
        Position(latitude=extent.north, longitude=extent.east),
    )
    return SurveyArea(positions=corners, precision=precision)


def _by_code(deployment: Deployment) -> str:
    """Order deployments by their readable code, the order in which the screens list them."""
    return deployment.code


def _design_of(a_survey: Survey) -> SamplingDesign:
    """Give a survey's design; create_survey always gives one (UC-35 main-create.1)."""
    if a_survey.sampling_design is None:
        message = f"the survey {a_survey.name} has no design"
        raise ValueError(message)
    return a_survey.sampling_design


def _deletion_of(a_survey: Survey) -> dt.datetime:
    """Give when a deleted survey was deleted."""
    if a_survey.deleted_at is None:
        message = f"the survey {a_survey.name} is not deleted"
        raise ValueError(message)
    return a_survey.deleted_at


def _newest_deletion_first(a_survey: Survey) -> tuple[float, str]:
    """Order deleted surveys from the latest deletion back, since she restores a recent one."""
    return (-_deletion_of(a_survey).timestamp(), a_survey.name)


def _stands_within(deployment: Deployment, period: Period, today: dt.datetime) -> bool:
    """Tell whether a deployment stands on some local day of a period, its end day included."""
    offset = deployment.utc_offset
    first = local_date(deployment.period.start, offset)
    last = local_date(deployment.period.end or today, offset)
    return first <= period.end and period.start <= last


# The attributes of a deployment that no person's act sets: its state and trap-nights follow from
# other records (s12.6.2 of Object-Oriented Analysis and Design for Information Systems), and the
# two columns of a restore describe the act itself (D-674).
_DERIVED: Final = frozenset(
    {
        "state",
        "trap_nights",
        "covered_trap_nights",
        "timestamp_issues",
        "standing_restore",
        "restore_basis",
    }
)


def _edited_text(deployment: Deployment) -> str:
    """Give the deployment as a person's act leaves it, as a JSON text for a restore's digest."""
    whole = whole_body_of(deployment)
    values = {name: value for name, value in whole.items() if name not in _DERIVED}
    values["surveys"] = [str(survey) for survey in sorted(deployment.surveys)]
    return json.dumps(values, sort_keys=True)


def _standing_restore(
    current: Deployment, event: CameraEvent | None, idle: PeriodWithoutWork | None
) -> StandingRestore:
    """Give what the undo of this restore puts back on the deleted deployment, and removes.

    Raises:
        ValueError: The deployment is not deleted, so a restore breaks its precondition P2.
    """
    if current.deleted_at is None:
        message = f"{current.code} is not deleted, so it has nothing to restore"
        raise ValueError(message)
    return StandingRestore(
        deleted_at=current.deleted_at,
        period_end=current.period.end,
        code=current.code,
        state=current.state,
        end_cause=current.end_cause,
        ending_event=current.ending_event,
        restore_event=None if event is None else event.id,
        restore_period=None if idle is None else idle.id,
    )


_EVENT_INPUT: Final = "event"
"""The parameter of record_camera_event that carries the event, as a refusal names it."""
_MATCHES_INPUT: Final = "matches"
"""The parameter of save_form_mapping that carries the mapping, as a refusal names it."""
_RECORDED_HERE: Final = (
    frozenset(CameraEventKind)
    - RETRIEVALS
    - {
        CameraEventKind.REGISTERED,
        CameraEventKind.CORRECTION,
    }
)
"""The events that Manage cameras records; the form for visits records the retrievals (P3)."""


def _refuse_event_outside_manage_cameras(event: CameraEventRecord) -> None:
    """Refuse an event that breaks P3 or P4 of record_camera_event.

    The screen offers only the kinds that Manage cameras records, and it asks a loss for its
    last date verified working, so either break is the caller's fault. The local API answers it
    with 422, and the message names the rule without the refused value. The check stays out of
    the operation's docstring, whose Raises section names only the Field register's own errors.

    Args:
        event: The event that she records.

    Raises:
        InvalidInputError: When the event is a retrieval, a swap, a correction or the
            registration (P3), or when a loss lacks its last date verified working or gives one
            after its own date (P4).
    """
    if event.kind not in _RECORDED_HERE:
        message = "Manage cameras records no retrieval, swap, correction or registration"
        raise InvalidInputError(_EVENT_INPUT, message)
    working = event.last_verified_working
    if event.kind in LOSING_EVENTS and (working is None or working > event.date):
        message = "a loss needs a last date verified working on or before its own date"
        raise InvalidInputError(_EVENT_INPUT, message)


@dataclasses.dataclass(frozen=True)
class _EventScene:
    """What an undo or a changed result read before it checks the event that the window named.

    Attributes:
        camera: The camera.
        last: Its last event that stands (rules.last_event).
        event: The event that the window named.
        ended: The deployment that the event ended, if any.
        later: A deployment of the camera from the event's day on, other than the ended one.
        today: Today by PACHA's clock at the camera's place.
    """

    camera: Camera
    last: DatedEvent | None
    event: CameraEvent
    ended: Deployment | None
    later: Deployment | None
    today: dt.date

    def refuse_unless_last(self, event: CameraEventId) -> None:
        """Raise LastEventChanged when the named event is no longer the last (UC-12 E5)."""
        if self.last is None or self.last.id != event:
            message = f"the last event of the camera {self.camera.identifier} changed"
            raise LastEventChanged(message)

    def refuse_later(self) -> None:
        """Raise CameraHasLaterDeployment when a deployment follows the event (UC-12 E9)."""
        if self.later is not None:
            message = f"the camera {self.camera.identifier} has the deployment {self.later.code}"
            raise CameraHasLaterDeployment(message)

    def correction(self) -> CameraEvent:
        """Create the correcting event, dated today, which undoes the named event (D-612)."""
        kind = CameraEventKind.CORRECTION
        return CameraEvent.create(kind, self.today, self.camera, corrected=self.event)


def _name_of(
    table: type[CameraMakeRow] | type[CameraModelRow] | type[OwnerRow],
    identifier: CameraMakeId | CameraModelId | OwnerId | None,
) -> str | None:
    """Read the name of a make, a model or an owner, or None when the camera names none."""
    if identifier is None:
        return None
    name: str = table.get_by_id(str(identifier)).name
    return name


def _listed(table: type[CameraMakeRow] | type[CameraModelRow], name: str | None) -> str | None:
    """Give the recorded spelling of a name that the photos write, or the name as written.

    Example: photos that name «BUSHNELL» propose the recorded make «Bushnell» (D-623).
    """
    if name is None:
        return None
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    recorded = sorted(row.name for row in table.select(table.name))
    return next((listed for listed in recorded if listed.casefold() == name.casefold()), name)


def _holder_order(a_camera: Camera) -> tuple[bool, float, str]:
    """Order the holders of one identifier: a live camera first, then the latest deleted."""
    deleted = a_camera.deleted_at
    return (deleted is not None, 0.0 if deleted is None else -deleted.timestamp(), str(a_camera.id))


def _latest_deleted_camera(a_camera: Camera) -> tuple[float, str]:
    """Order deleted cameras from the latest deletion back, then by identifier."""
    deleted = a_camera.deleted_at
    return (0.0 if deleted is None else -deleted.timestamp(), a_camera.identifier)


def _by_identifier(a_camera: Camera) -> tuple[str, str]:
    """Order cameras by their identifier, such as CAM 205 before PF 1701."""
    return (a_camera.identifier, str(a_camera.id))


def _by_start(deployment: Deployment) -> tuple[dt.datetime, str, str]:
    """Order deployments by their start, the oldest first, and two that start together by code.

    Two deployments that start together list by code, which the coordinator reads, and not by
    their random identifiers, whose order she cannot predict.
    """
    return (deployment.period.start, deployment.code, str(deployment.id))


def _by_name(a_survey: Survey) -> str:
    """Order surveys by their name, the order in which the screens list them."""
    return a_survey.name


def _by_batch(hold: OpenBatchHold) -> str:
    """Order the open batches that hold a deployment's sequences by their code."""
    return str(hold.batch)


def _latest_deleted_deployment(deployment: Deployment) -> tuple[float, str]:
    """Order deleted deployments from the latest deletion back, since she restores a recent one."""
    if deployment.deleted_at is None:
        message = f"the deployment {deployment.code} is not deleted"
        raise ValueError(message)
    return (-deployment.deleted_at.timestamp(), deployment.code)


def _latest_offset(condition: peewee.Expression) -> dt.timedelta | None:
    """Give the offset from UTC of the deployment that starts last among those that match."""
    rows = DeploymentRow.select().where(condition)
    latest = max(
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        (entity_of(Deployment, row) for row in rows),
        key=lambda deployment: (deployment.period.start, str(deployment.id)),
        default=None,
    )
    return None if latest is None else latest.utc_offset


def _in_id_order(periods: set[PeriodWithoutWork]) -> list[PeriodWithoutWork]:
    """Order periods by identifier, so one act writes its removals in the same order."""
    return sorted(periods, key=lambda period: str(period.id))


def _retrieval_kind(result: RetrievalResult | None) -> CameraEventKind:
    """Give the retrieval event of a result; any result but working counts as failed (D-621)."""
    if result is RetrievalResult.RETRIEVED_WORKING:
        return CameraEventKind.RETRIEVED_AND_WORKING
    return CameraEventKind.RETRIEVED_AND_FAILED


def _failed_retrieval_period(
    period: Interval[dt.datetime], deployment: Deployment
) -> PeriodWithoutWork:
    """Create the period without work that a failed retrieval adds (D-666)."""
    # No visit found the camera off, so PeriodWithoutWork.create would read the period as typed
    # by hand; a correction of the result removes only periods of a failed retrieval (D-784).
    created = PeriodWithoutWork.create(period, deployment)
    return dataclasses.replace(created, origin=PeriodOrigin.FAILED_RETRIEVAL)


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field per value that the contract reads.
class _Change:
    """What update_deployment read before it creates the change's objects.

    Attributes:
        deployment: The deployment as it is now.
        camera: Its camera after the change.
        station: Its station after the change.
        period: Its period after the change.
        last_working: The last moment its camera is known to have worked (D-664).
        ending: Its ending event, if it has ended.
        failed: Its periods without work that a failed retrieval added.
        surveys: The surveys that the change gives; None keeps them.
    """

    deployment: Deployment
    camera: Camera
    station: Station
    period: Interval[dt.datetime]
    last_working: dt.datetime
    ending: CameraEvent | None
    failed: set[PeriodWithoutWork]
    surveys: set[Survey] | None


def _change_records(change: DeploymentChange, scene: _Change) -> list[Entity]:
    """Create the objects of a deployment's change, the event and the period before the deployment.

    The deployment names its new ending event, so the event's record comes first (the notes of
    the diagram of update_deployment).
    """
    current, given = scene.deployment, change.detection_geometry
    settings = change.camera_settings
    revised = current.revise(
        camera=None if scene.camera.id == current.camera else scene.camera,
        station=None if scene.station.id == current.station else scene.station,
        period=None if change.start is None and change.end is None else scene.period,
        utc_offset=change.utc_offset,
        surveys=scene.surveys,
        setup_by="; ".join(sorted(change.set_up_by or ())) or None,
        camera_delay=None if settings is None else settings.camera_delay,
        capture_setting=None if settings is None else settings.capture_setting,
        detection_distance=None if given is None else given.distance,
        camera_height=None if given is None else given.height,
        camera_tilt=None if given is None else given.tilt,
        camera_heading=None if given is None else given.heading,
        angle_of_view_degrees=None if given is None else given.angle_of_view_degrees,
        marked_area_square_metres=None if given is None else given.marked_area_square_metres,
        ending_event=None,
    )
    created: list[Entity] = []
    result = change.retrieval_result
    kind = _retrieval_kind(result)
    end = scene.period.end
    ends = (
        current.period.end is None
        and end is not None
        and result is not None
        and scene.ending is None
    )
    corrects = scene.ending is not None and result is not None and scene.ending.kind is not kind
    if ends and end is not None:
        event = CameraEvent.create(kind, local_date(end, revised.utc_offset), scene.camera)
        created.append(event)
        revised = revised.add_ending_event(event)
    if corrects and scene.ending is not None:
        # The event's record keeps its identifier, so the record files keep the first result
        # as history (D-784, D-626).
        corrected = scene.ending.change_kind(kind)
        created.append(corrected)
        revised = revised.add_ending_event(corrected)
    if (ends or corrects) and end is not None and kind is CameraEventKind.RETRIEVED_AND_FAILED:
        # A corrected start later than the last known work starts the idle period with it.
        idle = Interval(max(scene.last_working, scene.period.start), end)
        created.append(_failed_retrieval_period(idle, revised))
    if corrects and kind is CameraEventKind.RETRIEVED_AND_WORKING:
        created.extend(Removal("PeriodWithoutWork", idle.id) for idle in scene.failed)
    created.append(revised)
    return created


def _record_of(text: str | None) -> RecordId | None:
    """Read the record that a row keeps as text; None while that record has not arrived here."""
    return None if text is None else RecordId(uuid.UUID(text))


def _kind_of(entry: ContributorEntry) -> ContributorKind:
    """Give a contributor's kind: a member and an unmarked typed name count as a person (D-928)."""
    if entry.member is not None or entry.typed_kind is None:
        return ContributorKind.PERSON
    return entry.typed_kind


def _live_codes() -> set[str]:
    """Give the codes of the deployments that are not deleted, which a new code avoids (I-81)."""
    live = DeploymentRow.select(DeploymentRow.code).where(DeploymentRow.deleted_at.is_null())
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {row.code for row in live}


def _new_station(place: NewStation | None, organisation: OrganisationId) -> Station:
    """Create the station that a coordinator adds with a deployment or a visit."""
    if place is None:
        message = "a deployment names a listed station or a new one (UC-13 Create, step 1)"
        raise ValueError(message)
    return Station.create(
        place.code, organisation, location_name=place.location_name, position=place.coordinates
    )


def _ended(deployment: Deployment, visit: NewVisit, event: CameraEvent | None) -> Deployment:
    """Give the deployment as the visit leaves it: Ended at the visit, with its cause (D-649)."""
    cause = _END_CAUSE[visit.action]
    if cause is None and event is not None:
        cause = EndCause(event.kind.value)
    return dataclasses.replace(
        deployment,
        period=Interval(deployment.period.start, visit.moment),
        state=DeploymentState.ENDED,
        end_cause=cause,
        ending_event=None if event is None else event.id,
    )


def _by_id(contributor: Contributor) -> str:
    """Order contributors by identifier, so one act writes its removals in the same order."""
    return str(contributor.id)


def _days_of(period: Period | None) -> Interval[dt.date] | None:
    """Give a survey's period as the module keeps it, or None when the change gives none."""
    return None if period is None else Interval(period.start, period.end)


def _local_days(period: Interval[dt.datetime], offset: dt.timedelta) -> Interval[dt.date]:
    """Give the local days of a period at a place with the given offset from UTC."""
    end = None if period.end is None else local_date(period.end, offset)
    return Interval(local_date(period.start, offset), end)


def _stay_without_media(deployment: Deployment) -> tuple[Interval[dt.datetime], str] | None:
    """Give the stay of a deployment without media with the reason that the screen shows."""
    stay, reason = deployment.stay_without_media, deployment.no_media_reason
    return None if stay is None or reason is None else (stay, reason)


def _built_records(
    built: EntryDeployment,
    deployment: Deployment,
    camera: Camera,
    now: dt.datetime,
    coordinator: PersonId,
) -> list[Entity]:
    """Create the deployment as its retrieval leaves it, then its visits in their order.

    The act writes one record of the deployment. Two records of one object in one act share a
    millisecond, so their identifiers, which order them on arrival, could put the Active one last
    on another computer (D-1091).
    """
    created: list[Entity] = []
    for visit in built.visits:
        created += _entry_records(visit, deployment, camera, now, coordinator)
    if built.end is not None:
        # The build lets only the last visit retrieve the camera, so one event has a visit.
        (event,) = [e for e in created if isinstance(e, CameraEvent) and e.visit is not None]
        deployment = _retrieved(deployment, built.end, event)
    return [deployment, *created]


def _entry_records(
    visit: EntryVisit,
    deployment: Deployment,
    camera: Camera,
    now: dt.datetime,
    coordinator: PersonId,
) -> list[Entity]:
    """Create what one entry gives a deployment: its visit, the entry and what the visit found."""
    entry = visit.entry
    # A visit read from an entry is no visit typed by hand (D-665), which Visit.create assumes.
    new_visit = dataclasses.replace(
        Visit.create(
            visit.moment,
            entry.action,
            deployment,
            camera_on=entry.camera_on,
            clock_found_wrong=entry.clock_found_wrong,
            camera_time_before_correction=_placed(
                entry.camera_time_before_correction, visit.utc_offset
            ),
        ),
        added_by_hand=False,
    )
    registered = EpicollectEntry.create(
        entry.identifier,
        entry.created_at,
        entry.uploaded_at,
        now,
        entry.station_name,
        new_visit,
        coordinator,
    )
    # The GPS reading and the altitude are optional answers of the entry, which the record for
    # coordinators keeps (UC-13 V9.4, D-874).
    registered = dataclasses.replace(
        registered, gps_reading=entry.gps_reading, altitude_metres=entry.altitude_metres
    ).take_imported(_epicollect_answers(entry, visit.utc_offset), visit.utc_offset)
    found: list[Entity] = [new_visit, registered]
    # An entry that leaves «Encendida» empty shows no failure, so only a camera found off starts
    # a period without work and fails its retrieval (D-648, D-666).
    off = entry.camera_on is False
    if off and entry.action in _FINDS_OFF:
        period = Interval(visit.last_working, visit.moment)
        found.append(PeriodWithoutWork.create(period, deployment, found_at=new_visit))
    # A swap takes the camera out as a retrieval does (D-649).
    if entry.action in _RETRIEVES:
        day = local_date(visit.moment, deployment.utc_offset)
        found.append(
            CameraEvent.create(_entry_retrieval_kind(off=off), day, camera, visit=new_visit)
        )
    return found


def _retrieved(deployment: Deployment, end: dt.datetime, event: CameraEvent) -> Deployment:
    """Give the deployment as its retrieval leaves it: Ended, with the event's result (D-649)."""
    return dataclasses.replace(
        deployment,
        period=Interval(deployment.period.start, end),
        state=DeploymentState.ENDED,
        end_cause=EndCause(event.kind.value),
        ending_event=event.id,
    )


def _placed(typed: dt.datetime | None, utc_offset: dt.timedelta) -> dt.datetime | None:
    """Place a time that the team typed on the place's clock at the deployment's offset."""
    # The form keeps the place's clock time without an offset, as rule 2 of D-652 reads it.
    return None if typed is None else typed.replace(tzinfo=dt.timezone(utc_offset))


def _corrected[T](
    corrections: tuple[GroupingCorrection, ...],
    kind: GroupingKind,
    label: str,
    find: Callable[[str], T | None],
) -> T | uuid.UUID | None:
    """Give what her correction of a typed label names, else what the register finds by it.

    A correction that names a camera or a station wins, and one that confirms the label as new
    gives None, so the import creates it (UC-13 V9.3, D-647). The identifier is given for the
    caller to read, since a camera she restores in the same act is not in the file yet.
    """
    for correction in corrections:
        typed, wanted = correction.typed_label, label
        # She may correct any spelling of a camera, and every spelling reads as one (D-620).
        if kind is GroupingKind.CAMERA:
            typed, wanted = read_camera_label(typed), read_camera_label(wanted)
        if correction.kind is not kind or typed != wanted:
            continue
        named = correction.camera if kind is GroupingKind.CAMERA else correction.station
        if named is not None:
            return named
        if correction.confirmed_as_new:
            return None
    return find(label)


def _live_deployments(cameras: set[CameraId]) -> dict[CameraId, list[Deployment]]:
    """Give the deployments that are not deleted of each of these cameras in the register."""
    rows = DeploymentRow.select().where(
        DeploymentRow.camera.in_([str(camera) for camera in cameras])
        & DeploymentRow.deleted_at.is_null()
    )
    found: dict[CameraId, list[Deployment]] = {}
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for row in rows:
        deployment = entity_of(Deployment, row)
        found.setdefault(deployment.camera, []).append(deployment)
    return found


def _open_deployments(cameras: set[CameraId]) -> dict[CameraId, Deployment]:
    """Give the Active deployment that each of these cameras has in the register, if any."""
    rows = DeploymentRow.select().where(
        DeploymentRow.camera.in_([str(camera) for camera in cameras])
        & (DeploymentRow.state == DeploymentState.ACTIVE.value)
        & DeploymentRow.deleted_at.is_null()
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {CameraId(uuid.UUID(row.camera)): entity_of(Deployment, row) for row in rows}


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Walk:
    """Every deployment that an import's entries describe, with what the walk read to build them.

    Attributes:
        entries: The entries that Epicollect gave for the import.
        cameras: The register's camera of each label of the entries that names one.
        shown: The deployments of ``import_doubts.walk_import``, in its order.
        held: The Epicollect identifiers of the entries that the register holds already.
        stations: The listed stations that placed each entry.
        recorded: The Active deployment of each camera that the walk could continue.
        proposed: The new station of each entry that joins no listed one, by its identifier.
    """

    entries: list[Entry]
    cameras: Mapping[str, CameraId]
    shown: list[ShownDeployment]
    held: frozenset[str]
    stations: tuple[Station, ...]
    recorded: tuple[RecordedRun, ...]
    proposed: Mapping[str, ProposedStation]

    def offered(self) -> list[ShownDeployment]:
        """Give the deployments that the preview offers: all but those the register holds whole.

        A deployment that mixes held and new entries stays, so confirm_import names it as
        already registered (UC-13 V6.1, E11, D-654).
        """
        return [s for s in self.shown if not held_only(s, self.held)]


@dataclasses.dataclass(frozen=True)
class _NewStation:
    """A station that the import adds: a proposed one, or one for a name or a point of hers.

    Attributes:
        label: The typed name, which becomes the station's code (Q9 of confirm_import).
        own: The deployment whose own point the station takes: an accepted move that types its
            cut deployment's place again (UC-13 E14.1); None for a station that deployments
            share.
        proposed: The proposed station that it records, which every deployment that stands
            there joins (D-620); None for a name that she confirms as new, or for ``own``.
    """

    label: str
    own: DeploymentId | None = None
    proposed: ProposedStation | None = None


type _StationKey = StationId | _NewStation
"""The station of a confirmed deployment: a listed one, or one that the import adds."""


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Cut:
    """The deployment that a move cuts, as the station rules of ``_station_key`` read it.

    Attributes:
        station: Its station, which a move within 30 m or a refused fix keeps (UC-13 E14.1).
        place: Its place in the walk, which tells whether the move types its name again.
    """

    station: _StationKey
    place: Place


def _holders(entries: Collection[EpicollectEntry]) -> dict[str, DeploymentId]:
    """Give the deployment that holds each registered entry whose visit stands, by its identifier.

    Deleting a visit removes its row and keeps its entry, so the import never offers the entry
    again (UC-13 V16.5, D-647). An export file made before Epicollect lost that entry still holds
    it (UC-13 V6), and such an entry has no deployment to give.
    """
    rows = VisitRow.select(VisitRow.id, VisitRow.deployment).where(
        VisitRow.id.in_([str(entry.visit) for entry in entries])
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    held_in = {row.id: DeploymentId(uuid.UUID(row.deployment)) for row in rows}
    return {
        entry.identifier: held_in[str(entry.visit)]
        for entry in entries
        if str(entry.visit) in held_in
    }


def _held_cuts(
    shown: list[ShownDeployment],
    held: Collection[str],
    holders: Mapping[str, DeploymentId],
    recorded: Collection[DeploymentId],
) -> list[ShownDeployment]:
    """Make a move that cuts a run of registered entries name the recorded deployment instead.

    A period read again holds the entries of the camera's recorded Active deployment, and the
    walk builds them again as a run of their own (UC-13 V9.1). The move that cuts that run ends
    the recorded deployment at the visit (D-649), so the act must find that deployment's
    identifier in place of the run's (row FRC-5).

    Args:
        shown: The deployments of the walk, in its order.
        held: The Epicollect identifiers of the entries that the register holds.
        holders: The deployment that holds each registered entry whose visit stands.
        recorded: The Active deployments that the register holds for the import's cameras.

    Returns:
        The same deployments, each move naming the recorded deployment that it cuts.
    """
    held_as = {
        one.planned.id: holder
        for one in shown
        if one.planned.built.visits
        and held_only(one, held)
        and (holder := holders.get(one.planned.built.visits[0].entry.identifier)) in recorded
    }
    return [
        dataclasses.replace(one, cuts=held_as[one.cuts])
        if one.cuts is not None and one.cuts in held_as
        else one
        for one in shown
    ]


def _with_swapped_in(
    shown: Sequence[ShownDeployment], places: Mapping[DeploymentId, StationJoin]
) -> dict[DeploymentId, StationJoin]:
    """Add the station of each deployment that a swap starts: that of the one the swap ends.

    Such a deployment stands where the camera taken out stood (D-613). It proposes no grouping
    of its own, so the preview flags no name of it.
    """
    joined = dict(places)
    # A chain of swaps places each deployment after the one that it follows.
    for one in sorted(shown, key=_build_order):
        if one.follows is not None:
            station = joined[one.follows.deployment].station
            joined[one.planned.id] = StationJoin(station=station)
    return joined


def _confirmed_of(walk: _Walk, confirmation: ImportConfirmation) -> list[ShownDeployment]:
    """Give the deployments of the walk that she confirmed, in the walk's order."""
    return [s for s in walk.shown if s.planned.id in confirmation.confirmed_deployments]


def _camera_id_of(label: str, cameras: Mapping[str, Camera | None]) -> CameraId:
    """Give the identifier of a label's camera, or the one that a new camera takes."""
    camera = cameras[label]
    return planned_camera_id(label) if camera is None else camera.id


def _refuse_unshown(
    confirmed: Collection[DeploymentId], shown: Mapping[DeploymentId, BuiltDeployment]
) -> None:
    """Refuse a confirmation that names a deployment the preview does not show (P2, UC-13 V9.3).

    Raises:
        ValueError: A confirmed deployment is none of the preview's.
    """
    if unknown := sorted(str(d) for d in set(confirmed) - shown.keys()):
        message = (
            f"the deployments {', '.join(unknown)} are none of the preview's, so PACHA records "
            "nothing: preview the import again and confirm what it shows"
        )
        raise ValueError(message)


def _build_order(shown: ShownDeployment) -> tuple[dt.datetime, int]:
    """Order deployments so that each comes after the one that a move or a swap ends.

    A move or a swap ends a deployment that did not start later, so the order of the starts
    puts the ended one first. Two swaps typed with one time start their deployments together,
    and there the order in which the walk closed them keeps the chain.
    """
    return shown.planned.built.start, shown.turn


def _station_keys(
    walk: _Walk, views: Mapping[DeploymentId, BuiltDeployment], confirmation: ImportConfirmation
) -> dict[DeploymentId, _StationKey]:
    """Give the station of every deployment of the walk, as her corrections and fixes place it.

    Each deployment stands where the walk places it (UC-13 V9.2), unless her correction of its
    typed name names another station. Her resolution decides a deployment whose far point
    carries a doubt. A move within 30 m keeps the station of the deployment it cuts, and so does
    a move whose fix she refuses (UC-13 E14.1). A deployment that a swap starts takes the
    station of the one the swap ends (D-613).

    Args:
        walk: The deployments of the import.
        views: The preview of each offered deployment, with its doubts.
        confirmation: Her corrections and resolutions.

    Returns:
        The station of each deployment, by its identifier.
    """
    accepted = {r.doubt for r in confirmation.doubt_resolutions if r.accepted_fix}
    new = {station.id: station for station in walk.proposed.values()}
    keys: dict[DeploymentId, _StationKey] = {r.deployment: r.station for r in walk.recorded}
    places: dict[DeploymentId, Place] = {r.deployment: r.station for r in walk.recorded}
    # The deployment that a move or a swap ends must have its station before the one it starts,
    # whatever the order of the cameras' labels.
    for shown in sorted(walk.shown, key=_build_order):
        if shown.follows is not None:
            keys[shown.planned.id] = keys[shown.follows.deployment]
            places[shown.planned.id] = places[shown.follows.deployment]
            continue
        view = views.get(shown.planned.id)
        fixed = {d.kind: d.doubt in accepted for d in view.doubts} if view else {}
        corrected = _station_correction(
            confirmation.grouping_corrections, shown.planned.station_label
        )
        cut = None
        if shown.cuts is not None and shown.cuts in keys:
            cut = _Cut(station=keys[shown.cuts], place=places[shown.cuts])
        named = None
        if first := shown.planned.built.visits[:1]:
            far = _entry_station(first[0].entry, walk.stations, walk.proposed).far_from
            named = None if far is None else _key_of(far.id, new)
        keys[shown.planned.id] = _station_key(
            shown, fixed, corrected, cut, placed=_key_of(shown.place, new), named=named
        )
        places[shown.planned.id] = shown.place
    return keys


def _key_of(place: Place, new: Mapping[StationId, ProposedStation]) -> _StationKey:
    """Give the key of a place: the listed station, or the proposed one that the act adds."""
    proposed = new.get(place)
    return place if proposed is None else _NewStation(proposed.code, proposed=proposed)


def _station_key(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One input per rule.
    shown: ShownDeployment,
    fixed: Mapping[DoubtKind, bool],
    corrected: _StationKey | None,
    cut: _Cut | None,
    *,
    placed: _StationKey,
    named: _StationKey | None,
) -> _StationKey:
    """Give one deployment's station, by the rules of ``_station_keys``.

    The rules read its doubts, whether she accepted each fix, her correction of its name, and
    the deployment that its move cuts. ``placed`` is the station where the walk stands it, and
    ``named`` the station of its typed name from which its first entry lies too far (D-620).
    """
    own = _NewStation(shown.planned.station_label, own=shown.planned.id)
    kept = placed if cut is None else cut.station
    if shown.recorded is not None:
        return shown.recorded.station
    if DoubtKind.MOVE_TO_NEW_STATION in fixed:
        if not fixed[DoubtKind.MOVE_TO_NEW_STATION]:
            return kept
        # A move that types its cut deployment's place again lies beyond that station's reach,
        # so only it stands at the new point. Any other move joins the grouping that the preview
        # shows for its place, which other deployments may share (Q8, Q9, row FRC-2).
        retyped = cut is not None and cut.place == shown.place
        return corrected or (own if retyped else placed)
    if shown.cuts is not None:
        return kept
    if DoubtKind.NEW_STATION_FAR_FROM_NAME in fixed:
        # Accepted, the deployment stands at the one new station that lies far from the name;
        # refused, at the station of that name (UC-13 V9.2).
        return placed if fixed[DoubtKind.NEW_STATION_FAR_FROM_NAME] or named is None else named
    # Confirming as new, under its own name, a station that the import proposes already
    # changes nothing. Another name is her correction of a wrong grouping (UC-13 V9.3).
    new_again = (
        isinstance(corrected, _NewStation)
        and isinstance(placed, _NewStation)
        and name_key(corrected.label) == name_key(placed.label)
    )
    return placed if new_again or corrected is None else corrected


def _station_correction(
    corrections: tuple[GroupingCorrection, ...], label: str
) -> _StationKey | None:
    """Give the station that her correction of a typed station name names, if she made one."""
    for correction in corrections:
        if correction.kind is not GroupingKind.STATION or correction.typed_label != label:
            continue
        if correction.station is not None:
            return correction.station
        if correction.confirmed_as_new:
            return _NewStation(label)
    return None


@dataclasses.dataclass(frozen=True, kw_only=True)
class _ImportFound:
    """What the register holds for an import's confirmed deployments, read before the act.

    Attributes:
        cameras: The known camera of each label, a corrected or restored one included.
        listed: The listed stations, a corrected one included.
        purposes: The known purpose of each name on the form's list.
        open_deployments: The Active deployment of each known camera.
        recorded: The live deployments of each known camera, which no new one may overlap (I-06).
        taken: The codes of the live deployments, which a new code avoids (I-81).
        corrected: The deleted cameras that she confirmed to restore (D-789), then the spellings
            of the labels that she grouped to a camera (D-647).
    """

    cameras: Mapping[str, Camera]
    listed: Mapping[StationId, Station]
    purposes: Mapping[str, Purpose]
    open_deployments: Mapping[CameraId, "_OpenDeployment"]
    recorded: Mapping[CameraId, list[Deployment]]
    taken: frozenset[str]
    corrected: list[Camera | CameraSpelling]


@dataclasses.dataclass(frozen=True, kw_only=True)
class _OpenDeployment:
    """An Active deployment of a camera that an import places, read before the act.

    Attributes:
        deployment: The deployment.
        last_confirmed: The time of its last medium with a confirmed time, which ends it when
            she accepts PACHA's fix; None while Media holds none (D-664).
    """

    deployment: Deployment
    last_confirmed: dt.datetime | None


@dataclasses.dataclass(kw_only=True)
class _ImportLists:
    """What one import knows while it creates its objects: the register's, then its own.

    Attributes:
        cameras: The camera of each label, a camera that the act creates included.
        stations: The stations that the act creates.
        station_codes: The codes of the listed stations and of those that the act creates.
        purposes: The purpose of each name, a purpose that the act creates included.
        open_deployments: The Active deployment of each camera that no deployment of the act
            has met yet.
        taken: The codes of the live deployments and of those that the act creates (I-81).
        made: The visit that each entry became, with its deployment, by the entry's identifier.
    """

    cameras: dict[str, Camera]
    stations: dict[_NewStation, Station]
    station_codes: set[str]
    purposes: dict[str, Purpose]
    open_deployments: dict[CameraId, _OpenDeployment]
    taken: set[str]
    made: dict[str, tuple[Deployment, Visit]] = dataclasses.field(default_factory=dict)

    @classmethod
    def of(cls, found: _ImportFound) -> "_ImportLists":
        """Start from copies of what the register holds, which the act leaves as read.

        Args:
            found: What the register holds for the import.

        Returns:
            The lists before the act creates anything.
        """
        return cls(
            cameras=dict(found.cameras),
            stations={},
            station_codes={station.code for station in found.listed.values()},
            purposes=dict(found.purposes),
            open_deployments=dict(found.open_deployments),
            taken=set(found.taken),
        )


@dataclasses.dataclass(frozen=True, kw_only=True)
class _ImportAct:
    """Creates the objects of one confirmed import, in an order that keeps every link earlier.

    Attributes:
        organisation: The organisation of the folder.
        now: The trusted clock's time of the act (D-371).
        coordinator: Who imports the entries.
        confirmation: What she confirmed.
        found: What the register holds already.
        stations: The station of each deployment of the walk (``_station_keys``).
    """

    organisation: OrganisationId
    now: dt.datetime
    coordinator: PersonId
    confirmation: ImportConfirmation
    found: _ImportFound
    stations: Mapping[DeploymentId, _StationKey]

    def entities(self, confirmed: list[ShownDeployment]) -> list[Entity]:
        """Create the objects of the confirmed deployments.

        Args:
            confirmed: The deployments of the walk that she confirmed, in the walk's order.

        Returns:
            The objects, each after the objects that it links to.

        Raises:
            ValueError: A missing retrieval has no resolution, which P3 forbids, its resolution
                leaves a deployment open beside its camera's next one, or two deployments of one
                camera would overlap in time (I-06).
        """
        created: list[Entity] = list(self.found.corrected)
        lists = _ImportLists.of(self.found)
        # The deployment that a swap ends comes before the one it starts, which links to it.
        for shown in sorted(confirmed, key=_build_order):
            created += self._new_named(shown.planned, lists)
            camera = lists.cameras[shown.planned.built.camera_label]
            running = lists.open_deployments.pop(camera.id, None)
            if shown.recorded is not None:
                created += self._continued(shown, running, camera, lists)
                continue
            ended, running = self._meet_running(shown, running)
            if running is not None:
                lists.open_deployments[camera.id] = running
            created += ended
            created += self._deployment(shown, lists, followed=running is not None)
        _refuse_overlaps(self.found.recorded, created)
        return created

    def _meet_running(
        self, shown: ShownDeployment, running: _OpenDeployment | None
    ) -> tuple[list[Entity], _OpenDeployment | None]:
        """End the camera's running deployment where this one shows its end, as the preview does.

        A relocation that starts this deployment ends the running one at the visit (D-649). A
        placement after the running deployment's start shows its missing retrieval. A placement
        before it leaves it running for the camera's later placements, and the older deployment
        then misses its own retrieval if it stays open (UC-13 E14.1).

        Returns:
            What the meeting ends, and the running deployment that stays for the camera's later
            deployments.
        """
        if running is None or shown.planned.built.start <= running.deployment.period.start:
            return [], running
        deployment = running.deployment
        if shown.cuts == deployment.id:
            return [_relocated(deployment, shown.planned.built.start)], None
        if not shown.opens_afresh:
            # The preview shows no doubt of the running deployment here, so the act ends nothing,
            # and I-06 refuses an overlap that the deployment would leave (_refuse_overlaps).
            return [], None
        doubt = doubt_id(DoubtKind.MISSING_RETRIEVAL, deployment.id)
        return [_ended_on(deployment, self._end_of(doubt, running.last_confirmed))], None

    def _continued(
        self,
        shown: ShownDeployment,
        running: _OpenDeployment | None,
        camera: Camera,
        lists: _ImportLists,
    ) -> list[Entity]:
        """Record the visits that continue the camera's recorded deployment (row QFR4-4).

        The visits join it. A retrieval among them, or her resolution of its missing retrieval,
        ends it as either ends a new deployment (Q33 to Q42, Q64).

        Raises:
            ValueError: Her grouping gives the visits' label another camera, whose running
                deployment is not the one that the preview continued.
        """
        recorded = shown.recorded
        if running is None or recorded is None or running.deployment.id != recorded.deployment:
            message = (
                f"the visits of {shown.planned.id} continue a deployment of another camera than "
                "the one her grouping names: preview the import again with that grouping"
            )
            raise ValueError(message)
        planned, deployment = shown.planned, running.deployment
        records = self._all_visit_records(planned, deployment, camera, lists)
        carried = deployment.with_carcasses([r for r in records if isinstance(r, Carcass)])
        ended = self._ending(planned, carried, records, running.last_confirmed)
        changed = ended or (None if carried == deployment else carried)
        return records if changed is None else [changed, *records]

    def _new_named(self, planned: PlannedDeployment, lists: _ImportLists) -> list[Entity]:
        """Create the camera and the purposes that a deployment names and PACHA lacks.

        A new camera's first event is its registration, dated by the trusted clock (UC-12 V9).
        """
        created: list[Entity] = []
        label = planned.built.camera_label
        if label not in lists.cameras:
            lists.cameras[label] = Camera.create(label, self.organisation)
            registration = CameraEvent.create(
                CameraEventKind.REGISTERED, self.now.date(), lists.cameras[label]
            )
            created += [lists.cameras[label], registration]
        names = {name for v in planned.built.visits for name in v.entry.purposes}
        for name in sorted(names - lists.purposes.keys()):
            lists.purposes[name] = Purpose.create(name, self.organisation)
            created.append(lists.purposes[name])
        return created

    def _station(self, shown: ShownDeployment, lists: _ImportLists) -> tuple[Station, list[Entity]]:
        """Give the deployment's station, and the new station when the import adds it.

        A new station takes the typed name as its code (Q9), numbered «-2», «-3» when a station
        holds that code already, as a far point of a listed station's name does (row FRC-2).
        """
        key = self.stations[shown.planned.id]
        if not isinstance(key, _NewStation):
            return self.found.listed[key], []
        if (known := lists.stations.get(key)) is not None:
            return known, []
        # A proposed station takes the name, point and altitude of its first entry (D-620). Any
        # other one takes those of the deployment's first visit.
        if (seed := key.proposed) is None:
            first = shown.planned.built.visits[0].entry
            name, point = first.station_name, first.gps_reading
            altitude = first.altitude_metres
        else:
            name, point, altitude = seed.code, seed.position, seed.altitude_metres
        code = unique_code(key.label, lists.station_codes)
        station = Station.create(
            code,
            self.organisation,
            location_name=name,
            position=point,
            altitude_metres=altitude,
        )
        lists.stations[key] = station
        lists.station_codes.add(code)
        return station, [station]

    def _all_visit_records(
        self,
        planned: PlannedDeployment,
        deployment: Deployment,
        camera: Camera,
        lists: _ImportLists,
    ) -> list[Entity]:
        """Create the records of a deployment's visits, noting the visit of each entry."""
        records: list[Entity] = []
        for visit in planned.built.visits:
            found = self._visit_records(visit, deployment, camera, lists.purposes)
            new_visit = next(r for r in found if isinstance(r, Visit))
            lists.made[visit.entry.identifier] = (deployment, new_visit)
            records += found
        return records

    def _visit_records(
        self,
        visit: EntryVisit,
        deployment: Deployment,
        camera: Camera,
        purposes: Mapping[str, Purpose],
    ) -> list[Entity]:
        """Create one visit with its purposes, its entry and what the visit found."""
        found = _entry_records(visit, deployment, camera, self.now, self.coordinator)
        new_visit = next(e for e in found if isinstance(e, Visit))
        found.remove(new_visit)
        linked = frozenset(purposes[name].id for name in visit.entry.purposes)
        new_visit = dataclasses.replace(new_visit, purposes=linked)
        return [new_visit, *found, *_answer_records(visit.entry, new_visit)]

    def _end_of(self, doubt: ImportDoubtId, last_confirmed: dt.datetime | None) -> dt.datetime:
        """Give the end of a deployment whose retrieval is missing, as she resolved its doubt.

        Her date wins. Without one, the fix she accepts ends the deployment at its last medium
        with a confirmed time (UC-13 E14.1, D-664).

        Raises:
            ValueError: The doubt has no resolution, which P3 forbids, or the resolution gives
                no end, which would leave two live deployments of one camera (I-06).
        """
        for resolution in self.confirmation.doubt_resolutions:
            if resolution.doubt != doubt:
                continue
            if resolution.end_date is not None:
                return resolution.end_date
            if resolution.accepted_fix and last_confirmed is not None:
                return last_confirmed
            message = (
                f"the doubt {doubt} gives no end to a deployment that its camera's next one "
                "follows: give an end date while no medium of its cards has a confirmed time"
            )
            raise ValueError(message)
        message = f"the doubt {doubt} has no resolution, and PACHA fixes no visit silently"
        raise ValueError(message)

    def _ending(
        self,
        planned: PlannedDeployment,
        deployment: Deployment,
        records: list[Entity],
        last_confirmed: dt.datetime | None,
    ) -> Deployment | None:
        """Give the deployment as its own visits or her resolution end it; None leaves it as is.

        A retrieval ends it with its event (Q37 to Q42). A relocation that starts the camera's
        next deployment ends it at that visit with the cause Relocated (D-649). Without either,
        a missing retrieval ends it on the date she gave or at its last confirmed medium (Q64).
        """
        built = planned.built
        if built.end is not None:
            events = [e for e in records if isinstance(e, CameraEvent) and e.visit is not None]
            # The walk lets only the last visit retrieve or swap the camera, so one event at
            # most has a visit; a deployment that ends without one ends at the next
            # deployment's move.
            if not events:
                return _relocated(deployment, built.end)
            (event,) = events
            ended = _retrieved(deployment, built.end, event)
            if built.visits[-1].entry.action is VisitAction.SWAP:
                return dataclasses.replace(ended, end_cause=_END_CAUSE[VisitAction.SWAP])
            return ended
        if planned.missing_retrieval:
            doubt = doubt_id(DoubtKind.MISSING_RETRIEVAL, planned.id)
            return _ended_on(deployment, self._end_of(doubt, last_confirmed))
        return None

    def _started(
        self, start: dt.datetime, camera: Camera, station: Station, lists: _ImportLists
    ) -> Deployment:
        """Give a new deployment of the import, with a code that no live deployment holds (I-81).

        It takes the time zone and the surveys of her request (Q14, Q17).
        """
        request = self.confirmation.request
        day = local_date(start, request.utc_offset)
        code = deployment_code(station.code, camera.identifier, day, lists.taken)
        lists.taken.add(code)
        return dataclasses.replace(
            Deployment.create(code, Interval(start, None), request.utc_offset, camera, station),
            surveys=request.surveys,
        )

    def _deployment(
        self, shown: ShownDeployment, lists: _ImportLists, *, followed: bool
    ) -> list[Entity]:
        """Create one confirmed deployment with its visits and what each visit found.

        A deployment is followed when its camera's running deployment in the register starts
        after it. A followed deployment without its retrieval then has a missing-retrieval doubt,
        which only her end date resolves (UC-13 E14.1). A deployment that a relocation starts
        names that visit as its starting visit, as add_visit_by_hand records a move (D-649).
        """
        planned = shown.planned
        built = planned.built
        camera = lists.cameras[built.camera_label]
        station, created = self._station(shown, lists)
        deployment = self._started(built.start, camera, station, lists)
        if shown.follows is not None:
            deployment = self._swapped_in(shown.follows, deployment, lists)
        records = self._all_visit_records(planned, deployment, camera, lists)
        if built.visits and built.visits[0].entry.action is VisitAction.RELOCATION:
            moving = next(record for record in records if isinstance(record, Visit))
            deployment = dataclasses.replace(deployment, starting_visit=moving.id)
        deployment = deployment.with_carcasses([r for r in records if isinstance(r, Carcass)])
        ended = self._ending(planned, deployment, records, None)
        if ended is None and followed:
            # A deployment that this import plans holds no media yet, so only her date ends it.
            doubt = doubt_id(DoubtKind.MISSING_RETRIEVAL, planned.id)
            ended = _ended_on(deployment, self._end_of(doubt, None))
        return [*created, ended or deployment, *records]

    def _swapped_in(
        self, follows: SwappedIn, deployment: Deployment, lists: _ImportLists
    ) -> Deployment:
        """Link a deployment that a swap starts to the one it ends and to the swap visit.

        It follows the old one in the station's group, takes its offset, and starts at the
        swap visit (D-613, D-649). Its surveys stay those of her request, as for every
        deployment of an import (D-785).
        """
        ended, swap = lists.made[follows.entry]
        return dataclasses.replace(
            deployment, utc_offset=ended.utc_offset, previous=ended.id, starting_visit=swap.id
        )


def _refuse_overlaps(recorded: Mapping[CameraId, list[Deployment]], created: list[Entity]) -> None:
    """Refuse an import that would leave two deployments of one camera overlapping in time.

    I-06 forbids it for every deployment that is not deleted. A season typed before the camera's
    running deployment may still reach into it, as when the team retrieves the camera at another
    station after the running placement (UC-13 E14.1).

    Args:
        recorded: The live deployments that the register holds for each camera of the import.
        created: The objects of the act, among them each new or ended deployment.

    Raises:
        ValueError: Two deployments of one camera overlap.
    """
    if (overlapping := next(_overlapping_pairs(recorded, created), None)) is not None:
        first, second = overlapping
        message = (
            f"the deployments {first.code} and {second.code} of one camera would overlap "
            "in time: end the earlier one before the later one starts, or group the "
            "typed label to another camera"
        )
        raise ValueError(message)


def _refuse_new_overlaps(pairs: Sequence[tuple[Deployment, Deployment]]) -> None:
    """Refuse new dates that would leave one camera in two deployments at once (I-06).

    A deployment may stay open beside one that started after it, because its missing-retrieval
    doubt asks her for its end date (D-652). Dates that reverse the order of two starts cannot
    be right, so such a pair is refused even when the one now ahead stays open.

    Args:
        pairs: Each rebuilt deployment as the register holds it and as the act leaves it.

    Raises:
        InvalidInputError: Two deployments of one camera would overlap.
    """
    # Only new dates can put a camera in two places, and I-06 skips the deleted deployments.
    redated: list[Entity] = [
        after
        for current, after in pairs
        if after.period != current.period and after.deleted_at is None
    ]
    recorded = _live_deployments({after.camera for _, after in pairs})
    starts_now = {d.id: d.period.start for theirs in recorded.values() for d in theirs}
    for first, second in _overlapping_pairs(recorded, redated):
        if first.period.end is None and starts_now[first.id] <= starts_now[second.id]:
            continue
        message = (
            f"the new dates would leave the deployments {first.code} and {second.code} of one "
            "camera overlapping: end the earlier one before the later one starts, or change "
            "the start of the later one"
        )
        raise InvalidInputError(_CHANGES_INPUT, message)


def _overlapping_pairs(
    recorded: Mapping[CameraId, list[Deployment]], created: list[Entity]
) -> Iterator[tuple[Deployment, Deployment]]:
    """Give each pair of one camera's deployments that an act would leave overlapping (I-06).

    The deployment that starts first comes first in its pair.
    """
    made = {e.id: e for e in created if isinstance(e, Deployment)}
    latest = {d.id: d for deployments in recorded.values() for d in deployments} | made
    by_camera: dict[CameraId, list[Deployment]] = {}
    for deployment in latest.values():
        by_camera.setdefault(deployment.camera, []).append(deployment)
    for deployments in by_camera.values():
        for first, second in itertools.combinations(sorted(deployments, key=_by_start), 2):
            # Two recorded deployments are the register's own state, which this act leaves as it
            # found it; only a pair that the act writes can break I-06 here.
            touched = first.id in made or second.id in made
            if touched and overlaps(first.period, second.period):
                yield first, second


def _relocated(deployment: Deployment, end: dt.datetime) -> Deployment:
    """Give a deployment that a relocation ends at the visit, as add_visit_by_hand ends it (D-649).

    A relocation gives the camera no event, so the deployment keeps no ending event.
    """
    return dataclasses.replace(
        deployment,
        period=Interval(deployment.period.start, end),
        state=DeploymentState.ENDED,
        end_cause=EndCause.RELOCATED,
        ending_event=None,
    )


def _ended_on(deployment: Deployment, end: dt.datetime) -> Deployment:
    """Give a deployment ended on a date she gave, without a retrieval visit (D-652)."""
    # No visit retrieved the camera, so no event gives the end a cause; the cause stays empty.
    return dataclasses.replace(
        deployment,
        period=Interval(deployment.period.start, end),
        state=DeploymentState.ENDED,
        end_cause=None,
        ending_event=None,
    )


def _ended_at(
    deployment: Deployment, period: Interval[dt.datetime], ending: Visit, event: CameraEvent | None
) -> Deployment:
    """Give a rebuilt deployment ended by its last visit that takes the camera out (D-649).

    A visit that the team retyped as a retrieval has no event, because confirm_visit_changes
    records no camera event. Its cause then follows the import's rule: a camera found off was
    retrieved failed (D-666). The record's handler derives Ingested and Archived again from the
    retrieval's card (D-679, D-913).
    """
    cause = _END_CAUSE[ending.action]
    if cause is None:
        kind = (
            event.kind
            if event is not None
            else _entry_retrieval_kind(off=ending.camera_on is False)
        )
        cause = EndCause(kind.value)
    return dataclasses.replace(
        deployment,
        period=period,
        state=DeploymentState.ENDED,
        end_cause=cause,
        ending_event=None if event is None else event.id,
    )


def _entry_retrieval_kind(*, off: bool) -> CameraEventKind:
    """Give a typed retrieval's event kind: failed when the camera was off (D-666)."""
    return CameraEventKind.RETRIEVED_AND_FAILED if off else CameraEventKind.RETRIEVED_AND_WORKING


def _answer_records(entry: Entry, visit: Visit) -> list[Entity]:
    """Create what an entry's other answers give its visit: carcass, kept answers, photos."""
    records: list[Entity] = []
    if entry.carcass is not None:
        carcass = entry.carcass
        records.append(
            Carcass.create(
                supplied=carcass.supplied,
                visit=visit,
                animal=carcass.animal,
                weight=carcass.weight,
                state=carcass.state,
            )
        )
    records += [KeptAnswer.create(a.question, visit, a.text) for a in entry.kept_answers]
    # The card's import finds each named photo among its files and reads both clocks from it,
    # so the entry gives only the photo's existence and its source (D-1036, D-1086).
    records += [
        ControlPhoto.create(ControlPhotoSource.VISIT_ENTRY, visit) for _ in entry.control_photos
    ]
    return records


def _built_view(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One input per part of the view.
    shown: ShownDeployment,
    utc_offset: dt.timedelta,
    *,
    camera: Camera | None,
    running: Deployment | None,
    station_doubt: ImportDoubt | None,
    brought: Mapping[str, CameraId],
) -> BuiltDeployment:
    """Show one planned deployment with its visits and doubts (UC-13 V9.2, E14.1, D-652)."""
    planned = shown.planned
    label = planned.built.camera_label
    camera_id = planned_camera_id(label) if camera is None else camera.id
    doubts: list[ImportDoubt] = []
    if (own := planned.doubt()) is not None:
        doubts.append(_missing_retrieval(own, planned.id))
    if running is not None:
        doubts.append(
            _missing_retrieval(doubt_id(DoubtKind.MISSING_RETRIEVAL, running.id), running.id)
        )
    if not label.strip():
        doubts.append(
            ImportDoubt(
                doubt=doubt_id(DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL, planned.id),
                kind=DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL,
                reason="La entrada no dice qué cámara se colocó.",
                proposed_fix="Elegir la cámara de este evento de muestreo.",
                built_deployment=planned.id,
                visit=None,
            )
        )
    if station_doubt is not None and station_doubt.built_deployment == planned.id:
        doubts.append(station_doubt)
    doubts += [_entry_doubt(doubt, planned.id) for doubt in shown.doubts]
    return BuiltDeployment(
        built_deployment=planned.id,
        camera_label=label,
        station_label=planned.station_label,
        start=planned.built.start,
        end=planned.built.end,
        visits=tuple(
            _entry_view(visit, camera_id, utc_offset, brought.get(visit.entry.identifier))
            for visit in planned.built.visits
        ),
        doubts=tuple(doubts),
    )


def _unrecoverable_times(deployment: DeploymentId, stretch: Period) -> ImportDoubt:
    """Give the doubt of one stretch, with its days, its nights and the proposed fix."""
    nights = (stretch.end - stretch.start).days
    counted = "1 noche" if nights == 1 else f"{nights} noches"
    left_out = "esa noche" if nights == 1 else f"esas {nights} noches"
    return ImportDoubt(
        doubt=stretch_doubt_id(deployment, stretch),
        kind=DoubtKind.UNRECOVERABLE_TIMES,
        reason=(
            f"No se pudieron reconstruir las horas entre el {_day_label(stretch.start)} "
            f"y el {_day_label(stretch.end)}: {counted}."
        ),
        proposed_fix=(f"Dejar {left_out} fuera del esfuerzo, con la marca «hora no recuperable»."),
        built_deployment=deployment,
        visit=None,
    )


def _day_label(day: dt.date) -> str:
    """Word a day as the screens do, such as «9 oct 2025» (D-1117)."""
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def _missing_retrieval(doubt: ImportDoubtId, deployment: DeploymentId) -> ImportDoubt:
    """Give the doubt of a deployment that its camera's next placement leaves without an end.

    PACHA proposes to end it at the last photo with a confirmed time of its last card, and
    never applies the fix itself (UC-13 E14.1, D-652).
    """
    return ImportDoubt(
        doubt=doubt,
        kind=DoubtKind.MISSING_RETRIEVAL,
        reason="La cámara se coloca de nuevo sin un retiro que termine este evento de muestreo.",
        proposed_fix=(
            "Terminar el evento de muestreo en la última foto con hora confirmada de su última "
            "tarjeta."
        ),
        built_deployment=deployment,
        visit=None,
    )


def _entry_doubt(doubt: EntryDoubt, deployment: DeploymentId) -> ImportDoubt:
    """Give a doubt of the walk with the reason and the fix that UC-13 E14.1 gives its case."""
    reason, fix = _ENTRY_DOUBT_TEXTS[doubt.kind]
    return ImportDoubt(
        doubt=entry_doubt_id(doubt.kind, deployment, doubt.entry),
        kind=doubt.kind,
        reason=reason,
        proposed_fix=fix,
        built_deployment=deployment,
        visit=None if doubt.entry is None else planned_visit_id(doubt.entry),
    )


_MONTHS: Final = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)

# The reason and the proposed fix of each case that the walk finds, as UC-13 E14.1 words the
# fix; a new case is one line here (C13 of D-1066). PACHA never applies a fix itself (D-652).
_ENTRY_DOUBT_TEXTS: Final[Mapping[DoubtKind, tuple[str, str]]] = MappingProxyType(
    {
        DoubtKind.PLACEMENT_NOT_IN_REGISTER: (
            "El registro no tiene la colocación que abre este evento de muestreo.",
            "Empezarlo en la primera foto de su primera tarjeta, o en la fecha que se indique.",
        ),
        DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (
            "La cámara no tiene un evento de muestreo en el lugar de esta visita.",
            (
                "Unir la visita al evento de muestreo abierto de la cámara, con su estación, "
                "o pasarla a otra cámara."
            ),
        ),
        DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (
            "La misma cámara tiene visitas en dos lugares después de su última colocación.",
            (
                "Separarla en dos cámaras con nombre propio, o dejar una sola cámara y dar "
                "el retiro que falta."
            ),
        ),
        DoubtKind.MOVE_TO_NEW_STATION: (
            (
                "La reubicación lleva la cámara a más de "
                f"{STATION_JOIN_DEFAULTS.any_name_metres:g} m de su estación, o no tiene "
                "lectura GPS."
            ),
            (
                "Terminar el evento de muestreo en la reubicación y empezar otro en una "
                "estación nueva."
            ),
        ),
        DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (
            "El intercambio no dice qué cámara se trajo.",
            (
                "Terminar el evento de muestreo en el intercambio; el de la cámara que llega "
                "espera a que se nombre esa cámara."
            ),
        ),
    }
)


def _entry_view(
    visit: EntryVisit, camera: CameraId, utc_offset: dt.timedelta, brought: CameraId | None
) -> VisitView:
    """Show a visit that an entry would create, under the identifier the entry gives it."""
    entry = visit.entry
    return VisitView(
        visit=planned_visit_id(entry.identifier),
        action=entry.action,
        moment=visit.moment,
        camera=camera,
        camera_on=entry.camera_on,
        clock_found_wrong=entry.clock_found_wrong,
        camera_time_before_correction=_placed(entry.camera_time_before_correction, utc_offset),
        cards_out=frozenset(),
        cards_in=frozenset(),
        camera_brought=brought,
        added_by_hand=False,
        no_longer_in_epicollect=False,
        answers=tuple(
            EntryAnswer(question=answer.question, answer=answer.text, kept_as_written=True)
            for answer in entry.kept_answers
        ),
        changed_by=None,
        changed_at=None,
    )


def _visit_view(
    visit: Visit, camera: CameraId, *, no_longer_in_epicollect: bool = False
) -> VisitView:
    """Show a registered visit; its entry is taken to be still in Epicollect unless said so."""
    return VisitView(
        visit=visit.id,
        action=visit.action,
        moment=visit.moment,
        camera=camera,
        camera_on=visit.camera_on,
        clock_found_wrong=visit.clock_found_wrong,
        camera_time_before_correction=visit.camera_time_before_correction,
        cards_out=frozenset({str(visit.card_taken_out)} if visit.card_taken_out else ()),
        cards_in=frozenset({str(visit.card_put_in)} if visit.card_put_in else ()),
        camera_brought=None,
        added_by_hand=visit.added_by_hand,
        no_longer_in_epicollect=no_longer_in_epicollect,
        answers=(),
        changed_by=None,
        changed_at=None,
    )


def _with_last_change(view: VisitView, *, coordinator: bool) -> VisitView:
    """Add when a visit's last change was confirmed, and for a coordinator who confirmed it.

    The visit's row keeps both from the record of that change, empty for a visit never changed
    (UC-13 V14.5). Who confirmed it goes to a coordinator only, as the field team does (D-354).
    """
    row = VisitRow.get(VisitRow.id == str(view.visit))
    changed_by = from_column(PersonId | None, row.changed_by) if coordinator else None
    return view.model_copy(
        update={
            "changed_by": changed_by,
            "changed_at": from_column(dt.datetime | None, row.changed_at),
        }
    )


def _camera_groupings(
    cameras: Mapping[str, Camera | None], entries: Sequence[Entry], deleted: set[Camera]
) -> tuple[CameraGrouping, ...]:
    """Group the spellings of an import by the camera each names; a new label stands alone."""
    # The preview counts the typed spellings, so a label carries every way its entries wrote it.
    typed: dict[str, set[str]] = {}
    for entry in entries:
        typed.setdefault(entry.camera_label, set()).add(entry.camera_typed or entry.camera_label)
    spelt: dict[CameraId, set[str]] = {}
    read: dict[CameraId, set[str]] = {}
    groups: list[CameraGrouping] = []
    for label, camera in sorted(cameras.items()):
        spellings = typed.get(label, {label})
        if camera is None:
            # A deleted «CAM CT 22» is the camera of «CAM 22», so the window must find it by
            # this identifier to offer its restore (D-789).
            restorable = {
                one.identifier for one in deleted if read_camera_label(one.identifier) == label
            }
            groups.append(
                CameraGrouping(
                    camera=None,
                    proposed_new=True,
                    spellings=frozenset(spellings),
                    labels=frozenset({label, *restorable}),
                )
            )
            continue
        spelt.setdefault(camera.id, set()).update(spellings)
        read.setdefault(camera.id, set()).add(label)
        # A camera registered as «CAMCT22» is the listed camera of «CAM 22», so the window must
        # offer no new camera beside it (D-620).
        if read_camera_label(camera.identifier) == label:
            read[camera.id].add(camera.identifier)
    groups += [
        CameraGrouping(
            camera=camera,
            proposed_new=False,
            spellings=frozenset(texts),
            labels=frozenset(read[camera]),
        )
        for camera, texts in spelt.items()
    ]
    return tuple(sorted(groups, key=lambda g: (g.proposed_new, sorted(g.spellings))))


def _entry_station(
    entry: Entry, listed: Sequence[Station], proposed: Mapping[str, ProposedStation]
) -> StationJoin:
    """Give the listed station that an entry joins, or whether its new station needs a doubt."""
    found = place_at_station(entry.station_name, entry.gps_reading, listed, STATION_JOIN_DEFAULTS)
    new = proposed.get(entry.identifier)
    # The import proposes a station only for an entry that joins no listed one.
    if new is None:
        return found
    # Each entry of the far station's name that joins the proposed station meets its doubt.
    # An entry of another name joins without one, since only a matching name far from its
    # station is doubtful (UC-13 V9.2).
    far = new.far_from
    if far is not None and name_key(far.code) != name_key(entry.station_name):
        far = None
    return StationJoin(station=None, far_from=far or found.far_from)


def _station_groupings(
    shown: Sequence[ShownDeployment],
    places: Mapping[DeploymentId, StationJoin],
    listed: Sequence[Station],
    proposed: Mapping[str, ProposedStation],
) -> tuple[StationGrouping, ...]:
    """Group the typed station names by where their entries stand (UC-13 V9.2, D-620).

    Every entry counts, because V9 counts each typed name among the spellings of the stations.
    Her correction of a name changes every deployment typed with it at its first visit, since
    the import reads that visit's name alone. Each grouping therefore names apart the names
    typed where a new deployment starts without a far-station doubt, which the window may
    correct. The names
    that join one listed station form one grouping, and so do the names that join one proposed
    new station. A placement far from the station of its name proposes a station apart, with a
    doubt, because another placement of that name may still join the station. In V9's figures an
    entry 60 m away joins and one 400 m away does not. A later visit adds no grouping of a
    listed station where no deployment starts, since she confirms none there.
    """
    groups: dict[tuple[str, str], StationGrouping] = {}
    # The placements come first, so a later visit can tell which groupings they made.
    visits = sorted(
        (
            (number, one, v.entry)
            for one in shown
            for number, v in enumerate(one.planned.built.visits)
        ),
        key=lambda item: item[0] > 0,
    )
    for number, one, entry in visits:
        place = places[one.planned.id] if number == 0 else _entry_station(entry, listed, proposed)
        doubt = _far_station_doubt(one.planned, place) if number == 0 else None
        new = proposed.get(entry.identifier)
        if place.station is not None:
            key = ("listed", str(place.station))
        else:
            key = ("new", entry.station_name if new is None else str(new.id))
        found = groups.get(key)
        if found is None and number > 0 and place.station is not None:
            continue
        # A recorded deployment keeps its station, and the doubt's answer places a doubtful one,
        # so neither name is hers to correct here (UC-13 V9.2).
        starts = number == 0 and one.recorded is None and doubt is None
        groups[key] = StationGrouping(
            station=place.station,
            proposed_new=place.station is None,
            spellings=frozenset({entry.station_name, *(found.spellings if found else ())}),
            labels=frozenset(
                {*({entry.station_name} if starts else ()), *(found.labels if found else ())}
            ),
            doubt=doubt or (found.doubt if found else None),
        )
    return tuple(
        sorted(
            groups.values(),
            key=lambda g: (g.proposed_new, sorted(g.spellings), str(g.doubt and g.doubt.doubt)),
        )
    )


def _far_station_doubt(planned: PlannedDeployment, place: StationJoin) -> ImportDoubt | None:
    """Give the doubt of a placement whose reading lies beyond the reach of its typed station."""
    if place.far_from is None:
        return None
    label = place.far_from.code
    return ImportDoubt(
        doubt=doubt_id(DoubtKind.NEW_STATION_FAR_FROM_NAME, planned.id),
        kind=DoubtKind.NEW_STATION_FAR_FROM_NAME,
        reason=f"La lectura GPS está lejos de la estación {label}.",
        proposed_fix=f"Crear una estación nueva en lugar de unirla a {label}.",
        built_deployment=planned.id,
        visit=None,
    )


def _epicollect_answers(entry: Entry, utc_offset: dt.timedelta) -> VisitAnswers:
    """Give the compared answers of an entry as Epicollect holds it now (D-650, D-656)."""
    return VisitAnswers(
        moment=visit_moment(entry, utc_offset),
        action=entry.action,
        camera_on=entry.camera_on,
        clock_found_wrong=entry.clock_found_wrong,
        camera_time_before_correction=_placed(entry.camera_time_before_correction, utc_offset),
        camera=entry.camera_label,
    )


def _corrected_answers(correction: VisitCorrection) -> tuple[tuple[VisitAnswerKind, object], ...]:
    """Pair each answer of a correction with the value she gave, None for one she left."""
    return (
        (VisitAnswerKind.DATE_AND_TIME, correction.moment),
        (VisitAnswerKind.ACTION, correction.action),
        (VisitAnswerKind.CAMERA_ON, correction.camera_on),
        (VisitAnswerKind.CLOCK_FOUND_WRONG, correction.clock_found_wrong),
        (
            VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION,
            correction.camera_time_before_correction,
        ),
        (VisitAnswerKind.CAMERA, correction.camera),
    )


def _moved_in(visit: Visit, deployment: Deployment) -> bool:
    """Tell whether the visit is the relocation that started the deployment (row FRC-1).

    Such a visit takes no camera out of it. A starting visit retyped as a retrieval or a swap
    does end it (D-649).
    """
    return visit.id == deployment.starting_visit and visit.action is VisitAction.RELOCATION


def _holds(period: Interval[dt.datetime], moment: dt.datetime) -> bool:
    """Tell whether a deployment's period holds a moment, its ends included."""
    return period.start <= moment and (period.end is None or moment <= period.end)


def _visit_without_deployment(
    visit: VisitId, camera: CameraId, target: Deployment | None
) -> ImportDoubt:
    """Give the doubt of a visit whose camera has no deployment at its station then (UC-13 E14.1).

    The reason and the fix are the import's, so one case reads alike on both screens.
    """
    reason, fix = _ENTRY_DOUBT_TEXTS[DoubtKind.VISIT_WITHOUT_DEPLOYMENT]
    return ImportDoubt(
        doubt=visit_doubt_id(DoubtKind.VISIT_WITHOUT_DEPLOYMENT, visit, camera),
        kind=DoubtKind.VISIT_WITHOUT_DEPLOYMENT,
        reason=reason,
        proposed_fix=fix,
        built_deployment=None if target is None else target.id,
        visit=visit,
    )


def _refuse_unaccepted_moves(changes: "_VisitChangeAct", visit_changes: VisitChanges) -> None:
    """Refuse a move without a deployment unless she accepted the doubt's fix (D-652).

    A resolution that names a camera asks for another move, which a correction of the visit's
    camera makes, so it accepts nothing here.

    Raises:
        InvalidInputError: She did not accept the fix, or the camera has no open deployment to
            join.
    """
    resolutions = {r.doubt: r for r in visit_changes.doubt_resolutions}
    for doubt in itertools.chain.from_iterable(changes.doubts.values()):
        resolution = resolutions.get(doubt.doubt)
        if resolution is None or not resolution.accepted_fix or resolution.camera is not None:
            message = f"the visit {doubt.visit} moves only with the fix of its doubt accepted"
            raise InvalidInputError(_CHANGES_INPUT, message)
        if doubt.built_deployment is None:
            message = (
                f"the new camera of the visit {doubt.visit} has no open deployment to join that "
                "began before the visit"
            )
            raise InvalidInputError(_CHANGES_INPUT, message)


# The field that names the input of a refused set of visit changes.
_CHANGES_INPUT: Final = "visit_changes"

# The two optional questions on the clock that PACHA proposes for the form, so that a visit
# can measure the camera's clock without its arrival photo (D-1036).
_CLOCK_QUESTIONS: Final = (
    VisitAnswerKind.CLOCK_FOUND_WRONG,
    VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION,
)


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per kind of thing an act changes.
class _VisitChangeAct:
    """The visits, removals and other objects that one confirmation of visit changes gives.

    Attributes:
        visits: The visits she changed, by identifier, as the act leaves them.
        deleted: The visits she deleted.
        removals: The records of removal of the deleted visits (D-228).
        others: The kept answers and entries that the act changes.
        touched: The deployments that the act rebuilds: those whose visits it changes, and those
            that a visit with a new time started.
        imported: The entry of each visit that a choice names, with Epicollect's present answers.
        cameras: The camera that each visit takes, which moves it once every other answer is set.
        doubts: The doubts of the moves, by the deployment that each visit leaves.
        reworded: The visits whose kept answers take a new text.
        starts: The new start of each deployment whose starting visit takes a new time.
    """

    visits: dict[VisitId, Visit] = dataclasses.field(default_factory=dict)
    deleted: set[VisitId] = dataclasses.field(default_factory=set)
    removals: list[Entity] = dataclasses.field(default_factory=list)
    others: list[Entity] = dataclasses.field(default_factory=list)
    touched: set[DeploymentId] = dataclasses.field(default_factory=set)
    imported: dict[VisitId, EpicollectEntry] = dataclasses.field(default_factory=dict)
    cameras: dict[VisitId, Camera] = dataclasses.field(default_factory=dict)
    doubts: dict[DeploymentId, list[ImportDoubt]] = dataclasses.field(default_factory=dict)
    reworded: set[VisitId] = dataclasses.field(default_factory=set)
    starts: dict[DeploymentId, dt.datetime] = dataclasses.field(default_factory=dict)

    def visits_of(self, deployment: DeploymentId, stored: Sequence[Visit]) -> list[Visit]:
        """Give a deployment's visits as the act leaves them: those it holds, and those moved in."""
        current = {visit.id: visit for visit in stored} | self.visits
        return [
            visit
            for visit in current.values()
            if visit.deployment == deployment and visit.id not in self.deleted
        ]

    def visit(self, visit: VisitId, find: Callable[[VisitId], Visit]) -> Visit:
        """Give a visit as the act has changed it so far, or as the register holds it."""
        return self.visits.get(visit) or find(visit)


# How the form's answer of each meaning changes a visit (Q1 to Q5 of confirm_visit_changes). A
# meaning that a visit keeps as an attribute is one line here (C13 of D-1066).
_VISIT_ANSWERS: Final[Mapping[VisitAnswerKind, Callable[[Visit, Entry, dt.timedelta], Visit]]] = (
    MappingProxyType(
        {
            VisitAnswerKind.DATE_AND_TIME: lambda visit, entry, offset: dataclasses.replace(
                visit, moment=visit_moment(entry, offset)
            ),
            VisitAnswerKind.ACTION: lambda visit, entry, _offset: dataclasses.replace(
                visit, action=entry.action
            ),
            VisitAnswerKind.CAMERA_ON: lambda visit, entry, _offset: dataclasses.replace(
                visit, camera_on=entry.camera_on
            ),
            VisitAnswerKind.CLOCK_FOUND_WRONG: lambda visit, entry, _offset: dataclasses.replace(
                visit, clock_found_wrong=entry.clock_found_wrong
            ),
            VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION: lambda visit, entry, offset: (
                dataclasses.replace(
                    visit,
                    camera_time_before_correction=_placed(
                        entry.camera_time_before_correction, offset
                    ),
                )
            ),
        }
    )
)
