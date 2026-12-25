"""Run the journeys check of scripts/check.sh on throwaway branches, with the real choice.

The check of a pull request, a run of the program with PACHA_CHECK_KIND=pr, runs only the spec
files that tools/journey_scope.py chooses from the files changed since the branch left main. An
own run, whose environment lacks PACHA_CHECK_JOBS, chooses from its own change, measured from
the merge base alone, and runs every journey when it changed nothing (D-1114). A change that
reaches no spec ends «skipped» without a turn of the browser queue. The other runs of the program,
and any doubt about the choice, run every journey (D-1119). Every run sets or removes both
variables, since the node's check holds PACHA_CHECK_JOBS and an agent's run lacks it. Every run
also removes PACHA_OWN_JOBS, which an agent's run may hold, and PACHA_JOURNEY_CORES, which the
merge queue's check holds. A test that gives the journeys cores of their own names their CPUs, as
the script does once it has set them aside.

Each test arranges a throwaway repository whose window holds two story specs and one spec that
drives Electron. It runs the check's functions as check.sh defines them and starts the step with
check.sh's own line, with a stand-in queue that logs the step that it would start. The last tests
run window_journeys itself, with stand-ins for npx and xvfb-run on the PATH.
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
from typing import Final

import pytest

from tests.support.throwaway_git import isolated_git_environment, write_changes

REPOSITORY = Path(__file__).resolve().parents[3]
SCRIPTS = REPOSITORY / "scripts"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
SPECS = ("e2e/cameras.spec.ts", "e2e/smoke.spec.ts", "e2e/surveys.spec.ts")
STORYBOOK_IMPORT = "import { openStory } from './storybook.ts';\n"
MAIN_FILES: Mapping[str, str] = {
    "docs/guide.md": "# A guide\n",
    "window/package.json": "{}\n",
    "window/e2e/storybook.ts": "export const openStory = 1;\n",
    "window/e2e/cameras.spec.ts": STORYBOOK_IMPORT + "const STORY = 'screens-cameras--';\n",
    "window/e2e/surveys.spec.ts": STORYBOOK_IMPORT + "const STORY = 'screens-surveys--';\n",
    "window/e2e/smoke.spec.ts": "import { _electron as electron } from '@playwright/test';\n",
    "window/src/main/index.ts": "export {};\n",
    "window/src/preload/index.ts": "export {};\n",
    "window/src/renderer/index.html": "<div id='root'></div>\n",
    "window/src/renderer/screens/cameras/Cameras.tsx": "export {};\n",
    "window/src/renderer/screens/cameras/Cameras.stories.tsx": (
        "import './Cameras.tsx';\nexport default { title: 'Screens/Cameras' };\n"
    ),
    "window/src/renderer/screens/surveys/Surveys.tsx": "export {};\n",
    "window/src/renderer/screens/surveys/Surveys.stories.tsx": (
        "import './Surveys.tsx';\nexport default { title: 'Screens/Surveys' };\n"
    ),
}
# The queue logs the step that it would start, after «at once» when the step needs no turn, and
# fails it when QUEUE_FAILS is 1. taskset logs the process that it would move and the list that it
# receives, and fails when TASKSET_FAILS is 1. `run` runs the repository's tools with this Python,
# as `uv run --no-sync` would.
STAND_INS = """
in_browser_queue() {
  local IFS=' '
  echo "${STEP_HAS_OWN_CORES:+at once }$*" >>"$QUEUE_LOG"
  [ "$QUEUE_FAILS" != 1 ]
}
taskset() {
  local moved="the process $3"
  if [ "$3" = "$BASHPID" ]; then moved="the check itself"; fi
  if [ "$3" = "$$" ]; then moved="the whole run"; fi
  echo "$moved to $2" >>"$MOVES_LOG"
  [ "$TASKSET_FAILS" != 1 ]
}
run() { if [ "$1" = python ]; then shift; fi; "$PYTHON" "$@"; }
"""

# The value of PACHA_CHECK_JOBS in a run of the program, which sets the variable on every run it
# starts, and its absence in an own run.
PROGRAM: Final = "6"
OWN: Final = None
# The variables that configure a check run, which the run around the tests may hold.
RUN_VARIABLES: Final = frozenset(
    {"PACHA_CHECK_KIND", "PACHA_CHECK_JOBS", "PACHA_OWN_JOBS", "PACHA_JOURNEY_CORES"}
)
SURVEYS_CHANGED: Mapping[str, str] = {
    "window/src/renderer/screens/surveys/Surveys.tsx": "export const a = 1;\n"
}

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="check.sh runs on the node, under Linux"
)


class StandIn(Enum):
    """A stand-in that a test can make fail, by the variable that tells it to."""

    QUEUE = "QUEUE_FAILS"
    TASKSET = "TASKSET_FAILS"


@dataclass(frozen=True)
class JourneysRun:
    """What one run of the journeys check left behind.

    Attributes:
        status: The check's status line, such as «skipped 0 the change reaches no journey».
        steps: Each step that the check started in the queue, as its words.
        moves: Each process that the check moved, with its new CPUs.
        log: The check's log.
    """

    status: str
    steps: tuple[str, ...]
    moves: tuple[str, ...]
    log: str


def _function(script: str, name: str) -> str:
    found = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found, f"scripts/check.sh defines no function {name}"
    return found[0]


def _start_line(script: str) -> str:
    found = re.search(r"^start journeys .*$", script, re.MULTILINE)
    assert found, "scripts/check.sh starts no step journeys"
    return found[0]


class ThrowawayRepository:
    """A throwaway repository whose main holds MAIN_FILES, and origin/main at main."""

    def __init__(self, folder: Path) -> None:
        """Arrange main and origin/main in the test's own folder, with its own git settings."""
        self.folder = folder
        self.environment = isolated_git_environment(folder)
        self.root = folder / "repository"
        self.root.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.write(MAIN_FILES)
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "chore: start main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *words: str) -> None:
        """Run git in the repository and fail the test when git fails."""
        done = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
            [GIT, *words],
            check=False,
            text=True,
            capture_output=True,
            env=self.environment,
            cwd=self.root,
        )
        assert done.returncode == 0, done.stderr

    def write(self, changes: Mapping[str, str | None]) -> None:
        """Write each file to its text, or delete it at None."""
        write_changes(self.root, changes)

    def branch(self, changes: Mapping[str, str | None]) -> None:
        """Commit the changes on a branch that leaves main."""
        self.git("switch", "--quiet", "--create", "task/one")
        self.write(changes)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", "feat: a branch")

    def merge_into_main(self, changes: Mapping[str, str | None]) -> None:
        """Commit the changes on main as its last merge, and move origin/main to it."""
        self.write(changes)
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "chore: merge a change")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def run_journeys(
        self,
        kind: str | None,
        jobs: str | None,
        *,
        cpus: str = "",
        failing: StandIn | None = None,
    ) -> JourneysRun:
        """Run the journeys check as check.sh starts it, then read what it left behind.

        Args:
            kind: The value of PACHA_CHECK_KIND, or None to remove it.
            jobs: The value of PACHA_CHECK_JOBS, PROGRAM in a run of the program, or OWN to
                remove it, as in an own run.
            cpus: The CPUs that the run set aside for the journeys, such as «4,5», or nothing.
            failing: The stand-in that fails, if any: the queue fails the step that it would
                start, and taskset fails the move.

        Returns:
            The check's status, the steps that it started, the processes that it moved and its log.
        """
        out, queue_log = self.folder / "out", self.folder / "queue.log"
        moves_log = self.folder / "moves.log"
        out.mkdir()
        queue_log.touch()
        moves_log.touch()
        script = (SCRIPTS / "check.sh").read_text(encoding="utf-8")
        program = "\n".join(
            [
                *(
                    f". {shlex.quote(str(SCRIPTS / 'lib' / name))}"
                    for name in ("base.sh", "window.sh", "browsers.sh", "pins.sh")
                ),
                STAND_INS,
                f"JOURNEY_CPUS={shlex.quote(cpus)}",
                f"OUT={shlex.quote(str(out))}",
                "CHECKS=()",
                *(
                    _function(script, name)
                    for name in ("start", "check_journeys", "choose_journeys")
                ),
                _start_line(script),
                "wait",
            ]
        )
        variables = {"QUEUE_LOG": str(queue_log), "MOVES_LOG": str(moves_log)}
        variables |= {stand_in.value: str(int(stand_in is failing)) for stand_in in StandIn}
        variables |= {"PYTHON": sys.executable, "PYTHONPATH": str(REPOSITORY)}
        environment = {k: v for k, v in self.environment.items() if k not in RUN_VARIABLES}
        # browsers.sh clears this mark, so only the check itself lets its step pass the queue.
        environment["STEP_HAS_OWN_CORES"] = "yes"
        if kind is not None:
            environment["PACHA_CHECK_KIND"] = kind
        if jobs is not None:
            environment["PACHA_CHECK_JOBS"] = jobs
        subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own functions.
            [BASH, "-uo", "pipefail", "-c", program],
            timeout=120,
            check=True,
            cwd=self.root,
            env=environment | variables,
        )
        return JourneysRun(
            status=(out / "journeys.status").read_text(encoding="utf-8").strip(),
            steps=tuple(queue_log.read_text(encoding="utf-8").splitlines()),
            moves=tuple(moves_log.read_text(encoding="utf-8").splitlines()),
            log=(out / "journeys.log").read_text(encoding="utf-8"),
        )


def _every_journey(run: JourneysRun) -> bool:
    return [step.split()[0::2] for step in run.steps] == [["window_journeys", "0"]]


def test_a_pull_request_that_changes_no_window_file_takes_no_turn(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"docs/guide.md": "# A longer guide\n"})

    run = repository.run_journeys("pr", PROGRAM)

    assert not run.steps
    assert re.fullmatch(r"skipped \d+ the change reaches no journey", run.status)


def test_a_pull_request_that_changes_one_screen_runs_that_screen_s_journeys(
    tmp_path: Path,
) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"window/src/renderer/screens/surveys/Surveys.tsx": "export const a = 1;\n"})

    run = repository.run_journeys("pr", PROGRAM)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 e2e/surveys.spec.ts",)
    assert run.status.startswith("passed ")
    # The run set no cores aside, so the check stays on the CPUs of the run.
    assert not run.moves


def test_the_log_gives_each_spec_s_choice_and_its_reason(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"window/src/renderer/screens/surveys/Surveys.tsx": "export const a = 1;\n"})

    run = repository.run_journeys("pr", PROGRAM)

    assert run.log.splitlines()[1:] == [
        "skip e2e/cameras.spec.ts: it reaches none of the changed files",
        "skip e2e/smoke.spec.ts: it reaches none of the changed files",
        (
            "run  e2e/surveys.spec.ts: it reads src/renderer/screens/surveys/Surveys.stories.tsx"
            " -> src/renderer/screens/surveys/Surveys.tsx"
        ),
    ]


@pytest.mark.parametrize("kind", [None, "nightly"], ids=["merge-queue-or-main", "nightly"])
def test_a_run_of_the_program_of_another_kind_runs_every_journey(
    tmp_path: Path, kind: str | None
) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"docs/guide.md": "# A longer guide\n"})

    run = repository.run_journeys(kind, PROGRAM)

    assert _every_journey(run)
    assert "PACHA_CHECK_KIND is not «pr» in a run of the program, so every journey runs" in run.log


@pytest.mark.parametrize(
    ("kind", "jobs"), [("pr", PROGRAM), (None, OWN)], ids=["pull-request", "own-run"]
)
def test_a_run_without_origin_main_runs_every_journey(
    tmp_path: Path, kind: str | None, jobs: str | None
) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"docs/guide.md": "# A longer guide\n"})
    repository.git("update-ref", "-d", "refs/remotes/origin/main")

    run = repository.run_journeys(kind, jobs)

    assert _every_journey(run)
    assert "fetch origin first, so every journey runs" in run.log


def test_a_choice_that_fails_runs_every_journey(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"window/src/preload/index.ts": None})

    run = repository.run_journeys("pr", PROGRAM)

    assert _every_journey(run)
    assert "the choice of journeys failed, so every journey runs" in run.log


def test_a_deleted_file_of_the_build_runs_every_journey_by_name(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"window/package.json": None})

    run = repository.run_journeys("pr", PROGRAM)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 {' '.join(SPECS)}",)


@pytest.mark.parametrize(
    ("old", "new", "chosen"),
    [
        pytest.param("window/package.json", "package.json", SPECS, id="out-of-the-window"),
        pytest.param(
            "window/e2e/cameras.spec.ts-snapshots/list-1440.png",
            "window/e2e/surveys.spec.ts-snapshots/list-1440.png",
            ("e2e/cameras.spec.ts", "e2e/surveys.spec.ts"),
            id="baseline-from-one-spec-to-another",
        ),
    ],
)
def test_a_moved_file_counts_under_its_old_name_and_its_new_one(
    tmp_path: Path, old: str, new: str, chosen: tuple[str, ...]
) -> None:
    text = "The same text, long enough for git to see a move.\n"
    repository = ThrowawayRepository(tmp_path)
    repository.write({old: text})
    repository.git("add", "--all")
    repository.git("commit", "--quiet", "-m", "chore: add the file to move")
    repository.git("update-ref", "refs/remotes/origin/main", "HEAD")
    repository.branch({old: None, new: text})

    run = repository.run_journeys("pr", PROGRAM)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 {' '.join(chosen)}",)


def test_a_new_spec_that_git_does_not_track_yet_runs(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({})
    repository.write({"window/e2e/route.spec.ts": "export {};\n"})

    run = repository.run_journeys("pr", PROGRAM)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 e2e/route.spec.ts",)


def test_an_own_run_on_a_branch_with_a_commit_runs_only_the_journeys_that_it_reaches(
    tmp_path: Path,
) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch(SURVEYS_CHANGED)

    run = repository.run_journeys(None, OWN)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 e2e/surveys.spec.ts",)
    assert run.status.startswith("passed ")


@pytest.mark.parametrize(
    ("uncommitted", "chosen"),
    [
        pytest.param(SURVEYS_CHANGED, "e2e/surveys.spec.ts", id="changed-screen"),
        pytest.param(
            {"window/e2e/route.spec.ts": "export {};\n"}, "e2e/route.spec.ts", id="untracked-spec"
        ),
    ],
)
def test_an_own_run_before_its_first_commit_chooses_from_its_own_files_never_main_s_last_merge(
    tmp_path: Path, uncommitted: Mapping[str, str], chosen: str
) -> None:
    # main's last merge changed the cameras screen, and the branch has no commit yet, so
    # origin/main holds HEAD. The program's check of main reads that merge; an own run does not.
    repository = ThrowawayRepository(tmp_path)
    repository.merge_into_main(
        {"window/src/renderer/screens/cameras/Cameras.tsx": "export const b = 2;\n"}
    )
    repository.git("switch", "--quiet", "--create", "task/one")
    repository.write(uncommitted)

    run = repository.run_journeys(None, OWN)

    assert run.steps == (f"window_journeys {tmp_path / 'out'} 0 {chosen}",)


def test_an_own_run_whose_change_reaches_no_journey_takes_no_turn(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"docs/guide.md": "# A longer guide\n"})

    run = repository.run_journeys(None, OWN)

    assert not run.steps
    assert re.fullmatch(r"skipped \d+ the change reaches no journey", run.status)


def test_an_own_run_that_changed_no_file_runs_every_journey(tmp_path: Path) -> None:
    # By the time it chooses, a real own run has written its logs under build/, which
    # .gitignore leaves out, so the run must not take an ignored file for its change.
    repository = ThrowawayRepository(tmp_path)
    repository.merge_into_main({".gitignore": "build/\n"})
    repository.git("switch", "--quiet", "--create", "task/one")
    repository.write({"build/checks/check.out": "the run's own log\n"})

    run = repository.run_journeys(None, OWN)

    assert _every_journey(run)
    assert re.search(r"the own run changed no file since [0-9a-f]{40}, so every journey", run.log)


def test_a_failing_journey_fails_the_check(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch({"window/src/renderer/screens/surveys/Surveys.tsx": "export const a = 1;\n"})

    run = repository.run_journeys("pr", PROGRAM, failing=StandIn.QUEUE)

    assert run.status.startswith("failed ")


def test_journeys_with_cores_of_their_own_move_there_and_take_no_turn(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch(SURVEYS_CHANGED)

    run = repository.run_journeys("pr", PROGRAM, cpus="4,5,132,133")

    assert run.moves == ("the check itself to 4,5,132,133",)
    assert run.steps == (f"at once window_journeys {tmp_path / 'out'} 0 e2e/surveys.spec.ts",)
    assert run.status.startswith("passed ")


def test_a_move_that_fails_fails_the_check_before_any_journey(tmp_path: Path) -> None:
    repository = ThrowawayRepository(tmp_path)
    repository.branch(SURVEYS_CHANGED)

    run = repository.run_journeys("pr", PROGRAM, cpus="4,5", failing=StandIn.TASKSET)

    assert run.status.startswith("failed ")
    assert not run.steps


def _playwright_words(folder: Path, *arguments: str) -> str:
    """Run window_journeys with stand-ins for npx and xvfb-run, and give Playwright's words."""
    tools, window, calls = folder / "tools", folder / "window", folder / "npx.log"
    tools.mkdir()
    window.mkdir()
    (tools / "npx").write_text(
        f'#!{BASH}\necho "$*" >>{shlex.quote(str(calls))}\n', encoding="utf-8"
    )
    (tools / "xvfb-run").write_text(f'#!{BASH}\nshift 3\nexec "$@"\n', encoding="utf-8")
    for tool in tools.iterdir():
        tool.chmod(0o755)
    library = shlex.quote(str(SCRIPTS / "lib" / "window.sh"))
    program = f". {library}\nwindow_journeys {shlex.join(arguments)}"
    subprocess.run(  # noqa: S603 -- the test runs bash on window.sh's own function.
        [BASH, "-uo", "pipefail", "-c", program],
        cwd=folder,
        env={"PATH": f"{tools}:/usr/bin:/bin"},
        check=True,
        timeout=60,
    )
    return calls.read_text(encoding="utf-8").splitlines()[-1]


def test_window_journeys_hands_playwright_the_spec_files_that_follow_the_retries(
    tmp_path: Path,
) -> None:
    words = _playwright_words(tmp_path, "out", "0", "e2e/a.spec.ts", "e2e/b.spec.ts")

    assert words == "--no-install playwright test --retries=0 e2e/a.spec.ts e2e/b.spec.ts"


def test_window_journeys_without_spec_files_runs_every_journey(tmp_path: Path) -> None:
    words = _playwright_words(tmp_path, "out", "1")

    assert words == "--no-install playwright test --retries=1"
