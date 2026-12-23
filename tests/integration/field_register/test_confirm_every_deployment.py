"""confirm_import records every deployment that the import's preview shows, over the real file.

The preview and the command plan with the same walk, so a coordinator who confirms what the
preview shows records exactly that: moves, continued deployments and the visits that no
placement opens included, each as its accepted fix says (UC-13 V9.3, E14.1, D-649, D-652).
"""

import dataclasses
import datetime as dt
import math
import tempfile
import uuid
from collections.abc import Iterable
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.field_register.domain import Deployment, Entry, PeriodWithoutWork, Station
from pacha.field_register.import_views import planned_visit_id
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
    EpicollectEntryRow,
    PeriodWithoutWorkRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    GroupingCorrection,
    ImportConfirmation,
    Position,
    VisitChanges,
    VisitCorrection,
    VisitDeletion,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    DeploymentState,
    DoubtKind,
    EndCause,
    GroupingKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, StationId, VisitId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.epicollect import (
    OFFSET,
    confirm_all,
    connected,
    one,
    request,
    visit_entry,
)
from tests.support.field_register import COORDINATOR, HERE, NEAR, RegisterWorld, typed_time


def _north_of(point: Position, metres: float) -> Position:
    """Give the point this many metres north of another."""
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=point.latitude + degrees, longitude=point.longitude)


def _north_of_here(metres: float) -> Position:
    """Give the point this many metres north of the reading that every invented entry takes."""
    return _north_of(HERE, metres)


def _add(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One value per answer a test sets.
    world: RegisterWorld,
    number: int,
    action: VisitAction,
    typed: dt.datetime,
    station: str = "ST41",
    reading: Position = HERE,
    *,
    camera_on: bool | None = True,
) -> Entry:
    """Put an invented entry of CAM 301 in the project and give it."""
    found = visit_entry(number, action, typed, station=station, camera_on=camera_on)
    found = dataclasses.replace(found, gps_reading=reading)
    world.epicollect.add(found)
    return found


def _at(typed: dt.datetime) -> dt.datetime:
    """Place a typed time at the import's offset, as rule 2 of D-652 reads it."""
    return typed.replace(tzinfo=dt.timezone(OFFSET))


def _shown(world: RegisterWorld) -> tuple[BuiltDeployment, ...]:
    return world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments


def _resolve(
    shown: Iterable[BuiltDeployment],
    *,
    accepted: bool = True,
    ends: dict[DeploymentId, dt.datetime] | None = None,
) -> tuple[DoubtResolution, ...]:
    """Resolve every doubt shown: her answer to the fix, and her end date of a missing retrieval."""
    return tuple(
        DoubtResolution(
            doubt=doubt.doubt,
            accepted_fix=accepted,
            end_date=(ends or {}).get(view.built_deployment),
            camera=None,
        )
        for view in shown
        for doubt in view.doubts
    )


def _confirm_shown(
    world: RegisterWorld,
    *,
    accepted: bool = True,
    corrections: tuple[GroupingCorrection, ...] = (),
    ends: dict[DeploymentId, dt.datetime] | None = None,
) -> tuple[BuiltDeployment, ...]:
    """Confirm every deployment that the preview shows, each doubt answered alike."""
    shown = _shown(world)
    world.service.confirm_import(
        COORDINATOR,
        ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=corrections,
            confirmed_deployments=frozenset(b.built_deployment for b in shown),
            doubt_resolutions=_resolve(shown, accepted=accepted, ends=ends),
        ),
    )
    return shown


def _deployment(world: RegisterWorld, deployment: DeploymentId) -> Deployment:
    return one(world, DeploymentRow, Deployment, DeploymentRow.id == str(deployment))


def _holding(world: RegisterWorld, shown: BuiltDeployment) -> DeploymentId:
    """Give the recorded deployment that holds a shown deployment's first visit.

    A new deployment takes its own identifier when PACHA records it, so its entries find it.
    """
    first = shown.visits[0].visit
    for row in world.rows(EpicollectEntryRow):
        if planned_visit_id(row.id) == first:
            (visit,) = world.rows(VisitRow, VisitRow.id == row.visit)
            return DeploymentId(uuid.UUID(visit.deployment))
    message = f"no entry of {shown.built_deployment} is registered"
    raise LookupError(message)


def _recorded(world: RegisterWorld, shown: BuiltDeployment) -> Deployment:
    return _deployment(world, _holding(world, shown))


def _visits_of(world: RegisterWorld, deployment: DeploymentId) -> list[VisitAction]:
    rows = world.rows(VisitRow, VisitRow.deployment == str(deployment))
    return [VisitAction(row.action) for row in sorted(rows, key=lambda r: r.moment)]


def _station_code(world: RegisterWorld, station: StationId) -> str:
    (row,) = world.rows(StationRow, StationRow.id == str(station))
    return str(row.code)


def _codes(world: RegisterWorld) -> list[str]:
    return sorted(row.code for row in world.rows(StationRow))


def _correction(typed: str, station: StationId | None) -> GroupingCorrection:
    """Give her correction of a typed station name: a listed station, or None for a new one."""
    return GroupingCorrection(
        kind=GroupingKind.STATION,
        typed_label=typed,
        camera=None,
        station=station,
        memory_card=None,
        confirmed_as_new=station is None,
        restore_deleted_camera=False,
    )


def test_a_move_of_5_km_ends_the_deployment_and_starts_one_at_a_new_station(
    tmp_path: Path,
) -> None:
    # CAM 301 is placed at ST41 on 2 March, moved about 5 km to ST43 on 2 April and revised
    # there on 20 April. She accepts the fix of the move (UC-13 E14.1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        moved = _add(
            world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR
        )
        _add(world, 3, VisitAction.REVISION, typed_time(2026, 4, 20, 9, 0), "ST43", reading=NEAR)

        cut, started = _confirm_shown(world)

        first, second = _recorded(world, cut), _recorded(world, started)
        move = _at(typed_time(2026, 4, 2, 9, 0))
        assert (first.state, first.end_cause, first.period.end) == (
            DeploymentState.ENDED,
            EndCause.RELOCATED,
            move,
        )
        assert first.ending_event is None
        assert (second.state, second.period) == (DeploymentState.ACTIVE, Interval(move, None))
        (moving,) = world.rows(EpicollectEntryRow, EpicollectEntryRow.id == moved.identifier)
        assert str(second.starting_visit) == moving.visit
        assert _visits_of(world, first.id) == [VisitAction.PLACEMENT]
        assert _visits_of(world, second.id) == [
            VisitAction.RELOCATION,
            VisitAction.REVISION,
        ]
        assert (_station_code(world, first.station), _station_code(world, second.station)) == (
            "ST41",
            "ST43",
        )
        new_station = one(world, StationRow, Station, StationRow.code == "ST43")
        assert new_station.position == NEAR


def test_a_refused_move_keeps_the_station_of_the_deployment_it_cuts(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)

        cut, started = _confirm_shown(world, accepted=False)

        first, second = _recorded(world, cut), _recorded(world, started)
        assert first.station == second.station
        assert [row.code for row in world.rows(StationRow)] == ["ST41"]


@pytest.mark.parametrize(("metres", "stations"), [(29, ["ST41"]), (31, ["ST41", "ST41-2"])])
def test_a_move_keeps_its_station_within_30_m_and_takes_a_new_one_beyond(
    tmp_path: Path, metres: int, stations: list[str]
) -> None:
    # The move types ST41 again. Within the second limit, 30 m, the next deployment stays at
    # ST41; beyond it, the accepted fix adds a station at the new point, numbered because ST41
    # holds the typed code (UC-13 E14.1, row FRC-2).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        reading = _north_of_here(metres)
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), reading=reading)

        cut, started = _confirm_shown(world)

        codes = sorted(row.code for row in world.rows(StationRow))
        assert codes == stations
        first, second = _recorded(world, cut), _recorded(world, started)
        assert (first.station == second.station) is (metres < 30)
        assert first.end_cause is EndCause.RELOCATED


def test_a_move_to_a_new_name_shares_its_station_with_the_other_deployments_of_that_name(
    tmp_path: Path,
) -> None:
    # CAM 301 moves about 5 km from ST41 to ST43 on 2 April, and CAM 302 is placed at ST43, at
    # the same point, on 5 April. The preview shows one new station ST43, so PACHA adds one
    # (Q8 and Q9 of confirm_import, row FRC-2).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)
        other = visit_entry(
            3, VisitAction.PLACEMENT, typed_time(2026, 4, 5, 9, 0), camera="CAM 302", station="ST43"
        )
        world.epicollect.add(dataclasses.replace(other, gps_reading=NEAR))

        _, started, placed = _confirm_shown(world)

        assert _codes(world) == ["ST41", "ST43"]
        assert _recorded(world, placed).station == _recorded(world, started).station


def test_a_move_back_to_the_first_point_returns_to_its_station(tmp_path: Path) -> None:
    # CAM 301 moves from ST41 to ST43, 5 km away, then back to ST41 at the same point. The
    # preview groups the first and the third deployment under ST41 (row FRC-2).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)
        _add(world, 3, VisitAction.RELOCATION, typed_time(2026, 5, 2, 9, 0))

        first, second, third = _confirm_shown(world)

        assert _codes(world) == ["ST41", "ST43"]
        stations = [_recorded(world, shown).station for shown in (first, second, third)]
        assert [_station_code(world, station) for station in stations] == ["ST41", "ST43", "ST41"]
        assert stations[0] == stations[2]


def test_a_correction_of_the_name_that_a_move_types_stands_it_at_the_listed_station(
    tmp_path: Path,
) -> None:
    # The move of 2 April types ST43, about 2 km from every station. She accepts its fix and
    # corrects ST43 to the listed ST22, so the deployment that the move starts stands there.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        listed = world.station_of(world.deployment(world.camera(), frozenset({world.survey()})))
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0), reading=NEAR)
        moved = _north_of_here(-5000)
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", moved)

        _, started = _confirm_shown(world, corrections=(_correction("ST43", listed),))

        assert [d.kind for d in started.doubts] == [DoubtKind.MOVE_TO_NEW_STATION]
        assert _recorded(world, started).station == listed
        assert "ST43" not in _codes(world)


def _recorded_placement(world: RegisterWorld, *, read_again: bool = False) -> Deployment:
    """Record CAM 301's placement of 2 March and its working revision of 10 March.

    Both entries then leave the project, as a later period's import no longer reads them,
    unless the next import reads the same period again (UC-13 V9.1).
    """
    placed = _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
    revised = _add(world, 2, VisitAction.REVISION, typed_time(2026, 3, 10, 9, 0))
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
    if not read_again:
        del world.epicollect.entries[placed.id], world.epicollect.entries[revised.id]
    (row,) = world.rows(DeploymentRow)
    return _deployment(world, DeploymentId(uuid.UUID(row.id)))


def test_a_retrieval_of_the_import_ends_the_recorded_deployment_it_continues(
    tmp_path: Path,
) -> None:
    # The next period holds a revision of 20 March that found CAM 301 off and its retrieval on
    # 15 April. The period without work starts at the register's own revision of 10 March,
    # which found the camera working (D-664, D-666, row QFR4-4).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        recorded = _recorded_placement(world)
        _add(world, 3, VisitAction.REVISION, typed_time(2026, 3, 20, 9, 0), camera_on=False)
        _add(world, 4, VisitAction.RETRIEVAL, typed_time(2026, 4, 15, 9, 0))

        (continued,) = _confirm_shown(world)

        assert continued.built_deployment == recorded.id
        ended = _deployment(world, recorded.id)
        assert (ended.state, ended.period.end) == (
            DeploymentState.ENDED,
            _at(typed_time(2026, 4, 15, 9, 0)),
        )
        assert _visits_of(world, recorded.id) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
            VisitAction.REVISION,
            VisitAction.RETRIEVAL,
        ]
        (event,) = world.rows(CameraEventRow, CameraEventRow.visit.is_null(is_null=False))
        assert (event.kind, str(ended.ending_event)) == (
            CameraEventKind.RETRIEVED_AND_WORKING.value,
            event.id,
        )
        idle = one(world, PeriodWithoutWorkRow, PeriodWithoutWork)
        assert (idle.deployment, idle.period) == (
            recorded.id,
            Interval(_at(typed_time(2026, 3, 10, 9, 0)), _at(typed_time(2026, 3, 20, 9, 0))),
        )
        assert len(world.rows(DeploymentRow)) == 1


@pytest.mark.parametrize("period", ["later", "same"])
def test_a_relocation_of_the_import_ends_the_recorded_deployment_it_cuts(
    tmp_path: Path, period: str
) -> None:
    # Read again, the period still holds the registered placement and revision, which the walk
    # builds as a run of their own; the move still ends the recorded deployment (row FRC-5).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        recorded = _recorded_placement(world, read_again=period == "same")
        _add(world, 3, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)

        (started,) = _confirm_shown(world)

        cut = _deployment(world, recorded.id)
        assert (cut.state, cut.end_cause, cut.period.end) == (
            DeploymentState.ENDED,
            EndCause.RELOCATED,
            _at(typed_time(2026, 4, 2, 9, 0)),
        )
        assert _recorded(world, started).state is DeploymentState.ACTIVE
        assert _codes(world) == ["ST41", "ST43"]


def test_a_continued_deployment_without_its_retrieval_ends_on_her_date(tmp_path: Path) -> None:
    # The next period holds a revision of 20 March, which continues the recorded deployment,
    # and a placement of the same camera on 2 April without a retrieval between them. She ends
    # the recorded deployment on 25 March (row FR7-3, Q64).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        recorded = _recorded_placement(world)
        _add(world, 3, VisitAction.REVISION, typed_time(2026, 3, 20, 9, 0))
        _add(world, 4, VisitAction.PLACEMENT, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)
        end = _at(typed_time(2026, 3, 25, 9, 0))

        continued, placed = _confirm_shown(world, ends={recorded.id: end})

        assert continued.built_deployment == recorded.id
        assert [d.kind for d in continued.doubts] == [DoubtKind.MISSING_RETRIEVAL]
        ended = _deployment(world, recorded.id)
        assert (ended.state, ended.period.end) == (DeploymentState.ENDED, end)
        assert _visits_of(world, recorded.id) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
            VisitAction.REVISION,
        ]
        assert _recorded(world, placed).state is DeploymentState.ACTIVE


def test_a_confirmed_deployment_that_the_walk_does_not_build_records_nothing(
    tmp_path: Path,
) -> None:
    # plan_import runs CAM 301's placement on to its retrieval past the move of 2 April, while
    # the preview ends that deployment at the move (P2, row FR7-1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        _add(world, 2, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)
        _add(world, 3, VisitAction.RETRIEVAL, typed_time(2026, 4, 20, 9, 0), "ST43", reading=NEAR)
        before = world.snapshot()

        with pytest.raises(ValueError, match="none of the preview's"):
            world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))

        assert world.snapshot() == before


def test_a_visit_without_its_placement_starts_its_deployment_at_the_visit(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.REVISION, typed_time(2026, 4, 2, 9, 0))

        (shown,) = _confirm_shown(world)

        assert [d.kind for d in shown.doubts] == [DoubtKind.PLACEMENT_NOT_IN_REGISTER]
        recorded = _recorded(world, shown)
        assert recorded.period.start == _at(typed_time(2026, 4, 2, 9, 0))


@pytest.mark.parametrize(
    "action",
    [VisitAction.REVISION, VisitAction.RELOCATION],
    ids=["without-placement", "move-without-deployment"],
)
def test_refusing_the_fix_of_a_missing_placement_or_a_lone_move_records_nothing(
    tmp_path: Path, action: VisitAction
) -> None:
    # A lone revision has no placement, and a lone move has no deployment to end; refusing the
    # fix leaves PACHA no start and no deployment to record (UC-13 E14.1, row FRC-3).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, action, typed_time(2026, 4, 2, 9, 0))
        shown = _shown(world)
        confirmation = ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=(),
            confirmed_deployments=frozenset(b.built_deployment for b in shown),
            doubt_resolutions=_resolve(shown, accepted=False),
        )
        before = world.snapshot()

        with pytest.raises(ValueError, match="only with its proposed fix"):
            world.service.confirm_import(COORDINATOR, confirmation)

        assert world.snapshot() == before


def _season_at_st41(world: RegisterWorld) -> None:
    """List ST41 at HERE through an imported season, whose entries then leave the project."""
    _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
    _add(world, 2, VisitAction.RETRIEVAL, typed_time(2026, 3, 20, 9, 0))
    _confirm_shown(world)
    world.epicollect.entries.clear()


def _far_placement(world: RegisterWorld) -> None:
    """List ST41 at HERE through an imported season, then type ST41 again about 5 km away."""
    _season_at_st41(world)
    _add(world, 3, VisitAction.PLACEMENT, typed_time(2026, 5, 2, 9, 0), reading=NEAR)


def test_a_far_point_of_a_listed_name_adds_a_station_at_its_point_when_she_accepts_the_fix(
    tmp_path: Path,
) -> None:
    # The listed ST41 holds the typed code, so the new station takes ST41-2 (UC-13 V9.2, FRC-2).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _far_placement(world)

        (far,) = _confirm_shown(world)

        assert [d.kind for d in far.doubts] == [DoubtKind.NEW_STATION_FAR_FROM_NAME]
        assert _codes(world) == ["ST41", "ST41-2"]
        added = one(world, StationRow, Station, StationRow.code == "ST41-2")
        assert (_recorded(world, far).station, added.position) == (added.id, NEAR)


def test_a_far_point_of_a_listed_name_joins_the_listed_station_when_she_refuses_the_fix(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _far_placement(world)

        (far,) = _confirm_shown(world, accepted=False)

        assert [d.kind for d in far.doubts] == [DoubtKind.NEW_STATION_FAR_FROM_NAME]
        assert _codes(world) == ["ST41"]
        assert _station_code(world, _recorded(world, far).station) == "ST41"


def test_a_move_within_30_m_of_a_far_point_keeps_the_station_that_the_far_point_adds(
    tmp_path: Path,
) -> None:
    # CAM 301 moves 10 m from its far point on 2 June and types ST41 again. She accepts both
    # fixes. Within 30 m the move keeps the station of the deployment it cuts, ST41-2, so PACHA
    # adds one station for the name (UC-13 E14.1, Q8 of confirm_import, row FRC-1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _far_placement(world)
        moved = _north_of(NEAR, 10)
        _add(world, 4, VisitAction.RELOCATION, typed_time(2026, 6, 2, 9, 0), reading=moved)

        far, started = _confirm_shown(world)

        assert _codes(world) == ["ST41", "ST41-2"]
        added = one(world, StationRow, Station, StationRow.code == "ST41-2")
        assert [_recorded(world, shown).station for shown in (far, started)] == [
            added.id,
            added.id,
        ]
        assert _recorded(world, far).end_cause is EndCause.RELOCATED


def test_a_name_she_confirms_as_new_takes_a_station_of_its_own_at_a_listed_point(
    tmp_path: Path,
) -> None:
    # A placement typed ST50 stands at the point of the listed ST41, so the walk joins it to
    # ST41 whatever its name (UC-13 V9.2). She confirms ST50 as a new station, and her
    # correction applies to the deployment of that name (row QFR4-10).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _season_at_st41(world)
        _add(world, 3, VisitAction.PLACEMENT, typed_time(2026, 5, 2, 9, 0), "ST50")

        (placed,) = _confirm_shown(world, corrections=(_correction("ST50", None),))

        assert _codes(world) == ["ST41", "ST50"]
        assert _station_code(world, _recorded(world, placed).station) == "ST50"


@pytest.mark.parametrize("kind", ["swap", "two-places", "no-label"])
def test_a_doubt_that_needs_a_named_camera_is_refused_and_named(tmp_path: Path, kind: str) -> None:
    # Swaps, one camera at two places and an entry without a camera label wait for the cameras
    # she names (task FR-NAMED, row FRC-3).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        if kind == "no-label":
            typed = typed_time(2026, 3, 2, 9, 0)
            world.epicollect.add(visit_entry(1, VisitAction.PLACEMENT, typed, camera=""))
        else:
            _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        if kind == "swap":
            _add(world, 2, VisitAction.SWAP, typed_time(2026, 4, 2, 9, 0))
        elif kind == "two-places":
            _add(world, 2, VisitAction.PLACEMENT, typed_time(2026, 4, 2, 9, 0), "ST43", NEAR)
            _add(world, 3, VisitAction.REVISION, typed_time(2026, 4, 9, 9, 0))
        shown = _shown(world)
        ends = {b.built_deployment: b.start for b in shown}
        confirmation = ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=(),
            confirmed_deployments=frozenset(ends),
            doubt_resolutions=_resolve(shown, ends=ends),
        )
        before = world.snapshot()

        with pytest.raises(ValueError, match="waits for a camera that she names"):
            world.service.confirm_import(COORDINATOR, confirmation)

        assert world.snapshot() == before


def test_a_resolution_that_sends_a_visit_to_another_camera_is_refused(tmp_path: Path) -> None:
    # A lone move belongs to no deployment of CAM 301, and she names CAM 207 for it, which
    # task FR-NAMED records (row FRC-3).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera: CameraId = world.camera()
        _add(world, 1, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0))
        (shown,) = _shown(world)
        (resolution,) = _resolve([shown])
        confirmation = ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=(),
            confirmed_deployments=frozenset({shown.built_deployment}),
            doubt_resolutions=(resolution.model_copy(update={"camera": camera}),),
        )
        before = world.snapshot()

        with pytest.raises(ValueError, match="waits for a camera that she names"):
            world.service.confirm_import(COORDINATOR, confirmation)

        assert [d.kind for d in shown.doubts] == [DoubtKind.VISIT_WITHOUT_DEPLOYMENT]
        assert world.snapshot() == before


def test_a_doubt_without_its_resolution_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.REVISION, typed_time(2026, 4, 2, 9, 0))
        (shown,) = _shown(world)
        confirmation = ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=(),
            confirmed_deployments=frozenset({shown.built_deployment}),
            doubt_resolutions=(),
        )

        with pytest.raises(ValueError, match="has no resolution"):
            world.service.confirm_import(COORDINATOR, confirmation)


def test_a_station_correction_moves_every_deployment_of_the_name(tmp_path: Path) -> None:
    # CAM 301 and CAM 302 stand at «ST4l», about 5 km from the listed ST22, so only her
    # correction of the name can stand them at ST22 (UC-13 V9.2, row QFR4-10).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        listed = world.deployment(world.camera(), frozenset({world.survey()}))
        station = _deployment(world, listed).station
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0), "ST4l", NEAR)
        other = visit_entry(
            2, VisitAction.PLACEMENT, typed_time(2026, 3, 3, 9, 0), camera="CAM 302", station="ST4l"
        )
        world.epicollect.add(dataclasses.replace(other, gps_reading=NEAR))

        shown = _confirm_shown(world, corrections=(_correction("ST4l", station),))

        assert [_recorded(world, one_shown).station for one_shown in shown] == [station, station]
        assert _codes(world) == ["ST22"]


def test_an_entry_whose_visit_she_deleted_stays_registered_when_its_period_is_read_again(
    tmp_path: Path,
) -> None:
    # She deletes the visit of CAM 301's registered revision of 10 March, and the register keeps
    # its entry (UC-13 V16.5). An export file made before Epicollect lost the entry still holds
    # it (UC-13 V6), so reading the period again finds it with the placement and a move of
    # 2 April. The preview offers only the move's deployment, and the move ends the recorded
    # deployment that the placement's visit stands in (D-647, row FRC-5).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        recorded = _recorded_placement(world, read_again=True)
        (revision,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        deleted = VisitDeletion(
            visit=VisitId(uuid.UUID(revision.id)), delete=True, move_card_to=None
        )
        world.service.confirm_visit_changes(
            COORDINATOR,
            VisitChanges(answer_choices=(), visit_deletions=(deleted,), doubt_resolutions=()),
        )
        _add(world, 3, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", reading=NEAR)

        (started,) = _confirm_shown(world)

        assert [d.kind for d in started.doubts] == [DoubtKind.MOVE_TO_NEW_STATION]
        cut = _deployment(world, recorded.id)
        assert (cut.state, cut.end_cause, cut.period.end) == (
            DeploymentState.ENDED,
            EndCause.RELOCATED,
            _at(typed_time(2026, 4, 2, 9, 0)),
        )
        assert _visits_of(world, recorded.id) == [VisitAction.PLACEMENT]
        assert len(world.rows(EpicollectEntryRow)) == 3


_ACTIONS = st.sampled_from(
    [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL, VisitAction.RELOCATION]
)


def _site_entries(actions: list[VisitAction]) -> list[Entry]:
    """Give one entry a day; each move takes the camera to the other of two sites 5 km apart."""
    entries, site = [], 0
    for number, action in enumerate(actions):
        site = 1 - site if action is VisitAction.RELOCATION else site
        typed = typed_time(2026, 3, 1, 9, 0) + dt.timedelta(days=number)
        found = visit_entry(number, action, typed, station=("ST41", "ST43")[site])
        entries.append(dataclasses.replace(found, gps_reading=(HERE, NEAR)[site]))
    return entries


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(actions=st.lists(_ACTIONS, min_size=1, max_size=8))
def test_every_entry_of_a_confirmed_preview_lands_in_exactly_one_visit(
    actions: list[VisitAction],
) -> None:
    # Without swaps, every doubt has a fix that PACHA records; a missing retrieval takes her end
    # date, the deployment's last visit (UC-13 E14.1).
    entries = _site_entries(actions)
    with tempfile.TemporaryDirectory() as folder, RegisterWorld.open(Path(folder)) as world:
        connected(world)
        world.epicollect.add(*entries)
        shown = _shown(world)
        ends = {b.built_deployment: b.visits[-1].moment for b in shown}

        world.service.confirm_import(
            COORDINATOR,
            ImportConfirmation(
                request=request(frozenset()),
                grouping_corrections=(),
                confirmed_deployments=frozenset(ends),
                doubt_resolutions=_resolve(shown, ends=ends),
            ),
        )

        registered = world.rows(EpicollectEntryRow)
        assert sorted(row.id for row in registered) == sorted(e.identifier for e in entries)
        assert len({row.visit for row in registered}) == len(entries)
        assert len(world.rows(VisitRow)) == len(entries)
        assert len(world.rows(DeploymentRow)) == len(shown)
        # Each site has one name and one point, so the preview shows one station per site.
        assert _codes(world) == sorted({entry.station_name for entry in entries})


def _visit_of(world: RegisterWorld, number: int) -> VisitRow:
    """Give the visit that the entry of an invented number gave."""
    (entry,) = [r for r in world.rows(EpicollectEntryRow) if r.id.endswith(str(number + 7000))]
    (visit,) = world.rows(VisitRow, VisitRow.id == entry.visit)
    return visit


@pytest.mark.parametrize("changed", ["ended", "moved in", "started and ended"])
def test_a_visit_change_keeps_the_end_that_an_imported_move_gave(
    tmp_path: Path, changed: str
) -> None:
    # CAM 301 stands at ST41 from 2 March, moves to ST43 on 2 April and to ST45 on 2 May. An
    # imported move keeps its visit in the deployment that it starts (row FRC-1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _add(world, 1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        _add(world, 2, VisitAction.REVISION, typed_time(2026, 3, 20, 9, 0))
        _add(world, 3, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0), "ST43", NEAR)
        _add(world, 4, VisitAction.REVISION, typed_time(2026, 4, 20, 9, 0), "ST43", NEAR)
        far = _north_of_here(12_000)
        _add(world, 5, VisitAction.RELOCATION, typed_time(2026, 5, 2, 9, 0), "ST45", far)
        world.epicollect.add(
            visit_entry(6, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0), camera="CAM 302"),
            visit_entry(7, VisitAction.REVISION, typed_time(2026, 3, 25, 9, 0), camera="CAM 302"),
        )
        _confirm_shown(world)
        number = {"ended": 2, "moved in": 7, "started and ended": 4}[changed]
        visit = _visit_of(world, number)
        kept = [DeploymentId(uuid.UUID(_visit_of(world, first).deployment)) for first in (1, 3)]
        before = [_deployment(world, deployment) for deployment in kept]
        (camera,) = world.rows(CameraRow, CameraRow.identifier == "CAM 301")
        moment = dt.datetime.fromisoformat(visit.moment) + dt.timedelta(hours=2)
        given = (
            {"camera": CameraId(uuid.UUID(camera.id))}
            if changed == "moved in"
            else {"moment": moment}
        )
        correction = VisitCorrection.model_validate(
            dict.fromkeys(VisitCorrection.model_fields)
            | {"visit": VisitId(uuid.UUID(visit.id))}
            | given
        )
        changes = VisitChanges(
            answer_choices=(),
            visit_deletions=(),
            doubt_resolutions=(),
            visit_corrections=(correction,),
        )

        world.service.confirm_visit_changes(COORDINATOR, changes)

        assert [_deployment(world, deployment) for deployment in kept] == before
