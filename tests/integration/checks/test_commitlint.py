"""Run commitlint with the repository's rules over invented commit messages (C6 of D-1063).

npx downloads commitlint on a computer that has not yet run it, so the test reaches the
network and runs in the nightly run only (D-1119).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
NPX = shutil.which("npx")
COMMITLINT = ["-p", "@commitlint/cli@21.2.4", "-p", "@commitlint/config-conventional@21.2.4"]

pytestmark = [
    pytest.mark.network,
    pytest.mark.skipif(NPX is None, reason="npx is not on the PATH of this computer"),
]


def _lint(tmp_path: Path, message: str) -> int:
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message, encoding="utf-8")
    assert NPX is not None
    result = subprocess.run(  # noqa: S603 -- the test runs commitlint through the npx on the PATH.
        [NPX, "--yes", *COMMITLINT, "commitlint", "--edit", str(file)],
        cwd=REPOSITORY,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


@pytest.mark.parametrize(
    "message",
    [
        "build(repo): add the checks\n",
        (
            "docs: index the documents of docs/\n\nThe index names each page.\n\n"
            "Co-Authored-By: An Invented Tester <tester@example.invalid>\n"
        ),
    ],
)
def test_a_conventional_commit_passes(tmp_path: Path, message: str) -> None:
    assert _lint(tmp_path, message) == 0


@pytest.mark.parametrize(
    "message",
    ["Added the checks.\n", "feature: add the checks\n", "build(repo): Add the checks.\n"],
)
def test_another_message_fails(tmp_path: Path, message: str) -> None:
    assert _lint(tmp_path, message) == 1
