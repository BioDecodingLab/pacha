"""Tests of the steps of scripts/nightly.sh: each prints its line, and one runs beside the rest.

The program stops a nightly run after 150 minutes. On 25 November 2026 the steps in a row passed
that limit, and the run's log stayed empty, because only the summary at its end printed the
steps (D-1119). The first tests each run a small run of their own that sources
scripts/lib/steps.sh, as nightly.sh does, with steps whose commands are `true`, `false`, `cp`, a
short wait or a check of a variable set before the step. The next ones read nightly.sh and
installer.sh, which let the installer run beside mutmut, give the window's tests the night's
first seed and keep the run's byte-code out of the folders that mutmut copies. The last one runs
pytest with such a byte-code folder.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
STEPS_LIBRARY = REPOSITORY / "scripts" / "lib" / "steps.sh"
NIGHTLY_SCRIPT = REPOSITORY / "scripts" / "nightly.sh"
INSTALLER_SCRIPT = REPOSITORY / "scripts" / "installer.sh"
FAST_CHECK_SEED = REPOSITORY / "window" / "scripts" / "fast-check-seed.ts"
BASH = shutil.which("bash") or "bash"
# A step that waits for a file polls every tenth of a second, up to 200 times, so a run whose
# steps do not overlap fails within 20 seconds instead of hanging (D-1119).
WAIT_FOR_FILE = (
    'n=0; until [ -f "$1" ]; do n=$((n + 1)); [ "$n" -gt 200 ] && exit 1; sleep 0.1; done'
)

# The program runs nightly.sh only on the node, which runs Linux, so these tests skip the
# Windows job of systems.yml (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="the program runs scripts/nightly.sh only on the node, which runs Linux",
)


def _run(body: str, out: Path) -> list[str]:
    """Run a script that sources the library with OUT set, and give the lines it printed."""
    script = f'set -uo pipefail\nOUT="$2"\n. "$1"\n{body}\n'
    shown = subprocess.run(  # noqa: S603 -- the test runs its own script in bash.
        [BASH, "-c", script, "run", str(STEPS_LIBRARY), str(out)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return shown.stdout.splitlines()


def test_each_step_prints_its_line_before_the_next_step_starts(tmp_path: Path) -> None:
    # The second step copies what the run has printed so far, as a log the program reads
    # after it stops a run.
    lines = _run(
        'exec >"$OUT/run.out"\n'
        "step first true\n"
        'step second cp "$OUT/run.out" "$OUT/seen.out"\n'
        "step third false",
        tmp_path,
    )
    seen = (tmp_path / "seen.out").read_text(encoding="utf-8").split()
    printed = (tmp_path / "run.out").read_text(encoding="utf-8").splitlines()

    assert lines == []
    assert seen[:3] == ["step", "first", "passed"]
    assert [line.split()[1:3] for line in printed] == [
        ["first", "passed"],
        ["second", "passed"],
        ["third", "failed"],
    ]
    assert (tmp_path / "third.status").read_text(encoding="utf-8").split()[0] == "failed"


def test_a_step_beside_runs_while_the_next_steps_run(tmp_path: Path) -> None:
    # The step beside passes only when the file appears while it waits, and only the later
    # step in the foreground writes that file.
    lines = _run(
        f"step_beside slow sh -c '{WAIT_FOR_FILE}' wait \"$OUT/go\"\n"
        'step fast touch "$OUT/go"\n'
        "wait_beside\n"
        'cp "$OUT/slow.status" "$OUT/after-wait.status"\n'
        'printf "%s\\n" "${STEPS[@]}"',
        tmp_path,
    )
    after_wait = (tmp_path / "after-wait.status").read_text(encoding="utf-8").split()

    # Both steps end within a tenth of a second, so their lines may come in either order.
    assert sorted(line.split()[1:3] for line in lines[:2]) == [
        ["fast", "passed"],
        ["slow", "passed"],
    ]
    assert after_wait[0] == "passed"
    assert lines[2:] == ["slow", "fast"]


def test_wait_beside_returns_at_once_when_no_step_runs_beside(tmp_path: Path) -> None:
    lines = _run('step only true\nwait_beside\necho "waited"', tmp_path)

    assert lines[-1] == "waited"


def test_a_variable_set_before_a_step_reaches_its_command_and_no_later_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # nightly.sh hands the window's tests their seed by a variable set before the step, so the
    # variable must pass through step and _run_step to the command, and end with that step.
    # A person may export the variable to replay a night's draws, so the test unsets the
    # variable first and keeps its own environment.
    monkeypatch.delenv("PACHA_FAST_CHECK_SEED", raising=False)
    _run(
        "PACHA_FAST_CHECK_SEED=42 step seeded sh -c '[ \"$PACHA_FAST_CHECK_SEED\" = 42 ]'\n"
        "step later sh -c '[ -z \"${PACHA_FAST_CHECK_SEED+set}\" ]'",
        tmp_path,
    )

    assert (tmp_path / "seeded.status").read_text(encoding="utf-8").split()[0] == "passed"
    assert (tmp_path / "later.status").read_text(encoding="utf-8").split()[0] == "passed"


def test_the_installer_runs_beside_the_mutation_step() -> None:
    # The program stops the run after 150 minutes, so the installer runs beside mutmut, before
    # wait_beside, rather than after mutmut has ended.
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
    beside = [index for index, line in enumerate(lines) if line.startswith("step_beside ")]
    waits = [index for index, line in enumerate(lines) if line == "wait_beside"]
    installer = [index for index, line in enumerate(lines) if line.startswith("step installer ")]

    assert [lines[index].split()[1] for index in beside] == ["mutation"]
    assert len(installer) == 1
    assert len(waits) == 1
    assert beside[0] < installer[0] < waits[0]


def test_the_window_tests_draw_from_the_nights_first_seed() -> None:
    # The pull-request checks leave the variable unset, so the window's properties draw from
    # one fixed seed there, and from a new seed each night (D-1119). The window reads the
    # variable that nightly.sh sets.
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
    first_seed = [index for index, line in enumerate(lines) if line.startswith("FIRST_SEED=")]
    window_tests = [index for index, line in enumerate(lines) if "step window-tests " in line]

    assert len(first_seed) == 1
    assert len(window_tests) == 1
    assert first_seed[0] < window_tests[0]
    assert lines[window_tests[0]] == (
        'PACHA_FAST_CHECK_SEED="$FIRST_SEED" step window-tests window_tests "$OUT"'
    )
    assert "SEED_VARIABLE = 'PACHA_FAST_CHECK_SEED';" in FAST_CHECK_SEED.read_text(encoding="utf-8")


def test_the_installer_keeps_mutmut_in_the_project_environment() -> None:
    # A sync of the project's own environment without --inexact would remove the nightly group,
    # mutmut included, from under the mutation step that runs beside the installer. A sync that
    # names its own environment through UV_PROJECT_ENVIRONMENT leaves the project's alone.
    script = INSTALLER_SCRIPT.read_text(encoding="utf-8").replace("\\\n", " ")
    commands = [line.lstrip() for line in script.splitlines() if not line.lstrip().startswith("#")]
    syncs = [line for line in commands if "uv sync " in line]
    own = [line for line in syncs if not line.startswith("UV_PROJECT_ENVIRONMENT=")]

    assert own
    assert all("--inexact" in line.split() for line in own)


def test_the_byte_code_folder_is_set_before_the_mutation_step_starts() -> None:
    # mutmut copies src/, tools/ and tests/ at its start while the first test step writes
    # byte-code, and a file that vanishes during the copy stops mutmut. The folder of the run's
    # byte-code is therefore set before mutmut starts, and it lies in build/, which mutmut never
    # copies.
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
    exports = [
        index for index, line in enumerate(lines) if line.startswith("export PYTHONPYCACHEPREFIX=")
    ]
    beside = [index for index, line in enumerate(lines) if line.startswith("step_beside mutation ")]

    assert len(exports) == 1
    assert len(beside) == 1
    assert exports[0] < beside[0]
    assert lines[exports[0]].startswith('export PYTHONPYCACHEPREFIX="$ROOT/build/')


def test_pytest_writes_no_byte_code_beside_the_code_under_a_byte_code_folder(
    tmp_path: Path,
) -> None:
    # The nightly run relies on Python's import and pytest's assertion rewriter both writing
    # into the folder that PYTHONPYCACHEPREFIX names, so a test file and the module that it
    # imports leave no __pycache__ beside them.
    project = tmp_path / "project"
    project.mkdir()
    (project / "rule.py").write_text(
        "def double(value: int) -> int:\n    return 2 * value\n", encoding="utf-8"
    )
    (project / "test_rule.py").write_text(
        "from rule import double\n\n\ndef test_double() -> None:\n    assert double(2) == 4\n",
        encoding="utf-8",
    )
    prefix = tmp_path / "pycache"
    # The child keeps none of this run's Python or test settings: PYTHONDONTWRITEBYTECODE would
    # stop all byte-code, and HYPOTHESIS_PROFILE names a profile that only tests/conftest.py
    # registers.
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path),
        "PYTHONPYCACHEPREFIX": str(prefix),
    }

    subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "test_rule.py"],
        cwd=project,
        env=environment,
        check=True,
        capture_output=True,
    )

    cached = prefix.joinpath(*project.parts[1:])
    assert not list(project.rglob("__pycache__"))
    assert sorted(path.name.split(".")[0] for path in cached.glob("*.pyc")) == ["rule", "test_rule"]
