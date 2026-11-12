"""Tests of the launch key, the secret that every request to the local API carries."""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from pacha.local_api.launch_key import MINIMUM_LENGTH, LaunchKey, LaunchKeyTooShortError

# The window makes the key from random bytes, so any text of ASCII letters and digits, from
# the minimum length to twice it, stands for a real key in these tests.
keys = st.text(
    alphabet=st.characters(codec="ascii", categories=["L", "N"]),
    min_size=MINIMUM_LENGTH,
    max_size=MINIMUM_LENGTH * 2,
)


def test_a_key_of_the_minimum_length_is_accepted() -> None:
    key = LaunchKey("k" * MINIMUM_LENGTH)

    assert key.matches("k" * MINIMUM_LENGTH)


def test_a_key_one_character_short_is_refused() -> None:
    with pytest.raises(LaunchKeyTooShortError):
        LaunchKey("k" * (MINIMUM_LENGTH - 1))


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(LaunchKeyTooShortError):
        LaunchKey("")


@given(value=keys)
def test_a_key_matches_its_own_value(value: str) -> None:
    assert LaunchKey(value).matches(value)


@given(value=keys, presented=st.text())
def test_a_key_matches_no_other_text(value: str, presented: str) -> None:
    assume(presented != value)

    assert not LaunchKey(value).matches(presented)


@given(value=keys)
def test_the_printed_form_never_shows_the_value(value: str) -> None:
    key = LaunchKey(value)

    assert value not in repr(key)
    assert value not in str(key)
