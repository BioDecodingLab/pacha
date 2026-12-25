"""Tests that the reader of the hooks file misses no setting of a hook.

The check «pre-commit» leaves out the hooks that another check covers (D-1114), and
tests/unit/architecture/test_covered_hooks.py compares the settings of each with its row. A setting
that the reader passed over could change what a hook runs, and no test would show it. The reader
therefore gives every setting of the form that the hooks file uses, and refuses any other line.
"""

import re

import pytest

from tests.support.check_scripts import UnreadableHookError, settings_of_hooks

HOOKS_FILE = """# The hooks of an invented repository.
default_stages: [pre-commit]

repos:
  - repo: local
    hooks:
      # The prose.
      - id: prose
        name: the prose
        entry: vale --no-wrap
        files: ^docs/.*\\.md$
"""


def test_a_comment_hides_no_setting_of_a_hook() -> None:
    hooks_file = HOOKS_FILE + (
        "        # Only a push reads the prose.\n"
        "        stages: [pre-push]  # as a person decided\n"
        "\n"
        "      # The types.\n"
        "      - id: types\n"
        "        entry: mypy\n"
    )

    settings = settings_of_hooks(hooks_file)

    assert settings == {
        "prose": {
            "stages": "[pre-push]",
            "name": "the prose",
            "entry": "vale --no-wrap",
            "files": r"^docs/.*\.md$",
        },
        "types": {"stages": "[pre-commit]", "entry": "mypy"},
    }


@pytest.mark.parametrize(
    ("lines", "unread"),
    [
        pytest.param("        stages:\n          - pre-push\n", "stages:", id="block-list"),
        pytest.param("        args: [--quiet,\n          --fix]\n", "--fix]", id="open-list"),
        pytest.param("        entry: >-\n          vale: docs\n", "vale: docs", id="folded-text"),
        pytest.param('        "args": [--quiet]\n', '"args": [--quiet]', id="quoted-name"),
        pytest.param("        <<: *quiet\n", "<<: *quiet", id="merged-settings"),
        pytest.param("      - id: prose\n", "- id: prose", id="second-hook-of-the-same-id"),
        pytest.param("  - repo: https://example.invalid/prose\n", "- repo: ", id="second-repo"),
    ],
)
def test_the_reader_refuses_a_line_that_could_change_a_hook_unseen(lines: str, unread: str) -> None:
    with pytest.raises(UnreadableHookError, match=re.escape(unread)):
        settings_of_hooks(HOOKS_FILE + lines)
