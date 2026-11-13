"""Run Vale with the repository's rules over invented pages, one banned habit per page.

Each rule of .vale/styles/PACHA must fire on its habit and stay quiet on plain prose, or the
writing directive would pass unchecked (D-1105, C31 of D-1070).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
VALE = shutil.which("vale")

pytestmark = pytest.mark.skipif(VALE is None, reason="Vale is not on the PATH of this computer")


def _alerts(folder: Path, text: str, name: str = "page.md") -> set[tuple[str, str]]:
    page = folder / name
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(text, encoding="utf-8")
    assert VALE is not None
    result = subprocess.run(  # noqa: S603 -- the test runs the Vale binary found on the PATH.
        [VALE, f"--config={REPOSITORY / '.vale.ini'}", "--output=JSON", name],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )
    found = json.loads(result.stdout or "{}")
    return {(alert["Check"], alert["Severity"]) for alerts in found.values() for alert in alerts}


@pytest.mark.parametrize(
    ("text", "rule", "level"),
    [
        ("The parser is powerful.", "PACHA.Hype", "error"),
        ("The check is very slow.", "PACHA.Modifiers", "error"),
        ("Furthermore, the check runs first.", "PACHA.Transitions", "error"),
        ("The check, it should be noted, runs twice.", "PACHA.ThroatClearing", "error"),
        ("There is a check for names.", "PACHA.WeakOpeners", "error"),
        ("The check runs once. It is quick.", "PACHA.WeakOpeners", "error"),
        ("The hook reads — once — every file — each one — twice.", "PACHA.Dashes", "error"),
        ("Now let's dive into the checks.", "PACHA.Coaching", "error"),
        ("The hook will utilize Vale.", "PACHA.PlainWords", "error"),
        ("La corrida terminó a las tres.", "PACHA.Corrida", "error"),
        ("TODO: write this page.", "PACHA.Placeholders", "error"),
        ("The check reads not the code but the history.", "PACHA.NotButY", "error"),
        ("# Checks\n\n## Notes\n\nThe hooks run first.\n", "PACHA.Headings", "error"),
        ("The check runs once. It reads every file.", "PACHA.BarePronoun", "warning"),
        ("The field settles on a species.", "PACHA.Settle", "warning"),
        ("Why does the check run twice?", "PACHA.Rhetorical", "warning"),
        ("The check might possibly fail.", "PACHA.Hedges", "warning"),
        ("The hook performs a validation of the file.", "PACHA.Nominalizations", "warning"),
        ("The list of names in the file of the repository grows.", "PACHA.Prepositions", "warning"),
    ],
)
def test_each_rule_fires_on_its_habit(tmp_path: Path, text: str, rule: str, level: str) -> None:
    assert (rule, level) in _alerts(tmp_path, text + "\n")


def test_plain_prose_raises_no_alert(tmp_path: Path) -> None:
    text = (
        "# The hooks run before each commit\n\n"
        "The names check hashes every run of words and compares each digest with the list. "
        "A sequence at 0.45 is very unsure, so the coordinator filters it by band.\n"
    )

    assert _alerts(tmp_path, text) == set()


def test_an_adr_keeps_its_notes_heading(tmp_path: Path) -> None:
    text = "# ADR-0099 An invented decision\n\n## Notes\n\nThe record stays.\n"

    assert ("PACHA.Headings", "error") not in _alerts(tmp_path, text, "docs/adr/0099-invented.md")
