"""Tests that every benchmark run of scripts/check.sh and scripts/nightly.sh waits in one queue.

Every run of either script times its benchmarks on the same four CPUs, and on 4 December 2026 a
check run timed its benchmarks inside the nightly's benchmark step (D-1119). scripts/lib/
benchmarks.sh holds the queue, `in_benchmark_queue`, and
tests/integration/checks/test_benchmark_queue.py runs it. These tests read both scripts and fail
when a function that runs `--benchmark-only` is called outside the queue, when such a run sits
outside a function, or when a script leaves out the library that gives the queue its folder.
"""

import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
QUEUE = "in_benchmark_queue"
SOURCE_LINE = ". scripts/lib/benchmarks.sh"
# The queue finds the folder of its lock through cache_root, which this library holds.
CACHES_LINE = ". scripts/lib/caches.sh"
# A function of the scripts opens with `name() {` and closes with `}`, both at the first column.
FUNCTION = re.compile(r"^(?P<name>\w+)\(\) \{\n(?P<body>.*?)^\}$", re.MULTILINE | re.DOTALL)
# The words that run the rest of their line as a check or a step, after the check's name.
RUNNERS = {"start", "step", "step_beside"}
ASSIGNMENT = re.compile(r"^\w+=\S*$")


def _commands(text: str) -> list[str]:
    """Give each command of a script on one line, without its comments.

    Args:
        text: The text of a bash script, or of a part of one, whose long commands go on after a
            backslash.

    Returns:
        One text per line that is not a comment, with each continued line joined to the one
        before and every run of spaces made one space.
    """
    joined = text.replace("\\\n", " ")
    return [
        " ".join(line.split())
        for line in joined.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _timing_functions(script: str) -> dict[str, str]:
    """Give the name and body of each function of the script that runs `--benchmark-only`."""
    return {
        match["name"]: match["body"]
        for match in FUNCTION.finditer(script)
        if "--benchmark-only" in match["body"]
    }


def _called(command: str) -> list[str]:
    """Give the words of a command that bash runs as its command, from its first.

    Args:
        command: One command of a script, such as `step benchmarks in_benchmark_queue benchmarks`.

    Returns:
        The command's words without its leading variable settings, and for a check or a step
        without the runner's word and the check's name, such as
        `["in_benchmark_queue", "benchmarks"]`.
    """
    words = command.split()
    while words and ASSIGNMENT.match(words[0]):
        words = words[1:]
    if words and words[0] in RUNNERS:
        return words[2:]
    return words


def _calls(script: str, name: str) -> list[list[str]]:
    """Give each command outside the function's own body that runs the function."""
    outside = FUNCTION.sub(lambda match: "" if match["name"] == name else match.group(0), script)
    return [
        called
        for command in _commands(outside)
        if name in (called := _called(command)) and (called[0] == name or called[0] == QUEUE)
    ]


@pytest.mark.parametrize("name", ["check.sh", "nightly.sh"])
def test_every_benchmark_run_of_the_script_lies_in_a_function(name: str) -> None:
    script = (SCRIPTS / name).read_text(encoding="utf-8")
    inside = sum(
        "--benchmark-only" in command
        for body in _timing_functions(script).values()
        for command in _commands(body)
    )

    runs = sum("--benchmark-only" in command for command in _commands(script))

    assert runs > 0
    assert inside == runs


@pytest.mark.parametrize("name", ["check.sh", "nightly.sh"])
def test_every_call_of_a_timing_function_waits_in_the_queue(name: str) -> None:
    script = (SCRIPTS / name).read_text(encoding="utf-8")
    functions = _timing_functions(script)

    calls = {function: _calls(script, function) for function in functions}

    assert {SOURCE_LINE, CACHES_LINE} <= set(_commands(script))
    assert functions
    assert all(calls.values())
    assert all(call[:2] == [QUEUE, function] for function in calls for call in calls[function])


def test_the_nightly_sets_its_shorter_wait_before_the_queue_reads_it() -> None:
    commands = _commands((SCRIPTS / "nightly.sh").read_text(encoding="utf-8"))

    setting = commands.index("BENCHMARK_QUEUE_SECONDS=${BENCHMARK_QUEUE_SECONDS:-1800}")

    assert setting < commands.index(SOURCE_LINE)
