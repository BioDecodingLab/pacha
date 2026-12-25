"""Tests that the check «cargo-deny» of scripts/check.sh reads each crate that keeps rules.

The check «pre-commit» leaves the hook «cargo-deny» out, since the check «cargo-deny» covers it
(D-1114). At a commit, the hook reads a crate only when the commit changes its Cargo files or its
deny.toml. The script's own check must therefore read every crate on every run, or a new flaw or a
yanked version among the fuzz crate's dependencies would pass every check (D-1047, D-1119).
A failed audit of either crate must fail the check: pyo3 and proptest sit only in the lock
file of the loops, so a flaw in one of them fails that audit alone. Each audit waits for its
turn in the queue of scripts/lib/advisories.sh, since every check run on the node shares
cargo-deny's advisory database. The tests run the script's function with the real queue, in a
CARGO_HOME of their own, and a fake cargo that records its arguments and whether the queue was
held.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
ADVISORIES_LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
BASH = shutil.which("bash") or "bash"
FLOCK = shutil.which("flock")
LOOPS = "rust/Cargo.toml"
FUZZ = "rust/fuzz/Cargo.toml"
# The fake cargo writes its arguments and the state of the queue, one call per line. It fails on
# the manifest that CARGO_FAILS names, as cargo-deny fails on a crate with a flaw, and succeeds
# otherwise.
FAKE_CARGO = """#!/bin/sh
flock --nonblock --conflict-exit-code 75 "$QUEUE_LOCK" true
case $? in 0) queue=free ;; 75) queue=held ;; *) queue=unreadable ;; esac
echo "$* queue=$queue" >>"$CARGO_CALLS"
case "$*" in
  *"--manifest-path ${CARGO_FAILS:-no manifest} "*) exit 1 ;;
esac
"""

pytestmark = [
    pytest.mark.skipif(
        sys.platform != "linux",
        reason="the program runs scripts/check.sh only on the node, which runs Linux",
    ),
    pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer"),
]


def _check_cargo_deny(script: str) -> str:
    """Give the queue, the manifest variables and the function check_cargo_deny of a script.

    The variables name a Cargo.toml at the first column, and the function opens with
    `check_cargo_deny() {` and closes with `}`, both at the first column.
    """
    variables = re.findall(r"^[A-Z_]+=\S+/Cargo\.toml$", script, re.MULTILINE)
    function = re.search(r"^check_cargo_deny\(\) \{\n.*?^\}$", script, re.MULTILINE | re.DOTALL)
    assert function, "scripts/check.sh defines no function check_cargo_deny"
    queue = f". {shlex.quote(str(ADVISORIES_LIBRARY))}"
    return "\n".join([queue, *variables, function[0], "check_cargo_deny"])


def _run_check_cargo_deny(
    folder: Path, failing_manifest: str | None
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run check_cargo_deny with the fake cargo, and give its result and cargo's calls.

    Args:
        folder: The test's own folder, which holds the fake cargo, its log of calls and
            CARGO_HOME.
        failing_manifest: The manifest on which the fake cargo fails, or None for a run
            in which every audit passes.

    Returns:
        The finished bash process and, for each call to cargo in order, its arguments and
        whether the queue was held.
    """
    cargo = folder / "cargo"
    cargo.write_text(FAKE_CARGO, encoding="utf-8")
    cargo.chmod(0o755)
    calls = folder / "calls"
    calls.touch()
    cargo_home = folder / "cargo-home"
    environment = os.environ | {
        "PATH": f"{folder}{os.pathsep}{os.environ.get('PATH', '')}",
        "CARGO_CALLS": str(calls),
        "CARGO_HOME": str(cargo_home),
        "ADVISORY_QUEUE_SECONDS": "60",
        "QUEUE_LOCK": str(cargo_home / "advisory-dbs" / "pacha-queue.lock"),
    }
    environment.pop("CARGO_FAILS", None)
    if failing_manifest is not None:
        environment["CARGO_FAILS"] = failing_manifest

    result = subprocess.run(  # noqa: S603 -- the test runs bash over the repository's own script.
        [BASH, "-c", _check_cargo_deny(CHECK_SCRIPT.read_text(encoding="utf-8"))],
        cwd=REPOSITORY,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, calls.read_text(encoding="utf-8").splitlines()


def test_the_check_runs_cargo_deny_on_each_crate_that_keeps_rules(tmp_path: Path) -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    crates = sorted(
        rules.parent.relative_to(REPOSITORY).joinpath("Cargo.toml").as_posix()
        for rules in [*REPOSITORY.glob("rust/deny.toml"), *REPOSITORY.glob("rust/*/deny.toml")]
    )

    result, calls = _run_check_cargo_deny(tmp_path, failing_manifest=None)

    assert result.returncode == 0, result.stderr
    assert re.search(r"^start cargo-deny check_cargo_deny$", script, re.MULTILINE)
    assert crates == [LOOPS, FUZZ]
    assert calls == [f"deny --manifest-path {crate} check queue=held" for crate in crates]


@pytest.mark.parametrize(
    ("failing_manifest", "audited"),
    [
        pytest.param(LOOPS, [LOOPS], id="loops-crate-fails"),
        pytest.param(FUZZ, [LOOPS, FUZZ], id="fuzz-crate-fails"),
    ],
)
def test_the_check_fails_when_the_audit_of_either_crate_fails(
    tmp_path: Path, failing_manifest: str, audited: list[str]
) -> None:
    result, calls = _run_check_cargo_deny(tmp_path, failing_manifest)

    assert result.returncode == 1, result.stderr
    assert calls == [f"deny --manifest-path {crate} check queue=held" for crate in audited]
