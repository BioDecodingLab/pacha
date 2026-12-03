"""Run the four checks of dependencies of scripts/check.sh on throwaway branches and on main.

pip-audit, pip-licenses, npm-audit and npm-licences read only their inputs: the lock files,
the package files, the lists of licences and exceptions, and the scripts that hold the checks.
On a branch that changes none of a check's inputs, the check writes «skipped» and fails
nothing; on main, and whenever the base is unknown, all four run in full (D-1119). Each test
arranges a throwaway repository with a main, an origin/main and often a branch. It then runs the
checks' functions, with start and the summary, as check.sh defines them, and stand-ins that log
each tool that a check calls in place of uv, pip-audit, pip-licenses, npm and npx.
"""

import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
LIBRARIES = ("base.sh", "licences.sh", "window.sh")
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
PYTHON_CHECKS = ("pip-audit", "pip-licenses")
WINDOW_CHECKS = ("npm-audit", "npm-licences")
EVERY_CHECK = PYTHON_CHECKS + WINDOW_CHECKS
# Main holds one invented file per input of the four checks, and a page of docs/ beside them.
MAIN_FILES = (
    "uv.lock",
    "pyproject.toml",
    "rust/pyproject.toml",
    "scripts/check.sh",
    "scripts/lib/licences.sh",
    "scripts/lib/window.sh",
    "tools/npm_audit_exceptions.py",
    "tools/npm_lock.py",
    "tools/npm_registry.py",
    "window/package-lock.json",
    "window/package.json",
    "window/audit-exceptions.json",
    "docs/guide.md",
)
# Each stand-in logs the check that called it and its words, joined by spaces, since
# window_licences joins its own words with «;». `run python -c` prints the MIT
# text, which check_licences looks for in Peewee's licence file. A RECORD_FAILS of 1 fails the
# printing of the record, as an unreadable exceptions file would.
STAND_INS = """
run() {
  local IFS=' '
  echo "$CHECK_NAME run $*" >>"$TOOL_LOG"
  if [ "$1 ${2-}" = "python -c" ]; then echo "$MIT_TEXT"; fi
  if [ "${4-}" = --record ] && [ "$RECORD_FAILS" = 1 ]; then return 1; fi
  return 0
}
uv() { local IFS=' '; echo "$CHECK_NAME uv $*" >>"$TOOL_LOG"; }
npm() { local IFS=' '; echo "$CHECK_NAME npm $*" >>"$TOOL_LOG"; }
npx() { local IFS=' '; echo "$CHECK_NAME npx $*" >>"$TOOL_LOG"; }
"""
# The tool that each check runs in full; a skipped check never calls it.
FULL_RUN_TOOL = {
    "pip-audit": "run pip-audit",
    "pip-licenses": "run pip-licenses",
    "npm-audit": "npm --prefix window audit",
    "npm-licences": "npx --no-install license-checker-rseidelsohn",
}
# The function of check.sh that runs each check.
CHECK_FUNCTIONS = {
    "pip-audit": "check_audit",
    "pip-licenses": "check_licences",
    "npm-audit": "check_npm_audit",
    "npm-licences": "check_npm_licences",
}
RECORD_COMMAND = "run python -m tools.npm_audit_exceptions --record window/audit-exceptions.json"

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="check.sh runs on the node, under Linux"
)


@dataclass(frozen=True)
class ChecksRun:
    """What one run of the four checks left behind.

    Attributes:
        exit_status: The status of the summary: 0 when no check failed.
        statuses: The first word of each check's status file, by check.
        summary: The lines that the summary printed.
        tools: The words of each tool call, by the check that made it.
    """

    exit_status: int
    statuses: Mapping[str, str]
    summary: list[str]
    tools: Mapping[str, list[str]]

    def ran_in_full(self) -> set[str]:
        """Give the checks that called their own tool."""
        return {
            check
            for check, calls in self.tools.items()
            if any(call.startswith(FULL_RUN_TOOL[check]) for call in calls)
        }


def _definitions(script: str) -> str:
    """Give the parts of check.sh that the four checks need, in the script's order.

    The parts are the functions start, skip_when_unchanged, the four checks and the summary,
    and the three arrays of inputs. Each opens at the first column and closes with a line that
    holds only `}` or `)`.
    """
    names = (
        "start",
        "skip_when_unchanged",
        "check_audit",
        "check_licences",
        "check_npm_audit",
        "check_npm_licences",
        "summarise_checks",
    )
    parts = []
    for array in (
        "PYTHON_DEPENDENCY_INPUTS",
        "PYTHON_LICENCE_INPUTS",
        "WINDOW_DEPENDENCY_INPUTS",
    ):
        found = re.search(rf"^{array}=\(.*?\)$", script, re.MULTILINE | re.DOTALL)
        assert found, f"scripts/check.sh sets no array {array}"
        parts.append(found[0])
    for name in names:
        found = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
        assert found, f"scripts/check.sh defines no function {name}"
        parts.append(found[0])
    return "\n".join(parts)


class Throwaway:
    """A throwaway repository whose main holds MAIN_FILES, with its own git settings."""

    def __init__(self, folder: Path) -> None:
        """Arrange the repository with one commit on main and origin/main at that commit.

        Args:
            folder: The test's own folder, which holds the repository and git's settings.
        """
        self.folder = folder
        self.environment = isolated_git_environment(folder)
        self.repository = folder / "repository"
        self.repository.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.commit({name: f"first text of {name}\n" for name in MAIN_FILES}, "chore: start main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *arguments: str) -> None:
        """Run git in the repository; fail the test when git fails."""
        result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
            [GIT, *arguments],
            cwd=self.repository,
            env=self.environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr

    def commit(self, changes: Mapping[str, str | None], message: str) -> None:
        """Write each file to its text, or delete it at None, and commit every change on disk.

        Args:
            changes: The files to change, by path; a missing folder is made.
            message: The commit's message.
        """
        self.change(changes)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)

    def change(self, changes: Mapping[str, str | None]) -> None:
        """Write each file to its text, or delete it at None, without a commit."""
        for name, text in changes.items():
            path = self.repository / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def branch(self, changes: Mapping[str, str | None]) -> None:
        """Commit a branch from main that writes each file to its text, or deletes it at None."""
        self.git("switch", "--quiet", "--create", "task/one")
        self.commit(changes, "feat: a branch")

    def run_checks(self, *, record_fails: bool = False) -> ChecksRun:
        """Run the four checks at once as check.sh starts them, then the summary.

        Args:
            record_fails: True to fail the printing of the exceptions' record.

        Returns:
            The summary's status and lines, each check's status and the tools it called.
        """
        out = self.folder / "out"
        out.mkdir()
        tool_log = self.folder / "tools.log"
        tool_log.touch()
        sources = [
            f". {shlex.quote(str(CHECK_SCRIPT.parent / 'lib' / name))}" for name in LIBRARIES
        ]
        program = "\n".join(
            [
                *sources,
                f"OUT={shlex.quote(str(out))}",
                "JOBS=6",
                "CHECKS=()",
                "READ_LICENCE=",
                STAND_INS,
                _definitions(CHECK_SCRIPT.read_text(encoding="utf-8")),
                *(f"start {check} {function}" for check, function in CHECK_FUNCTIONS.items()),
                "wait",
                "summarise_checks",
            ]
        )
        environment = dict(self.environment) | {
            "TOOL_LOG": str(tool_log),
            "RECORD_FAILS": "1" if record_fails else "0",
        }
        result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own functions.
            [BASH, "-uo", "pipefail", "-c", program],
            cwd=self.repository,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        tools: dict[str, list[str]] = {check: [] for check in EVERY_CHECK}
        for line in tool_log.read_text(encoding="utf-8").splitlines():
            check, call = line.split(" ", 1)
            tools[check].append(call)
        statuses = {
            check: (out / f"{check}.status").read_text(encoding="utf-8").split()[0]
            for check in EVERY_CHECK
        }
        return ChecksRun(result.returncode, statuses, result.stdout.splitlines(), tools)


@pytest.mark.parametrize(
    ("changes", "running"),
    [
        pytest.param({"uv.lock": "a new lock\n"}, PYTHON_CHECKS, id="lock-file"),
        pytest.param({"pyproject.toml": "[tool.ruff]\n"}, PYTHON_CHECKS, id="project-file"),
        pytest.param({"scripts/lib/licences.sh": "MIT\n"}, PYTHON_CHECKS, id="licence-lists"),
        pytest.param(
            {"rust/pyproject.toml": 'license = "BUSL-1.1"\n'},
            ("pip-licenses",),
            id="loops-project-file",
        ),
        pytest.param({"window/package-lock.json": "{}\n"}, WINDOW_CHECKS, id="window-lock-file"),
        pytest.param({"window/package.json": "{}\n"}, WINDOW_CHECKS, id="window-package-file"),
        pytest.param({"window/audit-exceptions.json": None}, WINDOW_CHECKS, id="exceptions-gone"),
        pytest.param(
            {"tools/npm_audit_exceptions.py": "x = 1\n"}, WINDOW_CHECKS, id="exceptions-filter"
        ),
        pytest.param({"tools/npm_lock.py": "x = 1\n"}, WINDOW_CHECKS, id="filter-lock-module"),
        pytest.param(
            {"tools/npm_registry.py": "x = 1\n"}, WINDOW_CHECKS, id="filter-registry-module"
        ),
        pytest.param({"scripts/lib/window.sh": "true\n"}, WINDOW_CHECKS, id="window-checks"),
        pytest.param({"scripts/check.sh": "true\n"}, EVERY_CHECK, id="check-script"),
        pytest.param({"docs/guide.md": "a new page\n"}, (), id="docs-only"),
    ],
)
def test_a_branch_runs_the_checks_whose_inputs_it_changes_and_skips_the_others(
    tmp_path: Path, changes: dict[str, str | None], running: tuple[str, ...]
) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch(changes)

    run = throwaway.run_checks()

    assert run.exit_status == 0
    assert run.ran_in_full() == set(running)
    assert run.statuses == {
        check: "passed" if check in running else "skipped" for check in EVERY_CHECK
    }


def test_main_runs_all_four_checks_after_a_merge_that_changed_only_docs(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.commit({"docs/guide.md": "a new page\n"}, "docs: a merge on main")
    throwaway.git("update-ref", "refs/remotes/origin/main", "HEAD")

    run = throwaway.run_checks()

    assert run.exit_status == 0
    assert run.ran_in_full() == set(EVERY_CHECK)
    assert set(run.statuses.values()) == {"passed"}


def test_a_change_that_is_not_committed_yet_runs_the_checks_of_its_input(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})
    throwaway.change({"uv.lock": "a lock that the agent has not committed\n"})

    run = throwaway.run_checks()

    assert run.ran_in_full() == set(PYTHON_CHECKS)


def test_a_branch_without_origin_main_runs_all_four_checks(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})
    throwaway.git("update-ref", "-d", "refs/remotes/origin/main")

    run = throwaway.run_checks()

    assert run.ran_in_full() == set(EVERY_CHECK)


def test_the_summary_prints_each_skip_with_its_reason_and_passes(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})

    run = throwaway.run_checks()

    assert run.exit_status == 0
    for check in EVERY_CHECK:
        assert re.search(
            rf"^  {check} +skipped +\d+s  the branch changes none of its inputs$",
            "\n".join(run.summary),
            re.MULTILINE,
        ), run.summary


def test_a_skipped_npm_audit_still_prints_the_record_of_the_exceptions(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})

    run = throwaway.run_checks()

    assert run.tools["npm-audit"] == [RECORD_COMMAND]
    assert run.statuses["npm-audit"] == "skipped"


def test_a_skipped_check_that_fails_its_record_fails_the_run(tmp_path: Path) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})

    run = throwaway.run_checks(record_fails=True)

    assert run.statuses["npm-audit"] == "failed"
    assert run.exit_status == 1
