"""The check before an install: only a version that the release key accepted may install (D-592)."""

import base64
import hashlib
import logging
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.install_check import (
    ReadyVersion,
    find_ready_version,
    remove_stale_downloads,
)
from pacha.desktop_shell.release_key import NoReleaseKey
from pacha.desktop_shell.releases import RECORD_FILE
from tests.support.releases import OTHER_KEY, RUNNING, InventedReleaseKey, Release, release

_KEY = InventedReleaseKey()


def _download(updates: Path, made: Release, *, folder: str | None = None) -> Path:
    """Arrange what a finished download leaves: the package and the signed record beside it."""
    where = updates / (str(made.record.version) if folder is None else folder)
    where.mkdir(parents=True)
    (where / made.record.package).write_bytes(made.package)
    (where / RECORD_FILE).write_bytes(made.file)
    return where


def test_a_downloaded_newer_version_that_the_key_signed_is_ready(tmp_path: Path) -> None:
    made = release("1.1")
    where = _download(tmp_path, made)

    ready = find_ready_version(tmp_path, _KEY, RUNNING)

    sha512 = base64.b64encode(hashlib.sha512(made.package).digest()).decode("ascii")
    assert ready == ReadyVersion(
        Version(1, 1), where / made.record.package, len(made.package), sha512
    )


def test_nothing_is_ready_before_any_download(tmp_path: Path) -> None:
    assert find_ready_version(tmp_path / "updates", _KEY, RUNNING) is None
    assert find_ready_version(tmp_path, _KEY, RUNNING) is None


@pytest.mark.parametrize("downloaded", ["0.9", "1.0", "1.0.0"])
def test_a_version_that_is_not_newer_than_the_running_one_stays(
    tmp_path: Path, downloaded: str
) -> None:
    _download(tmp_path, release(downloaded))

    assert find_ready_version(tmp_path, _KEY, RUNNING) is None


def test_a_record_that_another_key_signed_installs_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _download(tmp_path, release("1.1", signed_by=OTHER_KEY))

    with caplog.at_level(logging.WARNING):
        ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is None
    assert "the release key did not sign it" in caplog.text


def test_a_core_without_a_key_installs_nothing(tmp_path: Path) -> None:
    _download(tmp_path, release("1.1"))

    assert find_ready_version(tmp_path, NoReleaseKey(), RUNNING) is None


def test_a_package_that_changed_after_the_download_installs_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    made = release("1.1", package=b"the signed installer")
    where = _download(tmp_path, made)
    # The same size, so only the digest tells the difference.
    (where / made.record.package).write_bytes(b"THE signed installer")

    with caplog.at_level(logging.WARNING):
        ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is None
    assert "is not the one that was signed" in caplog.text


def test_a_package_of_another_size_installs_nothing(tmp_path: Path) -> None:
    made = release("1.1")
    where = _download(tmp_path, made)
    (where / made.record.package).write_bytes(made.package + b"!")

    assert find_ready_version(tmp_path, _KEY, RUNNING) is None


def test_a_missing_package_installs_nothing(tmp_path: Path) -> None:
    made = release("1.1")
    where = _download(tmp_path, made)
    (where / made.record.package).unlink()

    assert find_ready_version(tmp_path, _KEY, RUNNING) is None


def test_a_package_that_is_a_link_installs_nothing(tmp_path: Path) -> None:
    made = release("1.1")
    where = _download(tmp_path, made)
    target = tmp_path / "elsewhere"
    target.write_bytes(made.package)
    package = where / made.record.package
    package.unlink()
    try:
        package.symlink_to(target)
    except OSError:
        pytest.skip("this system lets no one make a link without a right that the test lacks")

    assert find_ready_version(tmp_path, _KEY, RUNNING) is None


def test_a_missing_or_unreadable_record_installs_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    where = _download(tmp_path, release("1.1"))
    (where / RECORD_FILE).write_bytes(b"not a record")

    with caplog.at_level(logging.WARNING):
        assert find_ready_version(tmp_path, _KEY, RUNNING) is None
        (where / RECORD_FILE).unlink()
        assert find_ready_version(tmp_path, _KEY, RUNNING) is None

    assert caplog.text.count("its record cannot be read") == 2


def test_a_record_moved_into_another_versions_folder_installs_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # The key signed version 1.1, and somebody moved its files under the name of version 9.
    _download(tmp_path, release("1.1"), folder="9")

    with caplog.at_level(logging.WARNING):
        ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is None
    assert "its record names version 1.1" in caplog.text


def test_the_newest_version_that_passes_every_check_installs(tmp_path: Path) -> None:
    _download(tmp_path, release("1.1"))
    _download(tmp_path, release("1.2"))
    _download(tmp_path, release("1.10"))

    ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is not None
    assert ready.version == Version(1, 10)


def test_a_damaged_newest_download_leaves_an_older_one_to_install(tmp_path: Path) -> None:
    _download(tmp_path, release("1.1"))
    _download(tmp_path, release("1.2", signed_by=OTHER_KEY))

    ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is not None
    assert ready.version == Version(1, 1)


def test_a_name_that_is_no_version_is_no_download(tmp_path: Path) -> None:
    made = release("1.1")
    _download(tmp_path, made)
    (tmp_path / "notes.txt").write_text("a stray file", encoding="utf-8")
    (tmp_path / "1.2.part").mkdir()
    (tmp_path / "2.0").write_text("a file named as a version", encoding="utf-8")

    ready = find_ready_version(tmp_path, _KEY, RUNNING)

    assert ready is not None
    assert ready.version == Version(1, 1)


@settings(max_examples=40, deadline=None)
@given(
    package=st.binary(min_size=1, max_size=300),
    position=st.integers(min_value=0, max_value=299),
    flip=st.integers(min_value=1, max_value=255),
)
def test_no_changed_byte_of_a_signed_package_passes_the_check(
    package: bytes, position: int, flip: int
) -> None:
    # A temporary folder of the test's own keeps each generated example apart (D-1119).
    with tempfile.TemporaryDirectory() as scratch:
        updates = Path(scratch)
        made = release("1.1", package=package)
        where = _download(updates, made)
        assert find_ready_version(updates, _KEY, RUNNING) is not None

        changed = bytearray(package)
        changed[position % len(package)] ^= flip
        (where / made.record.package).write_bytes(bytes(changed))

        assert find_ready_version(updates, _KEY, RUNNING) is None


@settings(max_examples=40, deadline=None)
@given(package=st.binary(min_size=1, max_size=300))
def test_the_sha512_is_the_base64_of_the_package_s_digest(package: bytes) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        updates = Path(scratch)
        made = release("1.1", package=package)
        _download(updates, made)

        ready = find_ready_version(updates, _KEY, RUNNING)

        assert ready is not None
        assert base64.b64decode(ready.sha512) == hashlib.sha512(package).digest()


# The downloads that the running version caught up with ----------------------------------------


@pytest.mark.parametrize("downloaded", ["0.9", "1.0", "1.0.0"])
def test_a_download_of_the_running_version_or_an_older_one_is_removed(
    tmp_path: Path, downloaded: str
) -> None:
    where = _download(tmp_path, release(downloaded))

    remove_stale_downloads(tmp_path, RUNNING)

    assert not where.exists()


def test_a_download_of_a_newer_version_stays(tmp_path: Path) -> None:
    where = _download(tmp_path, release("1.1"))

    remove_stale_downloads(tmp_path, RUNNING)

    assert where.is_dir()
    assert find_ready_version(tmp_path, _KEY, RUNNING) is not None


def test_only_the_downloads_that_are_no_newer_go(tmp_path: Path) -> None:
    for version in ("0.9", "1.0", "1.1", "1.2"):
        _download(tmp_path, release(version))

    remove_stale_downloads(tmp_path, RUNNING)

    assert sorted(path.name for path in tmp_path.iterdir()) == ["1.1", "1.2"]


def test_a_name_that_is_no_version_is_left_alone_when_stale_downloads_go(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("a stray file", encoding="utf-8")
    (tmp_path / "0.1.part").mkdir()
    (tmp_path / "1.0").write_text("a file named as a version", encoding="utf-8")

    remove_stale_downloads(tmp_path, RUNNING)

    assert sorted(path.name for path in tmp_path.iterdir()) == ["0.1.part", "1.0", "notes.txt"]


def test_removing_downloads_of_a_folder_that_does_not_exist_changes_nothing(
    tmp_path: Path,
) -> None:
    remove_stale_downloads(tmp_path / "updates", RUNNING)

    assert not (tmp_path / "updates").exists()


def test_a_download_that_cannot_be_removed_is_logged_and_does_not_stop_the_start(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _download(tmp_path, release("0.9"))

    def refuse(_folder: Path) -> None:
        message = "another program holds a file"
        raise PermissionError(message)

    with caplog.at_level(logging.WARNING):
        remove_stale_downloads(tmp_path, RUNNING, remove=refuse)

    assert "the download of version 0.9 could not be removed" in caplog.text
