"""Tests of the record file's form, its signature and its writing to disk (D-581, D-577)."""

import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    PARTIAL_SUFFIX,
    Ed25519Signer,
    FirstLine,
    _flush_folder,
    computer_key_of,
    discard_partial_files,
    save_whole,
    signed_part,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.values import Fingerprint
from tests.support.record_check import FileVerdict, check_file
from tests.support.records import records, signer_for_test

_ORGANISATION = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
_PREVIOUS = Fingerprint("cd" * 32)


def _first(signer: Ed25519Signer, **changes: object) -> FirstLine:
    fields: dict[str, object] = {
        "format": FORMAT_VERSION,
        "organisation": _ORGANISATION,
        "folder": "shared-folder",
        "key": signer.key,
        "number": 2,
        "previous": _PREVIOUS,
    }
    return FirstLine.model_validate(fields | changes)


def _parts(content: bytes) -> list[bytes]:
    assert content.endswith(b"\n")
    return content[:-1].split(b"\n")


def test_a_file_holds_its_first_line_its_records_and_its_last_line() -> None:
    signer = signer_for_test()
    lines = [b'{"a":1}', b'{"b":2}']

    written = write_record_file(_first(signer), lines, signer)

    first_line, *record_lines, last_line = _parts(written.content)
    assert json.loads(first_line) == {
        "format": 1,
        "organisation": str(_ORGANISATION),
        "folder": "shared-folder",
        "key": signer.key,
        "number": 2,
        "previous": _PREVIOUS,
    }
    assert record_lines == lines
    last = json.loads(last_line)
    assert last["fingerprints"] == [hashlib.sha256(line).hexdigest() for line in lines]
    assert last["stamps"] == []


def test_the_signed_part_is_the_first_line_then_each_fingerprint_on_its_own_line() -> None:
    signed = signed_part(b'{"a":1}', [Fingerprint("aa" * 32), Fingerprint("bb" * 32)])

    assert signed == b'{"a":1}\n' + b"a" * 64 + b"\n" + b"b" * 64


def test_the_key_signs_the_hand_written_bytes_whose_sha256_names_the_file() -> None:
    signer = signer_for_test()
    # The bytes that task R1's Rust check rebuilds: the first line as written, then the SHA-256
    # of each record line in ASCII, one part per line with no line feed at the end (D-953).
    expected = b"\n".join(
        [
            b'{"format":1,"organisation":"0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f",'
            b'"folder":"shared-folder","key":"'
            + bytes(signer.key, "ascii")
            + b'","number":2,"previous":"'
            + b"cd" * 32
            + b'"}',
            b"015abd7f5cc57a2dd94b7590f04ad8084273905ee33ec5cebeae62276a97f862",
            b"0ab1a6d394cd30195f0642b67ae1180c375ffadf5dd7f39c390668b5fdb6da93",
        ]
    )

    written = write_record_file(_first(signer), [b'{"a":1}', b'{"b":2}'], signer)

    signature = bytes.fromhex(json.loads(_parts(written.content)[-1])["signature"])
    Ed25519PublicKey.from_public_bytes(signer.public_key()).verify(signature, expected)
    assert written.fingerprint == hashlib.sha256(expected).hexdigest()


def test_a_written_file_passes_the_check_that_every_computer_runs() -> None:
    signer = signer_for_test()

    written = write_record_file(_first(signer), [b'{"a":1}', b'{"b":2}'], signer)

    checked = check_file(written.content, signer.public_key(), _PREVIOUS)
    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.fingerprint == written.fingerprint


def test_a_changed_number_in_the_first_line_fails_the_signature() -> None:
    signer = signer_for_test()
    content = write_record_file(_first(signer), [b'{"a":1}'], signer).content

    forged = content.replace(b'"number":2', b'"number":3', 1)

    # The Rust check is the one place that verifies a record file (D-1046), so the tests of the
    # writer call it and keep no copy of the signature check.
    assert check_file(forged, signer.public_key()).verdict is FileVerdict.SIGNATURE_INVALID


def test_the_same_file_written_twice_gives_the_same_bytes() -> None:
    signer = signer_for_test()

    first = write_record_file(_first(signer), [b'{"a":1}'], signer)
    second = write_record_file(_first(signer), [b'{"a":1}'], signer)

    assert first == second


def test_a_key_is_named_by_the_sha256_of_its_public_key() -> None:
    signer = signer_for_test()

    assert signer.key == computer_key_of(signer.public_key())
    assert signer.key == hashlib.sha256(signer.public_key()).hexdigest()


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([], "at least one record"),
        ([b'{"a":1}\n'], "line end"),
    ],
)
def test_writing_refuses_lines_that_make_no_record_file(lines: list[bytes], message: str) -> None:
    signer = signer_for_test()

    with pytest.raises(ValueError, match=message):
        write_record_file(_first(signer), lines, signer)


def test_writing_refuses_a_first_line_of_another_key() -> None:
    signer = signer_for_test()
    other = signer_for_test()

    with pytest.raises(ValueError, match="signs"):
        write_record_file(_first(other), [b'{"a":1}'], signer)


@pytest.mark.parametrize(
    "changes",
    [
        {"number": 1},
        {"number": 2, "previous": None},
        {"number": 0, "previous": None},
        {"format": 0},
        {"folder": ""},
        {"previous": "CD" * 32},
        {"key": "short"},
    ],
)
def test_a_first_line_keeps_the_rules_of_its_series(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _first(signer_for_test(), **changes)


def test_the_first_file_of_a_series_names_no_previous_file() -> None:
    first = _first(signer_for_test(), number=1, previous=None)

    assert first.previous is None


@given(st.lists(records(), min_size=1, max_size=5))
def test_each_listed_fingerprint_is_the_sha256_of_its_line_in_the_file(
    drawn: list[Record],
) -> None:
    signer = signer_for_test()
    lines = [encode_record(record) for record in drawn]

    written = write_record_file(_first(signer), lines, signer)

    _, *record_lines, last_line = _parts(written.content)
    listed = json.loads(last_line)["fingerprints"]
    assert listed == [hashlib.sha256(line).hexdigest() for line in record_lines]
    assert record_lines == lines


def test_a_file_saved_whole_leaves_no_partial_copy(tmp_path: Path) -> None:
    path = tmp_path / "0001.jsonl"

    save_whole(path, b"first\n")
    save_whole(path, b"second\n")

    assert path.read_bytes() == b"second\n"
    assert list(tmp_path.iterdir()) == [path]


def test_the_partial_copies_of_a_cut_are_deleted_and_whole_files_stay(tmp_path: Path) -> None:
    whole = tmp_path / "0001.jsonl"
    whole.write_bytes(b"whole\n")
    partial = tmp_path / f"0002.jsonl{PARTIAL_SUFFIX}"
    partial.write_bytes(b'{"format":1,"organ')

    deleted = discard_partial_files(tmp_path)

    assert deleted == [partial]
    assert list(tmp_path.iterdir()) == [whole]


# os.name names every POSIX system «posix», so one case stands for Linux and macOS. Windows
# cannot open a folder to flush it, so the POSIX case runs only elsewhere (D-577).
@pytest.mark.parametrize(
    ("system", "flushes"),
    [
        pytest.param(
            "posix",
            1,
            id="Linux and macOS",
            marks=pytest.mark.skipif(sys.platform == "win32", reason="Windows opens no folder"),
        ),
        pytest.param("nt", 0, id="Windows"),
    ],
)
def test_only_a_posix_system_flushes_the_folder_after_the_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system: str, flushes: int
) -> None:
    synced: list[int] = []
    monkeypatch.setattr(os, "fsync", lambda descriptor: synced.append(os.fstat(descriptor).st_ino))

    _flush_folder(tmp_path, system)

    assert synced == [tmp_path.stat().st_ino] * flushes
