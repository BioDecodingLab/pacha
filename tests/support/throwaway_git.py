"""Git settings of a throwaway repository, kept apart from the developer's own.

The tests of scripts/check.sh arrange a throwaway repository and run git and pre-commit in it
(D-1119). The developer's settings, the variables of a running git hook or a SKIP of
pre-commit would change what those tests see, so each test gives git an invented identity of
its own and drops those variables.
"""

import os
from pathlib import Path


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
