"""Tests of the order in which scripts/check.sh starts the checks that measure time.

The journeys give each test 30 s of wall time, Electron's start included, and the benchmarks time
their rounds, so beside other checks on the same cores both would measure the load instead of
PACHA. On 13 November 2026, two journeys on main ran out of their 30 s beside 34 other checks,
while the same five journeys passed in 3.5 s alone (D-1119). The journeys therefore wait for every
other check, unless PACHA_JOURNEY_CORES gives them cores of their own. They then wait only for the
check «storybook», whose build they open, as the arbiter ruled on 24 December 2026 (D-1114).

Each test runs the script's own lines, from the one that sets the cores aside to the last `wait`,
with a stand-in for each check. A stand-in ends only once the script waits for it, so the order of
the events shows what the script waited for, however busy the computer is.
"""

import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.check_scripts import CHECK_SCRIPT, SCRIPTS, functions_of

BASH = shutil.which("bash") or "bash"
START_LINE = re.compile(r"^start (?P<name>\S+) .*$", re.MULTILINE)
SETS_CORES_ASIDE = "\nif ! set_journey_cores_aside; then\n"
LAST_WAIT = "\nwait\n"
# The stand-ins of uv and taskset let set_journey_cores_aside run whole: uv prints an invented list
# for each part, or an empty line for 99 cores, as on a computer that cannot spare them. It fails
# for the number «broken». taskset notes the list that it receives.
#
# Three gates hold the stand-ins of the checks. Every `wait` of the script opens the gate of
# «storybook», on descriptor 7. A `wait` that names no process, and so waits for every check, opens
# the gate of the others, on descriptor 8, and after the start of the journeys also theirs, on
# descriptor 9. A gate is a named pipe, and each stand-in takes one of the 99 lines that open it. A
# read gives up after 60 s, so a script that never waits for a check still ends. A `wait` that
# fails, as for an empty process id, has waited for nothing, so it is noted.
#
# `start` is the script's own function. A line of the events tells its call before the check begins.
# Each stand-in runs in the subshell of that function, as the check would, and notes when it finds
# the mark there that lets a step pass the browser queue.
STAND_INS = """
note() { echo "$*" >>"$EVENTS"; }
uv() {
  case "$*" in
    *broken*) return 1 ;;
    *=99) echo ;;
    *" checks "*) echo 0-15 ;;
    *) echo 16-19 ;;
  esac
}
taskset() { note "move to $2"; }
take_rust_target() { :; }
let_go_of_cache_slot() { :; }

mkfifo "$OUT/storybook-gate" "$OUT/others-gate" "$OUT/journeys-gate"
exec 7<>"$OUT/storybook-gate" 8<>"$OUT/others-gate" 9<>"$OUT/journeys-gate"
JOURNEYS_STARTED=
open_gate() { printf '\\n%.0s' {1..99} >&"$1"; }
wait() {
  open_gate 7
  if [ "$#" -eq 0 ]; then
    open_gate 8
    if [ -n "$JOURNEYS_STARTED" ]; then open_gate 9; fi
  fi
  builtin wait "$@" || note "failed wait"
}

eval "started_by_the_$(declare -f start)"
start() {
  note "start $1"
  if [ "$1" = journeys ]; then JOURNEYS_STARTED=yes; fi
  started_by_the_start "$@"
}
stand_in() {
  if [ -n "$STEP_HAS_OWN_CORES" ]; then note "pass the queue $1"; fi
  case $1 in
    storybook) read -r -t 60 -u 7 ;;
    journeys) read -r -t 60 -u 9 ;;
    benchmarks) ;;
    *) read -r -t 60 -u 8 ;;
  esac
  note "end $1"
}
"""

# The program runs scripts/check.sh only on the node, which runs Linux, so these tests skip the
# Windows and macOS jobs of systems.yml. The stand-in of taskset also lets the script move its
# shell, whose id comes from BASHPID, and macOS's bash 3.2 lacks that variable (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="the program runs scripts/check.sh only on the node, on Linux"
)


@dataclass(frozen=True)
class OrderedRun:
    """What one run of the script's own lines left behind.

    Attributes:
        status: The exit status of the run.
        output: What the run printed.
        events: The moves, the starts, the ends, the checks that would pass the browser queue and
            the waits that failed, in their order, such as «start journeys».
    """

    status: int
    output: str
    events: tuple[str, ...]

    def ended_before_the_start_of(self, check: str) -> set[str]:
        """Give the checks that had ended when the script started the given one."""
        earlier = self.events[: self.events.index(f"start {check}")]
        return {event.removeprefix("end ") for event in earlier if event.startswith("end ")}


def _every_check() -> set[str]:
    return set(START_LINE.findall(CHECK_SCRIPT.read_text(encoding="utf-8")))


def _run_script_lines(folder: Path, cores: str | None) -> OrderedRun:
    """Run the script's lines with a stand-in for each check.

    Args:
        folder: The test's own folder.
        cores: The value of PACHA_JOURNEY_CORES, or None to leave it out.

    Returns:
        What the run left behind.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    lines = script[script.index(SETS_CORES_ASIDE) : script.rindex(LAST_WAIT) + len(LAST_WAIT)]
    program = "\n".join(
        [
            "set -uo pipefail",
            f". {shlex.quote(str(SCRIPTS / 'lib' / 'browsers.sh'))}",
            f". {shlex.quote(str(SCRIPTS / 'lib' / 'pins.sh'))}",
            "CHECKS=()",
            f"start() {{\n{functions_of(script)['start']}}}",
            STAND_INS,
            START_LINE.sub(r"start \g<name> stand_in \g<name>", lines),
        ]
    )
    events = folder / "events"
    environment = {
        "PATH": "/usr/bin:/bin",
        "OUT": str(folder),
        "EVENTS": str(events),
    }
    if cores is not None:
        environment["PACHA_JOURNEY_CORES"] = cores
    done = subprocess.run(  # noqa: S603 -- the test runs check.sh's own lines in bash.
        [BASH, "-c", program],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    noted = events.read_text(encoding="utf-8").splitlines() if events.exists() else []
    assert "failed wait" not in noted, "the script waited for a process that it never started"
    return OrderedRun(done.returncode, done.stdout, tuple(noted))


@pytest.mark.parametrize("cores", [None, "", "99"], ids=["unset", "empty", "none-to-spare"])
def test_journeys_without_cores_of_their_own_start_once_every_other_check_has_ended(
    tmp_path: Path, cores: str | None
) -> None:
    run = _run_script_lines(tmp_path, cores)

    assert run.ended_before_the_start_of("journeys") == _every_check() - {"journeys", "benchmarks"}


def test_journeys_with_cores_of_their_own_start_once_the_storybook_alone_has_ended(
    tmp_path: Path,
) -> None:
    # Every other check, «tests» among them, still runs when the journeys start.
    run = _run_script_lines(tmp_path, "2")

    assert run.ended_before_the_start_of("journeys") == {"storybook"}


def test_no_check_beside_the_journeys_may_pass_the_browser_queue(tmp_path: Path) -> None:
    # Only check_journeys sets the mark, in its own subshell, and a stand-in replaces it here. With
    # the mark, window-tests would drive browsers beside those of other runs.
    run = _run_script_lines(tmp_path, "2")

    passing = [event for event in run.events if event.startswith("pass the queue ")]
    assert "end window-tests" in run.events
    assert not passing


@pytest.mark.parametrize("cores", [None, "2"], ids=["journeys-after", "journeys-beside"])
def test_the_benchmarks_start_last_once_everything_else_has_ended(
    tmp_path: Path, cores: str | None
) -> None:
    run = _run_script_lines(tmp_path, cores)

    assert run.ended_before_the_start_of("benchmarks") == _every_check() - {"benchmarks"}
    assert run.events[-1] == "end benchmarks"


def test_the_run_moves_to_the_cpus_of_the_other_checks_before_its_first_check(
    tmp_path: Path,
) -> None:
    run = _run_script_lines(tmp_path, "2")

    assert [event for event in run.events if event.startswith("move")] == ["move to 0-15"]
    assert run.events[0] == "move to 0-15"


def test_a_run_that_cannot_set_the_cores_aside_stops_before_its_first_check(
    tmp_path: Path,
) -> None:
    run = _run_script_lines(tmp_path, "broken")

    assert run.status == 1
    assert not run.events
    assert "PACHA_JOURNEY_CORES is «broken»" in run.output
