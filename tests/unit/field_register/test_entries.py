"""The rules that build one deployment from a coordinator's chosen Epicollect entries (D-652)."""

import datetime as dt
import itertools
import random
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Camera, Deployment, Entry, EpicollectEntry, Station, Visit
from pacha.field_register.entries import build_deployment, visit_moment
from pacha.field_register.rules import overlaps
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.values import Interval
from tests.support.field_register import (
    COORDINATOR,
    NOW,
    ORGANISATION,
    UTC_MINUS_5,
    entry,
    typed_time,
)

PLACED: Final = typed_time(2026, 2, 27, 9, 15)
REVISED: Final = typed_time(2026, 3, 28, 10, 0)
RETRIEVED: Final = typed_time(2026, 7, 2, 11, 30)
AT_MINUS_5: Final = dt.timezone(UTC_MINUS_5)


def test_a_typed_time_is_read_on_the_deployments_clock() -> None:
    typed = entry(1, VisitAction.REVISION, REVISED)
    assert visit_moment(typed, UTC_MINUS_5) == REVISED.replace(tzinfo=AT_MINUS_5)
    assert visit_moment(typed, dt.timedelta(0)) == REVISED.replace(tzinfo=dt.UTC)


def test_a_visit_without_a_typed_time_takes_the_time_the_phone_created_the_entry() -> None:
    untyped = entry(1, VisitAction.REVISION, None, created_at=NOW)
    assert visit_moment(untyped, UTC_MINUS_5) == NOW


def test_the_visits_follow_the_typed_times_and_not_the_order_of_arrival() -> None:
    # The retrieval reached Epicollect first, yet the typed times put it last (rule 1).
    late_phone = NOW + dt.timedelta(days=30)
    entries = [
        entry(1, VisitAction.RETRIEVAL, RETRIEVED, created_at=NOW),
        entry(2, VisitAction.PLACEMENT, PLACED, created_at=late_phone),
        entry(3, VisitAction.REVISION, REVISED, created_at=late_phone),
    ]
    built = build_deployment(entries, UTC_MINUS_5)
    assert [visit.entry.action for visit in built.visits] == [
        VisitAction.PLACEMENT,
        VisitAction.REVISION,
        VisitAction.RETRIEVAL,
    ]
    assert built.start == PLACED.replace(tzinfo=AT_MINUS_5)
    assert built.end == RETRIEVED.replace(tzinfo=AT_MINUS_5)
    assert built.camera_label == "CAM 207"


def test_two_visits_with_one_moment_go_in_the_order_the_phone_created_them() -> None:
    placed = entry(3, VisitAction.PLACEMENT, PLACED)
    first = entry(2, VisitAction.REVISION, REVISED, created_at=NOW)
    second = entry(1, VisitAction.REVISION, REVISED, created_at=NOW + dt.timedelta(seconds=1))
    built = build_deployment([second, first, placed], UTC_MINUS_5)
    assert [visit.entry for visit in built.visits] == [placed, first, second]


@pytest.mark.parametrize(
    ("revision_found_on", "retrieval_counts_from"),
    [(True, REVISED), (False, REVISED), (None, PLACED)],
)
def test_a_revision_counts_as_working_unless_it_left_encendida_empty(
    *, revision_found_on: bool | None, retrieval_counts_from: dt.datetime
) -> None:
    # D-666 counts a revision that found the camera working, and D-648 one that found it off,
    # since the team restarted it there. An empty «Encendida» proves no work.
    entries = [
        entry(1, VisitAction.PLACEMENT, PLACED),
        entry(2, VisitAction.REVISION, REVISED, camera_on=revision_found_on),
        entry(3, VisitAction.RETRIEVAL, RETRIEVED, camera_on=False),
    ]
    built = build_deployment(entries, UTC_MINUS_5)
    assert [visit.last_working for visit in built.visits] == [
        PLACED.replace(tzinfo=AT_MINUS_5),
        PLACED.replace(tzinfo=AT_MINUS_5),
        retrieval_counts_from.replace(tzinfo=AT_MINUS_5),
    ]


def test_the_latest_visit_that_found_the_camera_on_counts_as_working() -> None:
    later = typed_time(2026, 5, 4, 8, 45)
    entries = [
        entry(1, VisitAction.PLACEMENT, PLACED),
        entry(2, VisitAction.REVISION, REVISED),
        entry(3, VisitAction.REVISION, later, camera_on=None),
        entry(4, VisitAction.RETRIEVAL, RETRIEVED, camera_on=False),
    ]
    built = build_deployment(entries, UTC_MINUS_5)
    assert built.visits[-1].last_working == REVISED.replace(tzinfo=AT_MINUS_5)


def test_a_deployment_without_a_retrieval_stays_open() -> None:
    entries = [entry(1, VisitAction.PLACEMENT, PLACED), entry(2, VisitAction.REVISION, REVISED)]
    assert build_deployment(entries, UTC_MINUS_5).end is None


@pytest.mark.parametrize(
    ("entries", "reason"),
    [
        ([], "0 cameras"),
        (
            [
                entry(1, VisitAction.PLACEMENT, PLACED),
                entry(2, VisitAction.REVISION, REVISED, camera_label="CAM 216"),
            ],
            "2 cameras",
        ),
        ([entry(1, VisitAction.SWAP, REVISED)], "swap"),
        ([entry(1, VisitAction.RELOCATION, REVISED)], "relocation"),
        (
            [entry(1, VisitAction.REVISION, PLACED), entry(2, VisitAction.PLACEMENT, REVISED)],
            "placement follows",
        ),
        (
            [entry(1, VisitAction.RETRIEVAL, REVISED), entry(2, VisitAction.REVISION, RETRIEVED)],
            "follows the retrieval",
        ),
        # Rule 3 of D-652: without a placement, a card's photo or a date the coordinator gives
        # starts the deployment.
        ([entry(1, VisitAction.RETRIEVAL, RETRIEVED, camera_on=False)], "no placement"),
        (
            [entry(1, VisitAction.REVISION, REVISED), entry(2, VisitAction.RETRIEVAL, RETRIEVED)],
            "no placement",
        ),
    ],
)
def test_entries_that_hold_no_single_deployment_are_refused(
    entries: list[Entry], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        build_deployment(entries, UTC_MINUS_5)


def _a_deployment() -> Deployment:
    camera = Camera.create("CAM 207", ORGANISATION)
    station = Station.create("ST22", ORGANISATION, location_name=None, position=None)
    return Deployment.create("ST22-CAM207", Interval(NOW, None), UTC_MINUS_5, camera, station)


@pytest.mark.parametrize(
    ("found_wrong", "shown", "error"),
    [
        pytest.param(None, None, None, id="no answer"),
        pytest.param(False, None, dt.timedelta(0), id="a clock found right"),
        pytest.param(True, None, None, id="a wrong clock whose time nobody wrote"),
        pytest.param(
            True,
            NOW - dt.timedelta(hours=5),
            dt.timedelta(hours=-5),
            id="a wrong clock that showed five hours less",
        ),
    ],
)
def test_a_visits_two_answers_on_the_clock_give_its_error_on_arrival(
    *, found_wrong: bool | None, shown: dt.datetime | None, error: dt.timedelta | None
) -> None:
    visit = Visit.create(
        NOW,
        VisitAction.REVISION,
        _a_deployment(),
        clock_found_wrong=found_wrong,
        camera_time_before_correction=shown,
    )

    assert visit.clock_offset_on_arrival == error


def _a_visit_that_found_the_clock_five_hours_behind() -> Visit:
    return Visit.create(
        NOW,
        VisitAction.REVISION,
        _a_deployment(),
        clock_found_wrong=True,
        camera_time_before_correction=NOW - dt.timedelta(hours=5),
    )


def test_a_corrected_visit_time_changes_the_error_on_arrival() -> None:
    visit = _a_visit_that_found_the_clock_five_hours_behind()

    revised = visit.revise(moment=NOW + dt.timedelta(minutes=10))

    assert revised.clock_offset_on_arrival == -dt.timedelta(hours=5, minutes=10)


def test_a_corrected_answer_that_the_clock_was_right_leaves_no_error() -> None:
    visit = _a_visit_that_found_the_clock_five_hours_behind()

    revised = visit.revise(clock_found_wrong=False)

    assert revised.clock_offset_on_arrival == dt.timedelta(0)


def test_a_corrected_camera_time_changes_the_error_on_arrival() -> None:
    visit = _a_visit_that_found_the_clock_five_hours_behind()

    revised = visit.revise(camera_time_before_correction=NOW - dt.timedelta(hours=2))

    assert revised.clock_offset_on_arrival == -dt.timedelta(hours=2)


def test_a_registered_entry_keeps_epicollects_identifier_as_its_own() -> None:
    typed = entry(1, VisitAction.REVISION, REVISED)
    visit = Visit.create(NOW, VisitAction.REVISION, _a_deployment())
    registered = EpicollectEntry.create(
        typed.identifier, NOW, NOW, NOW, "Upper lookout", visit, COORDINATOR
    )
    assert registered.id == typed.id == typed.identifier
    assert registered.visit == visit.id
    assert not registered.no_longer_in_epicollect


@given(
    days=st.lists(st.integers(min_value=1, max_value=120), min_size=1, max_size=6, unique=True),
    order=st.randoms(use_true_random=False),
    retrieved=st.booleans(),
)
def test_any_order_of_the_chosen_entries_builds_the_same_deployment(
    *, days: list[int], order: random.Random, retrieved: bool
) -> None:
    moments = sorted(PLACED + dt.timedelta(days=day) for day in days)
    actions = [VisitAction.REVISION] * len(moments)
    # A lone visit is the placement, since a deployment starts at its placement (rule 3).
    ends = retrieved and len(moments) > 1
    if ends:
        actions[-1] = VisitAction.RETRIEVAL
    actions[0] = VisitAction.PLACEMENT
    entries = [entry(n, a, m) for n, (a, m) in enumerate(zip(actions, moments, strict=True))]
    shuffled = list(entries)
    order.shuffle(shuffled)
    built = build_deployment(shuffled, UTC_MINUS_5)
    assert built == build_deployment(entries, UTC_MINUS_5)
    assert [visit.entry for visit in built.visits] == entries
    assert built.end == (built.visits[-1].moment if ends else None)


@given(
    visits=st.lists(
        st.tuples(st.integers(min_value=1, max_value=120), st.sampled_from([True, False, None])),
        min_size=1,
        max_size=6,
        unique_by=lambda visit: visit[0],
    ),
    retrieved=st.booleans(),
)
def test_the_periods_of_the_visits_that_found_the_camera_off_never_overlap(
    *, visits: list[tuple[int, bool | None]], retrieved: bool
) -> None:
    # I-09: a period without work overlaps no other period of its deployment.
    later = sorted(visits)
    actions = [VisitAction.PLACEMENT, *[VisitAction.REVISION] * len(later)]
    if retrieved:
        actions[-1] = VisitAction.RETRIEVAL
    moments = [PLACED, *(PLACED + dt.timedelta(days=day) for day, _ in later)]
    answers = [True, *(camera_on for _, camera_on in later)]
    entries = [
        entry(n, action, moment, camera_on=camera_on)
        for n, (action, moment, camera_on) in enumerate(zip(actions, moments, answers, strict=True))
    ]
    built = build_deployment(entries, UTC_MINUS_5)
    found_off = [visit for visit in built.visits[1:] if visit.entry.camera_on is False]
    assert all(visit.last_working <= visit.moment for visit in found_off)
    periods = [Interval(visit.last_working, visit.moment) for visit in found_off]
    assert not any(overlaps(a, b) for a, b in itertools.combinations(periods, 2))
