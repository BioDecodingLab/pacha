"""The fetcher of the installer's outside parts: pinned digests, safe unpacking, one download."""

import calendar
import hashlib
import io
import re
import stat
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

import pytest

from tools.installer_parts import (
    DOWNLOADS,
    DigestMismatchError,
    Download,
    Machine,
    Part,
    System,
    UnknownPlatformError,
    download_of,
    fetch,
    main,
    this_platform,
)

_TOP = "rclone-v0-test"


def _zip_with_program() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        program = zipfile.ZipInfo(f"{_TOP}/rclone")
        program.external_attr = (stat.S_IFREG | 0o755) << 16
        archive.writestr(program, b"#!/bin/sh\n")
        archive.writestr(f"{_TOP}/README.txt", b"licence")
    return buffer.getvalue()


def _download(archive: bytes, extension: str = "zip") -> Download:
    return Download(
        f"https://example.invalid/{_TOP}.{extension}",
        hashlib.sha256(archive).hexdigest(),
        PurePosixPath(_TOP),
    )


class _Server:
    """A fake server that counts its downloads and reaches no network."""

    def __init__(self, archive: bytes) -> None:
        self.archive = archive
        self.calls = 0

    def __call__(self, url: str) -> bytes:
        assert url.startswith("https://")
        self.calls += 1
        return self.archive


def test_a_zip_part_lands_in_its_folder(tmp_path: Path) -> None:
    archive = _zip_with_program()

    folder = fetch(Part.RCLONE, _download(archive), tmp_path, _Server(archive))

    assert folder == tmp_path / "rclone"
    assert (folder / "README.txt").read_bytes() == b"licence"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps no executable bit in a mode")
def test_a_zip_part_keeps_its_program_executable(tmp_path: Path) -> None:
    archive = _zip_with_program()

    folder = fetch(Part.RCLONE, _download(archive), tmp_path, _Server(archive))

    assert (folder / "rclone").stat().st_mode & stat.S_IXUSR


def test_a_second_fetch_of_the_same_pinned_archive_downloads_nothing(tmp_path: Path) -> None:
    archive = _zip_with_program()
    server = _Server(archive)
    fetch(Part.RCLONE, _download(archive), tmp_path, server)

    fetch(Part.RCLONE, _download(archive), tmp_path, server)

    assert server.calls == 1


def test_an_archive_with_another_digest_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    pinned = _download(_zip_with_program())
    changed = _Server(b"another file")

    with pytest.raises(DigestMismatchError):
        fetch(Part.RCLONE, pinned, tmp_path, changed)

    assert not list(tmp_path.iterdir())


def test_a_tar_part_unpacks_its_top_folder(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        member = tarfile.TarInfo(f"{_TOP}/lib/libavcodec.so")
        archive.addfile(member, io.BytesIO(b""))
    content = buffer.getvalue()

    folder = fetch(Part.FFMPEG, _download(content, "tar.xz"), tmp_path, _Server(content))

    assert (folder / "lib" / "libavcodec.so").is_file()


def test_a_tar_member_that_leaves_the_folder_is_refused(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        archive.addfile(tarfile.TarInfo("../outside"), io.BytesIO(b""))
    content = buffer.getvalue()

    with pytest.raises(tarfile.OutsideDestinationError):
        fetch(Part.FFMPEG, _download(content, "tar.xz"), tmp_path / "parts", _Server(content))

    assert not (tmp_path / "outside").exists()


def test_a_zip_member_that_leaves_the_folder_is_refused(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../outside", b"")
    content = buffer.getvalue()

    with pytest.raises(ValueError, match="leaves the archive's folder"):
        fetch(Part.RCLONE, _download(content), tmp_path / "parts", _Server(content))

    assert not (tmp_path / "outside").exists()


def test_every_pinned_download_is_https_with_a_sha256_and_names_its_top_folder() -> None:
    for download in DOWNLOADS.values():
        assert download.url.startswith("https://")
        assert re.fullmatch("[0-9a-f]{64}", download.sha256)
        assert str(download.folder) in download.url


def test_the_node_and_both_windows_and_linux_have_rclone_and_ffmpeg() -> None:
    for system in (System.LINUX, System.WINDOWS):
        for part in (Part.RCLONE, Part.FFMPEG):
            assert download_of(part, system, Machine.X64).url


def test_apple_silicon_has_rclone_and_the_signed_ffmpeg_source() -> None:
    source = download_of(Part.FFMPEG_SOURCE, System.MACOS, Machine.ARM64)

    assert download_of(Part.RCLONE, System.MACOS, Machine.ARM64).url
    assert source.url == "https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz"
    assert source.folder == PurePosixPath("ffmpeg-9.0.2")


def test_every_ffmpeg_build_is_a_months_last_build_which_the_project_keeps() -> None:
    builds = {
        download.url.split("/")[-2]
        for (part, _, _), download in DOWNLOADS.items()
        if part is Part.FFMPEG
    }

    for build in builds:
        found = re.fullmatch(r"autobuild-(\d{4})-(\d{2})-(\d{2})-\d{2}-\d{2}", build)
        assert found, build
        year, month, day = (int(number) for number in found.groups())
        assert day == calendar.monthrange(year, month)[1], build


def test_only_apple_silicon_builds_ffmpeg_from_its_source() -> None:
    platforms = {
        (system, machine) for part, system, machine in DOWNLOADS if part is Part.FFMPEG_SOURCE
    }

    assert platforms == {(System.MACOS, Machine.ARM64)}


def test_a_platform_without_a_pinned_ffmpeg_is_named_in_the_refusal() -> None:
    with pytest.raises(UnknownPlatformError, match="ffmpeg archive is pinned for mac on arm64"):
        download_of(Part.FFMPEG, System.MACOS, Machine.ARM64)


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("Linux", "x86_64", (System.LINUX, Machine.X64)),
        ("Linux", "aarch64", (System.LINUX, Machine.ARM64)),
        ("Darwin", "arm64", (System.MACOS, Machine.ARM64)),
        ("Windows", "AMD64", (System.WINDOWS, Machine.X64)),
    ],
)
def test_python_names_of_the_platform_become_electron_builder_names(
    system: str, machine: str, expected: tuple[System, Machine]
) -> None:
    assert this_platform(system, machine) == expected


def test_a_platform_that_pacha_does_not_build_on_is_refused() -> None:
    with pytest.raises(UnknownPlatformError):
        this_platform("FreeBSD", "x86_64")


def test_a_command_line_without_a_known_part_and_a_folder_fails_with_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ffprobe", str(tmp_path)]) == 2
    assert main(["rclone"]) == 2
    assert "{rclone,ffmpeg,ffmpeg-source}" in capsys.readouterr().err
