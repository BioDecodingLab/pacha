"""The dates of the deployments that a move ends and starts, and the offset of its typed times.

A corrected or accepted time of a move reaches the deployment that the move starts (D-649), and
no new date leaves one camera in two deployments at once (I-06).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Deployment, EpicollectEntry, Visit
from pacha.field_register.records import RecordWriter
from pacha.field_register.tables import CameraRow, DeploymentRow, EpicollectEntryRow, VisitRow
from pacha.shared_kernel.dtos import (
    DoubtResolution,
    ImportConfirmation,
    VisitChanges,
    VisitCorrection,
    VisitDeletion,
)
from pacha.shared_kernel.enumerations import (
    CameraState,
    DeploymentState,
    DoubtKind,
    EndCause,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import DeploymentId, VisitId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.add_visit_by_hand import MOVED
from tests.contract_bindings.field_register.epicollect import (
    OFFSET,
    confirm_all,
    connected,
    one,
    request,
    visit_entry,
)
from tests.contract_bindings.field_register.scenes import RETRIEVED, change, retrieve
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    PLACED,
    RegisterWorld,
    new_visit,
    typed_time,
)

MOVE: Final = dt.datetime(2026, 5, 16, 15, 0, tzinfo=dt.UTC)
DAY: Final = dt.timedelta(days=1)
TWO_DAYS_LATER: Final = MOVE + 2 * DAY
TYPED_MOVE: Final = typed_time(2026, 4, 2, 9, 0)
IMPORTED_MOVE: Final = TYPED_MOVE.replace(tzinfo=dt.timezone(OFFSET))


def _correction(visit: VisitId, **answers: object) -> VisitChanges:
    empty = dict.fromkeys(VisitCorrection.model_fields, None)
    corrected = VisitCorrection.model_validate(empty | {"visit": visit} | answers)
    return VisitChanges(
        answer_choices=(),
        visit_deletions=(),
        doubt_resolutions=(),
        visit_corrections=(corrected,),
    )


def _deployment(world: RegisterWorld, deployment: DeploymentId) -> Deployment:
    return one(world, DeploymentRow, Deployment, DeploymentRow.id == str(deployment))


def _moved_by_hand(
    world: RegisterWorld, action: VisitAction
) -> tuple[DeploymentId, DeploymentId, VisitId]:
    """Type a relocation of CAM 207 to ST30, or its swap for CAM 216, on 16 May.

    Returns:
        The deployment that the move ends, the one that it starts, and its visit.
    """
    ended = world.deployment(world.camera(), frozenset({world.survey()}))
    brought = (
        {"new_station": MOVED}
        if action is VisitAction.RELOCATION
        else {"camera_brought": world.camera("CAM 216")}
    )
    world.service.add_visit_by_hand(COORDINATOR, ended, new_visit(action, MOVE, **brought))
    (visit,) = world.rows(VisitRow, VisitRow.action == action.value)
    (started,) = world.rows(DeploymentRow, DeploymentRow.starting_visit == visit.id)
    return ended, DeploymentId(uuid.UUID(started.id)), VisitId(uuid.UUID(visit.id))


@pytest.mark.parametrize("action", [VisitAction.RELOCATION, VisitAction.SWAP])
def test_a_new_time_of_a_move_typed_by_hand_moves_both_its_deployments(
    tmp_path: Path, action: VisitAction
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        ended, started, visit = _moved_by_hand(world, action)
        corrected = _correction(visit, moment=TWO_DAYS_LATER)

        previewed = world.service.list_deployment_rebuilds(COORDINATOR, corrected)
        world.service.confirm_visit_changes(COORDINATOR, corrected)

        assert {r.deployment: (r.after.start, r.after.end) for r in previewed} == {
            ended: (PLACED, TWO_DAYS_LATER),
            started: (TWO_DAYS_LATER, None),
        }
        assert _deployment(world, ended).period == Interval(PLACED, TWO_DAYS_LATER)
        assert _deployment(world, started).period == Interval(TWO_DAYS_LATER, None)


def test_a_correction_that_leaves_the_time_keeps_the_start_she_gave(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _, started, visit = _moved_by_hand(world, VisitAction.RELOCATION)
        world.service.update_deployment(COORDINATOR, started, change(start=TWO_DAYS_LATER))

        world.service.confirm_visit_changes(COORDINATOR, _correction(visit, camera_on=False))

        assert _deployment(world, started).period == Interval(TWO_DAYS_LATER, None)


def test_a_deleted_deployment_that_the_move_started_takes_no_new_start(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        ended, started, visit = _moved_by_hand(world, VisitAction.RELOCATION)
        world.service.delete_deployment(
            COORDINATOR, started, reopen_replaced_deployment=False, warning_confirmed=False
        )

        previewed = world.service.list_deployment_rebuilds(
            COORDINATOR, _correction(visit, moment=TWO_DAYS_LATER)
        )

        assert [r.deployment for r in previewed] == [ended]


def _imported_move(world: RegisterWorld) -> tuple[Deployment, VisitId]:
    """Import CAM 301's placement at ST41 and the relocation that the team typed on 2 April.

    Returns:
        The deployment that the move starts, and the move's visit.
    """
    connected(world)
    world.epicollect.add(
        visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)),
        visit_entry(2, VisitAction.RELOCATION, TYPED_MOVE),
    )
    _confirm(world, OFFSET)
    (visit,) = world.rows(VisitRow, VisitRow.action == VisitAction.RELOCATION.value)
    (started,) = world.rows(DeploymentRow, DeploymentRow.starting_visit == visit.id)
    return _deployment(world, DeploymentId(uuid.UUID(started.id))), VisitId(uuid.UUID(visit.id))


def _confirm(world: RegisterWorld, offset: dt.timedelta) -> None:
    """Confirm every deployment that an import at this offset shows, each fix accepted."""
    asked = request(frozenset()).model_copy(update={"utc_offset": offset})
    shown = world.service.get_import_preview(COORDINATOR, asked).deployments
    confirmation: ImportConfirmation = confirm_all(world, frozenset())
    world.service.confirm_import(
        COORDINATOR,
        confirmation.model_copy(
            update={
                "request": asked,
                "confirmed_deployments": frozenset(b.built_deployment for b in shown),
            }
        ),
    )


def test_an_imported_move_retyped_as_a_retrieval_ends_its_deployment_until_typed_back(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        started, visit = _imported_move(world)

        world.service.confirm_visit_changes(
            COORDINATOR, _correction(visit, action=VisitAction.RETRIEVAL)
        )
        retrieved = _deployment(world, started.id)
        (camera,) = world.rows(CameraRow)
        world.service.confirm_visit_changes(
            COORDINATOR, _correction(visit, action=VisitAction.RELOCATION)
        )

        assert (retrieved.state, retrieved.period.end, retrieved.end_cause) == (
            DeploymentState.ENDED,
            IMPORTED_MOVE,
            EndCause.RETRIEVED_AND_WORKING,
        )
        assert camera.state == CameraState.REGISTERED.value
        back = _deployment(world, started.id)
        assert (back.state, back.period, back.end_cause) == (
            started.state,
            started.period,
            started.end_cause,
        )


def test_a_later_time_of_an_imported_move_moves_the_start_of_its_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        started, visit = _imported_move(world)
        later = IMPORTED_MOVE + 3 * DAY

        world.service.confirm_visit_changes(COORDINATOR, _correction(visit, moment=later))

        assert _deployment(world, started.id).period == Interval(later, None)


def _earlier_imported_move(world: RegisterWorld) -> VisitChanges:
    """Bring the imported move forward, into the deployment that it cut."""
    _, visit = _imported_move(world)
    return _correction(visit, moment=IMPORTED_MOVE - 3 * DAY)


def _swap_past_the_next_placement(world: RegisterWorld) -> VisitChanges:
    """Move a swap past the day on which CAM 207, swapped out, was placed again."""
    ended, _, visit = _moved_by_hand(world, VisitAction.SWAP)
    camera = _deployment(world, ended).camera
    survey = frozenset({world.survey("Later")})
    world.deployment(camera, survey, start=MOVE + DAY)
    return _correction(visit, moment=TWO_DAYS_LATER)


def _imported_move_before_its_placement(world: RegisterWorld) -> VisitChanges:
    """Bring the imported move before the placement, so that the two starts change order."""
    _, visit = _imported_move(world)
    return _correction(visit, moment=IMPORTED_MOVE - 40 * DAY)


def _placed_again_after_a_retrieval(world: RegisterWorld) -> tuple[DeploymentId, VisitId]:
    """Retrieve CAM 207 on 25 May and place it again on 26 May.

    Returns:
        The first deployment and its retrieval.
    """
    camera = world.camera()
    first = world.deployment(camera, frozenset({world.survey()}))
    retrieve(world, first, camera_on=True)
    world.deployment(camera, frozenset({world.survey("Later")}), start=RETRIEVED + DAY)
    (visit,) = world.rows(VisitRow, VisitRow.action == VisitAction.RETRIEVAL.value)
    return first, VisitId(uuid.UUID(visit.id))


def _retrieval_past_the_next_placement(world: RegisterWorld) -> VisitChanges:
    """Correct the retrieval to 28 May, two days after CAM 207 was placed again."""
    _, visit = _placed_again_after_a_retrieval(world)
    return _correction(visit, moment=RETRIEVED + 3 * DAY)


def _deletion(visit: VisitId) -> VisitDeletion:
    return VisitDeletion(visit=visit, delete=True, move_card_to=None)


def _end_date_past_the_next_placement(world: RegisterWorld) -> VisitChanges:
    """Delete the retrieval, and give an end two days after CAM 207 was placed again."""
    _, visit = _placed_again_after_a_retrieval(world)
    changes = VisitChanges(
        answer_choices=(),
        visit_deletions=(_deletion(visit),),
        doubt_resolutions=(),
        visit_corrections=(),
    )
    # pylint: disable-next=unbalanced-tuple-unpacking  # Pylint reads the DTO's list as empty.
    (previewed,) = world.service.list_deployment_rebuilds(COORDINATOR, changes)
    resolution = DoubtResolution(
        doubt=previewed.doubts[0].doubt,
        accepted_fix=True,
        end_date=RETRIEVED + 3 * DAY,
        camera=None,
    )
    return changes.model_copy(update={"doubt_resolutions": (resolution,)})


def _retrieved_twice(world: RegisterWorld) -> tuple[Deployment, VisitId, VisitId]:
    """Retrieve CAM 207 on 25 May, place it again on 26 May and retrieve it on 30 May.

    Returns:
        The second deployment, the first retrieval and the second one.
    """
    first, first_retrieval = _placed_again_after_a_retrieval(world)
    (row,) = world.rows(DeploymentRow, DeploymentRow.id != str(first))
    second = DeploymentId(uuid.UUID(row.id))
    out = new_visit(VisitAction.RETRIEVAL, RETRIEVED + 5 * DAY)
    world.service.add_visit_by_hand(COORDINATOR, second, out)
    (visit,) = world.rows(
        VisitRow, VisitRow.deployment == row.id, VisitRow.action == VisitAction.RETRIEVAL.value
    )
    return _deployment(world, second), first_retrieval, VisitId(uuid.UUID(visit.id))


def _second_retrieval_past_a_third_placement(world: RegisterWorld) -> VisitChanges:
    """Delete the first retrieval, and move the second two days past a third placement."""
    second, first_retrieval, second_retrieval = _retrieved_twice(world)
    third_start = RETRIEVED + 6 * DAY
    world.deployment(second.camera, frozenset({world.survey("Third")}), start=third_start)
    return _correction(second_retrieval, moment=third_start + 2 * DAY).model_copy(
        update={"visit_deletions": (_deletion(first_retrieval),)}
    )


@pytest.mark.parametrize(
    "scene",
    [
        _earlier_imported_move,
        _swap_past_the_next_placement,
        _imported_move_before_its_placement,
        _retrieval_past_the_next_placement,
        _end_date_past_the_next_placement,
        _second_retrieval_past_a_third_placement,
    ],
)
def test_new_dates_that_would_overlap_one_cameras_deployments_are_refused(
    tmp_path: Path, scene: Callable[[RegisterWorld], VisitChanges]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        changes = scene(world)
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match="overlapping"):
            world.service.list_deployment_rebuilds(COORDINATOR, changes)
        with pytest.raises(InvalidInputError, match="overlapping"):
            world.service.confirm_visit_changes(COORDINATOR, changes)

        assert world.snapshot() == before


def _older_season_imported_later(world: RegisterWorld) -> tuple[DeploymentId, VisitId]:
    """Import CAM 301's season of March after its placement of 2 April is recorded (row FR7-10).

    Returns:
        The deployment of March and its retrieval.
    """
    camera = world.camera("CAM 301")
    running = typed_time(2026, 4, 2, 9, 0).replace(tzinfo=dt.timezone(OFFSET))
    world.deployment(camera, frozenset({world.survey()}), start=running)
    connected(world)
    world.epicollect.add(
        visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)),
        visit_entry(2, VisitAction.RETRIEVAL, typed_time(2026, 3, 20, 9, 0)),
    )
    _confirm(world, OFFSET)
    (visit,) = world.rows(VisitRow, VisitRow.action == VisitAction.RETRIEVAL.value)
    return DeploymentId(uuid.UUID(visit.deployment)), VisitId(uuid.UUID(visit.id))


@pytest.mark.parametrize("scene", [_placed_again_after_a_retrieval, _older_season_imported_later])
def test_a_deletion_that_leaves_a_deployment_open_beside_a_later_one_asks_its_end(
    tmp_path: Path, scene: Callable[[RegisterWorld], tuple[DeploymentId, VisitId]]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _, visit = scene(world)
        changes = VisitChanges(
            answer_choices=(),
            visit_deletions=(_deletion(visit),),
            doubt_resolutions=(),
            visit_corrections=(),
        )

        # pylint: disable-next=unbalanced-tuple-unpacking  # Pylint reads the DTO's list as empty.
        (previewed,) = world.service.list_deployment_rebuilds(COORDINATOR, changes)

        assert [doubt.kind for doubt in previewed.doubts] == [DoubtKind.MISSING_RETRIEVAL]


def test_a_later_act_is_recorded_beside_a_deployment_that_an_earlier_act_left_open(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        second, first_retrieval, second_retrieval = _retrieved_twice(world)
        # The coordinator gives no end, so the first deployment stays open beside the second one.
        deleted = VisitChanges(
            answer_choices=(),
            visit_deletions=(_deletion(first_retrieval),),
            doubt_resolutions=(),
            visit_corrections=(),
        )
        world.service.confirm_visit_changes(COORDINATOR, deleted)
        later = RETRIEVED + 6 * DAY

        world.service.confirm_visit_changes(
            COORDINATOR, _correction(second_retrieval, moment=later)
        )

        assert _deployment(world, second.id).period == Interval(second.period.start, later)


def test_a_move_and_a_deleted_retrieval_in_one_act_show_the_doubt_and_the_new_start(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        ended, started, move = _moved_by_hand(world, VisitAction.RELOCATION)
        retrieve(world, started, camera_on=True)
        camera = _deployment(world, started).camera
        world.deployment(camera, frozenset({world.survey("Later")}), start=RETRIEVED + DAY)
        (retrieval,) = world.rows(VisitRow, VisitRow.action == VisitAction.RETRIEVAL.value)
        deletion = _deletion(VisitId(uuid.UUID(retrieval.id)))
        changes = _correction(move, moment=TWO_DAYS_LATER).model_copy(
            update={"visit_deletions": (deletion,)}
        )

        previewed = world.service.list_deployment_rebuilds(COORDINATOR, changes)
        world.service.confirm_visit_changes(COORDINATOR, changes)

        assert {r.deployment: (r.after.end, [d.kind for d in r.doubts]) for r in previewed} == {
            ended: (TWO_DAYS_LATER, []),
            started: (None, [DoubtKind.MISSING_RETRIEVAL]),
        }
        assert _deployment(world, started).period == Interval(TWO_DAYS_LATER, None)


def _recorded_again(
    world: RegisterWorld, deployment: DeploymentId, period: Interval[dt.datetime]
) -> None:
    """Record the deployment's camera and station again for a period, as another act would.

    No command records two deployments of one camera that overlap, so the test writes the record.
    """
    again = dataclasses.replace(
        _deployment(world, deployment),
        id=DeploymentId(uuid.uuid4()),
        code="ST22 CAM 207 again",
        period=period,
        deleted_at=None,
    )
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, again)


def test_new_dates_that_meet_only_a_deleted_deployment_are_recorded(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        ended, started, visit = _moved_by_hand(world, VisitAction.RELOCATION)
        world.service.delete_deployment(
            COORDINATOR, ended, reopen_replaced_deployment=False, warning_confirmed=False
        )
        # A later import of the same dates records them again, while the move keeps its visit.
        _recorded_again(world, ended, Interval(PLACED, MOVE))

        world.service.confirm_visit_changes(COORDINATOR, _correction(visit, moment=TWO_DAYS_LATER))

        assert _deployment(world, started).period == Interval(TWO_DAYS_LATER, None)


def test_a_change_that_keeps_the_dates_is_recorded_beside_an_overlap_that_stands(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        first = world.deployment(world.camera(), frozenset({world.survey()}))
        retrieve(world, first, camera_on=True)
        # Two computers that work apart can each record one camera for the same days.
        _recorded_again(world, first, Interval(PLACED + 5 * DAY, RETRIEVED + 5 * DAY))
        (retrieval,) = world.rows(VisitRow, VisitRow.action == VisitAction.RETRIEVAL.value)
        retyped = _correction(VisitId(uuid.UUID(retrieval.id)), action=VisitAction.RELOCATION)

        world.service.confirm_visit_changes(COORDINATOR, retyped)

        assert _deployment(world, first).end_cause == EndCause.RELOCATED


def test_a_new_start_keeps_the_end_that_a_later_move_gave(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(
            visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)),
            visit_entry(2, VisitAction.RELOCATION, TYPED_MOVE),
            visit_entry(3, VisitAction.RELOCATION, typed_time(2026, 4, 12, 9, 0)),
        )
        _confirm(world, OFFSET)
        moves = world.rows(VisitRow, VisitRow.action == VisitAction.RELOCATION.value)
        first_move, _ = sorted(moves, key=lambda row: row.moment)
        (middle,) = world.rows(DeploymentRow, DeploymentRow.starting_visit == first_move.id)

        world.service.confirm_visit_changes(
            COORDINATOR,
            _correction(VisitId(uuid.UUID(first_move.id)), moment=IMPORTED_MOVE + DAY),
        )

        # The second move's visit stays in the third deployment, so no visit of the middle one
        # gives the end that it keeps.
        assert _deployment(world, DeploymentId(uuid.UUID(middle.id))).period == Interval(
            IMPORTED_MOVE + DAY, IMPORTED_MOVE + 10 * DAY
        )


def test_a_visit_that_continues_a_deployment_at_another_offset_keeps_the_imports_offset(
    tmp_path: Path,
) -> None:
    # The clocks changed between the two imports, so the second one types times at UTC-6.
    later_offset = OFFSET - dt.timedelta(hours=1)
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(
            visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)),
        )
        _confirm(world, OFFSET)
        # The second import reads only what the team sent since, so the placement is not in it.
        world.epicollect.entries.clear()
        revised = typed_time(2026, 3, 20, 9, 0)
        clock = typed_time(2026, 3, 20, 8, 40)
        world.epicollect.add(
            dataclasses.replace(
                visit_entry(2, VisitAction.REVISION, revised),
                clock_found_wrong=True,
                camera_time_before_correction=clock,
            )
        )

        _confirm(world, later_offset)

        visit = one(world, VisitRow, Visit, VisitRow.action == VisitAction.REVISION.value)
        entry = one(
            world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.visit == str(visit.id)
        )
        zone = dt.timezone(later_offset)
        placed = (revised.replace(tzinfo=zone), clock.replace(tzinfo=zone))
        assert (visit.moment, visit.camera_time_before_correction) == placed
        assert (entry.imported_moment, entry.imported_camera_time_before_correction) == placed
        assert entry.imported_utc_offset == later_offset
