"""The check that stands between a downloaded version and its install at the next start (D-592).

The download of a version keeps its signed record beside its package (``RECORD_FILE``). At the
next start the window asks the core which version may install, and the core answers only after it
checks the record's signature and the package's digest once more. A package that somebody
replaced after the download, or a record that another key signed, therefore never reaches the
installer, and the installer takes nothing but what the release key accepted (C50 of D-1075).
"""

import base64
import hashlib
import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.desktop_shell.domain import Version, VersionRecord
from pacha.desktop_shell.errors import UnreadableVersionRecordError
from pacha.desktop_shell.ports import ReleaseKeyPort
from pacha.desktop_shell.releases import RECORD_FILE

_LOG: Final = logging.getLogger(__name__)
_CHUNK: Final = 1 << 20


@dataclass(frozen=True, slots=True)
class ReadyVersion:
    """A downloaded version that passed every check and waits for the next start.

    Attributes:
        version: The version that the signed record names.
        package: The installer's file, inside the version's folder of downloads.
        size: The installer's size in bytes.
        sha512: The installer's SHA-512 in base64, which the update source names to the installer,
            so a file that changes after this check fails the installer's own check.
    """

    version: Version
    package: Path
    size: int
    sha512: str


def find_ready_version(updates: Path, key: ReleaseKeyPort, running: Version) -> ReadyVersion | None:
    """Find the newest downloaded version that the release key accepts and that is newer.

    A folder that fails a check is skipped and logged, so one damaged download never hides an
    older version that checks: the person is better served by version 1.1 than by none while
    version 1.2 downloads again (D-592).

    Args:
        updates: The folder that holds one folder for each downloaded version.
        key: PACHA's release key, which checks the signature of each kept record.
        running: The version of PACHA that runs.

    Returns:
        The version to install, or None when no downloaded version is newer than the running one
        and passes every check.
    """
    for version, folder in sorted(_downloads(updates), key=lambda found: found[0], reverse=True):
        if version <= running:
            continue
        ready = _checked(version, folder, key)
        if ready is not None:
            return ready
    return None


def remove_stale_downloads(
    updates: Path, running: Version, remove: Callable[[Path], None] = shutil.rmtree
) -> None:
    """Delete the downloads that the running version has caught up with.

    A download of the version that runs, or of an older one, serves nothing: its install is done
    or never needed. Keeping it would cost the disk its size, a few hundred megabytes, and the
    next start the time to check it again.

    Args:
        updates: The folder that holds one folder for each downloaded version.
        running: The version of PACHA that runs.
        remove: Deletes a folder with everything in it; a test plugs in a refusal.
    """
    for version, folder in _downloads(updates):
        if version <= running:
            try:
                remove(folder)
            except OSError as failure:
                # A file that another program holds, as an antivirus does on Windows, must not stop
                # PACHA from starting; the next start tries again.
                _LOG.warning(
                    "the download of version %s could not be removed: %s", version, failure
                )


def _downloads(updates: Path) -> list[tuple[Version, Path]]:
    """List the folders of the downloads, each with the version that its name gives."""
    found: list[tuple[Version, Path]] = []
    if updates.is_dir():
        for folder in updates.iterdir():
            # A name that is no version, such as a stray file, is no download of PACHA.
            version = _version_named(folder.name)
            if version is not None and folder.is_dir():
                found.append((version, folder))
    return found


def _version_named(name: str) -> Version | None:
    try:
        return Version.parse(name)
    except ValueError:
        return None


def _checked(version: Version, folder: Path, key: ReleaseKeyPort) -> ReadyVersion | None:
    """Run every check on one version's folder, and log the first that fails."""
    try:
        record = VersionRecord.read((folder / RECORD_FILE).read_bytes())
    except (OSError, UnreadableVersionRecordError) as unreadable:
        _LOG.warning(
            "version %s waits for no install: its record cannot be read: %s", version, unreadable
        )
        return None
    if record.version != version:
        # A record that names another version, moved into this folder, would install the wrong one.
        _LOG.warning(
            "version %s waits for no install: its record names version %s", version, record.version
        )
        return None
    if not key.signature_holds(record.signed_text(), record.signature):
        _LOG.warning("version %s waits for no install: the release key did not sign it", version)
        return None
    package = folder / record.package
    if package.is_symlink() or not package.is_file() or package.stat().st_size != record.size:
        _LOG.warning(
            "version %s waits for no install: its package is missing or has another size", version
        )
        return None
    sha256, sha512 = _digests(package)
    if sha256 != record.digest:
        _LOG.warning(
            "version %s waits for no install: its package is not the one that was signed", version
        )
        return None
    return ReadyVersion(version, package, record.size, sha512)


def _digests(package: Path) -> tuple[str, str]:
    """Read the package once and give its SHA-256 in hexadecimal and its SHA-512 in base64."""
    sha256 = hashlib.sha256()
    sha512 = hashlib.sha512()
    with package.open("rb") as content:
        while chunk := content.read(_CHUNK):
            sha256.update(chunk)
            sha512.update(chunk)
    return sha256.hexdigest(), base64.b64encode(sha512.digest()).decode("ascii")
