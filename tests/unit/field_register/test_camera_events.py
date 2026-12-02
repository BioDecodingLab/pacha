"""Unit and property tests of the rules that move a camera between its five states (D-612)."""

import datetime as dt
import random
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.rules import (
    STATE_AFTER,
    DatedEvent,
    allowed_dates,
    end_of_day,
    events_that_stand,
    in_history_order,
    last_event,
    local_date,
    nights_in,
    possible_events,
    state_after,
)
from pacha.shared_kernel.enumerations import CameraEventKind, CameraState
from pacha.shared_kernel.identifiers import CameraEventId, RecordId
from pacha.shared_kernel.values import Interval

UTC_MINUS_5 = dt.timedelta(hours=-5)


def _event(
    kind: CameraEventKind,
    day: dt.date,
    *,
    made: int = 1,
    corrected: DatedEvent | None = None,
    number: int | None = None,
) -> DatedEvent:
    """Give an event whose record was made at the given millisecond, so tests fix the order.

    A test that orders by the making time alone gives the event's identifier as a number.
    """
    return DatedEvent(
        id=CameraEventId(uuid.uuid4() if number is None else uuid.UUID(int=number)),
        kind=kind,
        date=day,
        record=RecordId(uuid.UUID(int=made << 80 | 0x7000 << 64)),
        corrected=None if corrected is None else corrected.id,
    )


@pytest.mark.parametrize(
    ("state", "allowed"),
    [
        (
            CameraState.REGISTERED,
            {CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, CameraEventKind.WITHDRAWN_FROM_USE},
        ),
        (
            CameraState.DEPLOYED,
            {
                CameraEventKind.RETRIEVED_AND_WORKING,
                CameraEventKind.RETRIEVED_AND_FAILED,
                CameraEventKind.NOT_FOUND_AT_A_VISIT,
                CameraEventKind.LOST,
                CameraEventKind.STOLEN,
            },
        ),
        (CameraState.FAULTY, {CameraEventKind.REPAIRED, CameraEventKind.WRITTEN_OFF}),
        (
            CameraState.LOST,
            {
                CameraEventKind.RECOVERED,
                CameraEventKind.RECOVERED_DAMAGED,
                CameraEventKind.WRITTEN_OFF,
            },
        ),
        (CameraState.RETIRED, set()),
    ],
)
def test_each_state_allows_the_events_of_the_camera_transitions(
    state: CameraState, allowed: set[CameraEventKind]
) -> None:
    assert possible_events(state) == allowed


@given(st.sampled_from(CameraState))
def test_no_allowed_event_makes_a_camera_deployed(state: CameraState) -> None:
    # Saving a deployment makes a camera Deployed, never an event (UC-12 Update, step 1).
    assert all(STATE_AFTER[kind] is not CameraState.DEPLOYED for kind in possible_events(state))


def test_a_correction_gives_back_the_state_of_the_event_before_the_one_it_undoes() -> None:
    failed = _event(CameraEventKind.RETRIEVED_AND_FAILED, dt.date(2026, 6, 2), made=2)
    repaired = _event(CameraEventKind.REPAIRED, dt.date(2026, 10, 19), made=3)
    undo = _event(CameraEventKind.CORRECTION, dt.date(2026, 10, 19), made=4, corrected=repaired)

    assert last_event([failed, repaired, undo]) == failed
    assert state_after([failed, repaired, undo]) is CameraState.FAULTY


def test_the_registration_comes_first_whatever_its_date() -> None:
    lost = _event(CameraEventKind.STOLEN, dt.date(2025, 8, 27), made=5)
    registered = _event(CameraEventKind.REGISTERED, dt.date(2026, 10, 19), made=6)

    assert last_event([registered, lost]) == lost


def test_two_events_of_one_day_keep_the_order_in_which_their_records_were_made() -> None:
    # The identifiers run against the making times, so only the making time names the last.
    day = dt.date(2026, 10, 19)
    lost = _event(CameraEventKind.LOST, day, made=7, number=2)
    recovered = _event(CameraEventKind.RECOVERED, day, made=8, number=1)

    assert state_after([recovered, lost]) is CameraState.REGISTERED


def test_a_camera_without_a_standing_event_has_no_state_from_its_events() -> None:
    assert last_event([]) is None
    assert state_after([]) is None


_KINDS = st.sampled_from(
    [kind for kind in CameraEventKind if kind is not CameraEventKind.CORRECTION]
)
_DAYS = st.dates(min_value=dt.date(2024, 1, 1), max_value=dt.date(2027, 12, 31))


@st.composite
def _histories(draw: st.DrawFn) -> list[DatedEvent]:
    """Draw a camera's events, some of them undone by a correction made after them."""
    events = [
        _event(draw(_KINDS), draw(_DAYS), made=made)
        for made in range(1, draw(st.integers(1, 8)) + 1)
    ]
    undone = draw(st.lists(st.sampled_from(events), unique=True, max_size=len(events)))
    first = len(events) + 1
    corrections = [
        _event(CameraEventKind.CORRECTION, item.date, made=first + n, corrected=item)
        for n, item in enumerate(undone)
    ]
    return events + corrections


@given(_histories(), st.randoms())
def test_every_order_of_arrival_names_the_same_last_event(
    history: list[DatedEvent], shuffler: random.Random
) -> None:
    shuffled = list(history)
    shuffler.shuffle(shuffled)

    assert last_event(shuffled) == last_event(history)


@given(_histories())
def test_the_last_event_is_never_a_correction_nor_an_undone_event(
    history: list[DatedEvent],
) -> None:
    undone = {event.corrected for event in history}
    last = last_event(history)

    assert last is None or (last.kind is not CameraEventKind.CORRECTION and last.id not in undone)


def test_an_event_recorded_again_on_an_earlier_day_stands_and_the_undone_one_does_not() -> None:
    # The repair of 5 June sorts before the undone repair of 10 June, so the order of the
    # history alone cannot tell which repair stands; the correction's link does (UC-12 E4).
    failed = _event(CameraEventKind.RETRIEVED_AND_FAILED, dt.date(2026, 6, 2), made=2)
    late = _event(CameraEventKind.REPAIRED, dt.date(2026, 6, 10), made=3)
    undo = _event(CameraEventKind.CORRECTION, dt.date(2026, 6, 16), made=4, corrected=late)
    again = _event(CameraEventKind.REPAIRED, dt.date(2026, 6, 5), made=5)

    standing = events_that_stand([failed, late, undo, again])

    assert standing == {failed.id, again.id}
    assert last_event([failed, late, undo, again]) == again


@given(_histories())
def test_the_last_event_is_the_last_one_that_stands_in_the_history(
    history: list[DatedEvent],
) -> None:
    # The window takes the last event whose «stands» is true from get_camera's order, so that
    # event must be the one that decides the camera's state (QFR2-10).
    standing = events_that_stand(history)
    shown = [event for event in in_history_order(history) if event.id in standing]

    assert last_event(history) == (shown[-1] if shown else None)


@pytest.mark.parametrize(
    ("last", "start", "earliest"),
    [
        (dt.date(2026, 3, 10), dt.date(2026, 4, 28), dt.date(2026, 4, 28)),
        (dt.date(2026, 6, 2), None, dt.date(2026, 6, 2)),
        (dt.date(2026, 4, 28), dt.date(2026, 4, 28), dt.date(2026, 4, 28)),
        (None, None, dt.date(2026, 10, 19)),
    ],
)
def test_the_dates_allowed_start_at_the_later_of_the_last_event_and_the_deployment(
    last: dt.date | None, start: dt.date | None, earliest: dt.date
) -> None:
    dates = allowed_dates(last, start, dt.date(2026, 10, 19))

    assert (dates.start, dates.end) == (earliest, dt.date(2026, 10, 19))


@given(_DAYS, st.integers(-12, 14).map(lambda hours: dt.timedelta(hours=hours)))
def test_a_loss_ends_the_deployment_inside_its_last_day_and_before_that_night(
    day: dt.date, offset: dt.timedelta
) -> None:
    end = end_of_day(day, offset)

    assert local_date(end, offset) == day
    assert local_date(end + dt.timedelta(milliseconds=1), offset) == day + dt.timedelta(days=1)


def test_a_camera_stolen_after_its_last_revision_counts_no_night_after_it() -> None:
    # Verified working on 27 August, the deployment that started on 4 February counts the
    # nights up to the one of 26 August; the 53 nights to 19 October count in no effort.
    start = dt.datetime(2026, 2, 4, 15, 0, tzinfo=dt.UTC)
    today = dt.datetime(2026, 10, 19, 15, 0, tzinfo=dt.UTC)

    end = end_of_day(dt.date(2026, 8, 27), UTC_MINUS_5)

    assert nights_in(Interval(start, end), UTC_MINUS_5) == 204
    assert nights_in(Interval(end, today), UTC_MINUS_5) == 53
