"""Run the check «pre-commit» of scripts/check.sh with a stand-in pre-commit and the real queue.

The check runs pre-commit twice: every hook but cargo-deny first, then the hook cargo-deny
alone in the queue of scripts/lib/advisories.sh, since every check run on the node shares
cargo-deny's advisory database (D-1119). The check keeps its status by hand across the two
runs, so these tests show that it still runs every hook once and fails when any hook fails.
The stand-in pre-commit knows three hooks of the hooks file. It logs each hook that it runs
and whether the queue was held at that moment.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
BASH = shutil.which("bash") or "bash"
FLOCK = shutil.which("flock")
HOOKS = ("ruff-lint", "cargo-deny", "vale")
# Each hook's line in the stand-in's log, in the order of a check that passes: the queue is
# free while the other hooks run and held while cargo-deny runs.
EVERY_HOOK_ONCE = [
    "ruff-lint queue=free concurrency=1 --all-files --color never",
    "vale queue=free concurrency=1 --all-files --color never",
    "cargo-deny queue=held concurrency=1 --all-files --color never",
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
  echo "$hook queue=$queue concurrency=${PRE_COMMIT_NO_CONCURRENCY-unset} $*" >>"$FAKE_LOG"
  case " $FAKE_FAILING " in *" $hook "*) status=1 ;; esac
done
exit "$status"
"""

# The program runs scripts/check.sh only on the node, which runs Linux and has flock (D-1119).
pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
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


def _run_check(folder: Path, failing: tuple[str, ...]) -> tuple[int, list[str]]:
    """Run the check «pre-commit» with the stand-in pre-commit.

    Args:
        folder: The test's own folder, which holds the stand-in, its log and CARGO_HOME.
        failing: The hooks that fail.

    Returns:
        The check's status, and the stand-in's log, one line per hook that ran.
    """
    tools = folder / "bin"
    tools.mkdir()
    stand_in = tools / "pre-commit"
    stand_in.write_text(FAKE_PRE_COMMIT, encoding="utf-8")
    stand_in.chmod(0o755)
    log = folder / "hooks.log"
    log.touch()
    cargo_home = folder / "cargo"
    queue_lock = cargo_home / "advisory-dbs" / "pacha-queue.lock"
    queue_lock.parent.mkdir(parents=True)
    # check.sh's `run` starts a tool from the project's environment; here it starts the
    # stand-in from the PATH, and the real queue of the library stays in place.
    program = f'. "{LIBRARY}"\nrun() {{ "$@"; }}\n{_check_pre_commit()}check_pre_commit\n'
    environment = {
        **os.environ,
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "CARGO_HOME": str(cargo_home),
        "ADVISORY_QUEUE_SECONDS": "60",
        "QUEUE_LOCK": str(queue_lock),
        "FAKE_HOOKS": " ".join(HOOKS),
        "FAKE_FAILING": " ".join(failing),
        "FAKE_LOG": str(log),
    }
    environment.pop("SKIP", None)
    environment.pop("PRE_COMMIT_NO_CONCURRENCY", None)
    # The check's output goes to pytest's capture, which shows it when a test fails.
    result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own function.
        [BASH, "-uo", "pipefail", "-c", program], env=environment, check=False, timeout=120
    )
    return result.returncode, log.read_text(encoding="utf-8").splitlines()


def test_the_check_runs_every_hook_once_and_the_hook_cargo_deny_last_in_the_queue(
    tmp_path: Path,
) -> None:
    status, hooks_run = _run_check(tmp_path, failing=())

    assert status == 0
    assert hooks_run == EVERY_HOOK_ONCE


@pytest.mark.parametrize("failing_hook", HOOKS)
def test_any_failing_hook_fails_the_check_after_every_hook_ran(
    tmp_path: Path, failing_hook: str
) -> None:
    status, hooks_run = _run_check(tmp_path, failing=(failing_hook,))

    assert status == 1
    assert hooks_run == EVERY_HOOK_ONCE
