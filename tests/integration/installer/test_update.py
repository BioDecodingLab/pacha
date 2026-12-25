"""The installed PACHA updates itself at its next start, and keeps its data and its key (D-592).

scripts/installer.sh builds two installers of the branch's code, versions 0.1.0 and 0.1.1, with a
throwaway release key in place of the repository's, and names them in the variables below. Each
test installs version 0.1.0 into a folder of its own, leaves what the download of version 0.1.1
leaves in its data folder, and starts PACHA, as a person does the next time she opens it. The
installed window asks the packed core which downloaded version may install, and installs the
version that the release key signed before it opens a window or starts the core for work. The
other test runs leave these tests out by their marker, and they skip when the script names no
installers. The same tests run on Linux, Windows and macOS, wherever a version tag builds an
installer (D-1104).
"""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.desktop_shell.releases import RECORD_FILE
from pacha.media import tables as media
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from tests.support.core_lock import core_files_unlocked
from tests.support.module_files import ModuleFiles
from tests.support.releases import InventedReleaseKey, release

pytestmark = pytest.mark.installer

_OLD_START: Final = "PACHA 0.1 starts its core"
_NEW_START: Final = "PACHA 0.1.1 starts its core"
# A window starts in a few seconds on a developer's machine and in tens of seconds on the node at a
# load near 110, where the AppImage also unpacks itself; the install adds a second start.
_UPDATE_SECONDS: Final = 240
# A PACHA that installs nothing starts its core and writes its line within this time.
_START_SECONDS: Final = 120
_KEY_ROW: Final = {
    "id": "00000000-0000-4000-8000-0000000000c3",
    "person": "00000000-0000-4000-8000-0000000000a1",
    "computer": "00000000-0000-4000-8000-0000000000b2",
    "computer_key": "ab" * 32,
    "revoked": 0,
}


def _run(
    command: list[str], *, check: bool = True, timeout: int | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run a program of the system or of the installer that the script built, with no shell."""
    return subprocess.run(  # noqa: S603  # The arguments are the test's own paths and programs.
        command, check=check, timeout=timeout, capture_output=True
    )


def _powershell(script: str, *, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    """Run a script of Windows PowerShell, without the profile of the account."""
    return _run(["powershell", "-NoProfile", "-Command", script], check=check)


def _quoted(text: str) -> str:
    """Write a text as a PowerShell string that expands nothing inside it."""
    return "'" + text.replace("'", "''") + "'"


def _set_for_the_account(name: str, value: str) -> None:
    """Set a variable of the Windows account; an empty value removes the variable."""
    _powershell(f"[Environment]::SetEnvironmentVariable({_quoted(name)}, {_quoted(value)}, 'User')")


@contextmanager
def _in_the_account_s_environment(name: str, value: str) -> Iterator[None]:
    """Hold a variable in the Windows account's environment for the block, then its earlier value.

    The NSIS installer asks Explorer to start the new version, so that version gets Explorer's
    environment instead of the test's. .NET's documentation says that File Explorer receives a
    variable of the account, and that the programs which Explorer starts inherit it. On Linux and
    macOS the old PACHA starts the new one and hands on its environment, so the block changes
    nothing there. PACHA needs no change: an installed PACHA has no such variable, so both of its
    versions find the same data folder (D-1114).
    """
    # The body sits inside the check, because mypy reports the lines after an early return as
    # unreachable on Linux and macOS.
    if sys.platform == "win32":
        read = _powershell(f"[Environment]::GetEnvironmentVariable({_quoted(name)}, 'User')")
        # PowerShell writes its output in the OEM code page of the system.
        earlier = read.stdout.decode("oem").rstrip("\r\n")
        _set_for_the_account(name, value)
        try:
            yield
        finally:
            _set_for_the_account(name, earlier)
    else:
        yield


@dataclass(frozen=True, slots=True)
class _Installers:
    """What scripts/installer.sh built for the update test."""

    system: str
    old: Path
    new: Path
    seed: bytes


@pytest.fixture
def installers() -> _Installers:
    names = [
        os.environ.get(name, "")
        for name in (
            "PACHA_UPDATE_SYSTEM",
            "PACHA_UPDATE_FROM",
            "PACHA_UPDATE_TO",
            "PACHA_UPDATE_SEED",
        )
    ]
    if not all(names):
        pytest.skip("scripts/installer.sh names the two installers of the update test")
    system, old, new, seed = names
    return _Installers(
        system,
        Path(old),
        Path(new),
        bytes.fromhex(Path(seed).read_text(encoding="ascii")),
    )


@dataclass(frozen=True, slots=True)
class _Installed:
    """Version 0.1.0 installed into a folder of the test's own."""

    folder: Path
    data: Path
    temporary: Path
    launch: list[str]
    environment: dict[str, str]

    @property
    def core(self) -> Path:
        """The folder in which the core keeps its files."""
        return self.data / "core"

    @property
    def output(self) -> Path:
        """The file that holds what the window wrote on its standard output and error."""
        return self.folder.parent / "pacha.out"

    @property
    def log(self) -> str:
        """The core's log, or nothing before a core wrote it."""
        file = self.core / "pacha.log"
        return file.read_text(encoding="utf-8") if file.is_file() else ""


def _install_linux(installers: _Installers, folder: Path) -> list[str]:
    # An AppImage runs where it lies, so the test copies it to its folder.
    app = folder / installers.old.name
    shutil.copy2(installers.old, app)
    app.chmod(0o755)
    return [str(app)]


def _install_windows(installers: _Installers, folder: Path) -> list[str]:
    # NSIS reads /D only as the last option and without quotes (C46 of D-1075).
    _run([str(installers.old), "/S", f"/D={folder}"], timeout=_UPDATE_SECONDS)
    return [str(folder / "PACHA.exe")]


def _install_macos(installers: _Installers, folder: Path) -> list[str]:
    mount = Path(tempfile.mkdtemp(prefix="pacha-image-"))
    _run(
        [
            "hdiutil",
            "attach",
            "-nobrowse",
            "-readonly",
            "-mountpoint",
            str(mount),
            str(installers.old),
        ]
    )
    try:
        # ditto keeps the app's signature, links and permissions, as a person's drag does.
        _run(["ditto", str(mount / "PACHA.app"), str(folder / "PACHA.app")])
    finally:
        _run(["hdiutil", "detach", str(mount)], check=False)
    return [str(folder / "PACHA.app" / "Contents" / "MacOS" / "PACHA")]


# One row for each system that PACHA builds an installer for (D-1104): a new system is one row.
_INSTALLERS: Final[dict[str, Callable[[_Installers, Path], list[str]]]] = {
    "linux": _install_linux,
    "win": _install_windows,
    "mac": _install_macos,
}


def _stop_everything_under(root: Path) -> None:
    """End every process that runs from the test's folder, the new PACHA that the old one started.

    The old PACHA starts the new one detached, so no handle names it; the folder does.
    """
    if sys.platform == "win32":
        script = (
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '"
            + str(root)
            + "\\*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
        )
        _powershell(script, check=False)
    else:
        _run(["pkill", "-f", "--", str(root)], check=False)


@pytest.fixture
def installed(installers: _Installers) -> Iterator[_Installed]:
    """Install version 0.1.0 into a folder of its own, with a data folder of its own."""
    if installers.system not in _INSTALLERS:
        pytest.fail(f"the update test has no installer for {installers.system}")
    # A socket path may hold at most 107 bytes on Linux and 103 on macOS, and Chromium keeps its
    # single-instance socket in the temporary folder, so the folder sits directly under /tmp.
    parent = None if sys.platform == "win32" else "/tmp"  # noqa: S108  # a short path, as the comment says.
    root = Path(tempfile.mkdtemp(prefix="pacha-update-", dir=parent))
    if sys.platform == "win32":
        # The temporary folder of a GitHub runner is a short 8.3 path, such as
        # C:\Users\RUNNER~1, while Explorer may start the new version under the long one.
        # _stop_everything_under compares paths as text, so it needs the long path. macOS keeps
        # the short one, since resolve() lengthens its socket path.
        root = root.resolve()
    folder = root / "app"
    folder.mkdir()
    data = root / "data"
    temporary = root / "tmp"
    temporary.mkdir()
    try:
        with _in_the_account_s_environment("PACHA_DATA_DIR", str(data)):
            launch = _INSTALLERS[installers.system](installers, folder)
            environment = {
                **os.environ,
                "PACHA_DATA_DIR": str(data),
                # Without FUSE, as on the node, an AppImage unpacks itself and runs from there.
                "APPIMAGE_EXTRACT_AND_RUN": "1",
                "TMPDIR": str(temporary),
                "XDG_CACHE_HOME": str(root / "cache"),
                # Ubuntu 24.04 and the node's container refuse Chromium's sandbox to a program
                # that runs from a folder of the person's own. The new PACHA starts without
                # arguments, so the setting travels in the environment.
                "ELECTRON_DISABLE_SANDBOX": "1",
            }
            yield _Installed(folder, data, temporary, launch, environment)
    finally:
        _stop_everything_under(root)
        # Windows may hold a file of a program that just ended for a moment.
        shutil.rmtree(root, ignore_errors=True)


def _leave_the_download(
    installers: _Installers, installed: _Installed, *, sign: bool = True
) -> Path:
    """Leave in the data folder what the download of version 0.1.1 leaves: package and record."""
    package = installers.new.read_bytes()
    folder = installed.core / "updates" / "0.1.1"
    folder.mkdir(parents=True)
    made = release(
        "0.1.1",
        store_needs="0.1",
        package=package,
        package_name=installers.new.name,
        signed_by=InventedReleaseKey(installers.seed),
    )
    record = made.record if sign else replace(made.record, signature=b"\0" * 64)
    (folder / installers.new.name).write_bytes(package)
    (folder / RECORD_FILE).write_bytes(record.file())
    return folder


def _seed_the_data(installed: _Installed) -> None:
    """Give the data folder invented rows: the computer's key, and a row of a file to rebuild."""
    installed.core.mkdir(parents=True, exist_ok=True)
    with core_files_unlocked(installed.core):
        files = ModuleFiles(installed.core)
        files.arrange(Module.SYNCHRONISATION, "computer_key", _KEY_ROW)
        files.arrange(Module.MEDIA, "brought_photo", {"id": "invented-photo"})
    # A file of an older version stands for a module whose tables changed in the new version.
    with _opened(installed, Module.MEDIA) as connection:
        connection.execute(f"PRAGMA user_version = {media.TABLES.version - 1}")
        connection.commit()


@contextmanager
def _opened(installed: _Installed, module: Module) -> Iterator[sqlite3.Connection]:
    """Open a module's file with the key that the installed core keeps for its data folder.

    The connection may write, since the core ended without a checkpoint and a read recovers the
    log.
    """
    with (
        core_files_unlocked(installed.core),
        closing(open_file(own_file_path(installed.core, module))) as connection,
    ):
        yield connection


def _rows(installed: _Installed, module: Module, table: str) -> list[tuple[object, ...]]:
    with _opened(installed, module) as connection:
        query = f'SELECT * FROM "{table}"'  # noqa: S608  # The test names the table.
        return connection.execute(query).fetchall()


def _media_file_is_current(installed: _Installed) -> bool:
    """Tell whether the media file carries the tables of the running version."""
    try:
        return _user_version(installed, Module.MEDIA) == media.TABLES.version
    except sqlcipher.OperationalError:
        # The core holds its write lock while it rebuilds, so a read may have to try again.
        return False


def _user_version(installed: _Installed, module: Module) -> int:
    with _opened(installed, module) as connection:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])


@contextmanager
def _started(installed: _Installed) -> Iterator[subprocess.Popen[bytes]]:
    """Start the installed PACHA, as a person opens it, and end it at the block's end."""
    with installed.output.open("wb") as output:
        process = subprocess.Popen(  # noqa: S603  # the installed program, no shell.
            installed.launch, env=installed.environment, stdout=output, stderr=subprocess.STDOUT
        )
        try:
            yield process
        finally:
            _stop_everything_under(installed.folder.parent)
            process.wait(timeout=_START_SECONDS)


def _wait_for(
    condition: Callable[[], bool], seconds: int, what: str, installed: _Installed
) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(1)
    output = installed.output.read_text(encoding="utf-8", errors="replace")
    pytest.fail(
        f"{what} did not happen within {seconds} s.\n"
        f"The core's log ends: {installed.log[-1500:]}\n"
        f"The window's output ends: {output[-3000:]}"
    )


def test_a_checked_version_installs_at_the_next_start_and_the_data_and_the_key_stay(
    installers: _Installers, installed: _Installed
) -> None:
    _seed_the_data(installed)
    _leave_the_download(installers, installed)

    with _started(installed):
        _wait_for(
            lambda: _NEW_START in installed.log,
            _UPDATE_SECONDS,
            "version 0.1.1 starting",
            installed,
        )
        # The core logs its start before it opens its module files, so the test waits for the
        # rebuild to commit. It runs in one transaction with the new table version.
        _wait_for(
            lambda: _media_file_is_current(installed),
            _START_SECONDS,
            "the rebuild of the media file",
            installed,
        )

    # The old version never started its core for work: it installed the new one first.
    assert _OLD_START not in installed.log
    # The new version found its own download and removed it, since it needs no install.
    assert not (installed.core / "updates" / "0.1.1").exists()
    # The computer's key stays, and so does every row of a module whose tables did not change.
    assert _rows(installed, Module.SYNCHRONISATION, "computer_key") == [
        tuple(
            _KEY_ROW[column] for column in ("id", "person", "computer", "computer_key", "revoked")
        )
    ]
    # The file of the module whose tables changed is rebuilt from the record files, and only it
    # (S2 of D-1061): here the record files are none, so the rebuilt file is empty.
    assert _rows(installed, Module.MEDIA, "brought_photo") == []
    assert _user_version(installed, Module.MEDIA) == media.TABLES.version


def test_a_package_that_changed_after_its_download_is_not_installed(
    installers: _Installers, installed: _Installed
) -> None:
    folder = _leave_the_download(installers, installed)
    package = folder / installers.new.name
    content = bytearray(package.read_bytes())
    # One changed byte keeps the size, so only the digest tells the difference.
    content[len(content) // 2] ^= 0xFF
    package.write_bytes(bytes(content))

    with _started(installed):
        _wait_for(
            lambda: _OLD_START in installed.log, _START_SECONDS, "version 0.1 starting", installed
        )

    # The core of the old version started, and nothing of the new one ran.
    assert _NEW_START not in installed.log
    assert "is not the one that was signed" in installed.log


def test_a_version_without_a_valid_signature_is_not_installed(
    installers: _Installers, installed: _Installed
) -> None:
    _leave_the_download(installers, installed, sign=False)

    with _started(installed):
        _wait_for(
            lambda: _OLD_START in installed.log, _START_SECONDS, "version 0.1 starting", installed
        )

    assert _NEW_START not in installed.log
    assert "the release key did not sign it" in installed.log
