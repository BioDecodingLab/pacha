"""Tests that scripts/check.sh hands its slot of the Rust build folder to the Rust checks alone.

The run takes a slot of the lasting cache «rust-target» through take_rust_target before it
starts the checks that build the crate, and each started check inherits the slot's lock. The
run then lets go of its own descriptor before it starts any other check, so a process that
another check leaves behind never keeps the slot from the next run (D-1119). Each of the three
checks builds in the slot. The check «pre-commit» builds only when it tries every hook, through
scripts/lib/hooks.sh, and tests/integration/checks/test_check_pre_commit.py shows that each hook
then receives the slot.
"""

import re
from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"
START_LINE = re.compile(r"^start (?P<name>\S+) (?P<function>\S+)")
RUST_CHECKS = {"clippy": "check_clippy", "cargo-test": "check_cargo_test"}
TAKE_LINE = re.compile(r"^take_rust_target\b")


def _starts_while_held(script: str) -> dict[str, str]:
    """Give each check that the script starts between its take of the slot and its let-go.

    Args:
        script: The text of a check script, whose lines begin at the first column.

    Returns:
        The function of each such check, by the check's name.
    """
    held = False
    started: dict[str, str] = {}
    for line in script.splitlines():
        if TAKE_LINE.match(line):
            held = True
        elif line == "let_go_of_cache_slot":
            held = False
        elif held and (match := START_LINE.match(line)):
            started[match["name"]] = match["function"]
    return started


def _body(script: str, function: str) -> str:
    found = re.search(rf"^{function}\(\) \{{\n(?P<body>.*?)^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found, f"scripts/check.sh defines no function {function}"
    return found["body"]


def test_only_the_checks_that_build_the_crate_start_while_the_run_holds_its_slot() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")

    started = _starts_while_held(script)

    assert started == RUST_CHECKS | {"pre-commit": "check_pre_commit"}


def test_each_check_that_holds_the_slot_builds_in_it() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")

    bodies = [_body(script, function) for function in _starts_while_held(script).values()]

    assert bodies
    assert all("CARGO_TARGET_DIR=$RUST_TARGET" in body for body in bodies)


def test_a_check_started_after_the_let_go_is_not_read_as_holding_the_slot() -> None:
    script = (
        'take_rust_target >"$OUT/rust-target.log" 2>&1\n'
        "start clippy check_clippy\nlet_go_of_cache_slot\nstart mypy check_mypy\n"
    )

    started = _starts_while_held(script)

    assert started == {"clippy": "check_clippy"}
