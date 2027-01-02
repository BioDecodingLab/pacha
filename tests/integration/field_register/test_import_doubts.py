"""The import's preview gives every entry a deployment and each case of UC-13 E14.1 its doubt.

``plan_import`` leaves out swaps, relocations and the entries that no placement opens, so the
preview builds those deployments itself and marks each with its doubt and proposed fix, over the
register's real SQLite file (D-652). A recorded deployment also gets a doubt for each stretch
whose times Media cannot rebuild, which a fake of Media gives (D-981).
"""

import dataclasses
import datetime as dt
import math
import uuid
from pathlib import Path

from pacha.field_register.import_views import planned_visit_id
from pacha.field_register.imports import plan_import
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.field_register.tables import DeploymentRow, VisitRow
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    ImportConfirmation,
    ImportDoubt,
    Period,
    Position,
)
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, StationId, VisitId
from tests.contract_bindings.field_register.epicollect import (
    OFFSET,
    confirm_all,
    connected,
    request,
    visit_entry,
)
from tests.support.field_register import COORDINATOR, HERE, NEAR, RegisterWorld, typed_time


def _north_of_here(metres: float) -> Position:
    """Give the point this many metres north of the reading that every invented entry takes."""
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=HERE.latitude + degrees, longitude=HERE.longitude)


def _at(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per answer a test sets.
    world: RegisterWorld,
    number: int,
    action: VisitAction,
    typed: dt.datetime,
    *,
    camera: str = "CAM 301",
    station: str = "ST41",
    reading: Position = HERE,
) -> VisitId:
    """Put an invented entry in the project and give the visit under which the preview shows it."""
    found = visit_entry(number, action, typed, camera=camera, station=station)
    world.epicollect.add(dataclasses.replace(found, gps_reading=reading))
    return planned_visit_id(found.identifier)


def _shown(world: RegisterWorld) -> tuple[BuiltDeployment, ...]:
    return world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments


def _marks(doubts: tuple[ImportDoubt, ...] | list[ImportDoubt]) -> list[tuple[DoubtKind, object]]:
    return [(d.kind, d.visit) for d in doubts]


def test_a_revision_that_no_placement_opens_starts_a_deployment_with_its_doubt(
    tmp_path: Path,
) -> None:
    # CAM 999's lone revision at ST42 has no placement in the register, so it starts a
    # deployment at its first card's first photo or on her date (UC-13 V9 rule 3, E14.1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _at(world, 70, VisitAction.REVISION, typed_time(2026, 4, 2, 10, 0), camera="CAM 999")
        (shown,) = _shown(world)
        assert (shown.camera_label, len(shown.visits)) == ("CAM 999", 1)
        assert _marks(shown.doubts) == [(DoubtKind.PLACEMENT_NOT_IN_REGISTER, None)]
        listed = world.service.list_import_doubts(COORDINATOR, request(frozenset()))
        assert [(d.doubt, d.built_deployment) for d in listed] == [
            (shown.doubts[0].doubt, shown.built_deployment)
        ]


def test_a_relocation_and_a_swap_end_their_deployments_with_their_doubts(tmp_path: Path) -> None:
    # CAM 301 stands at ST41 in the register since 2 March. The team moves it about 5 km on
    # 2 April, swaps it on 2 May without naming the camera brought, and retrieves it on 2 June.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)))
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        moved, swapped, _ = (
            _at(
                world,
                number,
                action,
                typed_time(2026, month, 2, 9, 0),
                station="ST43",
                reading=NEAR,
            )
            for number, action, month in [
                (71, VisitAction.RELOCATION, 4),
                (72, VisitAction.SWAP, 5),
                (73, VisitAction.RETRIEVAL, 6),
            ]
        )
        at_new_point, after_swap = _shown(world)
        assert _marks(at_new_point.doubts) == [
            (DoubtKind.MOVE_TO_NEW_STATION, moved),
            (DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT, swapped),
        ]
        assert at_new_point.end == typed_time(2026, 5, 2, 9, 0).replace(tzinfo=dt.timezone(OFFSET))
        assert _marks(after_swap.doubts) == [(DoubtKind.PLACEMENT_NOT_IN_REGISTER, None)]
        listed = world.service.list_import_doubts(COORDINATOR, request(frozenset()))
        assert [d.kind for d in listed] == [
            DoubtKind.MOVE_TO_NEW_STATION,
            DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT,
            DoubtKind.PLACEMENT_NOT_IN_REGISTER,
        ]


def test_a_relocation_29_m_away_starts_the_next_deployment_without_a_doubt(
    tmp_path: Path,
) -> None:
    # A move always ends the deployment and starts another. 29 m away it stays at its station,
    # and 31 m away it goes to a new station with a doubt (UC-13 E14.1).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _at(world, 74, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        move = visit_entry(75, VisitAction.RELOCATION, typed_time(2026, 4, 2, 9, 0))
        world.epicollect.add(dataclasses.replace(move, gps_reading=_north_of_here(29)))
        first, second = _shown(world)
        moment = typed_time(2026, 4, 2, 9, 0).replace(tzinfo=dt.timezone(OFFSET))
        assert (first.end, second.start, second.end) == (moment, moment, None)
        assert (first.doubts, second.doubts, len(second.visits)) == ((), (), 1)
        world.epicollect.entries[move.id] = dataclasses.replace(
            move, gps_reading=_north_of_here(31)
        )
        assert [d.kind for d in _shown(world)[1].doubts] == [DoubtKind.MOVE_TO_NEW_STATION]


def test_a_visit_away_from_its_deployment_shows_where_the_camera_stands(tmp_path: Path) -> None:
    # CAM 301 is placed at ST41 and again at ST43 with no retrieval between. A revision at ST41
    # afterwards shows the camera at two places, and one at ST44 a visit without its deployment.
    # ST43 lies 1 km and ST44 2 km from ST41, since a reading within 30 m of a station joins it.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _at(world, 76, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        placed_apart = typed_time(2026, 5, 2, 9, 0)
        _at(
            world,
            77,
            VisitAction.PLACEMENT,
            placed_apart,
            station="ST43",
            reading=_north_of_here(1_000),
        )
        back = _at(world, 78, VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0))
        seen_apart = typed_time(2026, 5, 20, 9, 0)
        away = _at(
            world,
            79,
            VisitAction.REVISION,
            seen_apart,
            station="ST44",
            reading=_north_of_here(2_000),
        )
        first, second = _shown(world)
        assert _marks(first.doubts) == [(DoubtKind.MISSING_RETRIEVAL, None)]
        assert _marks(second.doubts) == [
            (DoubtKind.SAME_CAMERA_AT_TWO_PLACES, back),
            (DoubtKind.VISIT_WITHOUT_DEPLOYMENT, away),
        ]
        # Both deployments open with a placement, so confirm_import plans them alike (FR7-1).
        planned = plan_import(list(world.epicollect.entries.values()), OFFSET)
        assert [b.id for b in planned] == [first.built_deployment, second.built_deployment]


def test_later_visits_continue_the_recorded_deployment_of_their_camera(tmp_path: Path) -> None:
    # The register holds CAM 301's placement at ST41, and the project's next period holds only
    # its revisions: the one at ST41 continues the recorded deployment, the one at ST44, about 5 km
    # away, does not.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placed = visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        world.epicollect.add(placed)
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        (running,) = world.rows(DeploymentRow)
        del world.epicollect.entries[placed.id]
        # The first revision bears the placement's own minute, which the deployment already holds.
        _at(world, 80, VisitAction.REVISION, typed_time(2026, 3, 2, 9, 0))
        later = typed_time(2026, 3, 25, 9, 0)
        away = _at(world, 81, VisitAction.REVISION, later, station="ST44", reading=NEAR)
        (shown,) = _shown(world)
        assert (shown.built_deployment, shown.start) == (
            DeploymentId(uuid.UUID(running.id)),
            typed_time(2026, 3, 2, 9, 0).replace(tzinfo=dt.timezone(OFFSET)),
        )
        assert _marks(shown.doubts) == [(DoubtKind.VISIT_WITHOUT_DEPLOYMENT, away)]


def test_a_continuation_on_a_later_day_keeps_the_recorded_start_and_station(
    tmp_path: Path,
) -> None:
    # CAM 301 stands at ST41 since 2 March. The next period's first visit, on 25 March, is typed
    # at ST44, about 5 km away; the team retrieves the camera at ST41 on 25 April and places it
    # again on 1 May. The deployment still starts on 2 March at ST41 (UC-13 V9.2).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placed = visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        world.epicollect.add(placed)
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        (running,) = world.rows(DeploymentRow)
        del world.epicollect.entries[placed.id]
        march = typed_time(2026, 3, 25, 9, 0)
        away = _at(world, 82, VisitAction.REVISION, march, station="ST44", reading=NEAR)
        _at(world, 83, VisitAction.RETRIEVAL, typed_time(2026, 4, 25, 9, 0))
        _at(world, 84, VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0))
        preview = world.service.get_import_preview(COORDINATOR, request(frozenset()))
        continued, placed_again = preview.deployments
        start = typed_time(2026, 3, 2, 9, 0).replace(tzinfo=dt.timezone(OFFSET))
        assert (continued.built_deployment, continued.station_label, continued.start) == (
            DeploymentId(uuid.UUID(running.id)),
            "ST41",
            start,
        )
        assert _marks(continued.doubts) == [(DoubtKind.VISIT_WITHOUT_DEPLOYMENT, away)]
        # The retrieval of 25 April ends the recorded deployment, so the placement of 1 May
        # leaves it with no missing retrieval.
        assert placed_again.doubts == ()
        # Both deployments stand at the listed ST41, so the preview proposes no new station.
        assert [(g.station, g.proposed_new) for g in preview.stations] == [
            (StationId(uuid.UUID(running.station)), False)
        ]


def _continued_deployment(world: RegisterWorld) -> DeploymentId:
    """Register CAM 301's placement at ST41, then leave the project with a later revision."""
    connected(world)
    placed = visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
    world.epicollect.add(placed)
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
    (running,) = world.rows(DeploymentRow)
    del world.epicollect.entries[placed.id]
    _at(world, 90, VisitAction.REVISION, typed_time(2026, 3, 25, 9, 0))
    return DeploymentId(uuid.UUID(running.id))


def test_each_stretch_of_a_continued_deployment_gets_its_doubt_with_days_and_nights(
    tmp_path: Path,
) -> None:
    # Media holds two stretches of CAM 301's recorded deployment: 18 nights from 4 to 22 March
    # and one night from 30 April to 1 May (UC-13 V9.2, E14.1, D-981).
    with RegisterWorld.open(tmp_path) as world:
        running = _continued_deployment(world)
        world.times.spans[running] = [
            Period(start=dt.date(2026, 3, 4), end=dt.date(2026, 3, 22)),
            Period(start=dt.date(2026, 4, 30), end=dt.date(2026, 5, 1)),
        ]
        (shown,) = _shown(world)
        listed = world.service.list_import_doubts(COORDINATOR, request(frozenset()))
        assert [(d.reason, d.proposed_fix) for d in shown.doubts] == [
            (
                (
                    "No se pudieron reconstruir las horas entre el 4 mar 2026 y el 22 mar 2026: "
                    "18 noches."
                ),
                "Dejar esas 18 noches fuera del esfuerzo, con la marca «hora no recuperable».",
            ),
            (
                (
                    "No se pudieron reconstruir las horas entre el 30 abr 2026 y el 1 may 2026: "
                    "1 noche."
                ),
                "Dejar esa noche fuera del esfuerzo, con la marca «hora no recuperable».",
            ),
        ]
        marked = (DoubtKind.UNRECOVERABLE_TIMES, running, None)
        assert [(d.kind, d.built_deployment, d.visit) for d in shown.doubts] == [marked, marked]
        # A resolution names its doubt, so two stretches need two identifiers.
        assert len({d.doubt for d in shown.doubts}) == 2
        assert listed == list(shown.doubts)


def test_a_continued_deployment_without_a_stretch_carries_no_doubt_of_times(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _continued_deployment(world)
        (shown,) = _shown(world)
        assert shown.doubts == ()


def test_a_deployment_that_the_import_builds_anew_carries_no_doubt_of_times(
    tmp_path: Path,
) -> None:
    # A new deployment holds no media yet, so the preview asks Media nothing about it, even
    # though the fake would answer for its identifier.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _at(world, 91, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0))
        (planned,) = _shown(world)
        world.times.spans[planned.built_deployment] = [
            Period(start=dt.date(2026, 3, 4), end=dt.date(2026, 3, 22))
        ]
        (shown,) = _shown(world)
        assert shown.doubts == ()


def test_refusing_the_fix_of_a_stretch_still_records_the_visits_that_continue(
    tmp_path: Path,
) -> None:
    # The nights will stay out of the effort whatever she answers, once the trap-nights leave
    # them out (row FRQ3-4), so her answer only has to exist (row FRC-3).
    with RegisterWorld.open(tmp_path) as world:
        running = _continued_deployment(world)
        world.times.spans[running] = [Period(start=dt.date(2026, 3, 4), end=dt.date(2026, 3, 22))]
        (shown,) = _shown(world)
        refusal = DoubtResolution(
            doubt=shown.doubts[0].doubt, accepted_fix=False, end_date=None, camera=None
        )
        confirmation = ImportConfirmation(
            request=request(frozenset()),
            grouping_corrections=(),
            confirmed_deployments=frozenset({running}),
            doubt_resolutions=(refusal,),
        )
        world.service.confirm_import(COORDINATOR, confirmation)
        assert len(world.rows(VisitRow)) == 2
