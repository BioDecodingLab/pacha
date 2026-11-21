"""Fetch an outside part of the installer: python -m tools.installer_parts PART FOLDER.

The installer carries two programs that PACHA does not build: rclone, its one connection to the
cloud store (D-263), and FFmpeg's libraries under the LGPL, which PyAV reads the clips with
(D-1048). PyAV's wheels on PyPI link libx264 and libx265, which are under the GPL, so
scripts/installer.sh builds PyAV from its source against this FFmpeg instead (TC-2). Each
download is pinned by its SHA-256, so a file that changes on its server stops the build. The
command unpacks the part into FOLDER/<part> and fetches nothing when that folder already holds the
pinned download. A new platform or part takes one row of DOWNLOADS (C13 of D-1066).
"""

import hashlib
import io
import platform
import shutil
import stat
import sys
import tarfile
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final

import requests

_DOWNLOAD_SECONDS: Final = 300
_STAMP: Final = ".pacha-sha256"


class Part(StrEnum):
    """An outside program that the installer carries."""

    RCLONE = "rclone"
    FFMPEG = "ffmpeg"


class System(StrEnum):
    """An operating system, named as electron-builder's macro ${os} names it."""

    LINUX = "linux"
    MACOS = "mac"
    WINDOWS = "win"


class Machine(StrEnum):
    """A processor family, named as electron-builder's macro ${arch} names it."""

    X64 = "x64"
    ARM64 = "arm64"


@dataclass(frozen=True, slots=True)
class Download:
    """One pinned archive of a part.

    Attributes:
        url: The archive's address, which serves it over HTTPS.
        sha256: The archive's SHA-256 in lower-case hexadecimal.
        folder: The archive's top folder, whose content becomes the part's folder.
    """

    url: str
    sha256: str
    folder: PurePosixPath


class UnknownPlatformError(LookupError):
    """No archive of the part is pinned for the system and the processor."""


class DigestMismatchError(ValueError):
    """The archive's SHA-256 differs from the pinned one."""


_RCLONE: Final = "https://github.com/rclone/rclone/releases/download/v1.76.0"
# The dated release of BtbN's builds of FFmpeg 9.0.2, the same build that the test container
# runs. The «lgpl-shared» builds enable no GPL code and give the libraries that PyAV links.
_FFMPEG: Final = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-11-12-39"
)
_FFMPEG_BUILD: Final = "ffmpeg-n9.0.2-49-gc179411bbb"


def _rclone(system: str, digest: str) -> Download:
    name = f"rclone-v1.76.0-{system}"
    return Download(f"{_RCLONE}/{name}.zip", digest, PurePosixPath(name))


def _ffmpeg(system: str, extension: str, digest: str) -> Download:
    name = f"{_FFMPEG_BUILD}-{system}-lgpl-shared-9.0"
    return Download(f"{_FFMPEG}/{name}.{extension}", digest, PurePosixPath(name))


# rclone v1.76.0 dates from 6 November 2026; the digests equal both its SHA256SUMS file and
# GitHub's record of each asset. BtbN builds FFmpeg for Linux and Windows only, so macOS waits for
# the task that builds the three installers on GitHub's machines (D-1104).
DOWNLOADS: Final[Mapping[tuple[Part, System, Machine], Download]] = MappingProxyType(
    {
        (Part.RCLONE, System.LINUX, Machine.X64): _rclone(
            "linux-amd64", "b00f00b3266c3764413afe599d3ec316f6f43b3e0ea8a0bc1d186d2133e46df7"
        ),
        (Part.RCLONE, System.LINUX, Machine.ARM64): _rclone(
            "linux-arm64", "ee169016675e23a69d77240565133ff7dbc9b33d16fa8f7053d4af39f1eaeb78"
        ),
        (Part.RCLONE, System.MACOS, Machine.X64): _rclone(
            "osx-amd64", "4f5835733d52b818340f97b1fc0348a70461534d123363a183ca2b660219595a"
        ),
        (Part.RCLONE, System.MACOS, Machine.ARM64): _rclone(
            "osx-arm64", "e72dc90b70f4947a7b72b61bde4a4fbba5777b2874fb448951ffdde67ebd0ab7"
        ),
        (Part.RCLONE, System.WINDOWS, Machine.X64): _rclone(
            "windows-amd64", "8b4fd2737ade4e70c057ef4a49deb7cffe94b0fb9d7587c189d149823f21a1dc"
        ),
        (Part.FFMPEG, System.LINUX, Machine.X64): _ffmpeg(
            "linux64", "tar.xz", "20d32ef0afe24ac35d439b4bdb8a1a261b641fc36ffea0dd849929ec7d2eb695"
        ),
        (Part.FFMPEG, System.LINUX, Machine.ARM64): _ffmpeg(
            "linuxarm64",
            "tar.xz",
            "abfe726b01ebe23e2e4de542e5e94b3be96e30046a17f7a12c08745c4bb4c773",
        ),
        (Part.FFMPEG, System.WINDOWS, Machine.X64): _ffmpeg(
            "win64", "zip", "4ac2a4a732ee66707ab2a4d7fc135d085e1da691f365cdb2f1b48f8f3816d4d8"
        ),
    }
)

_SYSTEMS: Final = MappingProxyType(
    {"Linux": System.LINUX, "Darwin": System.MACOS, "Windows": System.WINDOWS}
)
_MACHINES: Final = MappingProxyType(
    {"x86_64": Machine.X64, "AMD64": Machine.X64, "arm64": Machine.ARM64, "aarch64": Machine.ARM64}
)

Fetcher = Callable[[str], bytes]
"""Gives the bytes at an address; tests hand in a fake that reaches no network (D-1119)."""


def _fetch_over_https(url: str) -> bytes:
    response = requests.get(url, timeout=_DOWNLOAD_SECONDS)
    response.raise_for_status()
    return response.content


def this_platform(system: str | None = None, machine: str | None = None) -> tuple[System, Machine]:
    """Name the system and the processor that a build runs on.

    Args:
        system: Python's name of the system, as `platform.system` gives it.
        machine: Python's name of the processor, as `platform.machine` gives it.

    Returns:
        The system and the processor, as electron-builder names them.

    Raises:
        UnknownPlatformError: When PACHA builds no installer for that system or processor.
    """
    system = platform.system() if system is None else system
    machine = platform.machine() if machine is None else machine
    if system not in _SYSTEMS or machine not in _MACHINES:
        message = f"PACHA builds no installer on {system} with {machine}"
        raise UnknownPlatformError(message)
    return _SYSTEMS[system], _MACHINES[machine]


def download_of(part: Part, system: System, machine: Machine) -> Download:
    """Find the pinned archive of a part for a platform.

    Args:
        part: The outside program.
        system: The installer's system.
        machine: The installer's processor.

    Returns:
        The pinned archive.

    Raises:
        UnknownPlatformError: When no archive is pinned for that platform.
    """
    found = DOWNLOADS.get((part, system, machine))
    if found is None:
        message = f"no {part} archive is pinned for {system} on {machine}"
        raise UnknownPlatformError(message)
    return found


def _unpack(archive: bytes, url: str, into: Path) -> None:
    # The data filter refuses a member that leaves the folder, a link outside it and any device
    # file, so a damaged archive cannot write beyond the part's folder.
    if url.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(archive)) as unzipped:
            for member in unzipped.infolist():
                target = (into / member.filename).resolve()
                if not target.is_relative_to(into.resolve()):
                    message = f"{member.filename} leaves the archive's folder"
                    raise ValueError(message)
                unzipped.extract(member, into)
                # zipfile drops the permission bits, which rclone's program needs to run.
                mode = (member.external_attr >> 16) & 0o777
                if mode & stat.S_IXUSR:
                    target.chmod(mode)
        return
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:*") as untarred:
        untarred.extractall(into, filter="data")


def fetch(
    part: Part, download: Download, folder: Path, fetcher: Fetcher = _fetch_over_https
) -> Path:
    """Download a part, check its digest and unpack it into FOLDER/<part>, once.

    Args:
        part: The outside program.
        download: Its pinned archive.
        folder: The folder of the installer's parts.
        fetcher: Gives the archive's bytes.

    Returns:
        The part's folder, which holds the content of the archive's top folder.

    Raises:
        DigestMismatchError: When the archive differs from the pinned one; nothing is written.
    """
    destination = folder / part
    stamp = destination / _STAMP
    if stamp.is_file() and stamp.read_text(encoding="utf-8") == download.sha256:
        return destination
    archive = fetcher(download.url)
    digest = hashlib.sha256(archive).hexdigest()
    if digest != download.sha256:
        message = f"{download.url} has SHA-256 {digest}, not the pinned {download.sha256}"
        raise DigestMismatchError(message)
    shutil.rmtree(destination, ignore_errors=True)
    unpacked = folder / f".{part}-unpacking"
    shutil.rmtree(unpacked, ignore_errors=True)
    unpacked.mkdir(parents=True)
    _unpack(archive, download.url, unpacked)
    (unpacked / download.folder).rename(destination)
    shutil.rmtree(unpacked)
    stamp.write_text(download.sha256, encoding="utf-8")
    return destination


def main(arguments: Sequence[str]) -> int:
    """Fetch one part for the computer that runs the build.

    Args:
        arguments: The part's name and the folder of the installer's parts.

    Returns:
        0 once the part's folder holds the pinned download, 2 for a wrong command line.
    """
    if len(arguments) != 2 or arguments[0] not in tuple(Part):  # noqa: PLR2004  # a part and a folder.
        sys.stderr.write("usage: python -m tools.installer_parts {rclone,ffmpeg} FOLDER\n")
        return 2
    part = Part(arguments[0])
    system, machine = this_platform()
    folder = fetch(part, download_of(part, system, machine), Path(arguments[1]))
    print(folder)  # noqa: T201  # scripts/installer.sh reads the folder's path.
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
