"""Tests that the check «pylint» of scripts/check.sh runs the script of the hook «pylint».

The script scripts/hooks/pylint.sh holds the files and the options of Pylint's two parts, so a
commit and the pull-request checks read the same. The script calls `uv run`, which would install
missing packages while the other checks run, unless UV_NO_SYNC forbids it (D-1114, D-1119).
"""

import re
from pathlib import Path

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"
CHECK_PYLINT = re.compile(r"^check_pylint\(\) \{\n(?P<body>.*?)^\}$", re.MULTILINE | re.DOTALL)


def test_the_check_pylint_only_runs_the_hooks_script_and_installs_nothing() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    check = CHECK_PYLINT.search(script)
    assert check is not None

    commands = [line.strip() for line in check["body"].splitlines()]

    assert commands == ["UV_NO_SYNC=1 bash scripts/hooks/pylint.sh"]
    assert "\nstart pylint check_pylint\n" in script
