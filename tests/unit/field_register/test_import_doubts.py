"""The walk over an import's entries leaves no entry out and keeps the plan's identifiers.

UC-13 E14.1 gives each entry that ``plan_import`` leaves out a doubt with its fix, and D-652 forbids
fixing a visit silently, so no entry may vanish from the preview.
"""

import dataclasses
import datetime as dt
import math
import uuid
from collections.abc import Collection, Mapping

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Entry, Station
from pacha.field_register.import_doubts import (
    EntryDoubt,
    RecordedRun,
    ShownDeployment,
    WalkPlaces,
    proposed_stations,
    walk_import,
)
from pacha.field_register.import_views import STATION_JOIN_DEFAULTS
from pacha.field_register.imports import plan_import
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId
from tests.support.field_register import HERE, NEAR, ORGANISATION, entry, typed_time

_OFFSET = dt.timedelta(hours=-5)
_NO_STATIONS = WalkPlaces(stations=(), limits=STATION_JOIN_DEFAULTS, proposed={})
_DAYS = st.lists(st.sampled_from(list(VisitAction)), min_size=1, max_size=12)


def _walk_proposing(
    entries: Collection[Entry],
    utc_offset: dt.timedelta,
    places: WalkPlaces,
    recorded: Mapping[str, RecordedRun],
) -> list[ShownDeployment]:
    """Walk the entries over the stations that the import proposes for them, as it does."""
    proposed = proposed_stations(entries, utc_offset, places.stations, places.limits)
    return walk_import(
        entries, utc_offset, dataclasses.replace(places, proposed=proposed), recorded
    )


def _entries(actions: list[VisitAction]) -> list[Entry]:
    return [
        entry(number, action, typed_time(2026, 3, 1, 9, 0) + dt.timedelta(days=number))
        for number, action in enumerate(actions)
    ]


@given(actions=_DAYS)
def test_every_entry_of_the_import_lands_in_exactly_one_deployment(
    actions: list[VisitAction],
) -> None:
    entries = _entries(actions)
    shown = _walk_proposing(entries, _OFFSET, _NO_STATIONS, {})
    placed = [v.entry.identifier for s in shown for v in s.planned.built.visits]
    assert sorted(placed) == sorted(e.identifier for e in entries)


_OPENED_OR_NOT = st.sampled_from(
    [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL]
)


@given(actions=st.lists(_OPENED_OR_NOT, max_size=8))
def test_deployments_that_placements_open_keep_the_plans_identifiers(
    actions: list[VisitAction],
) -> None:
    # Without swaps and relocations, the walk builds plan_import's deployments, so
    # confirm_import names them alike (FR7-1), and each visit that no placement opens starts a
    # deployment with its doubt (UC-13 V9 rule 3).
    entries = _entries([VisitAction.PLACEMENT, *actions])
    shown = _walk_proposing(entries, _OFFSET, _NO_STATIONS, {})
    opened = [s for s in shown if s.planned.built.visits[0].entry.action is VisitAction.PLACEMENT]
    assert [s.planned for s in opened] == plan_import(entries, _OFFSET)
    orphan = EntryDoubt(kind=DoubtKind.PLACEMENT_NOT_IN_REGISTER, entry=None)
    assert [s.doubts for s in shown if s not in opened] == [
        (orphan,) for s in shown if s not in opened
    ]


def _cut(entries: list[Entry], placement: int) -> bool:
    """Tell whether a relocation or a swap falls before the end of plan_import's deployment."""
    for later in entries[placement + 1 :]:
        if later.action in {VisitAction.RELOCATION, VisitAction.SWAP}:
            return True
        if later.action in {VisitAction.PLACEMENT, VisitAction.RETRIEVAL}:
            return False
    return False


@given(actions=st.lists(st.sampled_from(list(VisitAction)), max_size=10))
def test_a_deployment_equals_the_plans_unless_a_move_or_a_swap_cuts_it(
    actions: list[VisitAction],
) -> None:
    # plan_import skips relocations and swaps and runs on past them, so its deployment equals
    # the walk's only where neither falls before the retrieval or the camera's next placement.
    # There the walk keeps plan_import's identifier (row FR7-1).
    entries = _entries([VisitAction.PLACEMENT, *actions])
    planned = {p.built.visits[0].entry.identifier: p for p in plan_import(entries, _OFFSET)}
    for shown in _walk_proposing(entries, _OFFSET, _NO_STATIONS, {}):
        first = shown.planned.built.visits[0].entry
        if first.action is VisitAction.PLACEMENT:
            cut = _cut(entries, entries.index(first))
            assert (shown.planned == planned[first.identifier]) is not cut


def _north(point: Position, metres: float) -> Position:
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=point.latitude + degrees, longitude=point.longitude)


def _moved(*entries: Entry, places: WalkPlaces = _NO_STATIONS) -> tuple[EntryDoubt, ...]:
    """Give the doubts of the deployment that the camera's last relocation starts."""
    return _walk_proposing(entries, _OFFSET, places, {})[-1].doubts


def test_a_move_without_a_gps_reading_goes_to_a_new_station_with_its_doubt() -> None:
    # Without a reading, the distance of the move is unknown, so PACHA cannot keep the camera at
    # its station (UC-13 E14.1, QFR4-13).
    placed, moved = _entries([VisitAction.PLACEMENT, VisitAction.RELOCATION])
    moved = dataclasses.replace(moved, gps_reading=None)
    assert _moved(placed, moved) == (
        EntryDoubt(kind=DoubtKind.MOVE_TO_NEW_STATION, entry=moved.identifier),
    )


def test_a_move_is_measured_from_the_listed_station_and_not_from_the_placements_reading() -> None:
    # The placement joins the listed station 60 m from its point, and the move lands on that
    # point: 0 m from the station, though 60 m from the placement's reading (UC-13 E14.1).
    station = Station.create("Upper lookout", ORGANISATION, position=_north(HERE, -60))
    places = WalkPlaces(stations=(station,), limits=STATION_JOIN_DEFAULTS, proposed={})
    placed, moved = _entries([VisitAction.PLACEMENT, VisitAction.RELOCATION])
    moved = dataclasses.replace(moved, gps_reading=station.position)
    assert _moved(placed, moved, places=places) == ()


def test_a_move_within_30_m_keeps_its_station_whatever_name_it_types() -> None:
    # The move 20 m away types another name, yet the camera stays at its station, so a later
    # revision there is no visit away from its deployment (UC-13 E14.1).
    placed, moved, revised = _entries(
        [VisitAction.PLACEMENT, VisitAction.RELOCATION, VisitAction.REVISION]
    )
    moved = dataclasses.replace(moved, station_name="Lower lookout", gps_reading=_north(HERE, 20))
    assert _moved(placed, moved, revised) == ()


def test_a_camera_whose_first_entry_is_a_move_shows_the_move_without_its_deployment() -> None:
    moved, revised = _entries([VisitAction.RELOCATION, VisitAction.REVISION])
    (shown,) = _walk_proposing([moved, revised], _OFFSET, _NO_STATIONS, {})
    assert shown.doubts == (
        EntryDoubt(kind=DoubtKind.VISIT_WITHOUT_DEPLOYMENT, entry=moved.identifier),
    )
    assert [v.entry for v in shown.planned.built.visits] == [moved, revised]


_ST41 = Station.create("ST41", ORGANISATION, position=HERE)
_AT_ST41 = WalkPlaces(stations=(_ST41,), limits=STATION_JOIN_DEFAULTS, proposed={})


_SINCE_2_MARCH = RecordedRun(
    deployment=DeploymentId(uuid.UUID(int=41)),
    start=typed_time(2026, 3, 2, 9, 0).replace(tzinfo=dt.timezone(_OFFSET)),
    station=_ST41.id,
    station_code="ST41",
)
"""CAM 207's recorded deployment at ST41 since 2 March at 09:00."""


def _at(number: int, action: VisitAction, month: int, day: int, *, on: bool = True) -> Entry:
    return entry(number, action, typed_time(2026, month, day, 9, 0), camera_on=on)


def test_visits_that_continue_the_recorded_deployment_keep_its_start_and_station() -> None:
    # The revision of 25 March found the camera off, so its period without work counts from the
    # recorded start of 2 March; the retrieval of 10 April counts from that revision, after which
    # the team restarted the camera (D-648, D-666).
    entries = [
        _at(1, VisitAction.REVISION, 3, 25, on=False),
        _at(2, VisitAction.RETRIEVAL, 4, 10, on=False),
    ]
    (shown,) = _walk_proposing(entries, _OFFSET, _AT_ST41, {"CAM 207": _SINCE_2_MARCH})
    planned = shown.planned
    assert (planned.id, planned.station_label, planned.built.start) == (
        _SINCE_2_MARCH.deployment,
        "ST41",
        _SINCE_2_MARCH.start,
    )
    revised = typed_time(2026, 3, 25, 9, 0).replace(tzinfo=dt.timezone(_OFFSET))
    assert [v.last_working for v in planned.built.visits] == [_SINCE_2_MARCH.start, revised]
    assert (shown.recorded, shown.doubts) == (_SINCE_2_MARCH, ())


def test_a_visit_after_the_imports_own_retrieval_does_not_rejoin_the_recorded_deployment() -> None:
    entries = [
        _at(1, VisitAction.PLACEMENT, 4, 1),
        _at(2, VisitAction.RETRIEVAL, 5, 1),
        _at(3, VisitAction.REVISION, 6, 1),
    ]
    *_, after = _walk_proposing(entries, _OFFSET, _NO_STATIONS, {"CAM 207": _SINCE_2_MARCH})
    assert (after.recorded, after.doubts) == (
        None,
        (EntryDoubt(kind=DoubtKind.PLACEMENT_NOT_IN_REGISTER, entry=None),),
    )


def test_a_visit_back_at_the_station_that_a_placement_left_open_shows_two_places() -> None:
    # The placement about 5 km away leaves the recorded deployment at ST41 without retrieval, so
    # the camera may still stand there, and the revision at ST41 shows it at two places
    # (UC-13 E14.1).
    placed = dataclasses.replace(
        _at(1, VisitAction.PLACEMENT, 4, 1), station_name="ST44", gps_reading=NEAR
    )
    revised = dataclasses.replace(_at(2, VisitAction.REVISION, 4, 10), station_name="ST41")
    (shown,) = _walk_proposing([placed, revised], _OFFSET, _AT_ST41, {"CAM 207": _SINCE_2_MARCH})
    assert shown.doubts == (
        EntryDoubt(kind=DoubtKind.SAME_CAMERA_AT_TWO_PLACES, entry=revised.identifier),
    )


def test_a_visit_before_the_recorded_start_continues_nothing() -> None:
    # The recorded deployment starts on 2 March, so a revision of 25 February cannot belong to
    # it and starts a deployment that no placement opens (UC-13 V9 rule 3).
    revised = _at(1, VisitAction.REVISION, 2, 25)
    (shown,) = _walk_proposing([revised], _OFFSET, _AT_ST41, {"CAM 207": _SINCE_2_MARCH})
    assert (shown.recorded, shown.doubts) == (
        None,
        (EntryDoubt(kind=DoubtKind.PLACEMENT_NOT_IN_REGISTER, entry=None),),
    )


def test_visits_of_one_minute_go_in_the_order_the_phone_created_them() -> None:
    # Rule 1 of D-652: the phone's creation orders two visits typed at one minute, before the
    # identifier does.
    typed = typed_time(2026, 3, 1, 10, 0)
    created = typed.replace(tzinfo=dt.UTC) + dt.timedelta(hours=5)
    placed = _at(1, VisitAction.PLACEMENT, 3, 1)
    first = entry(3, VisitAction.REVISION, typed, created_at=created + dt.timedelta(minutes=2))
    second = entry(2, VisitAction.REVISION, typed, created_at=created + dt.timedelta(minutes=5))
    (shown,) = _walk_proposing([second, placed, first], _OFFSET, _NO_STATIONS, {})
    assert [v.entry for v in shown.planned.built.visits] == [placed, first, second]


def test_a_continued_visit_counts_the_last_working_moment_that_the_register_knows() -> None:
    # The register holds a revision of 10 March that found the camera working, so the period
    # without work of the revision of 25 March starts there, as confirm_import records it
    # (D-664, D-666, row QFR4-4).
    worked = typed_time(2026, 3, 10, 9, 0).replace(tzinfo=dt.timezone(_OFFSET))
    recorded = dataclasses.replace(_SINCE_2_MARCH, last_working=worked)
    revised = _at(1, VisitAction.REVISION, 3, 25, on=False)
    (shown,) = _walk_proposing([revised], _OFFSET, _AT_ST41, {"CAM 207": recorded})
    assert [v.last_working for v in shown.planned.built.visits] == [worked]
    assert shown.planned.built.start == _SINCE_2_MARCH.start


@pytest.mark.parametrize("metres", [29, 31])
def test_a_move_names_the_deployment_it_cuts_and_keeps_its_place_within_30_m(
    metres: float,
) -> None:
    # Within the second limit of 30 m, the next deployment stands where the cut one stood
    # (UC-13 E14.1).
    kept = metres < STATION_JOIN_DEFAULTS.any_name_metres
    placed, moved = _entries([VisitAction.PLACEMENT, VisitAction.RELOCATION])
    moved = dataclasses.replace(moved, gps_reading=_north(_ST41.position or HERE, metres))
    cut, started = _walk_proposing([placed, moved], _OFFSET, _AT_ST41, {})
    assert started.cuts == cut.planned.id
    assert (started.place == cut.place == _ST41.id) is kept
    assert (cut.cuts, cut.recorded) == (None, None)


def test_a_move_that_cuts_the_recorded_deployment_names_it() -> None:
    # The import's first visit of CAM 207 moves it about 5 km, so it ends the deployment that
    # the register holds since 2 March; the preview shows only the deployment it starts.
    moved = dataclasses.replace(_at(1, VisitAction.RELOCATION, 4, 2), gps_reading=NEAR)
    (started,) = _walk_proposing([moved], _OFFSET, _AT_ST41, {"CAM 207": _SINCE_2_MARCH})
    assert started.cuts == _SINCE_2_MARCH.deployment
    assert started.recorded is None
    assert [d.kind for d in started.doubts] == [DoubtKind.MOVE_TO_NEW_STATION]


def test_a_move_without_a_deployment_cuts_nothing() -> None:
    moved, revised = _entries([VisitAction.RELOCATION, VisitAction.REVISION])
    (shown,) = _walk_proposing([moved, revised], _OFFSET, _NO_STATIONS, {})
    assert shown.cuts is None
