"""The scenario binding of UC-12, Manage cameras, on one invented computer.

The binding runs the flows of _MINE through the Field register's service, and E1 runs until its
step in Update, which waits for a ruling on a deleted camera's identifier. The other flows report
pending: V6 and E7 wait for Media to keep the camera names that a card's photos carry
(MediaView.camera_names_of_last_card), and the rest wait for operations of other tasks.
Every camera, owner and station is the feature file's, and every name is invented (D-1082).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # The runner finds one binding per use case, and UC-12 has 24 flows.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.camera_views import code_only_place
from pacha.field_register.domain import CameraEvent, CameraMake, CameraModel
from pacha.field_register.errors import (
    CameraEditedMeanwhile,
    CameraIdentifierInUse,
    EventDateOutsideAllowedDates,
    LastEventChanged,
)
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.rules import UndoChange, keyed
from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraRow,
    OwnerRow,
    StationRow,
)
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    CameraDetails,
    CameraEventRecord,
    CameraProfile,
    CameraSummary,
    ConflictFix,
    NewStation,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraListKind,
    CameraState,
    ConflictFixKind,
    DeploymentWarning,
    RegistrationOutcomeKind,
    RestoreConflictKind,
    Role,
    VisitAction,
)
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import (
    CameraEventId,
    CameraId,
    DeploymentId,
    OwnerId,
    PersonId,
    StationId,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.contract_bindings.field_register.camera_events import event, only_event
from tests.contract_bindings.field_register.cameras import (
    OTHER_COORDINATOR,
    changed_by_another,
    details,
)
from tests.contract_bindings.field_register.surveys import EXPERT
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    KEY,
    ORGANISATION,
    PLACED,
    RegisterWorld,
    new_deployment,
    new_visit,
)

_MINE: Final = frozenset(
    {"main-create", "main-delete", "main-retrieve", "main-list"}
    | {"V2", "V3", "V4", "E1", "E2", "E4", "E5", "E6"}
)
"""The flows that this binding runs; E1 stops at the step that _E1_WAITS explains."""

_WAITS: Final = {
    "V6": "camera names on a card",
    "E7": "camera names on a card",
}
"""What a flow outside _MINE waits for, when it waits for no operation of another task."""

_E1_WAITS: Final = (
    f"{PENDING} UC-12 E1 waits for a ruling on an identifier that only a deleted camera holds: "
    "update_camera and create_camera save it, as their contracts allow, while the scenario has "
    "PACHA refuse it in Update and propose the restore before a new camera keeps it (uc_12.py)"
)
"""Why E1 stops at its step in Update, which the planner's ruling decides (D-1114)."""

_REGISTERED_EARLIER: Final = dt.date(2025, 2, 20)
"""The registration of every camera that the scenarios have in the field before 19 October 2026.

UC-12 Retrieve gives this date for CAM 205; the other scenarios give none, and any date before
their first event serves.
"""

_REGISTRY: Final[
    list[tuple[Keyword, re.Pattern[str], frozenset[str] | None, Callable[..., None]]]
] = []
_Q: Final = r'"([^"]+)"'
_DAY: Final = r"(\d{1,2} [A-Z][a-z]+ \d{4})"


def _step(
    *keywords: Keyword, pattern: str, flows: frozenset[str] | None = None
) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full.

    Args:
        *keywords: The kinds of step that the method handles.
        pattern: The regular expression that the step's whole text matches.
        flows: The flows whose steps the method handles, when one text means another act in
            another flow; None for every flow.

    Returns:
        The decorator, which returns the method unchanged.
    """

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.extend((keyword, re.compile(pattern), flows, method) for keyword in keywords)
        return method

    return register


def _day(text: str) -> dt.date:
    """Read a date as the feature file writes it, such as «2 June 2026»."""
    return dt.datetime.strptime(text, "%d %B %Y").replace(tzinfo=dt.UTC).date()


def _at(day: dt.date) -> dt.datetime:
    """Give the moment of a visit on a day: 14:30 UTC, which is the same day at UTC-5."""
    return dt.datetime.combine(day, PLACED.timetz())


def _quoted(text: str) -> list[str]:
    """Give the texts between double quotes, in order."""
    return re.findall(_Q, text)


@dataclasses.dataclass
class Scene:
    """What a scenario's Given steps arranged and its later steps compare with.

    Attributes:
        replaced_by: The camera that replaces the scenario's camera at its last retrieval.
        comments: The comment that a Given step gave each camera, by its label.
    """

    replaced_by: str | None = None
    comments: dict[str, str] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Window:
    """What the coordinator's window keeps between two steps, as the screen «Cámaras» does.

    Attributes:
        entered: The camera's details that she typed and has not saved yet.
        table: The rows of the list that she registers from (UC-12 V3).
        given_table: The data table of the step that runs, the header first; None without one.
        restoring: The deleted camera that she restores.
        named: The event that her window of the undo names (UC-12 V5, E5).
        attempt: The camera and the event of her last attempt to record one.
        before: The camera as it was before her last attempt.
    """

    entered: CameraDetails | None = None
    table: tuple[dtos.CameraRow, ...] = ()
    given_table: tuple[tuple[str, ...], ...] | None = None
    restoring: CameraId | None = None
    named: CameraEventId | None = None
    attempt: tuple[CameraId, CameraEventRecord] | None = None
    before: CameraProfile | None = None


@dataclasses.dataclass
class CamerasWorld:
    """One computer's Field register and what the scenario's steps keep between them.

    Attributes:
        world: The register, with its file and fakes.
        shown: The arguments and the result of the last list that a When step asked for.
        refusal: The error of the last act that PACHA refused.
        scene: What the Given steps arranged.
        window: What the coordinator's window keeps.
    """

    world: RegisterWorld
    shown: tuple[PersonId, OwnerId | None, list[CameraSummary]] | None = None
    refusal: Exception | None = None
    scene: Scene = dataclasses.field(default_factory=Scene)
    window: Window = dataclasses.field(default_factory=Window)

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file and the records made."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow not in _MINE:
            reason = _WAITS.get(step.flow, "operations of other tasks")
            pytest.skip(f"{PENDING} UC-12 {step.flow} waits for {reason} (uc_12.py)")
        self.window.given_table = step.parsed.datatable
        for registered, pattern, flows, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None and step.flow in (flows or _MINE):
                method(self, found)
                return
        message = f"UC-12 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _camera(self, label: str) -> CameraId:
        """Give the camera that carries a label: the live one, else the one deleted camera."""
        rows = self.world.rows(CameraRow, CameraRow.identifier == label)
        live = [row for row in rows if row.deleted_at is None]
        (row,) = live or rows
        return CameraId(uuid.UUID(row.id))

    def _register(self, label: str, **given: str) -> CameraId:
        self.world.service.create_camera(COORDINATOR, details(label, **given))
        return self._camera(label)

    def _profile(self, label: str, member: PersonId = COORDINATOR) -> CameraProfile:
        return self.world.service.get_camera(member, self._camera(label))

    def _place(self, camera: CameraId, code: str, start: dt.datetime = PLACED) -> DeploymentId:
        """Place a camera at a station, new or listed, its warnings of UC-13 E4 and E5 confirmed."""
        listed = self.world.rows(StationRow, StationRow.code == code)
        if listed:
            station = StationId(uuid.UUID(listed[0].id))
            request = new_deployment(camera, frozenset(), start=start, station=station)
        else:
            place = NewStation(code=code, location_name="Ridge trail", coordinates=HERE)
            request = new_deployment(camera, frozenset(), start=start, place=place)
        warned = frozenset(DeploymentWarning)
        return self.world.place(request.model_copy(update={"acknowledged_warnings": warned}))

    def _end(
        self, deployment: DeploymentId, day: dt.date, *, camera_on: bool, brought: str | None
    ) -> None:
        """End a deployment at a visit typed by hand: a retrieval or a swap."""
        if brought is None:
            visit = new_visit(VisitAction.RETRIEVAL, _at(day), camera_on=camera_on)
        else:
            camera = self._camera(brought)
            visit = new_visit(
                VisitAction.SWAP, _at(day), camera_on=camera_on, camera_brought=camera
            )
        self.world.service.add_visit_by_hand(COORDINATOR, deployment, visit)

    def _registered_on(self, camera: CameraId, day: dt.date) -> None:
        """Date a camera's registration on a day before today by PACHA's clock.

        The fake clock never runs backwards, so create_camera dates every registration on 19
        October 2026, which would refuse every earlier event (UC-12 E4, D-622). The registration's
        revised record carries the scenario's earlier day instead, as a record that a coordinator
        wrote then would (D-580).
        """
        (row,) = self.world.rows(
            CameraEventRow,
            CameraEventRow.camera == str(camera),
            CameraEventRow.kind == CameraEventKind.REGISTERED.value,
        )
        with self.world.own.bound():
            registration = entity_of(CameraEvent, row)
        earlier = dataclasses.replace(registration, date=day)
        RecordWriter(self.world.outbox, self.world.clock, KEY).append(COORDINATOR, earlier)

    def _record(
        self, camera: CameraId, kind: CameraEventKind, day: dt.date, **given: object
    ) -> None:
        """Record an event of a camera on a day, a minute after the act before it.

        Two events of one day keep the order of their records' making time, and the fake clock
        stands still, so each act takes a later minute (rules.last_event).
        """
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.record_camera_event(COORDINATOR, camera, event(kind, day, **given))

    def _list(self, member: PersonId, owner: OwnerId | None = None) -> list[CameraSummary]:
        return self.world.service.list_cameras(member, None, owner)

    # Arrangements that need no act: the clock already reads 19 October 2026, create_camera
    # records an owner on its first use, and no deployment names a camera that none placed.

    @_step(
        Keyword.GIVEN,
        pattern=r"the coordinator is identified|the owners .+ are recorded|"
        r"today is 19 October 2026 by PACHA's clock|no deployment names .+",
    )
    def _nothing_to_arrange(self, found: re.Match[str]) -> None:
        del found  # The fresh world already holds this state.

    @_step(Keyword.GIVEN, pattern=rf"the make {_Q} with its model {_Q} is recorded")
    def _make_recorded(self, found: re.Match[str]) -> None:
        # A make and its model enter the lists with the first camera that names them (D-623).
        # The scenario records them before any camera, so the make and the model are written
        # as the records of that first registration would write them.
        make = CameraMake.create(found[1], ORGANISATION)
        model = CameraModel.create(found[2], make)
        RecordWriter(self.world.outbox, self.world.clock, KEY).append(COORDINATOR, make, model)

    @_step(Keyword.GIVEN, pattern=rf"the camera {_Q}, a {_Q} {_Q}, was registered on .+")
    def _registered(self, found: re.Match[str]) -> None:
        self._register(found[1], camera_make=found[2], camera_model=found[3])

    @_step(
        Keyword.GIVEN,
        pattern=rf"the cameras {_Q}, owned by {_Q}, and {_Q}, owned by {_Q}, are registered",
    )
    def _two_registered(self, found: re.Match[str]) -> None:
        self._register(found[1], owner=found[2])
        self._register(found[3], owner=found[4])

    @_step(
        Keyword.GIVEN,
        pattern=rf"the cameras {_Q} and {_Q} are registered|the camera {_Q} is registered",
    )
    def _plainly_registered(self, found: re.Match[str]) -> None:
        for label in found.groups():
            if label is not None:
                self._register(label)

    @_step(Keyword.GIVEN, pattern=rf"{_Q} is Deployed at the station {_Q}")
    def _deployed(self, found: re.Match[str]) -> None:
        self._place(self._camera(found[1]), found[2])

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q} has been Lost at the station {_Q} since 28 April 2026",
    )
    def _lost(self, found: re.Match[str]) -> None:
        camera = self._register(found[1])
        self._place(camera, found[2], PLACED.replace(month=4, day=28))
        # A registered camera's events start on its registration of 19 October, so the loss
        # takes that day (FR4's allowed dates, D-622).
        loss = event(CameraEventKind.LOST, last_verified_working=PLACED.date())
        self.world.service.record_camera_event(COORDINATOR, camera, loss)

    @_step(Keyword.GIVEN, pattern=rf"the camera {_Q} of {_Q} (?:is deleted|was deleted on .+)")
    def _deleted_of_owner(self, found: re.Match[str]) -> None:
        camera = self._register(found[1], owner=found[2])
        self.world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        self.world.clock.advance(dt.timedelta(minutes=1))

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q}, a {_Q} {_Q}, was Registered when the coordinator deleted it "
        r"on .+",
    )
    def _deleted_registered(self, found: re.Match[str]) -> None:
        # The fake clock cannot go back to the day of the deletion, which no later step reads;
        # the camera leaves the lists on 19 October, a minute before the scenario's acts.
        camera = self._register(found[1], camera_make=found[2], camera_model=found[3])
        self.world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        self.world.clock.advance(dt.timedelta(minutes=1))

    @_step(Keyword.GIVEN, pattern=rf"a new camera registered since then uses the identifier {_Q}")
    def _newcomer(self, found: re.Match[str]) -> None:
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.create_camera(COORDINATOR, details(found[1]))

    @_step(Keyword.GIVEN, pattern=rf"the camera {_Q}, a {_Q} {_Q}, is Faulty")
    def _faulty_now(self, found: re.Match[str]) -> None:
        camera = self._register(found[1], camera_make=found[2], camera_model=found[3])
        self._record(camera, CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, self._today())

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q}, a {_Q} {_Q} owned by {_Q}, is Faulty",
    )
    def _faulty_owned(self, found: re.Match[str]) -> None:
        # The camera's events of the next steps make it Faulty.
        self._register(found[1], camera_make=found[2], camera_model=found[3], owner=found[4])

    @_step(Keyword.GIVEN, pattern=rf"{_Q} has the comment {_Q}")
    def _commented(self, found: re.Match[str]) -> None:
        label, comment = found[1], found[2]
        held = self._profile(label)
        typed = CameraDetails(
            identifier=label,
            camera_make=held.camera_make,
            camera_model=held.camera_model,
            owner=held.owner,
            serial_number=held.serial_number,
            comment=comment,
        )
        self.world.service.update_camera(COORDINATOR, self._camera(label), typed)
        self.scene.comments[label] = comment

    @_step(
        Keyword.GIVEN,
        pattern=rf"{_Q} was registered on {_DAY} and retrieved with a failure on .+, when the "
        rf"camera {_Q} replaced it",
    )
    def _registered_and_replaced(self, found: re.Match[str]) -> None:
        self._registered_on(self._camera(found[1]), _day(found[2]))
        self._register(found[3])
        self.scene.replaced_by = found[3]

    @_step(
        Keyword.GIVEN,
        pattern=rf"{_Q} had two deployments at the station {_Q}, from (\d+ \w+) to {_DAY} and "
        rf"from (\d+ \w+) to {_DAY}",
    )
    def _two_deployments(self, found: re.Match[str]) -> None:
        camera, code = self._camera(found[1]), found[2]
        first_end, second_end = _day(found[4]), _day(found[6])
        first = self._place(camera, code, _at(_day(f"{found[3]} {first_end.year}")))
        self._end(first, first_end, camera_on=True, brought=None)
        second = self._place(camera, code, _at(_day(f"{found[5]} {second_end.year}")))
        # The second deployment ends with the retrieval with a failure of the step before,
        # at the swap that brings the replacing camera (UC-13 V11).
        self._end(second, second_end, camera_on=False, brought=self.scene.replaced_by)

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q} is Faulty, with its last event \"retrieved and failed\" on "
        rf"{_DAY}",
    )
    def _retrieved_failed(self, found: re.Match[str]) -> None:
        camera = self._register(found[1])
        self._registered_on(camera, _REGISTERED_EARLIER)
        # The scenario gives no station or start; CAM 205 stands at ST07 from 2 February 2026
        # in UC-12 Retrieve, the start that any day before the retrieval could replace.
        deployment = self._place(camera, "ST07", _at(dt.date(2026, 2, 2)))
        self._end(deployment, _day(found[2]), camera_on=False, brought=None)

    @_step(
        Keyword.GIVEN,
        pattern=rf"the camera {_Q} is Deployed at the station {_Q} since {_DAY}, with its last "
        rf"event \"repaired\" on {_DAY}",
    )
    def _repaired_then_deployed(self, found: re.Match[str]) -> None:
        camera = self._register(found[1])
        self._registered_on(camera, _REGISTERED_EARLIER)
        repaired = _day(found[4])
        # Only a Faulty camera can be repaired (D-612), so it fails a check the same day first.
        self._record(camera, CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, repaired)
        self._record(camera, CameraEventKind.REPAIRED, repaired)
        self._place(camera, found[2], _at(_day(found[3])))

    @_step(
        Keyword.GIVEN,
        pattern=rf"the coordinator is changing the comment of {_Q} on the office computer to {_Q}",
    )
    def _changing_comment(self, found: re.Match[str]) -> None:
        camera = self._register(found[1])
        # She opened the camera before she typed, so PACHA knows the version she changes.
        self.world.service.get_camera(COORDINATOR, camera)
        self.window.entered = details(found[1], comment=found[2])

    @_step(
        Keyword.GIVEN,
        pattern=rf"at 14:05 a second coordinator, on the field computer, saved the comment {_Q} "
        rf"on {_Q}",
    )
    def _commented_by_another(self, found: re.Match[str]) -> None:
        self.world.clock.advance(dt.timedelta(minutes=1))
        changed_by_another(self.world, self._camera(found[2]), found[1])
        self.scene.comments[found[2]] = found[1]

    @_step(
        Keyword.GIVEN,
        pattern=rf"the last event of {_Q} is \"not found at a visit, stolen\" on {_DAY}",
    )
    def _stolen_on(self, found: re.Match[str]) -> None:
        camera, day = self._camera(found[1]), _day(found[2])
        self._registered_on(camera, _REGISTERED_EARLIER)
        # UC-12 V5 gives CAM 212 its deployment at ST16 from 4 February 2026.
        self._place(camera, "ST16", _at(dt.date(2026, 2, 4)))
        self._record(camera, CameraEventKind.STOLEN, day, last_verified_working=day)

    @_step(
        Keyword.GIVEN,
        pattern=r"the coordinator asked to undo it, and PACHA's window names that event",
    )
    def _undo_named(self, found: re.Match[str]) -> None:
        del found
        (camera,) = self._cameras_in_field()
        self.window.named = self.world.service.get_undo_preview(COORDINATOR, camera).event

    @_step(
        Keyword.GIVEN,
        pattern=rf"at 14:05 the second coordinator, on the field computer, recorded another event "
        rf"of {_Q}",
    )
    def _event_by_another(self, found: re.Match[str]) -> None:
        self.world.people[OTHER_COORDINATOR] = frozenset({Role.COORDINATOR})
        self.world.clock.advance(dt.timedelta(minutes=1))
        recovered = event(CameraEventKind.RECOVERED, self._today())
        camera = self._camera(found[1])
        self.world.service.record_camera_event(OTHER_COORDINATOR, camera, recovered)

    # Acts.

    @_step(
        Keyword.WHEN,
        pattern=rf"the coordinator registers the camera {_Q} with the make {_Q}, the model "
        rf"{_Q}, the owner {_Q} and the comment {_Q}",
    )
    def _registers(self, found: re.Match[str]) -> None:
        fields = ("camera_make", "camera_model", "owner", "comment")
        given = dict(zip(fields, found.groups()[1:], strict=True))
        self._register(found[1], **given)

    @_step(Keyword.WHEN, pattern=rf"the coordinator deletes {_Q}")
    def _deletes(self, found: re.Match[str]) -> None:
        camera = self._camera(found[1])
        self.world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)

    @_step(Keyword.WHEN, pattern=rf"the coordinator asks for the cameras owned by {_Q}")
    def _asks_by_owner(self, found: re.Match[str]) -> None:
        (row,) = self.world.rows(OwnerRow, OwnerRow.name == found[1])
        owner = OwnerId(uuid.UUID(row.id))
        self.shown = (COORDINATOR, owner, self._list(COORDINATOR, owner))

    @_step(Keyword.WHEN, pattern=r"an expert asks for the cameras")
    def _expert_asks(self, found: re.Match[str]) -> None:
        del found
        self.shown = (EXPERT, None, self._list(EXPERT))

    @_step(
        Keyword.WHEN,
        pattern=r"the coordinator starts to register the camera .+|the coordinator cancels",
    )
    def _withdraws(self, found: re.Match[str]) -> None:
        del found  # The window keeps what she types until she saves.

    @_step(Keyword.WHEN, pattern=rf"the coordinator records the event {_Q} for {_Q}")
    def _records(self, found: re.Match[str]) -> None:
        kind = CameraEventKind(found[1])
        # Two events of one day keep the order of their records' making time, and the fake
        # clock stands still, so each act takes a later minute (rules.last_event).
        self.world.clock.advance(dt.timedelta(minutes=1))
        try:
            self.world.service.record_camera_event(COORDINATOR, self._camera(found[2]), event(kind))
        except ContractError as refused:
            self.refusal = refused

    @_step(Keyword.WHEN, pattern=rf"the coordinator records the event {_Q} for {_Q} on {_DAY}")
    def _records_on(self, found: re.Match[str]) -> None:
        self._attempt(self._camera(found[2]), event(CameraEventKind(found[1]), _day(found[3])))

    @_step(Keyword.WHEN, pattern=rf"the coordinator records {_Q} not found at a visit on {_DAY}")
    def _records_not_found(self, found: re.Match[str]) -> None:
        day = _day(found[2])
        kind = CameraEventKind.NOT_FOUND_AT_A_VISIT
        # A camera not found carries its last date verified working, by the event's own date
        # at the latest (P4 of record_camera_event, UC-13 V2).
        self._attempt(self._camera(found[1]), event(kind, day, last_verified_working=day))

    @_step(Keyword.WHEN, pattern=rf"the coordinator corrects the date to {_DAY}")
    def _corrects_date(self, found: re.Match[str]) -> None:
        assert self.window.attempt is not None, "no When step tried to record an event"
        camera, tried = self.window.attempt
        self._attempt(camera, tried.model_copy(update={"date": _day(found[1])}))

    def _attempt(self, camera: CameraId, tried: CameraEventRecord) -> None:
        """Try to record an event, and keep the camera as it was and any refusal."""
        self.window.before = self.world.service.get_camera(COORDINATOR, camera)
        self.window.attempt = (camera, tried)
        self.refusal = None
        self.world.clock.advance(dt.timedelta(minutes=1))
        try:
            self.world.service.record_camera_event(COORDINATOR, camera, tried)
        except ContractError as refused:
            self.refusal = refused

    @_step(Keyword.WHEN, pattern=rf"(the coordinator|an expert) selects {_Q}")
    def _selects(self, found: re.Match[str]) -> None:
        self._profile(found[2], COORDINATOR if found[1] == "the coordinator" else EXPERT)

    @_step(Keyword.WHEN, pattern=r"the coordinator registers the cameras of a list whose rows are:")
    def _gives_list(self, found: re.Match[str]) -> None:
        del found
        assert self.window.given_table is not None, "the step gives no table"
        header, *rows = self.window.given_table
        assert header == ("identifier", "make", "model", "owner"), header
        self.window.table = tuple(
            dtos.CameraRow(
                identifier=label,
                camera_make=make or None,
                camera_model=model or None,
                owner=owner or None,
            )
            for label, make, model, owner in rows
        )

    @_step(Keyword.WHEN, pattern=rf"the coordinator picks {_Q}")
    def _picks_for_table(self, found: re.Match[str]) -> None:
        typed = self._close_typed()
        rows = [
            row.model_copy(update={"camera_make": found[1]}) if row.camera_make == typed else row
            for row in self.window.table
        ]
        self.window.table = tuple(rows)
        self.world.service.create_cameras(COORDINATOR, rows)

    @_step(Keyword.WHEN, pattern=rf"the coordinator registers {_Q} and adds the make {_Q}")
    def _types_make(self, found: re.Match[str]) -> None:
        self.window.entered = details(found[1], camera_make=found[2])
        self.world.service.get_close_recorded_name(COORDINATOR, CameraListKind.MAKE, found[2])

    @_step(Keyword.WHEN, pattern=rf"the coordinator picks {_Q} and its model {_Q}")
    def _picks_make_and_model(self, found: re.Match[str]) -> None:
        assert self.window.entered is not None, "no When step typed a camera"
        label = self.window.entered.identifier
        self._register(label, camera_make=found[1], camera_model=found[2])

    @_step(
        Keyword.WHEN,
        pattern=rf"the coordinator registers a camera of {_Q} with the identifier {_Q}",
    )
    def _registers_of_owner(self, found: re.Match[str]) -> None:
        self.window.entered = details(found[2], owner=found[1])
        self._save_new()

    @_step(Keyword.WHEN, pattern=rf"the coordinator corrects the identifier to {_Q}")
    def _corrects_new_identifier(self, found: re.Match[str]) -> None:
        assert self.window.entered is not None, "no When step typed a camera"
        self.window.entered = self.window.entered.model_copy(update={"identifier": found[1]})
        self._save_new()

    def _save_new(self) -> None:
        """Save the camera she typed, and keep the refusal when PACHA refuses it."""
        assert self.window.entered is not None, "no When step typed a camera"
        self.refusal = None
        try:
            self.world.service.create_camera(COORDINATOR, self.window.entered)
        except ContractError as refused:
            self.refusal = refused

    @_step(Keyword.WHEN, pattern=rf"the coordinator corrects the identifier of {_Q} to {_Q}")
    def _corrects_identifier(self, found: re.Match[str]) -> None:
        del found
        pytest.skip(_E1_WAITS)

    @_step(Keyword.WHEN, pattern=r"the coordinator asks for the deleted cameras")
    def _asks_deleted(self, found: re.Match[str]) -> None:
        del found
        self.world.service.list_deleted_cameras(COORDINATOR)

    @_step(
        Keyword.WHEN,
        pattern=rf"the coordinator (?:later )?restores (?:the deleted )?(?:camera )?{_Q}",
    )
    def _restores(self, found: re.Match[str]) -> None:
        (offer,) = [
            item
            for item in self.world.service.list_deleted_cameras(COORDINATOR)
            if item.camera.identifier == found[1]
        ]
        self.window.restoring = offer.camera.camera
        self.world.service.list_camera_restore_conflicts(COORDINATOR, offer.camera.camera)

    @_step(Keyword.WHEN, pattern=r"the coordinator confirms the restore")
    def _confirms_restore(self, found: re.Match[str]) -> None:
        del found
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.restore_camera(COORDINATOR, self._restoring(), [])

    @_step(Keyword.WHEN, pattern=rf"the coordinator accepts {_Q} and confirms the restore")
    def _accepts_fix(self, found: re.Match[str]) -> None:
        fix = ConflictFix(kind=ConflictFixKind.ANOTHER_IDENTIFIER, new_identifier=found[1])
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.restore_camera(COORDINATOR, self._restoring(), [fix])

    @_step(
        Keyword.WHEN,
        pattern=r"the coordinator asks to undo the restore while nothing recorded since depends "
        r"on it",
    )
    def _asks_undo_restore(self, found: re.Match[str]) -> None:
        del found
        self.world.service.get_restore_undo_preview(COORDINATOR, self._restoring())

    @_step(Keyword.WHEN, pattern=r"the coordinator confirms the undo", flows=frozenset({"V4"}))
    def _confirms_undo_restore(self, found: re.Match[str]) -> None:
        del found
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.undo_camera_restore(COORDINATOR, self._restoring())

    @_step(Keyword.WHEN, pattern=r"the coordinator confirms the undo", flows=frozenset({"E5"}))
    def _confirms_undo_event(self, found: re.Match[str]) -> None:
        del found
        assert self.window.named is not None, "no window named an event"
        (camera,) = self._cameras_in_field()
        self.refusal = None
        try:
            self.world.service.undo_last_camera_event(COORDINATOR, camera, self.window.named)
        except ContractError as refused:
            self.refusal = refused

    @_step(Keyword.WHEN, pattern=rf"the coordinator asks again to undo the last event of {_Q}")
    def _asks_undo_again(self, found: re.Match[str]) -> None:
        preview = self.world.service.get_undo_preview(COORDINATOR, self._camera(found[1]))
        self.window.named = preview.event

    @_step(Keyword.WHEN, pattern=r"the coordinator saves")
    def _saves_comment(self, found: re.Match[str]) -> None:
        del found
        typed = self._typed()
        self.refusal = None
        try:
            self.world.service.update_camera(COORDINATOR, self._camera(typed.identifier), typed)
        except ContractError as refused:
            self.refusal = refused

    @_step(
        Keyword.WHEN,
        pattern=r"the coordinator makes the change again on that version, keeping both notes",
    )
    def _saves_both(self, found: re.Match[str]) -> None:
        del found
        typed = self._typed()
        camera = self._camera(typed.identifier)
        now = self.world.service.get_camera(COORDINATOR, camera)
        both = details(typed.identifier, comment=f"{now.comment}; {typed.comment}")
        self.world.service.update_camera(COORDINATOR, camera, both)

    def _typed(self) -> CameraDetails:
        assert self.window.entered is not None, "no Given step typed a change"
        return self.window.entered

    def _restoring(self) -> CameraId:
        assert self.window.restoring is not None, "no When step chose a camera to restore"
        return self.window.restoring

    def _close_typed(self) -> str:
        """Give the make of the list's rows that is close to a recorded one (UC-12 E6)."""
        typed = {row.camera_make for row in self.window.table if row.camera_make is not None}
        close = [
            name
            for name in sorted(typed)
            if self.world.service.get_close_recorded_name(COORDINATOR, CameraListKind.MAKE, name)
            not in {None, name}
        ]
        (name,) = close
        return name

    def _cameras_in_field(self) -> list[CameraId]:
        """Give the cameras that some deployment names, which E5 holds one of."""
        return [
            CameraId(uuid.UUID(row.id))
            for row in self.world.rows(CameraRow)
            if self.world.service.get_camera(COORDINATOR, CameraId(uuid.UUID(row.id))).deployments
        ]

    def _today(self) -> dt.date:
        return self.world.clock.now().date()

    # Checks.

    def _shown_again(self) -> list[CameraSummary]:
        """Ask for the last list again, so each Then step reads it through list_cameras."""
        assert self.shown is not None, "no When step asked for a list"
        member, owner, listed = self.shown
        assert self._list(member, owner) == listed
        return listed

    @_step(Keyword.THEN, pattern=rf"PACHA shows the camera {_Q} Registered|{_Q} is Registered")
    def _is_registered(self, found: re.Match[str]) -> None:
        label = found[1] or found[2]
        assert self._profile(label).state is CameraState.REGISTERED

    @_step(
        Keyword.THEN,
        pattern=rf"the camera {_Q} has the make {_Q}, the model {_Q}, the owner {_Q} and the "
        rf"comment {_Q}",
    )
    def _has_details(self, found: re.Match[str]) -> None:
        profile = self._profile(found[1])
        shown = (profile.camera_make, profile.camera_model, profile.owner, profile.comment)
        assert shown == found.groups()[1:]

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows {_Q} removed from the lists|{_Q} is not in the list of cameras",
    )
    def _not_listed(self, found: re.Match[str]) -> None:
        label = found[1] or found[2]
        assert label not in {item.identifier for item in self._list(COORDINATOR)}

    @_step(Keyword.THEN, pattern=r"PACHA discards what the coordinator entered")
    def _discarded(self, found: re.Match[str]) -> None:
        del found
        assert not self._list(COORDINATOR)

    @_step(Keyword.THEN, pattern=rf"{_Q} is among the deleted cameras that can be restored")
    def _restorable(self, found: re.Match[str]) -> None:
        offers = self.world.service.list_deleted_cameras(COORDINATOR)
        assert [(o.camera.identifier, o.needs_fix) for o in offers] == [(found[1], False)]

    @_step(Keyword.THEN, pattern=rf"PACHA lists {_Q} with its state and its owner")
    def _listed_with_owner(self, found: re.Match[str]) -> None:
        (item,) = self._shown_again()
        assert (item.identifier, item.state, item.owner) == (
            found[1],
            CameraState.REGISTERED,
            "Owl Ridge Trust",
        )

    @_step(Keyword.THEN, pattern=rf"PACHA does not list {_Q}")
    def _left_out(self, found: re.Match[str]) -> None:
        assert found[1] not in {item.identifier for item in self._shown_again()}

    @_step(Keyword.THEN, pattern=r"the expert sees each camera with its state and no owner")
    def _no_owner(self, found: re.Match[str]) -> None:
        del found
        listed = self._shown_again()
        assert [(item.state, item.owner) for item in listed] == [
            (CameraState.REGISTERED, None),
            (CameraState.DEPLOYED, None),
        ]

    @_step(Keyword.THEN, pattern=rf"the expert sees {_Q} at the station's code {_Q} only")
    def _code_only(self, found: re.Match[str]) -> None:
        (item,) = [item for item in self._shown_again() if item.identifier == found[1]]
        assert item.station == found[2]

    @_step(Keyword.THEN, pattern=rf"PACHA says that {_Q} is Lost")
    def _says_lost(self, found: re.Match[str]) -> None:
        assert self.refusal is not None, "PACHA recorded the event"
        assert self._profile(found[1]).state is CameraState.LOST

    @_step(Keyword.THEN, pattern=rf"PACHA says that from Lost only {_Q}, {_Q} and {_Q} fit")
    def _fitting(self, found: re.Match[str]) -> None:
        (camera,) = [CameraId(uuid.UUID(row.id)) for row in self.world.rows(CameraRow)]
        fitting = self.world.service.list_possible_camera_events(COORDINATOR, camera)
        assert fitting == {CameraEventKind(text) for text in found.groups()}

    # Checks of Retrieve.

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows its identifier, the make {_Q}, the model {_Q}, the owner {_Q}, "
        r"its comment and the state Faulty",
    )
    def _shows_details(self, found: re.Match[str]) -> None:
        label = self._selected_label()
        comment = self.scene.comments[label]
        profile = self._profile(label)
        shown = (profile.identifier, profile.camera_make, profile.camera_model, profile.owner)
        assert shown == (label, *found.groups())
        assert (profile.comment, profile.state) == (comment, CameraState.FAULTY)

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows its events in order, from its registration on {_DAY} to its "
        rf"retrieval with a failure on {_DAY}",
    )
    def _shows_events(self, found: re.Match[str]) -> None:
        events = self._selected(COORDINATOR).events
        assert (events[0].kind, events[0].date) == (CameraEventKind.REGISTERED, _day(found[1]))
        last = (events[-1].kind, events[-1].date)
        assert last == (CameraEventKind.RETRIEVED_AND_FAILED, _day(found[2]))
        assert [item.date for item in events] == sorted(item.date for item in events)

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows its two deployments at {_Q} in order, with no current one",
    )
    def _shows_deployments(self, found: re.Match[str]) -> None:
        deployments = self._selected(COORDINATOR).deployments
        assert [item.place.code for item in deployments if item.place] == [found[1]] * 2
        assert deployments[0].start < deployments[1].start
        assert all(item.end is not None for item in deployments)

    @_step(
        Keyword.THEN,
        pattern=rf"the expert sees {_Q} read-only, without its owner or its comment",
    )
    def _expert_reads(self, found: re.Match[str]) -> None:
        profile = self._profile(found[1], EXPERT)
        assert (profile.identifier, profile.owner, profile.comment) == (found[1], None, None)

    @_step(
        Keyword.THEN,
        pattern=rf"the expert sees its two deployments by the station's code {_Q} only",
    )
    def _expert_codes(self, found: re.Match[str]) -> None:
        places = [item.place for item in self._selected(EXPERT).deployments]
        assert places == [code_only_place(found[1])] * 2

    @_step(
        Keyword.THEN,
        pattern=r"the expert sees its events without coordinates, the field team's names or a "
        r"reason a coordinator typed",
    )
    def _expert_events(self, found: re.Match[str]) -> None:
        del found
        events = self._selected(EXPERT).events
        # An event shows its kind, date, reason and whether it corrects another, so no
        # coordinate or name of the field team can reach it (D-635, D-354).
        assert set(type(events[0]).model_fields) == {"kind", "date", "reason", "correcting"}
        assert all(item.reason is None for item in events)

    def _selected(self, member: PersonId) -> CameraProfile:
        """Read the selected camera again as the member sees it, through get_camera."""
        return self._profile(self._selected_label(), member)

    def _selected_label(self) -> str:
        """Give the label of the one camera whose comment the scenario gave, as Retrieve does."""
        assert len(self.scene.comments) == 1, self.scene.comments
        return next(iter(self.scene.comments))

    # Checks of the table, the close names and the identifiers (V3, E1, E6).

    def _outcomes(self) -> dict[str, dtos.RegistrationOutcome]:
        labels = [row.identifier for row in self.window.table]
        outcomes = self.world.service.list_registration_outcomes(COORDINATOR, labels)
        return {item.identifier: item for item in outcomes}

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA first asks whether {_Q} means the recorded make {_Q}|PACHA names the "
        rf"recorded make {_Q} and asks which the coordinator means",
    )
    def _asks_close(self, found: re.Match[str]) -> None:
        typed = found[1] or self._typed().camera_make
        recorded = found[2] or found[3]
        assert typed is not None
        close = self.world.service.get_close_recorded_name(COORDINATOR, CameraListKind.MAKE, typed)
        assert close == recorded

    @_step(Keyword.THEN, pattern=r"PACHA registers (.+) as Registered")
    def _table_registered(self, found: re.Match[str]) -> None:
        outcomes = self._outcomes()
        for label in _quoted(found[1]):
            item = outcomes[label]
            assert item.outcome is RegistrationOutcomeKind.REGISTERED, item
            assert item.holder is not None
            assert item.holder.state is CameraState.REGISTERED

    @_step(Keyword.THEN, pattern=rf"{_Q} is a {_Q} {_Q}", flows=frozenset({"V3"}))
    def _table_names(self, found: re.Match[str]) -> None:
        holder = self._outcomes()[found[1]].holder
        assert holder is not None
        assert (holder.camera_make, holder.camera_model) == (found[2], found[3])

    @_step(Keyword.THEN, pattern=rf"{_Q} is a {_Q} {_Q}", flows=frozenset({"E6"}))
    def _form_names(self, found: re.Match[str]) -> None:
        profile = self._profile(found[1])
        assert (profile.camera_make, profile.camera_model) == (found[2], found[3])

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA refuses {_Q} and {_Q} and says which camera already has each identifier",
    )
    def _table_refused(self, found: re.Match[str]) -> None:
        outcomes = self._outcomes()
        for label in found.groups():
            item = outcomes[label]
            assert item.outcome is RegistrationOutcomeKind.REFUSED, item
            assert item.holder is not None
            assert (item.holder.identifier, item.holder.deleted) == (label, False)

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA lists the row {_Q} with the proposal to restore the deleted camera {_Q}",
    )
    def _table_restore(self, found: re.Match[str]) -> None:
        item = self._outcomes()[found[1]]
        assert item.outcome is RegistrationOutcomeKind.RESTORE_PROPOSED, item
        assert item.holder is not None
        assert (item.holder.identifier, item.holder.deleted) == (found[2], True)

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA registers nothing for the row {_Q} until the coordinator chooses",
    )
    def _table_waits(self, found: re.Match[str]) -> None:
        assert self._outcomes()[found[1]].outcome is not RegistrationOutcomeKind.REGISTERED
        assert found[1] not in {item.identifier for item in self._list(COORDINATOR)}

    @_step(Keyword.THEN, pattern=r"the list of makes keeps one spelling")
    def _one_spelling(self, found: re.Match[str]) -> None:
        del found
        assert [row.name for row in self.world.rows(CameraMakeRow)] == ["Reconyx"]

    @_step(Keyword.THEN, pattern=rf"PACHA says that {_Q} is already the {_Q} {_Q}, Faulty")
    def _says_holder(self, found: re.Match[str]) -> None:
        assert isinstance(self.refusal, CameraIdentifierInUse), self.refusal
        holder = self.world.service.get_camera_holding_identifier(COORDINATOR, found[1])
        assert holder is not None
        shown = (holder.camera_make, holder.camera_model, holder.state, holder.deleted)
        assert shown == (found[2], found[3], CameraState.FAULTY, False)

    @_step(Keyword.THEN, pattern=r"PACHA keeps what the coordinator entered")
    def _keeps_entered(self, found: re.Match[str]) -> None:
        del found
        # The window keeps her details, and PACHA registered nothing from them.
        entered = self._typed()
        assert self.refusal is not None, "PACHA registered the camera"
        assert len(self.world.rows(CameraRow, CameraRow.identifier == entered.identifier)) == 1

    # Checks of the restore (V4) and of the conflicts that a restore meets (V4, E1).

    def _offers(self) -> dict[str, dtos.DeletedCameraOffer]:
        return {
            item.camera.identifier: item
            for item in self.world.service.list_deleted_cameras(COORDINATOR)
        }

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA lists (?:the deleted )?{_Q} (without|with) a mark that restoring it "
        r"needs a fix",
    )
    def _listed_deleted(self, found: re.Match[str]) -> None:
        offer = self._offers()[found[1]]
        needs_fix = found[2] == "with"
        conflicts = self.world.service.list_camera_restore_conflicts(
            COORDINATOR, offer.camera.camera
        )
        shown = (offer.camera.deleted, offer.needs_fix, bool(conflicts))
        assert shown == (True, needs_fix, needs_fix)

    @_step(Keyword.THEN, pattern=r"PACHA finds no conflict")
    def _no_conflict(self, found: re.Match[str]) -> None:
        del found
        assert not self.world.service.list_camera_restore_conflicts(COORDINATOR, self._restoring())

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA names the new camera (?:that uses )?{_Q} as the conflict",
    )
    def _names_conflict(self, found: re.Match[str]) -> None:
        conflicts = self.world.service.list_camera_restore_conflicts(COORDINATOR, self._restoring())
        assert [item.conflict for item in conflicts] == [RestoreConflictKind.IDENTIFIER_TAKEN]
        holder = self.world.service.get_camera_holding_identifier(COORDINATOR, found[1])
        assert holder is not None
        assert (holder.deleted, holder.camera != self._restoring()) == (False, True)

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA proposes restoring the deleted camera (?:as {_Q}, or under another "
        rf"identifier the coordinator types|under another identifier, such as {_Q})",
    )
    def _proposes_fix(self, found: re.Match[str]) -> None:
        conflicts = self.world.service.list_camera_restore_conflicts(COORDINATOR, self._restoring())
        expected = ConflictFix(
            kind=ConflictFixKind.ANOTHER_IDENTIFIER, new_identifier=found[1] or found[2]
        )
        assert [item.proposed_fix for item in conflicts] == [expected]

    @_step(Keyword.THEN, pattern=rf"PACHA shows {_Q} back in the lists, Registered")
    def _back(self, found: re.Match[str]) -> None:
        profile = self.world.service.get_camera(COORDINATOR, self._restoring())
        assert (profile.identifier, profile.state) == (found[1], CameraState.REGISTERED)
        assert found[1] in {item.identifier for item in self._list(COORDINATOR)}

    @_step(
        Keyword.THEN,
        pattern=r"PACHA first warns what the undo will change and asks for confirmation",
    )
    def _warns_undo(self, found: re.Match[str]) -> None:
        del found
        preview = self.world.service.get_restore_undo_preview(COORDINATOR, self._restoring())
        assert preview.changes == (keyed(UndoChange.DELETED_AGAIN),)
        assert preview.blocked_by is None

    @_step(Keyword.THEN, pattern=rf"{_Q} is among the deleted cameras again")
    def _deleted_again(self, found: re.Match[str]) -> None:
        offer = self._offers()[found[1]]
        assert (offer.camera.camera, offer.needs_fix) == (self._restoring(), False)

    @_step(Keyword.THEN, pattern=rf"the new camera keeps the identifier {_Q}")
    def _newcomer_keeps(self, found: re.Match[str]) -> None:
        holder = self.world.service.get_camera_holding_identifier(COORDINATOR, found[1])
        assert holder is not None
        assert holder.camera != self._restoring()
        assert self.world.service.get_camera(COORDINATOR, holder.camera).identifier == found[1]

    # Checks of the dates allowed (E4).

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA says that the dates allowed run from {_DAY}(?:, the start of its current "
        rf"deployment,)? to {_DAY}",
    )
    def _says_dates(self, found: re.Match[str]) -> None:
        assert isinstance(self.refusal, EventDateOutsideAllowedDates), self.refusal
        assert self.window.attempt is not None
        camera, _ = self.window.attempt
        allowed = self.world.service.get_allowed_event_dates(COORDINATOR, camera)
        assert (allowed.earliest, allowed.latest) == (_day(found[1]), _day(found[2]))

    @_step(
        Keyword.THEN,
        pattern=r"PACHA records nothing(?: until the coordinator corrects the date)?",
    )
    def _records_nothing(self, found: re.Match[str]) -> None:
        del found
        assert self.window.attempt is not None, "no When step tried to record an event"
        assert self.window.before is not None
        camera, _ = self.window.attempt
        assert self.world.service.get_camera(COORDINATOR, camera) == self.window.before

    # Checks of a change saved meanwhile (E5).

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA shows {_Q} as it is now, with the change of 14:05",
    )
    def _shows_other_change(self, found: re.Match[str]) -> None:
        assert isinstance(self.refusal, CameraEditedMeanwhile), self.refusal
        profile = self._profile(found[1])
        assert profile.comment == self._other_comment()
        assert profile.comment != self._typed().comment

    def _other_comment(self) -> str:
        return self.scene.comments[self._typed().identifier]

    @_step(Keyword.THEN, pattern=rf"{_Q} carries both notes")
    def _both_notes(self, found: re.Match[str]) -> None:
        comment = self._profile(found[1]).comment or ""
        assert (self._typed().comment or "") in comment
        assert self._other_comment() in comment

    @_step(
        Keyword.THEN,
        pattern=rf"PACHA refuses the undo, because the last event of {_Q} is no longer the one "
        r"its window named",
    )
    def _undo_refused(self, found: re.Match[str]) -> None:
        assert isinstance(self.refusal, LastEventChanged), self.refusal
        last = self._profile(found[1]).events[-1]
        assert last.kind is CameraEventKind.RECOVERED

    @_step(Keyword.THEN, pattern=rf"PACHA shows {_Q} as it is now")
    def _shows_now(self, found: re.Match[str]) -> None:
        profile = self._profile(found[1])
        assert (profile.state, profile.events[-1].kind) == (
            CameraState.REGISTERED,
            CameraEventKind.RECOVERED,
        )

    @_step(Keyword.THEN, pattern=r"nothing is undone")
    def _nothing_undone(self, found: re.Match[str]) -> None:
        del found
        (camera,) = self._cameras_in_field()
        events = self.world.service.get_camera(COORDINATOR, camera).events
        assert not any(item.correcting for item in events)

    @_step(Keyword.THEN, pattern=r"PACHA's window names the event of 14:05")
    def _names_new_event(self, found: re.Match[str]) -> None:
        del found
        (camera,) = self._cameras_in_field()
        preview = self.world.service.get_undo_preview(COORDINATOR, camera)
        recovered = only_event(self.world, camera, CameraEventKind.RECOVERED)
        assert (preview.event, preview.event_kind) == (recovered, CameraEventKind.RECOVERED)
        assert self.window.named == recovered


@contextmanager
def open_world(folder: Path) -> Iterator[CamerasWorld]:
    """Open the computer's Field register in the folder, with an expert beside the coordinator."""
    with RegisterWorld.open(folder) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        yield CamerasWorld(world)
