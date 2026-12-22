"""The table of the record file's formats: which files wait for an update, and who checks the rest.

A file waits only when its first line names a format above every one that the table reads (UC-10
E6, D-592). Every other file gets a verdict from the reader of its format, or a rejection when no
reader takes it (D-1093).
"""

from dataclasses import dataclass, field
from typing import cast

import pytest

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.arrival_check import (
    FORMAT_READERS,
    Checked,
    FileCheck,
    FormatReaders,
    format_of,
    rust_file_check,
)
from tests.support.newer_format import FORMAT_2, READERS_OF_1_1

_KEY = bytes(32)
_LARGEST = 2**63 - 1
_ACCEPTED = Checked(None, Fingerprint("cd" * 32), ())
_READERS_OF_1_AND_3 = FormatReaders({1: rust_file_check, 3: rust_file_check})


@pytest.mark.parametrize(
    ("content", "number"),
    [
        pytest.param(b'{"format":1}\n', 1, id="the first format"),
        pytest.param(b'{"format":2,"a field of its own":[]}\n', 2, id="unknown fields"),
        pytest.param(b'{"format":2}\n\xff\xfe', 2, id="bytes that are no text after the line"),
        pytest.param(b'{"format":%d}\n' % _LARGEST, _LARGEST, id="the largest number kept"),
        pytest.param(b'{"format":%d}\n' % (_LARGEST + 1), None, id="a number too large to keep"),
        pytest.param(b'{"format":0}\n', None, id="zero"),
        pytest.param(b'{"format":-2}\n', None, id="below zero"),
        pytest.param(b'{"format":"2"}\n', None, id="a number as text"),
        pytest.param(b'{"format":true}\n', None, id="a truth value"),
        pytest.param(b'{"format":2.5}\n', None, id="a fraction"),
        pytest.param(b'{"number":2}\n', None, id="no format"),
        pytest.param(b"[2]\n", None, id="a list"),
        pytest.param(b"\xff\n", None, id="a line that is no text"),
        pytest.param(b"", None, id="an empty file"),
        pytest.param(b'{"format":2}', None, id="a first line cut before its end"),
    ],
)
def test_the_format_comes_from_a_whole_first_line_alone(content: bytes, number: int | None) -> None:
    assert format_of(content) == number


@pytest.mark.parametrize(
    ("readers", "number", "waits"),
    [
        pytest.param(FORMAT_READERS, 1, False, id="1.0 reads its own format"),
        pytest.param(FORMAT_READERS, 2, True, id="1.0 leaves the next format"),
        pytest.param(READERS_OF_1_1, 1, False, id="1.1 still reads the first format"),
        pytest.param(READERS_OF_1_1, 2, False, id="1.1 reads its own format"),
        pytest.param(READERS_OF_1_1, 3, True, id="1.1 leaves the next format"),
        pytest.param(_READERS_OF_1_AND_3, 2, False, id="a gap below the highest format"),
    ],
)
def test_only_a_format_above_every_reader_waits_for_an_update(
    readers: FormatReaders, number: int, *, waits: bool
) -> None:
    content = b'{"format":%d}\n' % number

    assert readers.newer_format_of(content) == (number if waits else None)


def test_a_file_that_names_no_format_never_waits_for_an_update() -> None:
    assert FORMAT_READERS.newer_format_of(b'{"format":0}\n') is None


def test_a_table_without_a_reader_is_refused() -> None:
    with pytest.raises(ValueError, match="reads at least one format"):
        FormatReaders({})


def test_a_later_change_of_the_callers_mapping_changes_no_table() -> None:
    given: dict[int, FileCheck] = {1: rust_file_check}
    readers = FormatReaders(given)

    given[FORMAT_2] = rust_file_check

    assert readers.newer_format_of(b'{"format":2}\n') == FORMAT_2


def test_no_caller_adds_a_reader_to_the_table_of_this_version() -> None:
    writable = cast("dict[int, FileCheck]", FORMAT_READERS.by_format)

    with pytest.raises(TypeError):
        writable[FORMAT_2] = rust_file_check


@dataclass
class _NotingReader:
    """Accepts every file and notes what the table handed it."""

    seen: list[tuple[bytes, bytes, Fingerprint | None]] = field(default_factory=list)

    def __call__(self, content: bytes, public_key: bytes, previous: Fingerprint | None) -> Checked:
        self.seen.append((content, public_key, previous))
        return _ACCEPTED


def test_each_file_goes_to_the_reader_of_its_format_and_no_other() -> None:
    previous = Fingerprint("ab" * 32)
    first, second = _NotingReader(), _NotingReader()
    readers = FormatReaders({1: first, FORMAT_2: second})

    verdicts = [
        readers.check(b'{"format":1}\n', _KEY, None),
        readers.check(b'{"format":2}\n', _KEY, previous),
    ]

    assert verdicts == [_ACCEPTED, _ACCEPTED]
    assert first.seen == [(b'{"format":1}\n', _KEY, None)]
    assert second.seen == [(b'{"format":2}\n', _KEY, previous)]


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b'{"format":2}\n', id="a format without a reader"),
        pytest.param(b'{"format":0}\n', id="no format"),
    ],
)
def test_a_file_that_no_reader_takes_is_rejected_with_the_reason(content: bytes) -> None:
    verdict = FormatReaders({1: _NotingReader()}).check(content, _KEY, None)

    assert verdict == Checked(
        "the file's format is not one that this version of PACHA reads", None, ()
    )
