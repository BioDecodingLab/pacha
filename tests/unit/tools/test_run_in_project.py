"""Tests of the helper that runs a window or crate tool in the project of each file."""

import shlex
import sys
from pathlib import Path

import pytest

from tools.run_in_project import NoProjectError, group_by_project, main, project_of


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "window" / "src").mkdir(parents=True)
    (tmp_path / "window" / "package.json").write_text("{}")
    (tmp_path / "window" / "src" / "app.ts").write_text("export {};\n")
    (tmp_path / "window" / "vite.config.ts").write_text("export {};\n")
    (tmp_path / "loose.ts").write_text("export {};\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_file_belongs_to_the_nearest_project(repository: Path) -> None:
    assert (
        project_of(Path("window/src/app.ts"), "package.json", repository) == repository / "window"
    )


def test_a_file_outside_every_project_fails(repository: Path) -> None:
    with pytest.raises(NoProjectError, match=r"loose\.ts: no package\.json"):
        project_of(Path("loose.ts"), "package.json", repository)


def test_files_group_by_project_relative_to_it(repository: Path) -> None:
    groups = group_by_project(
        [Path("window/src/app.ts"), Path("window/vite.config.ts")], "package.json", repository
    )

    assert groups == {repository / "window": [Path("src/app.ts"), Path("vite.config.ts")]}


def _python(code: str) -> str:
    # The helper splits a command by the rules of a POSIX shell on every system, and these rules
    # read a backslash as an escape, so a Windows path in the command needs its quotes (D-1119).
    return shlex.join([sys.executable, "-c", code])


def test_files_mode_appends_each_file(repository: Path) -> None:
    record = repository / "seen.txt"
    command = _python(f"import sys; open({str(record)!r}, 'w').write(' '.join(sys.argv[1:]))")

    assert main(["package.json", "files", command, "window/src/app.ts"]) == 0
    assert record.read_text() == str(Path("src", "app.ts"))


def test_project_mode_runs_once_without_files(repository: Path) -> None:
    record = repository / "seen.txt"
    command = _python(
        f"import sys, os; open({str(record)!r}, 'a').write(os.getcwd() + str(sys.argv[1:]))"
    )

    assert (
        main(["package.json", "project", command, "window/src/app.ts", "window/vite.config.ts"])
        == 0
    )
    assert record.read_text() == f"{repository / 'window'}[]"


@pytest.mark.usefixtures("repository")
def test_a_failing_command_fails_the_hook() -> None:
    assert (
        main(["package.json", "project", _python("raise SystemExit(3)"), "window/src/app.ts"]) == 1
    )


def test_a_file_outside_every_project_fails_the_hook(
    repository: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["package.json", "files", _python("pass"), "loose.ts"]) == 1
    assert "no package.json" in capsys.readouterr().out
    assert repository.exists()
