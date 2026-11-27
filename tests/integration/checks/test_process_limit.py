"""Tests that scripts/check.sh and scripts/nightly.sh lift their soft limit of processes first.

All agents on the node run under one account, whose soft limit of processes is 4,096. Linux
lets a process start a thread only while the account runs fewer threads than that limit. In the
nightly run of 19 November 2026 and in a pull request's checks of 26 November 2026, rclone
therefore ended with code 2 as it started, and the cloud store's tests failed (D-1119). Each
script raises the soft limit to the hard limit, which needs no privilege, before any command
but `set`.
"""

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

BASH = shutil.which("bash") or "bash"
SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
_LIFT = "ulimit -S -u "
# Comments, blank lines and bash's own settings start no process, so only they may come before
# the lift.
_BEFORE_THE_LIFT = ("#", "set ")

# The program runs both scripts only on the node, which runs Linux, so these tests skip the
# Windows job of systems.yml (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="the program runs scripts/check.sh and scripts/nightly.sh only on the node, on Linux",
)


@dataclass(frozen=True)
class Script:
    """A script of the node and the line that starts its first check.

    Attributes:
        name: The file name of the script in scripts/.
        first_check: The start of the line that launches the script's first check.
    """

    name: str
    first_check: str


# check.sh launches each check with `start`, and nightly.sh each step with `step`.
CHECK_SCRIPTS = (Script("check.sh", "start "), Script("nightly.sh", "step "))


def _lines(script: Script) -> list[str]:
    return (SCRIPTS / script.name).read_text(encoding="utf-8").splitlines()


def _first_line_index(lines: list[str], prefix: str) -> int:
    """Give the index of the first line that starts with the prefix, or -1 when none does."""
    return next((index for index, line in enumerate(lines) if line.startswith(prefix)), -1)


@pytest.mark.parametrize("script", CHECK_SCRIPTS, ids=lambda script: script.name)
def test_the_script_lifts_the_limit_before_it_installs_or_runs_anything(script: Script) -> None:
    lines = _lines(script)

    lifted = _first_line_index(lines, _LIFT)
    installed = _first_line_index(lines, "if ! uv sync")
    first_check = _first_line_index(lines, script.first_check)
    commands_before = [
        line
        for line in lines[: max(lifted, 0)]
        if line.strip() and not line.startswith(_BEFORE_THE_LIFT)
    ]

    assert -1 < lifted < installed < first_check
    assert commands_before == []


@pytest.mark.parametrize("script", CHECK_SCRIPTS, ids=lambda script: script.name)
def test_the_lift_reaches_the_hard_limit_from_a_soft_limit_of_one_process(script: Script) -> None:
    lines = _lines(script)
    lift = lines[_first_line_index(lines, _LIFT)]

    # A soft limit of one leaves this account no process to start, so the lift passes only
    # while it runs inside bash without starting one. The same bash prints both limits, since
    # macOS may lower the hard limit when a process sets its limit of processes.
    shown = subprocess.run(  # noqa: S603 -- the test runs the script's own line in bash.
        [BASH, "-c", f"ulimit -S -u 1; {lift}; ulimit -S -u; ulimit -H -u"],
        capture_output=True,
        text=True,
        check=True,
    )
    soft, hard = shown.stdout.split()

    assert soft == hard
