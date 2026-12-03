"""The versions of PACHA and the records that offer them: their forms, order and signed text."""

import base64
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell.domain import (
    LARGEST_RECORD,
    RECORD_FORMAT,
    SIGNED_PREFIX,
    Version,
    VersionRecord,
    digest_of,
)
from pacha.desktop_shell.errors import UnreadableVersionRecordError
from tests.support.releases import record_file, release

_NUMBER = st.integers(min_value=0, max_value=999_999)
_VERSIONS = st.builds(Version, _NUMBER, _NUMBER, _NUMBER)


def _file(**changes: object) -> bytes:
    """Write the file of a valid record, with the named keys replaced."""
    body = json.loads(record_file(release("1.1").record))
    body.update(changes)
    return json.dumps(body).encode("utf-8")


# The text of a version -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1", Version(1, 0, 0)),
        ("1.1", Version(1, 1, 0)),
        ("1.1.2", Version(1, 1, 2)),
        ("0.0.0", Version(0, 0, 0)),
        ("999999.999999.999999", Version(999_999, 999_999, 999_999)),
    ],
)
def test_a_version_reads_one_to_three_whole_numbers(text: str, expected: Version) -> None:
    assert Version.parse(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "1.",
        ".1",
        "1..1",
        "1.1.1.1",
        "v1.1",
        "1.1-rc1",
        "1.1+build",
        "-1",
        "1.-1",
        "1.1 ",
        " 1.1",
        "1,1",
        "\u0663.\u0661",
        "1.1\n",
        "1000000",
        "a.b",
    ],
)
def test_a_text_that_is_no_version_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="is not a version"):
        Version.parse(text)


def test_a_version_with_a_negative_number_is_refused() -> None:
    with pytest.raises(ValueError, match="no negative number"):
        Version(1, -1, 0)


@pytest.mark.parametrize(
    ("version", "shown"),
    [
        (Version(1, 1, 0), "1.1"),
        (Version(1, 0, 0), "1.0"),
        (Version(1, 1, 2), "1.1.2"),
        (Version(0, 0, 0), "0.0"),
        (Version(2, 0, 1), "2.0.1"),
    ],
)
def test_a_version_shows_its_patch_only_when_it_is_not_zero(version: Version, shown: str) -> None:
    assert str(version) == shown


def test_a_version_equals_its_text_with_a_patch_of_zero() -> None:
    assert Version.parse("1.1") == Version.parse("1.1.0")


@pytest.mark.parametrize(
    ("older", "newer"),
    [("1.0", "1.1"), ("1.0.9", "1.1"), ("1.9", "1.10"), ("0.9.9", "1"), ("1.1", "1.1.1")],
)
def test_versions_order_by_number_and_not_by_text(older: str, newer: str) -> None:
    assert Version.parse(older) < Version.parse(newer)


@given(_VERSIONS)
def test_a_version_reads_back_from_its_text(version: Version) -> None:
    assert Version.parse(str(version)) == version


@given(_VERSIONS, _VERSIONS)
def test_versions_order_like_their_three_numbers(first: Version, second: Version) -> None:
    numbers = (first.major, first.minor, first.patch), (second.major, second.minor, second.patch)

    assert (first < second) == (numbers[0] < numbers[1])
    assert (first == second) == (numbers[0] == numbers[1])


# The file of a version record ------------------------------------------------------------


def test_a_record_reads_back_from_its_file() -> None:
    made = release("1.2.3", store_needs="1.2", notes="Fixes the label list.")

    read = VersionRecord.read(made.file)

    assert read == made.record


def test_a_record_keeps_the_bytes_of_its_signature() -> None:
    made = release("1.1")

    assert VersionRecord.read(made.file).signature == made.record.signature


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"null",
        b'{"format": 1}',
        b"\xff\xfe",
    ],
)
def test_a_file_that_is_no_record_is_refused(content: bytes) -> None:
    with pytest.raises(UnreadableVersionRecordError, match="no version record"):
        VersionRecord.read(content)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("format", 2),
        ("format", "1"),
        ("version", "one"),
        ("version", 1.1),
        ("store_needs", "1.1.1.1"),
        ("package", "../pacha.installer"),
        ("package", "sub/pacha.installer"),
        ("package", "back\\slash"),
        ("package", ".hidden"),
        ("package", ""),
        ("package", "a" * 129),
        ("size", 0),
        ("size", -5),
        ("size", "12"),
        ("size", 1.5),
        ("digest", "A" * 64),
        ("digest", "a" * 63),
        ("digest", "a" * 65),
        ("digest", "g" * 64),
        ("signature", "***not base64***"),
        ("signature", 5),
        ("release_notes", None),
        ("unknown", 1),
    ],
)
def test_a_record_with_a_field_outside_its_form_is_refused(key: str, value: object) -> None:
    with pytest.raises(UnreadableVersionRecordError):
        VersionRecord.read(_file(**{key: value}))


def test_a_record_that_lacks_a_field_is_refused() -> None:
    body = json.loads(_file())
    del body["digest"]

    with pytest.raises(UnreadableVersionRecordError, match="digest"):
        VersionRecord.read(json.dumps(body).encode("utf-8"))


def test_a_package_name_of_one_part_is_taken() -> None:
    assert VersionRecord.read(_file(package="pacha-1.1.0_x64.AppImage")).package == (
        "pacha-1.1.0_x64.AppImage"
    )


def test_a_package_name_of_the_longest_length_is_taken() -> None:
    assert VersionRecord.read(_file(package="a" * 128)).package == "a" * 128


def test_a_file_over_the_largest_record_is_refused_before_it_is_parsed() -> None:
    padded = _file() + b" " * LARGEST_RECORD

    with pytest.raises(UnreadableVersionRecordError, match="larger than"):
        VersionRecord.read(padded)


def test_a_file_one_byte_over_the_largest_record_is_refused() -> None:
    content = _file()
    padded = content + b" " * (LARGEST_RECORD + 1 - len(content))

    with pytest.raises(UnreadableVersionRecordError, match="larger than"):
        VersionRecord.read(padded)


def test_a_file_of_exactly_the_largest_size_is_read() -> None:
    content = _file()
    padded = content + b" " * (LARGEST_RECORD - len(content))

    assert len(padded) == LARGEST_RECORD
    assert VersionRecord.read(padded).version == Version(1, 1)


# The text that the release key signs ----------------------------------------------------


def test_the_signed_text_starts_with_the_purpose_of_the_signature() -> None:
    assert release("1.1").record.signed_text().startswith(SIGNED_PREFIX)


def test_the_signed_text_names_every_field_but_the_signature_in_alphabetical_order() -> None:
    record = release("1.1", store_needs="1.0", notes="Notes.").record

    body = json.loads(record.signed_text().removeprefix(SIGNED_PREFIX))

    assert list(body) == [
        "digest",
        "package",
        "release_notes",
        "size",
        "store_needs",
        "version",
    ]
    assert (body["version"], body["store_needs"]) == ("1.1", "1.0")


def test_the_signed_text_holds_no_space_and_keeps_the_notes_in_their_letters() -> None:
    record = release("1.1", notes="Español«ñ»").record

    text = record.signed_text().decode("utf-8").removeprefix(SIGNED_PREFIX.decode())

    assert "Español«ñ»" in text
    assert " " not in text


def test_the_signature_does_not_change_the_signed_text() -> None:
    record = release("1.1").record
    other = VersionRecord(
        record.version,
        record.store_needs,
        record.release_notes,
        record.package,
        record.size,
        record.digest,
        b"another signature",
    )

    assert other.signed_text() == record.signed_text()


_BASE = release("1.1").record
_CHANGED = {
    "version": replace(_BASE, version=Version(1, 2)),
    "store_needs": replace(_BASE, store_needs=Version(1, 0)),
    "release_notes": replace(_BASE, release_notes="Other notes."),
    "package": replace(_BASE, package="other.installer"),
    "size": replace(_BASE, size=99),
    "digest": replace(_BASE, digest="0" * 64),
}


@pytest.mark.parametrize("changed", _CHANGED.values(), ids=_CHANGED.keys())
def test_each_field_changes_the_signed_text(changed: VersionRecord) -> None:
    assert changed.signed_text() != _BASE.signed_text()


@given(
    version=_VERSIONS,
    store_needs=_VERSIONS,
    notes=st.text(max_size=200),
    size=st.integers(min_value=1, max_value=10**12),
    digest=st.text(alphabet="0123456789abcdef", min_size=64, max_size=64),
    signature=st.binary(min_size=1, max_size=96),
)
def test_a_record_survives_its_file_for_any_fields(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One per field of the record.
    version: Version,
    store_needs: Version,
    notes: str,
    size: int,
    digest: str,
    signature: bytes,
) -> None:
    record = VersionRecord(version, store_needs, notes, "pacha.installer", size, digest, signature)

    read = VersionRecord.read(record_file(record))

    assert read == record
    assert read.signed_text() == record.signed_text()


def test_the_file_of_a_record_carries_the_signature_in_base64() -> None:
    made = release("1.1")

    body = json.loads(made.file)

    assert base64.b64decode(body["signature"], validate=True) == made.record.signature


def test_the_file_of_a_record_names_its_format_and_keeps_the_notes_in_their_letters() -> None:
    record = release("1.1", notes="Español«ñ»").record

    written = record.file()

    assert json.loads(written)["format"] == RECORD_FORMAT
    assert "Español«ñ»".encode() in written
    assert VersionRecord.read(written) == record


# The digest that the record names ----------------------------------------------------------


@pytest.mark.parametrize("size", [0, 1, 1_048_575, 1_048_576, 1_048_577, 2_621_441])
def test_the_digest_of_a_file_is_its_sha_256_at_every_side_of_the_chunk(
    tmp_path: Path, size: int
) -> None:
    content = (bytes(range(251)) * (size // 251 + 1))[:size]
    package = tmp_path / "pacha.installer"
    package.write_bytes(content)

    assert digest_of(package) == hashlib.sha256(content).hexdigest()
