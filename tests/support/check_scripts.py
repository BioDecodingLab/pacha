"""Read the commands of the repository's check scripts and the settings of its hooks.

The tests of tests/unit/architecture/ read what scripts/check.sh, scripts/nightly.sh and their
libraries run, and which hooks .pre-commit-config.yaml holds (D-1119). Two test files of
tests/integration/checks/, test_check_pre_commit.py with a stand-in pre-commit and
test_hook_files.py with the real one, run the check «pre-commit» itself.
"""

import re
import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
CHECK_SCRIPT = SCRIPTS / "check.sh"
HOOKS_LIBRARY = SCRIPTS / "lib" / "hooks.sh"
WINDOW_LIBRARY = SCRIPTS / "lib" / "window.sh"
HOOKS_FILE = ROOT / ".pre-commit-config.yaml"

# A function of a bash script opens with `name() {` at the first column and closes with `}`
# there.
_FUNCTION = re.compile(r"^(?P<name>\w+)\(\) \{\n(?P<body>.*?)^\}$", re.MULTILINE | re.DOTALL)
# The hooks file writes each hook under this line: its id first, then each setting with its value
# on a line of its own.
_HOOKS_START = "\n    hooks:\n"
_HOOK_ID = re.compile(r"^ {6}- id: (?P<id>\S+)$")
_SETTING = re.compile(r"^ {8}(?P<name>\w+): (?P<value>\S.*)$")
_DEFAULT_STAGES = re.compile(r"^default_stages: (?P<stages>.+)$", re.MULTILINE)
_COVERED_HOOKS = re.compile(r"^COVERED_HOOKS=\(\n(?P<pairs>.*?)^\)$", re.MULTILINE | re.DOTALL)
# The line by which scripts/check.sh loads a library, at the first column.
_LOADED_LIBRARY = re.compile(r"^\. (?P<path>scripts/lib/\S+)$", re.MULTILINE)


class UnreadableHookError(ValueError):
    """The reader of the hooks file met a line that it does not know."""

    def __init__(self, line: str) -> None:
        """Name the line that the reader stopped at."""
        super().__init__(f"the reader does not parse «{line}» as the id or a setting of a hook")


def commands_of(script: str) -> list[str]:
    """Give each command of a bash text on one line, without its comments.

    Args:
        script: The text, whose long commands go on after a backslash.

    Returns:
        One text per line that is not a comment, with each continued line joined to the one
        before and every run of spaces made one space.
    """
    lines = re.sub(r"\\\n", " ", script).splitlines()
    return [" ".join(line.split()) for line in lines if line.strip() and line.lstrip()[0] != "#"]


def functions_of(script: str) -> dict[str, str]:
    """Give the body of each function that a bash script defines, by the function's name."""
    return {function["name"]: function["body"] for function in _FUNCTION.finditer(script)}


def inputs_of(array: str) -> list[str]:
    """Give the files and folders that an array of inputs of scripts/check.sh names.

    Args:
        array: The array's name, such as `WINDOW_TEST_INPUTS`.

    Returns:
        Each path as the script writes it, relative to the root of the repository.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    found = re.search(rf"^{array}=\((?P<paths>[^()]*)\)$", script, re.MULTILINE)
    assert found, f"scripts/check.sh holds no array {array}"
    return found["paths"].split()


def hook_settings() -> dict[str, dict[str, str]]:
    """Give the settings of each hook of .pre-commit-config.yaml, by the hook's id."""
    return settings_of_hooks(HOOKS_FILE.read_text(encoding="utf-8"))


def settings_of_hooks(hooks_file: str) -> dict[str, dict[str, str]]:
    """Give the settings of each hook of a hooks file, by the hook's id.

    The project declares no YAML reader, so this one reads the file's own form and refuses every
    other: a setting that it passed over could change what a hook runs while the tests still
    take the hook for covered.

    Args:
        hooks_file: The text of a hooks file, whose hooks all stand in one local repository.

    Returns:
        Each setting as the file writes it, such as `[python, pyi]`, without its comments. A
        hook that names no stage gets the file's default stages.

    Raises:
        UnreadableHookError: When a line is neither a comment, nor a hook's id, nor a setting
            with its whole value, or when an id stands twice. An item of a list below its
            setting is such a line.
    """
    head, _, written_hooks = hooks_file.partition(_HOOKS_START)
    default_stages = _DEFAULT_STAGES.search(head)
    assert default_stages, "the hooks file names no default stages"
    assert written_hooks, "the hooks file holds no list of hooks"
    hooks: dict[str, dict[str, str]] = {}
    settings: dict[str, str] = {}
    for line in written_hooks.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        # YAML ends a value where a space and a number sign start a comment.
        text = line.partition(" #")[0].rstrip()
        hook, setting = _HOOK_ID.match(text), _SETTING.match(text)
        if hook and hook["id"] not in hooks:
            settings = {"stages": default_stages["stages"]}
            hooks[hook["id"]] = settings
        elif setting and hooks:
            settings[setting["name"]] = setting["value"]
        else:
            raise UnreadableHookError(line)
    return hooks


def left_out_hooks() -> dict[str, str]:
    """Give the hooks that scripts/check.sh leaves out, each with the check that covers it."""
    table = _COVERED_HOOKS.search(CHECK_SCRIPT.read_text(encoding="utf-8"))
    assert table, "scripts/check.sh holds no table COVERED_HOOKS"
    pairs = (pair.split() for pair in shlex.split(table["pairs"]))
    return dict(pairs)


def pre_commit_check(out: Path, rust_target: str) -> str:
    """Give a bash program that runs the check «pre-commit» as scripts/check.sh defines it.

    The program sources the libraries that scripts/check.sh loads, so the queues and the base of
    the run stay in place, and a library that the script no longer loads is missing here too. Its
    `run` starts a tool from the PATH, where scripts/check.sh starts it from the project's
    environment, so a test chooses the pre-commit that the check starts.

    Args:
        out: The folder of the check's own files.
        rust_target: The slot of the Rust build folder, which scripts/check.sh takes before this
            check.

    Returns:
        The program, for a bash that stands in the root of a repository.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    start = script.index("\nCOVERED_HOOKS=(\n")
    end = script.index("\n}\n", script.index("\ncheck_pre_commit() {\n", start)) + len("\n}\n")
    libraries = [ROOT / library["path"] for library in _LOADED_LIBRARY.finditer(script)]
    return "\n".join(
        [
            "set -uo pipefail",
            *(f". {shlex.quote(str(library))}" for library in libraries),
            f"OUT={shlex.quote(str(out))}",
            f"RUST_TARGET={shlex.quote(rust_target)}",
            'run() { "$@"; }',
            script[start:end],
            "check_pre_commit",
        ]
    )
