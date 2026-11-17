"""Tests that scripts/check.sh traps the signals that stop it before its first check starts.

Once set, the trap stops the run's checks, whenever each one started. A signal that
arrives after the first check starts and before the trap is set ends the run without the trap,
so the started checks run on alone, as the check «pre-commit» did after main's run stopped on
17 November 2026 (D-1119). The trap itself lives in scripts/lib/stop.sh, whose integration
tests stop a run of their own.
"""

from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"


def _first_line_index(lines: list[str], prefix: str) -> int:
    """Give the index of the first line that starts with the prefix, or -1 when none does."""
    return next((index for index, line in enumerate(lines) if line.startswith(prefix)), -1)


def test_the_script_traps_the_signals_before_its_first_check_starts() -> None:
    lines = CHECK_SCRIPT.read_text(encoding="utf-8").splitlines()

    sourced = lines.index(". scripts/lib/stop.sh")
    trapped = lines.index("stop_on_signal")
    first_check = _first_line_index(lines, "start ")

    assert sourced < trapped < first_check
