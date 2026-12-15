"""Run the check «pre-commit» of scripts/check.sh with a stand-in pre-commit and the real queues.

The check runs pre-commit up to three times on one selection of files: every hook but vitest
and cargo-deny first; then the hook vitest alone in the queue of scripts/lib/browsers.sh,
since it starts Chromium as other runs on the node do; then the hook cargo-deny alone in the
queue of scripts/lib/advisories.sh, since every check run on the node shares cargo-deny's
advisory database (D-1119). The hook vitest takes its turn only when the selection holds a
TypeScript file or is --all-files. The selection is the list of files that a branch changes, or
every tracked file through --all-files when the branch changes none. The check keeps its status
by hand across the runs, so these tests show that it still runs every hook once on that
selection and fails when any hook fails. Each test arranges a throwaway repository with a main,
an origin/main and a branch, as test_hook_files.py does. The stand-in pre-commit knows four
hooks of the hooks file. It logs each hook that it runs, whether each queue was held at that
moment, the Rust build folder that the run's slot gives it and the options that it received.
"""

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
ADVISORIES_LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
BROWSERS_LIBRARY = REPOSITORY / "scripts" / "lib" / "browsers.sh"
BASE_LIBRARY = REPOSITORY / "scripts" / "lib" / "base.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
FLOCK = shutil.which("flock")
HOOKS = ("ruff-lint", "vitest", "cargo-deny", "vale")
# The slot of the lasting Rust build folder that check.sh takes before this check starts.
RUST_TARGET = "/slots/rust-target/1"
FIRST_FILES = {"core.py": "one", "kept.txt": "kept"}
# Each selection gives the files that the branch writes and the options that every call of
# pre-commit must then receive. git lists the changed files in the order of their paths. The
# hook vitest runs on each of these selections.
SELECTIONS = [
    pytest.param(
        {"core.py": "two", "rust/Cargo.toml": "[package]", "window/src/view.ts": "export {};"},
        "--files core.py rust/Cargo.toml window/src/view.ts",
        id="branch-list",
    ),
    pytest.param({}, "--all-files", id="no-changed-file"),
]
# A branch that changes no file of the hook vitest, which pre-commit would skip.
WITHOUT_WINDOW_FILES = {"core.py": "two", "rust/Cargo.toml": "[package]"}
# As pre-commit does, the stand-in reads «run», then a hook's id when the call names one, then
# the options. It runs each hook that the call selects and SKIP does not name, and fails when
# one of them fails.
FAKE_PRE_COMMIT = """#!/usr/bin/env bash
[ "$1" = run ] || exit 2
shift
selected=
case ${1-} in --* | '') ;; *) selected=$1; shift ;; esac
state() {
  flock --nonblock --conflict-exit-code 75 "$1" true
  case $? in 0) echo free ;; 75) echo held ;; *) echo unreadable ;; esac
}
status=0
for hook in $FAKE_HOOKS; do
  if [ -n "$selected" ] && [ "$hook" != "$selected" ]; then continue; fi
  case ",${SKIP-}," in *",$hook,"*) continue ;; esac
  echo "$hook advisories=$(state "$QUEUE_LOCK") browsers=$(state "$BROWSER_LOCK")" \\
    "concurrency=${PRE_COMMIT_NO_CONCURRENCY-unset}" \\
    "target=${CARGO_TARGET_DIR-unset} $*" >>"$FAKE_LOG"
  case " $FAKE_FAILING " in *" $hook "*) status=1 ;; esac
done
exit "$status"
"""

# The program runs scripts/check.sh only on the node, which runs Linux and has flock (D-1119).
pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
]


def _every_hook_once(selection: str, *, vitest: bool = True) -> list[str]:
    """Give each hook's line in the stand-in's log, in the order of a check that passes.

    Both queues are free while the other hooks run. The browser queue is held while vitest
    runs, and the advisory queue while cargo-deny runs. Every hook builds in the run's slot of
    the Rust build folder and receives the same selection of files.

    Args:
        selection: The options of the selection, which every hook receives.
        vitest: Whether the selection holds a file of the hook vitest.
    """
    settings = f"concurrency=1 target={RUST_TARGET} --color never {selection}"
    lines = [
        f"ruff-lint advisories=free browsers=free {settings}",
        f"vale advisories=free browsers=free {settings}",
        f"vitest advisories=free browsers=held {settings}",
        f"cargo-deny advisories=held browsers=free {settings}",
    ]
    return lines if vitest else [line for line in lines if not line.startswith("vitest ")]


def _check_pre_commit() -> str:
    """Give the function check_pre_commit as scripts/check.sh defines it, with what it calls.

    Returns:
        The text from the line `VITEST_HOOK_FILES=...`, the pattern of the hook vitest, through
        the function selection_reaches to the closing brace of check_pre_commit.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    start = script.index("\nVITEST_HOOK_FILES=") + len("\n")
    function = script.index("\ncheck_pre_commit() {\n", start)
    end = script.index("\n}\n", function) + len("\n}\n")
    return script[start:end]


def _git(repository: Path, environment: Mapping[str, str], *arguments: str) -> None:
    """Run git in the throwaway repository; fail the test when git fails."""
    result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
        [GIT, *arguments],
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def _arrange_branch(folder: Path, changes: Mapping[str, str]) -> tuple[Path, dict[str, str]]:
    """Arrange a throwaway main, its origin/main and a branch that writes the given files.

    Args:
        folder: The test's own folder, which holds the repository and git's settings.
        changes: The files that the branch writes, by path, with their texts.

    Returns:
        The repository, and the variables that keep git away from the developer's settings.
    """
    environment = isolated_git_environment(folder)
    repository = folder / "repository"
    repository.mkdir()
    _git(repository, environment, "init", "--quiet", "--initial-branch=main")
    for name, text in FIRST_FILES.items():
        (repository / name).write_text(text, encoding="utf-8")
    _git(repository, environment, "add", "--all")
    _git(repository, environment, "commit", "--quiet", "-m", "chore: start main")
    _git(repository, environment, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repository, environment, "switch", "--quiet", "--create", "task/one")
    for name, text in changes.items():
        path = repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repository, environment, "add", "--all")
    _git(repository, environment, "commit", "--quiet", "--allow-empty", "-m", "feat: a branch")
    return repository, environment


def _run_check(
    folder: Path, changes: Mapping[str, str], failing: tuple[str, ...]
) -> tuple[int, list[str]]:
    """Run the check «pre-commit» on a throwaway branch with the stand-in pre-commit.

    Args:
        folder: The test's own folder, which holds the repository, the stand-in, its log, the
            check's own files and CARGO_HOME.
        changes: The files that the branch writes, by path, with their texts.
        failing: The hooks that fail.

    Returns:
        The check's status, and the stand-in's log, one line per hook that ran.
    """
    repository, git_environment = _arrange_branch(folder, changes)
    tools = folder / "bin"
    tools.mkdir()
    stand_in = tools / "pre-commit"
    stand_in.write_text(FAKE_PRE_COMMIT, encoding="utf-8")
    stand_in.chmod(0o755)
    log = folder / "hooks.log"
    log.touch()
    out = folder / "out"
    out.mkdir()
    cargo_home = folder / "cargo"
    queue_lock = cargo_home / "advisory-dbs" / "pacha-queue.lock"
    queue_lock.parent.mkdir(parents=True)
    caches = folder / "caches"
    caches.mkdir()
    # check.sh's `run` starts a tool from the project's environment; here it starts the
    # stand-in from the PATH, and the real queue and base of the libraries stay in place.
    program = "\n".join(
        [
            f". {shlex.quote(str(ADVISORIES_LIBRARY))}",
            f". {shlex.quote(str(BASE_LIBRARY))}",
            f". {shlex.quote(str(CACHES_LIBRARY))}",
            f". {shlex.quote(str(BROWSERS_LIBRARY))}",
            f"OUT={shlex.quote(str(out))}",
            f"RUST_TARGET={RUST_TARGET}",
            'run() { "$@"; }',
            _check_pre_commit(),
            "check_pre_commit",
        ]
    )
    environment = git_environment | {
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "CARGO_HOME": str(cargo_home),
        "ADVISORY_QUEUE_SECONDS": "60",
        "QUEUE_LOCK": str(queue_lock),
        "PACHA_CHECK_CACHE": str(caches),
        "BROWSER_QUEUE_SECONDS": "60",
        "BROWSER_LOCK": str(caches / "browser-queue.lock"),
        # The queue writes one line per turn into this file, as check.sh's start sets it.
        "BROWSER_WAITS": str(folder / "browser-waits"),
        "FAKE_HOOKS": " ".join(HOOKS),
        "FAKE_FAILING": " ".join(failing),
        "FAKE_LOG": str(log),
    }
    # The check's output goes to pytest's capture, which shows it when a test fails.
    result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own function.
        [BASH, "-uo", "pipefail", "-c", program],
        cwd=repository,
        env=environment,
        check=False,
        timeout=120,
    )
    return result.returncode, log.read_text(encoding="utf-8").splitlines()


def _browser_turns(folder: Path) -> list[str]:
    """Give the waits that the browser queue wrote, one line per turn of the check."""
    waits = folder / "browser-waits"
    return waits.read_text(encoding="utf-8").splitlines() if waits.exists() else []


@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_the_check_runs_every_hook_once_with_vitest_and_cargo_deny_last_in_their_queues(
    tmp_path: Path, changes: dict[str, str], selection: str
) -> None:
    status, hooks_run = _run_check(tmp_path, changes, failing=())

    assert status == 0
    assert hooks_run == _every_hook_once(selection)
    assert len(_browser_turns(tmp_path)) == 1


def test_a_branch_without_files_of_the_hook_vitest_takes_no_turn_for_the_browsers(
    tmp_path: Path,
) -> None:
    status, hooks_run = _run_check(tmp_path, WITHOUT_WINDOW_FILES, failing=("vitest",))

    assert status == 0
    assert hooks_run == _every_hook_once("--files core.py rust/Cargo.toml", vitest=False)
    assert _browser_turns(tmp_path) == []


@pytest.mark.parametrize("failing_hook", HOOKS)
@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_any_failing_hook_fails_the_check_after_every_hook_ran(
    tmp_path: Path, changes: dict[str, str], selection: str, failing_hook: str
) -> None:
    status, hooks_run = _run_check(tmp_path, changes, failing=(failing_hook,))

    assert status == 1
    assert hooks_run == _every_hook_once(selection)
