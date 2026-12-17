"""Unit and property tests of the text that a cell of a Camtrap DP table holds (QA-7)."""

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.cell_text import flag_text, instant_text, number_text, whole_text


def test_a_moment_is_written_at_the_offset_of_its_deployment() -> None:
    moment = dt.datetime(2025, 3, 1, 13, 0, tzinfo=dt.UTC)

    assert instant_text(moment, dt.timedelta(hours=-5)) == "2025-03-01T08:00:00-05:00"
    assert instant_text(moment, dt.timedelta(hours=5, minutes=30)) == "2025-03-01T18:30:00+05:30"


def test_a_moment_drops_its_fraction_without_rounding_up() -> None:
    moment = dt.datetime(2025, 3, 1, 13, 0, 59, 999_999, tzinfo=dt.UTC)

    assert instant_text(moment, dt.timedelta(0)) == "2025-03-01T13:00:59+00:00"


def test_a_small_number_is_written_without_an_exponent() -> None:
    assert number_text(0.00001) == "0.00001"
    assert number_text(-0.4512) == "-0.4512"
    assert number_text(15.0) == "15.0"


@given(st.floats(allow_nan=False, allow_infinity=False, width=64))
def test_a_number_reads_back_as_itself_and_never_shows_an_exponent(value: float) -> None:
    text = number_text(value)

    assert float(text) == value
    assert "e" not in text.lower()


@pytest.mark.parametrize(
    ("value", "text"),
    [(12.4, "12"), (12.6, "13"), (2.5, "2"), (3.5, "4"), (-90.0, "-90"), (-0.4, "0")],
)
def test_a_whole_number_rounds_half_to_the_even_neighbour(value: float, text: str) -> None:
    assert whole_text(value) == text


def test_a_flag_is_written_as_camtrap_dp_spells_it() -> None:
    assert (flag_text(value=True), flag_text(value=False)) == ("true", "false")
