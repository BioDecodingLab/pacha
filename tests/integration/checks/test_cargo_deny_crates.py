"""Tests that the check «cargo-deny» and the nightly audit read each crate that keeps rules.

The check «pre-commit» leaves the hook «cargo-deny» out, since the check «cargo-deny» of
scripts/check.sh covers it (D-1114). That check skips a branch that changes none of its inputs,
which test_dependency_checks_on_change.py beside this file tests. When it runs, it must read every
crate, and so must the step «rust-audit» of scripts/nightly.sh every night, or a new flaw or a
yanked version among the fuzz crate's dependencies would pass every check (D-1047, D-1119). A
failed audit of either crate must fail both: pyo3 and proptest sit only in the lock file of the
loops, so a flaw in one of them fails that audit alone. Each audit holds a turn in the queue of
scripts/lib/advisories.sh, since every check run on the node shares cargo-deny's advisory database.
The tests run the functions of both scripts with the real queue, in a CARGO_HOME of their own, and
a fake cargo that records its arguments and whether the queue was held.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.check_scripts import functions_of

REPOSITORY = Path(__file__).resolve().parents[3]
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


@dataclass(frozen=True)
class Audit:
    """A function of one of the two scripts that runs cargo-deny on both crates.

    Attributes:
        script: The script's path from the root of the repository.
        start: The line by which the script starts the audit.
        functions: The functions that the audit needs, itself last.
        audited_after_a_finding_in_the_loops: The manifests that the audit reads when the loops'
            own audit fails.
    """

    script: str
    start: str
    functions: tuple[str, ...]
    audited_after_a_finding_in_the_loops: tuple[str, ...]


CHECK = Audit(
    script="scripts/check.sh",
    start="start cargo-deny check_cargo_deny",
    functions=("check_cargo_deny",),
    audited_after_a_finding_in_the_loops=(LOOPS,),
)
# One night names the faults of both crates, since the next run of this step is a day away.
NIGHT = Audit(
    script="scripts/nightly.sh",
    start="step rust-audit rust_audit",
    functions=("deny_both_crates", "rust_audit"),
    audited_after_a_finding_in_the_loops=(LOOPS, FUZZ),
)
EACH_AUDIT = pytest.mark.parametrize(
    "audit", [pytest.param(CHECK, id="check"), pytest.param(NIGHT, id="night")]
)


def _program(audit: Audit) -> str:
    """Give a bash program that runs an audit as its script defines it, on a branch that needs it.

    The program sources the queue and takes from the script the variables that name a Cargo.toml
    at the first column, then the audit's functions. Its own skip_when_unchanged says that the
    branch changes an input, so the check runs in full.
    """
    script = (REPOSITORY / audit.script).read_text(encoding="utf-8")
    defined = functions_of(script)
    return "\n".join(
        [
            "set -uo pipefail",
            f". {shlex.quote(str(ADVISORIES_LIBRARY))}",
            *re.findall(r"^[A-Z_]+=\S+/Cargo\.toml$", script, re.MULTILINE),
            "RUST_DEPENDENCY_INPUTS=(rust/Cargo.lock)",
            "skip_when_unchanged() { return 1; }",
            *(f"{name}() {{\n{defined[name]}}}" for name in audit.functions),
            audit.functions[-1],
        ]
    )


def _run_audit(
    audit: Audit, folder: Path, failing_manifest: str | None
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run an audit with the fake cargo, and give its result and cargo's calls.

    Args:
        audit: The audit to run.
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
        [BASH, "-c", _program(audit)],
        cwd=REPOSITORY,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, calls.read_text(encoding="utf-8").splitlines()


@EACH_AUDIT
def test_the_audit_runs_the_whole_of_cargo_deny_on_each_crate_that_keeps_rules(
    tmp_path: Path, audit: Audit
) -> None:
    lines = (REPOSITORY / audit.script).read_text(encoding="utf-8").splitlines()
    crates = sorted(
        rules.parent.relative_to(REPOSITORY).joinpath("Cargo.toml").as_posix()
        for rules in [*REPOSITORY.glob("rust/deny.toml"), *REPOSITORY.glob("rust/*/deny.toml")]
    )

    result, calls = _run_audit(audit, tmp_path, failing_manifest=None)

    assert result.returncode == 0, result.stderr
    assert audit.start in lines
    assert crates == [LOOPS, FUZZ]
    assert calls == [f"deny --manifest-path {crate} check queue=held" for crate in crates]


@EACH_AUDIT
def test_a_finding_in_the_loops_fails_the_audit(tmp_path: Path, audit: Audit) -> None:
    result, calls = _run_audit(audit, tmp_path, failing_manifest=LOOPS)

    assert result.returncode == 1, result.stderr
    assert calls == [
        f"deny --manifest-path {crate} check queue=held"
        for crate in audit.audited_after_a_finding_in_the_loops
    ]


@EACH_AUDIT
def test_a_finding_in_the_fuzz_crate_fails_the_audit(tmp_path: Path, audit: Audit) -> None:
    result, calls = _run_audit(audit, tmp_path, failing_manifest=FUZZ)

    assert result.returncode == 1, result.stderr
    assert calls == [f"deny --manifest-path {crate} check queue=held" for crate in (LOOPS, FUZZ)]
