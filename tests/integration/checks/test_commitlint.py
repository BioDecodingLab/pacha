"""Run commitlint with the repository's rules over invented commit messages (C6 of D-1063).

The tests run commitlint through scripts/commitlint.sh, from the locked npm package in
tools/commitlint/ that scripts/check.sh installs, so they reach no network (D-1119). They skip
on a computer where that package is not installed yet.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
PACKAGE = REPOSITORY / "tools" / "commitlint"
RUNNER = REPOSITORY / "scripts" / "commitlint.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"

needs_commitlint = pytest.mark.skipif(
    not (PACKAGE / "node_modules" / ".bin" / "commitlint").exists(),
    reason="commitlint is not installed; scripts/check.sh runs npm ci in tools/commitlint",
)


def _lint(tmp_path: Path, message: str) -> int:
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message, encoding="utf-8")
    result = subprocess.run(  # noqa: S603 -- the test runs the repository's own commitlint runner.
        [BASH, str(RUNNER), "--edit", str(file)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode


def _git(folder: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=Invented Tester", "-c", "user.email=tester@example.invalid"]
    result = subprocess.run(  # noqa: S603 -- the test runs git in its own folder.
        [GIT, *identity, "-c", "commit.gpgsign=false", *arguments],
        cwd=folder,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0


@needs_commitlint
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


@needs_commitlint
@pytest.mark.parametrize(
    "message",
    ["Added the checks.\n", "feature: add the checks\n", "build(repo): Add the checks.\n"],
)
def test_another_message_fails(tmp_path: Path, message: str) -> None:
    assert _lint(tmp_path, message) == 1


@needs_commitlint
def test_the_runner_lints_each_commit_of_a_range(tmp_path: Path) -> None:
    _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    _git(tmp_path, "commit", "--quiet", "--allow-empty", "-m", "docs: start")
    _git(tmp_path, "commit", "--quiet", "--allow-empty", "-m", "build: add the checks")
    _git(tmp_path, "commit", "--quiet", "--allow-empty", "-m", "Fixed the checks")
    runner = [BASH, str(RUNNER), "--cwd", str(tmp_path)]

    good = subprocess.run(  # noqa: S603 -- the test runs the repository's own commitlint runner.
        [*runner, "--from", "HEAD~2", "--to", "HEAD~1"], capture_output=True, check=False
    )
    bad = subprocess.run(  # noqa: S603 -- the test runs the repository's own commitlint runner.
        [*runner, "--from", "HEAD~2", "--to", "HEAD"], capture_output=True, check=False
    )

    assert (good.returncode, bad.returncode) == (0, 1)


def test_the_hook_and_the_runner_pin_one_version_of_each_package() -> None:
    manifest = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((PACKAGE / "package-lock.json").read_text(encoding="utf-8"))
    hooks = (REPOSITORY / ".pre-commit-config.yaml").read_text(encoding="utf-8")

    for name, version in manifest["devDependencies"].items():
        assert lock["packages"][f"node_modules/{name}"]["version"] == version
        assert re.search(rf'"{re.escape(name)}@{re.escape(version)}"', hooks), name
