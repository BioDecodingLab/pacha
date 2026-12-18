"""Tests that every cargo-deny run of scripts/check.sh and scripts/nightly.sh waits in one queue.

cargo-deny locks the advisory database that every check run on the node shares, and it fails
after 60 s without the lock. Three check runs failed that way within three minutes on 27
November 2026, all three in the hook cargo-deny of the check «pre-commit», while the check
«cargo-deny» of each run passed (D-1119). scripts/lib/advisories.sh holds the queue,
`in_advisory_queue`. tests/integration/checks/test_advisory_queue.py runs the queue, and
test_check_pre_commit.py beside it runs the check «pre-commit». These tests keep every
cargo-deny of the two scripts inside the queue. Each one also runs through
`with_fetch_retries`, inside its turn, since four check runs failed on 17 December 2026 when
cargo-deny could not download its advisory database from github.com;
test_advisory_fetch_retries.py beside test_advisory_queue.py runs that retry.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
HOOKS_FILE = ROOT / ".pre-commit-config.yaml"
QUEUE = "in_advisory_queue"
RETRIED_IN_THE_QUEUE = "in_advisory_queue with_fetch_retries "
# A command runs cargo-deny itself, or through the hook of that id.
CARGO_DENY_RUNS = ("cargo deny", "pre-commit run cargo-deny")
SOURCE_LINE = ". scripts/lib/advisories.sh"
# The hooks file gives each hook its id on one line and its command on a later «entry:» line.
HOOK = re.compile(
    r"^\s*- id: (?P<id>\S+)\n(?:\s+\w+: .*\n)*?\s+entry: (?P<entry>.+)$", re.MULTILINE
)


def _commands(script: str) -> list[str]:
    """Give each command of a script on one line, without its comments.

    Args:
        script: The text of a bash script, whose long commands go on after a backslash.

    Returns:
        One text per line that is not a comment, with each continued line joined to the one
        before and every run of spaces made one space.
    """
    joined = script.replace("\\\n", " ")
    return [
        " ".join(line.split())
        for line in joined.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _advisory_hooks() -> list[str]:
    """Give the ids of the hooks whose command runs cargo-deny."""
    hooks = HOOKS_FILE.read_text(encoding="utf-8")
    return [hook["id"] for hook in HOOK.finditer(hooks) if "cargo deny" in hook["entry"]]


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_every_cargo_deny_of_the_script_waits_in_the_queue(script: str) -> None:
    commands = _commands((SCRIPTS / script).read_text(encoding="utf-8"))

    deny_runs = [command for command in commands if "cargo deny" in command]
    unqueued = [command for command in deny_runs if QUEUE not in command]

    assert SOURCE_LINE in commands
    assert deny_runs
    assert unqueued == []


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_every_cargo_deny_of_the_script_retries_a_failed_download_within_its_turn(
    script: str,
) -> None:
    commands = _commands((SCRIPTS / script).read_text(encoding="utf-8"))

    deny_runs = [command for command in commands if any(run in command for run in CARGO_DENY_RUNS)]
    unretried = [command for command in deny_runs if RETRIED_IN_THE_QUEUE not in command]

    assert deny_runs
    assert unretried == []


def test_the_hooks_file_still_runs_cargo_deny_in_exactly_one_hook() -> None:
    assert _advisory_hooks() == ["cargo-deny"]
