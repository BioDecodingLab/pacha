"""The queries of Manage deployments on the register's real SQLite file (UC-13).

Each test arranges the deployments through the commands, as a coordinator would, and reads them
through the queries, which change nothing (D-1057). The tests check the facts that the contract
bindings leave to the rules: what each role sees, what the effort leaves out, the conflicts of a
restore with their fixes, and the offer to reopen a replaced deployment.
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.camera_views import code_only_place
from pacha.field_register.domain import Carcass, Deployment, EpicollectEntry, Purpose, Visit
from pacha.field_register.errors import DeploymentEditedMeanwhile
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.tables import DeploymentRow, PurposeVisitsRow, StationRow, VisitRow
from pacha.shared_kernel.dtos import (
    CameraEventRecord,
    CarcassView,
    DatesToCheck,
    DeploymentFilter,
    EntryAnswer,
    NewStation,
    OpenBatchHold,
    Period,
    Position,
    SequenceStateCount,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    CardProblem,
    CoordinateProblemKind,
    DateConflictKind,
    DeploymentWarning,
    EffortExclusionKind,
    RetrievalResult,
    Role,
    SequenceState,
    VisitAction,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BatchCode, DeploymentId, PersonId, SurveyId, VisitId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.deployment_queries import joined_pair, swapped
from tests.contract_bindings.field_register.queries import OPEN_NIGHTS
from tests.contract_bindings.field_register.scenes import (
    SECOND_COORDINATOR,
    change,
    placed,
    retrieve,
)
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    HERE,
    KEY,
    NEAR,
    NOW,
    ORGANISATION,
    PLACED,
    RegisterWorld,
    new_deployment,
    new_visit,
)
from tests.support.field_register_reactions import Scene, card, failure, hand

EXPERT = PersonId(uuid.UUID(int=4))
_UTC = dt.UTC


def _delete(world: RegisterWorld, deployment: DeploymentId) -> None:
    world.service.delete_deployment(
        COORDINATOR, deployment, reopen_replaced_deployment=False, warning_confirmed=False
    )


def _local_midnight(month: int, day: int) -> dt.datetime:
    """Give the instant at which a day starts at the places of these tests, at UTC-5."""
    return dt.datetime(2026, month, day, 5, 0, tzinfo=_UTC)


# What a role sees of a deployment (UC-13 Retrieve, D-672).


def test_each_role_reads_the_deployment_at_its_own_distance(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        camera, survey = world.camera(), world.survey()
        request = new_deployment(camera, frozenset({survey})).model_copy(
            update={"set_up_by": frozenset({"Ana", "Beto"})}
        )
        deployment = world.place(request)
        (visit,) = world.rows(VisitRow)
        world.kept_answer(VisitId(uuid.UUID(visit.id)), "Lluvia")

        seen = {
            "coordinator": world.service.get_deployment(COORDINATOR, deployment),
            "expert": world.service.get_deployment(EXPERT, deployment),
            "annotator": world.service.get_deployment(ANNOTATOR, deployment),
        }

    assert seen["coordinator"].place.exact_coordinates == HERE
    assert seen["coordinator"].place.location_name == "Upper lookout"
    assert seen["coordinator"].set_up_by == frozenset({"Ana", "Beto"})
    assert seen["coordinator"].visits[0].answers == (
        EntryAnswer(question="Observaciones", answer="Lluvia", kept_as_written=True),
    )
    assert seen["expert"].place.generalised_position == HERE
    assert (seen["expert"].place.exact_coordinates, seen["expert"].place.location_name) == (
        None,
        None,
    )
    assert (seen["expert"].set_up_by, seen["expert"].visits[0].answers) == (None, ())
    assert seen["annotator"].place == code_only_place("ST22")
    assert seen["annotator"].set_up_by is None


def test_a_protected_station_shows_an_expert_its_position_at_about_11_km(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        scene = placed(world)
        station = world.station_of(scene.deployment)
        with world.own.bound():
            # A sensitive species recorded at the station protects it (D-949).
            StationRow.update(protected_since=to_column(PLACED)).where(
                StationRow.id == str(station)
            ).execute()
        wanted = DeploymentFilter(
            survey=scene.survey, camera=None, state=None, period=None, purposes=frozenset()
        )

        detail = world.service.get_deployment(EXPERT, scene.deployment)
        (listed,) = world.service.list_deployments(EXPERT, wanted)
        coordinator = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert listed.place is not None
    shown = Position(latitude=-0.6, longitude=-78.3)
    assert [detail.place.generalised_position, listed.place.generalised_position] == [shown, shown]
    assert coordinator.place.exact_coordinates == HERE


@pytest.mark.parametrize(("weight", "shown_as"), [(35.5, "35.5"), (12.0, "12")])
def test_a_deployment_shows_the_purposes_and_the_carcass_that_its_visits_mark(
    tmp_path: Path, weight: float, shown_as: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(scene.deployment))
        with world.own.bound():
            current = entity_of(Deployment, row)
        purpose = Purpose.create("Cambio de pilas", ORGANISATION)
        # An Epicollect visit marks purposes; the constructor of a visit typed by hand refuses them.
        visit = dataclasses.replace(
            Visit.create(PLACED + dt.timedelta(days=30), VisitAction.REVISION, current),
            added_by_hand=False,
        )
        carcass = Carcass.create(
            supplied=False, visit=visit, animal="Venado", weight=weight, state="fresco"
        )
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(
            COORDINATOR, purpose, visit, carcass
        )
        with world.own.bound():
            # The import writes the link of association A47 with the visit's record.
            # pylint: disable-next=no-value-for-parameter  # Peewee's query classes lack stubs.
            PurposeVisitsRow.insert(purpose=str(purpose.id), visit=str(visit.id)).execute()

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert shown.purposes == frozenset({"Cambio de pilas"})
    assert shown.carcass == CarcassView(
        supplied=False, animal="Venado", weight=shown_as, state="fresco"
    )
    assert [x.action for x in shown.visits] == [VisitAction.PLACEMENT, VisitAction.REVISION]


def test_a_deployment_shows_the_sequences_that_annotation_counts_by_state(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        counts = [
            SequenceStateCount(state=SequenceState.UNANNOTATED, count=7),
            SequenceStateCount(state=SequenceState.COMPLETE, count=2),
        ]
        world.work.sequences[scene.deployment] = counts

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert shown.sequence_counts == tuple(counts)


def test_a_deployment_ended_without_media_shows_why(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=True)
        world.service.record_deployment_without_media(
            COORDINATOR, scene.deployment, "La tarjeta no se pudo leer"
        )

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert shown.no_media_reason == "La tarjeta no se pudo leer"


def test_a_deployment_lists_its_surveys_by_name_and_its_visits_by_time(tmp_path: Path) -> None:
    names = ["Wet 2026", "Dry 2026", "Autumn 2026", "Zenith 2026"]
    with RegisterWorld.open(tmp_path) as world:
        surveys = frozenset(world.survey(name) for name in names)
        deployment = world.place(new_deployment(world.camera(), surveys))
        # The later revision is typed first, so the order of the rows is not the order of time.
        for days in (60, 30):
            revision = new_visit(VisitAction.REVISION, PLACED + dt.timedelta(days=days))
            world.service.add_visit_by_hand(COORDINATOR, deployment, revision)

        shown = world.service.get_deployment(COORDINATOR, deployment)

    assert [x.survey_name for x in shown.survey_efforts] == sorted(names)
    assert [x.moment for x in shown.visits] == sorted(x.moment for x in shown.visits)
    assert len(shown.visits) == 3


def test_the_answers_that_the_team_typed_come_in_the_order_of_their_question_and_text(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey()
        deployment = world.place(new_deployment(camera, frozenset({survey})))
        (visit,) = world.rows(VisitRow)
        # The question that sorts first is typed last, so neither the order of arrival nor the
        # order of the texts alone gives the order shown.
        for question, text in (
            ("Observaciones", "Viento"),
            ("Observaciones", "Lluvia"),
            ("Estado", "Tapa"),
        ):
            world.kept_answer(VisitId(uuid.UUID(visit.id)), text, question=question)

        shown = world.service.get_deployment(COORDINATOR, deployment)

    assert [(x.question, x.answer) for x in shown.visits[0].answers] == [
        ("Estado", "Tapa"),
        ("Observaciones", "Lluvia"),
        ("Observaciones", "Viento"),
    ]


def test_a_visit_shows_the_mark_of_an_entry_that_left_epicollect_to_every_role(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        scene = placed(world)
        for days in (30, 60):
            revision = new_visit(VisitAction.REVISION, PLACED + dt.timedelta(days=days))
            world.service.add_visit_by_hand(COORDINATOR, scene.deployment, revision)
        with world.own.bound():
            visits = sorted(
                (entity_of(Visit, row) for row in world.rows(VisitRow)), key=lambda x: x.moment
            )
        # The placement's entry left Epicollect and she kept the visit (UC-13 V16.5); the first
        # revision's entry is still there; the second revision was typed by hand and has none.
        left, there = (
            EpicollectEntry.create(f"entry-{n}", NOW, NOW, NOW, "ST22", visit, COORDINATOR)
            for n, visit in enumerate(visits[:2])
        )
        marked = left.change_no_longer_in_epicollect(no_longer_in_epicollect=True)
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, marked, there)

        marks = {
            role: [
                x.no_longer_in_epicollect
                for x in world.service.get_deployment(who, scene.deployment).visits
            ]
            for role, who in (("coordinator", COORDINATOR), ("expert", EXPERT))
        }

    assert marks == {"coordinator": [True, False, False], "expert": [True, False, False]}


def test_a_survey_counts_only_the_nights_of_the_deployment_inside_its_own_period(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera()
        # The deployment stands from 15 May to today; the survey ends on 31 May (D-609).
        survey = world.survey(
            "May 2026", Period(start=dt.date(2026, 5, 1), end=dt.date(2026, 5, 31))
        )
        outside = frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS})
        request = new_deployment(camera, frozenset({survey}))
        deployment = world.place(request.model_copy(update={"acknowledged_warnings": outside}))

        shown = world.service.get_deployment(COORDINATOR, deployment)

    # The nights of 15 to 31 May, both days included, are 17.
    assert [x.trap_nights for x in shown.survey_efforts] == [17]
    assert shown.trap_nights == OPEN_NIGHTS


def test_a_deleted_deployment_can_still_be_read_and_stands_in_no_group(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _delete(world, scene.deployment)

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert (shown.deployment, shown.group) == (scene.deployment, None)


def test_a_deployment_with_no_visit_that_marks_a_purpose_shows_none(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert (shown.purposes, shown.carcass) == (frozenset(), None)


# What the effort leaves out (UC-13 V7, V12, D-648, D-668).


def test_a_period_without_work_leaves_its_nights_out_of_every_count(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.record_period_without_work(
            COORDINATOR,
            scene.deployment,
            Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27)),
            "La cámara se cayó",
            warning_confirmed=False,
        )

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)
        (listed,) = world.service.list_deployments(
            COORDINATOR,
            DeploymentFilter(
                survey=scene.survey, camera=None, state=None, period=None, purposes=frozenset()
            ),
        )

    assert (shown.trap_nights, listed.trap_nights) == (OPEN_NIGHTS - 7, OPEN_NIGHTS - 7)
    assert [x.trap_nights for x in shown.survey_efforts] == [OPEN_NIGHTS - 7]
    (excluded,) = shown.effort_exclusions
    assert (excluded.kind, excluded.reason) == (
        EffortExclusionKind.PERIOD_WITHOUT_WORK,
        "La cámara se cayó",
    )
    assert excluded.period == Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27))


def test_the_nights_of_an_unreadable_card_leave_the_effort_and_show_as_worked_without_data(
    tmp_path: Path,
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        period = Interval(_local_midnight(7, 2), _local_midnight(8, 27))
        hand(world, card(world, 1, first, period), failure(world, 1, CardProblem.UNREADABLE))

        shown = world.service.get_deployment(COORDINATOR, first)

    # The deployment counts the 157 nights of its stay less the 56 nights of the card (UC-13 V12).
    assert (shown.trap_nights, [x.trap_nights for x in shown.survey_efforts]) == (101, [101])
    (excluded,) = shown.effort_exclusions
    assert excluded.kind is EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA
    assert excluded.period == Period(start=dt.date(2026, 7, 2), end=dt.date(2026, 8, 27))


# Where a camera stands (UC-13 E1).


def test_a_camera_stands_at_its_station_since_the_local_day_of_its_placement(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey()
        # 02:00 UTC on 16 May is 21:00 on 15 May at UTC-5, the day that the camera went out.
        evening = dt.datetime(2026, 5, 16, 2, 0, tzinfo=_UTC)
        world.deployment(camera, frozenset({survey}), start=evening)

        status = world.service.get_camera_status(COORDINATOR, camera)

    assert (status.state, status.station, status.since) == (
        CameraState.DEPLOYED,
        "ST22",
        dt.date(2026, 5, 15),
    )


def test_a_camera_that_stands_nowhere_shows_the_date_of_its_last_event(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = swapped(world)

        retrieved = world.service.get_camera_status(COORDINATOR, scene.first.camera)
        registered = world.service.get_camera_status(COORDINATOR, world.camera("CAM 208"))

    # CAM 207 was retrieved on 25 May; CAM 208 was registered on the day of the clock, 19 October.
    assert (retrieved.state, retrieved.station, retrieved.since) == (
        CameraState.REGISTERED,
        None,
        dt.date(2026, 5, 25),
    )
    assert (registered.station, registered.since) == (None, dt.date(2026, 10, 19))


# The warnings before a deletion and the checks of the dates (UC-13 E2, E3, E4, E12).


def test_the_open_batches_of_a_deletion_warning_come_in_the_order_of_their_codes(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = placed(world).deployment
        world.work.holds[deployment] = [
            OpenBatchHold(batch=BatchCode("B26-0914-b81e"), sequence_count=14),
            OpenBatchHold(batch=BatchCode("B26-0903-4f2a"), sequence_count=21),
        ]

        warning = world.service.get_deployment_deletion_warning(COORDINATOR, deployment)

    assert [(x.batch, x.sequence_count) for x in warning.open_batch_holds] == [
        (BatchCode("B26-0903-4f2a"), 21),
        (BatchCode("B26-0914-b81e"), 14),
    ]


def test_dates_that_clash_in_three_ways_name_each_conflict(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        later = world.clock.now() + dt.timedelta(days=3)
        dates = DatesToCheck(
            camera=scene.camera,
            deployment=scene.deployment,
            start=later,
            end=later - dt.timedelta(days=1),
            visit_moment=PLACED - dt.timedelta(days=1),
        )

        found = world.service.list_date_conflicts(COORDINATOR, dates)

    assert [(x.kind, x.conflicting_deployment) for x in found] == [
        (DateConflictKind.DATE_IN_FUTURE, None),
        (DateConflictKind.END_BEFORE_START, None),
        (DateConflictKind.VISIT_BEFORE_PLACEMENT, None),
    ]


def test_an_overlap_names_the_deployment_it_meets_but_not_the_deployment_itself(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        own = DatesToCheck(
            camera=scene.camera,
            deployment=scene.deployment,
            start=PLACED,
            end=None,
            visit_moment=None,
        )

        own_dates = world.service.list_date_conflicts(COORDINATOR, own)
        others = world.service.list_date_conflicts(
            COORDINATOR, own.model_copy(update={"deployment": None})
        )

    assert own_dates == []
    (overlap,) = others
    assert overlap.conflicting_deployment is not None
    assert overlap.conflicting_deployment.deployment == scene.deployment


def test_only_the_overlap_names_a_deployment_when_other_conflicts_stand_beside_it(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        later = world.clock.now() + dt.timedelta(days=3)
        dates = DatesToCheck(
            camera=scene.camera, deployment=None, start=PLACED, end=later, visit_moment=None
        )

        found = world.service.list_date_conflicts(COORDINATOR, dates)

    assert [(x.kind, x.conflicting_deployment is not None) for x in found] == [
        (DateConflictKind.DATE_IN_FUTURE, False),
        (DateConflictKind.OVERLAPS_OTHER_DEPLOYMENT, True),
    ]


def test_an_overlap_names_the_earliest_deployment_that_a_wide_period_meets(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieved = PLACED + dt.timedelta(days=10)
        world.service.update_deployment(
            COORDINATOR,
            scene.deployment,
            change(end=retrieved, retrieval_result=RetrievalResult.RETRIEVED_WORKING),
        )
        second = _record_inside(world, scene.deployment, 28)
        dates = DatesToCheck(
            camera=scene.camera,
            deployment=None,
            start=PLACED + dt.timedelta(days=1),
            end=PLACED + dt.timedelta(days=20),
            visit_moment=None,
        )

        found = world.service.list_date_conflicts(COORDINATOR, dates)

    (overlap,) = found
    assert overlap.conflicting_deployment is not None
    assert overlap.conflicting_deployment.deployment == scene.deployment
    assert overlap.conflicting_deployment.deployment != second.id


def test_missing_and_out_of_range_coordinates_are_each_a_problem(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()

        missing = world.service.list_coordinate_problems(COORDINATOR, None, {survey})
        invalid = world.service.list_coordinate_problems(
            COORDINATOR, Position(latitude=-95.0, longitude=-78.3), {survey}
        )

    assert ([x.kind for x in missing], [x.kind for x in invalid]) == (
        [CoordinateProblemKind.MISSING],
        [CoordinateProblemKind.INVALID],
    )


def test_coordinates_near_the_survey_s_deployments_are_no_problem(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)

        found = world.service.list_coordinate_problems(COORDINATOR, NEAR, {scene.survey})

    assert not found


def test_a_period_outside_the_deployment_still_counts_the_media_and_nights_it_covers(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = placed(world).deployment
        world.media.add(
            deployment,
            dt.datetime(2026, 5, 16, 12, 0, tzinfo=_UTC),
            dt.datetime(2026, 5, 18, 12, 0, tzinfo=_UTC),
        )
        world.media.add_videos(deployment, dt.datetime(2026, 5, 17, 12, 0, tzinfo=_UTC))

        check = world.service.get_period_without_work_check(
            COORDINATOR, deployment, Period(start=dt.date(2026, 5, 10), end=dt.date(2026, 5, 20))
        )

    # The contract counts each figure from the days as typed: 10 nights, from 10 to 20 May, though
    # the deployment starts on 15 May (UC-13 E12.1).
    assert (check.outside_deployment, check.photo_count, check.video_count) == (True, 2, 1)
    assert check.nights_left_out == 10


def test_a_period_that_covers_no_night_is_no_period_outside(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = placed(world).deployment

        check = world.service.get_period_without_work_check(
            COORDINATOR, deployment, Period(start=dt.date(2026, 5, 20), end=dt.date(2026, 5, 20))
        )

    assert (check.outside_deployment, check.nights_left_out) == (False, 0)


@pytest.mark.parametrize(
    "days",
    [
        Period(start=dt.date(2026, 6, 3), end=dt.date(2026, 6, 3)),
        Period(start=dt.date(2026, 6, 5), end=dt.date(2026, 6, 2)),
        Period(start=dt.date(2026, 5, 1), end=dt.date(2026, 5, 1)),
    ],
    ids=["one day after the end", "last day before the first", "one day before the placement"],
)
def test_a_period_that_covers_no_night_still_reports_that_its_days_fall_outside(
    tmp_path: Path, days: Period
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment = placed(world).deployment
        retrieve(world, deployment, camera_on=True)

        check = world.service.get_period_without_work_check(COORDINATOR, deployment, days)

    # The deployment runs from 15 to 25 May; the contract reads the days alone, so the screen warns
    # of the days outside before the coordinator corrects the end (UC-13 E12.1).
    assert (check.outside_deployment, check.nights_left_out) == (True, 0)


def _record_inside(world: RegisterWorld, first: DeploymentId, day: int) -> Deployment:
    """Record, as another computer would, a second deployment of the camera that starts on a day.

    The second deployment copies the first one's camera and station, starts on that day of May
    and has no end, so it overlaps every period after it (I-06).
    """
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(first))
    with world.own.bound():
        placed_first = entity_of(Deployment, row)
    inside = dataclasses.replace(
        placed_first,
        id=DeploymentId(uuid.uuid4()),
        code=f"ST22 CAM 207 2026-05-{day}",
        period=Interval(dt.datetime(2026, 5, day, 14, 30, tzinfo=_UTC), None),
    )
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, inside)
    return inside


def test_a_period_names_the_other_deployment_of_the_camera_that_it_overlaps(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        inside = _record_inside(world, scene.deployment, 21)

        check = world.service.get_period_without_work_check(
            COORDINATOR,
            scene.deployment,
            Period(start=dt.date(2026, 5, 22), end=dt.date(2026, 5, 24)),
        )

    assert check.overlapping_deployment is not None
    assert check.overlapping_deployment.deployment == inside.id


def _out_again(world: RegisterWorld) -> tuple[DeploymentId, DeploymentId]:
    """End CAM 207's deployment at ST22 on 25 May and send it out again to ST23 on 1 June."""
    scene = placed(world)
    retrieve(world, scene.deployment, camera_on=True)
    ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
    june = new_deployment(
        scene.camera,
        frozenset({scene.survey}),
        start=PLACED + dt.timedelta(days=17),
        place=ridge,
    )
    return scene.deployment, world.place(june)


def test_a_period_that_runs_past_the_end_names_the_next_deployment_of_the_camera(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first, second = _out_again(world)
        world.media.add(first, dt.datetime(2026, 5, 22, 12, 0, tzinfo=_UTC))

        check = world.service.get_period_without_work_check(
            COORDINATOR, first, Period(start=dt.date(2026, 5, 20), end=dt.date(2026, 6, 3))
        )

    assert check.outside_deployment is True
    assert check.overlapping_deployment is not None
    assert check.overlapping_deployment.deployment == second
    assert (check.photo_count, check.nights_left_out) == (1, 14)


def test_a_period_that_starts_before_the_deployment_names_the_camera_s_earlier_one(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first, second = _out_again(world)

        check = world.service.get_period_without_work_check(
            COORDINATOR, second, Period(start=dt.date(2026, 5, 20), end=dt.date(2026, 6, 3))
        )

    assert check.outside_deployment is True
    assert check.overlapping_deployment is not None
    assert check.overlapping_deployment.deployment == first


def test_a_period_that_covers_no_night_names_no_overlap_and_no_medium(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _record_inside(world, scene.deployment, 21)
        world.media.add(scene.deployment, dt.datetime(2026, 5, 22, 12, 0, tzinfo=_UTC))

        check = world.service.get_period_without_work_check(
            COORDINATOR,
            scene.deployment,
            Period(start=dt.date(2026, 5, 22), end=dt.date(2026, 5, 22)),
        )

    assert (check.overlapping_deployment, check.photo_count, check.nights_left_out) == (None, 0, 0)


def test_an_open_stay_counts_its_nights_outside_the_survey_up_to_today(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        zone = dt.timezone(dt.timedelta(hours=-5))
        start = dt.datetime(2025, 12, 29, 9, 0, tzinfo=zone)

        check = world.service.get_survey_period_check(COORDINATOR, start, None, {survey})

    # The nights of 29, 30 and 31 December fall before the survey; the rest, up to 19 October,
    # fall inside it (UC-13 E5).
    assert check.nights_outside_all_surveys == 3


# Which deployment a new one continues, and which it replaced (UC-13 V1, V17).


def test_a_proposal_for_a_deployment_that_was_never_recorded_is_an_unknown_identifier(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        station = world.station_of(scene.deployment)

        with pytest.raises(UnknownIdentifierError):
            world.service.get_proposed_previous_deployment(
                COORDINATOR, scene.camera, station, PLACED + dt.timedelta(days=1)
            )


def test_the_reopen_offer_is_withdrawn_when_the_replacement_holds_media(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        pair = swapped(world)
        world.media.counts[pair.second] = 3

        offer = world.service.get_reopen_offer(COORDINATOR, pair.second)

    assert offer.offer_available is False
    assert offer.replaced_deployment is not None


def test_the_offer_is_withdrawn_once_the_replaced_camera_went_out_again(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        pair = swapped(world)
        survey = frozenset({pair.first.survey})
        ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
        later = PLACED + dt.timedelta(days=30)
        world.place(new_deployment(pair.first.camera, survey, start=later, place=ridge))

        offer = world.service.get_reopen_offer(COORDINATOR, pair.second)

    assert offer.offer_available is False
    status = offer.replaced_camera_status
    assert status is not None
    assert (status.state, status.station) == (CameraState.DEPLOYED, "ST23")


def test_the_offer_is_withdrawn_after_an_event_of_the_replaced_camera(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        pair = swapped(world)
        event = CameraEventRecord(
            kind=CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT,
            date=dt.date(2026, 6, 2),
            last_verified_working=None,
            reason=None,
        )
        world.service.record_camera_event(COORDINATOR, pair.first.camera, event)

        offer = world.service.get_reopen_offer(COORDINATOR, pair.second)

    assert offer.offer_available is False


def test_a_deployment_that_replaced_none_has_nothing_to_offer(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)

        offer = world.service.get_reopen_offer(COORDINATOR, scene.deployment)

    assert (offer.replaced_deployment, offer.offer_available, offer.replaced_camera_status) == (
        None,
        False,
        None,
    )


# The list of deployments (UC-13 Listing, D-672).


def test_the_list_narrows_by_survey_leaves_out_deleted_deployments_and_orders_by_start(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        pair = joined_pair(world)
        other = world.survey("Wet season 2026")
        elsewhere = world.place(new_deployment(world.camera("CAM 301"), frozenset({other})))
        deleted = world.place(
            new_deployment(
                world.camera("CAM 302"),
                frozenset({pair.first.survey}),
                start=PLACED + dt.timedelta(days=60),
                station=pair.station,
            )
        )
        _delete(world, deleted)

        def asked(survey: SurveyId) -> list[DeploymentId]:
            wanted = DeploymentFilter(
                survey=survey, camera=None, state=None, period=None, purposes=frozenset()
            )
            return [x.deployment for x in world.service.list_deployments(EXPERT, wanted)]

        in_first = asked(pair.first.survey)
        in_other = asked(other)
        expert_view = world.service.list_deployments(
            EXPERT,
            DeploymentFilter(
                survey=other, camera=None, state=None, period=None, purposes=frozenset()
            ),
        )

    assert in_first == [pair.first.deployment, pair.second]
    assert in_other == [elsewhere]
    # An expert sees the station's code and its generalised position, never the exact place.
    (place,) = [x.place for x in expert_view]
    assert place is not None
    assert (place.generalised_position, place.exact_coordinates) == (HERE, None)


def test_deployments_that_start_together_come_in_the_order_of_their_codes(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey("Monitoring 2026")
        # Eight stations, set up from the last code to the first: neither the order of creation
        # nor a random identifier gives the order of the codes, but the tie-break does.
        for number in range(8, 0, -1):
            station = NewStation(code=f"ST{number:02d}", location_name="Ridge", coordinates=HERE)
            camera = world.camera(f"CAM {number:03d}")
            world.place(new_deployment(camera, frozenset({survey}), place=station))
        wanted = DeploymentFilter(
            survey=survey, camera=None, state=None, period=None, purposes=frozenset()
        )

        listed = world.service.list_deployments(COORDINATOR, wanted)

    assert [x.place.code for x in listed if x.place] == [f"ST{n:02d}" for n in range(1, 9)]


def test_the_deleted_deployments_come_from_the_latest_deletion_back(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        made = []
        for number in range(1, 6):
            station = NewStation(code=f"ST{number:02d}", location_name="Ridge", coordinates=HERE)
            camera = world.camera(f"CAM {number:03d}")
            made.append(world.place(new_deployment(camera, frozenset({survey}), place=station)))
        for deployment in made:
            _delete(world, deployment)
            world.clock.advance(dt.timedelta(minutes=1))

        offers = world.service.list_deleted_deployments(COORDINATOR)

    assert [x.deployment.deployment for x in offers] == made[::-1]


def test_the_surveys_of_a_period_check_come_in_the_order_of_their_names(tmp_path: Path) -> None:
    names = ["Wet 2026", "Dry 2026", "Transition 2026", "Autumn 2026", "Zenith 2026"]
    with RegisterWorld.open(tmp_path) as world:
        surveys = {world.survey(name) for name in names}

        check = world.service.get_survey_period_check(COORDINATOR, PLACED, None, surveys)

    assert [x.survey_name for x in check.survey_periods] == sorted(names)


def test_the_deployments_of_a_station_come_in_the_order_of_their_starts(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = frozenset({world.survey()})
        # The camera labels sort against the order of the starts, so only the starts give it.
        first = world.place(new_deployment(world.camera("CAM 3"), survey))
        station = world.station_of(first)
        for label, days in (("CAM 2", 10), ("CAM 1", 20), ("CAM 4", 30)):
            start = PLACED + dt.timedelta(days=days)
            world.place(new_deployment(world.camera(label), survey, start=start, station=station))

        proposal = world.service.get_proposed_previous_deployment(
            COORDINATOR, world.camera_id("CAM 4"), station, PLACED + dt.timedelta(days=30)
        )

        expected = [world.camera_id(label) for label in ("CAM 3", "CAM 2", "CAM 1")]
    assert [x.camera for x in proposal.station_deployments] == expected


def test_a_camera_with_no_active_deployment_has_none_to_show(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera("CAM 301")

        shown = world.service.get_active_deployment(COORDINATOR, camera)

    assert shown is None


def test_the_active_deployment_of_a_camera_is_read_as_a_coordinator_reads_it(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey()
        request = new_deployment(camera, frozenset({survey})).model_copy(
            update={"set_up_by": frozenset({"Ana"})}
        )
        deployment = world.place(request)

        shown = world.service.get_active_deployment(COORDINATOR, camera)

    assert shown is not None
    assert shown.deployment == deployment
    assert shown.place.location_name == "Upper lookout"
    assert shown.set_up_by == frozenset({"Ana"})


def test_the_carcass_of_the_latest_visit_that_has_one_is_shown(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(scene.deployment))
        with world.own.bound():
            current = entity_of(Deployment, row)
        writer = RecordWriter(world.outbox, world.clock, KEY, world.own)
        for days, animal in ((30, "Venado"), (60, "Cabra")):
            moment = PLACED + dt.timedelta(days=days)
            visit = Visit.create(moment, VisitAction.REVISION, current)
            carcass = Carcass.create(
                supplied=False, visit=visit, animal=animal, weight=None, state=None
            )
            writer.append(COORDINATOR, visit, carcass)

        shown = world.service.get_deployment(COORDINATOR, scene.deployment)

    assert shown.carcass is not None
    assert shown.carcass.animal == "Cabra"


# What a read of a deployment promises its next change (UC-13 E7.1).


def test_a_change_after_another_coordinator_s_is_refused_once_she_has_read_the_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        world.service.get_deployment(COORDINATOR, scene.deployment)
        world.service.update_deployment(
            SECOND_COORDINATOR, scene.deployment, change(set_up_by=frozenset({"c"}))
        )

        with pytest.raises(DeploymentEditedMeanwhile):
            world.service.update_deployment(COORDINATOR, scene.deployment, change())


def test_the_queries_change_neither_the_file_nor_the_records_made(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        _delete(world, scene.second)
        before = world.snapshot()
        made = len(world.outbox.waiting.made)

        world.service.get_deployment(COORDINATOR, first)
        world.service.get_active_deployment(COORDINATOR, world.camera_id("CAM 207"))
        world.service.get_deployment_group(COORDINATOR, first)
        world.service.list_deleted_deployments(COORDINATOR)
        world.service.get_restore_outcome(COORDINATOR, first)
        world.service.list_deployment_restore_conflicts(COORDINATOR, scene.second)

        assert (world.snapshot(), len(world.outbox.waiting.made)) == (before, made)
