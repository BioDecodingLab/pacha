"""Tests that from_column reads back every value that to_column writes, in its own type.

The views copy another module's rows into frozen copies of its classes (D-1038), and the Field
register reads its own rows back into its objects with the same reader. A value that reads back in
another type or another instant would hand a module the wrong fact. Hypothesis writes each kind of
value that a column keeps and reads it back through its attribute's type.
"""

import datetime as dt
import enum
from typing import Final, NewType
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.files import from_column, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.values import Fingerprint, Interval

PlaceId = NewType("PlaceId", UUID)


class _Season(enum.StrEnum):
    DRY = "dry"
    WET = "wet"


class _Restore(FrozenModel):
    """An invented model shaped like the Field register's restores: an instant, a text, a link."""

    deleted_at: dt.datetime
    name: str
    record: PlaceId | None


# Instants at any fixed offset from UTC, which to_column writes in UTC. A named zone would add
# clock times that its change to summer time skips, which name no instant at all.
_OFFSETS: Final = st.builds(
    lambda minutes: dt.timezone(dt.timedelta(minutes=minutes)),
    st.integers(min_value=-(24 * 60 - 1), max_value=24 * 60 - 1),
)
_INSTANTS: Final = st.datetimes(
    min_value=dt.datetime(1970, 1, 2),  # noqa: DTZ001  # Hypothesis takes bounds without a zone.
    max_value=dt.datetime(2200, 1, 1),  # noqa: DTZ001  # Hypothesis takes bounds without a zone.
    timezones=_OFFSETS,
)
_DURATIONS: Final = st.timedeltas(
    min_value=dt.timedelta(days=-3650), max_value=dt.timedelta(days=3650)
)
_POSITIONS: Final = st.builds(
    Position,
    latitude=st.floats(min_value=-90, max_value=90),
    longitude=st.floats(min_value=-180, max_value=180),
)
_RESTORES: Final = st.builds(
    _Restore,
    deleted_at=_INSTANTS,
    name=st.text(),
    record=st.one_of(st.none(), st.uuids().map(PlaceId)),
)


@given(value=_INSTANTS)
def test_an_instant_reads_back_as_the_same_instant_in_utc(value: dt.datetime) -> None:
    read = from_column(dt.datetime, to_column(value))

    assert read == value
    assert isinstance(read, dt.datetime)
    assert read.utcoffset() == dt.timedelta(0)


@given(value=_DURATIONS)
def test_a_duration_reads_back_to_the_microsecond(value: dt.timedelta) -> None:
    assert from_column(dt.timedelta, to_column(value)) == value


@given(value=st.one_of(st.booleans(), st.integers(), st.text(), st.uuids()))
def test_a_plain_value_reads_back_in_its_own_type(value: object) -> None:
    hint = type(value)

    read = from_column(hint, to_column(value))

    assert (read, type(read)) == (value, hint)


@given(value=st.floats(allow_nan=False))
def test_a_real_reads_back_as_the_same_number(value: float) -> None:
    assert from_column(float, to_column(value)) == value


@given(value=st.dates())
def test_a_date_reads_back_as_the_same_day(value: dt.date) -> None:
    assert from_column(dt.date, to_column(value)) == value


@given(value=st.sampled_from(_Season))
def test_an_enumeration_reads_back_as_its_member(value: _Season) -> None:
    assert from_column(_Season, to_column(value)) is value


@given(value=st.uuids())
def test_an_identifier_reads_back_through_its_own_type(value: UUID) -> None:
    assert from_column(PlaceId | None, to_column(PlaceId(value))) == value


@given(value=st.text())
def test_an_identifier_over_text_reads_back_through_its_own_type(value: str) -> None:
    assert from_column(Fingerprint | None, to_column(Fingerprint(value))) == value


@given(value=st.one_of(_POSITIONS, _RESTORES))
def test_a_model_reads_back_as_an_equal_model_of_its_class(value: BaseModel) -> None:
    hint = type(value)

    read = from_column(hint | None, to_column(value))

    assert (read, type(read)) == (value, hint)


def test_a_text_that_does_not_fit_its_model_is_refused() -> None:
    with pytest.raises(ValidationError):
        from_column(Position, '{"latitude":"north","longitude":-78.0}')


@pytest.mark.parametrize(
    "text",
    [
        pytest.param('{"latitude":"1.5","longitude":-78.0}', id="a number written as text"),
        pytest.param('{"latitude":true,"longitude":-78.0}', id="a truth value for a number"),
    ],
)
def test_a_value_that_only_lax_validation_converts_is_refused(text: str) -> None:
    # Lax validation would read these texts as latitudes of 1.5 and 1.0. No column that to_column
    # writes holds either text, so the strict validation that D-1047 asks at every boundary
    # refuses each one as a corrupted column.
    with pytest.raises(ValidationError):
        from_column(Position, text)


@given(start=_INSTANTS, end=st.one_of(st.none(), _INSTANTS))
def test_an_interval_of_instants_reads_back_with_an_open_or_closed_end(
    start: dt.datetime, end: dt.datetime | None
) -> None:
    interval = Interval(start, end)

    assert from_column(Interval[dt.datetime], to_column(interval)) == interval


@given(start=st.dates(), end=st.one_of(st.none(), st.dates()))
def test_an_interval_of_days_reads_back_with_its_days(start: dt.date, end: dt.date | None) -> None:
    interval = Interval(start, end)

    assert from_column(Interval[dt.date] | None, to_column(interval)) == interval


def test_an_empty_column_reads_as_none_whatever_its_type() -> None:
    assert [from_column(hint, None) for hint in (int, dt.datetime | None, Interval[dt.date])] == [
        None,
        None,
        None,
    ]


@pytest.mark.parametrize(
    ("hint", "value"),
    [(int | str, 3), (bytes, b"\x00"), (frozenset[UUID], "[]")],
    ids=["two types beside None", "bytes", "a set"],
)
def test_a_type_without_a_column_form_here_is_refused(hint: object, value: object) -> None:
    with pytest.raises(TypeError):
        from_column(hint, to_column(value))
