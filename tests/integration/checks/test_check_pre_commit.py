"""Run the check «pre-commit» of scripts/check.sh with a stand-in pre-commit and the real queues.

The check leaves out each hook that another check of the same run covers and hands every other hook
the files that a branch changes, or every tracked file through --all-files when the branch changes
none. When the branch changes a file that starts the hooks, the check tries every hook on every
tracked file (D-1114). That try runs pre-commit three times: every hook but vitest and cargo-deny
first; then the hook vitest alone in the queue of scripts/lib/browsers.sh, since it starts Chromium
as other runs on the node do; then the hook cargo-deny alone in the queue of
scripts/lib/advisories.sh, since every check run on the node shares cargo-deny's advisory database
(D-1119). The try keeps its status by hand across the runs, so these tests show that it still runs
every hook once and fails when any hook fails.

Each test arranges a throwaway repository with a main, an origin/main and a branch, as
test_hook_files.py does. The stand-in pre-commit knows the hooks of the hooks file and one more,
which no check covers. It logs each hook that it runs, whether each queue was held at that moment,
the Rust build folder that the run's slot gives it, two settings and the options that it received.
The tests take the covered hooks from the table of scripts/check.sh, which test_covered_hooks.py of
tests/unit/architecture/ compares with its rows.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.check_scripts import hook_settings, left_out_hooks, pre_commit_check
from tests.support.throwaway_git import Changes, isolated_git_environment, write_changes

BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
FLOCK = shutil.which("flock")
# A hook that a person added to the hooks file, for which no check runs yet.
ADDED_HOOK = "added-by-a-person"
HOOKS = (
    *(name for name, settings in hook_settings().items() if settings["stages"] == "[pre-commit]"),
    ADDED_HOOK,
)
UNCOVERED_HOOKS = tuple(hook for hook in HOOKS if hook not in left_out_hooks())
# The slot of the lasting Rust build folder that check.sh takes before this check starts.
RUST_TARGET = "/slots/rust-target/1"
HOOK_SCRIPT = "scripts/hooks/gitleaks.sh"
FIRST_FILES = {"core.py": "one", "kept.txt": "kept", HOOK_SCRIPT: "scan"}
# Each selection gives the files that the branch writes and the options that pre-commit must then
# receive. git lists the changed files in the order of their paths. The first branch changes a
# file of the left-out hooks of each language, and the check script itself.
SELECTIONS = [
    pytest.param(
        {
            "core.py": "two",
            "rust/Cargo.toml": "[package]",
            "scripts/check.sh": "start",
            "window/src/view.ts": "export {};",
        },
        "--files core.py rust/Cargo.toml scripts/check.sh window/src/view.ts",
        id="branch-list",
    ),
    pytest.param({}, "--all-files", id="no-changed-file"),
]
# The changes after which the check tries every hook. Git lists no deleted file among the files of
# a run, so a branch that only deletes a hook's script changes no listed file.
STARTER_CHANGES = [
    pytest.param({".pre-commit-config.yaml": "repos: []", "core.py": "two"}, id="settings"),
    pytest.param({HOOK_SCRIPT: "scan twice"}, id="script"),
    pytest.param({"scripts/hooks/another.sh": "read"}, id="new-script"),
    pytest.param({HOOK_SCRIPT: None}, id="deleted-script"),
    pytest.param({"tools/run_in_project.py": "run"}, id="helper"),
]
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
queues="advisories=$(state "$QUEUE_LOCK") browsers=$(state "$BROWSER_LOCK")"
status=0
for hook in $FAKE_HOOKS; do
  if [ -n "$selected" ] && [ "$hook" != "$selected" ]; then continue; fi
  case ",${SKIP-}," in *",$hook,"*) continue ;; esac
  echo "$hook $queues concurrency=${PRE_COMMIT_NO_CONCURRENCY-unset}" \\
    "no-sync=${UV_NO_SYNC-unset} target=${CARGO_TARGET_DIR-unset} $*" >>"$FAKE_LOG"
  case " $FAKE_FAILING " in *" $hook "*) status=1 ;; esac
done
exit "$status"
"""

# The program runs scripts/check.sh only on the node, which runs Linux and has flock (D-1119).
pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
]


@dataclass(frozen=True)
class CheckRun:
    """What one run of the check «pre-commit» left behind.

    Attributes:
        status: The check's exit status.
        log: The lines that the check printed.
        hooks: The stand-in's log, one line per hook that ran.
        browser_turns: The turns that the check took in the queue of the browsers.
    """

    status: int
    log: list[str]
    hooks: list[str]
    browser_turns: int


def _uncovered_hooks_once(selection: str) -> list[str]:
    """Give the stand-in's log of a run that leaves out the covered hooks.

    Args:
        selection: The options that name the files, which every hook receives.
    """
    return [
        f"{hook} advisories=free browsers=free concurrency=1 no-sync=1 target={RUST_TARGET}"
        f" --color never {selection}"
        for hook in UNCOVERED_HOOKS
    ]


def _every_hook_once() -> list[str]:
    """Give the stand-in's log of a run that tries every hook, in the order of its three calls.

    The browser queue is held only while vitest runs, and the advisory queue only while
    cargo-deny runs. Every hook builds in the run's slot of the Rust build folder.
    """
    settings = f"concurrency=1 no-sync=1 target={RUST_TARGET} --color never --all-files"
    others = [hook for hook in HOOKS if hook not in {"vitest", "cargo-deny"}]
    return [
        *(f"{hook} advisories=free browsers=free {settings}" for hook in others),
        f"vitest advisories=free browsers=held {settings}",
        f"cargo-deny advisories=held browsers=free {settings}",
    ]


def _git(repository: Path, environment: Mapping[str, str], *arguments: str) -> str:
    """Run git in the throwaway repository and give its output; fail the test when git fails."""
    result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
        [GIT, *arguments],
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _arrange_branch(folder: Path, changes: Changes) -> tuple[Path, dict[str, str]]:
    """Arrange a throwaway main, its origin/main and a branch that makes the given changes.

    Args:
        folder: The test's own folder, which holds the repository and git's settings.
        changes: The files that the branch writes or deletes and commits.

    Returns:
        The repository, and the variables that keep git away from the developer's settings.
    """
    environment = isolated_git_environment(folder)
    repository = folder / "repository"
    repository.mkdir()
    _git(repository, environment, "init", "--quiet", "--initial-branch=main")
    write_changes(repository, FIRST_FILES)
    _git(repository, environment, "add", "--all")
    _git(repository, environment, "commit", "--quiet", "-m", "chore: start main")
    _git(repository, environment, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repository, environment, "switch", "--quiet", "--create", "task/one")
    write_changes(repository, changes)
    _git(repository, environment, "add", "--all")
    _git(repository, environment, "commit", "--quiet", "--allow-empty", "-m", "feat: a branch")
    return repository, environment


def _leave_as_committed(_repository: Path) -> None:
    """Change nothing between the branch's commit and the check."""


def _lose_the_files_of_main(repository: Path) -> None:
    """Delete the object in which git lists the files of main's commit, and keep the commit.

    git then still finds where the branch left main, and compares no file with that commit.
    """
    environment = isolated_git_environment(repository.parent)
    tree = _git(repository, environment, "rev-parse", "origin/main^{tree}").strip()
    (repository / ".git" / "objects" / tree[:2] / tree[2:]).unlink()


def _install_stand_in(folder: Path) -> Path:
    """Write the stand-in pre-commit into a folder of tools, and give that folder."""
    tools = folder / "bin"
    tools.mkdir()
    stand_in = tools / "pre-commit"
    stand_in.write_text(FAKE_PRE_COMMIT, encoding="utf-8")
    stand_in.chmod(0o755)
    return tools


def _run_check(
    folder: Path,
    changes: Changes,
    *,
    after_commit: Callable[[Path], None] = _leave_as_committed,
    failing: str = "",
    inherited_skip: str = "",
) -> CheckRun:
    """Run the check «pre-commit» on a throwaway branch with the stand-in pre-commit.

    Args:
        folder: The test's own folder, which holds the repository, the stand-in, its log, the
            check's own files and CARGO_HOME.
        changes: The files that the branch writes or deletes and commits.
        after_commit: What happens to the repository between that commit and the check.
        failing: The hook that fails, or an empty text.
        inherited_skip: The value of SKIP in the environment that starts the check.
    """
    repository, git_environment = _arrange_branch(folder, changes)
    after_commit(repository)
    log = folder / "hooks.log"
    log.touch()
    out = folder / "out"
    out.mkdir()
    queue_lock = folder / "cargo" / "advisory-dbs" / "pacha-queue.lock"
    queue_lock.parent.mkdir(parents=True)
    caches = folder / "caches"
    caches.mkdir()
    browser_waits = folder / "browser-waits"
    environment = git_environment | {
        "PATH": f"{_install_stand_in(folder)}{os.pathsep}{os.environ['PATH']}",
        "SKIP": inherited_skip,
        "CARGO_HOME": str(folder / "cargo"),
        "ADVISORY_QUEUE_SECONDS": "60",
        "QUEUE_LOCK": str(queue_lock),
        "PACHA_CHECK_CACHE": str(caches),
        "BROWSER_QUEUE_SECONDS": "60",
        "BROWSER_LOCK": str(caches / "browser-queue.lock"),
        # The queue writes one line per turn into this file, as check.sh's start sets it.
        "BROWSER_WAITS": str(browser_waits),
        "FAKE_HOOKS": " ".join(HOOKS),
        "FAKE_FAILING": failing,
        "FAKE_LOG": str(log),
    }
    # The run around the test may set these two: the tests read whether the check itself sets the
    # first, and the second would make this run one of the program's.
    for inherited in ("UV_NO_SYNC", "PACHA_CHECK_JOBS"):
        environment.pop(inherited, None)
    result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own function.
        [BASH, "-c", pre_commit_check(out, RUST_TARGET)],
        cwd=repository,
        env=environment,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
        timeout=120,
    )
    return CheckRun(
        status=result.returncode,
        log=result.stdout.splitlines(),
        hooks=log.read_text(encoding="utf-8").splitlines(),
        browser_turns=len(browser_waits.read_text().splitlines()) if browser_waits.exists() else 0,
    )


@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_only_the_hooks_that_no_check_covers_run_on_the_files_of_the_run(
    tmp_path: Path, changes: Changes, selection: str
) -> None:
    run = _run_check(tmp_path, changes)

    assert run.status == 0
    assert run.hooks == _uncovered_hooks_once(selection)
    assert run.browser_turns == 0


def test_the_log_names_each_left_out_hook_with_the_check_that_covers_it(tmp_path: Path) -> None:
    run = _run_check(tmp_path, {"core.py": "two"})

    left_out = [line for line in run.log if "is left out" in line]
    named = [line.split()[2] for line in left_out]
    assert sorted([*named, *UNCOVERED_HOOKS]) == sorted(HOOKS)
    assert "the hook tsc is left out, since the check window-types covers it" in left_out


@pytest.mark.parametrize("changes", STARTER_CHANGES)
def test_a_changed_file_that_starts_the_hooks_makes_every_hook_read_every_tracked_file(
    tmp_path: Path, changes: Changes
) -> None:
    run = _run_check(tmp_path, changes)

    assert run.status == 0
    assert run.log[0].startswith("a file that starts the hooks changed since ")
    assert run.hooks == _every_hook_once()
    assert run.browser_turns == 1


def test_a_changed_file_that_starts_the_hooks_counts_before_its_commit(tmp_path: Path) -> None:
    # An agent runs scripts/check.sh before the commit, when the change lies on the disk alone.
    run = _run_check(
        tmp_path,
        {"core.py": "two"},
        after_commit=lambda repository: write_changes(repository, {HOOK_SCRIPT: "scan twice"}),
    )

    assert run.status == 0
    assert run.hooks == _every_hook_once()


def test_a_comparison_that_git_cannot_make_leaves_no_hook_out(tmp_path: Path) -> None:
    run = _run_check(tmp_path, {"core.py": "two"}, after_commit=_lose_the_files_of_main)

    assert run.status == 0
    assert run.log[0].startswith("git could not compare the files that start the hooks with ")
    assert run.hooks == _every_hook_once()


def test_a_skip_from_the_environment_leaves_no_hook_out(tmp_path: Path) -> None:
    partial, whole = tmp_path / "partial", tmp_path / "whole"
    partial.mkdir()
    whole.mkdir()
    inherited = ",".join(HOOKS)

    of_the_files = _run_check(partial, {"core.py": "two"}, inherited_skip=inherited)
    of_every_hook = _run_check(whole, {HOOK_SCRIPT: "scan twice"}, inherited_skip=inherited)

    assert of_the_files.hooks == _uncovered_hooks_once("--files core.py")
    assert of_every_hook.hooks == _every_hook_once()


@pytest.mark.parametrize("failing_hook", UNCOVERED_HOOKS)
@pytest.mark.parametrize(("changes", "selection"), SELECTIONS)
def test_a_failing_hook_that_no_check_covers_fails_the_check(
    tmp_path: Path, changes: Changes, selection: str, failing_hook: str
) -> None:
    run = _run_check(tmp_path, changes, failing=failing_hook)

    assert run.status == 1
    assert run.hooks == _uncovered_hooks_once(selection)


@pytest.mark.parametrize("failing_hook", ["ruff-lint", "vitest", "cargo-deny"])
def test_a_failure_in_any_call_of_the_whole_try_fails_the_check_after_every_hook_ran(
    tmp_path: Path, failing_hook: str
) -> None:
    run = _run_check(tmp_path, {HOOK_SCRIPT: "scan twice"}, failing=failing_hook)

    assert run.status == 1
    assert run.hooks == _every_hook_once()
