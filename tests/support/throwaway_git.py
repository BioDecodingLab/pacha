"""Git settings and files of a throwaway repository, kept apart from the developer's own.

The tests of scripts/check.sh arrange a throwaway repository and run git and pre-commit in it
(D-1119). The developer's settings, the variables of a running git hook or a SKIP of
pre-commit would change what those tests see, so each test gives git an invented identity of
its own and drops those variables.
"""

import os
from collections.abc import Mapping
from pathlib import Path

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
