"""The steps of the UC-13 flows that read deployments, their checks and their restores.

The flows are main-create, main-delete, main-list, main-update, V2, V3, V4, V10, V11, V17, E1, E2,
E3, E4, E5, E7, E12 and E13. Each runs against the register's own file and the shared fakes of
RegisterWorld, through the service layer (D-1047). The scenarios name invented cameras, stations
and codes; each step builds what it names and keeps it by its label, so a later step finds it
again.

main-update runs to the import of its last card, which waits for the card import of Media and
for the reaction that moves a period without work (FRQ3-10 of docs/design/field-register.md).
main-retrieve, V1, V5, V7 and V12 wait for skeleton operations of UC-22 or for the nights
marked «hora no recuperable» (uc_13.py).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One handler per step of the flows it runs.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable
from typing import Final

import pytest

from pacha.field_register.domain import Deployment
from pacha.field_register.errors import (
    CameraNotAvailable,
    DatesConflict,
    DeploymentEditedMeanwhile,
    RestoreUndoBlocked,
    VisitAlreadyRegistered,
)
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.rules import FAR_FROM_OTHER_DEPLOYMENTS_KM
from pacha.field_register.tables import CameraRow, DeploymentRow, StationRow, SurveyRow
from pacha.shared_kernel.dtos import (
    CameraSettings,
    CoordinateProblem,
    DatesToCheck,
    DeploymentChange,
    DeploymentDeletionWarning,
    DeploymentFilter,
    DeploymentSummary,
    NewStation,
    OpenBatchHold,
    Period,
    PeriodCheck,
    Position,
    RestoreFixes,
    SurveyPeriodCheck,
    VisitView,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    CardProblem,
    CoordinateProblemKind,
    DateConflictKind,
    DeploymentState,
    DeploymentWarning,
    EffortExclusionKind,
    RestoreConflictKind,
    RetrievalResult,
    Role,
    VisitAction,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    CameraId,
    CardId,
    DeploymentId,
    PersonId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.values import Interval
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.contract_bindings.field_register.camera_events import event
from tests.contract_bindings.field_register.cameras import details
from tests.contract_bindings.field_register.epicollect import confirm_all, visit_entry
from tests.contract_bindings.field_register.scenes import SECOND_COORDINATOR, change
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    KEY,
    SETTINGS,
    RegisterWorld,
    new_deployment,
    new_visit,
    typed_time,
)
from tests.support.field_register_reactions import card, failure, hand

FLOWS: Final = frozenset(
    {"main-create", "main-delete", "main-list", "main-update", "V2", "V3", "V4", "V10", "V11"}
    | {"V17", "E1", "E2", "E3", "E4", "E5", "E7", "E12", "E13"}
)
"""The flows whose steps this module performs."""

EXPERT: Final = PersonId(uuid.UUID(int=4))
_ZONE: Final = dt.timezone(dt.timedelta(hours=-5))
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_WITHOUT_ITS_SIGN: Final = Position(latitude=-0.61, longitude=78.55)
_FAR_AWAY: Final = Position(latitude=-0.61, longitude=-78.55)
_NEW_VALLEY: Final = Position(latitude=2.5, longitude=-77.0)
_NEARBY: Final = Position(latitude=-0.60, longitude=-78.30)
_JULY: Final = Period(start=dt.date(2026, 7, 6), end=dt.date(2026, 7, 13))


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def _local(year: int, month: int, day: int, hour: int = 9, minute: int = 0) -> dt.datetime:
    """Give an instant by the clock of the places in these scenarios, at UTC minus five."""
    return dt.datetime(year, month, day, hour, minute, tzinfo=_ZONE).astimezone(dt.UTC)


@dataclasses.dataclass
# pylint: disable-next=too-many-public-methods  # One handler per step of the flows it runs.
class DeploymentFlows:
    """The state of one scenario of the deployment flows, and one handler for each of its steps.

    Attributes:
        register: The register's world.
        named: Each deployment that a step names, by the name it gives or by «camera@station».
        read: The result that the last When step read, which the Then steps check.
        before_the_draft: The register's digest and its list of deployments, taken when the
            coordinator started to record a deployment that no act has saved yet.
        refused: The error of the act that the last When step expected PACHA to refuse.
        last: The deployment that a step placed last.
    """

    register: RegisterWorld
    named: dict[str, DeploymentId] = dataclasses.field(default_factory=dict)
    before_the_draft: tuple[bytes, list[DeploymentSummary]] | None = None
    read: object = None
    refused: Exception | None = None
    last: DeploymentId | None = None

    def __post_init__(self) -> None:
        """Give the expert and the second coordinator their roles in the world."""
        self.register.people[EXPERT] = frozenset({Role.EXPERT})
        self.register.people[SECOND_COORDINATOR] = frozenset({Role.COORDINATOR})

    def run(self, keyword: Keyword, step: Step) -> None:
        """Perform a step of one of the flows; a step without a handler fails the scenario."""
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-13 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # What the steps build.

    def _camera(self, label: str) -> CameraId:
        """Give a camera by its label, registering it the first time."""
        if not self.register.rows(CameraRow, CameraRow.identifier == label):
            self.register.camera(label)
        return self.register.camera_id(label)

    def _survey_of(self, name: str) -> SurveyId:
        """Give a survey by its name, creating it over the whole of 2026 the first time."""
        rows = self.register.rows(SurveyRow, SurveyRow.name == name, SurveyRow.deleted_at.is_null())
        return SurveyId(uuid.UUID(rows[0].id)) if rows else self.register.survey(name)

    def _station(self, code: str) -> StationId | None:
        rows = self.register.rows(StationRow, StationRow.code == code)
        return None if not rows else StationId(uuid.UUID(rows[0].id))

    def _place(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact.
        self,
        camera: str,
        code: str,
        start: dt.datetime,
        *,
        survey: str = "Monitoring 2026",
        position: Position = HERE,
        warnings: frozenset[DeploymentWarning] = frozenset(),
    ) -> DeploymentId:
        """Place a camera at a station, new the first time, and give the deployment."""
        known = self._station(code)
        place = None
        if known is None:
            place = NewStation(code=code, location_name=f"At {code}", coordinates=position)
        request = new_deployment(
            self._camera(camera),
            frozenset({self._survey_of(survey)}),
            start=start,
            station=known,
            place=place,
        ).model_copy(update={"acknowledged_warnings": warnings})
        deployment = self.register.place(request)
        self.named[f"{camera}@{code}"] = self.last = deployment
        return deployment

    def _deployment_of(self, camera: str, code: str) -> DeploymentId:
        """Find the live deployment of a camera at a station."""
        station = self._station(code)
        (row,) = self.register.rows(
            DeploymentRow,
            DeploymentRow.camera == str(self._camera(camera)),
            DeploymentRow.station == str(station),
            DeploymentRow.deleted_at.is_null(),
        )
        return DeploymentId(uuid.UUID(row.id))

    def _delete(
        self, deployment: DeploymentId, *, reopen: bool = False, confirmed: bool = False
    ) -> None:
        self.register.service.delete_deployment(
            COORDINATOR, deployment, reopen_replaced_deployment=reopen, warning_confirmed=confirmed
        )

    def _filter(self, **given: object) -> DeploymentFilter:
        empty = dict.fromkeys(DeploymentFilter.model_fields, None)
        empty["purposes"] = frozenset()
        return DeploymentFilter.model_validate({**empty, **given})

    def _listed(self, person: PersonId, camera: str) -> list[DeploymentSummary]:
        found = self.register.service.list_deployments(
            person, self._filter(camera=self._camera(camera))
        )
        return list(found)

    @_step(Keyword.GIVEN, r"the coordinator is identified")
    def coordinator_identified(self, found: re.Match[str]) -> None:
        """The world's coordinator holds the role from the start."""
        del found
        assert self.register.is_coordinator(COORDINATOR)

    # V3 and V4. Starting a deployment is the screen's own act, so nothing reaches the register.

    @_step(
        Keyword.WHEN,
        r'the coordinator starts to record a deployment of "[^"]+" at the station "[^"]+"|'
        r'the coordinator starts a deployment at the station "[^"]+" on 19 October 2026',
    )
    def starts_a_deployment(self, found: re.Match[str]) -> None:
        """Keep what the register held before the screen's draft."""
        del found
        listed = list(self.register.service.list_deployments(COORDINATOR, self._filter()))
        self.before_the_draft = (self.register.snapshot(), listed)

    @_step(Keyword.WHEN, r"the coordinator cancels")
    def cancels(self, found: re.Match[str]) -> None:
        """Cancelling a draft calls no operation, so the register receives nothing."""
        del found

    @_step(Keyword.THEN, r"PACHA discards what the coordinator entered")
    def discards_the_draft(self, found: re.Match[str]) -> None:
        """No file or record of the register changed since the draft started."""
        del found
        assert self.before_the_draft is not None
        assert self.register.snapshot() == self.before_the_draft[0]

    @_step(Keyword.THEN, r"PACHA records no deployment and the list stays as it was")
    def records_no_deployment(self, found: re.Match[str]) -> None:
        """The list of deployments is the one from before the draft, and still empty."""
        del found
        assert self.before_the_draft is not None
        listed = list(self.register.service.list_deployments(COORDINATOR, self._filter()))
        assert listed == self.before_the_draft[1] == []

    @_step(Keyword.THEN, r'"(?P<camera>[^"]+)" stays (?P<state>Registered)')
    def camera_stays(self, found: re.Match[str]) -> None:
        """The camera's state did not move."""
        self.camera_state(found)

    @_step(Keyword.GIVEN, r'the camera "(?P<camera>[^"]+)" is not among the cameras')
    def camera_not_registered(self, found: re.Match[str]) -> None:
        """No camera carries the label."""
        assert not self.register.rows(CameraRow, CameraRow.identifier == found["camera"])

    @_step(
        Keyword.WHEN,
        r'the coordinator registers "(?P<camera>[^"]+)" first, a "(?P<make>[^"]+)" '
        r'"(?P<model>[^"]+)"',
    )
    def registers_the_camera_first(self, found: re.Match[str]) -> None:
        """Register the camera from the deployment's form."""
        request = details(found["camera"], camera_make=found["make"], camera_model=found["model"])
        self.register.service.create_camera(COORDINATOR, request)

    @_step(
        Keyword.THEN,
        r'the coordinator comes back to the deployment with "(?P<camera>[^"]+)" chosen and '
        r"(?P<state>Registered)",
    )
    def comes_back_with_the_camera(self, found: re.Match[str]) -> None:
        """The new camera is Registered, so the draft can take it, and no deployment is saved."""
        self.camera_state(found)
        assert not self.register.rows(DeploymentRow)

    # main-create

    @_step(Keyword.GIVEN, r'the camera "(?P<camera>[^"]+)" is Registered')
    def camera_registered(self, found: re.Match[str]) -> None:
        """Register the camera the scenario names."""
        self._camera(found["camera"])

    @_step(Keyword.GIVEN, r'the survey "(?P<name>[^"]+)" exists')
    def survey_exists(self, found: re.Match[str]) -> None:
        """Create the survey the scenario names, over the whole of 2026."""
        self._survey_of(found["name"])

    @_step(Keyword.GIVEN, r"today is 19 October 2026 by PACHA's clock")
    def today(self, found: re.Match[str]) -> None:
        """The world's trusted clock already stands on that day."""
        del found
        assert self.register.clock.now().date() == dt.date(2026, 10, 19)

    @_step(Keyword.WHEN, r"the coordinator records a deployment with:")
    def records_a_deployment(self, found: re.Match[str]) -> None:
        """Record CAM 207 at the new station ST22 with the table's values."""
        del found
        camera = self._camera("CAM 207")
        place = NewStation(code="ST22", location_name="Mirador alto", coordinates=HERE)
        request = new_deployment(
            camera,
            frozenset({self._survey_of("Monitoring 2026")}),
            start=_local(2026, 10, 19, 9, 30),
            place=place,
        ).model_copy(
            update={
                "set_up_by": frozenset({"the coordinator", "a field technician"}),
                "camera_settings": CameraSettings(
                    camera_delay=dt.timedelta(seconds=30),
                    capture_setting="three photos and a 15-second video",
                ),
            }
        )
        self.register.service.create_deployment(COORDINATOR, request)

    @_step(Keyword.THEN, r"PACHA shows the deployment Active, with its identifier")
    def shows_active(self, found: re.Match[str]) -> None:
        """The camera's open deployment is Active and has an identifier."""
        del found
        shown = self.register.service.get_active_deployment(COORDINATOR, self._camera("CAM 207"))
        assert shown is not None
        assert shown.state is DeploymentState.ACTIVE

    @_step(Keyword.THEN, r"the deployment's first visit is its placement")
    def first_visit_placement(self, found: re.Match[str]) -> None:
        """The first visit of the open deployment is the placement."""
        del found
        shown = self.register.service.get_active_deployment(COORDINATOR, self._camera("CAM 207"))
        assert shown is not None
        assert shown.visits[0].action is VisitAction.PLACEMENT

    @_step(
        Keyword.THEN, r'PACHA shows "(?P<camera>[^"]+)" (?P<state>Deployed|Registered|Faulty|Lost)'
    )
    def camera_state(self, found: re.Match[str]) -> None:
        """The camera's state is the one the step names."""
        status = self.register.service.get_camera_status(COORDINATOR, self._camera(found["camera"]))
        assert status.state is CameraState(found["state"])

    @_step(Keyword.THEN, r'"(?P<camera>[^"]+)" is (?P<state>Deployed|Registered)')
    def camera_is(self, found: re.Match[str]) -> None:
        """The camera's state is the one the step names."""
        self.camera_state(found)

    @_step(Keyword.THEN, r'"(?P<camera>[^"]+)" is Deployed again at "(?P<station>[^"]+)"')
    def camera_deployed_again(self, found: re.Match[str]) -> None:
        """The camera stands at the station again."""
        status = self.register.service.get_camera_status(COORDINATOR, self._camera(found["camera"]))
        assert (status.state, status.station) == (CameraState.DEPLOYED, found["station"])

    @_step(Keyword.THEN, r'"(?P<camera>[^"]+)" stays Deployed at "(?P<station>[^"]+)"')
    def camera_stays_deployed(self, found: re.Match[str]) -> None:
        """The camera still stands at the station."""
        self.camera_deployed_again(found)

    # V11: a visit typed by hand.

    @_step(
        Keyword.GIVEN,
        r'the revision of the camera "(?P<camera>[^"]+)" of 6 May 2026 at the station '
        r'"(?P<station>[^"]+)" is registered from Epicollect',
    )
    def revision_from_epicollect(self, found: re.Match[str]) -> None:
        """Import from the project a placement of 1 April and the revision of 6 May."""
        visits = (
            (VisitAction.PLACEMENT, typed_time(2026, 4, 1, 9, 0)),
            (VisitAction.REVISION, typed_time(2026, 5, 6, 10, 0)),
        )
        self.register.epicollect.add(
            *(
                visit_entry(number, action, typed, camera=found["camera"], station=found["station"])
                for number, (action, typed) in enumerate(visits, start=1)
            )
        )
        self.register.service.confirm_import(COORDINATOR, confirm_all(self.register, frozenset()))
        self.last = self._deployment_of(found["camera"], found["station"])

    @_step(
        Keyword.GIVEN,
        r'on 16 June 2026 the field team revised "[^"]+" and left its card in, but the entry '
        r"never reached Epicollect",
    )
    def entry_never_arrived(self, found: re.Match[str]) -> None:
        """The project holds no entry of 16 June, so the step arranges nothing."""
        del found

    @_step(
        Keyword.WHEN,
        r'the coordinator adds by hand to the deployment at "[^"]+" a revision on 6 May 2026, '
        r"with the camera on and no card taken out or put in",
    )
    def adds_the_registered_revision(self, found: re.Match[str]) -> None:
        """Add by hand, at another hour, the revision that the entry already registered."""
        del found
        visit = new_visit(VisitAction.REVISION, _local(2026, 5, 6, 15, 0))
        with pytest.raises(VisitAlreadyRegistered) as raised:
            self.register.service.add_visit_by_hand(COORDINATOR, self._last(), visit)
        self.refused = raised.value

    def _visits(self) -> tuple[VisitView, ...]:
        """Give the visits of the deployment that the scenario placed last, as PACHA shows them."""
        return self.register.service.get_deployment(COORDINATOR, self._last()).visits

    @_step(Keyword.THEN, r"PACHA says that revision is already registered")
    def says_already_registered(self, found: re.Match[str]) -> None:
        """PACHA refused the visit, and the deployment shows the revision of 6 May once."""
        del found
        assert isinstance(self.refused, VisitAlreadyRegistered)
        assert [visit.action for visit in self._visits()] == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]

    @_step(Keyword.THEN, r"PACHA saves nothing")
    def saves_no_visit(self, found: re.Match[str]) -> None:
        """No visit of the deployment is typed by hand."""
        del found
        assert not any(visit.added_by_hand for visit in self._visits())

    @_step(
        Keyword.WHEN,
        r"the coordinator adds by hand a revision on 16 June 2026 at 10:00, with the camera on "
        r"and no card taken out or put in",
    )
    def adds_the_missing_revision(self, found: re.Match[str]) -> None:
        """Add by hand the revision that no entry reported."""
        del found
        visit = new_visit(VisitAction.REVISION, _local(2026, 6, 16, 10, 0))
        self.register.service.add_visit_by_hand(COORDINATOR, self._last(), visit)

    @_step(Keyword.THEN, r"PACHA records the visit, marked as added by hand")
    def records_by_hand(self, found: re.Match[str]) -> None:
        """One visit of the three is typed by hand: the revision of 16 June at 10:00."""
        del found
        visits = self._visits()
        (by_hand,) = [visit for visit in visits if visit.added_by_hand]
        assert (len(visits), by_hand.action) == (3, VisitAction.REVISION)
        assert by_hand.moment == _local(2026, 6, 16, 10, 0)

    @_step(Keyword.THEN, r'the deployment stays Active, with "(?P<camera>[^"]+)" Deployed')
    def stays_active(self, found: re.Match[str]) -> None:
        """The deployment is still Active, and its camera is still out."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.state is DeploymentState.ACTIVE
        status = self.register.service.get_camera_status(COORDINATOR, shown.camera)
        assert status.state is CameraState.DEPLOYED

    # main-delete

    @_step(
        Keyword.GIVEN,
        r'the coordinator recorded by mistake the deployment "(?P<name>[^"]+)" of the camera '
        r'"(?P<camera>[^"]+)" at the station "(?P<station>[^"]+)" on 19 October 2026',
    )
    def recorded_by_mistake(self, found: re.Match[str]) -> None:
        """Place the camera at the station on that day, and keep the deployment by its name."""
        placed = self._place(found["camera"], found["station"], _local(2026, 10, 19, 8, 0))
        self.named[found["name"]] = placed

    @_step(Keyword.GIVEN, r'the deployment "(?P<name>[^"]+)" holds no photos or videos')
    def holds_no_media(self, found: re.Match[str]) -> None:
        """The world's Media holds nothing of the deployment until a step gives it."""
        assert self.register.media.media_count(self.named[found["name"]]) == 0

    @_step(Keyword.WHEN, r'the coordinator deletes the deployment "(?P<name>[^"]+)"')
    def deletes_named(self, found: re.Match[str]) -> None:
        """Delete the deployment by its name."""
        self._delete(self.named[found["name"]])

    @_step(Keyword.THEN, r'PACHA shows "(?P<name>[^"]+)" removed from the lists')
    def named_removed(self, found: re.Match[str]) -> None:
        """No list holds the deployment any more."""
        listed = self.register.service.list_deployments(COORDINATOR, self._filter())
        assert self.named[found["name"]] not in [x.deployment for x in listed]

    @_step(Keyword.THEN, r'"(?P<name>[^"]+)" stays in the history and can be restored')
    def named_restorable(self, found: re.Match[str]) -> None:
        """The deleted deployments hold it."""
        offers = self.register.service.list_deleted_deployments(COORDINATOR)
        assert self.named[found["name"]] in [x.deployment.deployment for x in offers]

    # main-list

    @_step(
        Keyword.GIVEN,
        r'the survey "(?P<survey>[^"]+)" holds the deployments of the cameras '
        r'"(?P<first>[^"]+)" at "(?P<first_station>[^"]+)" and "(?P<second>[^"]+)" at '
        r'"(?P<second_station>[^"]+)"',
    )
    def survey_holds_two(self, found: re.Match[str]) -> None:
        """Place the two cameras at their stations in the survey."""
        self._place(found["first"], found["first_station"], _local(2026, 5, 15), position=_FAR_AWAY)
        self._place(
            found["second"], found["second_station"], _local(2026, 5, 15), position=_FAR_AWAY
        )

    def _survey_list(self, person: PersonId, name: str) -> list[DeploymentSummary]:
        wanted = self._filter(survey=self._survey_of(name))
        found = self.register.service.list_deployments(person, wanted)
        return list(found)

    @_step(Keyword.WHEN, r'the coordinator asks for the deployments of "(?P<name>[^"]+)"')
    def coordinator_asks(self, found: re.Match[str]) -> None:
        """Read the survey's deployments as a coordinator."""
        self.read = self._survey_list(COORDINATOR, found["name"])

    @_step(Keyword.WHEN, r'an expert asks for the deployments of "(?P<name>[^"]+)"')
    def expert_asks(self, found: re.Match[str]) -> None:
        """Read the survey's deployments as an expert."""
        self.read = self._survey_list(EXPERT, found["name"])

    @_step(
        Keyword.THEN, r"PACHA lists each with its place, its period, its state and its trap-nights"
    )
    def lists_each(self, found: re.Match[str]) -> None:
        """Each deployment shows its exact place, its start, its state and its nights."""
        del found
        listed = self._survey_list(COORDINATOR, "Monitoring 2026")
        assert [x.place.code for x in listed if x.place] == ["ST03", "ST04"]
        assert all(x.place and x.place.exact_coordinates for x in listed)
        assert all(x.state is DeploymentState.ACTIVE and x.trap_nights for x in listed)

    @_step(
        Keyword.THEN,
        r"the expert sees the list read-only, with each station's code and generalised position",
    )
    def expert_sees_codes(self, found: re.Match[str]) -> None:
        """An expert reads each station's code and generalised position."""
        del found
        listed = self._survey_list(EXPERT, "Monitoring 2026")
        assert [x.place.code for x in listed if x.place] == ["ST03", "ST04"]
        assert all(x.place and x.place.generalised_position for x in listed)

    @_step(Keyword.THEN, r"the expert sees neither coordinates nor the field team's names")
    def expert_sees_no_coordinates(self, found: re.Match[str]) -> None:
        """An expert reads no exact coordinates and no location name."""
        del found
        for item in self._survey_list(EXPERT, "Monitoring 2026"):
            assert item.place is not None
            assert (item.place.exact_coordinates, item.place.location_name) == (None, None)

    # V10 and E13: the deleted deployments and their restore.

    @_step(
        Keyword.GIVEN,
        r'the coordinator deleted by mistake the deployment of the camera "(?P<camera>[^"]+)" at '
        r'the station "(?P<station>[^"]+)" on the morning of 19 October 2026',
    )
    def deleted_by_mistake(self, found: re.Match[str]) -> None:
        """Place the camera on 15 May, and delete the deployment."""
        deployment = self._place(found["camera"], found["station"], _local(2026, 5, 15))
        self._delete(deployment)

    @_step(Keyword.GIVEN, r"its 1,230 photos and videos stopped counting")
    def media_stopped_counting(self, found: re.Match[str]) -> None:
        """Media holds 1,230 photos and videos of the deployment."""
        del found
        self.register.media.counts[self._last()] = 1230

    def _last(self) -> DeploymentId:
        """Give the deployment that the scenario placed last."""
        assert self.last is not None  # A Given step of every flow places one first.
        return self.last

    @_step(Keyword.WHEN, r"the coordinator asks for the deleted deployments")
    def asks_for_deleted(self, found: re.Match[str]) -> None:
        """Read the deployments that can be restored."""
        del found
        self.read = self.register.service.list_deleted_deployments(COORDINATOR)

    @_step(
        Keyword.THEN, r"PACHA lists that deployment without a mark that restoring it needs a fix"
    )
    def lists_without_a_mark(self, found: re.Match[str]) -> None:
        """The deleted deployment shows no mark, and no conflict stands in its way."""
        del found
        offers = self.register.service.list_deleted_deployments(COORDINATOR)
        conflicts = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._last()
        )
        assert [(x.deployment.deployment, x.needs_fix) for x in offers] == [(self._last(), False)]
        assert not conflicts

    @_step(Keyword.WHEN, r"the coordinator restores it that afternoon")
    def restores_it(self, found: re.Match[str]) -> None:
        """Restore the deployment with no fix."""
        del found
        self.register.service.restore_deployment(COORDINATOR, self._last(), None)

    @_step(Keyword.THEN, r"PACHA finds no conflict")
    def finds_no_conflict(self, found: re.Match[str]) -> None:
        """The restore went through without a fix, which it refuses while a conflict stands."""
        del found
        status = self.register.service.get_deployment_status(COORDINATOR, self._last())
        assert not status.deleted
        assert not self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._last()
        )

    @_step(Keyword.THEN, r"PACHA shows it back in the lists, Active as it was")
    def back_active(self, found: re.Match[str]) -> None:
        """The restored deployment is Active."""
        del found
        outcome = self.register.service.get_restore_outcome(COORDINATOR, self._last())
        assert outcome.deployment.state is DeploymentState.ACTIVE

    @_step(Keyword.THEN, r"its media and observations count again in analyses and exports")
    def media_count_again(self, found: re.Match[str]) -> None:
        """The restored deployment holds its media again."""
        del found
        outcome = self.register.service.get_restore_outcome(COORDINATOR, self._last())
        assert outcome.deployment.media_count == 1230

    @_step(Keyword.WHEN, r"the coordinator records a period without work in it")
    def records_a_period(self, found: re.Match[str]) -> None:
        """Record seven nights without work in the restored deployment."""
        del found
        self.register.service.record_period_without_work(
            COORDINATOR,
            self._last(),
            Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27)),
            None,
            warning_confirmed=False,
        )

    @_step(Keyword.WHEN, r"the coordinator tries to undo the restore")
    def tries_to_undo(self, found: re.Match[str]) -> None:
        """Try the undo, which a record made since blocks."""
        del found
        try:
            self.register.service.undo_deployment_restore(COORDINATOR, self._last())
        except RestoreUndoBlocked as refusal:
            self.refused = refusal

    @_step(Keyword.THEN, r"PACHA says what blocks the undo")
    def says_what_blocks(self, found: re.Match[str]) -> None:
        """The refusal and the outcome name the period without work."""
        del found
        outcome = self.register.service.get_restore_outcome(COORDINATOR, self._last())
        assert isinstance(self.refused, RestoreUndoBlocked)
        assert [x.value for x in outcome.undo_blocked_by] == ["PeriodWithoutWorkRecorded"]

    @_step(
        Keyword.GIVEN,
        r'on 6 October 2026 the coordinator deleted the deployment of "(?P<camera>[^"]+)" at the '
        r'station "(?P<station>[^"]+)", Active since 8 January 2026',
    )
    def deleted_on_6_october(self, found: re.Match[str]) -> None:
        """Place the camera on 8 January, and delete the deployment."""
        deployment = self._place(found["camera"], found["station"], _local(2026, 1, 8))
        self._delete(deployment)

    @_step(
        Keyword.GIVEN,
        r'the field team took "(?P<camera>[^"]+)" down that day, and on 10 October 2026 it went '
        r'out to the station "(?P<station>[^"]+)"',
    )
    def went_out_elsewhere(self, found: re.Match[str]) -> None:
        """Place the camera at the other station on 10 October."""
        self._place(found["camera"], found["station"], _local(2026, 10, 10), position=_NEW_VALLEY)

    def _deleted_at(self, camera: str, station: str) -> DeploymentId:
        return self.named[f"{camera}@{station}"]

    @_step(
        Keyword.WHEN,
        r'the coordinator restores the deployment at "(?P<station>[^"]+)" on 19 October 2026',
    )
    def restores_at(self, found: re.Match[str]) -> None:
        """Ask what stands in the way of the restore."""
        self.read = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._first_at(found["station"])
        )

    def _first_at(self, station: str) -> DeploymentId:
        """Give the first deployment that a step placed at the station."""
        return next(v for k, v in self.named.items() if k.endswith(f"@{station}"))

    @_step(
        Keyword.THEN,
        r'PACHA says that "(?P<camera>[^"]+)" is Deployed at "(?P<station>[^"]+)" since '
        r"10 October 2026, so the deployment cannot come back Active",
    )
    def camera_went_elsewhere(self, found: re.Match[str]) -> None:
        """The camera conflict names where the camera stands and since when."""
        conflicts = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._first_at("ST18")
        )
        first = conflicts[0]
        assert first.kind is RestoreConflictKind.CAMERA_UNAVAILABLE
        assert first.camera_status is not None
        assert (first.camera_status.state, first.camera_status.station) == (
            CameraState.DEPLOYED,
            found["station"],
        )
        assert first.camera_status.since == dt.date(2026, 10, 10)

    @_step(Keyword.THEN, r'PACHA proposes to end the deployment at "ST18" before then')
    def proposes_an_end(self, found: re.Match[str]) -> None:
        """The proposed fix ends the deployment where the camera went out again."""
        del found
        conflicts = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._first_at("ST18")
        )
        assert conflicts[0].proposed_fix is not None
        assert conflicts[0].proposed_fix.ended_at == _local(2026, 10, 10)

    @_step(
        Keyword.WHEN,
        r"the coordinator gives its end, 6 October 2026, retrieved and working, and confirms",
    )
    def gives_its_end(self, found: re.Match[str]) -> None:
        """Restore the deployment ended on 6 October."""
        del found
        fixes = RestoreFixes(
            ended_at=_local(2026, 10, 6),
            retrieval_result=RetrievalResult.RETRIEVED_WORKING,
            new_readable_code=None,
        )
        self.register.service.restore_deployment(COORDINATOR, self._first_at("ST18"), fixes)

    @_step(
        Keyword.THEN,
        r'PACHA shows the deployment at "(?P<station>[^"]+)" back in the lists, '
        r"(?P<state>Active|Ended)",
    )
    def back_in_the_lists(self, found: re.Match[str]) -> None:
        """The restored deployment has the state that the step names."""
        outcome = self.register.service.get_restore_outcome(
            COORDINATOR, self._first_at(found["station"])
        )
        assert outcome.deployment.state is DeploymentState(found["state"])

    @_step(Keyword.THEN, r"its media count again")
    def its_media_count_again(self, found: re.Match[str]) -> None:
        """The restored deployment reads Media's count again."""
        del found
        deployment = self._first_at("ST18")
        outcome = self.register.service.get_restore_outcome(COORDINATOR, deployment)
        assert outcome.deployment.media_count == self.register.media.media_count(deployment)

    @_step(
        Keyword.THEN,
        r"the coordinator can undo the restore until something recorded since depends on it",
    )
    def can_undo(self, found: re.Match[str]) -> None:
        """Nothing recorded since depends on the restore yet."""
        del found
        outcome = self.register.service.get_restore_outcome(COORDINATOR, self._first_at("ST18"))
        assert outcome.undo_available

    @_step(
        Keyword.GIVEN,
        r'the coordinator deleted the Active deployment of the camera "(?P<camera>[^"]+)" at the '
        r'station "(?P<station>[^"]+)", and "(?P=camera)" has had no event since',
    )
    def deleted_active(self, found: re.Match[str]) -> None:
        """Place the camera on 8 January, and delete the deployment."""
        deployment = self._place(found["camera"], found["station"], _local(2026, 1, 8))
        self._delete(deployment)

    @_step(
        Keyword.GIVEN, r"another deployment recorded since uses the identifier of that deployment"
    )
    def another_uses_the_identifier(self, found: re.Match[str]) -> None:
        """Record another camera's deployment under the deleted one's code, as another computer."""
        del found
        deleted = self._first_at("ST17")
        (row,) = self.register.rows(DeploymentRow, DeploymentRow.id == str(deleted))
        with self.register.own.bound():
            kept = entity_of(Deployment, row)
        other = dataclasses.replace(
            kept,
            id=DeploymentId(uuid.uuid4()),
            camera=self._camera("PF 1704"),
            deleted_at=None,
            record=None,
        )
        RecordWriter(self.register.outbox, self.register.clock, KEY, self.register.own).append(
            COORDINATOR, other
        )

    @_step(Keyword.WHEN, r'the coordinator restores the deployment at "ST17"')
    def restores_at_st17(self, found: re.Match[str]) -> None:
        """Ask what stands in the way of the restore."""
        del found
        self.read = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._first_at("ST17")
        )

    @_step(
        Keyword.THEN,
        r"PACHA names the identifier as the only conflict and proposes another identifier",
    )
    def names_the_identifier(self, found: re.Match[str]) -> None:
        """The code is the only conflict, with a free code as its fix."""
        del found
        conflicts = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, self._first_at("ST17")
        )
        assert [x.kind for x in conflicts] == [RestoreConflictKind.IDENTIFIER_TAKEN]
        assert conflicts[0].proposed_fix is not None
        assert conflicts[0].proposed_fix.new_readable_code

    @_step(Keyword.WHEN, r"the coordinator accepts the identifier and confirms")
    def accepts_the_identifier(self, found: re.Match[str]) -> None:
        """Restore the deployment with the proposed code."""
        del found
        deployment = self._first_at("ST17")
        (conflict,) = self.register.service.list_deployment_restore_conflicts(
            COORDINATOR, deployment
        )
        self.register.service.restore_deployment(COORDINATOR, deployment, conflict.proposed_fix)

    # V17: a wrong replacement.

    @_step(
        Keyword.GIVEN,
        r'the coordinator recorded by mistake that "(?P<new>[^"]+)" replaced "(?P<old>[^"]+)" at '
        r'the station "(?P<station>[^"]+)", which ended the deployment of "(?P=old)" that day',
    )
    def recorded_a_replacement(self, found: re.Match[str]) -> None:
        """Place the old camera on 15 May, and record a swap that brings the new one today."""
        old = self._place(found["old"], found["station"], _local(2026, 5, 15))
        moment = _local(2026, 10, 19, 9, 0)
        brought = self._camera(found["new"])
        swap = new_visit(VisitAction.SWAP, moment, camera_brought=brought)
        self.register.service.add_visit_by_hand(COORDINATOR, old, swap)
        self.named[f"{found['new']}@{found['station']}"] = self._deployment_of(
            found["new"], found["station"]
        )

    @_step(Keyword.GIVEN, r'"(?P<camera>[^"]+)" has had no event since that swap')
    def no_event_since(self, found: re.Match[str]) -> None:
        """The scenario records no event of the replaced camera."""
        status = self.register.service.get_camera_status(COORDINATOR, self._camera(found["camera"]))
        assert status.state is CameraState.REGISTERED

    @_step(
        Keyword.GIVEN,
        r'the deployment of "(?P<camera>[^"]+)" at "(?P<station>[^"]+)" holds no photos or videos',
    )
    def deployment_holds_no_media(self, found: re.Match[str]) -> None:
        """Media holds nothing of that deployment."""
        deployment = self._deployment_of(found["camera"], found["station"])
        assert self.register.media.media_count(deployment) == 0

    @_step(
        Keyword.GIVEN, r'"(?P<camera>[^"]+)" has since gone out to the station "(?P<station>[^"]+)"'
    )
    def has_gone_out(self, found: re.Match[str]) -> None:
        """Place the replaced camera at another station, later the same day."""
        self._place(
            found["camera"], found["station"], _local(2026, 10, 19, 9, 30), position=_NEARBY
        )

    @_step(
        Keyword.WHEN,
        r'the coordinator deletes the deployment of "(?P<camera>[^"]+)" at "(?P<station>[^"]+)"',
    )
    def asks_to_delete(self, found: re.Match[str]) -> None:
        """Ask whether the deletion offers to reopen the deployment that it replaced."""
        deployment = self._deployment_of(found["camera"], found["station"])
        self.named["selected"] = deployment
        self.read = self.register.service.get_reopen_offer(COORDINATOR, deployment)

    @_step(
        Keyword.THEN,
        r"PACHA says which deployment it replaced and offers, in one sentence, to reopen it and "
        r'return "(?P<camera>[^"]+)" to Deployed',
    )
    def offers_to_reopen(self, found: re.Match[str]) -> None:
        """The offer stands and names the replaced camera's deployment."""
        offer = self.register.service.get_reopen_offer(COORDINATOR, self.named["selected"])
        assert offer.offer_available
        assert offer.replaced_deployment is not None
        assert offer.replaced_deployment.camera == self._camera(found["camera"])

    @_step(Keyword.WHEN, r"the coordinator accepts the offer")
    def accepts_the_offer(self, found: re.Match[str]) -> None:
        """Delete the deployment and reopen the one it replaced."""
        del found
        self._delete(self.named["selected"], reopen=True)

    @_step(
        Keyword.THEN,
        r'PACHA shows the deployment of "(?P<camera>[^"]+)" removed and "(?P=camera)" Registered',
    )
    def removed_and_registered(self, found: re.Match[str]) -> None:
        """The camera's deployment leaves the lists and the camera is Registered."""
        assert not self._listed(COORDINATOR, found["camera"])
        status = self.register.service.get_camera_status(COORDINATOR, self._camera(found["camera"]))
        assert status.state is CameraState.REGISTERED

    @_step(
        Keyword.THEN,
        r'the deployment of "(?P<camera>[^"]+)" at "(?P<station>[^"]+)" is Active again',
    )
    def active_again(self, found: re.Match[str]) -> None:
        """The reopened deployment is Active."""
        shown = self.register.service.get_deployment(
            COORDINATOR, self._deployment_of(found["camera"], found["station"])
        )
        assert shown.state is DeploymentState.ACTIVE

    @_step(Keyword.THEN, r'PACHA says that "(?P<camera>[^"]+)" is Deployed at "(?P<station>[^"]+)"')
    def says_deployed_at(self, found: re.Match[str]) -> None:
        """The offer names where the replaced camera stands now."""
        offer = self.register.service.get_reopen_offer(COORDINATOR, self.named["selected"])
        status = offer.replaced_camera_status
        assert status is not None
        assert (status.state, status.station) == (CameraState.DEPLOYED, found["station"])

    @_step(
        Keyword.THEN,
        r'PACHA makes no offer to reopen the deployment of "(?P<camera>[^"]+)" at '
        r'"(?P<station>[^"]+)"',
    )
    def makes_no_offer(self, found: re.Match[str]) -> None:
        """The offer is withdrawn."""
        del found
        offer = self.register.service.get_reopen_offer(COORDINATOR, self.named["selected"])
        assert not offer.offer_available

    @_step(Keyword.WHEN, r"the coordinator deletes without the offer")
    def deletes_without_the_offer(self, found: re.Match[str]) -> None:
        """Delete the deployment and leave the other one as it is."""
        del found
        self._delete(self.named["selected"])

    @_step(Keyword.THEN, r'PACHA shows the deployment of "(?P<camera>[^"]+)" removed')
    def camera_removed(self, found: re.Match[str]) -> None:
        """The camera's deployment is out of the lists."""
        assert not self._listed(COORDINATOR, found["camera"])

    # E1: a camera that is not free.

    @_step(
        Keyword.GIVEN,
        r'the camera "(?P<camera>[^"]+)" has been Deployed at the station "(?P<station>[^"]+)" '
        r"since 15 May 2026",
    )
    def has_been_deployed(self, found: re.Match[str]) -> None:
        """Place the camera at the station on 15 May."""
        self._place(found["camera"], found["station"], _local(2026, 5, 15))

    @_step(Keyword.GIVEN, r'the cameras "(?P<first>[^"]+)" and "(?P<second>[^"]+)" are Registered')
    def two_cameras_registered(self, found: re.Match[str]) -> None:
        """Register both cameras."""
        self._camera(found["first"])
        self._camera(found["second"])

    @_step(
        Keyword.WHEN,
        r'the coordinator records a deployment at the station "(?P<station>[^"]+)" with the camera '
        r'"(?P<camera>[^"]+)"',
    )
    def records_with_a_busy_camera(self, found: re.Match[str]) -> None:
        """Try to place the camera, which stands elsewhere, and keep the refusal."""
        try:
            self._place(found["camera"], found["station"], _local(2026, 10, 19, 8, 0))
        except CameraNotAvailable as refusal:
            self.refused = refusal

    @_step(
        Keyword.THEN,
        r'PACHA says that "(?P<camera>[^"]+)" is Deployed at "(?P<station>[^"]+)" since '
        r"15 May 2026",
    )
    def says_busy(self, found: re.Match[str]) -> None:
        """The camera's status names where it stands and since when."""
        assert isinstance(self.refused, CameraNotAvailable)
        status = self.register.service.get_camera_status(COORDINATOR, self._camera(found["camera"]))
        assert (status.state, status.station, status.since) == (
            CameraState.DEPLOYED,
            found["station"],
            dt.date(2026, 5, 15),
        )
        self.refused = None

    @_step(Keyword.WHEN, r'the coordinator chooses "(?P<camera>[^"]+)" instead')
    def chooses_instead(self, found: re.Match[str]) -> None:
        """Place the other camera at the station."""
        self._place(found["camera"], "ST13", _local(2026, 10, 19, 8, 0))

    @_step(Keyword.THEN, r'the deployment at "(?P<station>[^"]+)" names "(?P<camera>[^"]+)"')
    def names_the_camera(self, found: re.Match[str]) -> None:
        """The deployment at the station holds the camera that was chosen."""
        deployment = self._deployment_of(found["camera"], found["station"])
        shown = self.register.service.get_deployment(COORDINATOR, deployment)
        assert shown.camera == self._camera(found["camera"])

    @_step(
        Keyword.WHEN,
        r'the coordinator records by hand a swap at "(?P<station>[^"]+)" that brings '
        r'"(?P<camera>[^"]+)"',
    )
    def swap_with_a_busy_camera(self, found: re.Match[str]) -> None:
        """Try a swap that brings a camera that stands elsewhere, and keep the refusal."""
        deployment = self._deployment_of("CAM 207", found["station"])
        swap = new_visit(
            VisitAction.SWAP,
            _local(2026, 10, 19, 9, 0),
            camera_brought=self._camera(found["camera"]),
        )
        try:
            self.register.service.add_visit_by_hand(COORDINATOR, deployment, swap)
        except CameraNotAvailable as refusal:
            self.refused = refusal

    @_step(
        Keyword.WHEN,
        r'the coordinator names "(?P<camera>[^"]+)" as the camera the swap brings',
    )
    def names_the_swap_camera(self, found: re.Match[str]) -> None:
        """Record the swap with a camera that is free."""
        deployment = self._deployment_of("CAM 207", "ST13")
        swap = new_visit(
            VisitAction.SWAP,
            _local(2026, 10, 19, 9, 0),
            camera_brought=self._camera(found["camera"]),
        )
        self.register.service.add_visit_by_hand(COORDINATOR, deployment, swap)

    @_step(Keyword.THEN, r'the swap brings "(?P<camera>[^"]+)"')
    def swap_brings(self, found: re.Match[str]) -> None:
        """The deployment that the swap started names the camera it brought."""
        shown = self.register.service.get_deployment(
            COORDINATOR, self._deployment_of(found["camera"], "ST13")
        )
        assert shown.camera == self._camera(found["camera"])

    # E2: dates that clash.

    @_step(
        Keyword.GIVEN,
        r'the camera "(?P<camera>[^"]+)" had a deployment at the station "(?P<station>[^"]+)" from '
        r"20 October 2025 to 20 January 2026",
    )
    def had_a_deployment(self, found: re.Match[str]) -> None:
        """Place the camera on 20 October 2025, and end its deployment on 20 January 2026."""
        started = _local(2025, 10, 20)
        survey = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
        self.register.survey("Monitoring 2025", survey)
        deployment = self._place(
            found["camera"],
            found["station"],
            started,
            survey="Monitoring 2025",
            warnings=frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS}),
        )
        retrieval = new_visit(VisitAction.RETRIEVAL, _local(2026, 1, 20))
        self.register.service.add_visit_by_hand(COORDINATOR, deployment, retrieval)

    @_step(
        Keyword.WHEN,
        r'the coordinator records "(?P<camera>[^"]+)" at the station "(?P<station>[^"]+)" from '
        r'1 October 2025, in the survey "Monitoring 2025"',
    )
    def records_overlapping(self, found: re.Match[str]) -> None:
        """Try a start that overlaps the camera's earlier deployment, and keep the refusal."""
        try:
            self._place(
                found["camera"],
                found["station"],
                _local(2025, 10, 1),
                survey="Monitoring 2025",
                warnings=frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS}),
            )
        except DatesConflict as refusal:
            self.refused = refusal

    @_step(
        Keyword.THEN,
        r'PACHA says that this start overlaps the deployment of "(?P<camera>[^"]+)" at '
        r'"(?P<station>[^"]+)", from 20 October 2025 to 20 January 2026',
    )
    def says_the_overlap(self, found: re.Match[str]) -> None:
        """The conflict names the deployment that the start overlaps, with its dates."""
        assert isinstance(self.refused, DatesConflict)
        dates = DatesToCheck(
            camera=self._camera(found["camera"]),
            deployment=None,
            start=_local(2025, 10, 1),
            end=None,
            visit_moment=None,
        )
        (conflict,) = self.register.service.list_date_conflicts(COORDINATOR, dates)
        assert conflict.kind is DateConflictKind.OVERLAPS_OTHER_DEPLOYMENT
        assert conflict.conflicting_deployment is not None
        assert (conflict.conflicting_deployment.start, conflict.conflicting_deployment.end) == (
            _local(2025, 10, 20),
            _local(2026, 1, 20),
        )

    @_step(
        Keyword.WHEN,
        r"the coordinator changes the start to 15 October 2026 and the survey to "
        r'"Monitoring 2026"',
    )
    def changes_the_start(self, found: re.Match[str]) -> None:
        """Place the camera at the station on 15 October 2026."""
        del found
        self._place("CAM 217", "ST03", _local(2026, 10, 15))

    @_step(
        Keyword.THEN, r'PACHA records the deployment of "(?P<camera>[^"]+)" at "(?P<station>[^"]+)"'
    )
    def records_the_deployment(self, found: re.Match[str]) -> None:
        """The deployment exists at the station."""
        deployment = self._deployment_of(found["camera"], found["station"])
        shown = self.register.service.get_deployment(COORDINATOR, deployment)
        assert shown.place.code == found["station"]

    @_step(
        Keyword.WHEN,
        r"the coordinator adds by hand on 20 October 2026 a revision of that deployment dated "
        r"16 October 2025",
    )
    def adds_a_revision_before(self, found: re.Match[str]) -> None:
        """Try a revision before the placement, and keep the refusal."""
        del found
        deployment = self._deployment_of("CAM 217", "ST03")
        try:
            self.register.service.add_visit_by_hand(
                COORDINATOR, deployment, new_visit(VisitAction.REVISION, _local(2025, 10, 16))
            )
        except DatesConflict as refusal:
            self.refused = refusal

    @_step(Keyword.THEN, r"PACHA says that the date falls before the deployment's placement")
    def says_before_the_placement(self, found: re.Match[str]) -> None:
        """The conflict names a visit before the placement."""
        del found
        assert isinstance(self.refused, DatesConflict)
        dates = DatesToCheck(
            camera=self._camera("CAM 217"),
            deployment=self._deployment_of("CAM 217", "ST03"),
            start=None,
            end=None,
            visit_moment=_local(2025, 10, 16),
        )
        found_kinds = [
            x.kind for x in self.register.service.list_date_conflicts(COORDINATOR, dates)
        ]
        assert found_kinds == [DateConflictKind.VISIT_BEFORE_PLACEMENT]

    @_step(Keyword.WHEN, r"the coordinator corrects the date to 16 October 2026")
    def corrects_the_date(self, found: re.Match[str]) -> None:
        """Record the revision on 16 October 2026."""
        del found
        deployment = self._deployment_of("CAM 217", "ST03")
        self.register.service.add_visit_by_hand(
            COORDINATOR, deployment, new_visit(VisitAction.REVISION, _local(2026, 10, 16))
        )

    @_step(Keyword.THEN, r"PACHA records the revision")
    def records_the_revision(self, found: re.Match[str]) -> None:
        """The deployment holds the revision."""
        del found
        shown = self.register.service.get_deployment(
            COORDINATOR, self._deployment_of("CAM 217", "ST03")
        )
        assert [x.action for x in shown.visits] == [VisitAction.PLACEMENT, VisitAction.REVISION]

    # E3: a deployment that holds media.

    @_step(
        Keyword.GIVEN,
        r'the deployment of the camera "(?P<camera>[^"]+)" at the station "(?P<station>[^"]+)" '
        r"holds 1,230 photos and videos and 2,460 answers",
    )
    def holds_media_and_answers(self, found: re.Match[str]) -> None:
        """Place the camera on 15 May, and give the deployment its media and answers."""
        deployment = self._place(found["camera"], found["station"], _local(2026, 5, 15))
        media, work = self.register.media, self.register.work
        media.photos[deployment], media.videos[deployment] = 1000, 230
        media.counts[deployment] = 1230
        work.answers[deployment] = 2460

    @_step(
        Keyword.GIVEN,
        r'the open batches "(?P<first>[^"]+)" and "(?P<second>[^"]+)" hold 21 and 14 of its '
        r"sequences",
    )
    def batches_hold(self, found: re.Match[str]) -> None:
        """Give the deployment two open batches that hold its sequences."""
        self.register.work.holds[self._last()] = [
            OpenBatchHold(batch=BatchCode(found["first"]), sequence_count=21),
            OpenBatchHold(batch=BatchCode(found["second"]), sequence_count=14),
        ]

    @_step(
        Keyword.WHEN, r"the coordinator deletes that deployment on the morning of 19 October 2026"
    )
    def asks_the_warning(self, found: re.Match[str]) -> None:
        """Read what the deletion would stop counting."""
        del found
        self.read = self.register.service.get_deployment_deletion_warning(COORDINATOR, self._last())

    def _warning(self) -> DeploymentDeletionWarning:
        return self.register.service.get_deployment_deletion_warning(COORDINATOR, self._last())

    @_step(Keyword.THEN, r"PACHA warns that it holds 1,230 photos and videos and 2,460 answers")
    def warns_of_the_counts(self, found: re.Match[str]) -> None:
        """The warning counts the photos, the videos and the answers."""
        del found
        warning = self._warning()
        assert (warning.photo_count + warning.video_count, warning.answer_count) == (1230, 2460)

    @_step(
        Keyword.THEN,
        r'PACHA warns that "(?P<first>[^"]+)" and "(?P<second>[^"]+)" hold 21 and 14 of its '
        r"sequences, which stay there",
    )
    def warns_of_the_batches(self, found: re.Match[str]) -> None:
        """The warning names each open batch and how many sequences it holds."""
        holds = [(x.batch, x.sequence_count) for x in self._warning().open_batch_holds]
        assert holds == [(found["first"], 21), (found["second"], 14)]

    @_step(
        Keyword.THEN,
        r"PACHA says that (?:answers given meanwhile count for the consensus rule at once, and "
        r"only "
        r"analyses and exports wait for the restore|media of another deployment are moved there "
        r"through Import media)",
    )
    def says_what_stays(self, found: re.Match[str]) -> None:
        """The screen's two fixed sentences rest on the warning that the query gives."""
        del found
        assert self._warning().open_batch_holds

    @_step(Keyword.WHEN, r"the coordinator confirms")
    def confirms_the_deletion(self, found: re.Match[str]) -> None:
        """Delete the deployment with the warning confirmed."""
        del found
        self._delete(self._last(), confirmed=True)

    @_step(Keyword.THEN, r"PACHA shows the deployment removed")
    def deployment_removed(self, found: re.Match[str]) -> None:
        """No list holds the deployment any more."""
        del found
        listed = self.register.service.list_deployments(COORDINATOR, self._filter())
        assert self._last() not in [x.deployment for x in listed]

    # E4: coordinates that look wrong or far.

    @_step(Keyword.GIVEN, r'the survey "(?P<survey>[^"]+)" holds other deployments')
    def survey_holds_others(self, found: re.Match[str]) -> None:
        """Place two cameras at stations in the survey, at the survey's usual place."""
        del found
        self._place("CAM 201", "ST03", _local(2026, 5, 15), position=_FAR_AWAY)
        self._place("CAM 202", "ST04", _local(2026, 5, 15), position=_FAR_AWAY)

    def _problems(self, position: Position) -> list[CoordinateProblem]:
        surveys = {self._survey_of("Monitoring 2026")}
        return self.register.service.list_coordinate_problems(COORDINATOR, position, surveys)

    @_step(
        Keyword.WHEN,
        r'the coordinator records "CAM 207" at the new station "ST22" in "Monitoring 2026" and '
        r"types the longitude without its minus sign",
    )
    def types_without_the_sign(self, found: re.Match[str]) -> None:
        """Check the typed position against the survey's deployments."""
        del found
        self.read = self._problems(_WITHOUT_ITS_SIGN)

    @_step(Keyword.THEN, r"PACHA says that the longitude looks wrong")
    def longitude_looks_wrong(self, found: re.Match[str]) -> None:
        """The position stands far from the others."""
        del found
        (problem,) = self._problems(_WITHOUT_ITS_SIGN)
        assert problem.kind is CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS

    @_step(
        Keyword.THEN,
        r'PACHA says it puts "ST22" 17,465 km from the other deployments of its surveys',
    )
    def says_the_distance(self, found: re.Match[str]) -> None:
        """The distance to the nearest other deployment is 17,465 km."""
        del found
        (problem,) = self._problems(_WITHOUT_ITS_SIGN)
        assert problem.distance is not None
        assert round(problem.distance) == 17465

    @_step(Keyword.WHEN, r"the coordinator adds the sign and saves")
    def adds_the_sign(self, found: re.Match[str]) -> None:
        """Place CAM 207 at ST22 with the corrected longitude."""
        del found
        self._place("CAM 207", "ST22", _local(2026, 10, 19, 8, 0), position=_FAR_AWAY)

    @_step(Keyword.THEN, r'PACHA records the deployment at "(?P<station>[^"]+)"')
    def records_at(self, found: re.Match[str]) -> None:
        """The station holds a deployment, as the register shows it."""
        deployment = self._first_at(found["station"])
        shown = self.register.service.get_deployment(COORDINATOR, deployment)
        assert shown.place.code == found["station"]

    @_step(
        Keyword.WHEN,
        r'the coordinator records "CAM 216" at the new station "ST24" in "Monitoring 2026", in a '
        r"new valley farther from the other deployments than the organisation's setting",
    )
    def types_a_far_valley(self, found: re.Match[str]) -> None:
        """Check the typed position against the survey's deployments."""
        del found
        self.read = self._problems(_NEW_VALLEY)

    @_step(
        Keyword.THEN,
        r'PACHA warns that "ST24" stands farther from the other deployments of its surveys than '
        r"the organisation's setting, and gives the distance",
    )
    def warns_of_the_far_valley(self, found: re.Match[str]) -> None:
        """The position stands farther than the setting, and the problem gives the distance."""
        del found
        (problem,) = self._problems(_NEW_VALLEY)
        assert problem.kind is CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS
        assert problem.distance is not None
        assert problem.distance > FAR_FROM_OTHER_DEPLOYMENTS_KM

    @_step(Keyword.WHEN, r"the coordinator confirms the value as it is")
    def confirms_the_value(self, found: re.Match[str]) -> None:
        """Place CAM 216 at ST24 with the far position confirmed."""
        del found
        self._place(
            "CAM 216",
            "ST24",
            _local(2026, 10, 19, 8, 0),
            position=_NEW_VALLEY,
            warnings=frozenset({DeploymentWarning.FAR_COORDINATES}),
        )

    @_step(Keyword.THEN, r'PACHA records the deployment at "ST24" with that value')
    def records_with_that_value(self, found: re.Match[str]) -> None:
        """The station keeps the position that the coordinator confirmed."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._first_at("ST24"))
        assert shown.place.exact_coordinates == _NEW_VALLEY

    # E5: nights outside every survey.

    @_step(Keyword.GIVEN, r'the survey "(?P<name>[^"]+)" starts on 12 January 2026')
    def survey_starts_in_january(self, found: re.Match[str]) -> None:
        """Create the survey from 12 January to the end of 2026."""
        period = Period(start=dt.date(2026, 1, 12), end=dt.date(2026, 12, 31))
        self.register.survey(found["name"], period)

    @_step(
        Keyword.WHEN,
        r'the coordinator records the camera "(?P<camera>[^"]+)" at the station '
        r'"(?P<station>[^"]+)" from 8 January 2026, in "(?P<survey>[^"]+)"',
    )
    def records_before_the_survey(self, found: re.Match[str]) -> None:
        """Check the start against the survey's period."""
        self._camera(found["camera"])
        self.read = self.register.service.get_survey_period_check(
            COORDINATOR, _local(2026, 1, 8), None, {self._survey_of(found["survey"])}
        )

    def _period_check(self) -> SurveyPeriodCheck:
        return self.register.service.get_survey_period_check(
            COORDINATOR, _local(2026, 1, 8), None, {self._survey_of("Monitoring 2026")}
        )

    @_step(
        Keyword.THEN,
        r"PACHA warns that 4 nights, 8 to 11 January 2026, fall outside all its surveys and count "
        r"in none",
    )
    def warns_of_the_nights(self, found: re.Match[str]) -> None:
        """Four nights fall before the survey starts."""
        del found
        assert self._period_check().nights_outside_all_surveys == 4

    @_step(Keyword.THEN, r'PACHA shows the period of "Monitoring 2026"')
    def shows_the_period(self, found: re.Match[str]) -> None:
        """The check gives the survey's name and period."""
        del found
        (shown,) = self._period_check().survey_periods
        assert (shown.survey_name, shown.period.start) == ("Monitoring 2026", dt.date(2026, 1, 12))

    @_step(Keyword.WHEN, r"the coordinator keeps the dates and the survey")
    def keeps_the_dates(self, found: re.Match[str]) -> None:
        """Place the camera with the warning of the nights confirmed."""
        del found
        self._place(
            "PF 1702",
            "ST18",
            _local(2026, 1, 8),
            warnings=frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS}),
        )

    @_step(Keyword.THEN, r"PACHA records the deployment from 8 January 2026")
    def records_from_january(self, found: re.Match[str]) -> None:
        """The deployment starts on 8 January."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._first_at("ST18"))
        assert shown.start == _local(2026, 1, 8)

    # E7: a change that another coordinator made meanwhile.

    @_step(
        Keyword.GIVEN,
        r'the coordinator is changing the delay of the deployment of "(?P<camera>[^"]+)" at '
        r'"(?P<station>[^"]+)", from 15 May 2026, to 10 seconds on the office computer',
    )
    def is_changing_the_delay(self, found: re.Match[str]) -> None:
        """Place the camera, and let the coordinator read the deployment on her computer."""
        deployment = self._place(found["camera"], found["station"], _local(2026, 5, 15))
        self.register.service.get_deployment(COORDINATOR, deployment)

    @_step(
        Keyword.GIVEN,
        r'at 14:05 a second coordinator saved the habitat "(?P<habitat>[^"]+)" for the same '
        r"deployment",
    )
    def second_saved_the_habitat(self, found: re.Match[str]) -> None:
        """The other coordinator saves the deployment's screen with the habitat of its station.

        The habitat lies on the station, whose record the guard of UC-13 E7 does not compare, so
        the same save also writes the deployment's own record, which the guard compares (D-580).
        """
        station = self.register.station_of(self._last())
        self.register.service.record_habitat(SECOND_COORDINATOR, station, found["habitat"])
        saved = change(set_up_by=frozenset({"a field technician"}))
        self.register.service.update_deployment(SECOND_COORDINATOR, self._last(), saved)

    def _ten_seconds(self) -> DeploymentChange:
        settings = CameraSettings(
            camera_delay=dt.timedelta(seconds=10), capture_setting=SETTINGS.capture_setting
        )
        return change(camera_settings=settings)

    @_step(Keyword.WHEN, r"the coordinator saves")
    def saves(self, found: re.Match[str]) -> None:
        """Save the change of the delay, which the other coordinator's change refuses."""
        del found
        try:
            self.register.service.update_deployment(COORDINATOR, self._last(), self._ten_seconds())
        except DeploymentEditedMeanwhile as refusal:
            self.refused = refusal

    @_step(Keyword.THEN, r"PACHA shows the deployment as it is now, with the habitat of 14:05")
    def shows_it_as_it_is_now(self, found: re.Match[str]) -> None:
        """The refusal stood, and the deployment now shows the other coordinator's habitat."""
        del found
        assert isinstance(self.refused, DeploymentEditedMeanwhile)
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.place.habitat == "montane forest"

    @_step(Keyword.WHEN, r"the coordinator makes the change of the delay again on that version")
    def repeats_the_change(self, found: re.Match[str]) -> None:
        """Save the change again, now that she has read the version that stands."""
        del found
        self.register.service.update_deployment(COORDINATOR, self._last(), self._ten_seconds())

    @_step(
        Keyword.THEN,
        r'the deployment has the delay of 10 seconds and the habitat "(?P<habitat>[^"]+)"',
    )
    def has_both(self, found: re.Match[str]) -> None:
        """Both changes stand."""
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.camera_settings.camera_delay == dt.timedelta(seconds=10)
        assert shown.place.habitat == found["habitat"]

    # E12: a period without work that covers media.

    @_step(
        Keyword.GIVEN,
        r'the deployment of "(?P<camera>[^"]+)" at the station "(?P<station>[^"]+)" counts 259 '
        r"trap-nights",
    )
    def counts_259(self, found: re.Match[str]) -> None:
        """Place the camera 259 nights before today."""
        self._place(found["camera"], found["station"], _local(2026, 2, 2))

    @_step(Keyword.GIVEN, r"59 of its imported photos and videos fall between 6 and 13 July 2026")
    def media_in_july(self, found: re.Match[str]) -> None:
        """Media holds 59 photos inside the days of the period."""
        del found
        moments = [_local(2026, 7, 8, 12, 0) + dt.timedelta(minutes=n) for n in range(59)]
        self.register.media.add(self._last(), *moments)

    def _july_check(self) -> PeriodCheck:
        return self.register.service.get_period_without_work_check(COORDINATOR, self._last(), _JULY)

    @_step(
        Keyword.WHEN,
        r"the coordinator records a period without work from 6 to 13 July 2026 with the reason "
        r'"(?P<reason>[^"]+)"',
    )
    def records_the_july_period(self, found: re.Match[str]) -> None:
        """Check the period before it is kept."""
        del found
        self.read = self._july_check()

    @_step(
        Keyword.THEN,
        r"PACHA warns that 59 photos and videos already imported fall inside the period",
    )
    def warns_of_the_media(self, found: re.Match[str]) -> None:
        """The check counts the media inside the period."""
        del found
        check = self._july_check()
        assert check.photo_count + check.video_count == 59

    @_step(
        Keyword.THEN,
        r"PACHA says that (?:those seven nights and those media count neither in the effort nor in "
        r"the detection rates|the media still count for which species were seen)",
    )
    def says_what_leaves_the_effort(self, found: re.Match[str]) -> None:
        """The check counts the seven nights that leave the effort."""
        del found
        check = self._july_check()
        assert (check.outside_deployment, check.nights_left_out) == (False, 7)

    @_step(Keyword.WHEN, r"the coordinator keeps the period")
    def keeps_the_period(self, found: re.Match[str]) -> None:
        """Keep the period with the warning confirmed."""
        del found
        self.register.service.record_period_without_work(
            COORDINATOR, self._last(), _JULY, "La cámara se cayó", warning_confirmed=True
        )

    @_step(Keyword.THEN, r"the deployment counts 252 trap-nights")
    def counts_252(self, found: re.Match[str]) -> None:
        """The seven nights of the period are out of the count."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.trap_nights == 252

    # main-update: ending a deployment and correcting it.

    @_step(
        Keyword.GIVEN,
        r'the camera "(?P<camera>[^"]+)" has stood at the station "(?P<station>[^"]+)" since '
        r'15 May 2026(?:, in the survey "(?P<survey>[^"]+)")?',
    )
    def has_stood_since_may(self, found: re.Match[str]) -> None:
        """Place the camera on 15 May, in the survey that the step names or in the usual one."""
        survey = found["survey"] or "Monitoring 2026"
        self._place(found["camera"], found["station"], _local(2026, 5, 15), survey=survey)

    @_step(
        Keyword.GIVEN,
        r'the card "[^"]+" of that deployment could not be read, so its 56 nights were worked '
        r"without data",
    )
    def card_could_not_be_read(self, found: re.Match[str]) -> None:
        """Hand the register the card between 2 July and 27 August, and its failure."""
        del found
        period = Interval(_local(2026, 7, 2, 0), _local(2026, 8, 27, 0))
        hand(
            self.register,
            card(self.register, 1, self._last(), period),
            failure(self.register, 1, CardProblem.UNREADABLE),
        )

    def _delay(self, seconds: int) -> DeploymentChange:
        settings = CameraSettings(
            camera_delay=dt.timedelta(seconds=seconds), capture_setting=SETTINGS.capture_setting
        )
        return change(camera_settings=settings)

    @_step(Keyword.GIVEN, r"the camera's delay is recorded as 30 seconds")
    def delay_recorded(self, found: re.Match[str]) -> None:
        """Record the delay of 30 seconds in the deployment."""
        del found
        self.register.service.update_deployment(COORDINATOR, self._last(), self._delay(30))

    def _end(self, when: dt.datetime, result: RetrievalResult) -> None:
        """End the deployment at a time that the coordinator saves at, on PACHA's clock."""
        # The world's clock stands at 10:00 of 19 October; an end at 10:40 would lie in the future
        # (UC-13 E2), so the clock moves to that minute, as the coordinator's save happens then.
        now = self.register.clock.now()
        if when > now:
            self.register.clock.advance(when - now)
        self.register.service.update_deployment(
            COORDINATOR, self._last(), change(end=when, retrieval_result=result)
        )

    @_step(
        Keyword.WHEN,
        r"the coordinator records the end of the deployment on 19 October 2026 at 10:40, "
        r"retrieved and working",
    )
    def ends_retrieved_working(self, found: re.Match[str]) -> None:
        """End the deployment, its camera working."""
        del found
        self._end(_local(2026, 10, 19, 10, 40), RetrievalResult.RETRIEVED_WORKING)

    @_step(Keyword.THEN, r'PACHA shows the deployment Ended, with its survey "(?P<name>[^"]+)"')
    def shows_ended(self, found: re.Match[str]) -> None:
        """The deployment is Ended and counts its nights in the survey."""
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.state is DeploymentState.ENDED
        assert [x.survey_name for x in shown.survey_efforts] == [found["name"]]

    @_step(Keyword.THEN, r"the deployment counts 101 trap-nights of its 157 nights")
    def counts_101_of_157(self, found: re.Match[str]) -> None:
        """The deployment keeps 101 of the 157 nights of its stay: the card's 56 are out."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.end is not None
        stay = (shown.end.astimezone(_ZONE).date() - shown.start.astimezone(_ZONE).date()).days
        assert (stay, shown.trap_nights) == (157, 101)

    @_step(Keyword.WHEN, r"the coordinator corrects the camera's delay to 10 seconds")
    def corrects_the_delay(self, found: re.Match[str]) -> None:
        """Correct the delay of the ended deployment."""
        del found
        self.register.service.update_deployment(COORDINATOR, self._last(), self._delay(10))

    @_step(Keyword.THEN, r"PACHA shows the deployment with the delay of 10 seconds")
    def shows_the_new_delay(self, found: re.Match[str]) -> None:
        """The deployment shows the corrected delay."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.camera_settings.camera_delay == dt.timedelta(seconds=10)

    @_step(Keyword.THEN, r"the deployment's history holds the correction")
    def history_holds_the_correction(self, found: re.Match[str]) -> None:
        """The records of the deployment hold the delay of 30 seconds, then the one of 10."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.camera_settings.camera_delay == dt.timedelta(seconds=10)
        key = str(self._last())
        delays = [
            record.body["camera_delay"]
            for record in self.register.outbox.waiting.made
            if record.type == "Deployment" and record.body["id"] == key
        ]
        assert delays[-2:] == [30_000_000, 10_000_000]

    @_step(
        Keyword.GIVEN,
        r'the last visit that found "(?P<camera>[^"]+)" working was the revision of 8 October 2026',
    )
    def last_working_visit(self, found: re.Match[str]) -> None:
        """Add a revision on 8 October that found the camera on."""
        deployment = self._deployment_of(found["camera"], "ST05")
        revision = new_visit(VisitAction.REVISION, _local(2026, 10, 8, 10, 0), camera_on=True)
        self.register.service.add_visit_by_hand(COORDINATOR, deployment, revision)

    @_step(
        Keyword.WHEN,
        r"the coordinator records the end of that deployment on 19 October 2026, retrieved and "
        r'failed, before its last card "[^"]+" is imported',
    )
    def ends_retrieved_failed(self, found: re.Match[str]) -> None:
        """End the deployment, its camera failed."""
        del found
        self._end(_local(2026, 10, 19, 10, 40), RetrievalResult.RETRIEVED_FAILED)

    @_step(
        Keyword.THEN,
        r"the deployment has a period without work from 8 October 2026, the last visit that "
        r"found the camera working",
    )
    def period_from_the_last_visit(self, found: re.Match[str]) -> None:
        """The deployment shows a period without work from the day of the revision."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        (idle,) = [
            x for x in shown.effort_exclusions if x.kind is EffortExclusionKind.PERIOD_WITHOUT_WORK
        ]
        assert idle.period.start == dt.date(2026, 10, 8)

    @_step(
        Keyword.WHEN,
        r'the coordinator imports "[^"]+", whose last photo with a confirmed time is later than '
        r"8 October 2026",
    )
    def imports_the_last_card(self, found: re.Match[str]) -> None:
        """Wait: no merged task imports a card here or moves the period that it leaves."""
        del found
        pytest.skip(
            f"{PENDING} UC-13 flow main-update waits for the card import of Media and for the "
            "reaction that moves a period without work to the card's last photo "
            "(uc_13_deployments.py, FRQ3-10)"
        )

    # V2: a stolen camera.

    @_step(
        Keyword.GIVEN,
        r'the camera "(?P<camera>[^"]+)" has stood at the station "(?P<station>[^"]+)" since '
        r"4 February 2026",
    )
    def has_stood_since_february(self, found: re.Match[str]) -> None:
        """Place the camera on 4 February."""
        self._place(found["camera"], found["station"], _local(2026, 2, 4))

    @_step(Keyword.GIVEN, r"its card was last taken out at the revision of 2 July 2026")
    def card_taken_out_in_july(self, found: re.Match[str]) -> None:
        """Add a revision on 2 July that took a card out."""
        del found
        taken = CardId(uuid.UUID(int=0xC4D))
        self.register.cards.imported.add(taken)
        revision = new_visit(VisitAction.REVISION, _local(2026, 7, 2, 10, 0), card_out=taken)
        self.register.service.add_visit_by_hand(COORDINATOR, self._last(), revision)

    @_step(
        Keyword.GIVEN,
        r"at the revision of 27 August 2026 the team saw it working and left the card in",
    )
    def left_the_card_in(self, found: re.Match[str]) -> None:
        """Add a revision on 27 August that found the camera on and took no card."""
        del found
        revision = new_visit(VisitAction.REVISION, _local(2026, 8, 27, 10, 0), camera_on=True)
        self.register.service.add_visit_by_hand(COORDINATOR, self._last(), revision)

    @_step(
        Keyword.WHEN,
        r'the coordinator records "(?P<camera>[^"]+)" as stolen on 19 October 2026, with '
        r"27 August 2026 as the last date verified working",
    )
    def records_stolen(self, found: re.Match[str]) -> None:
        """Record the theft with its last date verified working."""
        stolen = event(
            CameraEventKind.STOLEN,
            dt.date(2026, 10, 19),
            last_verified_working=dt.date(2026, 8, 27),
        )
        self.register.service.record_camera_event(
            COORDINATOR, self._camera(found["camera"]), stolen
        )

    @_step(Keyword.THEN, r"PACHA ends the deployment on 27 August 2026")
    def ends_on_the_last_date(self, found: re.Match[str]) -> None:
        """The deployment ends on the last date verified working."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        assert shown.end is not None
        assert shown.end.astimezone(_ZONE).date() == dt.date(2026, 8, 27)

    @_step(
        Keyword.THEN,
        r"PACHA marks the 56 nights from 2 July to 27 August 2026 as worked without data, out of "
        r"the effort",
    )
    def marks_the_nights_of_the_card(self, found: re.Match[str]) -> None:
        """The card's 56 nights show as worked without data and leave the count."""
        del found
        shown = self.register.service.get_deployment(COORDINATOR, self._last())
        (without_data,) = shown.effort_exclusions
        assert without_data.kind is EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA
        assert without_data.period == Period(start=dt.date(2026, 7, 2), end=dt.date(2026, 8, 27))
        # The stay from 4 February to 27 August holds 204 nights, and the card's 56 leave 148.
        assert shown.trap_nights == 148

    @_step(
        Keyword.THEN,
        r'PACHA shows "(?P<camera>[^"]+)" Lost, with the event "not found at a visit, stolen" in '
        r"its history",
    )
    def shows_lost_with_the_theft(self, found: re.Match[str]) -> None:
        """The camera is Lost, and its history holds the theft."""
        profile = self.register.service.get_camera(COORDINATOR, self._camera(found["camera"]))
        assert profile.state is CameraState.LOST
        assert [x.kind for x in profile.events if not x.correcting][-1] is CameraEventKind.STOLEN
