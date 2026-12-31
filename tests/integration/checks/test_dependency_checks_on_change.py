"""Run the six checks of dependencies of scripts/check.sh on throwaway branches and on main.

pip-audit, pip-licenses, npm-audit, npm-licences, cargo-deny and commitlint-packages read only
their inputs: the lock files, the package files, the lists of licences and exceptions, and the
scripts that hold the checks. On a branch that changes none of a check's inputs, the check writes
«skipped» and fails nothing, so a newly published flaw never holds the merge of such a branch
(D-1114). On main, and whenever the base is unknown, all six run in full (D-1119). Each test
arranges a throwaway repository with a main, an origin/main and often a branch. It then runs the
checks' functions, with start and the summary, as check.sh defines them, and stand-ins that log
each tool that a check calls in place of uv, pip-audit, pip-licenses, npm, npx and cargo.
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
LIBRARIES = ("base.sh", "licences.sh", "advisories.sh", "window.sh")
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
PYTHON_CHECKS = ("pip-audit", "pip-licenses")
WINDOW_CHECKS = ("npm-audit", "npm-licences")
# commitlint-packages takes its licence checker and the licence list for tools from the window.
WINDOW_AND_COMMITLINT_CHECKS = (*WINDOW_CHECKS, "commitlint-packages")
EVERY_CHECK = (*PYTHON_CHECKS, *WINDOW_AND_COMMITLINT_CHECKS, "cargo-deny")
# Main holds one invented file per input of the six checks, and a page of docs/ beside them.
MAIN_FILES = (
    "uv.lock",
    "pyproject.toml",
    "audit-exceptions.json",
    "rust/pyproject.toml",
    "rust/Cargo.toml",
    "rust/Cargo.lock",
    "rust/deny.toml",
    "rust/fuzz/Cargo.toml",
    "rust/fuzz/Cargo.lock",
    "rust/fuzz/deny.toml",
    "scripts/check.sh",
    "scripts/install-rust-tools.sh",
    "scripts/lib/advisories.sh",
    "scripts/lib/licences.sh",
    "scripts/lib/window.sh",
    "tools/pip_audit_exceptions.py",
    "tools/npm_audit_exceptions.py",
    "tools/npm_lock.py",
    "tools/npm_registry.py",
    "tools/commitlint/package-lock.json",
    "tools/commitlint/package.json",
    "window/package-lock.json",
    "window/package.json",
    "window/audit-exceptions.json",
    "docs/guide.md",
)
# Each stand-in logs the check that called it and its words, joined by spaces, since
# window_licences joins its own words with «;». `run python -c` prints every text that
# check_licences looks for, since the metadata of some packages names no licence and the check
# reads their licence files instead. A call fails when its words hold the text of FAILING, as the
# printing of an unreadable exceptions file would.
STAND_INS = """
log_call() {
  local IFS=' '
  echo "$CHECK_NAME $*" >>"$TOOL_LOG"
  if [ -n "$FAILING" ] && [[ "$*" == *"$FAILING"* ]]; then return 1; fi
  return 0
}
run() {
  if [ "$1 ${2-}" = "python -c" ]; then printf '%s\n' "${UNNAMED_TEXTS[@]}"; fi
  log_call run "$@"
}
uv() { log_call uv "$@"; }
npm() { log_call npm "$@"; }
npx() { log_call npx "$@"; }
cargo() { log_call cargo "$@"; }
"""
# The tool that each check runs in full; a skipped check never calls it.
FULL_RUN_TOOL = {
    "pip-audit": "run pip-audit",
    "pip-licenses": "run pip-licenses",
    "npm-audit": "npm --prefix window audit",
    "npm-licences": "npx --no-install license-checker-rseidelsohn",
    "commitlint-packages": "npm --prefix tools/commitlint audit --audit-level=high",
    "cargo-deny": "cargo deny --manifest-path rust/Cargo.toml check",
}
# The function of check.sh that runs each check.
CHECK_FUNCTIONS = {
    "pip-audit": "check_audit",
    "pip-licenses": "check_licences",
    "npm-audit": "check_npm_audit",
    "npm-licences": "check_npm_licences",
    "commitlint-packages": "check_commitlint_packages",
    "cargo-deny": "check_cargo_deny",
}
# The command with which each skipped audit prints the record of its exceptions.
RECORD_COMMANDS = {
    "pip-audit": "run python -m tools.pip_audit_exceptions --record audit-exceptions.json",
    "npm-audit": "run python -m tools.npm_audit_exceptions --record window/audit-exceptions.json",
}

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="check.sh runs on the node, under Linux"
)


@dataclass(frozen=True)
class ChecksRun:
    """What one run of the six checks left behind.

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
    """Give the parts of check.sh that the six checks need.

    The parts are the paths of both crates and of commitlint's package, the six arrays of inputs,
    and the functions start, skip_when_unchanged, the six checks and the summary. A path stands on
    a line of its own. An array or a function opens at the first column and closes with a line
    that holds only `)` or `}`.
    """
    names = ("start", "skip_when_unchanged", *CHECK_FUNCTIONS.values(), "summarise_checks")
    parts = re.findall(r"^(?:RUST|FUZZ|COMMITLINT)=\S+$", script, re.MULTILINE)
    for array in (
        "PYTHON_DEPENDENCY_INPUTS",
        "PYTHON_AUDIT_INPUTS",
        "PYTHON_LICENCE_INPUTS",
        "WINDOW_DEPENDENCY_INPUTS",
        "RUST_DEPENDENCY_INPUTS",
        "COMMITLINT_DEPENDENCY_INPUTS",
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

    def run_checks(self, *, failing: str = "") -> ChecksRun:
        """Run the six checks at once as check.sh starts them, then the summary.

        Args:
            failing: Words of the tool calls that fail; without them, every call succeeds.

        Returns:
            The summary's status and lines, each check's status and the tools it called.
        """
        out = self.folder / "out"
        out.mkdir(exist_ok=True)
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
            "FAILING": failing,
            # cargo-deny's queue keeps its lock here, apart from the one that the node's runs share.
            "CARGO_HOME": str(self.folder / "cargo-home"),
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
        pytest.param(
            {"window/package-lock.json": "{}\n"},
            WINDOW_AND_COMMITLINT_CHECKS,
            id="window-lock-file",
        ),
        pytest.param(
            {"window/package.json": "{}\n"},
            WINDOW_AND_COMMITLINT_CHECKS,
            id="window-package-file",
        ),
        pytest.param({"window/audit-exceptions.json": None}, WINDOW_CHECKS, id="exceptions-gone"),
        # pip-audit's filter reads its entries with npm audit's filter.
        pytest.param(
            {"tools/npm_audit_exceptions.py": "x = 1\n"},
            ("pip-audit", *WINDOW_CHECKS),
            id="exceptions-filter",
        ),
        pytest.param({"audit-exceptions.json": None}, ("pip-audit",), id="python-exceptions-gone"),
        pytest.param(
            {"tools/pip_audit_exceptions.py": "x = 1\n"},
            ("pip-audit",),
            id="python-exceptions-filter",
        ),
        pytest.param(
            {"scripts/lib/advisories.sh": "true\n"},
            ("pip-audit", "commitlint-packages", "cargo-deny"),
            id="shared-audits",
        ),
        pytest.param({"tools/npm_lock.py": "x = 1\n"}, WINDOW_CHECKS, id="filter-lock-module"),
        pytest.param(
            {"tools/npm_registry.py": "x = 1\n"}, WINDOW_CHECKS, id="filter-registry-module"
        ),
        pytest.param(
            {"scripts/lib/window.sh": "true\n"}, WINDOW_AND_COMMITLINT_CHECKS, id="window-checks"
        ),
        pytest.param(
            {"tools/commitlint/package.json": "{}\n"},
            ("commitlint-packages",),
            id="commitlint-package-file",
        ),
        pytest.param(
            {"tools/commitlint/package-lock.json": "{}\n"},
            ("commitlint-packages",),
            id="commitlint-lock-file",
        ),
        pytest.param({"rust/Cargo.toml": "[package]\n"}, ("cargo-deny",), id="loops-manifest"),
        pytest.param({"rust/Cargo.lock": "a new lock\n"}, ("cargo-deny",), id="loops-lock-file"),
        pytest.param({"rust/deny.toml": "[bans]\n"}, ("cargo-deny",), id="loops-rules"),
        pytest.param({"rust/fuzz/Cargo.toml": "[package]\n"}, ("cargo-deny",), id="fuzz-manifest"),
        pytest.param(
            {"rust/fuzz/Cargo.lock": "a new lock\n"}, ("cargo-deny",), id="fuzz-lock-file"
        ),
        pytest.param({"rust/fuzz/deny.toml": "[bans]\n"}, ("cargo-deny",), id="fuzz-rules"),
        # The script pins the version of cargo-deny.
        pytest.param(
            {"scripts/install-rust-tools.sh": "true\n"}, ("cargo-deny",), id="cargo-deny-version"
        ),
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


def test_main_runs_all_six_checks_after_a_merge_that_changed_only_docs(tmp_path: Path) -> None:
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


def test_a_branch_without_origin_main_runs_all_six_checks(tmp_path: Path) -> None:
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


@pytest.mark.parametrize("audit", RECORD_COMMANDS)
def test_a_skipped_audit_still_prints_the_record_of_its_exceptions(
    tmp_path: Path, audit: str
) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})

    run = throwaway.run_checks()

    assert run.tools[audit] == [RECORD_COMMANDS[audit]]
    assert run.statuses[audit] == "skipped"


@pytest.mark.parametrize("audit", RECORD_COMMANDS)
def test_a_skipped_audit_that_fails_its_record_fails_the_run(tmp_path: Path, audit: str) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"docs/guide.md": "a new page\n"})

    run = throwaway.run_checks(failing="--record")

    assert run.statuses[audit] == "failed"
    assert run.exit_status == 1


@pytest.mark.parametrize(
    ("failing", "status"),
    [
        pytest.param("pip-audit -r", "passed", id="pip-audit-finds-an-excepted-flaw"),
        pytest.param("tools.pip_audit_exceptions audit-", "failed", id="the-filter-refuses"),
    ],
)
def test_the_filter_alone_gives_the_verdict_of_pip_audit(
    tmp_path: Path, failing: str, status: str
) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"uv.lock": "a new lock\n"})

    run = throwaway.run_checks(failing=failing)

    assert run.statuses["pip-audit"] == status


@pytest.mark.parametrize(
    "failing",
    [
        pytest.param("tools/commitlint audit", id="a-flaw"),
        pytest.param("--start ../tools/commitlint", id="a-licence-off-the-list"),
    ],
)
def test_a_flaw_or_a_licence_of_commitlints_packages_fails_their_check(
    tmp_path: Path, failing: str
) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"tools/commitlint/package-lock.json": "{}\n"})

    run = throwaway.run_checks(failing=failing)

    assert run.statuses["commitlint-packages"] == "failed"


def test_pip_audit_fails_without_an_audit_when_uv_exports_no_list_of_packages(
    tmp_path: Path,
) -> None:
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"uv.lock": "a new lock\n"})

    run = throwaway.run_checks(failing="export --frozen")

    assert run.statuses["pip-audit"] == "failed"
    assert [call.split()[:2] for call in run.tools["pip-audit"]] == [["uv", "export"]]


def test_the_filter_judges_a_new_report_on_every_locked_package_and_never_an_earlier_one(
    tmp_path: Path,
) -> None:
    """pip-audit fails alike on a flaw and on its own failure, which leaves no new report."""
    throwaway = Throwaway(tmp_path)
    throwaway.branch({"uv.lock": "a new lock\n"})
    earlier = tmp_path / "out" / "pip-audit.json"
    earlier.parent.mkdir()
    earlier.write_text("{}", encoding="utf-8")

    run = throwaway.run_checks()

    assert run.tools["pip-audit"] == [
        # Without --all-groups, the audit would leave out the tools of the groups that uv does
        # not install by default, such as mutmut and PyInstaller.
        (
            "uv export --frozen --all-groups --format requirements-txt --no-emit-project"
            f" --no-emit-local --quiet -o {earlier.parent}/requirements.txt"
        ),
        (
            f"run pip-audit -r {earlier.parent}/requirements.txt --disable-pip --require-hashes"
            f" --progress-spinner off --format json --output {earlier}"
        ),
        f"run python -m tools.pip_audit_exceptions audit-exceptions.json {earlier}",
    ]
    assert not earlier.exists()
