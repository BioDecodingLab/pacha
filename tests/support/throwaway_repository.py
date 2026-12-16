"""A throwaway repository with a main, its origin/main and a branch, for the tests of the checks.

The tests of the tools that read what a branch changes, and of the functions of
scripts/check.sh that compare a branch with main, arrange a repository of their own, so that
no test reads the developer's git settings or another test's files (D-1119).
"""

import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tests.support.throwaway_git import isolated_git_environment

# The branch that the repository starts on, as the program names the branch of a task.
BRANCH = "task/one"


@dataclass(frozen=True)
class ThrowawayRepository:
    """A repository that stands on its own branch, and the settings that keep git apart.

    Attributes:
        folder: The repository's working folder.
        environment: The variables of a git command, with the settings of the test's own.
    """

    folder: Path
    environment: Mapping[str, str]

    def git(self, *arguments: str) -> str:
        """Run git in the repository, and fail the test when git fails.

        Args:
            arguments: The git command and its options.

        Returns:
            What git printed, without its final line break.
        """
        result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
            [shutil.which("git") or "git", *arguments],
            capture_output=True,
            text=True,
            check=False,
            cwd=self.folder,
            env=self.environment,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def write(self, name: str, text: str) -> None:
        """Write a file of the working folder, with the folders above it.

        Args:
            name: The file's path, relative to the repository.
            text: The file's contents.
        """
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit_all(self, message: str = "feat: a branch") -> None:
        """Commit every change of the working folder, new files included, as one commit.

        Args:
            message: The commit's message, a Conventional Commit.
        """
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)


def start_branch(
    folder: Path, main_files: Mapping[str, str], *, origin: bool = True
) -> ThrowawayRepository:
    """Arrange a main that holds the given files, and a branch that starts from it.

    Args:
        folder: The test's own folder, which holds the repository and git's settings.
        main_files: The files of main, by path relative to the repository, with their texts.
        origin: Whether to give the repository an origin/main at main's commit, which the base
            of a check run needs.

    Returns:
        The repository, standing on the branch with a clean working folder.
    """
    repository = ThrowawayRepository(folder / "repository", isolated_git_environment(folder))
    repository.folder.mkdir()
    repository.git("init", "--quiet", "--initial-branch=main")
    for name, text in main_files.items():
        repository.write(name, text)
    repository.commit_all("chore: start main")
    if origin:
        repository.git("update-ref", "refs/remotes/origin/main", "HEAD")
    repository.git("switch", "--quiet", "--create", BRANCH)
    return repository
