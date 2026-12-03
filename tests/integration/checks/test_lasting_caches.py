"""Run the lasting caches of scripts/lib/caches.sh and the check «mypy» with a real flock.

mypy's caches, one per system that mypy checks as, and the Rust build folder outlive a run and
serve every worktree of the clone. Each cache has four slots, and a run takes a slot that no other
run holds, so two runs at once never write one folder (D-1119). These tests point
PACHA_CHECK_CACHE at the test's own folder. A stand-in for mypy logs the system and the cache
folder that it receives, and holders in bash keep slots taken until the test lets them go. One
test runs the real mypy on two worktrees, to show that a slot never hides a file's own error.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
FLOCK = shutil.which("flock")
SLOTS = 4
# A holder reaches its slot within milliseconds. The deadline ends only a test whose holder
# never takes one, and leaves a loaded node far more time than it needs.
DEADLINE_SECONDS = 60.0
# A file offers no event to wait on, so the test reads it again every 10 ms.
POLL_SECONDS = 0.01
SYSTEMS = ("linux", "win32", "darwin")
# The stand-in for check.sh's `run`: it logs the system after --platform and the folder after
# --cache-dir, writes a file into the folder, and then waits until as many runs as WAIT_FOR have
# logged the same system, so runs that the test starts together overlap on each system. The
# deadline ends a run whose partner never comes.
STAND_IN = """
run() {
  local system= folder= deadline=$((SECONDS + 60))
  while [ $# -gt 0 ]; do
    case $1 in
      --platform) system=$2 ;;
      --cache-dir) folder=$2 ;;
    esac
    shift
  done
  echo "$system $folder" >>"$MYPY_LOG"
  mkdir -p "$folder" && echo written >>"$folder/entries"
  while [ "$(grep -c "^$system " "$MYPY_LOG")" -lt "$WAIT_FOR" ] && [ "$SECONDS" -lt "$deadline" ]
  do
    sleep 0.01
  done
}
"""
# The real mypy, from the test's own environment, in place of check.sh's `uv run --no-sync`.
REAL_MYPY = f"""
run() {{
  shift
  {shlex.quote(sys.executable)} -m mypy "$@"
}}
"""

# The program runs scripts/check.sh only on the node, which runs Linux and has flock (D-1119).
pytestmark = [
    pytest.mark.skipif(sys.platform != "linux", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
]


def _check_mypy() -> str:
    """Give the function check_mypy as scripts/check.sh defines it."""
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    found = re.search(r"^check_mypy\(\) \{\n.*?^\}$", script, re.MULTILINE | re.DOTALL)
    assert found, "scripts/check.sh defines no function check_mypy"
    return found[0]


def _bash(program: str, environment: Mapping[str, str], folder: Path) -> list[str]:
    """Run a bash program after the library of the caches and give its output's lines."""
    result = subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        [BASH, "-uo", "pipefail", "-c", f". {shlex.quote(str(CACHES_LIBRARY))}\n{program}"],
        cwd=folder,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=DEADLINE_SECONDS * 2,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def _wait_for(condition_met: Callable[[], bool]) -> None:
    """Read a condition until it holds; fail the test at the deadline."""
    deadline = time.monotonic() + DEADLINE_SECONDS
    while not condition_met():
        assert time.monotonic() < deadline, "the condition never held"
        time.sleep(POLL_SECONDS)


def _lines(path: Path) -> int:
    """Count the lines of a file that a holder may not have written yet."""
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


class Folders:
    """The test's own folders and the variables that point the caches at them.

    Attributes:
        root: The folder of the lasting caches, which PACHA_CHECK_CACHE names.
        out: The run's own folder, as build/checks/ is for check.sh.
        environment: The variables of every bash program of the test.
    """

    def __init__(self, folder: Path) -> None:
        """Arrange the folders under the test's own folder."""
        self.folder = folder
        self.root = folder / "caches"
        self.out = folder / "out"
        self.out.mkdir()
        self.log = folder / "mypy.log"
        self.log.touch()
        self.environment = isolated_git_environment(folder) | {
            "PACHA_CHECK_CACHE": str(self.root),
            "MYPY_LOG": str(self.log),
        }

    def start_check_mypy(
        self, wait_for: int, *, run: str = STAND_IN, worktree: Path | None = None
    ) -> "subprocess.Popen[str]":
        """Start check.sh's check_mypy, as one check run would.

        Args:
            wait_for: How many runs must log each system before this one goes on.
            run: The bash function that starts mypy: the stand-in or the real mypy.
            worktree: The folder that mypy checks, the test's own folder by default.
        """
        program = "\n".join(
            [
                f". {shlex.quote(str(CACHES_LIBRARY))}",
                f"OUT={shlex.quote(str(self.out))}",
                run,
                _check_mypy(),
                "check_mypy",
            ]
        )
        return subprocess.Popen(  # noqa: S603 -- the test runs bash on check.sh's own function.
            [BASH, "-uo", "pipefail", "-c", program],
            cwd=worktree or self.folder,
            env=dict(self.environment) | {"WAIT_FOR": str(wait_for)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def finish(self, run: "subprocess.Popen[str]") -> int:
        """Wait for a run of check_mypy and give its status; its output goes to pytest's capture."""
        output, errors = run.communicate(timeout=DEADLINE_SECONDS * 2)
        sys.stdout.write(output)
        sys.stderr.write(errors)
        return run.returncode

    def folders_used(self) -> dict[str, list[str]]:
        """Give the cache folders of each system's mypy runs, in the order the runs reached mypy."""
        used: dict[str, list[str]] = {system: [] for system in SYSTEMS}
        for line in self.log.read_text(encoding="utf-8").splitlines():
            system, folder = line.split(" ", 1)
            used[system].append(folder)
        return used

    def slot(self, cache: str, number: int) -> str:
        """Give the folder of a slot of a lasting cache."""
        return str(self.root / cache / str(number))

    @contextmanager
    def holders(self, count: int, *, name: str = "mypy") -> Iterator[list[str]]:
        """Hold slots of a lasting cache in bash processes until the block ends.

        Args:
            count: How many slots to take, one per holder.
            name: The cache's name.

        Yields:
            The folder that each holder took.
        """
        taken = self.folder / f"taken-{name}"
        release = self.folder / f"release-{name}"
        program = (
            f'take_cache_slot {name} folder none && echo "$folder" >>"$TAKEN"\n'
            'while [ ! -e "$RELEASE" ]; do sleep 0.01; done'
        )
        environment = dict(self.environment) | {"TAKEN": str(taken), "RELEASE": str(release)}
        processes = []
        for _ in range(count):
            processes.append(
                subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's library.
                    [BASH, "-c", f". {shlex.quote(str(CACHES_LIBRARY))}\n{program}"],
                    cwd=self.folder,
                    env=environment,
                    stdout=subprocess.DEVNULL,
                )
            )
            # Each holder takes its slot before the next starts, so the slots fill in order.
            _wait_for(lambda: _lines(taken) == len(processes))
        try:
            yield taken.read_text(encoding="utf-8").splitlines()
        finally:
            release.touch()
            for process in processes:
                process.wait(timeout=DEADLINE_SECONDS)


def test_two_mypy_runs_at_once_never_write_one_cache_of_any_system(tmp_path: Path) -> None:
    folders = Folders(tmp_path)

    runs = [folders.start_check_mypy(wait_for=2) for _ in range(2)]
    statuses = [folders.finish(run) for run in runs]

    used = folders.folders_used()
    assert statuses == [0, 0]
    assert {system: sorted(used[system]) for system in SYSTEMS} == {
        system: [folders.slot(f"mypy-{system}", 1), folders.slot(f"mypy-{system}", 2)]
        for system in SYSTEMS
    }


def test_a_later_mypy_run_finds_the_cache_of_each_system_that_an_earlier_run_left(
    tmp_path: Path,
) -> None:
    folders = Folders(tmp_path)

    for _ in range(2):
        assert folders.finish(folders.start_check_mypy(wait_for=1)) == 0

    first_slots = {system: folders.slot(f"mypy-{system}", 1) for system in SYSTEMS}
    assert folders.folders_used() == {system: [first_slots[system]] * 2 for system in SYSTEMS}
    assert all(
        (Path(slot) / "entries").read_text(encoding="utf-8") == "written\nwritten\n"
        for slot in first_slots.values()
    )


def test_a_system_uses_an_empty_cache_of_its_run_while_other_runs_hold_its_every_slot(
    tmp_path: Path,
) -> None:
    folders = Folders(tmp_path)

    with folders.holders(SLOTS, name="mypy-win32") as taken:
        status = folders.finish(folders.start_check_mypy(wait_for=1))

    assert status == 0
    assert taken == [folders.slot("mypy-win32", slot) for slot in range(1, SLOTS + 1)]
    assert folders.folders_used() == {
        "linux": [folders.slot("mypy-linux", 1)],
        "win32": [str(folders.out / "mypy-cache-win32")],
        "darwin": [folders.slot("mypy-darwin", 1)],
    }


def test_mypy_reads_the_folders_that_pyproject_lists_by_their_absolute_paths() -> None:
    listed = tomllib.loads((REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))
    folders = listed["tool"]["mypy"]["files"]

    handed = re.findall(r'"\$PWD/([^"]+)"', _check_mypy())

    assert handed == folders


def test_a_cache_that_another_worktree_filled_never_hides_a_files_own_error(
    tmp_path: Path,
) -> None:
    folders = Folders(tmp_path)
    # Both files have 13 bytes and one second of change, so only their paths and their content
    # tell their cache entries apart.
    worktrees = {"passes": "x: int = 123\n", "fails": "x: int = '1'\n"}
    for name, module in worktrees.items():
        for folder, file, text in (
            ("src", "mod.py", module),
            ("tests", "test_mod.py", "y = 1\n"),
            ("tools", "tool_mod.py", "z = 1\n"),
        ):
            path = tmp_path / name / folder / file
            path.parent.mkdir(parents=True)
            path.write_text(text, encoding="utf-8")
            os.utime(path, (1_764_590_400, 1_764_590_400))
        (tmp_path / name / "mypy.ini").write_text("[mypy]\n", encoding="utf-8")

    statuses: dict[str, int] = {}
    outputs: dict[str, str] = {}
    for name in worktrees:
        run = folders.start_check_mypy(1, run=REAL_MYPY, worktree=tmp_path / name)
        outputs[name], _ = run.communicate(timeout=DEADLINE_SECONDS * 2)
        statuses[name] = run.returncode

    assert statuses["passes"] == 0
    assert statuses["fails"] != 0
    assert all(f"{system}: src/mod.py:1: error" in outputs["fails"] for system in SYSTEMS)
    assert {slot.name for slot in (folders.root / "mypy-linux").iterdir()} == {"1", "1.lock"}


def test_a_slot_comes_free_once_its_holder_ends(tmp_path: Path) -> None:
    folders = Folders(tmp_path)
    with folders.holders(SLOTS):
        pass

    program = 'take_cache_slot mypy folder none\necho "$folder"'
    lines = _bash(program, folders.environment, tmp_path)

    assert lines[-1] == str(folders.root / "mypy" / "1")


def test_a_process_started_before_the_run_lets_go_keeps_the_slot_until_it_ends(
    tmp_path: Path,
) -> None:
    folders = Folders(tmp_path)
    release = tmp_path / "release-check"
    # The run takes the slot, starts a check that waits for the test, and lets go of its own
    # descriptor; a second run then takes a slot while the check still runs, as clippy does.
    program = (
        "take_cache_slot rust-target folder none >/dev/null\n"
        f"( while [ ! -e {shlex.quote(str(release))} ]; do sleep 0.01; done ) &\n"
        "let_go_of_cache_slot\n"
        f"bash -c '. {shlex.quote(str(CACHES_LIBRARY))}; take_cache_slot rust-target other none"
        ' >/dev/null; echo "$other"\'\n'
        f"touch {shlex.quote(str(release))}\n"
        "wait\n"
        "take_cache_slot rust-target last none >/dev/null\n"
        'echo "$last"'
    )

    beside_the_check, after_it = _bash(program, folders.environment, tmp_path)

    assert beside_the_check == str(folders.root / "rust-target" / "2")
    assert after_it == str(folders.root / "rust-target" / "1")


def test_a_process_started_after_the_run_lets_go_never_holds_the_slot(tmp_path: Path) -> None:
    folders = Folders(tmp_path)
    release = tmp_path / "release-other-check"
    program = (
        "take_cache_slot rust-target folder none >/dev/null\n"
        "let_go_of_cache_slot\n"
        f"( while [ ! -e {shlex.quote(str(release))} ]; do sleep 0.01; done ) &\n"
        f"bash -c '. {shlex.quote(str(CACHES_LIBRARY))}; take_cache_slot rust-target other none"
        ' >/dev/null; echo "$other"\'\n'
        f"touch {shlex.quote(str(release))}\n"
        "wait"
    )

    (beside_the_other_check,) = _bash(program, folders.environment, tmp_path)

    assert beside_the_other_check == str(folders.root / "rust-target" / "1")


def test_without_a_setting_every_worktree_of_a_clone_shares_one_folder_of_caches(
    tmp_path: Path,
) -> None:
    environment = isolated_git_environment(tmp_path)
    environment.pop("PACHA_CHECK_CACHE", None)
    clone = tmp_path / "clone"
    worktree = tmp_path / "worktree"
    for arguments, folder in (
        (["init", "--quiet", "--initial-branch=main", str(clone)], tmp_path),
        (["commit", "--quiet", "--allow-empty", "-m", "chore: start main"], clone),
        (["worktree", "add", "--quiet", "--detach", str(worktree)], clone),
    ):
        result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway clone.
            [GIT, *arguments], cwd=folder, env=environment, capture_output=True, check=False
        )
        assert result.returncode == 0, result.stderr

    roots = [_bash("cache_root", environment, folder) for folder in (clone, worktree)]

    assert roots == [[str(clone / ".git" / "pacha-checks")]] * 2
