"""Run the check window-tests of scripts/check.sh on throwaway branches and on main.

An own run, whose environment lacks PACHA_CHECK_JOBS, and the check of a pull request, a run of the
program with PACHA_CHECK_KIND=pr, skip the window's tests when the branch changes none of their
inputs. Every other run of the program runs the tests whole, and so does any run on main or
without a known base (D-1114). Each test arranges a throwaway repository and starts the check by
check.sh's own line, with check.sh's own functions and inputs. A stand-in of the browser queue logs
the step that it would start. Each run sets or removes both variables itself, since the run around
the tests may hold them.
"""

import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import pytest

from tests.support.check_scripts import CHECK_SCRIPT, SCRIPTS, functions_of, inputs_of
from tests.support.throwaway_git import Changes, ThrowawayGit

BASH = shutil.which("bash") or "bash"
WINDOW_TEST = "window/src/renderer/Home.test.tsx"
CORE_AND_SCRIPT_INPUTS = (
    "src/pacha/desktop_shell/changes.py",
    "src/pacha/shared_kernel/enumerations.py",
    "src/pacha/synchronisation/act_check.py",
    "src/pacha/synchronisation/arrival_check.py",
    "src/pacha/synchronisation/coordinator_days.py",
    "src/pacha/synchronisation/file_findings.py",
    "scripts/check.sh",
    "scripts/lib/window.sh",
    "scripts/lib/browsers.sh",
)
MAIN_FILES = (WINDOW_TEST, "docs/guide.md", *CORE_AND_SCRIPT_INPUTS)
DOCS_CHANGED: Mapping[str, str] = {"docs/guide.md": "a new page\n"}
# The variables that mark the kind of a run, which the run around the tests may hold.
RUN_VARIABLES = frozenset({"PACHA_CHECK_JOBS", "PACHA_CHECK_KIND"})
# The queue logs the step that it would start, and fails it when QUEUE_FAILS is 1. git fails the
# one command that FAILING_GIT names, such as «ls-files», and runs every other.
STAND_INS = """
in_browser_queue() {
  echo "$*" >>"$QUEUE_LOG"
  [ "$QUEUE_FAILS" != 1 ]
}
git() {
  if [ "$1" = "$FAILING_GIT" ]; then return 128; fi
  command git "$@"
}
"""

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="check.sh runs on the node, under Linux"
)


class Run(Enum):
    """A kind of check run, by the variables that mark it, each with its value."""

    OWN = ()
    PULL_REQUEST = (("PACHA_CHECK_JOBS", "6"), ("PACHA_CHECK_KIND", "pr"))
    MERGE_QUEUE = (("PACHA_CHECK_JOBS", "6"),)


RUNS_THAT_MAY_SKIP = pytest.mark.parametrize(
    "run", [Run.OWN, Run.PULL_REQUEST], ids=lambda r: r.name
)


@dataclass(frozen=True)
class WindowTestsRun:
    """What one run of the check left behind.

    Attributes:
        status: The check's status line, such as «skipped 0 the branch changes none of its inputs».
        steps: Each step that the check started in the browser queue, as its words.
        log: The check's log, which opens with the reason of a run that may skip.
    """

    status: str
    steps: tuple[str, ...]
    log: str

    def ran_whole(self, reason: str) -> bool:
        """Tell whether the check ran the window's tests, once, and passed.

        Args:
            reason: The words that open the check's log, or nothing for a run that never skips.
        """
        first_words = [step.split()[0] for step in self.steps]
        passed = first_words == ["window_tests"] and self.status.startswith("passed ")
        return passed and (self.log.startswith(reason) if reason else not self.log)

    def skipped(self) -> bool:
        """Tell whether the check skipped with its reason and took no turn of the browser queue."""
        reason = "the branch changes none of its inputs"
        status = re.fullmatch(rf"skipped \d+ {reason}", self.status)
        return not self.steps and status is not None and self.log.startswith(f"skipped: {reason}")


def _run_window_tests(
    throwaway: ThrowawayGit, run: Run, *, queue_fails: bool = False, failing_git: str = ""
) -> WindowTestsRun:
    """Start the check as check.sh does, then read what it left behind.

    Args:
        throwaway: The repository in which the check runs.
        run: The kind of run, whose variables the check reads.
        queue_fails: Whether the step fails in the browser queue.
        failing_git: The git command that fails, such as «ls-files», or nothing.

    Returns:
        The check's status, the steps that it started and its log.
    """
    out, queue_log = throwaway.folder / "out", throwaway.folder / "queue.log"
    out.mkdir()
    queue_log.touch()
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    functions = functions_of(script)
    start_line = re.search(r"^start window-tests .*$", script, re.MULTILINE)
    assert start_line, "scripts/check.sh starts no check window-tests"
    program = "\n".join(
        [
            *(
                f". {shlex.quote(str(SCRIPTS / 'lib' / name))}"
                for name in ("base.sh", "browsers.sh")
            ),
            STAND_INS,
            f"OUT={shlex.quote(str(out))}",
            "CHECKS=()",
            f"WINDOW_TEST_INPUTS=({shlex.join(inputs_of('WINDOW_TEST_INPUTS'))})",
            *(
                f"{name}() {{\n{functions[name]}}}"
                for name in ("start", "skip_when_unchanged", "check_window_tests")
            ),
            start_line[0],
            "wait",
        ]
    )
    inherited = {k: v for k, v in throwaway.environment.items() if k not in RUN_VARIABLES}
    stand_ins = {"QUEUE_LOG": str(queue_log), "QUEUE_FAILS": str(int(queue_fails))}
    subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own functions.
        [BASH, "-uo", "pipefail", "-c", program],
        cwd=throwaway.repository,
        env=inherited | stand_ins | {"FAILING_GIT": failing_git} | dict(run.value),
        check=True,
        timeout=120,
    )
    return WindowTestsRun(
        status=(out / "window-tests.status").read_text(encoding="utf-8").strip(),
        steps=tuple(queue_log.read_text(encoding="utf-8").splitlines()),
        log=(out / "window-tests.log").read_text(encoding="utf-8"),
    )


@RUNS_THAT_MAY_SKIP
def test_a_branch_that_changes_only_docs_takes_no_turn(tmp_path: Path, run: Run) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch(DOCS_CHANGED)

    assert _run_window_tests(throwaway, run).skipped()


@RUNS_THAT_MAY_SKIP
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({WINDOW_TEST: "a new test\n"}, id="window"),
        pytest.param({WINDOW_TEST: None}, id="deleted-from-window"),
        *(pytest.param({name: "a new text\n"}, id=name) for name in CORE_AND_SCRIPT_INPUTS),
    ],
)
def test_a_branch_that_changes_an_input_runs_the_tests(
    tmp_path: Path, run: Run, changes: Changes
) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch(changes)

    checked = _run_window_tests(throwaway, run)

    assert checked.ran_whole("the branch changes one of its inputs")


def test_the_merge_queue_runs_the_tests_on_a_branch_that_changes_only_docs(tmp_path: Path) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch(DOCS_CHANGED)

    assert _run_window_tests(throwaway, Run.MERGE_QUEUE).ran_whole(reason="")


@pytest.mark.parametrize(
    ("run", "reason"),
    [
        pytest.param(Run.OWN, "origin/main holds HEAD, so this check runs in full", id="own-run"),
        pytest.param(Run.MERGE_QUEUE, "", id="check-of-main"),
    ],
)
def test_main_runs_the_tests_after_a_merge_that_changed_only_docs(
    tmp_path: Path, run: Run, reason: str
) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.commit(DOCS_CHANGED, "docs: a merge on main")
    throwaway.git("update-ref", "refs/remotes/origin/main", "HEAD")

    assert _run_window_tests(throwaway, run).ran_whole(reason)


def test_an_own_run_before_the_branch_s_first_commit_runs_the_tests(tmp_path: Path) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.git("switch", "--quiet", "--create", "task/one")
    throwaway.change(DOCS_CHANGED)

    assert _run_window_tests(throwaway, Run.OWN).ran_whole(
        "origin/main holds HEAD, so this check runs in full"
    )


@RUNS_THAT_MAY_SKIP
def test_a_run_without_origin_main_runs_the_tests(tmp_path: Path, run: Run) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch(DOCS_CHANGED)
    throwaway.git("update-ref", "-d", "refs/remotes/origin/main")

    assert _run_window_tests(throwaway, run).ran_whole("the repository holds no origin/main")


@pytest.mark.parametrize(
    "new_file",
    [
        pytest.param("window/src/renderer/New.test.tsx", id="in-the-first-input"),
        pytest.param(CORE_AND_SCRIPT_INPUTS[-1], id="the-last-input"),
    ],
)
def test_a_new_file_of_an_input_that_git_does_not_track_yet_runs_the_tests(
    tmp_path: Path, new_file: str
) -> None:
    throwaway = ThrowawayGit(tmp_path, [name for name in MAIN_FILES if name != new_file])
    throwaway.branch(DOCS_CHANGED)
    throwaway.change({new_file: "a file before its first commit\n"})

    checked = _run_window_tests(throwaway, Run.OWN)

    assert checked.ran_whole("its inputs hold a file that git does not track yet")


def test_an_untracked_file_that_no_test_of_the_window_reads_runs_no_test(tmp_path: Path) -> None:
    # The steps beside this check write window/out/ and other folders that .gitignore names.
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch({".gitignore": "out/\n"})
    throwaway.change({"window/out/main.js": "a build\n", "docs/new.md": "a new page\n"})

    assert _run_window_tests(throwaway, Run.OWN).skipped()


@pytest.mark.parametrize("command", ["diff", "ls-files"])
def test_a_comparison_that_git_cannot_make_runs_the_tests(tmp_path: Path, command: str) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch(DOCS_CHANGED)

    checked = _run_window_tests(throwaway, Run.OWN, failing_git=command)

    assert checked.ran_whole("git could not compare the inputs")


def test_a_failing_test_of_the_window_fails_the_check(tmp_path: Path) -> None:
    throwaway = ThrowawayGit(tmp_path, MAIN_FILES)
    throwaway.branch({WINDOW_TEST: "a test that fails\n"})

    assert _run_window_tests(throwaway, Run.OWN, queue_fails=True).status.startswith("failed ")
