"""Tests that every browser step of scripts/check.sh and scripts/nightly.sh waits in one queue.

On 3 December 2026 several check runs drove headless Chromium and Electron at once on the node,
and the browser steps failed in 30 of 105 runs on waits that ran out (D-1119).
scripts/lib/browsers.sh holds the queue, `in_browser_queue`, so one run drives browsers at a
time, and tests/integration/checks/test_browser_queue.py runs it. These tests find the browser
steps from what starts a browser: the functions of scripts/lib/window.sh that run vitest, whose
stories run in Chromium, or Playwright's tests, scripts/installer.sh, whose smoke journey starts
the installed Electron, and the hooks of .pre-commit-config.yaml that run either tool. Each call
of the two scripts that starts one of them must wait in the queue.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
WINDOW_LIBRARY = SCRIPTS / "lib" / "window.sh"
INSTALLER = "scripts/installer.sh"
HOOKS_FILE = ROOT / ".pre-commit-config.yaml"
QUEUE = "in_browser_queue"
SOURCE_LINES = (". scripts/lib/caches.sh", ". scripts/lib/browsers.sh")
# vitest starts Chromium for the stories of the project «storybook», and Playwright's tests
# start Electron or Chromium.
STARTS_A_BROWSER = re.compile(r"\bvitest\b|\bplaywright test\b")
# A function of a bash library opens with `name() {` at the first column and closes with `}`
# there.
FUNCTION = re.compile(r"^(?P<name>\w+)\(\) \{\n(?P<body>.*?)^\}$", re.MULTILINE | re.DOTALL)
# The hooks file gives each hook its id on one line, then its settings, each on a line of its
# own, until the next hook.
HOOK = re.compile(r"^\s*- id: (?P<id>\S+)\n(?P<settings>(?:\s+\w+: .*\n)*)", re.MULTILINE)


def _commands(script: str) -> list[str]:
    """Give each command of a bash text on one line, without its comments.

    Args:
        script: The text, whose long commands go on after a backslash.

    Returns:
        One text per line that is not a comment, with each continued line joined to the one
        before and every run of spaces made one space.
    """
    lines = re.sub(r"\\\n", " ", script).splitlines()
    return [" ".join(line.split()) for line in lines if line.strip() and line.lstrip()[0] != "#"]


def _browser_functions() -> list[str]:
    """Give the functions of scripts/lib/window.sh whose commands start a browser."""
    library = WINDOW_LIBRARY.read_text(encoding="utf-8")
    return [
        function["name"]
        for function in FUNCTION.finditer(library)
        if any(STARTS_A_BROWSER.search(command) for command in _commands(function["body"]))
    ]


def _hook_settings() -> dict[str, dict[str, str]]:
    """Give each hook of the hooks file by its id, with its settings by name."""
    hooks = HOOKS_FILE.read_text(encoding="utf-8")
    return {
        hook["id"]: {
            name: value
            for name, _, value in (
                line.strip().partition(": ") for line in hook["settings"].splitlines()
            )
        }
        for hook in HOOK.finditer(hooks)
    }


def _browser_hooks() -> list[str]:
    """Give the ids of the hooks whose command starts a browser."""
    return [
        name
        for name, settings in _hook_settings().items()
        if STARTS_A_BROWSER.search(settings.get("entry", ""))
    ]


def _calls(commands: list[str], name: str) -> list[str]:
    return [
        command for command in commands if re.search(rf"(^|\s){re.escape(name)}(\s|$)", command)
    ]


def test_the_window_library_starts_browsers_in_its_tests_and_journeys_only() -> None:
    assert _browser_functions() == ["window_tests", "window_journeys"]


def test_the_installer_starts_the_installed_window_through_playwright() -> None:
    commands = _commands((ROOT / INSTALLER).read_text(encoding="utf-8"))

    assert any(STARTS_A_BROWSER.search(command) for command in commands)


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_every_browser_step_of_the_script_waits_in_the_queue(script: str) -> None:
    commands = _commands((SCRIPTS / script).read_text(encoding="utf-8"))

    steps = {name: _calls(commands, name) for name in [*_browser_functions(), INSTALLER]}
    unqueued = [call for calls in steps.values() for call in calls if QUEUE not in call]

    assert all(line in commands for line in SOURCE_LINES)
    assert steps["window_tests"]
    assert steps["window_journeys"]
    assert unqueued == []


def test_the_nightly_installer_step_waits_in_the_queue() -> None:
    commands = _commands((SCRIPTS / "nightly.sh").read_text(encoding="utf-8"))

    assert [QUEUE in call for call in _calls(commands, INSTALLER)] == [True]


def test_the_hooks_file_starts_a_browser_in_the_hook_vitest_only() -> None:
    assert _browser_hooks() == ["vitest"]


def test_the_check_pre_commit_skips_each_browser_hook_and_runs_it_alone_in_the_queue() -> None:
    commands = _commands((SCRIPTS / "check.sh").read_text(encoding="utf-8"))
    every_hook = [command for command in commands if re.search(r"pre-commit run --", command)]

    skipped = re.findall(r"\bSKIP=(\S+)", " ".join(every_hook))
    alone = {hook: _calls(commands, f"pre-commit run {hook}") for hook in _browser_hooks()}

    assert len(every_hook) == 1
    assert all(hook in skipped[0].split(",") for hook in alone)
    assert all(calls and all(QUEUE in call for call in calls) for calls in alone.values())


def test_the_check_reads_the_pattern_of_the_hook_vitest_from_the_hooks_file() -> None:
    script = (SCRIPTS / "check.sh").read_text(encoding="utf-8")
    pattern = re.search(r"^VITEST_HOOK_FILES='(?P<pattern>[^']+)'$", script, re.MULTILINE)

    assert pattern is not None
    assert pattern["pattern"] == _hook_settings()["vitest"]["files"]
