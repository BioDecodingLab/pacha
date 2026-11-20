"""Tests that the check «markdownlint» of scripts/check.sh runs the version that its hook pins.

The check runs markdownlint-cli2 through npx from npx's cache and never installs it. Given no
version, npx asks the registry for the latest release and refuses when its cache lacks that
release. On 20 November 2026 markdownlint-cli2 0.24.2 came out, and the check failed on main,
while the hook «markdownlint» still ran its pinned 0.24.1. One pin in both places gives a hook
and the pull-request checks one version of the tool (D-1051).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = ROOT / "scripts" / "check.sh"
HOOKS_FILE = ROOT / ".pre-commit-config.yaml"

HOOK_PIN = re.compile(r"\[markdownlint-cli2@(?P<version>[^\]\s]+)\]")
# The script names the version after «@», as a number or as one of its own variables.
NPX_RUN = re.compile(r'npx --no-install "?markdownlint-cli2(?:@(?P<spec>[^"\s]+))?')


def _check_version(script: str) -> str | None:
    """Give the version of markdownlint-cli2 that the check runs.

    Args:
        script: The text of a check script.

    Returns:
        The version that the npx command names, read from the script's assignment when the
        command names a variable, or None when the command names no version.
    """
    run = NPX_RUN.search(script)
    if run is None or run["spec"] is None:
        return None
    spec = run["spec"]
    if not spec.startswith("$"):
        return spec
    assignment = re.search(rf"^{re.escape(spec[1:])}=(\S+)$", script, re.MULTILINE)
    return None if assignment is None else assignment[1]


def test_the_check_runs_the_markdownlint_version_that_the_hook_pins() -> None:
    hook_pin = HOOK_PIN.search(HOOKS_FILE.read_text(encoding="utf-8"))
    assert hook_pin is not None

    check_version = _check_version(CHECK_SCRIPT.read_text(encoding="utf-8"))

    assert check_version == hook_pin["version"]


def test_a_command_without_a_version_gives_none() -> None:
    script = 'npx --no-install markdownlint-cli2 "docs/**/*.md"'

    version = _check_version(script)

    assert version is None


def test_a_command_gives_its_version_as_a_number_or_through_a_variable() -> None:
    literal = 'npx --no-install markdownlint-cli2@1.2.3 "docs/**/*.md"'
    variable = 'TOOL_VERSION=4.5.6\nnpx --no-install "markdownlint-cli2@$TOOL_VERSION" "docs"'

    versions = (_check_version(literal), _check_version(variable))

    assert versions == ("1.2.3", "4.5.6")
