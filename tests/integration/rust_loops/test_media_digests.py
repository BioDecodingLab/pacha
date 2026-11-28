"""Tests of the media digests through the built wheel, against Python's hashlib and rclone.

Media fingerprints each medium with SHA-256 at import and compares a digest with the storage
provider's own hash after the upload: Google Drive reports MD5, SHA-1 and SHA-256, and OneDrive
reports only QuickXorHash (D-584). The Rust loop computes the four digests (D-1046), so these
tests give it independent references: hashlib for the three standard digests, and rclone's own
implementation of QuickXorHash, which is the one that OneDrive's hashes are checked against.
"""

import hashlib
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

import pacha_loops
import pytest
from hypothesis import given
from hypothesis import strategies as st

RCLONE: Final = shutil.which("rclone")
# The child reads one file per line in hexadecimal, digests all of them at once on as many
# threads, and prints each file's SHA-256, SHA-1 and MD5 in hexadecimal on a line of its own.
DIGEST_AT_ONCE: Final = """
import sys
from concurrent.futures import ThreadPoolExecutor

import pacha_loops

files = [bytes.fromhex(line) for line in sys.stdin.read().split()]
with ThreadPoolExecutor(max_workers=len(files)) as pool:
    found = list(pool.map(pacha_loops.digest_media, files))
for digests in found:
    print(" ".join(digest.hex() for digest in digests[:3]))
"""
DIGEST_LENGTHS: Final = (32, 20, 16, 20)
# The lengths around the 160-byte row of QuickXorHash, where the write position wraps, and two
# sizes that span many rows, one of them not a multiple of the row.
LENGTHS: Final = (0, 1, 2, 159, 160, 161, 320, 1_000, 1024 * 1024, 1024 * 1024 + 17)


def _invented_content(length: int) -> bytes:
    # A fixed seed gives each length the same invented bytes in every run.
    return random.Random(length).randbytes(length)  # noqa: S311 -- invented test bytes, not a secret.


def _rclone_quick_xor_hashes(folder: Path, config: Path) -> dict[str, bytes]:
    """Read what ``rclone hashsum quickxor`` prints for every file of the folder."""
    assert RCLONE is not None
    # The empty config file keeps rclone from reading the computer's own settings.
    completed = subprocess.run(  # noqa: S603 -- the test runs the rclone found on the PATH.
        [RCLONE, "--config", str(config), "hashsum", "quickxor", str(folder)],
        capture_output=True,
        check=True,
        text=True,
    )
    hashes: dict[str, bytes] = {}
    for line in completed.stdout.splitlines():
        digest, name = line.split("  ", maxsplit=1)
        hashes[name] = bytes.fromhex(digest)
    return hashes


@given(content=st.binary(max_size=4096))
def test_the_three_standard_digests_equal_those_of_hashlib(content: bytes) -> None:
    sha256, sha1, md5, _ = pacha_loops.digest_media(content)

    assert (sha256, sha1, md5) == (
        hashlib.sha256(content).digest(),
        hashlib.sha1(content).digest(),  # noqa: S324 -- Google Drive reports SHA-1, so PACHA compares it.
        hashlib.md5(content).digest(),  # noqa: S324 -- Google Drive reports MD5, so PACHA compares it.
    )


@given(content=st.binary(max_size=4096))
def test_the_fingerprint_alone_equals_hashlib_and_the_first_of_the_four_digests(
    content: bytes,
) -> None:
    fingerprint = pacha_loops.digest_media(content, 1)

    assert fingerprint == (hashlib.sha256(content).digest(),)
    assert fingerprint == pacha_loops.digest_media(content)[:1]


@pytest.mark.parametrize("count", [0, 2, 3, 5])
def test_a_count_other_than_1_or_4_is_refused(count: int) -> None:
    with pytest.raises(ValueError, match=f"not {count}"):
        pacha_loops.digest_media(b"abc", count)


@given(content=st.binary(max_size=4096))
def test_the_four_digests_come_as_bytes_of_32_20_16_and_20(content: bytes) -> None:
    digests = pacha_loops.digest_media(content)

    assert all(isinstance(digest, bytes) for digest in digests)
    assert tuple(len(digest) for digest in digests) == DIGEST_LENGTHS


def test_the_digests_of_no_bytes_are_the_published_ones() -> None:
    sha256, sha1, md5, quick_xor_hash = pacha_loops.digest_media(b"")

    # FIPS 180-4, RFC 3174 and RFC 1321 publish these digests of the empty message, and
    # QuickXorHash of no byte and a length of zero is all zeros.
    assert sha256.hex() == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert sha1.hex() == "da39a3ee5e6b4b0d3255bfef95601890afd80709"
    assert md5.hex() == "d41d8cd98f00b204e9800998ecf8427e"
    assert quick_xor_hash == bytes(20)


def test_a_file_given_as_text_is_refused() -> None:
    # The stub forbids a str, so the text travels as Any to reach PyO3's own check.
    text: Any = "abc"

    with pytest.raises(TypeError):
        pacha_loops.digest_media(text)


def test_threads_digest_different_files_at_once_without_mixing_them() -> None:
    # The core's threads call the loop while the interpreter lock is released, so the loop must
    # keep each file's digests apart. rayon starts its pool once per process, and the check
    # «tests» gives it one thread, under which two files never hash at the same moment. The
    # calls therefore run in a fresh interpreter without that limit, where rayon starts one
    # thread per core, as on a computer.
    files = [_invented_content(1_000 * (number + 1) + number) for number in range(8)]
    expected = [
        " ".join(
            (
                hashlib.sha256(file).hexdigest(),
                hashlib.sha1(file).hexdigest(),  # noqa: S324 -- Google Drive reports SHA-1, so PACHA compares it.
                hashlib.md5(file).hexdigest(),  # noqa: S324 -- Google Drive reports MD5, so PACHA compares it.
            )
        )
        for file in files
    ]
    environment = {name: value for name, value in os.environ.items() if name != "RAYON_NUM_THREADS"}

    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [sys.executable, "-c", DIGEST_AT_ONCE],
        input="\n".join(file.hex() for file in files),
        capture_output=True,
        check=True,
        text=True,
        env=environment,
    )

    assert completed.stdout.splitlines() == expected


@pytest.mark.skipif(RCLONE is None, reason="rclone is not on the PATH")
def test_the_quick_xor_hash_equals_what_rclone_prints_for_invented_files(tmp_path: Path) -> None:
    folder = tmp_path / "invented"
    folder.mkdir()
    for length in LENGTHS:
        (folder / f"file-{length:08d}.bin").write_bytes(_invented_content(length))
    config = tmp_path / "rclone.conf"
    config.write_text("", encoding="utf-8")

    from_rclone = _rclone_quick_xor_hashes(folder, config)
    from_rust = {
        path.name: pacha_loops.digest_media(path.read_bytes())[3] for path in folder.iterdir()
    }

    assert len(from_rclone) == len(LENGTHS)
    assert from_rust == from_rclone
