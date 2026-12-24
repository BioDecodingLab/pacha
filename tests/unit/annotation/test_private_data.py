"""The check that keeps coordinates, phone numbers and e-mail addresses out of a message (UC-45 E6).

The examples fix each class of text and each boundary of the rule, and the properties state what
holds for every address, every pair of coordinates and every text of plain words (D-1011).
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.private_data import PrivateData, private_data_in

_LETTERS = st.characters(categories=["Ll", "Lu"], max_codepoint=0x024F)
_WORDS = st.lists(st.text(_LETTERS, min_size=1, max_size=9), min_size=1, max_size=8)


@pytest.mark.parametrize(
    "text",
    [
        "write to ana@example.org about it",
        "a.b+c@mail.example.org",
        "I saw it at -0.1807, -78.4678",
        "at 0.1807 -78.4678 near the river",
        "the spot is 0.18070;-78.46780",
        "0°10'50\"S 78°28'W",
        "0°10\u203250\u2033S 78°28\u2032W",  # The prime signs of degrees, minutes and seconds.
        "17M 780000 9980000",  # A UTM position, which the groups of digits give away.
        "call 0991234567",
        "call 099 123 4567",
        "call 099-123-4567",
        "his number is +593 99 123 4567",
        "the office, (02) 234-5678",
        "the office, 234 5678",
    ],
    ids=lambda text: text[:24],
)
def test_a_text_with_private_data_is_refused(text: str) -> None:
    assert private_data_in(text) is not None


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("write to ana@example.org", PrivateData.EMAIL_ADDRESS),
        # The digits of this pair also look like a phone number, and the refusal names the pair.
        ("at -0.12345 -78.4678", PrivateData.COORDINATES),
        ("17M 780000 9980000", PrivateData.PHONE_NUMBER),
    ],
)
def test_the_check_names_the_kind_that_it_found(text: str, kind: PrivateData) -> None:
    assert private_data_in(text) is kind


@pytest.mark.parametrize(
    "text",
    [
        "I saw it at station RIO16 at 0:07",
        "RIO03_R1-0412 shows two guans",
        "photo 2 from 0:05 to 0:09",
        "see photo 04270139, the guan stands near the water",
        "taken on 27-04-2026 at 08:42",
        "taken on 2026-04-27 08:42",
        "the trunk is 2.5 m long and 1.25 m wide",
        "the second reading, 12.34 and 56.78, is about the same",
        "",
    ],
    ids=lambda text: text[:24] or "empty",
)
def test_a_text_with_station_codes_files_times_dates_and_measures_is_kept(text: str) -> None:
    assert private_data_in(text) is None


@pytest.mark.parametrize(
    ("text", "refused"),
    [
        ("plain 12345678", False),  # Eight digits with nothing between them may be a file number.
        ("plain 123456789", True),  # Nine digits with nothing between them are a phone number.
        ("with 123 456", False),  # Six digits with spaces between them are too few.
        ("with 123 4567", True),  # Seven digits with a space between them are a phone number.
        ("with +1234567", True),  # A plus sign makes seven digits a phone number.
        ("at 0.12, 3.45", False),  # Two decimals are a measure, not a position.
        ("at 0.123, 3.456", True),  # Three decimals are a position.
        ("at 90.000, 10.000", True),  # A latitude of 90 is the pole's.
        ("at 90.001, 10.000", False),  # A latitude above 90 is no latitude.
        ("at 10.000, 180.000", True),  # A longitude of 180 is the date line's.
        ("at 10.000, 180.001", False),  # A longitude above 180 is no longitude.
        ("at 0.123, 3.456.", True),  # The full stop of a sentence may follow a position.
        ("sums 1.234, 5.678.901", False),  # A dot before more digits makes a longer number.
    ],
)
def test_each_boundary_of_the_rule_falls_where_the_text_of_the_module_says(
    text: str, *, refused: bool
) -> None:
    assert (private_data_in(text) is not None) is refused


@given(
    local=st.text(st.characters(categories=["Ll"], max_codepoint=0x7A), min_size=1),
    domain=st.text(st.characters(categories=["Ll"], max_codepoint=0x7A), min_size=1),
    words=_WORDS,
)
def test_every_email_address_among_words_is_found(
    local: str, domain: str, words: list[str]
) -> None:
    text = f"{' '.join(words)} {local}@{domain}.org {' '.join(words)}"

    assert private_data_in(text) is not None


@given(
    latitude=st.floats(min_value=-90, max_value=90),
    longitude=st.floats(min_value=-180, max_value=180),
    separator=st.sampled_from([", ", "; ", " ", ","]),
    ending=st.sampled_from(["", ".", ",", ")", "?", " there"]),
    words=_WORDS,
)
def test_every_pair_of_decimal_degrees_among_words_is_found(
    latitude: float, longitude: float, separator: str, ending: str, words: list[str]
) -> None:
    text = f"{' '.join(words)} {latitude:.4f}{separator}{longitude:.4f}{ending}"

    assert private_data_in(text) is not None


@given(digits=st.text(st.sampled_from("0123456789"), min_size=7, max_size=14), words=_WORDS)
def test_every_phone_number_of_seven_digits_or_more_with_a_plus_sign_is_found(
    digits: str, words: list[str]
) -> None:
    assert private_data_in(f"{' '.join(words)} +{digits}") is not None


@given(words=_WORDS)
def test_words_without_digits_or_an_at_sign_hold_no_private_data(words: list[str]) -> None:
    assert private_data_in(" ".join(words)) is None
