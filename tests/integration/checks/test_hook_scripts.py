"""Run the hook scripts of scripts/hooks/ in throwaway repositories (C21, C22 of D-1066)."""

import os
import random
import shutil
import string
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
HOOKS = REPOSITORY / "scripts" / "hooks"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
GITLEAKS = shutil.which("gitleaks")


def _run(command: list[str], folder: Path, env: dict[str, str] | None = None) -> int:
    result = subprocess.run(  # noqa: S603 -- the test runs git, bash and the repository's own hooks.
        command, cwd=folder, env=env, capture_output=True, text=True, check=False
    )
    return result.returncode


def _git(folder: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=Invented Tester", "-c", "user.email=tester@example.invalid"]
    assert _run([GIT, *identity, "-c", "commit.gpgsign=false", *arguments], folder) == 0


def _fake_token() -> str:
    # The token is built at run time, so no secret-like text sits in this file; a fixed seed
    # keeps the run repeatable (D-1119).
    alphabet = string.ascii_letters + string.digits
    return "ghp_" + "".join(random.Random(7).choices(alphabet, k=36))  # noqa: S311 -- a test token, not a secret.


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    (tmp_path / "README.md").write_text("An invented project.\n")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "--quiet", "-m", "docs: start")
    return tmp_path


needs_gitleaks = pytest.mark.skipif(
    GITLEAKS is None, reason="gitleaks is not on the PATH of this computer"
)


@needs_gitleaks
def test_gitleaks_passes_a_clean_change(repository: Path) -> None:
    (repository / "notes.md").write_text("The hooks run first.\n")
    _git(repository, "add", "notes.md")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 0


@needs_gitleaks
def test_gitleaks_stops_a_staged_token(repository: Path) -> None:
    (repository / "settings.toml").write_text(f'github = "{_fake_token()}"\n')
    _git(repository, "add", "settings.toml")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 1


@needs_gitleaks
def test_gitleaks_finds_a_token_that_a_later_commit_deleted(repository: Path) -> None:
    (repository / "settings.toml").write_text(f'github = "{_fake_token()}"\n')
    _git(repository, "add", "settings.toml")
    _git(repository, "commit", "--quiet", "-m", "chore: add settings")
    _git(repository, "rm", "--quiet", "settings.toml")
    _git(repository, "commit", "--quiet", "-m", "chore: remove settings")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 1


@pytest.mark.parametrize(
    ("branch", "verdict"), [("refs/heads/main", 1), ("refs/heads/task/f0x", 0)]
)
def test_a_push_reaches_main_only_through_a_pull_request(
    tmp_path: Path, branch: str, verdict: int
) -> None:
    env = {**os.environ, "PRE_COMMIT_REMOTE_BRANCH": branch}

    assert _run([BASH, str(HOOKS / "no-push-to-main.sh")], tmp_path, env) == verdict
