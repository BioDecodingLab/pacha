"""How a stamp travels in a record file and when a file counts as stamped (D-371, D-597)."""

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import StampAnswer
from pacha.synchronisation.stamps import arrival_of, decode_stamp, encode_stamp
from tests.support.exchange_world import FakeStampChecker
from tests.support.synchronisation import FAKE_ANSWER_PREFIX

FINGERPRINT = Fingerprint("ab" * 32)
NOON = dt.datetime(2030, 1, 7, 12, 0, tzinfo=dt.UTC)


def _answer(notary: str, minutes: int, fingerprint: Fingerprint = FINGERPRINT) -> StampAnswer:
    return StampAnswer(
        notary,
        NOON + dt.timedelta(minutes=minutes),
        FAKE_ANSWER_PREFIX + bytes.fromhex(fingerprint),
    )


@given(
    name=st.text(min_size=1, max_size=12),
    response=st.binary(max_size=40),
    seconds=st.integers(min_value=0, max_value=10**8),
)
def test_a_stamp_read_back_is_the_stamp_written(name: str, response: bytes, seconds: int) -> None:
    answer = StampAnswer(name, NOON + dt.timedelta(seconds=seconds), response)

    assert decode_stamp(encode_stamp(answer)) == answer


@pytest.mark.parametrize("text", ["", "[]", '{"notary":"n"}', "not json"])
def test_a_text_that_is_no_stamp_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        decode_stamp(text)


def test_the_later_of_two_valid_stamps_is_the_arrival() -> None:
    stamps = [encode_stamp(_answer("first", 1)), encode_stamp(_answer("second", 4))]

    assert arrival_of(FakeStampChecker(), FINGERPRINT, stamps) == NOON + dt.timedelta(minutes=4)


def test_one_stamp_alone_is_not_an_arrival() -> None:
    assert arrival_of(FakeStampChecker(), FINGERPRINT, [encode_stamp(_answer("first", 1))]) is None


def test_two_stamps_of_one_notary_count_once() -> None:
    stamps = [encode_stamp(_answer("first", 1)), encode_stamp(_answer("first", 2))]

    assert arrival_of(FakeStampChecker(), FINGERPRINT, stamps) is None


def test_a_notary_that_stamped_twice_counts_by_its_first_stamp() -> None:
    stamps = [
        encode_stamp(_answer("first", 1)),
        encode_stamp(_answer("first", 3)),
        encode_stamp(_answer("second", 2)),
    ]

    # The first notary's second stamp, at 12:03, would make the file arrive a minute late.
    assert arrival_of(FakeStampChecker(), FINGERPRINT, stamps) == NOON + dt.timedelta(minutes=2)


def test_a_stamp_of_another_fingerprint_or_a_broken_text_counts_for_nothing() -> None:
    other = Fingerprint("cd" * 32)
    stamps = [
        encode_stamp(_answer("first", 1)),
        encode_stamp(_answer("second", 2, other)),
        "garbage",
    ]

    assert arrival_of(FakeStampChecker(), FINGERPRINT, stamps) is None
