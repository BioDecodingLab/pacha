"""Unit tests of the check of an uploaded medium against the hash its storage reports (D-584).

Google Drive reports MD5, SHA-1 and SHA-256, and OneDrive QuickXorHash alone. The check picks
the strongest hash the storage computes and compares it with the digest of the bytes sent. The
Rust loop computes the four digests (D-1046); here Python's hashlib gives the reference for the
three standard hashes, and the integration tests compare QuickXorHash with rclone's own.
"""

import hashlib
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.media_upload import (
    FileDigests,
    matches_reported_hash,
    strongest_hash,
)
from pacha.synchronisation.ports import HashKind

_GOOGLE_DRIVE: Final = frozenset({HashKind.MD5, HashKind.SHA1, HashKind.SHA256})
_ONEDRIVE: Final = frozenset({HashKind.QUICK_XOR})
_REFERENCE: Final = {HashKind.SHA256: "sha256", HashKind.SHA1: "sha1", HashKind.MD5: "md5"}


@pytest.mark.parametrize(
    ("offered", "picked"),
    [
        (_GOOGLE_DRIVE, HashKind.SHA256),
        (_ONEDRIVE, HashKind.QUICK_XOR),
        (frozenset({HashKind.SHA1, HashKind.MD5}), HashKind.SHA1),
        (frozenset({HashKind.MD5}), HashKind.MD5),
        (frozenset(HashKind), HashKind.SHA256),
        (frozenset(), None),
    ],
)
def test_the_check_reads_the_strongest_hash_that_the_storage_computes(
    offered: frozenset[HashKind], picked: HashKind | None
) -> None:
    assert strongest_hash(offered) is picked


@given(content=st.binary(max_size=4096))
@pytest.mark.parametrize("kind", [HashKind.SHA256, HashKind.SHA1, HashKind.MD5])
def test_google_drive_s_hash_of_the_bytes_sent_matches(kind: HashKind, content: bytes) -> None:
    reported = hashlib.new(_REFERENCE[kind], content).hexdigest()

    assert matches_reported_hash(FileDigests.of(content), kind, reported)


@given(content=st.binary(max_size=4096))
def test_a_hash_in_capitals_matches_as_well(content: bytes) -> None:
    reported = hashlib.sha256(content).hexdigest().upper()

    assert matches_reported_hash(FileDigests.of(content), HashKind.SHA256, reported)


@given(content=st.binary(min_size=1, max_size=4096), kind=st.sampled_from(HashKind))
def test_the_hash_of_other_bytes_never_matches(content: bytes, kind: HashKind) -> None:
    reported = FileDigests.of(content + b"\x00").hex_of(kind)

    assert not matches_reported_hash(FileDigests.of(content), kind, reported)


def test_onedrive_s_quick_xor_hash_is_compared_with_the_quick_xor_digest() -> None:
    # QuickXorHash and SHA-1 both take 20 bytes, so only the right digest tells them apart.
    digests = FileDigests(
        sha256=bytes(32), sha1=b"\x01" * 20, md5=bytes(16), quick_xor=b"\x02" * 20
    )

    assert matches_reported_hash(digests, HashKind.QUICK_XOR, "02" * 20)
    assert not matches_reported_hash(digests, HashKind.QUICK_XOR, "01" * 20)


def test_the_quick_xor_hash_of_an_empty_file_is_twenty_zero_bytes() -> None:
    # OneDrive's algorithm XORs the file's length into the last eight bytes, which is 0 here.
    assert FileDigests.of(b"").hex_of(HashKind.QUICK_XOR) == "00" * 20


@pytest.mark.parametrize("kind", list(HashKind))
def test_a_storage_that_gives_no_hash_never_matches(kind: HashKind) -> None:
    assert not matches_reported_hash(FileDigests.of(b"05150001.JPG"), kind, None)
