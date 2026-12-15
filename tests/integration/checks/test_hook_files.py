"""Tests that the check «pre-commit» hands the hooks only the files that a run changes.

Each test arranges a throwaway repository with a main, an origin/main and often a branch. It
then runs the function check_pre_commit of scripts/check.sh with the real pre-commit and four
hooks that record what they receive. On a branch, the hooks read each tracked file that differs
on disk from where the branch left main; on main, the files of its last merge; and a run without
a base fails (D-1119). The third hook has the id vitest, which the check runs after the others,
in the queue of scripts/lib/browsers.sh, on the TypeScript files of the same list. The fourth
has the id cargo-deny, which the check runs last, in the queue of scripts/lib/advisories.sh, on
the Cargo files of the same list. One test adds a hook that fails, and the check must then fail
too. Each test keeps its own folder, git settings, pre-commit store and queues.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
BASE_LIBRARY = REPOSITORY / "scripts" / "lib" / "base.sh"
ADVISORIES_LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
BROWSERS_LIBRARY = REPOSITORY / "scripts" / "lib" / "browsers.sh"
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
# The tests run from the environment that uv builds from the lock file, so the folder of this
# Python holds the locked pre-commit 4.7.0, the version that check.sh runs.
TOOLS = Path(sys.executable).parent

# The hooks' command: one line per call with the PRE_COMMIT_NO_CONCURRENCY that the call saw,
# then one line per file with the file's text as the hook read it on disk.
RECORDER = """import os, sys
from pathlib import Path
with Path(sys.argv[1]).open("a", encoding="utf-8") as log:
    log.write("call\\t" + os.environ.get("PRE_COMMIT_NO_CONCURRENCY", "unset") + "\\n")
    for name in sys.argv[2:]:
        log.write("file\\t" + name + "\\t" + Path(name).read_text(encoding="utf-8") + "\\n")
"""
# «files» receives every file, as Ruff or the names check do. «project» reads no file names and
# runs whole once the list holds a Python file, as the hook «mypy» does. «vitest» and
# «cargo-deny» keep the id and the file pattern of the real hooks, since the check names each
# id in a call of its own.
HOOKS = """repos:
  - repo: local
    hooks:
      - id: files
        name: records each file it receives
        language: unsupported
        entry: {files}
      - id: project
        name: runs whole, as mypy does
        language: unsupported
        entry: {project}
        files: \\.py$
        pass_filenames: false
      - id: vitest
        name: records each TypeScript file it receives, as vitest runs their tests
        language: unsupported
        entry: {vitest}
        files: \\.(ts|tsx|mts|cts)$
      - id: cargo-deny
        name: records each Cargo file it receives, as cargo-deny reads its crate
        language: unsupported
        entry: {cargo_deny}
        files: (^|/)(Cargo\\.(toml|lock)|deny\\.toml)$
"""
# A hook that fails on every run, as a hook does when it finds a flaw. pre-commit still runs
# every other hook to its end, so «files» records what the run handed the hooks.
FAILING_HOOK = """      - id: fails
        name: fails as a hook that finds a flaw
        language: unsupported
        entry: 'false'
"""
FIRST_FILES = {"kept.txt": "kept", "changed.txt": "first", "gone.txt": "gone", "core.py": "one"}

pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="the program runs scripts/check.sh only on the node, which runs Linux",
)


def _function(script: str, name: str) -> str:
    """Give the whole definition of one shell function of scripts/check.sh.

    The definition opens with `name() {` and closes with `}`, both at the first column.
    """
    found = re.search(rf"^{re.escape(name)}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found, f"scripts/check.sh defines no function {name}"
    return found[0]


def _assignment(script: str, name: str) -> str:
    """Give the line of scripts/check.sh that sets one variable at the first column."""
    found = re.search(rf"^{re.escape(name)}=.*$", script, re.MULTILINE)
    assert found, f"scripts/check.sh sets no variable {name}"
    return found[0]


def _environment(folder: Path) -> dict[str, str]:
    """Give git its own settings, and pre-commit its own store and queues."""
    environment = isolated_git_environment(folder)
    return environment | {
        "PRE_COMMIT_HOME": str(folder / "pre-commit-home"),
        "CARGO_HOME": str(folder / "cargo"),
        "PACHA_CHECK_CACHE": str(folder / "caches"),
        "PATH": f"{TOOLS}{os.pathsep}{environment.get('PATH', '')}",
    }


def _run(
    command: list[str], folder: Path, environment: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- the test runs git, bash and the repository's scripts.
        command, cwd=folder, env=environment, capture_output=True, text=True, check=False
    )


@dataclass(frozen=True)
class Throwaway:
    """A throwaway repository with the folder of its logs and its own environment.

    Attributes:
        repository: The repository, whose main holds FIRST_FILES and the hooks file.
        logs: The folder of the hooks' logs and of the check's own files.
        environment: The variables of every command that a test runs in the repository.
    """

    repository: Path
    logs: Path
    environment: Mapping[str, str]

    def git(self, *arguments: str) -> str:
        """Run git in the repository and give its output; fail the test when git fails."""
        result = _run([GIT, *arguments], self.repository, self.environment)
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def write(self, name: str, text: str) -> None:
        """Write one file of the repository, with its folders."""
        path = self.repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> None:
        """Commit every change on disk, deletions included."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)

    def point_origin_main_here(self) -> None:
        """Set origin/main to HEAD, as a fetch after a merge would."""
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def check_pre_commit(self) -> subprocess.CompletedProcess[str]:
        """Run check.sh's own check_pre_commit in the repository.

        check.sh's `run` prefixes `uv run --no-sync`; here the PATH gives the locked tools.
        """
        check = CHECK_SCRIPT.read_text(encoding="utf-8")
        script = "\n".join(
            [
                "set -uo pipefail",
                f". {shlex.quote(str(ADVISORIES_LIBRARY))}",
                f". {shlex.quote(str(BASE_LIBRARY))}",
                f". {shlex.quote(str(CACHES_LIBRARY))}",
                f". {shlex.quote(str(BROWSERS_LIBRARY))}",
                f"OUT={shlex.quote(str(self.logs))}",
                # check.sh takes the run's slot of the Rust build folder before this check.
                f"RUST_TARGET={shlex.quote(str(self.logs / 'rust-target'))}",
                'run() { "$@"; }',
                _assignment(check, "VITEST_HOOK_FILES"),
                _function(check, "selection_reaches"),
                _function(check, "check_pre_commit"),
                "check_pre_commit",
            ]
        )
        return _run([BASH, "-c", script], self.repository, self.environment)

    def calls(self, hook: str) -> list[str]:
        """Give the PRE_COMMIT_NO_CONCURRENCY that each call of a hook saw, in call order."""
        return [line.split("\t")[1] for line in self._log(hook) if line.startswith("call\t")]

    def received(self, hook: str) -> dict[str, str]:
        """Give each file that a hook received, with its text as the hook read it."""
        files = [line.split("\t") for line in self._log(hook) if line.startswith("file\t")]
        return {name: text for _, name, text in files}

    def _log(self, hook: str) -> list[str]:
        log = self.logs / f"{hook}.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.fixture
def throwaway(tmp_path: Path) -> Iterator[Throwaway]:
    repository, logs = tmp_path / "repository", tmp_path / "logs"
    repository.mkdir()
    logs.mkdir()
    world = Throwaway(repository, logs, _environment(tmp_path))
    recorder = tmp_path / "recorder.py"
    recorder.write_text(RECORDER, encoding="utf-8")

    def entry(hook: str) -> str:
        command = shlex.join([sys.executable, str(recorder), str(logs / f"{hook}.log")])
        # A JSON string is a quoted YAML string, so no character of the path can break the file.
        return json.dumps(command)

    world.git("init", "--quiet", "--initial-branch=main")
    hooks = HOOKS.format(
        files=entry("files"),
        project=entry("project"),
        vitest=entry("vitest"),
        cargo_deny=entry("cargo-deny"),
    )
    world.write(".pre-commit-config.yaml", hooks)
    for name, text in FIRST_FILES.items():
        world.write(name, text)
    world.commit("chore: start main")
    world.point_origin_main_here()
    yield world
    shutil.rmtree(tmp_path / "pre-commit-home", ignore_errors=True)


def _merge_a_branch(world: Throwaway) -> None:
    """Merge a branch that changes changed.txt and adds added.txt, after main changed kept.txt.

    The merge's first parent then holds kept.txt's change, so only the branch's two files
    differ between that parent and the merge.
    """
    world.git("switch", "--quiet", "--create", "task/merged")
    world.write("changed.txt", "merged")
    world.write("added.txt", "added")
    world.commit("feat: change two files")
    world.git("switch", "--quiet", "main")
    world.write("kept.txt", "changed on main")
    world.commit("fix: change main first")
    world.git("merge", "--quiet", "--no-ff", "-m", "Merge the branch", "task/merged")


def test_a_branch_hands_the_hooks_only_the_files_that_it_changes(throwaway: Throwaway) -> None:
    throwaway.git("switch", "--quiet", "--create", "task/one")
    throwaway.write("changed.txt", "second")
    throwaway.write("added.txt", "added")
    (throwaway.repository / "gone.txt").unlink()
    throwaway.commit("feat: change, add and delete")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.received("files") == {"changed.txt": "second", "added.txt": "added"}
    assert throwaway.calls("files") == ["1"]


def test_a_branch_hands_the_hooks_its_tracked_files_as_they_stand_on_disk(
    throwaway: Throwaway,
) -> None:
    # A stash would hand the hook the committed text of changed.txt, and --from-ref would leave
    # staged.txt out of the list, so the texts on disk show that the check used neither.
    # untracked.txt stays out, as git's own list of files left it out of every earlier run.
    throwaway.git("switch", "--quiet", "--create", "task/one")
    throwaway.write("changed.txt", "committed")
    throwaway.commit("feat: change one file")
    throwaway.write("changed.txt", "on disk")
    throwaway.write("staged.txt", "staged")
    throwaway.git("add", "staged.txt")
    throwaway.write("untracked.txt", "never added")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.received("files") == {"changed.txt": "on disk", "staged.txt": "staged"}
    assert throwaway.git("diff", "--name-only") == "changed.txt"
    assert throwaway.git("diff", "--cached", "--name-only") == "staged.txt"
    assert throwaway.git("ls-files", "--others") == "untracked.txt"


@pytest.mark.parametrize("main_moved", [False, True], ids=["origin-main-at-head", "main-moved"])
def test_main_hands_the_hooks_the_files_of_its_last_merge(
    throwaway: Throwaway, *, main_moved: bool
) -> None:
    _merge_a_branch(throwaway)
    throwaway.point_origin_main_here()
    if main_moved:
        # Another merge lands while the program still checks the first one.
        throwaway.write("kept.txt", "a later merge")
        throwaway.commit("fix: a later merge")
        throwaway.point_origin_main_here()
        throwaway.git("checkout", "--quiet", "--detach", "HEAD~1")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.received("files") == {"changed.txt": "merged", "added.txt": "added"}


@pytest.mark.parametrize(
    ("arrange", "message"),
    [
        ("no-origin-main", "holds no origin/main"),
        ("unrelated-branch", "share no commit"),
        ("main-without-a-parent", "has no parent"),
    ],
)
def test_a_run_without_a_base_fails_and_runs_no_hook(
    throwaway: Throwaway, arrange: str, message: str
) -> None:
    if arrange == "no-origin-main":
        throwaway.git("update-ref", "-d", "refs/remotes/origin/main")
    elif arrange == "unrelated-branch":
        throwaway.git("switch", "--quiet", "--orphan", "task/unrelated")
        throwaway.write("core.py", "unrelated")
        throwaway.commit("feat: start apart from main")

    result = throwaway.check_pre_commit()

    assert result.returncode == 1
    assert message in result.stdout
    assert throwaway.calls("files") == []


@pytest.mark.parametrize(
    ("changed", "calls"), [("core.py", ["1"]), ("changed.txt", [])], ids=["python", "text"]
)
def test_a_whole_project_hook_runs_once_only_when_the_files_hold_one_of_its_files(
    throwaway: Throwaway, changed: str, calls: list[str]
) -> None:
    throwaway.git("switch", "--quiet", "--create", "task/one")
    throwaway.write(changed, "second")
    throwaway.write("added.txt", "added")
    throwaway.commit("feat: change two files")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.calls("project") == calls


@pytest.mark.parametrize(
    ("changes", "received"),
    [
        ({"changed.txt": "second"}, {}),
        (
            {"changed.txt": "second", "rust/Cargo.toml": "[package]"},
            {"rust/Cargo.toml": "[package]"},
        ),
    ],
    ids=["no-cargo-file", "cargo-file"],
)
def test_the_hook_cargo_deny_runs_once_only_on_the_cargo_files_of_the_list(
    throwaway: Throwaway, changes: dict[str, str], received: dict[str, str]
) -> None:
    throwaway.git("switch", "--quiet", "--create", "task/one")
    for name, text in changes.items():
        throwaway.write(name, text)
    throwaway.commit("feat: change the files of the case")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.received("cargo-deny") == received
    assert throwaway.calls("cargo-deny") == (["1"] if received else [])


@pytest.mark.parametrize(
    ("changes", "received"),
    [
        ({"view.ts": "export {};", "core.py": "two"}, {"view.ts": "export {};"}),
        ({"view.ts": "export {};"}, {"view.ts": "export {};"}),
        ({"core.py": "two"}, {}),
    ],
    ids=["typescript-file", "only-a-typescript-file", "no-typescript-file"],
)
def test_the_hook_vitest_runs_once_in_its_turn_only_on_the_typescript_files_of_the_list(
    throwaway: Throwaway, changes: dict[str, str], received: dict[str, str]
) -> None:
    throwaway.git("switch", "--quiet", "--create", "task/one")
    for name, text in changes.items():
        throwaway.write(name, text)
    throwaway.commit("feat: change the files of the case")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert throwaway.received("vitest") == received
    assert throwaway.calls("vitest") == (["1"] if received else [])
    assert ("browser queue: the step waited" in result.stdout) == bool(received)


def test_a_branch_that_changes_no_file_hands_the_hooks_every_file(throwaway: Throwaway) -> None:
    throwaway.git("switch", "--quiet", "--create", "task/empty")
    throwaway.commit("chore: change nothing")

    result = throwaway.check_pre_commit()

    assert result.returncode == 0, result.stdout
    assert "every hook reads every tracked file" in result.stdout
    assert set(throwaway.received("files")) == {".pre-commit-config.yaml", *FIRST_FILES}
    assert throwaway.calls("files") == ["1"]


@pytest.mark.parametrize(
    ("changes", "received"),
    [({"changed.txt": "second"}, {"changed.txt"}), ({}, {".pre-commit-config.yaml", *FIRST_FILES})],
    ids=["one-changed-file", "no-changed-file"],
)
def test_a_failing_hook_fails_the_check(
    throwaway: Throwaway, changes: dict[str, str], received: set[str]
) -> None:
    # The check gates every merge (D-1103), so it must hand back the hooks' failure from each of
    # its two calls of pre-commit. One changed file also sits on the boundary between the list
    # and the fallback to --all-files, so the files that the hooks received tell the two apart.
    config = throwaway.repository / ".pre-commit-config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + FAILING_HOOK, encoding="utf-8")
    throwaway.commit("chore: add a hook that fails")
    throwaway.point_origin_main_here()
    throwaway.git("switch", "--quiet", "--create", "task/one")
    for name, text in changes.items():
        throwaway.write(name, text)
    throwaway.commit("feat: change one file or none")

    result = throwaway.check_pre_commit()

    assert result.returncode == 1, result.stdout
    assert set(throwaway.received("files")) == received


def _head_is_on_main(world: Throwaway) -> bool:
    script = f". {shlex.quote(str(BASE_LIBRARY))} && head_is_on_main"
    return _run([BASH, "-c", script], world.repository, world.environment).returncode == 0


@pytest.mark.parametrize(
    ("arrange", "on_main"),
    [("main", True), ("branch", False), ("main-moved", True), ("no-origin-main", False)],
)
def test_head_is_on_main_tells_a_branch_from_main(
    throwaway: Throwaway, arrange: str, *, on_main: bool
) -> None:
    if arrange == "branch":
        throwaway.git("switch", "--quiet", "--create", "task/one")
        throwaway.commit("feat: one commit")
    elif arrange == "main-moved":
        throwaway.commit("fix: a later merge")
        throwaway.point_origin_main_here()
        throwaway.git("checkout", "--quiet", "--detach", "HEAD~1")
    elif arrange == "no-origin-main":
        throwaway.git("update-ref", "-d", "refs/remotes/origin/main")

    assert _head_is_on_main(throwaway) is on_main


# Each step of a history writes a path with one of four texts or deletes it. The paths hold a
# space, a folder and a letter outside ASCII, which git would quote without -z.
PATHS = ("a.txt", "b.txt", "docs/c.md", "src/d.py", "with space.txt", "año.txt")
STEP = st.tuples(st.sampled_from(PATHS), st.none() | st.integers(0, 3))
STEPS = st.lists(STEP, max_size=4)


def _apply(
    world: Throwaway, state: dict[str, int], steps: Sequence[tuple[str, int | None]]
) -> None:
    """Write or delete each path of the steps on disk, and keep `state` equal to the disk."""
    for name, text in steps:
        if text is None:
            state.pop(name, None)
            (world.repository / name).unlink(missing_ok=True)
        else:
            state[name] = text
            world.write(name, f"text {text}")


@settings(max_examples=20)
@given(
    first=st.dictionaries(st.sampled_from(PATHS), st.integers(0, 3), min_size=1),
    later_on_main=STEPS,
    branch_commits=st.lists(STEPS, min_size=1, max_size=3),
    on_disk=STEPS,
)
def test_a_branch_lists_each_tracked_file_whose_text_on_disk_differs_from_main(
    first: dict[str, int],
    later_on_main: list[tuple[str, int | None]],
    branch_commits: list[list[tuple[str, int | None]]],
    on_disk: list[tuple[str, int | None]],
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        world = Throwaway(Path(folder) / "repository", Path(folder), _environment(Path(folder)))
        world.repository.mkdir()
        world.git("init", "--quiet", "--initial-branch=main")
        base = dict(first)
        _apply(world, {}, list(first.items()))
        world.commit("chore: start main")
        split = world.git("rev-parse", "HEAD")
        _apply(world, {}, later_on_main)
        world.commit("fix: main moves on")
        world.point_origin_main_here()
        world.git("switch", "--quiet", "--force", "--create", "task/drawn", split)
        state = dict(base)
        for steps in branch_commits:
            _apply(world, state, steps)
            world.commit("feat: one drawn commit")
        tracked = set(state)
        _apply(world, state, on_disk)
        script = f'. {shlex.quote(str(BASE_LIBRARY))} && changed_files "$(run_base)"'

        listed = _run([BASH, "-c", script], world.repository, world.environment).stdout

    changed = {name for name in tracked & set(state) if state[name] != base.get(name)}
    assert sorted(filter(None, listed.split("\0"))) == sorted(changed)
