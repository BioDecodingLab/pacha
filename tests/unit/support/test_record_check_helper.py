"""Tests of the helper that decodes the record-file check, so a wrong decoder fails here first."""

import hashlib

import pytest

from pacha.shared_kernel.values import Fingerprint
from tests.support.record_check import (
    GOLDEN_PREVIOUS,
    CheckedRecord,
    FileVerdict,
    check_file,
    first_line_for,
    golden_signer,
    golden_written,
)


def test_the_verdict_codes_run_from_0_to_6_in_the_order_the_binding_documents() -> None:
    assert [verdict.value for verdict in FileVerdict] == list(range(7))
    assert [verdict.name for verdict in FileVerdict] == [
        "ACCEPTED",
        "MALFORMED",
        "UNSUPPORTED_FORMAT",
        "RECORD_COUNT_DIFFERS",
        "KEY_DIFFERS",
        "SIGNATURE_INVALID",
        "PREVIOUS_DIFFERS",
    ]


def test_an_accepted_file_decodes_to_its_fingerprint_and_one_verdict_for_each_record() -> None:
    written = golden_written()

    checked = check_file(written.content, golden_signer().public_key(), GOLDEN_PREVIOUS)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.fingerprint == written.fingerprint
    assert len(checked.records) == 3
    assert all(isinstance(record, CheckedRecord) for record in checked.records)


def test_a_rejected_file_decodes_to_no_fingerprint_and_no_record() -> None:
    checked = check_file(b"", golden_signer().public_key())

    assert checked.verdict is FileVerdict.MALFORMED
    assert checked.fingerprint is None
    assert not checked.records


def test_a_record_that_differs_decodes_with_the_fingerprint_its_list_gave() -> None:
    content = golden_written().content
    lines = content.split(b"\n")
    blanked = content.replace(lines[1], b'{"blanked":true}', 1)

    checked = check_file(blanked, golden_signer().public_key())

    assert [record.matches for record in checked.records] == [False, True, True]
    assert checked.records[0].fingerprint == Fingerprint(hashlib.sha256(lines[1]).hexdigest())


@pytest.mark.parametrize("held", [None, GOLDEN_PREVIOUS])
def test_a_predecessor_is_given_as_none_or_as_a_fingerprint(held: Fingerprint | None) -> None:
    checked = check_file(golden_written().content, golden_signer().public_key(), held)

    assert checked.verdict is FileVerdict.ACCEPTED


def test_a_first_line_for_a_signer_names_its_key_its_number_and_its_predecessor() -> None:
    signer = golden_signer()

    first = first_line_for(signer, 2, GOLDEN_PREVIOUS, folder="coordinators-folder")

    assert (first.key, first.number, first.previous, first.folder) == (
        signer.key,
        2,
        GOLDEN_PREVIOUS,
        "coordinators-folder",
    )
    assert first_line_for(signer, 1, None).previous is None
