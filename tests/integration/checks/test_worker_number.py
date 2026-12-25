"""Run the line of scripts/check.sh that sets the number of test workers, in bash.

PACHA_CHECK_JOBS gives the number and also marks a run of the program, which takes the next turn
at the browsers. PACHA_OWN_JOBS gives a coder's run more workers without that mark. It counts only
while PACHA_CHECK_JOBS holds no value, so a run of the program keeps the number that the program
chose (D-1114). Without either, a run has the six workers of the test strategy (D-1119).
"""

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"
BASH = shutil.which("bash") or "bash"
WORKER_VARIABLES = frozenset({"PACHA_CHECK_JOBS", "PACHA_OWN_JOBS"})

# The program runs scripts/check.sh only on the node, which runs Linux, so this test skips the
# Windows job of systems.yml (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the program runs scripts/check.sh only on the node, on Linux"
)


def _jobs_line() -> str:
    """Give the one line of scripts/check.sh that sets JOBS, the number of test workers."""
    lines = re.findall(r"^JOBS=.*$", CHECK_SCRIPT.read_text(encoding="utf-8"), re.MULTILINE)
    assert len(lines) == 1, f"scripts/check.sh sets JOBS in {len(lines)} lines"
    return str(lines[0])


@pytest.mark.parametrize(
    ("variables", "workers"),
    [
        pytest.param({}, "6", id="neither"),
        pytest.param({"PACHA_CHECK_JOBS": "8"}, "8", id="check-jobs-alone"),
        pytest.param({"PACHA_OWN_JOBS": "12"}, "12", id="own-jobs-alone"),
        pytest.param({"PACHA_CHECK_JOBS": "8", "PACHA_OWN_JOBS": "12"}, "8", id="both"),
        pytest.param({"PACHA_CHECK_JOBS": "", "PACHA_OWN_JOBS": "12"}, "12", id="empty-check-jobs"),
        pytest.param({"PACHA_OWN_JOBS": ""}, "6", id="empty-own-jobs"),
    ],
)
def test_check_jobs_wins_over_own_jobs_and_an_empty_value_counts_as_none(
    variables: Mapping[str, str], workers: str
) -> None:
    # This test runs inside a check run, whose own variables would decide the number.
    inherited = {name: value for name, value in os.environ.items() if name not in WORKER_VARIABLES}

    # -u stops bash at an unset variable, as check.sh sets it for itself.
    shown = subprocess.run(  # noqa: S603 -- the test runs check.sh's own line in bash.
        [BASH, "-uc", f'{_jobs_line()}; echo "$JOBS"'],
        env={**inherited, **variables},
        capture_output=True,
        text=True,
        check=True,
    )

    assert shown.stdout.strip() == workers
