"""Run clippy and cargo test of scripts/check.sh on two worktrees, one after the other, in one slot.

cargo counts a crate of the repository as built when none of its files is newer than the build
folder's last build, whichever worktree made that build. A slot of the lasting cache
«rust-target» that another worktree filled could therefore pass a worktree on the other's code.
check.sh's take_rust_target removes the repository's own crates from its slot before the first
build (D-1119). These tests run that function and the checks with the real cargo on two
worktrees of an invented crate. The second worktree's files are two hours older than the first
worktree's build, as an agent's files are when other runs used the slot after its last edit.
Only the second worktree's own fault can then fail its run.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
BASH = shutil.which("bash") or "bash"
CARGO = shutil.which("cargo")
FLOCK = shutil.which("flock")
# A crate this small builds in seconds; the deadline leaves a loaded node far more time.
DEADLINE_SECONDS = 600
# Two hours, the age of the second worktree's files when its run starts.
OLDER_SECONDS = 2 * 60 * 60
LOOPS_MANIFEST = """[package]
name = "invented-loops"
version = "0.0.0"
edition = "2024"
publish = false
"""
# The invented fuzz crate depends on no other crate, so cargo rebuilds it only when the run
# removes it from the slot too; a fuzz crate that depends on the loops is rebuilt with them.
FUZZ_MANIFEST = """[package]
name = "invented-loops-fuzz"
version = "0.0.0"
edition = "2024"
publish = false

[workspace]
members = ["."]
"""
# The body of each crate's function is the test's choice: a right one, a wrong answer that fails
# the test, or an unused variable that clippy refuses.
FUZZ_LIBRARY = "pub fn twice(value: u8) -> u8 {{\n{body}\n}}\n"
LOOPS_LIBRARY = """pub fn answer() -> u8 {{
{body}
}}

#[cfg(test)]
mod tests {{
    #[test]
    fn answer_is_one() {{
        assert_eq!(super::answer(), 1);
    }}
}}
"""
RIGHT = "    1"
WRONG_ANSWER = "    2"
UNUSED_VARIABLE = "    let unused = 1;\n    1"
RIGHT_TWICE = "    value * 2"
UNUSED_VARIABLE_TWICE = "    let unused = 1;\n    value * 2"

# The program runs scripts/check.sh only on the node, which runs Linux, with flock and cargo.
pytestmark = [
    pytest.mark.skipif(sys.platform != "linux", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
    pytest.mark.skipif(CARGO is None, reason="cargo is not on the PATH of this computer"),
]


def _function(name: str) -> str:
    """Give a function of scripts/check.sh, which opens and closes at the first column."""
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    found = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found, f"scripts/check.sh defines no function {name}"
    return found[0]


def _worktree(folder: Path, loops: str, fuzz: str, *, age: int = 0) -> Path:
    """Write the invented crate and its fuzz crate as a worktree holds them.

    Args:
        folder: The worktree's folder.
        loops: The body of the loops' function answer.
        fuzz: The body of the fuzz crate's function twice.
        age: How many seconds before now each file last changed.

    Returns:
        The worktree's folder.
    """
    files = {
        "rust/Cargo.toml": LOOPS_MANIFEST,
        "rust/src/lib.rs": LOOPS_LIBRARY.format(body=loops),
        "rust/fuzz/Cargo.toml": FUZZ_MANIFEST,
        "rust/fuzz/src/lib.rs": FUZZ_LIBRARY.format(body=fuzz),
    }
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    # cargo writes each lock file at its first build, so the test writes both first; a lock
    # file written during the run would be newer than the build that the run meets.
    for manifest in ("rust/Cargo.toml", "rust/fuzz/Cargo.toml"):
        _cargo(["generate-lockfile", "--manifest-path", manifest], folder)
    changed = time.time() - age
    for path in folder.rglob("*"):
        os.utime(path, (changed, changed))
    return folder


def _environment(folder: Path) -> dict[str, str]:
    """Give the variables of a run: the test's own caches and no build folder from outside."""
    environment = isolated_git_environment(folder) | {"PACHA_CHECK_CACHE": str(folder / "caches")}
    for name in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR"):
        environment.pop(name, None)
    return environment


def _cargo(arguments: list[str], folder: Path) -> None:
    """Run cargo in a worktree and fail the test when cargo fails."""
    result = subprocess.run(  # noqa: S603 -- the test runs cargo on its own invented crate.
        [CARGO or "cargo", *arguments],
        cwd=folder,
        env=_environment(folder.parent),
        capture_output=True,
        text=True,
        check=False,
        timeout=DEADLINE_SECONDS,
    )
    assert result.returncode == 0, result.stderr


def _bash(lines: list[str], worktree: Path, environment: dict[str, str]) -> tuple[int, str]:
    """Run take_rust_target of scripts/check.sh, then the given lines, in a worktree.

    Args:
        lines: The bash lines that follow the function's definition.
        worktree: The worktree's folder, beside the test's folder of caches.
        environment: The variables of the run.

    Returns:
        The status of the last line, and the run's output and errors.
    """
    program = "\n".join(
        [
            f". {shlex.quote(str(CACHES_LIBRARY))}",
            "RUST=rust/Cargo.toml",
            "FUZZ=rust/fuzz/Cargo.toml",
            _function("take_rust_target"),
            *lines,
        ]
    )
    result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own functions.
        [BASH, "-uo", "pipefail", "-c", program],
        cwd=worktree,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=DEADLINE_SECONDS,
    )
    return result.returncode, result.stdout + result.stderr


def _run_check(check: str, worktree: Path) -> tuple[int, str]:
    """Take the run's Rust build folder and run one Rust check of scripts/check.sh in it."""
    lines = [_function(check), "take_rust_target", check]
    return _bash(lines, worktree, _environment(worktree.parent))


@pytest.mark.parametrize(
    ("check", "loops", "fuzz", "message"),
    [
        ("check_cargo_test", WRONG_ANSWER, RIGHT_TWICE, "test tests::answer_is_one ... FAILED"),
        ("check_clippy", UNUSED_VARIABLE, RIGHT_TWICE, "unused variable: `unused`"),
        ("check_clippy", RIGHT, UNUSED_VARIABLE_TWICE, "unused variable: `unused`"),
    ],
    ids=["test in the loops", "clippy in the loops", "clippy in the fuzz crate"],
)
def test_a_run_fails_on_its_own_fault_in_a_slot_that_another_worktree_filled(
    tmp_path: Path, check: str, loops: str, fuzz: str, message: str
) -> None:
    filled_first = _worktree(tmp_path / "filled-first", RIGHT, RIGHT_TWICE)
    older = _worktree(tmp_path / "older", loops, fuzz, age=OLDER_SECONDS)
    slot = tmp_path / "caches" / "rust-target" / "1"
    first_status, first_output = _run_check(check, filled_first)

    status, output = _run_check(check, older)

    assert first_status == 0, first_output
    assert status != 0, output
    assert message in output
    assert f"cargo builds this repository's crates anew in {slot}" in output


def test_a_run_builds_in_its_worktree_when_cargo_cannot_clean_the_slot(tmp_path: Path) -> None:
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    # The stand-in cargo fails on every command, as cargo does on a manifest that it cannot read.
    stand_ins = tmp_path / "bin"
    stand_ins.mkdir()
    (stand_ins / "cargo").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (stand_ins / "cargo").chmod(0o755)
    environment = _environment(tmp_path)
    environment["PATH"] = f"{stand_ins}{os.pathsep}{environment['PATH']}"
    # A second shell takes a slot after the run, as the next check run would.
    lines = [
        "take_rust_target >/dev/null",
        'echo "$RUST_TARGET"',
        (
            f"bash -c '. {shlex.quote(str(CACHES_LIBRARY))}; take_cache_slot rust-target other"
            ' none >/dev/null; echo "$other"\''
        ),
    ]

    status, output = _bash(lines, worktree, environment)

    assert status == 0, output
    assert output.splitlines() == [
        str(worktree / "rust" / "target"),
        str(tmp_path / "caches" / "rust-target" / "1"),
    ]
