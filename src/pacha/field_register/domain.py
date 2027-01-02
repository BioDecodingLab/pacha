"""The domain classes of the Field register: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import dataclasses
import datetime as dt
import enum
import json
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final, NewType, Self

from pacha.field_register.rules import (
    checked_distance,
    generalise,
    nights_in,
    origin_of,
    possible_events,
)
from pacha.field_register.visit_answers import VisitAnswers
from pacha.shared_kernel.dtos import (
    CameraProfile,
    CameraStatus,
    CameraSummary,
    CardVisit,
    DeletedCameraOffer,
    DeletedDeploymentOffer,
    DeletedEntrySuggestion,
    DeletedSurveyItem,
    DeploymentDetail,
    DeploymentEffort,
    DeploymentIssue,
    DeploymentRebuild,
    DeploymentRestoreConflict,
    DeploymentStatus,
    DeploymentSummary,
    ExistingRegistration,
    MakeModelMismatch,
    OperationRow,
    Period,
    PeriodCheck,
    Position,
    ProposedPreviousDeployment,
    ReopenOffer,
    RestoreOutcome,
    RestoreUndoPreview,
    ResultChangePreview,
    SurveyChanges,
    SurveyDeletionWarning,
    SurveyDetail,
    SurveyListItem,
    SurveyPeriod,
    SurveyRestoreUndoPreview,
    UndoPreview,
    UndoRefusal,
    VisitChanges,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    ContributorKind,
    ControlPhotoSource,
    DeploymentState,
    EndCause,
    EpicollectConnectionState,
    FeatureType,
    FileState,
    PeriodOrigin,
    Role,
    SamplingDesign,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    CameraEventId,
    CameraId,
    CardId,
    DeploymentId,
    EpicollectEntryId,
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
from pacha.shared_kernel.values import (
    CameraNames,
    Extent,
    Fingerprint,
    Interval,
    height_band_of_altitude,
)
from pacha.shared_kernel.views import RemovalRecord

# Identifiers of the classes that only the Field register knows. Each kind of identifier has a
# type of its own, so one cannot stand for another (C7 of D-1066).
CameraMakeId = NewType("CameraMakeId", uuid.UUID)
CameraModelId = NewType("CameraModelId", uuid.UUID)
CameraSpellingId = NewType("CameraSpellingId", uuid.UUID)
ContributorId = NewType("ContributorId", uuid.UUID)
HabitatId = NewType("HabitatId", uuid.UUID)
KeptAnswerId = NewType("KeptAnswerId", uuid.UUID)
LocalityId = NewType("LocalityId", uuid.UUID)
PeriodWithoutWorkId = NewType("PeriodWithoutWorkId", uuid.UUID)
EpicollectConnectionId = NewType("EpicollectConnectionId", uuid.UUID)
MappedQuestionId = NewType("MappedQuestionId", uuid.UUID)
CarcassId = NewType("CarcassId", uuid.UUID)
ControlPhotoId = NewType("ControlPhotoId", uuid.UUID)

NO_COLUMN: Final = "no_column"
"""The metadata key of an attribute that the row of its object keeps in no column."""

_RETRIEVAL_CAUSES: Final = frozenset(
    {EndCause.RETRIEVED_AND_WORKING, EndCause.RETRIEVED_AND_FAILED}
)
"""The end causes that a retrieval's result gives, which a changed result may replace (D-649)."""


@dataclass(frozen=True, kw_only=True)
class CarcassAnswer:
    """The carcass that an entry records, as the form's carcass questions answer it (D-655).

    Example: a supplied carcass of a goat, 12.5 kg, fresh.

    Attributes:
        supplied: Whether the team supplied the carcass as bait; false when the team found it.
        animal: The animal, as typed; None when the entry leaves it empty.
        weight: The weight in kilograms; None when the entry leaves it empty.
        state: The state of the carcass, as typed; None when the entry leaves it empty.
    """

    supplied: bool
    animal: str | None = None
    weight: float | None = None
    state: str | None = None


@dataclass(frozen=True, kw_only=True)
class WrittenAnswer:
    """An answer that no mapped question reads, which PACHA keeps as written (D-650).

    Example: «Lluvia fuerte toda la semana» under the question «14_Observaciones».

    Attributes:
        question: The question as the form words it.
        text: The answer as the team typed it.
    """

    question: str
    text: str


_LETTERS: Final = r"[^\W\d_]"
# «CT», for «camera trap», is a word the team adds to the owner's letters; it names no owner of its
# own after three letters or more, as in «CAMCT22» (D-620).
_OWNER_AND_NUMBER: Final = (
    re.compile(rf"({_LETTERS}{{3,}}?)\s*CT\s*(\d+)", re.IGNORECASE),
    re.compile(rf"({_LETTERS}+)\s*(\d+)", re.IGNORECASE),
)


def read_camera_label(typed: str) -> str:
    """Read a camera label as the team typed it by its owner and number (D-620).

    The team writes one camera in several ways, so the register reads each of them into one
    label. A text that names no owner and number stays as typed, and the coordinator groups it
    (UC-13 V9.3).

    Args:
        typed: The label that the team typed.

    Returns:
        The owner's letters in capitals, a space and the number.

    Example:
        «CAM CT 22», «CAMCT22», «CAM22» and «cam ct22» all read as «CAM 22».
    """
    text = typed.strip()
    for pattern in _OWNER_AND_NUMBER:
        if found := pattern.fullmatch(text):
            return f"{found[1].upper()} {found[2]}"
    return text


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One attribute per answer that the register reads.
class Entry:
    """One entry of the Epicollect register, as the Epicollect port reads it (D-363).

    The adapter reads the camera by its owner and number into one label (D-620) and keeps the
    typed text beside it, which the preview shows among the camera's spellings. The adapter
    keeps the date and time that the team typed as the place's clock showed them, without an
    offset, since the deployment's offset places them in time (rule 2 of D-652).

    Example: the retrieval of CAM 205 at ST07, typed as 2 June 2026 at 10:15 and created on the
    phone at 15:20 UTC that day.

    Attributes:
        identifier: Epicollect's own identifier of the entry.
        created_at: When the phone created the entry.
        uploaded_at: When the entry reached Epicollect.
        station_name: The station's name as the team typed it.
        camera_label: The camera, read by its owner and number.
        camera_typed: The camera as the team typed it, where that differs from its label.
        action: What the team did at the camera.
        typed_moment: The date and time the team typed, on the place's clock; None when the team
            typed none.
        camera_on: Whether the team found the camera on, the answer «Encendida»; None when the
            entry does not say.
        gps_reading: The phone's GPS reading, which only coordinators read (D-874).
        altitude_metres: The station's altitude, which only coordinators read (D-874).
        clock_found_wrong: Whether the team found the camera's clock wrong; None when the form
            has no such question or the team left it empty (D-1036).
        camera_time_before_correction: The time the camera showed before the team corrected
            it, on the place's clock like typed_moment; None when not answered (D-1036).
        purposes: The purposes the team marked, by their names on the form's list (D-655).
        carcass: The carcass the team found or supplied; None when the entry records none.
        kept_answers: The answers that no mapped question reads, kept as written (D-650).
        control_photos: The names of the control photos that the entry holds (D-1036, D-1086).
        team_names: The names of the field team, which only coordinators read (D-874).
        camera_brought: The camera that a swap brings, read by its owner and number like
            camera_label; None for any other action and when the entry names none (D-650).
    """

    identifier: str
    created_at: dt.datetime
    uploaded_at: dt.datetime
    station_name: str
    camera_label: str
    action: VisitAction
    typed_moment: dt.datetime | None
    camera_on: bool | None
    gps_reading: Position | None
    altitude_metres: float | None
    clock_found_wrong: bool | None = None
    camera_time_before_correction: dt.datetime | None = None
    purposes: tuple[str, ...] = ()
    carcass: CarcassAnswer | None = None
    kept_answers: tuple[WrittenAnswer, ...] = ()
    control_photos: tuple[str, ...] = ()
    team_names: tuple[str, ...] = ()
    camera_brought: str | None = None
    camera_typed: str | None = None

    @property
    def id(self) -> EpicollectEntryId:
        """The entry's identifier, Epicollect's own, which also names it once it is registered."""
        return EpicollectEntryId(self.identifier)


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One field per value that the undo restores.
class StandingRestore:
    """What the undo of a standing restore puts back on its deployment, and what it removes.

    A restore keeps this value in the deployment's own record, so the coordinator may undo it on
    any computer until something recorded since depends on it (D-674, D-711). Example: a
    deployment deleted on 6 October and restored with an end on 6 October, retrieved and working,
    keeps its deletion time, its open end and the identifier of the retrieval event it gained.

    Attributes:
        deleted_at: The time of the deletion that the restore reversed.
        period_end: The end the deployment had before the restore's fixes.
        code: The readable code it had before the restore's fixes.
        state: The state it had while deleted.
        end_cause: The cause of its end before the fixes.
        ending_event: Its ending event before the fixes.
        restore_event: The retrieval event that the restore created for the end it gave.
        restore_period: The period without work that the restore added with a failed retrieval.
    """

    deleted_at: dt.datetime
    period_end: dt.datetime | None
    code: str
    state: DeploymentState
    end_cause: EndCause | None
    ending_event: CameraEventId | None
    restore_event: CameraEventId | None
    restore_period: PeriodWithoutWorkId | None

    def to_text(self) -> str:
        """Give the value as the JSON text that the column standing_restore keeps."""
        values = dataclasses.asdict(self)
        return json.dumps({name: _plain(value) for name, value in values.items()}, sort_keys=True)

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Read the value back from the column's JSON text.

        Args:
            text: The text that to_text gave.

        Returns:
            The value.
        """
        plain = json.loads(text)
        return cls(
            deleted_at=dt.datetime.fromisoformat(plain["deleted_at"]),
            period_end=_moment(plain["period_end"]),
            code=str(plain["code"]),
            state=DeploymentState(plain["state"]),
            end_cause=None if plain["end_cause"] is None else EndCause(plain["end_cause"]),
            ending_event=_event(plain["ending_event"]),
            restore_event=_event(plain["restore_event"]),
            restore_period=(
                None
                if plain["restore_period"] is None
                else PeriodWithoutWorkId(uuid.UUID(plain["restore_period"]))
            ),
        )


def _plain(value: object) -> str | None:
    """Give one value of StandingRestore as JSON text: an ISO time, an enumeration or a text."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return str(value.value)
    return str(value)


def _moment(text: str | None) -> dt.datetime | None:
    return None if text is None else dt.datetime.fromisoformat(text)


def _event(text: str | None) -> CameraEventId | None:
    return None if text is None else CameraEventId(uuid.UUID(text))


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method and attribute.
class Deployment:
    """One camera at one station for one continuous period, from its placement to its retrieval.

    Example: CAM 205 at ST07.
    """

    id: DeploymentId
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
    camera: CameraId
    starting_visit: VisitId | None
    ending_event: CameraEventId | None
    station: StationId
    previous: DeploymentId | None
    surveys: frozenset[SurveyId]
    # The shared record that last wrote the deployment's row, which the next act on it names as
    # the record it supersedes. The row keeps it from the record's envelope (D-580, the planner's
    # ruling of 18 November 2026 under D-1114); None while no shared record has written the row.
    record: RecordId | None
    # The two columns that tools/module_tables/additions/field_register.py adds, which no class
    # diagram gives: a restore stands until its undo, and any computer may make the undo (D-674,
    # D-711).
    standing_restore: str | None = None
    restore_basis: str | None = None
    # The surveys that the deployment held when the act read it from the link table. Its record
    # carries only the links that the act adds and removes against them, so a survey's change
    # from another computer keeps its own links (D-609); a new deployment read none.
    surveys_read: frozenset[SurveyId] = dataclasses.field(
        default=frozenset(), compare=False, metadata={NO_COLUMN: True}
    )

    @property
    def stay_without_media(self) -> Interval[dt.datetime] | None:
        """The whole stay of an ended deployment that produced no media, or None.

        The coordinator records the reason when the card was lost or cannot be read, so the
        camera worked those nights without data and the effort leaves them out (UC-13 V5,
        UC-14 E18, D-668).
        """
        if self.no_media_reason is None or self.period.end is None:
            return None
        return self.period

    def end_with(self, ending_event: "CameraEvent", period: Interval[dt.datetime]) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_camera_event 8. The event's kind names the cause, such as
        stolen (Deployment.endCause, D-910).
        """
        return dataclasses.replace(
            self,
            period=period,
            state=DeploymentState.ENDED,
            end_cause=EndCause(ending_event.kind.value),
            ending_event=ending_event.id,
        )

    def reopen(self, period: Interval[dt.datetime]) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: undo_last_camera_event 11 and delete_deployment 7.
        """
        return dataclasses.replace(
            self,
            period=period,
            state=DeploymentState.ACTIVE,
            end_cause=None,
            ending_event=None,
        )

    def mark_deleted(self, deleted_at: dt.datetime | None) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: undo_last_camera_event 12 and delete_deployment 6.
        """
        return dataclasses.replace(self, deleted_at=deleted_at)

    def last_known_working(self) -> dt.datetime:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: change_retrieval_result 6, update_deployment 13, restore_deployment 4
        and add_visit_by_hand 4.
        """
        raise NotImplementedError

    def replace_ending_event(self, ending_event: "CameraEvent") -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: change_retrieval_result 11. The deployment keeps its period and its
        state (D-626, D-784). A cause that a retrieval's result gave follows the corrected
        result; a cause that the visit's action gave, such as swapped, stays (D-649).
        """
        # A swap or a relocation ends the deployment whatever the retrieval found, so only a
        # retrieval's own cause names the result that the coordinator corrects (D-649, UC-12 V8).
        cause = self.end_cause
        if cause in _RETRIEVAL_CAUSES:
            cause = EndCause(ending_event.kind.value)
        return dataclasses.replace(self, end_cause=cause, ending_event=ending_event.id)

    def with_carcasses(self, carcasses: Sequence["Carcass"]) -> Self:
        """Give the deployment with the feature and the bait that its visits' carcasses show.

        Args:
            carcasses: The carcasses that the visits found or the team supplied.

        Returns:
            The deployment itself when there are none.
        """
        # A carcass makes the place a carcass feature, and one that the team supplied was bait
        # (D-655). A found carcass keeps the bait that another visit recorded.
        if not carcasses:
            return self
        bait = self.bait_use or any(c.supplied for c in carcasses)
        return dataclasses.replace(self, feature_type=FeatureType.CARCASS, bait_use=bait)

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # The class diagram fixes this method's parameters.
        cls,
        code: str,
        period: Interval[dt.datetime],
        utc_offset: dt.timedelta,
        camera: "Camera",
        station: "Station",
        *,
        surveys: "set[Survey] | None" = None,
        setup_by: str | None = None,
        camera_delay: dt.timedelta | None = None,
        capture_setting: str | None = None,
        detection_distance: float | None = None,
        camera_height: float | None = None,
        camera_tilt: float | None = None,
        camera_heading: float | None = None,
        angle_of_view_degrees: float | None = None,
        marked_area_square_metres: float | None = None,
        previous: "Deployment | None" = None,
        starting_visit: "Visit | None" = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_deployment 12, add_visit_by_hand 15, add_visit_by_hand 16,
        confirm_import 14 and register_deployment_from_entries 11.
        """
        # A new deployment has no end, so it is Active (D-665). Its effort, bait and time issues
        # follow from visits, cards and media that do not exist yet, so they start at zero and
        # false, and the tasks that record those facts change them (D-235).
        return cls(
            id=DeploymentId(uuid.uuid4()),
            code=code,
            period=period,
            utc_offset=utc_offset,
            camera_delay=camera_delay,
            capture_setting=capture_setting,
            camera_height=camera_height,
            camera_tilt=camera_tilt,
            camera_heading=camera_heading,
            detection_distance=detection_distance,
            angle_of_view_degrees=angle_of_view_degrees,
            marked_area_square_metres=marked_area_square_metres,
            setup_by=setup_by,
            no_media_reason=None,
            state=DeploymentState.ACTIVE if period.end is None else DeploymentState.ENDED,
            end_cause=None,
            trap_nights=0,
            covered_trap_nights=0,
            feature_type=None,
            bait_use=False,
            timestamp_issues=False,
            deleted_at=None,
            camera=camera.id,
            starting_visit=None if starting_visit is None else starting_visit.id,
            ending_event=None,
            station=station.id,
            previous=None if previous is None else previous.id,
            surveys=frozenset(survey.id for survey in surveys or ()),
            record=None,
        )

    def current_record(self) -> RecordId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_deployment 3. None means that only the deployment's record for
        coordinators has reached this computer.
        """
        return self.record

    def revise(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # The class diagram fixes this method's parameters.
        self,
        *,
        camera: "Camera | None" = None,
        station: "Station | None" = None,
        period: Interval[dt.datetime] | None,
        utc_offset: dt.timedelta | None = None,
        surveys: "set[Survey] | None" = None,
        setup_by: str | None = None,
        camera_delay: dt.timedelta | None = None,
        capture_setting: str | None = None,
        detection_distance: float | None = None,
        camera_height: float | None = None,
        camera_tilt: float | None = None,
        camera_heading: float | None = None,
        angle_of_view_degrees: float | None = None,
        marked_area_square_metres: float | None = None,
        ending_event: "CameraEvent | None",
    ) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_deployment 20 and add_visit_by_hand 14.
        """

        # An argument left out keeps the value, since the sources do not say whether an empty
        # field clears it (the not_set rows of update_deployment).
        def kept[V](value: V | None, current: V) -> V:
            return current if value is None else value

        revised = dataclasses.replace(
            self,
            camera=self.camera if camera is None else camera.id,
            station=self.station if station is None else station.id,
            period=kept(period, self.period),
            utc_offset=kept(utc_offset, self.utc_offset),
            surveys=self.surveys if surveys is None else frozenset(s.id for s in surveys),
            setup_by=kept(setup_by, self.setup_by),
            camera_delay=kept(camera_delay, self.camera_delay),
            capture_setting=kept(capture_setting, self.capture_setting),
            detection_distance=kept(detection_distance, self.detection_distance),
            camera_height=kept(camera_height, self.camera_height),
            camera_tilt=kept(camera_tilt, self.camera_tilt),
            camera_heading=kept(camera_heading, self.camera_heading),
            angle_of_view_degrees=kept(angle_of_view_degrees, self.angle_of_view_degrees),
            marked_area_square_metres=kept(
                marked_area_square_metres, self.marked_area_square_metres
            ),
        )
        return revised if ending_event is None else revised.add_ending_event(ending_event)

    def add_previous(self, previous: "Deployment") -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: join_deployment_group 4.
        """
        return dataclasses.replace(self, previous=previous.id)

    def add_surveys_of(self, ended: "Deployment", *, deleted: frozenset[SurveyId]) -> "Deployment":
        """Basic command: changes the links of this object to its surveys (association A2).

        Steps that call it: add_visit_by_hand 15 and add_visit_by_hand 16, after the create. The
        deployment that a swap or a relocation starts carries on the station's recording, so it
        joins the surveys of the deployment it ends (D-613, D-609). The planner set this rule
        under D-1114, since the contract gives the new deployment no survey.

        A deleted survey cannot be chosen for new work, so the new deployment leaves it out (D-228,
        P4 of create_deployment). The ended deployment keeps its link, since it predates the
        deletion, and a restore brings back only that deployment (D-608, UC-35 E2). A survey whose
        own record has not reached this computer keeps its link, because no deletion is known.

        Args:
            ended: The deployment that the visit ends.
            deleted: The ended deployment's surveys that this computer holds as deleted.

        Returns:
            This deployment with the ended one's other surveys, which its record adds as new links.
        """
        return dataclasses.replace(self, surveys=ended.surveys - deleted)

    def restore_conflicts(self) -> list[DeploymentRestoreConflict]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: restore_deployment 3 and list_deployment_restore_conflicts 3.
        """
        raise NotImplementedError

    def restore(
        self,
        deleted_at: dt.datetime | None,
        period: Interval[dt.datetime] | None,
        code: str | None,
        ending_event: "CameraEvent | None",
    ) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restore_deployment 7.
        """
        restored = dataclasses.replace(self, deleted_at=deleted_at)
        if period is not None:
            restored = dataclasses.replace(restored, period=period)
        if code is not None:
            restored = dataclasses.replace(restored, code=code)
        return restored if ending_event is None else restored.add_ending_event(ending_event)

    def record_before_restore(self) -> "Deployment":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_deployment_restore 3.

        Raises:
            ValueError: No restore of the deployment stands, because none happened or an undo
                reversed it.
        """
        if self.standing_restore is None:
            message = f"no restore of {self.code} stands"
            raise ValueError(message)
        before = StandingRestore.from_text(self.standing_restore)
        # A deployment that had ended before its deletion takes back the event and the cause that
        # ended it, so the undo never loses its first retrieval. Q4 of undo_deployment_restore
        # only removes the restore's event, which leaves an ended deployment without one (D-674).
        return dataclasses.replace(
            self,
            deleted_at=before.deleted_at,
            period=Interval(self.period.start, before.period_end),
            code=before.code,
            state=before.state,
            end_cause=before.end_cause,
            ending_event=before.ending_event,
            standing_restore=None,
            restore_basis=None,
        )

    def undo_restore(
        self, deleted_at: dt.datetime | None, period: Interval[dt.datetime] | None, code: str | None
    ) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: undo_deployment_restore 8.
        """
        undone = dataclasses.replace(
            self, deleted_at=deleted_at, standing_restore=None, restore_basis=None
        )
        if period is not None:
            undone = dataclasses.replace(undone, period=period)
        return undone if code is None else dataclasses.replace(undone, code=code)

    def change_no_media_reason(self, no_media_reason: str | None) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_deployment_without_media 3.
        """
        return dataclasses.replace(self, no_media_reason=no_media_reason)

    def check_period(self, period: Interval[dt.datetime]) -> PeriodCheck:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: record_period_without_work 3 and get_period_without_work_check 3.
        """
        raise NotImplementedError

    def add_ending_event(self, ending_event: "CameraEvent") -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: confirm_import 20 and register_deployment_from_entries 16.
        """
        # The retrieval event ends the deployment, and a retrieval's cause is its event's kind
        # (Deployment.endCause, D-649).
        return dataclasses.replace(
            self,
            state=DeploymentState.ENDED,
            end_cause=EndCause(ending_event.kind.value),
            ending_event=ending_event.id,
        )

    def change_period(self, period: Interval[dt.datetime]) -> "Deployment":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: confirm_import 26 and confirm_visit_changes 15.
        """
        raise NotImplementedError

    def rebuild_preview(self, visit_changes: VisitChanges) -> DeploymentRebuild:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: confirm_visit_changes 9 and list_deployment_rebuilds 3.
        """
        raise NotImplementedError

    def summarise(self, roles: set[Role]) -> DeploymentSummary:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_camera 4.1, list_deployments 4, list_deployments_naming_camera 4,
        get_deployment_group 4 and get_proposed_previous_deployment 4.
        """
        raise NotImplementedError

    def describe(self, roles: set[Role]) -> DeploymentDetail:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_deployment 4 and get_active_deployment 4.
        """
        raise NotImplementedError

    def group_of(self) -> "set[Deployment]":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_deployment_group 3.
        """
        raise NotImplementedError

    def status(self) -> DeploymentStatus:
        """Delegated query: answers from the data this object holds, changing nothing.

        The import screen shows the deployment as another computer may have left it: deleted, or
        with dates that no longer hold the card (UC-14 E17.1). The end stays empty while the
        deployment runs, since no retrieval has closed its period.

        Steps that call it: get_deployment_status 3.
        """
        return DeploymentStatus(
            deployment=self.id,
            code=self.code,
            camera=self.camera,
            state=self.state,
            deleted=self.deleted_at is not None,
            start=self.period.start,
            end=self.period.end,
        )

    def reopen_offer(self) -> ReopenOffer:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_reopen_offer 3.
        """
        raise NotImplementedError

    def restore_outcome(self, roles: set[Role]) -> RestoreOutcome:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_restore_outcome 4.
        """
        raise NotImplementedError

    def offer_to_restore(self) -> DeletedDeploymentOffer:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_deleted_deployments 3.
        """
        raise NotImplementedError

    def nights_inside(self, period: Interval[dt.datetime]) -> int:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_deployments_to_add 4.
        """
        raise NotImplementedError

    def issue(self) -> DeploymentIssue:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_deployments_with_issues 3.
        """
        raise NotImplementedError

    def operation_row(self, period: Interval[dt.datetime]) -> OperationRow:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_camera_operation_matrix 3.
        """
        raise NotImplementedError

    def effort(self, period: Interval[dt.datetime]) -> DeploymentEffort:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_effort_report 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class MappedQuestion:
    """A question of an Epicollect5 form, with the deployment field that its answers fill.

    Later imports from the same form use the mapping at once, and a new mapping replaces the earlier
    questions of the organisation (strike S11). The class diagram leaves the meaning's type without
    fields, so the meaning takes the values of VisitAnswerKind, which QuestionMatch.meaning takes.

    Example: the question «3_Accion» fills the visit's action.
    """

    id: MappedQuestionId
    question: str
    meaning: VisitAnswerKind
    organisation: OrganisationId

    @classmethod
    def create(cls, question: str, meaning: VisitAnswerKind, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: save_form_mapping 4.
        """
        return cls(
            id=MappedQuestionId(uuid.uuid4()),
            question=question,
            meaning=meaning,
            organisation=organisation,
        )

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: save_form_mapping 5.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class CameraMake:
    """A camera manufacturer on the list the coordinator extends, such as Browning."""

    id: CameraMakeId
    name: str
    organisation: OrganisationId

    @classmethod
    def create(cls, name: str, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_camera 7, update_camera 9 and create_cameras 8.
        """
        return cls(id=CameraMakeId(uuid.uuid4()), name=name, organisation=organisation)


@dataclass(frozen=True, kw_only=True)
class MemoryCard:
    """One memory card the organisation owns, known by the id written on it.

    The field form offers the card in its two card questions.
    """

    identifier: str
    organisation: OrganisationId


@dataclass(frozen=True, kw_only=True)
class EpicollectConnection:
    """The link from PACHA to the organisation's Epicollect5 project.

    Technicians fill the deployment form in that project. PACHA only reads it, since Epicollect's
    interface is read-only. The client secret is no attribute: it stays in the secure store and
    the coordinators' folder, out of every record (D-677).

    Example: the project «Registro de cámaras trampa», Connected.
    """

    id: EpicollectConnectionId
    project_name: str
    state: EpicollectConnectionState
    organisation: OrganisationId

    @classmethod
    def create(
        cls, organisation: OrganisationId, project_name: str, state: EpicollectConnectionState
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: connect_epicollect_project 4.
        """
        return cls(
            id=EpicollectConnectionId(uuid.uuid4()),
            project_name=project_name,
            state=state,
            organisation=organisation,
        )

    def change_state(self, state: EpicollectConnectionState) -> "EpicollectConnection":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: replace_epicollect_client_app 5 and disconnect_epicollect_project 4.
        """
        return replace(self, state=state)


@dataclass(frozen=True, kw_only=True)
class Habitat:
    """A kind of place a station stands in, such as páramo, known to members by number only.

    Only the coordinators' folder holds the name, so a computer that reads the shared folder alone
    keeps the number and leaves the name None (D-999).
    """

    id: HabitatId
    number: int
    name: str | None
    organisation: OrganisationId

    @classmethod
    def create(cls, number: int, name: str, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: record_habitat 7.

        Raises:
            ValueError: When the name is blank, since a coordinator finds a habitat by its name.
        """
        if not name.strip():
            message = "a habitat needs a name that a coordinator can find it by"
            raise ValueError(message)
        return cls(id=HabitatId(uuid.uuid4()), number=number, name=name, organisation=organisation)


@dataclass(frozen=True, kw_only=True)
class KeptAnswer:
    """An answer of the field form that PACHA keeps as written without reading a meaning from it.

    Example: a note on the weather.
    """

    id: KeptAnswerId
    question: str
    text: str | None
    recording: Fingerprint | None
    file_state: FileState
    file_state_since: dt.datetime | None
    visit: VisitId

    @classmethod
    def create(cls, question: str | None, visit: "Visit | None", text: str | None) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: confirm_import 22.

        Raises:
            ValueError: When the question or the visit is missing, since a kept answer belongs to
                one visit and one question of the form.
        """
        if question is None or visit is None:
            message = "a kept answer belongs to one question and one visit (D-650)"
            raise ValueError(message)
        # A typed answer carries no recording, and its text is in the folder from the start.
        return cls(
            id=KeptAnswerId(uuid.uuid4()),
            question=question,
            text=text,
            recording=None,
            file_state=FileState.AVAILABLE,
            file_state_since=None,
            visit=visit.id,
        )

    def change_text(self, text: str | None) -> "KeptAnswer":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: confirm_visit_changes 11.
        """
        return replace(self, text=text)

    def send_to_bin(
        self, file_state: FileState, file_state_since: dt.datetime | None
    ) -> "KeptAnswer":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: answer_register_notes_line 4.
        """
        return replace(self, file_state=file_state, file_state_since=file_state_since)


@dataclass(frozen=True, kw_only=True)
class CameraSpelling:
    """One way the field register writes a camera's name.

    Example: «CAM205» for CAM 205. PACHA keeps the spelling so the next register finds the camera.
    """

    id: CameraSpellingId
    text: str
    camera: CameraId
    # The shared record that last wrote the spelling's row, which a move to another camera names
    # as the record it supersedes (D-580); None for a new spelling.
    record: RecordId | None

    @classmethod
    def create(cls, text: str, camera: "Camera") -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: update_camera 12, correct_register_camera_grouping 5 and confirm_import
        25.
        """
        return cls(id=CameraSpellingId(uuid.uuid4()), text=text, camera=camera.id, record=None)

    def replace_camera(self, camera: "Camera") -> "CameraSpelling":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: correct_register_camera_grouping 4.
        """
        return dataclasses.replace(self, camera=camera.id)


@dataclass(frozen=True, slots=True)
class ReferenceDistance:
    """The known distance, in metres, at which a photo of a deployment was taken.

    The Field register writes its own record of the act, and Media writes the distance into its own
    file (D-1056, D-1057, D-1088).
    """

    medium: MediaId
    distance_metres: float

    def __post_init__(self) -> None:
        """Refuse a distance that no photo can be taken at, through rules.checked_distance.

        Raises:
            InvalidInputError: When the distance is not a finite number of metres above zero.
        """
        checked_distance(self.distance_metres)

    @classmethod
    def create(cls, medium: MediaId, distance_metres: float) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: record_reference_distance 2.
        """
        return cls(medium, distance_metres)


@dataclass(frozen=True)
class SurveyRegrouping:
    """The deployments that one change of a survey adds to it and removes from it (A2).

    The survey's record carries the change alone, never the whole list, so a deployment that
    another computer adds to the survey meanwhile keeps its link (D-609). Example: adding the
    deployment of CAM 205 at ST07 leaves the survey's 23 other deployments untouched.

    Attributes:
        added: The deployments that the survey groups from now on.
        removed: The deployments that it no longer groups; each keeps its other surveys.
    """

    added: frozenset[DeploymentId] = frozenset()
    removed: frozenset[DeploymentId] = frozenset()

    def __post_init__(self) -> None:
        """Refuse a deployment that the same change adds and removes.

        Raises:
            ValueError: A deployment is both added and removed, so the change has no meaning.
        """
        both = self.added & self.removed
        if both:
            message = f"the change both adds and removes {len(both)} deployments"
            raise ValueError(message)


class SurveyRestore(FrozenModel):
    """What a survey's restore keeps, so that its undo can take the restore back (D-674).

    The undo puts back the deletion time and the name while nothing recorded since depends on the
    restore. Two facts show that nothing does: the survey's own record still supersedes the record
    that the restore replaced, and the survey groups the same deployments as at the restore.
    Example: Pilot 2024, restored as «Pilot 2024 (restored)» with 3 deployments, gains a fourth
    one; the digest of its deployments changes, and the undo is refused.

    Attributes:
        deleted_at: When the survey was deleted, before the restore.
        name: The survey's name before the restore's fixes.
        record: The survey's record that the restore superseded; None when no shared record had
            written the survey on this computer.
        grouped: The SHA-256, in hexadecimal, of the identifiers of the deployments that the
            survey grouped at the restore (rules.grouping_digest).
    """

    deleted_at: dt.datetime
    name: str
    record: RecordId | None
    grouped: str


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class Survey:
    """A campaign of deployments run together over one period with one design.

    Example: Monitoreo 2025.
    """

    id: SurveyId
    name: str
    code: str
    period: Interval[dt.date]
    sampling_design: SamplingDesign | None
    area: Extent | None
    generalised_area: Extent | None
    trap_nights: int
    deleted_at: dt.datetime | None
    organisation: OrganisationId
    # The shared record that last wrote the survey's row, which the next change names as the
    # record it supersedes. The row keeps it from the record's envelope (D-580, the planner's
    # ruling of 18 November 2026 under D-1114); None while no shared record has written the row.
    record: RecordId | None
    last_restore: SurveyRestore | None
    # The links that this version of the survey adds and removes. The link table keeps the links
    # themselves, so a survey read from its row holds no change (SurveyRegrouping).
    regrouping: SurveyRegrouping = dataclasses.field(
        default=SurveyRegrouping(), compare=False, metadata={NO_COLUMN: True}
    )

    @classmethod
    def create(
        cls,
        name: str,
        code: str,
        period: Interval[dt.date],
        organisation: OrganisationId,
        sampling_design: SamplingDesign | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_survey 4.
        """
        return cls(
            id=SurveyId(uuid.uuid4()),
            name=name,
            code=code,
            period=period,
            sampling_design=sampling_design,
            area=None,
            generalised_area=None,
            trap_nights=0,
            deleted_at=None,
            organisation=organisation,
            record=None,
            last_restore=None,
        )

    def current_record(self) -> RecordId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_survey 3. None means that only the survey's record for
        coordinators has reached this computer.
        """
        return self.record

    def trap_nights_after(self, changes: SurveyChanges) -> int:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: update_survey 6 and get_trap_nights_change 3.
        """
        raise NotImplementedError

    def revise(
        self,
        name: str | None,
        period: Interval[dt.date] | None,
        design: SamplingDesign | None,
        added_deployments: set[DeploymentId] | None,
        removed_deployments: set[DeploymentId] | None,
    ) -> "Survey":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_survey 11. A value of None keeps the survey's own, since the
        contract changes only what the coordinator gives (update_survey, not_set).

        Raises:
            ValueError: The change adds and removes the same deployment (SurveyRegrouping).
        """
        return dataclasses.replace(
            self,
            name=self.name if name is None else name,
            period=self.period if period is None else period,
            sampling_design=self.sampling_design if design is None else design,
            regrouping=SurveyRegrouping(
                frozenset(added_deployments or ()), frozenset(removed_deployments or ())
            ),
        )

    def deletion_warning(self) -> SurveyDeletionWarning:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: delete_survey 3 and get_survey_deletion_warning 3.
        """
        raise NotImplementedError

    def mark_deleted(self, deleted_at: dt.datetime | None) -> "Survey":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: delete_survey 5. The survey keeps its links, so its deployments keep
        the reference and stop counting through it only while the deletion stands (D-228, D-609).
        """
        return dataclasses.replace(self, deleted_at=deleted_at)

    def restore(
        self, deleted_at: dt.datetime | None, name: str | None, *, grouped: str
    ) -> "Survey":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restore_survey 4. The survey keeps what its undo needs in last_restore
        (D-674).

        Args:
            deleted_at: None, which takes the survey off the deleted list.
            name: The name that a fix gives; None keeps the survey's own.
            grouped: The digest of the deployments that the survey groups now.

        Raises:
            ValueError: The survey is not deleted, so the restore has nothing to take back.
        """
        if self.deleted_at is None:
            message = f"the survey {self.name} is not deleted"
            raise ValueError(message)
        kept = SurveyRestore(
            deleted_at=self.deleted_at, name=self.name, record=self.record, grouped=grouped
        )
        return dataclasses.replace(
            self,
            deleted_at=deleted_at,
            name=self.name if name is None else name,
            last_restore=kept,
        )

    def record_before_restore(self) -> "Survey":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_survey_restore 3.

        Raises:
            LookupError: No restore of the survey stands, because none happened or an undo
                reversed it (undo_survey_restore, P3).
        """
        kept = self.last_restore
        if kept is None:
            message = f"no restore of the survey {self.name} stands"
            raise LookupError(message)
        return dataclasses.replace(self, deleted_at=kept.deleted_at, name=kept.name)

    def undo_restore(self, deleted_at: dt.datetime | None, name: str | None) -> "Survey":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: undo_survey_restore 5. None for the name keeps the survey's own. The
        survey forgets the restore, so a second undo finds none (P3).
        """
        return dataclasses.replace(
            self,
            deleted_at=deleted_at,
            name=self.name if name is None else name,
            last_restore=None,
        )

    def period_summary(self) -> SurveyPeriod:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_survey_period_check 3.
        """
        raise NotImplementedError

    def list_item(self) -> SurveyListItem:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_surveys 3.
        """
        raise NotImplementedError

    def describe(self, roles: set[Role]) -> SurveyDetail:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_survey 4 and get_survey_by_name 3.
        """
        raise NotImplementedError

    def get_period(self) -> Period:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_survey_period 3.
        """
        raise NotImplementedError

    def undo_preview(self) -> SurveyRestoreUndoPreview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_survey_restore_undo_preview 3.
        """
        raise NotImplementedError

    def get_deleted_at(self) -> dt.datetime | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_survey_state 3.
        """
        raise NotImplementedError

    def get_trap_nights(self) -> int:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_trap_nights_change 3.1.
        """
        raise NotImplementedError

    def deleted_item(self) -> DeletedSurveyItem:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_deleted_surveys 3.
        """
        raise NotImplementedError

    def deployments_with_timestamp_issues(self) -> set[Deployment]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_timestamp_issue_deployments 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class CameraEvent:
    """One dated thing that happened to a camera.

    Example: «retrieved and failed» on 2 June 2026. The camera's state follows from its events.
    """

    id: CameraEventId
    kind: CameraEventKind
    date: dt.date
    last_verified_working: dt.date | None
    reason: str | None
    visit: VisitId | None
    camera: CameraId
    corrected: CameraEventId | None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        kind: CameraEventKind,
        date: dt.date,
        camera: "Camera",
        *,
        last_verified_working: dt.date | None = None,
        reason: str | None = None,
        corrected: "CameraEvent | None" = None,
        visit: "Visit | None" = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_camera 12, record_camera_event 7, create_cameras 12,
        undo_last_camera_event 10, change_retrieval_result 9, change_retrieval_result 10,
        update_deployment 16, restore_deployment 5 and 6 more.
        """
        return cls(
            id=CameraEventId(uuid.uuid4()),
            kind=kind,
            date=date,
            last_verified_working=last_verified_working,
            reason=reason,
            visit=None if visit is None else visit.id,
            camera=camera.id,
            corrected=None if corrected is None else corrected.id,
        )

    def change_kind(self, kind: CameraEventKind) -> "CameraEvent":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_deployment 18.
        """
        return dataclasses.replace(self, kind=kind)

    def get_kind(self) -> CameraEventKind:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_undo_preview 3.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class EpicollectEntry:
    """The Epicollect entry a visit was read from.

    Example: the retrieval of CAM 205 at ST07, created on the phone on 2 June 2026 and uploaded that
    evening.
    """

    id: EpicollectEntryId
    identifier: str
    created_at: dt.datetime
    uploaded_at: dt.datetime
    imported_at: dt.datetime
    no_longer_in_epicollect: bool
    station_name: str
    gps_reading: Position | None
    altitude_metres: float | None
    imported_by: PersonId
    visit: VisitId
    # Each compared answer as the last import that the coordinator confirmed read it, so that a
    # later import tells her correction from Epicollect's change (D-656, D-647). Empty on an
    # entry that an earlier version of PACHA registered before its visit reached this computer.
    imported_moment: dt.datetime | None = None
    imported_action: VisitAction | None = None
    imported_camera_on: bool | None = None
    imported_clock_found_wrong: bool | None = None
    imported_camera_time_before_correction: dt.datetime | None = None
    imported_camera: str | None = None
    # The offset from UTC that placed the typed times above, so that a move of the visit to a
    # deployment with another offset is no change of its time (D-647).
    imported_utc_offset: dt.timedelta | None = None

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        identifier: str,
        created_at: dt.datetime,
        uploaded_at: dt.datetime,
        imported_at: dt.datetime,
        station_name: str,
        visit: "Visit",
        imported_by: PersonId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: confirm_import 17 and register_deployment_from_entries 13.
        """
        # The entry keeps Epicollect's identifier as its own, so the window names an entry before
        # PACHA registers it and two computers that register one entry make one row (UC-13 E11).
        # An entry still in Epicollect starts with no_longer_in_epicollect false, its initial
        # value (s12.6.2, p. 232). The GPS reading and altitude are optional answers that the
        # caller adds when the entry has them.
        return cls(
            id=EpicollectEntryId(identifier),
            identifier=identifier,
            created_at=created_at,
            uploaded_at=uploaded_at,
            imported_at=imported_at,
            no_longer_in_epicollect=False,
            station_name=station_name,
            gps_reading=None,
            altitude_metres=None,
            imported_by=imported_by,
            visit=visit.id,
        )

    def change_no_longer_in_epicollect(self, *, no_longer_in_epicollect: bool) -> "EpicollectEntry":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: confirm_visit_changes 14.
        """
        return replace(self, no_longer_in_epicollect=no_longer_in_epicollect)

    def take_imported(self, answers: VisitAnswers, utc_offset: dt.timedelta) -> "EpicollectEntry":
        """Keep the answers of a confirmed import as the ones the next import compares with.

        Args:
            answers: The entry's six compared answers as the confirmed import read them.
            utc_offset: The offset that placed the typed times of those answers.

        Returns:
            The entry with those answers.
        """
        return replace(
            self,
            imported_moment=answers.moment,
            imported_action=answers.action,
            imported_camera_on=answers.camera_on,
            imported_clock_found_wrong=answers.clock_found_wrong,
            imported_camera_time_before_correction=answers.camera_time_before_correction,
            imported_camera=answers.camera,
            imported_utc_offset=utc_offset,
        )

    def imported_answers(self) -> VisitAnswers | None:
        """Give the answers as the last confirmed import read them.

        Returns:
            The answers, or None for an entry that keeps none.
        """
        # Every visit has a moment, an action and a camera, so an entry that keeps its answers
        # keeps all three.
        if (
            self.imported_moment is None
            or self.imported_action is None
            or self.imported_camera is None
        ):
            return None
        return VisitAnswers(
            moment=self.imported_moment,
            action=self.imported_action,
            camera_on=self.imported_camera_on,
            clock_found_wrong=self.imported_clock_found_wrong,
            camera_time_before_correction=self.imported_camera_time_before_correction,
            camera=self.imported_camera,
        )


class CameraRestore(FrozenModel):
    """What a camera's restore keeps, so that its undo can take the restore back (D-674).

    The undo puts back the deletion time and the identifier while nothing recorded since depends
    on the restore. Two facts show that nothing does: the camera's own record still supersedes the
    record that the restore replaced, and no event, deployment or spelling that names the camera
    was written by a record made since the restore's record. Every computer that holds the same
    records finds the same answer. Example: CAM 203 is restored as CAM 203-b on 19 October; a
    deployment placed with it on 20 October blocks the undo, while a deployment of May that reaches
    the computer late does not.

    Attributes:
        deleted_at: When the camera was deleted, before the restore.
        identifier: The camera's identifier before the restore's fixes.
        record: The camera's record that the restore superseded; None when no shared record had
            written the camera on this computer.
    """

    deleted_at: dt.datetime
    identifier: str
    record: RecordId | None


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method and attribute.
class Camera:
    """One camera trap the organisation uses, known by the label written on it, such as CAM 205."""

    id: CameraId
    identifier: str
    serial_number: str | None
    comment: str | None
    state: CameraState
    deleted_at: dt.datetime | None
    organisation: OrganisationId
    camera_make: CameraMakeId | None
    camera_model: CameraModelId | None
    owner: OwnerId | None
    # The shared record that last wrote the camera's row, which the next change names as the
    # record it supersedes. The row keeps it from the record's envelope (D-580, the planner's
    # ruling of 18 November 2026 under D-1114); None while no shared record has written the row.
    record: RecordId | None
    last_restore: CameraRestore | None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        identifier: str,
        organisation: OrganisationId,
        *,
        serial_number: str | None = None,
        comment: str | None = None,
        camera_make: CameraMake | None = None,
        camera_model: "CameraModel | None" = None,
        owner: "Owner | None" = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_camera 11, create_cameras 11, confirm_import 11 and
        register_deployment_from_entries 9.
        """
        return cls(
            id=CameraId(uuid.uuid4()),
            identifier=identifier,
            serial_number=serial_number,
            comment=comment,
            state=CameraState.REGISTERED,
            deleted_at=None,
            organisation=organisation,
            camera_make=None if camera_make is None else camera_make.id,
            camera_model=None if camera_model is None else camera_model.id,
            owner=None if owner is None else owner.id,
            record=None,
            last_restore=None,
        )

    def current_record(self) -> RecordId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_camera 4 and record_camera_event 3. None means that only the
        camera's record for coordinators has reached this computer.
        """
        return self.record

    def revise(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        self,
        identifier: str | None,
        serial_number: str | None,
        comment: str | None,
        camera_make: CameraMake | None,
        camera_model: "CameraModel | None",
        owner: "Owner | None",
    ) -> "Camera":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_camera 13. A value of None keeps the camera's own, since the
        contract changes only what the coordinator gives (update_camera, Q1 to Q19).
        """
        return dataclasses.replace(
            self,
            identifier=self.identifier if identifier is None else identifier,
            serial_number=self.serial_number if serial_number is None else serial_number,
            comment=self.comment if comment is None else comment,
            camera_make=self.camera_make if camera_make is None else camera_make.id,
            camera_model=self.camera_model if camera_model is None else camera_model.id,
            owner=self.owner if owner is None else owner.id,
        )

    def possible_events(self) -> set[CameraEventKind]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: record_camera_event 4 and list_possible_camera_events 3. The
        camera's state decides, as the transitions of the class Camera give them (D-612).
        """
        return set(possible_events(self.state))

    def live_deployments(self) -> set[Deployment]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: delete_camera 3 and list_deployments_naming_camera 3.
        """
        raise NotImplementedError

    def mark_deleted(self, deleted_at: dt.datetime | None) -> "Camera":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: delete_camera 5. The camera keeps its state and its links, so the
        deployments that name it keep them too (D-228, D-617).
        """
        return dataclasses.replace(self, deleted_at=deleted_at)

    def restore(self, deleted_at: dt.datetime | None, *, identifier: str | None = None) -> "Camera":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restore_camera 4 and confirm_import 24. The camera keeps what its undo
        needs in last_restore (D-674).

        Args:
            deleted_at: None, which takes the camera off the deleted list.
            identifier: The identifier that a fix gives; None keeps the camera's own.

        Raises:
            ValueError: The camera is not deleted, so the restore has nothing to take back.
        """
        if self.deleted_at is None:
            message = f"the camera {self.identifier} is not deleted"
            raise ValueError(message)
        kept = CameraRestore(
            deleted_at=self.deleted_at,
            identifier=self.identifier,
            record=self.record,
        )
        return dataclasses.replace(
            self,
            deleted_at=deleted_at,
            identifier=self.identifier if identifier is None else identifier,
            last_restore=kept,
        )

    def record_before_restore(self) -> "Camera":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: undo_camera_restore 3.

        Raises:
            LookupError: No restore of the camera stands, because none happened or an undo
                reversed it (undo_camera_restore, P3).
        """
        kept = self.last_restore
        if kept is None:
            message = f"no restore of the camera {self.identifier} stands"
            raise LookupError(message)
        return dataclasses.replace(self, deleted_at=kept.deleted_at, identifier=kept.identifier)

    def undo_restore(self, deleted_at: dt.datetime | None, identifier: str | None) -> "Camera":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: undo_camera_restore 5. None for the identifier keeps the camera's
        own. The camera forgets the restore, so a second undo finds none (P3).
        """
        return dataclasses.replace(
            self,
            deleted_at=deleted_at,
            identifier=self.identifier if identifier is None else identifier,
            last_restore=None,
        )

    def last_event(self) -> CameraEvent:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: undo_last_camera_event 3 and change_retrieval_result 3.
        """
        raise NotImplementedError

    def has_later_deployment(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: undo_last_camera_event 4 and change_retrieval_result 4.
        """
        raise NotImplementedError

    def get_state(self) -> CameraState:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_deployment 4, update_deployment 5 and add_visit_by_hand 6.
        """
        raise NotImplementedError

    def describe(self, roles: set[Role]) -> CameraProfile:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_camera 4.
        """
        raise NotImplementedError

    def summarise(self, roles: set[Role] | None) -> CameraSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_cameras 4 and get_camera_holding_identifier 3.
        """
        raise NotImplementedError

    def compare_names(self, photo_names: CameraNames) -> MakeModelMismatch:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_make_model_mismatch 4.
        """
        raise NotImplementedError

    def offer_to_restore(self) -> DeletedCameraOffer:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_deleted_cameras 3.
        """
        raise NotImplementedError

    def undo_preview(self) -> RestoreUndoPreview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_restore_undo_preview 3.
        """
        raise NotImplementedError

    def undo_preview_of_last_event(self) -> UndoPreview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_undo_preview 3.
        """
        raise NotImplementedError

    def undo_refusal(self) -> UndoRefusal:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_undo_refusal 3.
        """
        raise NotImplementedError

    def result_change_preview(self) -> ResultChangePreview:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_result_change_preview 3.
        """
        raise NotImplementedError

    def get_active_deployment(self) -> Deployment | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_active_deployment 3.
        """
        raise NotImplementedError

    def status(self) -> CameraStatus:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_camera_status 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class CameraModel:
    """A model of one make on the list the coordinator extends, make first."""

    id: CameraModelId
    name: str
    camera_make: CameraMakeId

    @classmethod
    def create(cls, name: str, camera_make: CameraMake) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_camera 8, update_camera 10 and create_cameras 9.
        """
        return cls(id=CameraModelId(uuid.uuid4()), name=name, camera_make=camera_make.id)


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class Station:
    """A point of the study area where one or two cameras stand, named by the organisation.

    Example: ST03.
    """

    id: StationId
    code: str
    location_name: str | None
    position: Position | None
    generalised_position: Position | None
    altitude_metres: float | None
    height_band: str | None
    distance_to_nearest_road_metres: float | None
    distance_to_nearest_settlement_metres: float | None
    protected_since: dt.datetime | None
    random_code: str | None
    organisation: OrganisationId
    locality: LocalityId | None
    habitat: HabitatId | None

    @classmethod
    def create(
        cls,
        code: str,
        organisation: OrganisationId,
        *,
        location_name: str | None = None,
        position: Position | None = None,
        altitude_metres: float | None = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        The height band follows from the altitude, which a visit gives, and stays empty without
        one (Station.heightBand of the conceptual model).

        Steps that call it: create_deployment 11, add_visit_by_hand 10 and confirm_import 13.
        """
        band = height_band_of_altitude(altitude_metres)
        return cls(
            id=StationId(uuid.uuid4()),
            code=code,
            location_name=location_name,
            position=position,
            generalised_position=None if position is None else generalise(position),
            altitude_metres=altitude_metres,
            # Every member sees the band, and only a coordinator the altitude (D-874).
            height_band=None if band is None else f"{band.from_metres}\u2013{band.to_metres} m",
            distance_to_nearest_road_metres=None,
            distance_to_nearest_settlement_metres=None,
            protected_since=None,
            random_code=None,
            organisation=organisation,
            locality=None,
            habitat=None,
        )

    def get_habitat(self) -> Habitat | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_habitat 5.
        """
        raise NotImplementedError

    def add_habitat(self, habitat: Habitat) -> "Station":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_habitat 8.

        Raises:
            ValueError: When the station has a habitat already, which only replace_habitat
                changes (record_habitat Q5, Q6).
        """
        if self.habitat is not None:
            message = f"the station {self.code} has a habitat already"
            raise ValueError(message)
        return replace(self, habitat=habitat.id)

    def replace_habitat(self, habitat: Habitat) -> "Station":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: record_habitat 9.

        Raises:
            ValueError: When the station has no habitat yet, which add_habitat gives it.
        """
        if self.habitat is None:
            message = f"the station {self.code} has no habitat to replace"
            raise ValueError(message)
        return replace(self, habitat=habitat.id)

    def proposed_previous(
        self, camera: CameraId, start: dt.datetime, roles: set[Role]
    ) -> ProposedPreviousDeployment:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_proposed_previous_deployment 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # The class diagram gives each attribute.
class Visit:
    """One visit of the field team to a deployment.

    The visit is a placement, revision, retrieval, swap or relocation, read from one Epicollect
    entry or typed by hand.
    """

    id: VisitId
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
    deployment: DeploymentId
    # The purposes that the act links to the visit (D-655). The visit's record carries them as
    # links of the table purpose_visits, as a deployment's record carries its surveys, so a visit
    # read back from its row holds none and its next record changes no link.
    purposes: frozenset[PurposeId] = dataclasses.field(
        default=frozenset(), compare=False, metadata={NO_COLUMN: True}
    )

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        moment: dt.datetime,
        action: VisitAction,
        deployment: Deployment,
        *,
        camera_on: bool | None = None,
        clock_found_wrong: bool | None = None,
        camera_time_before_correction: dt.datetime | None = None,
        card_taken_out: CardId | None = None,
        card_put_in: CardId | None = None,
        purposes: "set[Purpose] | None" = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_deployment 13, add_visit_by_hand 11, confirm_import 16 and
        register_deployment_from_entries 12.
        """
        # The purposes of a visit come only with an Epicollect entry (D-655), which the import
        # task records; a visit typed by hand has none, so the constructor refuses them.
        if purposes:
            message = "a visit typed by hand records no purposes (D-655)"
            raise ValueError(message)
        # A visit without an Epicollect entry counts as added by hand (D-665), and a visit
        # without control photos shows no clock error yet (D-911); the import changes both.
        return cls(
            id=VisitId(uuid.uuid4()),
            moment=moment,
            action=action,
            camera_found=True,
            camera_on=camera_on,
            photo_dates=None,
            clock_found_wrong=clock_found_wrong,
            camera_time_before_correction=camera_time_before_correction,
            added_by_hand=True,
            clock_disagrees=False,
            clock_offset_on_arrival=None,
            card_taken_out=card_taken_out,
            card_put_in=card_put_in,
            deployment=deployment.id,
        )

    def revise(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        self,
        *,
        moment: dt.datetime | None = None,
        action: VisitAction | None = None,
        camera_on: bool | None = None,
        clock_found_wrong: bool | None = None,
        camera_time_before_correction: dt.datetime | None = None,
        card_taken_out: CardId | None = None,
        card_put_in: CardId | None = None,
    ) -> "Visit":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: confirm_visit_changes 10 and confirm_visit_changes 13.

        An argument left None keeps the visit's value, so a call changes only what it names.
        """
        return replace(
            self,
            moment=self.moment if moment is None else moment,
            action=self.action if action is None else action,
            camera_on=self.camera_on if camera_on is None else camera_on,
            clock_found_wrong=self.clock_found_wrong
            if clock_found_wrong is None
            else clock_found_wrong,
            camera_time_before_correction=self.camera_time_before_correction
            if camera_time_before_correction is None
            else camera_time_before_correction,
            card_taken_out=self.card_taken_out if card_taken_out is None else card_taken_out,
            card_put_in=self.card_put_in if card_put_in is None else card_put_in,
        )

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: confirm_visit_changes 12.
        """
        raise NotImplementedError

    def registration(self) -> ExistingRegistration:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_existing_registration 3.
        """
        raise NotImplementedError

    def suggestion(self) -> DeletedEntrySuggestion:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: list_visits_deleted_in_epicollect 4.
        """
        raise NotImplementedError

    def card_visit(self, deployment: Deployment, station: Station) -> CardVisit:
        """Delegated query: answers from the visit and the two objects the service hands it.

        The visit holds only its deployment's identifier, so the service hands it the deployment
        and its station, which give the camera, the state and the station's code. The class
        diagram gives the method no parameters (QFR-2 in docs/design/field-register.md).

        Steps that call it: get_card_visit 3.

        Args:
            deployment: The visit's deployment.
            station: The deployment's station.

        Returns:
            The visit as the import screen shows it (UC-14 V7.1).
        """
        return CardVisit(
            visit=self.id,
            action=self.action,
            moment=self.moment,
            camera=deployment.camera,
            deployment=deployment.id,
            deployment_state=deployment.state,
            station=station.code,
        )


@dataclass(frozen=True, kw_only=True)
class ControlPhoto:
    """A photo that measures the camera clock's error at a visit.

    The photo shows the camera's screen or a phone with the time, or the photo is the visit's
    arrival photo once a coordinator confirms that it shows the team arriving.
    """

    id: ControlPhotoId
    camera_time: dt.datetime | None
    real_time: dt.datetime | None
    clock_offset: dt.timedelta | None
    source: ControlPhotoSource
    medium: MediaId | None
    visit: VisitId

    @classmethod
    def create(cls, source: ControlPhotoSource, visit: Visit) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: confirm_import 23.
        """
        # The times and the medium wait for the import of the visit's card, which finds the
        # photo among the card's files and reads both clocks from it (D-1036, UC-14).
        return cls(
            id=ControlPhotoId(uuid.uuid4()),
            camera_time=None,
            real_time=None,
            clock_offset=None,
            source=source,
            medium=None,
            visit=visit.id,
        )


@dataclass(frozen=True, kw_only=True)
class Purpose:
    """A reason for a visit on the list the field form offers, such as bait or carcass check."""

    id: PurposeId
    name: str
    organisation: OrganisationId

    @classmethod
    def create(cls, name: str, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: confirm_import 15.
        """
        return cls(id=PurposeId(uuid.uuid4()), name=name, organisation=organisation)


@dataclass(frozen=True, kw_only=True)
class PeriodWithoutWork:
    """Days inside a deployment when its camera did not work, left out of the sampling effort."""

    id: PeriodWithoutWorkId
    period: Interval[dt.datetime]
    origin: PeriodOrigin
    reason: str | None
    nights: int
    deployment: DeploymentId
    found_at: VisitId | None

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: undo_last_camera_event 13, change_retrieval_result 13, update_deployment
        19 and undo_deployment_restore 10.
        """
        raise NotImplementedError

    @classmethod
    def create(
        cls,
        period: Interval[dt.datetime],
        deployment: Deployment,
        *,
        reason: str | None = None,
        found_at: Visit | None = None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: change_retrieval_result 12, update_deployment 17, restore_deployment 6,
        record_period_without_work 4, add_visit_by_hand 12, confirm_import 18 and
        register_deployment_from_entries 14.
        """
        return cls(
            id=PeriodWithoutWorkId(uuid.uuid4()),
            period=period,
            origin=origin_of(None if found_at is None else found_at.action),
            reason=reason,
            nights=nights_in(period, deployment.utc_offset),
            deployment=deployment.id,
            found_at=None if found_at is None else found_at.id,
        )


class Locality:
    """A named area of the organisation's archive that holds several stations."""

    number: int
    name: str
    organisation: OrganisationId


@dataclass(frozen=True, kw_only=True)
class Carcass:
    """A carcass found or supplied at a visit.

    The carcass sets the deployment's featureType and baitUse.
    """

    id: CarcassId
    supplied: bool
    animal: str | None
    weight: float | None
    state: str | None
    visit: VisitId

    @classmethod
    def create(
        cls,
        *,
        supplied: bool | None,
        visit: Visit | None,
        animal: str | None,
        weight: float | None,
        state: str | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: confirm_import 21.

        Raises:
            ValueError: When whether it was supplied or its visit is missing, which the carcass
                keeps as mandatory values.
        """
        if supplied is None or visit is None:
            message = "a carcass keeps its visit and whether the team supplied it (D-655)"
            raise ValueError(message)
        return cls(
            id=CarcassId(uuid.uuid4()),
            supplied=supplied,
            animal=animal,
            weight=weight,
            state=state,
            visit=visit.id,
        )


@dataclass(frozen=True, kw_only=True)
class Owner:
    """Who owns a camera."""

    id: OwnerId
    name: str
    code: str
    organisation: OrganisationId

    @classmethod
    def create(cls, name: str, code: str, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_camera 9, update_camera 11 and create_cameras 10.
        """
        return cls(id=OwnerId(uuid.uuid4()), name=name, code=code, organisation=organisation)


@dataclass(frozen=True, kw_only=True)
class Contributor:
    """A person or institution credited in a survey.

    The contributor is chosen among the members or typed by hand.
    """

    id: ContributorId
    name: str | None
    role: str
    kind: ContributorKind
    member: PersonId | None
    survey: SurveyId
    # When a later change of the survey's contributors removed this one (D-228, UC-35 V5); None
    # while the survey credits it. A removed contributor keeps its row, so a late record for
    # coordinators that fills the typed name never brings it back.
    removed_at: dt.datetime | None

    @classmethod
    def create(
        cls,
        role: str | None,
        kind: ContributorKind | None,
        survey: Survey | None,
        name: str | None,
        member: PersonId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: create_survey 5 and update_survey 10.
        """
        # The class diagram leaves these three open, yet a contributor's row needs each of them
        # (UC-35 main-create.1, I-83), so the constructor refuses a contributor without them.
        if role is None or kind is None or survey is None:
            message = "a contributor needs its role, its kind and its survey (UC-35 main-create.1)"
            raise ValueError(message)
        return cls(
            id=ContributorId(uuid.uuid4()),
            name=name,
            role=role,
            kind=kind,
            member=member,
            survey=survey.id,
            removed_at=None,
        )

    def destroy(self, removed_at: dt.datetime) -> "Contributor":
        """Destroys this object.

        Steps that call it: update_survey 9. The removal is the contributor's own record with its
        removal time, a record of removal as D-228 asks, so every computer drops the contributor
        from the survey's lists in the order the records arrive.

        Args:
            removed_at: The trusted time of the change that replaces the contributors (D-371).
        """
        return dataclasses.replace(self, removed_at=removed_at)
