"""Tests of the bridge between the Python core and the Rust loops, through the built wheel.

The loops take bytes and arrays and return arrays (ADR-0010, D-1046). These tests call the
module that maturin built, so they check what cargo test cannot: PyO3's conversions, the
refusals of wrong input and the Python error of a loop without a body.
"""

from typing import Any

import pacha_loops
import pytest
from hypothesis import given
from hypothesis import strategies as st

PUBLIC_KEY_LENGTH = 32


def test_the_module_offers_exactly_the_three_loops() -> None:
    assert sorted(pacha_loops.__all__) == ["add_vote_points", "check_record_file", "digest_media"]


@given(content=st.binary(max_size=512), public_key=st.binary(min_size=32, max_size=32))
def test_the_record_file_check_has_no_body_yet(content: bytes, public_key: bytes) -> None:
    with pytest.raises(NotImplementedError, match="the record-file check"):
        pacha_loops.check_record_file(content, public_key)


@pytest.mark.parametrize("length", [0, PUBLIC_KEY_LENGTH - 1, PUBLIC_KEY_LENGTH + 1])
def test_a_public_key_of_0_31_or_33_bytes_is_refused(length: int) -> None:
    with pytest.raises(ValueError, match=f"holds 32 bytes, not {length}"):
        pacha_loops.check_record_file(b"{}\n", bytes(length))


def test_a_record_file_given_as_text_is_refused() -> None:
    # The stub forbids a str, so the text travels as Any to reach PyO3's own check.
    text: Any = "{}\n"

    with pytest.raises(TypeError):
        pacha_loops.check_record_file(text, bytes(PUBLIC_KEY_LENGTH))


@given(
    options=st.lists(st.integers(min_value=0, max_value=7), max_size=32),
    points=st.lists(st.integers(min_value=-(2**63), max_value=2**63 - 1), max_size=32),
    option_count=st.integers(min_value=0, max_value=8),
)
def test_the_vote_has_no_body_yet(options: list[int], points: list[int], option_count: int) -> None:
    with pytest.raises(NotImplementedError, match="the consensus vote"):
        pacha_loops.add_vote_points(options, points, option_count)


def test_a_negative_option_position_is_refused() -> None:
    with pytest.raises(OverflowError):
        pacha_loops.add_vote_points([-1], [1_386_294], 2)


def test_points_beyond_64_bits_are_refused() -> None:
    with pytest.raises(OverflowError):
        pacha_loops.add_vote_points([0], [2**63], 2)


@given(content=st.binary(max_size=512))
def test_the_media_digests_have_no_body_yet(content: bytes) -> None:
    with pytest.raises(NotImplementedError, match="the media digests"):
        pacha_loops.digest_media(content)


def test_each_loop_carries_its_docstring() -> None:
    loops = [pacha_loops.check_record_file, pacha_loops.add_vote_points, pacha_loops.digest_media]

    docstrings = [loop.__doc__ or "" for loop in loops]

    assert all("Args:" in docstring and "Raises:" in docstring for docstring in docstrings)
