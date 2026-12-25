"""Tests that every browser step of scripts/check.sh and scripts/nightly.sh waits in one queue.

On 3 December 2026 several check runs drove headless Chromium and Electron at once on the node,
and the browser steps failed in 30 of 105 runs on waits that ran out (D-1119).
scripts/lib/browsers.sh holds the queue, `in_browser_queue`, so one run drives browsers at a
time, and tests/integration/checks/test_browser_queue.py runs it. These tests find the browser
steps from what starts a browser: the functions of scripts/lib/window.sh that run vitest, whose
stories run in Chromium, or Playwright's tests, scripts/installer.sh, whose smoke journey starts
the installed Electron, and the hooks of .pre-commit-config.yaml that run either tool. Each call
of the two scripts that starts one of them must wait in the queue. Only the whole try of
scripts/lib/hooks.sh runs such a hook, since the check «pre-commit» otherwise leaves it out.
"""

import re

import pytest

from tests.support.check_scripts import (
    CHECK_SCRIPT,
    HOOKS_LIBRARY,
    ROOT,
    SCRIPTS,
    WINDOW_LIBRARY,
    commands_of,
    functions_of,
    hook_settings,
    left_out_hooks,
)

INSTALLER = "scripts/installer.sh"
QUEUE = "in_browser_queue"
SOURCE_LINES = (". scripts/lib/caches.sh", ". scripts/lib/browsers.sh")
# vitest starts Chromium for the stories of the project «storybook», and Playwright's tests
# start Electron or Chromium.
STARTS_A_BROWSER = re.compile(r"\bvitest\b|\bplaywright test\b")


def _browser_functions() -> list[str]:
    """Give the functions of scripts/lib/window.sh whose commands start a browser."""
    library = WINDOW_LIBRARY.read_text(encoding="utf-8")
    return [
        name
        for name, body in functions_of(library).items()
        if any(STARTS_A_BROWSER.search(command) for command in commands_of(body))
    ]


def _browser_hooks() -> list[str]:
    """Give the ids of the hooks whose command starts a browser."""
    return [
        name
        for name, settings in hook_settings().items()
        if STARTS_A_BROWSER.search(settings.get("entry", ""))
    ]


def _calls(commands: list[str], name: str) -> list[str]:
    return [
        command for command in commands if re.search(rf"(^|\s){re.escape(name)}(\s|$)", command)
    ]


def test_the_window_library_starts_browsers_in_its_tests_and_journeys_only() -> None:
    assert _browser_functions() == ["window_tests", "window_journeys"]


def test_the_installer_starts_the_installed_window_through_playwright() -> None:
    commands = commands_of((ROOT / INSTALLER).read_text(encoding="utf-8"))

    assert any(STARTS_A_BROWSER.search(command) for command in commands)


@pytest.mark.parametrize("script", ["check.sh", "nightly.sh"])
def test_every_browser_step_of_the_script_waits_in_the_queue(script: str) -> None:
    commands = commands_of((SCRIPTS / script).read_text(encoding="utf-8"))

    steps = {name: _calls(commands, name) for name in [*_browser_functions(), INSTALLER]}
    unqueued = [call for calls in steps.values() for call in calls if QUEUE not in call]

    assert all(line in commands for line in SOURCE_LINES)
    assert steps["window_tests"]
    assert steps["window_journeys"]
    assert unqueued == []


def test_the_nightly_installer_step_waits_in_the_queue() -> None:
    commands = commands_of((SCRIPTS / "nightly.sh").read_text(encoding="utf-8"))

    assert [QUEUE in call for call in _calls(commands, INSTALLER)] == [True]


def test_the_hooks_file_starts_a_browser_in_the_hook_vitest_only() -> None:
    assert _browser_hooks() == ["vitest"]


def test_the_whole_try_skips_each_browser_hook_and_runs_it_alone_in_the_queue() -> None:
    commands = commands_of(HOOKS_LIBRARY.read_text(encoding="utf-8"))
    every_hook = [command for command in commands if re.search(r"pre-commit run --", command)]

    skipped = re.findall(r"\bSKIP=(\S+)", " ".join(every_hook))
    alone = {hook: _calls(commands, f"pre-commit run {hook}") for hook in _browser_hooks()}

    assert len(every_hook) == 1
    assert all(hook in skipped[0].split(",") for hook in alone)
    assert all(calls and all(QUEUE in call for call in calls) for calls in alone.values())


def test_the_check_pre_commit_leaves_each_browser_hook_out_and_starts_none_itself() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")

    started = [hook for hook in _browser_hooks() if f"pre-commit run {hook}" in script]

    assert set(_browser_hooks()) <= set(left_out_hooks())
    assert started == []
