"""Run the check «pre-commit» of scripts/check.sh with a stand-in pre-commit and the real queue.

The check runs pre-commit twice on one selection of files: every hook but cargo-deny first,
then the hook cargo-deny alone in the queue of scripts/lib/advisories.sh, since every check
run on the node shares cargo-deny's advisory database (D-1119). The selection is the list of
files that a branch changes, or every tracked file through --all-files when the branch changes
none. The check keeps its status by hand across the two runs, so these tests show that it
still runs every hook once on that selection and fails when any hook fails. Each test arranges
a throwaway repository with a main, an origin/main and a branch, as test_hook_files.py does.
The stand-in pre-commit knows three hooks of the hooks file. It logs each hook that it runs,
whether the queue was held at that moment, the Rust build folder that the run's slot gives it
and the options that it received.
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
BASE_LIBRARY = REPOSITORY / "scripts" / "lib" / "base.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
FLOCK = shutil.which("flock")
HOOKS = ("ruff-lint", "cargo-deny", "vale")
# The slot of the lasting Rust build folder that check.sh takes before this check starts.
RUST_TARGET = "/slots/rust-target/1"
FIRST_FILES = {"core.py": "one", "kept.txt": "kept"}
# Each selection gives the files that the branch writes and the options that both calls of
# pre-commit must then receive. git lists the changed files in the order of their paths.
SELECTIONS = [
    pytest.param(
        {"core.py": "two", "rust/Cargo.toml": "[package]"},
        "--files core.py rust/Cargo.toml",
        id="branch-list",
    ),
    pytest.param({}, "--all-files", id="no-changed-file"),
]
# As pre-commit does, the stand-in reads «run», then a hook's id when the call names one, then
# the options. It runs each hook that the call selects and SKIP does not name, and fails when
# one of them fails.
FAKE_PRE_COMMIT = """#!/usr/bin/env bash
[ "$1" = run ] || exit 2
shift
selected=
case ${1-} in --* | '') ;; *) selected=$1; shift ;; esac
status=0
for hook in $FAKE_HOOKS; do
  if [ -n "$selected" ] && [ "$hook" != "$selected" ]; then continue; fi
  case ",${SKIP-}," in *",$hook,"*) continue ;; esac
  flock --nonblock --conflict-exit-code 75 "$QUEUE_LOCK" true
  case $? in 0) queue=free ;; 75) queue=held ;; *) queue=unreadable ;; esac
  echo "$hook queue=$queue concurrency=${PRE_COMMIT_NO_CONCURRENCY-unset}" \\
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


def _every_hook_once(selection: str) -> list[str]:
    """Give each hook's line in the stand-in's log, in the order of a check that passes.

    The queue is free while the other hooks run and held while cargo-deny runs, every hook
    builds in the run's slot of the Rust build folder, and every hook receives the same
    selection of files.
    """
    return [
        f"ruff-lint queue=free concurrency=1 target={RUST_TARGET} --color never {selection}",
        f"vale queue=free concurrency=1 target={RUST_TARGET} --color never {selection}",
        f"cargo-deny queue=held concurrency=1 target={RUST_TARGET} --color never {selection}",
    ]


def _check_pre_commit() -> str:
    """Give the function check_pre_commit as scripts/check.sh defines it.

    Returns:
        The text from the line `check_pre_commit() {` to its closing brace at the first column.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    start = script.index("\ncheck_pre_commit() {\n") + len("\n")
    end = script.index("\n}\n", start) + len("\n}\n")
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
    # check.sh's `run` starts a tool from the project's environment; here it starts the
    # stand-in from the PATH, and the real queue and base of the libraries stay in place.
    program = "\n".join(
        [
            f". {shlex.quote(str(ADVISORIES_LIBRARY))}",
            f". {shlex.quote(str(BASE_LIBRARY))}",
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


@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_the_check_runs_every_hook_once_and_the_hook_cargo_deny_last_in_the_queue(
    tmp_path: Path, changes: dict[str, str], selection: str
) -> None:
    status, hooks_run = _run_check(tmp_path, changes, failing=())

    assert status == 0
    assert hooks_run == _every_hook_once(selection)


@pytest.mark.parametrize("failing_hook", HOOKS)
@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_any_failing_hook_fails_the_check_after_every_hook_ran(
    tmp_path: Path, changes: dict[str, str], selection: str, failing_hook: str
) -> None:
    status, hooks_run = _run_check(tmp_path, changes, failing=(failing_hook,))

    assert status == 1
    assert hooks_run == _every_hook_once(selection)
