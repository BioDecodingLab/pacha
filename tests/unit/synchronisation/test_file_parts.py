"""The parts of a record file that an exchange reads, rewrites or names (D-581, D-582)."""

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import encode_record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.file_parts import (
    HalfSentFileError,
    fingerprint_of_file,
    first_line_of,
    last_line_of,
    lines_of,
    record_lines_of,
    sent_file_of,
    store_path,
    with_stamps,
)
from tests.support.record_check import first_line_for, golden_signer, golden_written
from tests.support.records import sample_record


def _file(count: int = 2, number: int = 1) -> bytes:
    signer = golden_signer()
    previous = None if number == 1 else Fingerprint("cd" * 32)
    lines = [encode_record(sample_record(signer.key, number=n)) for n in range(count)]
    return write_record_file(first_line_for(signer, number, previous), lines, signer).content


def test_a_file_splits_into_its_first_line_its_records_and_its_last_line() -> None:
    content = _file(count=3)

    lines = lines_of(content)

    assert len(lines) == 5
    assert record_lines_of(content) == lines[1:4]
    assert first_line_of(content).number == 1
    assert len(last_line_of(content).fingerprints) == 3


def test_a_file_that_stops_before_its_last_line_feed_is_half_sent() -> None:
    content = _file()

    with pytest.raises(HalfSentFileError):
        lines_of(content[:-1])


def test_a_file_without_a_record_is_no_record_file() -> None:
    with pytest.raises(ValueError, match="at least one record"):
        lines_of(b"{}\n{}\n")


def test_the_fingerprint_without_a_check_equals_the_fingerprint_the_writer_gave() -> None:
    written = golden_written()

    assert fingerprint_of_file(written.content) == written.fingerprint


def test_a_sent_file_is_named_by_its_place_in_its_series_and_its_fingerprint() -> None:
    written = golden_written()

    sent = sent_file_of(written.content)

    assert (sent.key, sent.folder, sent.number) == (golden_signer().key, "shared-folder", 2)
    assert sent.fingerprint == written.fingerprint


def test_stamps_replace_the_stamps_of_the_last_line_and_nothing_else() -> None:
    content = _file()

    stamped = with_stamps(content, ["one", "two"])

    assert last_line_of(stamped).stamps == ("one", "two")
    assert lines_of(stamped)[:-1] == lines_of(content)[:-1]
    assert last_line_of(stamped).signature == last_line_of(content).signature
    assert fingerprint_of_file(stamped) == fingerprint_of_file(content)
    assert with_stamps(stamped, []) == content


@given(stamps=st.lists(st.text(max_size=20), max_size=4))
def test_stamps_written_into_a_file_read_back(stamps: list[str]) -> None:
    assert last_line_of(with_stamps(_file(), stamps)).stamps == tuple(stamps)


def test_a_store_path_follows_the_names_of_d582() -> None:
    first = first_line_for(golden_signer(), 3, Fingerprint("cd" * 32), folder="shared")
    uploaded = dt.datetime(2030, 1, 7, 10, 40, 5, tzinfo=dt.timezone(dt.timedelta(hours=-5)))

    path = store_path(first, uploaded)

    assert path == f"shared/records/2030-01-07/154005-{first.key[:16]}-0003.jsonl"
