"""Tests that scripts/check.sh starts each timed check in a phase of its own.

A phase is the group of checks that the script starts before its next `wait`. The journeys
give each test 30 s of wall time, Electron's start included, and the benchmarks time their
rounds, so beside the other checks of a run both would measure the load instead of PACHA. On
13 November 2026, two journeys on main ran out of their 30 s beside 34 other checks, while the
same five journeys passed in 3.5 s alone (D-1119).
"""

import re
from pathlib import Path

import pytest

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"
START_LINE = re.compile(r"^start (?P<name>\S+) ")


def _phases(script: str) -> list[list[str]]:
    """Give the names of the checks that each phase of the script starts, in the script's order.

    Args:
        script: The text of a check script, whose `start` lines begin at the first column.

    Returns:
        One list per phase that starts at least one check.
    """
    phases: list[list[str]] = [[]]
    for line in script.splitlines():
        if line == "wait":
            phases.append([])
        elif match := START_LINE.match(line):
            phases[-1].append(match["name"])
    return [phase for phase in phases if phase]


@pytest.mark.parametrize("timed_check", ["journeys", "benchmarks"])
def test_a_timed_check_starts_alone_in_a_phase_of_its_own(timed_check: str) -> None:
    phases = _phases(CHECK_SCRIPT.read_text(encoding="utf-8"))

    holding = [phase for phase in phases if timed_check in phase]

    assert holding == [[timed_check]]


def test_the_timed_checks_start_after_every_other_check() -> None:
    phases = _phases(CHECK_SCRIPT.read_text(encoding="utf-8"))

    later_phases = phases[1:]

    assert later_phases == [["journeys"], ["benchmarks"]]
