"""Tests that the check «mypy» of scripts/check.sh runs as each system, with caches of its own.

The check «pre-commit» leaves the hook «mypy» out, since the check «mypy» covers it, unless the run
changes a file that starts the hooks (D-1114). The check then tries every hook, so the hook «mypy»
runs beside the check «mypy». Two mypy runs on one cache can read each other's half-written
entries. On 20 November 2026 the hook crashed on main with mypy's «INTERNAL ERROR», an assertion on
a duplicated dependency list, while the check «mypy» passed (D-1119).

The node runs Linux, so the check also runs mypy as Windows and as macOS, which GitHub's
machines run only on their schedule. Each system takes a slot of its own lasting cache from
scripts/lib/caches.sh. The tests of that run call the script's own function in bash, beside
the library of the caches and a stand-in for `uv run` that prints the words it receives.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = ROOT / "scripts" / "check.sh"
CACHES_LIBRARY = ROOT / "scripts" / "lib" / "caches.sh"
HOOKS_FILE = ROOT / ".pre-commit-config.yaml"
PROJECT_FILE = ROOT / "pyproject.toml"

# The hooks file gives each hook its id on one line and its command on a later «entry:» line.
HOOK_ENTRY = re.compile(r"^\s*- id: mypy\n(?:\s+\w+: .*\n)*?\s+entry: (?P<entry>.+)$", re.MULTILINE)
# The script starts each check from a line at the first column, as test_check_script_phases.py
# reads them. Only that line says what the check «mypy» runs; a function that it does not name
# never runs, however it calls mypy.
START_MYPY = re.compile(r"^start mypy (?P<command>.+)$", re.MULTILINE)
RUN_MYPY = re.compile(r"^\s*run mypy(?P<arguments>.*)$", re.MULTILINE)
BASH = shutil.which("bash") or "bash"
# mypy's names of the three systems that PACHA ships for, in the order the check runs them.
SYSTEMS = ("linux", "win32", "darwin")
# The stand-in for `uv run` prints the words it receives. As the system that FAILING names, it
# prints an error as mypy writes one and fails, so a test can tell which system's run failed.
STAND_IN = """run() {
  echo "$*"
  if [ "$3" = "$FAILING" ]; then
    echo "src/pacha/clock.py:294: error: Module has no attribute" >&2
    return 1
  fi
}
"""

# check.sh runs only on the node, which runs Linux, so its function needs a POSIX shell and sed.
needs_posix_shell = pytest.mark.skipif(
    sys.platform == "win32", reason="scripts/check.sh runs on the node, which runs Linux"
)


def _function_body(script: str, name: str) -> str:
    """Give the body of a shell function that a check script defines.

    Args:
        script: The text of a check script, whose functions open with `name() {` and close
            with `}`, both at the first column.
        name: The function's name.

    Returns:
        The lines between the opening and the closing line, or an empty text when the script
        defines no function of that name.
    """
    function = re.search(
        rf"^{re.escape(name)}\(\) \{{\n(?P<body>.*?)^\}}$", script, re.MULTILINE | re.DOTALL
    )
    return function["body"] if function else ""


def _mypy_runs(script: str) -> list[list[str]]:
    """Give the arguments of each mypy command that the line «start mypy» of a script runs.

    Args:
        script: The text of a check script.

    Returns:
        One list of words per mypy command: the start line's own command when it runs mypy,
        or else each mypy command in the body of the function that the start line names.
        The result is empty when the script has no such line or the line runs no mypy.
    """
    start = START_MYPY.search(script)
    if start is None:
        return []
    command = shlex.split(start["command"])
    if command[:2] == ["run", "mypy"]:
        return [command[2:]]
    body = _function_body(script, command[0])
    return [shlex.split(run["arguments"]) for run in RUN_MYPY.finditer(body)]


def _cache_dir(arguments: list[str]) -> str:
    """Give the cache folder that a mypy command reads and writes.

    Args:
        arguments: The words of a command that runs mypy.

    Returns:
        The folder after `--cache-dir`, or else the project's setting, or else mypy's default.
    """
    for index, word in enumerate(arguments):
        if word == "--cache-dir":
            return arguments[index + 1]
        if word.startswith("--cache-dir="):
            return word.removeprefix("--cache-dir=")
    settings = tomllib.loads(PROJECT_FILE.read_text(encoding="utf-8"))
    return str(settings["tool"]["mypy"].get("cache_dir", ".mypy_cache"))


def test_the_mypy_check_and_the_mypy_hook_keep_separate_caches() -> None:
    check_runs = _mypy_runs(CHECK_SCRIPT.read_text(encoding="utf-8"))
    hook_entry = HOOK_ENTRY.search(HOOKS_FILE.read_text(encoding="utf-8"))
    assert check_runs
    assert hook_entry is not None

    check_caches = [_cache_dir(arguments) for arguments in check_runs]
    hook_cache = _cache_dir(shlex.split(hook_entry["entry"]))

    assert hook_cache not in check_caches


def test_a_start_line_that_runs_mypy_itself_ignores_the_functions_of_the_script() -> None:
    script = 'check_mypy() {\n  run mypy --cache-dir "$OUT/mypy-cache"\n}\nstart mypy run mypy\n'

    runs = _mypy_runs(script)

    assert [_cache_dir(arguments) for arguments in runs] == [".mypy_cache"]


def test_a_start_line_that_names_a_function_reads_every_mypy_command_of_its_body() -> None:
    script = (
        'check_mypy() {\n  run mypy --cache-dir "$OUT/mypy-cache"\n  run mypy tools\n}\n'
        "check_pylint() {\n  run mypy --cache-dir build/other\n}\n"
        "start mypy check_mypy\n"
    )

    runs = _mypy_runs(script)

    assert runs == [["--cache-dir", "$OUT/mypy-cache"], ["tools"]]


def test_a_start_line_that_names_a_function_without_mypy_reads_no_command() -> None:
    script = "check_pylint() {\n  run pylint src\n}\nstart mypy check_pylint\n"

    runs = _mypy_runs(script)

    assert runs == []


def test_a_command_without_a_cache_folder_reads_the_default_one() -> None:
    arguments = shlex.split("uv run --frozen --quiet mypy")

    cache = _cache_dir(arguments)

    assert cache == ".mypy_cache"


def test_a_command_reads_the_cache_folder_in_either_form() -> None:
    spaced = shlex.split('run mypy --cache-dir "$OUT/mypy-cache"')
    joined = shlex.split("run mypy --cache-dir=build/checks/mypy-cache")

    caches = (_cache_dir(spaced), _cache_dir(joined))

    assert caches == ("$OUT/mypy-cache", "build/checks/mypy-cache")


def _run_mypy_check(folder: Path, failing: str) -> subprocess.CompletedProcess[str]:
    """Run the function check_mypy of scripts/check.sh in bash, beside the stand-in for uv run.

    Args:
        folder: The test's own folder, which the script names OUT and which holds the lasting
            caches in its folder «caches».
        failing: The system whose run fails, or a word that names no system.

    Returns:
        The finished bash run, with its output as text.
    """
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    definition = f"check_mypy() {{\n{_function_body(script, 'check_mypy')}}}\n"
    # check.sh sets pipefail, so a failed mypy fails its pipe into sed.
    library = f". {shlex.quote(str(CACHES_LIBRARY))}\n"
    program = f"set -uo pipefail\n{library}{STAND_IN}{definition}check_mypy\n"
    return subprocess.run(  # noqa: S603  # bash runs the repository's own script function.
        [BASH, "-c", program],
        cwd=folder,
        env={
            "PATH": os.environ.get("PATH", ""),
            "OUT": str(folder),
            "FAILING": failing,
            "PACHA_CHECK_CACHE": str(folder / "caches"),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


@needs_posix_shell
def test_the_mypy_check_runs_as_each_system_with_a_lasting_cache_of_its_own(
    tmp_path: Path,
) -> None:
    run = _run_mypy_check(tmp_path, failing="none")

    slots = {system: tmp_path / "caches" / f"mypy-{system}" / "1" for system in SYSTEMS}
    folders = f"{tmp_path}/src {tmp_path}/tests {tmp_path}/tools"
    assert run.returncode == 0
    assert run.stdout.splitlines() == [
        line
        for system in SYSTEMS
        for line in (
            f"mypy-{system} uses its lasting cache {slots[system]}",
            f"{system}: mypy --platform {system} --cache-dir {slots[system]} {folders}",
        )
    ]


@needs_posix_shell
@pytest.mark.parametrize("failing", SYSTEMS)
def test_an_error_as_one_system_fails_the_mypy_check_and_names_that_system(
    tmp_path: Path, failing: str
) -> None:
    run = _run_mypy_check(tmp_path, failing)

    lines = run.stdout.splitlines()
    assert run.returncode == 1
    assert f"{failing}: src/pacha/clock.py:294: error: Module has no attribute" in lines
    assert [line.split(": ", 1)[0] for line in lines if "--platform" in line] == list(SYSTEMS)
