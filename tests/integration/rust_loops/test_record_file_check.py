"""Tests that the Rust check reads what the core's writer writes, through the built wheel (D-1046).

Two programs agree on the form of one record file (D-581): the writer in Python, which makes
the file, and the check in Rust, which every computer runs on each file that arrives. The rule
exists once, in Rust, so these tests call the check on the writer's files and never verify a
signature in Python. They also check what cargo test cannot: the bytes that the binding hands
back, and the fixtures that Rust's own tests read.
"""

import hashlib
from typing import Final

import pacha_loops
import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, encode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from tests.support.record_check import (
    GOLDEN_FILE,
    GOLDEN_PREVIOUS,
    GOLDEN_PUBLIC_KEY,
    FileVerdict,
    check_file,
    first_line_for,
    golden_signer,
    golden_written,
)
from tests.support.records import records, signer_for_test

_REGENERATE: Final = (
    "Run `uv run python -m tests.support.record_check` to write the fixtures again."
)


def test_the_fixtures_of_rust_s_tests_equal_what_the_writer_writes_today() -> None:
    assert GOLDEN_FILE.read_bytes() == golden_written().content, _REGENERATE
    assert GOLDEN_PUBLIC_KEY.read_bytes() == golden_signer().public_key(), _REGENERATE


def test_the_golden_file_passes_and_its_fingerprint_is_the_one_its_writer_gave() -> None:
    written = golden_written()

    checked = check_file(written.content, golden_signer().public_key(), GOLDEN_PREVIOUS)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.fingerprint == written.fingerprint
    assert [record.matches for record in checked.records] == [True, True, True]


@given(
    drawn=st.lists(records(), min_size=1, max_size=6),
    number=st.integers(min_value=1, max_value=50),
    previous=st.binary(min_size=32, max_size=32).map(lambda digest: Fingerprint(digest.hex())),
)
def test_every_file_the_writer_writes_passes_with_the_fingerprints_it_computed(
    drawn: list[Record], number: int, previous: Fingerprint
) -> None:
    signer = signer_for_test()
    lines = [encode_record(record) for record in drawn]
    named = None if number == 1 else previous
    first = first_line_for(signer, number, named)

    written = write_record_file(first, lines, signer)
    checked = check_file(written.content, signer.public_key(), named)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.fingerprint == written.fingerprint
    assert [record.fingerprint for record in checked.records] == [
        fingerprint_of(line) for line in lines
    ]
    assert all(record.matches for record in checked.records)


@given(
    drawn=st.lists(records(), min_size=1, max_size=4),
    place=st.floats(min_value=0, max_value=1, exclude_max=True),
    offset=st.integers(min_value=1, max_value=255),
)
def test_a_change_of_any_one_byte_of_a_written_file_stops_it_from_passing_untouched(
    drawn: list[Record], place: float, offset: int
) -> None:
    signer = signer_for_test()
    first = first_line_for(signer, 1, None)
    content = bytearray(write_record_file(first, [encode_record(r) for r in drawn], signer).content)
    at = int(place * len(content))
    content[at] = (content[at] + offset) % 256

    checked = check_file(bytes(content), signer.public_key())

    assert not (checked.verdict is FileVerdict.ACCEPTED and all(r.matches for r in checked.records))


def _golden_with(old: bytes, new: bytes) -> bytes:
    content = golden_written().content
    assert old in content
    return content.replace(old, new, 1)


@pytest.mark.parametrize(
    ("name", "content", "verdict"),
    [
        ("no bytes", b"", FileVerdict.MALFORMED),
        ("a version 2", _golden_with(b'"format":1', b'"format":2'), FileVerdict.UNSUPPORTED_FORMAT),
        (
            "a record too many",
            _golden_with(b'\n{"fingerprints"', b'\n{}\n{"fingerprints"'),
            FileVerdict.RECORD_COUNT_DIFFERS,
        ),
        (
            "another number",
            _golden_with(b'"number":2', b'"number":3'),
            FileVerdict.SIGNATURE_INVALID,
        ),
    ],
)
def test_a_file_that_breaks_a_rule_is_rejected_with_one_entry_of_one_byte(
    name: str, content: bytes, verdict: FileVerdict
) -> None:
    public_key = golden_signer().public_key()

    entries = pacha_loops.check_record_file(content, public_key, b"")

    assert entries == [bytes([verdict])], name
    assert check_file(content, public_key).verdict is verdict


def test_a_file_that_names_another_key_than_the_public_key_given_is_rejected() -> None:
    other = signer_for_test()

    checked = check_file(golden_written().content, other.public_key())

    assert checked.verdict is FileVerdict.KEY_DIFFERS


def test_a_file_that_names_another_predecessor_than_the_one_held_is_rejected() -> None:
    held = Fingerprint("ab" * 32)

    checked = check_file(golden_written().content, golden_signer().public_key(), held)

    assert checked.verdict is FileVerdict.PREVIOUS_DIFFERS


def test_a_blanked_record_keeps_the_listed_fingerprint_and_the_file_still_passes() -> None:
    # A coordinator blanks an answer by changing its line and keeping its fingerprint (D-953).
    original = golden_written().content.split(b"\n")[2]
    blanked = golden_written().content.replace(original, b'{"blanked":true}', 1)

    checked = check_file(blanked, golden_signer().public_key(), GOLDEN_PREVIOUS)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert [record.matches for record in checked.records] == [True, False, True]
    assert checked.records[1].fingerprint == Fingerprint(hashlib.sha256(original).hexdigest())


def test_an_accepted_file_returns_one_entry_for_the_file_and_one_for_each_record() -> None:
    entries = pacha_loops.check_record_file(
        golden_written().content, golden_signer().public_key(), bytes.fromhex(GOLDEN_PREVIOUS)
    )

    assert [len(entry) for entry in entries] == [33, 33, 33, 33]
    assert [entry[0] for entry in entries] == [0, 0, 0, 0]
    assert all(isinstance(entry, bytes) for entry in entries)
