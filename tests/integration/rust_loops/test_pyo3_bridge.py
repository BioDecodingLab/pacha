"""Tests of the bridge between the Python core and the Rust loops, through the built wheel.

The loops take bytes and arrays and return arrays (ADR-0010, D-1046). These tests call the
module that maturin built, so they check what cargo test cannot: PyO3's conversions, the vote's
results against Python's own integers and the refusals of wrong input. The record-file check has
its own tests in test_record_file_check.py.
"""

from typing import Any

import pacha_loops
import pytest
from hypothesis import given
from hypothesis import strategies as st

PUBLIC_KEY_LENGTH = 32
FINGERPRINT_LENGTH = 32


def test_the_module_offers_exactly_the_three_loops() -> None:
    assert sorted(pacha_loops.__all__) == ["add_vote_points", "check_record_file", "digest_media"]


@pytest.mark.parametrize("length", [0, PUBLIC_KEY_LENGTH - 1, PUBLIC_KEY_LENGTH + 1])
def test_a_public_key_of_0_31_or_33_bytes_is_refused(length: int) -> None:
    with pytest.raises(ValueError, match=f"holds 32 bytes, not {length}"):
        pacha_loops.check_record_file(b"{}\n", bytes(length), b"")


@pytest.mark.parametrize("length", [1, FINGERPRINT_LENGTH - 1, FINGERPRINT_LENGTH + 1])
def test_a_previous_fingerprint_of_1_31_or_33_bytes_is_refused(length: int) -> None:
    with pytest.raises(ValueError, match=f"holds 32 bytes, not {length}"):
        pacha_loops.check_record_file(b"{}\n", bytes(PUBLIC_KEY_LENGTH), bytes(length))


def test_a_previous_fingerprint_of_0_or_32_bytes_is_read() -> None:
    for previous in (b"", bytes(FINGERPRINT_LENGTH)):
        entries = pacha_loops.check_record_file(b"{}\n", bytes(PUBLIC_KEY_LENGTH), previous)

        assert entries == [b"\x01"]


@pytest.mark.parametrize("argument", [0, 1, 2])
def test_a_record_file_key_or_predecessor_given_as_text_is_refused(argument: int) -> None:
    # The stub forbids a str, so the text travels as Any to reach PyO3's own check.
    arguments: list[Any] = [b"{}\n", bytes(PUBLIC_KEY_LENGTH), b""]
    arguments[argument] = "text"

    with pytest.raises(TypeError):
        pacha_loops.check_record_file(*arguments)


@st.composite
def _answers(draw: st.DrawFn) -> tuple[list[int], list[int], int]:
    """Draw a field of one to eight options and up to 32 answers with any 64-bit points."""
    option_count = draw(st.integers(min_value=1, max_value=8))
    options = draw(st.lists(st.integers(min_value=0, max_value=option_count - 1), max_size=32))
    points = draw(
        st.lists(
            st.integers(min_value=-(2**63), max_value=2**63 - 1),
            min_size=len(options),
            max_size=len(options),
        ),
    )
    return options, points, option_count


@given(field=_answers())
def test_each_total_and_count_equals_the_sum_in_python_integers(
    field: tuple[list[int], list[int], int],
) -> None:
    # Python's integers never overflow, so they check that the vote's sums stay exact beyond 64
    # bits, as every computer must reach the same total (ADR-0008, D-1044).
    options, points, option_count = field
    points_by_option = [
        [
            answer_points
            for option, answer_points in zip(options, points, strict=True)
            if option == position
        ]
        for position in range(option_count)
    ]
    exact_totals = [sum(option_points) for option_points in points_by_option]
    answer_counts = [len(option_points) for option_points in points_by_option]

    result = pacha_loops.add_vote_points(options, points, option_count)

    assert result == exact_totals + answer_counts


def test_the_result_lists_the_totals_then_the_counts() -> None:
    result = pacha_loops.add_vote_points([0, 1, 0], [1_386_294, 3_476_099, 1_386_294], 2)

    assert result == [2_772_588, 3_476_099, 2, 1]


def test_lists_of_different_lengths_are_refused() -> None:
    with pytest.raises(ValueError, match="1 option positions and 2 points values"):
        pacha_loops.add_vote_points([0], [1_386_294, 3_476_099], 2)


def test_a_position_equal_to_the_option_count_is_refused() -> None:
    with pytest.raises(ValueError, match="answer 1 chose option 2, but the field has 2 options"):
        pacha_loops.add_vote_points([1, 2], [1_386_294, 3_476_099], 2)


def test_an_option_count_beyond_the_memory_is_refused() -> None:
    with pytest.raises(ValueError, match="the memory cannot hold the totals"):
        pacha_loops.add_vote_points([], [], 2**64 - 1)


def test_a_negative_option_position_is_refused() -> None:
    with pytest.raises(OverflowError):
        pacha_loops.add_vote_points([-1], [1_386_294], 2)


def test_points_beyond_64_bits_are_refused() -> None:
    with pytest.raises(OverflowError):
        pacha_loops.add_vote_points([0], [2**63], 2)


def test_each_loop_carries_its_docstring() -> None:
    loops = [pacha_loops.check_record_file, pacha_loops.add_vote_points, pacha_loops.digest_media]

    docstrings = [loop.__doc__ or "" for loop in loops]

    assert all("Args:" in docstring and "Raises:" in docstring for docstring in docstrings)
