"""Unit and property tests of the rules of a role grant (D-278, D-370, D-1114, CE-7).

A grant holds from the second of its first instant to its last instant, and no longer from the
instant of its removal. The boundary tests step one microsecond, the smallest step of an instant.
"""

import datetime as dt
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import RoleGrantState
from pacha.shared_kernel.role_grants import (
    RoleGrantAt,
    role_grant_at,
    role_has_begun,
    role_was_given,
)
from pacha.shared_kernel.values import Interval

ONE_MICROSECOND: Final = dt.timedelta(microseconds=1)
FIRST: Final = dt.datetime(2026, 10, 16, 14, 0, tzinfo=dt.UTC)
LAST: Final = dt.datetime(2027, 4, 19, 23, 59, 59, 999999, tzinfo=dt.UTC)
REMOVAL: Final = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.UTC)
SPECIALIST: Final = Interval(FIRST, LAST)
OPEN: Final = Interval[dt.datetime](FIRST, None)

IN_FORCE: Final = RoleGrantAt(RoleGrantState.GRANTED, in_force=True)


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        pytest.param(FIRST + dt.timedelta(milliseconds=900), True, id="within the stamp's second"),
        pytest.param(FIRST + dt.timedelta(seconds=1), False, id="at the next second"),
    ],
)
def test_a_role_has_begun_at_a_stamp_of_the_second_that_holds_its_first_instant(
    start: dt.datetime, *, expected: bool
) -> None:
    # A notary's stamp carries whole seconds, and a computer writes the first instant with its
    # fraction (D-1114).
    stamp = FIRST

    assert role_has_begun(start, stamp) is expected


def test_a_grant_holds_at_its_first_instant() -> None:
    assert role_grant_at(SPECIALIST, None, FIRST) == IN_FORCE


def test_a_grant_does_not_hold_yet_one_microsecond_before_its_first_instant() -> None:
    reading = role_grant_at(SPECIALIST, None, FIRST - ONE_MICROSECOND)

    assert reading == RoleGrantAt(RoleGrantState.GRANTED, in_force=False)


def test_a_specialist_s_grant_holds_at_its_last_instant() -> None:
    assert role_grant_at(SPECIALIST, None, LAST) == IN_FORCE


def test_a_specialist_s_grant_expires_one_microsecond_after_its_last_instant() -> None:
    reading = role_grant_at(SPECIALIST, None, LAST + ONE_MICROSECOND)

    assert reading == RoleGrantAt(RoleGrantState.EXPIRED, in_force=False)


def test_a_grant_without_an_end_date_still_holds_a_century_later() -> None:
    assert role_grant_at(OPEN, None, FIRST + dt.timedelta(days=36_525)) == IN_FORCE


def test_a_grant_holds_one_microsecond_before_its_removal() -> None:
    assert role_grant_at(OPEN, REMOVAL, REMOVAL - ONE_MICROSECOND) == IN_FORCE


def test_a_grant_is_withdrawn_at_the_instant_of_its_removal() -> None:
    reading = role_grant_at(OPEN, REMOVAL, REMOVAL)

    assert reading == RoleGrantAt(RoleGrantState.WITHDRAWN, in_force=False)


def test_a_removal_after_the_end_date_makes_the_grant_withdrawn_from_the_removal_on() -> None:
    # The model derives Withdrawn before Expired, so a late removal still decides the state.
    removal = LAST + dt.timedelta(days=3)

    between = role_grant_at(SPECIALIST, removal, LAST + dt.timedelta(days=1))
    after = role_grant_at(SPECIALIST, removal, removal)

    assert between == RoleGrantAt(RoleGrantState.EXPIRED, in_force=False)
    assert after == RoleGrantAt(RoleGrantState.WITHDRAWN, in_force=False)


INSTANTS: Final = st.datetimes(
    min_value=dt.datetime(2020, 1, 1),  # noqa: DTZ001  # Hypothesis wants naive bounds.
    max_value=dt.datetime(2040, 1, 1),  # noqa: DTZ001  # Hypothesis wants naive bounds.
    timezones=st.just(dt.UTC),
)
OFFSETS: Final = st.timedeltas(-dt.timedelta(days=900), dt.timedelta(days=900))
STEPS: Final = st.sampled_from([-ONE_MICROSECOND, dt.timedelta(0), ONE_MICROSECOND])

type Reading = tuple[Interval[dt.datetime], dt.datetime | None, dt.datetime]
"""A grant's validity and removal, and the instant at which a test reads the grant."""


@st.composite
def _readings(draw: st.DrawFn) -> Reading:
    # Offsets from the start, zero and negative ones included, reach every order of the four
    # instants. A reading one microsecond from the second of a start, or from an end or a
    # removal, tests each boundary of the rule.
    start = draw(INSTANTS)
    end = draw(st.none() | OFFSETS.map(lambda offset: start + offset))
    removed_at = draw(st.none() | OFFSETS.map(lambda offset: start + offset))
    began = start.replace(microsecond=0)
    facts = [began, *(instant for instant in (end, removed_at) if instant is not None)]
    near_a_fact = st.tuples(st.sampled_from(facts), STEPS).map(lambda pair: pair[0] + pair[1])
    at = draw(near_a_fact | OFFSETS.map(lambda offset: start + offset))
    return Interval(start, end), removed_at, at


@given(reading=_readings())
def test_a_grant_is_in_force_exactly_when_it_is_granted_and_has_started(reading: Reading) -> None:
    validity, removed_at, at = reading

    grant = role_grant_at(validity, removed_at, at)

    begun = role_has_begun(validity.start, at)
    assert grant.in_force == (grant.state is RoleGrantState.GRANTED and begun)


@given(reading=_readings())
def test_a_grant_is_in_force_from_the_second_it_begins_to_its_last_instant_until_its_removal(
    reading: Reading,
) -> None:
    validity, removed_at, at = reading
    within = validity.start.replace(microsecond=0) <= at and (
        validity.end is None or at <= validity.end
    )
    not_removed = removed_at is None or at < removed_at

    grant = role_grant_at(validity, removed_at, at)

    assert grant.in_force == (within and not_removed)


@given(reading=_readings())
def test_a_grant_s_state_follows_its_removal_first_and_its_end_date_second(
    reading: Reading,
) -> None:
    validity, removed_at, at = reading
    withdrawn = removed_at is not None and removed_at <= at
    expired = not withdrawn and validity.end is not None and validity.end < at

    state = role_grant_at(validity, removed_at, at).state

    assert (state is RoleGrantState.WITHDRAWN, state is RoleGrantState.EXPIRED) == (
        withdrawn,
        expired,
    )


@pytest.mark.parametrize(
    ("removed", "by", "expected"),
    [
        pytest.param(None, FIRST - ONE_MICROSECOND, False, id="before its first instant"),
        pytest.param(None, FIRST, True, id="at its first instant"),
        pytest.param(REMOVAL, LAST, True, id="after its removal"),
        pytest.param(FIRST, LAST, True, id="removed at its first instant"),
        pytest.param(FIRST - ONE_MICROSECOND, LAST, False, id="removed before its first instant"),
    ],
)
def test_a_grant_gave_its_role_once_it_began_before_any_removal(
    removed: dt.datetime | None, by: dt.datetime, *, expected: bool
) -> None:
    assert role_was_given(FIRST, removed, by) is expected


def test_a_grant_gave_its_role_when_the_stamps_read_only_the_second_of_its_first_instant() -> None:
    start = FIRST + dt.timedelta(milliseconds=900)

    # The act and the removal both arrive within the second in which the role begins (D-1114).
    assert role_was_given(start, removed=FIRST, by=FIRST)
