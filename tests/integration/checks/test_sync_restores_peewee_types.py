"""Tests that scripts/check.sh and scripts/nightly.sh leave Peewee's own types installed.

Until 22 December 2026 the lock file held types-peewee, which installs the same file as Peewee,
`peewee-stubs/__init__.pyi`. When uv takes types-peewee out of an environment, it deletes that
file, and a second sync does not bring it back, so mypy finds no types of Peewee there (D-1105).

Each test runs the script's own `uv sync` command with the real uv, in an invented project whose
two wheels carry the names of the real packages and share the same file. uv reads the wheels from
the test's folder, so no test reaches the network.
"""

import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
UV = shutil.which("uv") or "uv"
# Each script installs the locked packages from one line and writes uv's output into a log.
_SYNC = re.compile(r"^if ! uv (?P<arguments>sync .+?) >", re.MULTILINE)
_TYPES = "peewee-stubs/__init__.pyi"
_OWN_TYPES = "# The types that Peewee ships.\n"
_OTHER_TYPES = "# The types that types-peewee ships.\n"

# `types_of_peewee` looks for the types in lib/python*/site-packages of the environment. Windows
# keeps its packages in Lib/site-packages, so there these tests would find no file (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="the program runs scripts/check.sh and scripts/nightly.sh only on the node, on Linux",
)


@dataclass(frozen=True)
class Project:
    """An invented project that locks Peewee, with or without types-peewee beside it.

    Attributes:
        folder: The project's folder, which holds its two wheels and its environment.
    """

    folder: Path

    def lock(self, *development: str) -> None:
        """Lock Peewee and the given development packages, as a commit of the project does."""
        (self.folder / "pyproject.toml").write_text(
            '[project]\nname = "invented"\nversion = "1.0"\nrequires-python = ">=3.12"\n'
            'dependencies = ["peewee"]\n'
            f"[dependency-groups]\ndev = {list(development)}\n"
            '[tool.uv]\nno-index = true\nfind-links = ["wheels"]\n',
            encoding="utf-8",
        )
        self.uv("lock")

    def uv(self, *arguments: str) -> None:
        """Run uv in the project, apart from the settings and the cache of the run around it."""
        subprocess.run(  # noqa: S603  # the test runs uv on its own project.
            [UV, *arguments],
            cwd=self.folder,
            env={
                "HOME": str(self.folder),
                "UV_CACHE_DIR": str(self.folder / "cache"),
                "UV_PYTHON": sys.executable,
            },
            check=True,
            timeout=60,
        )

    def types_of_peewee(self) -> list[str]:
        """Give the text of each file of Peewee's types in the environment, one or none."""
        return [
            file.read_text(encoding="utf-8")
            for file in (self.folder / ".venv").glob(f"lib/python*/site-packages/{_TYPES}")
        ]


def _write_wheel(folder: Path, name: str, files: dict[str, str]) -> None:
    """Write a wheel of version 1.0 that installs the given texts by their paths."""
    metadata = f"{name}-1.0.dist-info"
    content = {
        **files,
        f"{metadata}/METADATA": f"Metadata-Version: 2.4\nName: {name}\nVersion: 1.0\n",
        f"{metadata}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    record = "".join(f"{path},,\n" for path in [*content, f"{metadata}/RECORD"])
    with zipfile.ZipFile(folder / f"{name}-1.0-py3-none-any.whl", "w") as wheel:
        for path, text in {**content, f"{metadata}/RECORD": record}.items():
            wheel.writestr(path, text)


@pytest.fixture
def project(tmp_path: Path) -> Project:
    """Give a project whose wheels of Peewee and types-peewee install the same file."""
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    _write_wheel(wheels, "peewee", {"peewee.py": "", _TYPES: _OWN_TYPES})
    _write_wheel(wheels, "types_peewee", {_TYPES: _OTHER_TYPES})
    return Project(tmp_path)


def _sync_of(script: str) -> list[str]:
    """Give the arguments of the one uv command with which a script installs the packages."""
    (arguments,) = _SYNC.findall((SCRIPTS / script).read_text(encoding="utf-8"))
    return shlex.split(arguments)


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_a_new_environment_holds_peewees_own_types(project: Project, script: str) -> None:
    project.lock()

    project.uv(*_sync_of(script))

    assert project.types_of_peewee() == [_OWN_TYPES]


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_an_environment_that_loses_types_peewee_keeps_peewees_own_types(
    project: Project, script: str
) -> None:
    project.lock("types-peewee")
    project.uv("sync", "--frozen")
    project.lock()

    project.uv(*_sync_of(script))

    assert project.types_of_peewee() == [_OWN_TYPES]


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_an_environment_that_a_plain_sync_left_without_types_gets_them_back(
    project: Project, script: str
) -> None:
    project.lock("types-peewee")
    project.uv("sync", "--frozen")
    project.lock()
    project.uv("sync", "--frozen")
    # The plain sync deleted the shared file; without this loss, the test would prove nothing.
    assert project.types_of_peewee() == []

    project.uv(*_sync_of(script))

    assert project.types_of_peewee() == [_OWN_TYPES]
