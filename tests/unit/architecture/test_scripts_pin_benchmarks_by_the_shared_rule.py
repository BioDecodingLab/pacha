"""Tests that scripts/check.sh and scripts/nightly.sh pin their timed steps by one shared rule.

Until 27 November 2026, both scripts took the last four CPUs of the affinity in code of their own,
and the nightly run gave mutmut the other hardware threads of those CPUs' cores, which share
their execution units (D-1119). The rule now lives in tools/benchmark_cores.py, and
scripts/lib/pins.sh hands its lists to taskset, those of the journeys' own cores included. These
tests read both scripts and fail when either pins a step by any other code, such as a taskset,
nproc or sched_getaffinity of its own. tests/integration/checks/test_benchmark_pins.py runs the
pins of both scripts.
"""

import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
PIN_SETTER = re.compile(r"\bpin_for (?P<part>benchmarks|others) (?P<array>\w+)")
OWN_PINNING = re.compile(r"\b(taskset|nproc|sched_getaffinity|sched_setaffinity)\b")


def _commands(script: Path) -> list[str]:
    """Give the script's lines without comments, each continued line joined to the next.

    Args:
        script: A bash script whose comments start their line.

    Returns:
        One stripped line per command.
    """
    text = script.read_text(encoding="utf-8").replace("\\\n", " ")
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def _arrays_set_by_the_rule(commands: list[str], part: str) -> set[str]:
    return {
        match["array"]
        for command in commands
        for match in PIN_SETTER.finditer(command)
        if match["part"] == part
    }


def _starts_with_one_of(command: str, arrays: set[str]) -> bool:
    return any(command.startswith(f'${{{name}[@]+"${{{name}[@]}}"}} ') for name in arrays)


@pytest.mark.parametrize("name", ["check.sh", "nightly.sh"])
def test_a_script_takes_its_cpus_only_from_the_shared_rule(name: str) -> None:
    commands = _commands(SCRIPTS / name)

    own = [command for command in commands if OWN_PINNING.search(command)]

    assert ". scripts/lib/pins.sh" in commands
    assert own == []


@pytest.mark.parametrize("name", ["check.sh", "nightly.sh"])
def test_every_benchmark_run_starts_with_the_pin_of_the_benchmarks(name: str) -> None:
    commands = _commands(SCRIPTS / name)
    arrays = _arrays_set_by_the_rule(commands, "benchmarks")

    runs = [command for command in commands if "--benchmark-only" in command]

    assert arrays
    assert runs
    assert all(_starts_with_one_of(run, arrays) for run in runs)


def test_the_nightly_mutation_step_starts_with_the_pin_of_the_other_cores() -> None:
    commands = _commands(SCRIPTS / "nightly.sh")
    arrays = _arrays_set_by_the_rule(commands, "others")

    runs = [command for command in commands if "tools.mutation_run" in command]

    assert arrays
    assert runs
    assert all(_starts_with_one_of(run, arrays) for run in runs)


def test_the_shared_library_asks_the_tool_for_the_cpus() -> None:
    commands = _commands(SCRIPTS / "lib" / "pins.sh")

    asks = [command for command in commands if "tools.benchmark_cores" in command]

    assert asks == ['uv run --no-sync python -m tools.benchmark_cores "$@"']
