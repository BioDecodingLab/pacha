"""Tests of the record helpers that other tests draw from, so a wrong helper fails here first."""

import uuid

from hypothesis import given

from pacha.shared_kernel.records import Record
from tests.support.records import records, sample_record, signer_for_test, uuid7


def test_an_assembled_uuid7_keeps_its_parts_in_their_places() -> None:
    # Pylint sees no members on a NewType of UUID, so the test reads the identifier as a UUID.
    identifier = uuid.UUID(str(uuid7(0x0123_4567_89AB, 0xCDE, 0x0123_4567_89AB_CDEF)))

    assert identifier.version == 7
    assert identifier.variant == uuid.RFC_4122
    assert str(identifier) == "01234567-89ab-7cde-8123-456789abcdef"


@given(records())
def test_a_drawn_record_waits_without_a_verdict(record: Record) -> None:
    assert record.verdict is None
    assert record.superseded_record != record.identifier


def test_two_sample_records_differ_and_carry_their_key() -> None:
    signer = signer_for_test()

    first, second = sample_record(signer.key), sample_record(signer.key, number=1)

    assert first.identifier != second.identifier
    assert first.key == second.key == signer.key
    assert first.body != second.body


def test_each_test_signer_has_a_key_of_its_own() -> None:
    assert signer_for_test().key != signer_for_test().key
