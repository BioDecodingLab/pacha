"""The packed core inside the installer's folder, which scripts/installer.sh names.

The core refuses every call without the launch key and answers the right key from the Desktop
shell's file (S9 of D-1061). Its folder carries FFmpeg under the LGPL, no GPL encoder and no
training pack (C49 of D-1075, TC-2), and leaves out the module of Pillow that holds a flaw
(D-1114). The licences of the LGPL libraries travel beside it, and rclone runs beside it
(D-263). The script sets PACHA_PACKED_CORE; the other test runs leave these tests out by their
marker. The same tests run on Linux, Windows and macOS, wherever a version tag builds an
installer (D-1104).
"""

import json
import os
import secrets
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import requests

pytestmark = pytest.mark.installer

_ADDRESS = "/desktop_shell/get_background_task"
# An invented person and task, so the call passes validation and reaches the Desktop shell's
# service, which looks the task up in the shell's file. A module or a data file that PyInstaller
# left out would turn that answer into a server error.
_BODY = {"member": str(uuid.UUID(int=1)), "task": str(uuid.UUID(int=2))}
# The packed core reported its port 9.0 s after its start and stopped in 3.8 s on the node at a
# load average near 114; 60 s keeps a busier node from failing a sound core.
_START_SECONDS = 60
# Windows names a library without the prefix «lib», as in avcodec-63.dll.
_GPL_LIBRARIES = ("x264", "x265", "postproc")
_LIBRARY_SUFFIXES = (".so", ".dylib", ".dll")
_PROGRAM_SUFFIX = ".exe" if sys.platform == "win32" else ""
_TRAINING_PACK = ("torch", "torchvision", "onnx", "onnxscript")
# installer/core.spec leaves setuptools out, since the packages that it carries inside it are no
# packages of their own and no licence check reads them.
_BUILD_TOOLS = ("setuptools", "pkg_resources", "_distutils_hack")


@dataclass(frozen=True, slots=True)
class _StartedCore:
    port: int
    key: str


@pytest.fixture
def packed_core() -> Path:
    named = os.environ.get("PACHA_PACKED_CORE", "")
    if not named:
        pytest.skip("scripts/installer.sh names the packed core in PACHA_PACKED_CORE")
    program = Path(named)
    assert program.is_file(), f"{program} is not the packed core"
    return program


@pytest.fixture
def started_core(packed_core: Path, tmp_path: Path) -> Iterator[_StartedCore]:
    key = secrets.token_urlsafe(32)
    environment = {**os.environ, "PACHA_DATA_DIR": str(tmp_path / "core")}
    with subprocess.Popen(  # noqa: S603  # the packed core that the script built, no shell.
        [str(packed_core)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=environment,
    ) as core:
        assert core.stdin is not None
        assert core.stdout is not None
        core.stdin.write(f"{key}\n")
        core.stdin.flush()
        port = int(json.loads(core.stdout.readline())["port"])
        yield _StartedCore(port, key)
        core.stdin.close()
        assert core.wait(timeout=_START_SECONDS) == 0


def _call(core: _StartedCore, headers: dict[str, str]) -> requests.Response:
    return requests.post(
        f"http://127.0.0.1:{core.port}{_ADDRESS}",
        json=_BODY,
        headers=headers,
        timeout=_START_SECONDS,
    )


def test_the_packed_core_refuses_a_call_without_the_launch_key(started_core: _StartedCore) -> None:
    refused = _call(started_core, {})

    assert refused.status_code == 401
    assert started_core.key not in refused.text


def test_the_packed_core_refuses_a_wrong_key_and_answers_the_launch_key(
    started_core: _StartedCore,
) -> None:
    wrong = _call(started_core, {"Authorization": f"Bearer {secrets.token_urlsafe(32)}"})
    right = _call(started_core, {"Authorization": f"Bearer {started_core.key}"})

    assert wrong.status_code == 401
    assert (right.status_code, right.json()) == (404, {"exception": "UnknownIdentifier"})


def test_the_packed_core_carries_no_gpl_library_no_training_pack_and_no_build_tool(
    packed_core: Path,
) -> None:
    names = [path.name for path in packed_core.parent.rglob("*")]

    assert not [name for name in names if name.removeprefix("lib").startswith(_GPL_LIBRARIES)]
    assert not [name for name in names if name in _TRAINING_PACK + _BUILD_TOOLS]


def test_the_packed_core_leaves_out_the_flawed_module_of_pillow(packed_core: Path) -> None:
    """The entry of Pillow's flaw in audit-exceptions.json says that PACHA never reaches it."""
    names = [path.name for path in packed_core.parent.rglob("*")]

    # Pillow's main module shows that the search reads the folder that would hold the other one.
    assert [name for name in names if name.startswith("_imaging.")]
    assert not [name for name in names if name.startswith("_imagingmath")]


def test_the_ffmpeg_that_the_core_carries_is_built_under_the_lgpl(packed_core: Path) -> None:
    codecs = [
        path
        for path in packed_core.parent.rglob("*avcodec*")
        if path.is_file() and any(suffix in path.suffixes for suffix in _LIBRARY_SUFFIXES)
    ]
    assert codecs

    for codec in codecs:
        library = codec.read_bytes()
        # FFmpeg keeps its licence and its configure line as texts inside the library.
        assert b"LGPL version 3 or later" in library
        for option in (b"--enable-gpl", b"--enable-nonfree", b"--enable-libx264"):
            assert option not in library


def test_the_licences_of_the_lgpl_libraries_travel_with_the_core(packed_core: Path) -> None:
    licences = packed_core.parents[1] / "licences"

    ffmpeg = (licences / "FFmpeg.txt").read_text(encoding="utf-8")
    heif = (licences / "pi-heif" / "LICENSES_bundled.txt").read_text(encoding="utf-8")

    assert "GNU Lesser General Public" in ffmpeg
    assert "Name: libheif" in heif
    assert "Name: libde265" in heif


def test_the_bundled_rclone_runs_beside_the_core(packed_core: Path) -> None:
    rclone = packed_core.parents[1] / "rclone" / f"rclone{_PROGRAM_SUFFIX}"

    version = subprocess.run(  # noqa: S603  # the bundled rclone, no shell.
        [str(rclone), "version"], capture_output=True, text=True, check=True, timeout=60
    )

    assert version.stdout.startswith("rclone v1.76.0")
