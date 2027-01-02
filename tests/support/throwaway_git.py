"""A throwaway repository, with git settings and files apart from the developer's own.

The tests of scripts/check.sh arrange a throwaway repository and run git and pre-commit in it
(D-1119). The developer's settings, the variables of a running git hook or a SKIP of
pre-commit would change what those tests see, so each test gives git an invented identity of
its own and drops those variables.
"""

import os
import shutil
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path

GIT = shutil.which("git") or "git"

# The files that a branch writes, by path from the repository's root, with their texts. The branch
# deletes a file whose text is None.
type Changes = Mapping[str, str | None]


def isolated_git_environment(folder: Path) -> dict[str, str]:
    """Give the variables of a git command that reads only the test's own settings.

    Args:
        folder: The test's own folder, which receives the settings file.

    Returns:
        The process's variables without those of git and pre-commit and without SKIP, plus a
        settings file with an invented identity that signs no commit.
    """
    settings_file = folder / "gitconfig"
    settings_file.write_text(
        "[user]\n\tname = Invented Tester\n\temail = tester@example.invalid\n"
        "[commit]\n\tgpgsign = false\n",
        encoding="utf-8",
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_", "PRE_COMMIT")) and key != "SKIP"
    }
    return environment | {"GIT_CONFIG_GLOBAL": str(settings_file), "GIT_CONFIG_NOSYSTEM": "1"}


def write_changes(repository: Path, changes: Changes) -> None:
    """Write or delete files of a repository on disk, with the folders that they need."""
    for name, text in changes.items():
        path = repository / name
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")


class ThrowawayGit:
    """A throwaway repository with one commit on main, and its own git settings.

    origin/main stands at that first commit until a test moves or deletes it.
    """

    def __init__(self, folder: Path, main_files: Iterable[str]) -> None:
        """Arrange the repository with one commit on main and origin/main at that commit.

        Args:
            folder: The test's own folder, which holds the repository and git's settings.
            main_files: The files that main holds, by path, each with an invented text.
        """
        self.folder = folder
        self.environment = isolated_git_environment(folder)
        self.repository = folder / "repository"
        self.repository.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.commit({name: f"first text of {name}\n" for name in main_files}, "chore: start main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *arguments: str) -> None:
        """Run git in the repository; fail the test when git fails."""
        result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
            [GIT, *arguments],
            cwd=self.repository,
            env=self.environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr

    def commit(self, changes: Changes, message: str) -> None:
        """Write each file to its text, or delete it at None, and commit every change on disk.

        Args:
            changes: The files to change, by path; a missing folder is made.
            message: The commit's message.
        """
        self.change(changes)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)

    def change(self, changes: Changes) -> None:
        """Write each file to its text, or delete it at None, without a commit."""
        write_changes(self.repository, changes)

    def branch(self, changes: Changes) -> None:
        """Commit a branch from main that writes each file to its text, or deletes it at None."""
        self.git("switch", "--quiet", "--create", "task/one")
        self.commit(changes, "feat: a branch")
