"""The rules of the four Field register commands, each at its boundary, on the real SQLite file.

The contract bindings check each clause once. These tests check the rules behind the guards of
UC-12, UC-13 and UC-35: the local days of a place, the overlap of two deployments of a camera,
the far-coordinate warning, the periods without work and the reuse of recorded names.
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera, CameraEvent, Deployment, PeriodWithoutWork, Survey
from pacha.field_register.errors import DatesConflict, VisitAlreadyRegistered, WarningNotConfirmed
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.rules import FAR_FROM_OTHER_DEPLOYMENTS_KM, distance_km
from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraRow,
    ContributorRow,
    DeploymentRow,
    OwnerRow,
    PeriodWithoutWorkRow,
    SurveyRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import (
    CameraDetails,
    ContributorEntry,
    NewDeployment,
    NewStation,
    Period,
    Position,
    SurveyData,
)
from pacha.shared_kernel.enumerations import (
    ContributorKind,
    DeploymentWarning,
    SamplingDesign,
    VisitAction,
)
from pacha.shared_kernel.identifiers import CameraId, CardId, DeploymentId, SurveyId
from pacha.shared_kernel.values import Interval
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    KEY,
    NEAR,
    NOW,
    PLACED,
    UTC_MINUS_5,
    RegisterWorld,
    new_deployment,
    new_visit,
)

UTC_PLUS_10: Final = dt.timedelta(hours=10)
FROM_12_JANUARY: Final = Period(start=dt.date(2026, 1, 12), end=dt.date(2026, 12, 31))
FROM_1_MARCH: Final = Period(start=dt.date(2026, 3, 1), end=dt.date(2026, 12, 31))
RETRIEVED: Final = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)
CARD: Final = CardId(uuid.UUID(int=31))
ON_HAND: Final = frozenset({DeploymentWarning.FAR_COORDINATES})


def _local(day: dt.date, hour: int, offset: dt.timedelta = UTC_MINUS_5) -> dt.datetime:
    """Give an instant by its local day and hour at a place with the given offset from UTC."""
    return dt.datetime.combine(day, dt.time(hour), tzinfo=dt.timezone(offset))


def _record_deleted(world: RegisterWorld, entity: Survey | Camera | Deployment) -> None:
    """Record an object as deleted, as the delete commands of later tasks will."""
    deleted = dataclasses.replace(entity, deleted_at=NOW)
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, deleted)


def _deployment(world: RegisterWorld, deployment: DeploymentId) -> Deployment:
    with world.own.bound():
        return entity_of(Deployment, DeploymentRow.get_by_id(str(deployment)))


def _periods(world: RegisterWorld, deployment: DeploymentId) -> list[Interval[dt.datetime]]:
    rows = world.rows(PeriodWithoutWorkRow, PeriodWithoutWorkRow.deployment == str(deployment))
    with world.own.bound():
        return [entity_of(PeriodWithoutWork, row).period for row in rows]


def _visit(
    world: RegisterWorld,
    deployment: DeploymentId,
    moment: dt.datetime,
    action: VisitAction = VisitAction.REVISION,
    **changes: object,
) -> None:
    """Add a visit typed by hand, a revision unless the action says otherwise."""
    world.service.add_visit_by_hand(COORDINATOR, deployment, new_visit(action, moment, **changes))


def _ended_deployment(world: RegisterWorld) -> tuple[CameraId, SurveyId, DeploymentId]:
    """Place «CAM 207» on 15 May and retrieve it working on 16 June, so it is Registered again."""
    camera, survey = world.camera(), world.survey()
    deployment = world.deployment(camera, frozenset({survey}))
    _visit(world, deployment, RETRIEVED, action=VisitAction.RETRIEVAL)
    return camera, survey, deployment


def _refused_unless(
    allowed: bool,  # noqa: FBT001  # The helper reads like its condition: refused unless allowed.
    error: type[Exception],
) -> contextlib.AbstractContextManager[object]:
    """Expect the error unless the act is allowed."""
    return contextlib.nullcontext() if allowed else pytest.raises(error)


def _at_another_station(camera: CameraId, survey: SurveyId, start: dt.datetime) -> NewDeployment:
    place = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
    return new_deployment(camera, frozenset({survey}), start=start, place=place)


# UC-13 E5: a survey's nights are the place's local days (D-609).


@pytest.mark.parametrize(
    ("day", "hour", "survey"),
    [
        (dt.date(2026, 1, 11), 20, FROM_12_JANUARY),
        (dt.date(2026, 1, 11), 18, FROM_12_JANUARY),
        (dt.date(2026, 2, 28), 20, FROM_1_MARCH),
    ],
    ids=["11 January 20:00, already 12 January in UTC", "11 January 18:00", "28 February 20:00"],
)
def test_a_start_on_the_eve_of_the_survey_asks_for_the_confirmation(
    tmp_path: Path, day: dt.date, hour: int, survey: Period
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, chosen = world.camera(), world.survey(period=survey)
        # The window may give the start in UTC; the offset of the place still decides its day.
        start = _local(day, hour).astimezone(dt.UTC)
        request = new_deployment(camera, frozenset({chosen}), start=start)

        with pytest.raises(WarningNotConfirmed):
            world.service.create_deployment(COORDINATOR, request)

        assert not world.rows(DeploymentRow)


def test_a_morning_start_on_the_first_day_east_of_greenwich_needs_no_confirmation(
    tmp_path: Path,
) -> None:
    # 1 March at 08:00 at UTC+10 is still 28 February in UTC.
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey(period=FROM_1_MARCH)
        start = _local(dt.date(2026, 3, 1), 8, UTC_PLUS_10)
        request = new_deployment(camera, frozenset({survey}), start=start)

        world.place(request.model_copy(update={"utc_offset": UTC_PLUS_10}))

        assert len(world.rows(DeploymentRow)) == 1


def test_an_open_deployment_counts_its_nights_up_to_today(tmp_path: Path) -> None:
    # The survey ended on 31 March and the camera still stands on 19 October, so its nights since
    # 1 April fall outside every survey, although its first night falls inside.
    spring = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 3, 31))
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey(period=spring)
        request = new_deployment(camera, frozenset({survey}), start=_local(dt.date(2026, 3, 1), 9))

        with pytest.raises(WarningNotConfirmed):
            world.service.create_deployment(COORDINATOR, request)


def test_an_open_deployment_counts_up_to_the_local_today_in_the_evening(tmp_path: Path) -> None:
    # 19 October at 21:00 at UTC-5 is already 20 October in UTC. Today is still 19 October at the
    # place, so the last night counted is that of 18 October, the survey's last day.
    until_18_october = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 10, 18))
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey(period=until_18_october)
        world.clock.advance(_local(dt.date(2026, 10, 19), 21) - NOW)
        request = new_deployment(camera, frozenset({survey}), start=_local(dt.date(2026, 10, 1), 9))

        world.place(request)

        assert len(world.rows(DeploymentRow)) == 1


def test_a_confirmed_start_outside_the_surveys_creates_the_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey(period=FROM_12_JANUARY)
        request = new_deployment(camera, frozenset({survey}), start=_local(dt.date(2026, 1, 8), 10))
        warned = frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS})

        world.place(request.model_copy(update={"acknowledged_warnings": warned}))

        assert len(world.rows(DeploymentRow)) == 1


# UC-13 E4: a new station far from every station of its surveys.


def _south_of_here(km: float) -> Position:
    """Give the position at the given distance south of HERE, on its meridian."""
    one_degree = distance_km(HERE, Position(latitude=HERE.latitude - 1, longitude=HERE.longitude))
    return Position(latitude=HERE.latitude - km / one_degree, longitude=HERE.longitude)


def _far(world: RegisterWorld, survey: SurveyId, code: str, km: float) -> NewDeployment:
    """Ask to place a new camera at a new station the given distance south of «ST22»."""
    place = NewStation(code=code, location_name="Lower ridge", coordinates=_south_of_here(km))
    return new_deployment(world.camera(f"CAM 2{code[-2:]}"), frozenset({survey}), place=place)


@pytest.mark.parametrize(
    ("km", "warned", "deployments"),
    [
        (FAR_FROM_OTHER_DEPLOYMENTS_KM - 0.5, frozenset(), 2),
        (FAR_FROM_OTHER_DEPLOYMENTS_KM + 0.5, frozenset(), 1),
        (FAR_FROM_OTHER_DEPLOYMENTS_KM + 0.5, ON_HAND, 2),
    ],
    ids=["just inside the distance", "just past it", "past it and confirmed"],
)
def test_a_station_past_the_distance_needs_the_confirmation(
    tmp_path: Path, km: float, warned: frozenset[DeploymentWarning], deployments: int
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        world.deployment(world.camera(), frozenset({survey}))
        request = _far(world, survey, "ST23", km).model_copy(
            update={"acknowledged_warnings": warned}
        )

        with _refused_unless(deployments == 2, WarningNotConfirmed):
            world.place(request)

        assert len(world.rows(DeploymentRow)) == deployments


def test_the_nearest_station_of_the_surveys_decides_the_distance(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        world.deployment(world.camera(), frozenset({survey}))
        far_away = _far(world, survey, "ST24", 300.0)
        world.place(far_away.model_copy(update={"acknowledged_warnings": ON_HAND}))

        world.place(_far(world, survey, "ST23", FAR_FROM_OTHER_DEPLOYMENTS_KM - 0.5))

        assert len(world.rows(DeploymentRow)) == 3


# UC-13 E2 and I-06: a camera stands in one deployment at a time.


def test_a_start_inside_another_deployment_of_the_camera_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey, _ = _ended_deployment(world)
        request = _at_another_station(camera, survey, RETRIEVED - dt.timedelta(days=1))

        with pytest.raises(DatesConflict):
            world.service.create_deployment(COORDINATOR, request)

        assert len(world.rows(DeploymentRow)) == 1


def test_a_start_at_the_end_of_the_cameras_last_deployment_is_allowed(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey, _ = _ended_deployment(world)

        world.place(_at_another_station(camera, survey, RETRIEVED))

        assert len(world.rows(DeploymentRow)) == 2


def test_a_deleted_deployment_holds_no_dates(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey, first = _ended_deployment(world)
        _record_deleted(world, _deployment(world, first))

        world.place(_at_another_station(camera, survey, RETRIEVED - dt.timedelta(days=1)))

        assert len(world.rows(DeploymentRow, DeploymentRow.deleted_at.is_null())) == 1


# UC-13 V11: what a visit typed by hand finds and changes (D-649, D-664, D-666).


def test_a_retrieval_that_finds_the_camera_off_adds_a_period_without_work(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = world.deployment(world.camera(), frozenset({world.survey()}))

        _visit(world, deployment, RETRIEVED, action=VisitAction.RETRIEVAL, camera_on=False)

        assert _periods(world, deployment) == [Interval(PLACED, RETRIEVED)]


def test_a_swap_that_finds_the_camera_off_adds_no_period(tmp_path: Path) -> None:
    # A swap takes the camera out whatever it found, so no period starts (Q15 of
    # add_visit_by_hand).
    with RegisterWorld.open(tmp_path) as world:
        deployment = world.deployment(world.camera(), frozenset({world.survey()}))
        brought = world.camera("CAM 216")

        _visit(
            world,
            deployment,
            RETRIEVED,
            action=VisitAction.SWAP,
            camera_on=False,
            camera_brought=brought,
        )

        assert _periods(world, deployment) == []


def test_the_period_starts_at_the_last_visit_that_found_the_camera_on(tmp_path: Path) -> None:
    revised = dt.datetime(2026, 6, 1, 15, 0, tzinfo=dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        deployment = world.deployment(world.camera(), frozenset({world.survey()}))
        _visit(world, deployment, revised)

        _visit(world, deployment, RETRIEVED, action=VisitAction.RETRIEVAL, camera_on=False)

        assert _periods(world, deployment) == [Interval(revised, RETRIEVED)]


def test_a_visit_after_the_end_of_its_deployment_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _, _, deployment = _ended_deployment(world)

        with pytest.raises(DatesConflict):
            _visit(world, deployment, RETRIEVED + dt.timedelta(days=1))

        assert len(world.rows(VisitRow)) == 2


@pytest.mark.parametrize(
    "imported", [frozenset({CARD}), frozenset()], ids=["imported", "not yet imported"]
)
def test_a_visit_links_only_a_card_that_media_imported(
    tmp_path: Path, imported: frozenset[CardId]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = world.deployment(world.camera(), frozenset({world.survey()}))
        world.cards.imported.update(imported)

        _visit(world, deployment, RETRIEVED, card_out=CARD)

        (visit,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        assert visit.card_taken_out == (str(CARD) if imported else None)


# FR1-8: a visit typed by hand dates its event and its new deployment by the place's local day.


def _brought_by(world: RegisterWorld, action: VisitAction) -> dict[str, object]:
    """Give what a visit brings: «CAM 216» for a swap, the station «ST23» for a relocation."""
    if action is VisitAction.SWAP:
        return {"camera_brought": world.camera("CAM 216")}
    if action is VisitAction.RELOCATION:
        return {
            "new_station": NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
        }
    return {}


def _evening_visit(world: RegisterWorld, action: VisitAction) -> DeploymentId:
    """Place «CAM 207» at «ST22», then visit it on 16 June at 20:00 at UTC-5, given in UTC."""
    deployment = world.deployment(world.camera(), frozenset({world.survey()}))
    # 16 June at 20:00 at UTC-5 is 17 June at 01:00 in UTC, the form the window may give.
    evening = _local(dt.date(2026, 6, 16), 20).astimezone(dt.UTC)
    _visit(world, deployment, evening, action=action, **_brought_by(world, action))
    return deployment


@pytest.mark.parametrize("action", [VisitAction.RETRIEVAL, VisitAction.SWAP], ids=str)
def test_an_evening_visit_dates_its_camera_event_by_the_local_day(
    tmp_path: Path, action: VisitAction
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _evening_visit(world, action)

        (row,) = world.rows(CameraEventRow, CameraEventRow.visit.is_null(is_null=False))
        with world.own.bound():
            event = entity_of(CameraEvent, row)
    assert event.date == dt.date(2026, 6, 16)


@pytest.mark.parametrize(
    ("action", "code"),
    [
        (VisitAction.SWAP, "ST22 CAM 216 2026-06-16"),
        (VisitAction.RELOCATION, "ST23 CAM 207 2026-06-16"),
    ],
    ids=["swap", "relocation"],
)
def test_an_evening_visit_names_its_new_deployment_by_the_local_day(
    tmp_path: Path, action: VisitAction, code: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first = _evening_visit(world, action)

        (started,) = world.rows(DeploymentRow, DeploymentRow.id != str(first))
    assert started.code == code


# UC-13 E15: one visit per camera, station, local day and action (D-654, D-678).


@pytest.mark.parametrize(
    ("first", "revisions"),
    [
        (_local(dt.date(2026, 5, 16), 9).astimezone(dt.UTC), 1),
        (_local(dt.date(2026, 5, 17), 10).astimezone(dt.UTC), 2),
    ],
    ids=["same local day", "next local day, same day in UTC"],
)
def test_a_repeated_visit_reads_the_local_day(
    tmp_path: Path, first: dt.datetime, revisions: int
) -> None:
    # 16 May at 20:00 at UTC-5 is 17 May at 01:00 in UTC, the form in which the window may give it.
    evening = _local(dt.date(2026, 5, 16), 20).astimezone(dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        deployment = world.deployment(world.camera(), frozenset({world.survey()}))
        _visit(world, deployment, first)

        with _refused_unless(revisions == 2, VisitAlreadyRegistered):
            _visit(world, deployment, evening)

        made = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        assert len(made) == revisions


def test_the_same_day_and_action_at_another_station_is_no_repeat(tmp_path: Path) -> None:
    morning = dt.datetime(2026, 5, 16, 15, 0, tzinfo=dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        first = world.deployment(world.camera(), frozenset({world.survey()}))
        _visit(world, first, morning)
        place = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
        moved = morning + dt.timedelta(hours=1)
        _visit(world, first, moved, action=VisitAction.RELOCATION, new_station=place)
        (second,) = world.rows(DeploymentRow, DeploymentRow.id != str(first))

        _visit(world, DeploymentId(uuid.UUID(second.id)), moved + dt.timedelta(hours=1))

        revisions = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        assert len(revisions) == 2


# UC-12 and UC-35: names that a camera or a survey reuses or frees.


def _details(identifier: str) -> CameraDetails:
    return CameraDetails(
        identifier=identifier,
        camera_make="Fieldcam",
        camera_model=None,
        owner="Highland Nature Trust",
        serial_number=None,
        comment=None,
    )


def test_a_second_camera_reuses_the_recorded_make_and_owner(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_camera(COORDINATOR, _details("CAM 207"))

        world.service.create_camera(COORDINATOR, _details("CAM 216"))

        (make,), (owner,) = world.rows(CameraMakeRow), world.rows(OwnerRow)
        cameras = world.rows(CameraRow)
        assert {(row.camera_make, row.owner) for row in cameras} == {(make.id, owner.id)}


def test_a_deleted_camera_frees_its_identifier(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first = world.camera("CAM 207")
        with world.own.bound():
            camera = entity_of(Camera, CameraRow.get_by_id(str(first)))
        _record_deleted(world, camera)

        world.service.create_camera(COORDINATOR, _details("CAM 207"))

        assert len(world.rows(CameraRow, CameraRow.deleted_at.is_null())) == 1


def test_a_deleted_survey_frees_its_name(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first = world.survey()
        with world.own.bound():
            survey = entity_of(Survey, SurveyRow.get_by_id(str(first)))
        _record_deleted(world, survey)

        world.survey()

        assert len(world.rows(SurveyRow, SurveyRow.deleted_at.is_null())) == 1


@pytest.mark.parametrize(
    ("typed_kind", "kind"),
    [(ContributorKind.INSTITUTION, ContributorKind.INSTITUTION), (None, ContributorKind.PERSON)],
    ids=["marked as an institution", "unmarked"],
)
def test_a_typed_contributor_keeps_the_kind_it_was_given(
    tmp_path: Path, typed_kind: ContributorKind | None, kind: ContributorKind
) -> None:
    entry = ContributorEntry(
        member=None, typed_name="Highland Nature Trust", typed_kind=typed_kind, role="funder"
    )
    data = SurveyData(
        name="Dry season 2026",
        period=FROM_1_MARCH,
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(entry,),
    )
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_survey(COORDINATOR, data)

        (contributor,) = world.rows(ContributorRow)
        assert contributor.kind == kind.value
