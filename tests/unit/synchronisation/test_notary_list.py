"""NotaryList asks the notaries in order until two stamp, and gives each notary 15 seconds.

Two notaries stamp each record file, and PACHA sends any one notary at most one request every
15 seconds (D-371). A file whose stamps do not come goes up stamp pending (D-597).
"""

import hashlib

from hypothesis import given
from hypothesis import strategies as st

# rfc3161-client parses a request only in its Rust part, which the test borrows to read PACHA's.
from rfc3161_client._rust import parse_timestamp_request

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import NOTARY_PAUSE, NotaryList, timestamp_query
from tests.support.clock import FakeClock
from tests.support.synchronisation import FakeNotary, FakeStopwatch, record_file_with

FINGERPRINT = Fingerprint(hashlib.sha256(b"an invented record file").hexdigest())


def _notaries(silent: list[bool]) -> list[FakeNotary]:
    clock = FakeClock()
    return [
        FakeNotary(f"Notary {position}", clock, silent=quiet)
        for position, quiet in enumerate(silent, start=1)
    ]


def test_the_first_two_notaries_stamp_and_the_backups_are_not_asked() -> None:
    notaries = _notaries([False, False, False])

    answers = NotaryList(notaries, FakeStopwatch()).stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["Notary 1", "Notary 2"]
    assert notaries[2].asked == []


def test_a_silent_notary_hands_the_request_to_the_next_one() -> None:
    notaries = _notaries([True, False, True, False])

    answers = NotaryList(notaries, FakeStopwatch()).stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["Notary 2", "Notary 4"]
    assert [len(notary.asked) for notary in notaries] == [1, 1, 1, 1]


def test_no_notary_answering_leaves_the_file_stamp_pending() -> None:
    answers = NotaryList(_notaries([True, True]), FakeStopwatch()).stamp_fingerprint(FINGERPRINT)

    assert not answers


def test_one_notary_answering_gives_one_stamp() -> None:
    answers = NotaryList(_notaries([True, False]), FakeStopwatch()).stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["Notary 2"]


def test_a_notary_asked_less_than_15_seconds_ago_is_skipped_for_a_backup() -> None:
    notaries = _notaries([False, False, False, False])
    stopwatch = FakeStopwatch()
    stamping = NotaryList(notaries, stopwatch)
    stamping.stamp_fingerprint(FINGERPRINT)
    stopwatch.advance(NOTARY_PAUSE - 0.1)

    answers = stamping.stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["Notary 3", "Notary 4"]


def test_a_notary_is_asked_again_once_15_seconds_have_passed() -> None:
    notaries = _notaries([False, False, False])
    stopwatch = FakeStopwatch()
    stamping = NotaryList(notaries, stopwatch)
    stamping.stamp_fingerprint(FINGERPRINT)
    stopwatch.advance(NOTARY_PAUSE)

    answers = stamping.stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["Notary 1", "Notary 2"]


def test_a_silent_notary_also_waits_its_15_seconds() -> None:
    notaries = _notaries([True, False, False])
    stopwatch = FakeStopwatch()
    stamping = NotaryList(notaries, stopwatch)
    stamping.stamp_fingerprint(FINGERPRINT)
    stopwatch.advance(1.0)

    stamping.stamp_fingerprint(FINGERPRINT)

    assert len(notaries[0].asked) == 1


def test_a_record_file_is_stamped_by_its_fingerprint() -> None:
    notaries = _notaries([False, False])
    folder = SharedFolder(folder="Organisation A/shared", shared_by="coordinator@example.org")
    file = record_file_with(folder, FINGERPRINT)

    answers = NotaryList(notaries, FakeStopwatch()).stamp(file)

    assert len(answers) == 2
    assert [notary.asked for notary in notaries] == [[FINGERPRINT], [FINGERPRINT]]


@given(digest=st.binary(min_size=32, max_size=32), nonce=st.integers(1, 2**63 - 1))
def test_the_query_carries_the_fingerprint_the_nonce_and_a_request_for_the_certificate(
    digest: bytes, nonce: int
) -> None:
    query = timestamp_query(digest, nonce)

    parsed = parse_timestamp_request(query)

    assert parsed.version == 1
    assert parsed.message_imprint.message == digest
    assert parsed.message_imprint.hash_algorithm.dotted_string == "2.16.840.1.101.3.4.2.1"
    assert parsed.nonce == nonce
    assert parsed.cert_req is True
    assert parsed.as_bytes() == query


def test_a_query_of_more_than_127_bytes_writes_its_length_in_two_bytes() -> None:
    nonce = 2**600 + 1

    query = timestamp_query(bytes(32), nonce)

    assert query[1] == 0x81
    assert parse_timestamp_request(query).nonce == nonce


def test_a_file_that_holds_one_stamp_asks_only_the_next_notary_for_the_second() -> None:
    notaries = _notaries([False, False, False, False])

    answers = NotaryList(notaries, FakeStopwatch()).stamp_fingerprint(
        FINGERPRINT, besides=frozenset({notaries[0].name})
    )

    assert [answer.notary for answer in answers] == [notaries[1].name]
    assert [len(notary.asked) for notary in notaries] == [0, 1, 0, 0]
