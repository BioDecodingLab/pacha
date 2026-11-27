"""Tests that no journey of the window retries or waits a fixed time.

Rule 6 of ``docs/testing.md`` lets a journey that starts the built window or the installed
program give that start a longer limit, in a named constant with its reason. No journey retries
or sleeps. A retry hides a flaky journey behind a pass, and a sleep waits as long on a quiet node
as on a loaded one (D-1119). ``window/playwright.config.ts`` sets zero retries for
every journey, and ``scripts/lib/window.sh`` raises them to one only in the nightly run, where
Playwright then marks a journey that passes on its retry as flaky.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
JOURNEYS = ROOT / "window" / "e2e"
CONFIG = ROOT / "window" / "playwright.config.ts"
SMOKE = JOURNEYS / "smoke.spec.ts"

# A setting is a key of an options object, so a comment that says «retries» is no setting.
RETRIES = re.compile(r"\bretries\s*:")
FIXED_SLEEP = re.compile(r"\bwaitForTimeout\s*\(")


def _journey_files() -> list[Path]:
    """Give every journey file of the window, in a stable order.

    Returns:
        The paths of the ``*.spec.ts`` files directly under ``window/e2e/``.
    """
    return sorted(JOURNEYS.glob("*.spec.ts"))


def test_the_smoke_journeys_are_among_the_files_that_the_other_tests_scan() -> None:
    assert SMOKE in _journey_files()


def test_no_journey_file_sets_retries() -> None:
    found = [path.name for path in _journey_files() if RETRIES.search(path.read_text("utf-8"))]

    assert not found


def test_the_config_sets_zero_retries_for_every_journey() -> None:
    assert re.search(r"^\s*retries: 0,$", CONFIG.read_text("utf-8"), re.MULTILINE)


def test_no_journey_file_waits_a_fixed_time() -> None:
    found = [path.name for path in _journey_files() if FIXED_SLEEP.search(path.read_text("utf-8"))]

    assert not found
