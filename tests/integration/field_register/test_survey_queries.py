"""The survey queries and the close names over the register's real SQLite file.

Each test arranges rows through the service, or writes a row that another module's act would
give, and reads them back through a query that changes nothing (D-1057).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.rules import generalise
from pacha.field_register.tables import DeploymentRow, PurposeVisitsRow, VisitRow
from pacha.shared_kernel.dtos import (
    CameraDetails,
    ContributorEntry,
    DeploymentFilter,
    NewStation,
    Period,
    Position,
)
from pacha.shared_kernel.enumerations import CameraListKind, DeploymentState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DeploymentId, PersonId, PurposeId, SurveyId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import GENERALISED_KM
from tests.contract_bindings.field_register.surveys import (
    EXPERT,
    changes,
    deleted,
    new_survey,
    restored,
    scene,
    with_expert,
)
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    HERE,
    NOW,
    PLACED,
    RegisterWorld,
    new_deployment,
)

_NOBODY = DeploymentFilter(survey=None, camera=None, state=None, period=None, purposes=frozenset())


def test_a_member_with_two_roles_sees_what_the_wider_one_allows(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        world.people[ANNOTATOR] = frozenset({Role.ANNOTATOR, Role.SPECIALIST})
        detail = world.service.get_survey(ANNOTATOR, survey)
        assert detail.area is not None
        assert (detail.area.positions, detail.area.precision) == (
            (generalise(HERE), generalise(HERE)),
            GENERALISED_KM,
        )
        assert detail.deployments is not None


def test_the_area_is_the_smallest_rectangle_that_holds_the_stations(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        with_expert(world)
        survey = new_survey(world, "Ridge 2026")
        for camera, code, name, latitude, longitude in (
            ("CAM 301", "ST31", "North ridge", -0.6012, -78.3021),
            ("CAM 302", "ST32", "South gully", -0.6234, -78.2788),
        ):
            spot = Position(latitude=latitude, longitude=longitude)
            place = NewStation(code=code, location_name=name, coordinates=spot)
            world.place(new_deployment(world.camera(camera), frozenset({survey}), place=place))
        exact = world.service.get_survey(COORDINATOR, survey).area
        generalised = world.service.get_survey(EXPERT, survey).area
        assert exact is not None
        assert generalised is not None
        # Each corner takes its latitude from one station and its longitude from the other.
        assert (exact.positions, exact.precision) == (
            (
                Position(latitude=-0.6234, longitude=-78.3021),
                Position(latitude=-0.6012, longitude=-78.2788),
            ),
            0.0,
        )
        assert generalised.positions == (
            Position(latitude=-0.62, longitude=-78.3),
            Position(latitude=-0.6, longitude=-78.28),
        )


def test_a_member_without_a_role_sees_no_area_and_no_deployments(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        detail = world.service.get_survey(PersonId(uuid.UUID(int=99)), survey)
        assert (detail.area, detail.deployments) == (None, None)


def test_the_list_to_add_narrows_by_camera_state_period_and_purpose(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        target = new_survey(world, "Dry season 2026")
        offered = world.service.list_deployments_to_add(COORDINATOR, target, _NOBODY)
        assert {item.deployment for item in offered} == {arranged.grouped, arranged.elsewhere}
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(arranged.grouped))
        by_camera = _NOBODY.model_copy(update={"camera": uuid.UUID(row.camera)})
        assert _offered(world, target, by_camera) == {arranged.grouped}
        with world.own.bound():
            DeploymentRow.update(state=to_column(DeploymentState.INGESTED)).where(
                DeploymentRow.id == str(arranged.elsewhere)
            ).execute()
        ingested = _NOBODY.model_copy(update={"state": DeploymentState.INGESTED})
        assert _offered(world, target, ingested) == {arranged.elsewhere}
        before = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 5, 14))
        assert _offered(world, target, _NOBODY.model_copy(update={"period": before})) == set()
        purpose = PurposeId(uuid.uuid4())
        _mark_a_visit(world, arranged.elsewhere, purpose)
        marked = _NOBODY.model_copy(update={"purposes": frozenset({purpose})})
        assert _offered(world, target, marked) == {arranged.elsewhere}


def test_the_survey_filter_keeps_out_a_deployment_of_another_survey(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        target = new_survey(world, "Dry season 2026")
        wet_only = _NOBODY.model_copy(update={"survey": arranged.other})
        assert _offered(world, target, wet_only) == {arranged.elsewhere}
        assert _offered(world, target, _NOBODY.model_copy(update={"survey": target})) == set()


def test_the_list_to_add_leaves_out_a_deployment_the_survey_already_groups(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        # The list offers only what the survey lacks, and «grouped» is already in it (UC-35 V3.1).
        assert _offered(world, arranged.survey, _NOBODY) == {arranged.elsewhere}


def test_the_period_filter_keeps_a_deployment_on_its_first_and_last_day(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        # 15:00 UTC on 20 June 2026 is 10:00 on that day at the station's offset of -5 hours.
        _end(world, arranged.elsewhere, dt.datetime(2026, 6, 20, 15, 0, tzinfo=dt.UTC))
        target = new_survey(world, "Dry season 2026")
        both = {arranged.grouped, arranged.elsewhere}
        starts_on_last = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 5, 15))
        ends_on_first = Period(start=dt.date(2026, 6, 20), end=dt.date(2026, 12, 31))
        after_the_end = Period(start=dt.date(2026, 6, 21), end=dt.date(2026, 12, 31))
        assert _offered(world, target, _NOBODY.model_copy(update={"period": starts_on_last})) == (
            both
        )
        assert _offered(world, target, _NOBODY.model_copy(update={"period": ends_on_first})) == (
            both
        )
        assert _offered(world, target, _NOBODY.model_copy(update={"period": after_the_end})) == {
            arranged.grouped
        }


def test_the_deletion_warning_leaves_out_a_deleted_survey(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        shared = changes(deployments_to_add=frozenset({arranged.grouped}))
        world.service.update_survey(COORDINATOR, arranged.other, shared, warning_confirmed=True)
        old = new_survey(world, "Old trail 2026")
        world.service.update_survey(COORDINATOR, old, shared, warning_confirmed=True)
        world.service.delete_survey(COORDINATOR, old, warning_confirmed=True)
        warning = world.service.get_survey_deletion_warning(COORDINATOR, arranged.survey)
        assert [item.other_survey for item in warning.counted_elsewhere] == ["Wet season 2026"]


def test_a_deleted_deployment_is_never_offered_and_counts_no_night(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        with world.own.bound():
            DeploymentRow.update(deleted_at=to_column(NOW)).where(
                DeploymentRow.id == str(arranged.elsewhere)
            ).execute()
        target = new_survey(world, "Dry season 2026")
        assert _offered(world, target, _NOBODY) == {arranged.grouped}
        assert world.service.get_survey(COORDINATOR, arranged.other).trap_nights == 0


def test_a_change_of_the_survey_since_its_restore_blocks_the_undo(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = restored(world)
        world.service.update_survey(
            COORDINATOR, survey, changes(name="Pilot 24"), warning_confirmed=True
        )
        preview = world.service.get_survey_restore_undo_preview(COORDINATOR, survey)
        assert preview.blocked_by == "survey_changed"
        assert "name_returns:Pilot 2024" in preview.changes


def test_two_deployments_added_since_the_restore_block_the_undo_together(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        survey = restored(world)
        both = changes(deployments_to_add=frozenset({arranged.grouped, arranged.elsewhere}))
        world.service.update_survey(COORDINATOR, survey, both, warning_confirmed=True)
        preview = world.service.get_survey_restore_undo_preview(COORDINATOR, survey)
        assert preview.blocked_by == "deployments_changed"


def test_the_undo_of_a_restore_without_a_fix_returns_no_name(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = deleted(world, "Alpha 2024")
        world.service.restore_survey(COORDINATOR, survey, [])
        preview = world.service.get_survey_restore_undo_preview(COORDINATOR, survey)
        assert preview.changes == (
            "deleted_again",
            "deployments_stop_counting:0",
            "trap_nights_stop_counting:0",
        )
        assert preview.blocked_by is None


def test_a_deployment_removed_since_the_restore_is_named(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        world.service.delete_survey(COORDINATOR, arranged.survey, warning_confirmed=True)
        world.service.restore_survey(COORDINATOR, arranged.survey, [])
        removed = changes(deployments_to_remove=frozenset({arranged.grouped}))
        world.service.update_survey(COORDINATOR, arranged.survey, removed, warning_confirmed=True)
        preview = world.service.get_survey_restore_undo_preview(COORDINATOR, arranged.survey)
        (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(arranged.grouped))
        assert preview.blocked_by == f"deployment_removed:{row.code}"


def test_a_survey_deleted_later_comes_first_among_the_deleted(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deleted(world, "Alpha 2024")
        world.clock.advance(dt.timedelta(hours=1))
        deleted(world, "Beta 2024")
        listed = world.service.list_deleted_surveys(COORDINATOR)
        assert [item.name for item in listed] == ["Beta 2024", "Alpha 2024"]


def test_an_expert_sees_institutions_and_members_and_never_a_typed_person(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        assert [v.name for v in world.service.get_survey(COORDINATOR, survey).contributors] == [
            "Dara Quill"
        ]
        assert world.service.get_survey(EXPERT, survey).contributors == ()


@pytest.mark.parametrize(
    ("reader", "role", "members"),
    [
        (COORDINATOR, Role.COORDINATOR, {"Dara Quill": None, "Member": ANNOTATOR}),
        (EXPERT, Role.EXPERT, {"Member": None}),
        (ANNOTATOR, Role.ANNOTATOR, {"Member": None}),
    ],
)
def test_only_a_coordinator_reads_the_member_behind_an_account(
    tmp_path: Path, reader: PersonId, role: Role, members: dict[str, PersonId | None]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        account = ContributorEntry(member=ANNOTATOR, typed_name=None, typed_kind=None, role="field")
        typed = ContributorEntry(member=None, typed_name="Dara Quill", typed_kind=None, role="lead")
        both = changes(contributors=(account, typed))
        world.service.update_survey(COORDINATOR, survey, both, warning_confirmed=False)
        world.people[reader] = frozenset({role})

        detail = world.service.get_survey(reader, survey)

        assert {view.name: view.member for view in detail.contributors} == members


def test_a_survey_read_by_name_gives_the_member_behind_an_account(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        account = ContributorEntry(member=ANNOTATOR, typed_name=None, typed_kind=None, role="field")
        only_account = changes(contributors=(account,))
        world.service.update_survey(COORDINATOR, survey, only_account, warning_confirmed=False)

        detail = world.service.get_survey_by_name(COORDINATOR, "Monitoring 2026")

        assert [view.member for view in detail.contributors] == [ANNOTATOR]


def test_a_close_owner_and_a_close_model_are_named(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        details = CameraDetails(
            identifier="CAM 205",
            camera_make="Browning",
            camera_model="Recon Force Elite HP5",
            owner="Owl Ridge Trust",
            serial_number=None,
            comment=None,
        )
        world.service.create_camera(COORDINATOR, details)
        close = world.service.get_close_recorded_name
        assert close(COORDINATOR, CameraListKind.OWNER, "Owl Rdge Trust") == "Owl Ridge Trust"
        assert close(COORDINATOR, CameraListKind.MODEL, "Recon Force Elite HP4") == (
            "Recon Force Elite HP5"
        )
        assert close(COORDINATOR, CameraListKind.MAKE, "Bushnell") is None


def test_a_survey_counts_only_the_nights_inside_its_own_period(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        early = new_survey(world, "Early 2026")
        world.service.update_survey(
            COORDINATOR,
            early,
            changes(period=Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 5, 24))),
            warning_confirmed=True,
        )
        late = new_survey(world, "Late 2026")
        place = NewStation(
            code="ST30", location_name="Ridge", coordinates=Position(latitude=-0.6, longitude=-78.3)
        )
        world.place(new_deployment(world.camera(), frozenset({early, late}), place=place))
        early_nights = world.service.get_survey(COORDINATOR, early).trap_nights
        late_nights = world.service.get_survey(COORDINATOR, late).trap_nights
        assert (early_nights, late_nights) == (10, 157)


def _offered(world: RegisterWorld, survey: SurveyId, narrowed: DeploymentFilter) -> set[object]:
    offered = world.service.list_deployments_to_add(COORDINATOR, survey, narrowed)
    return {item.deployment for item in offered}


def _end(world: RegisterWorld, deployment: DeploymentId, end: dt.datetime) -> None:
    """End a deployment placed at PLACED, as the retrieval that update_deployment records gives."""
    with world.own.bound():
        DeploymentRow.update(period=to_column(Interval(PLACED, end))).where(
            DeploymentRow.id == str(deployment)
        ).execute()


def _mark_a_visit(world: RegisterWorld, deployment: object, purpose: PurposeId) -> None:
    """Write a visit of the deployment marked with a purpose, as a field team's entry gives."""
    visit = str(uuid.uuid4())
    with world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        VisitRow.insert(
            id=visit,
            moment=to_column(NOW),
            action="revision",
            camera_found=True,
            added_by_hand=True,
            clock_disagrees=False,
            deployment=str(deployment),
        ).execute()
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        PurposeVisitsRow.insert(purpose=str(purpose), visit=visit).execute()
