"""The packed core inside the installer's folder, which scripts/installer.sh names.

The core refuses every call without the launch key and answers the right key from the Desktop
shell's file (S9 of D-1061). The models worker packed beside the core runs a job sheet, started by
the command that ``worker_command`` gives for that core (C46 of D-1075). Their folder carries
FFmpeg under the LGPL, no GPL encoder and no training pack (C49 of D-1075, TC-2), and leaves out
the module of Pillow that holds a flaw (D-1114). The licences of the LGPL libraries and of
SQLCipher travel beside it, and rclone runs beside it (D-263). It opens the modules' files with
SQLCipher, which it carries (D-880). The script sets PACHA_PACKED_CORE; the other test runs leave
these tests out by their marker. The same tests run on Linux, Windows and macOS, wherever a version
tag builds an installer (D-1104).
"""

import json
import os
import secrets
import subprocess
import sys
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
import requests

from pacha.local_api.data_folder_lock import SET_ASIDE_FOLDER
from pacha.models.adapters import WorkerProcess, worker_command
from pacha.models.worker_messages import Detected, JobKind, JobOutcome, JobSheet, RunSettings
from tests.support.core_lock import core_files_unlocked
from tests.support.detectors import TINY_INPUT, tiny_detector, uniform_photo
from tests.support.export_fakes import plain_request
from tests.support.packed_core import names_gpl_library
from tests.support.publication import SEASON_COORDINATOR, arrange_season_folder
from tests.support.worker import WorkerResults

pytestmark = pytest.mark.installer

_ADDRESS = "/desktop_shell/get_background_task"
# An invented person and task, so the call passes validation and reaches the Desktop shell's
# service, which looks the task up in the shell's file. A module or a data file that PyInstaller
# left out would turn that answer into a server error.
_BODY = {"member": str(uuid.UUID(int=1)), "task": str(uuid.UUID(int=2))}
# The packed core reported its port 9.0 s after its start and stopped in 3.8 s on the node at a
# load average near 114; 60 s keeps a busier node from failing a sound core.
_START_SECONDS = 60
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


@contextmanager
def _running(program: Path, variables: Mapping[str, str]) -> Iterator[_StartedCore]:
    """Start the packed core with the window's variables, and stop it at the end of the block."""
    key = secrets.token_urlsafe(32)
    environment = {**os.environ, **variables}
    with subprocess.Popen(  # noqa: S603  # the packed core that the script built, no shell.
        [str(program)],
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
        try:
            yield _StartedCore(port, key)
        finally:
            # A failed check inside the block must not leave the core running (D-1057).
            core.stdin.close()
            status = core.wait(timeout=_START_SECONDS)
        assert status == 0


@pytest.fixture
def started_core(packed_core: Path, tmp_path: Path) -> Iterator[_StartedCore]:
    with _running(packed_core, {"PACHA_DATA_DIR": str(tmp_path / "core")}) as core:
        yield core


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


def test_the_worker_packed_beside_the_core_runs_a_job_sheet(
    packed_core: Path, tmp_path: Path
) -> None:
    photo = uniform_photo(tmp_path / "white.png", 255)
    weights = [tiny_detector(tmp_path / "tiny.onnx")]
    sheet = JobSheet.create(
        JobKind.INFERENCE,
        str(uuid.UUID(int=3)),
        weights,
        [photo],
        RunSettings(input_size=TINY_INPUT),
    )
    results = WorkerResults(_START_SECONDS)

    with WorkerProcess(results, worker_command(str(packed_core), packed=True)) as worker:
        worker.submit(sheet)
        (end,) = results.wait_for_ends(1)

    assert (end.subject, end.outcome) == (sheet.subject, JobOutcome.FINISHED)
    # The tiny detector always finds boxes on a white photo, so the worker read and scored it.
    (found,) = [message for message in results.messages if isinstance(message, Detected)]
    assert found.medium == photo
    assert found.boxes


def test_the_packed_core_carries_no_gpl_library_no_training_pack_and_no_build_tool(
    packed_core: Path,
) -> None:
    names = [path.name for path in packed_core.parent.rglob("*")]

    assert not [name for name in names if names_gpl_library(name)]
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


def test_the_licences_of_the_libraries_travel_with_the_core(packed_core: Path) -> None:
    licences = packed_core.parents[1] / "licences"

    ffmpeg = (licences / "FFmpeg.txt").read_text(encoding="utf-8")
    heif = (licences / "pi-heif" / "LICENSES_bundled.txt").read_text(encoding="utf-8")
    sqlcipher = (licences / "SQLCipher.txt").read_text(encoding="utf-8")

    assert "GNU Lesser General Public" in ffmpeg
    assert "Name: libheif" in heif
    assert "Name: libde265" in heif
    assert "Redistributions in binary form must reproduce the above copyright" in sqlcipher


def test_the_packed_core_reads_the_locked_files_that_an_export_joins(
    packed_core: Path, tmp_path: Path
) -> None:
    """Show that the installed core can export: it carries SQLCipher and copies into DuckDB.

    The preview of an export answers only when the packed core opens the season's locked files
    with the key of their data folder and hands their tables to DuckDB (D-880, D-1050).
    """
    folder = tmp_path / "core"
    with core_files_unlocked(folder):
        arrange_season_folder(folder)
    body = {
        "coordinator": str(SEASON_COORDINATOR),
        "request": plain_request(tmp_path / "destination").model_dump(mode="json"),
    }

    with _running(packed_core, {"PACHA_DATA_DIR": str(folder)}) as core:
        preview = requests.post(
            f"http://127.0.0.1:{core.port}/publication/get_export_preview",
            json=body,
            headers={"Authorization": f"Bearer {core.key}"},
            timeout=_START_SECONDS,
        )

    assert preview.status_code == 200
    assert preview.json()["packages"]
    assert not (folder / SET_ASIDE_FOLDER).exists()


def test_the_bundled_rclone_runs_beside_the_core(packed_core: Path) -> None:
    rclone = packed_core.parents[1] / "rclone" / f"rclone{_PROGRAM_SUFFIX}"

    version = subprocess.run(  # noqa: S603  # the bundled rclone, no shell.
        [str(rclone), "version"], capture_output=True, text=True, check=True, timeout=60
    )

    assert version.stdout.startswith("rclone v1.76.0")
