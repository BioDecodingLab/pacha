"""Tests of the steps of scripts/nightly.sh: each prints its line, and one runs beside the rest.

On 25 November 2026 the steps in a row passed the program's limit for a nightly run, then 150
minutes, and the run's log stayed empty, because only the summary at its end printed the steps
(D-1119). The first tests each run a small run of their own that sources scripts/lib/steps.sh,
as nightly.sh does, with steps whose commands are `true`, `false`, `cp`, a short wait or a check
of a variable set before the step. One step takes its turn in the browser queue of
scripts/lib/browsers.sh. Two tests run lines of nightly.sh itself: the wait for a turn, and the
summary that gives a step's wait. The next ones read nightly.sh and installer.sh, which let the
installer run beside mutmut, give the window's tests the night's first seed and keep the run's
byte-code out of the folders that mutmut copies. The last one runs pytest with such a byte-code
folder.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
STEPS_LIBRARY = REPOSITORY / "scripts" / "lib" / "steps.sh"
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
BROWSERS_LIBRARY = REPOSITORY / "scripts" / "lib" / "browsers.sh"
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


def test_a_browser_step_gives_its_wait_after_its_time_and_another_step_gives_none(
    tmp_path: Path,
) -> None:
    # The queue's lock lies in the run's own folder, and no other run holds it.
    lines = _run(
        f'PACHA_CHECK_CACHE="$OUT/caches"\n. "{CACHES_LIBRARY}"\n. "{BROWSERS_LIBRARY}"\n'
        "step window-tests in_browser_queue true\nstep storybook true",
        tmp_path,
    )
    status = (tmp_path / "window-tests.status").read_text(encoding="utf-8").split()

    assert lines[0].split()[1:3] == ["window-tests", "passed"]
    assert lines[0].endswith("  waited 0 s for the browsers")
    assert lines[1].split()[1:3] == ["storybook", "passed"]
    assert "waited" not in lines[1]
    assert status[0] == "passed"
    assert status[2:] == ["waited", "0", "s", "for", "the", "browsers"]


def test_wait_beside_returns_at_once_when_no_step_runs_beside(tmp_path: Path) -> None:
    lines = _run('step only true\nwait_beside\necho "waited"', tmp_path)

    assert lines[-1] == "waited"


@pytest.mark.parametrize(
    ("setting", "wait"), [(None, "1800"), ("45", "45")], ids=["unset", "set-to-45"]
)
def test_the_nightly_run_waits_30_minutes_for_a_turn_unless_the_setting_says_otherwise(
    setting: str | None, wait: str
) -> None:
    # The nightly run must set its wait before it sources the queue, whose own default is an
    # hour, so the test runs both lines of nightly.sh in their order.
    lines = [
        line
        for line in NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
        if line.startswith("BROWSER_QUEUE_SECONDS=") or line == ". scripts/lib/browsers.sh"
    ]
    environment = {
        name: value for name, value in os.environ.items() if name != "BROWSER_QUEUE_SECONDS"
    }
    if setting is not None:
        environment["BROWSER_QUEUE_SECONDS"] = setting

    shown = subprocess.run(  # noqa: S603 -- the test runs lines of the repository's own script.
        [BASH, "-uc", "\n".join([*lines, 'echo "$BROWSER_QUEUE_SECONDS"'])],
        cwd=REPOSITORY,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )

    assert shown.stdout == f"{wait}\n"


def test_the_summary_gives_a_browser_step_wait_after_its_time(tmp_path: Path) -> None:
    # The loop of nightly.sh's summary reads each step's status, which _run_step writes.
    script = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    loop = r'^for name in "\$\{STEPS\[@\]\}"; do\n.*?^done$'
    summary = re.search(loop, script, re.MULTILINE | re.DOTALL)
    assert summary is not None
    (tmp_path / "window-tests.status").write_text(
        "passed 45 waited 12 s for the browsers\n", encoding="utf-8"
    )
    (tmp_path / "storybook.status").write_text("passed 14 \n", encoding="utf-8")

    lines = _run(f"STEPS=(window-tests storybook)\n{summary[0]}", tmp_path)

    assert lines[0].split()[:3] == ["window-tests", "passed", "45s"]
    assert lines[0].endswith("45s  waited 12 s for the browsers")
    assert lines[1].split() == ["storybook", "passed", "14s"]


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
    # The program stops the run after 360 minutes, so the installer runs beside mutmut, before
    # wait_beside, and its minutes overlap mutmut's rather than add to them.
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
    beside = [index for index, line in enumerate(lines) if line.startswith("step_beside ")]
    waits = [index for index, line in enumerate(lines) if line == "wait_beside"]
    installer = [index for index, line in enumerate(lines) if line.startswith("step installer ")]

    assert [lines[index].split()[1] for index in beside] == ["mutation"]
    assert len(installer) == 1
    assert len(waits) == 1
    assert beside[0] < installer[0] < waits[0]


def test_the_hooks_run_last_among_the_steps_and_after_the_windows_install() -> None:
    # Prettier, ESLint, tsc and vitest start from the packages that window-install installs, and
    # wait_beside ends the steps that the program's 360 minutes count (D-1114).
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()
    end = lines.index("wait_beside")
    steps = [line for line in lines if re.match(r"(\w+=\S+ )?step ", line)]

    assert ". scripts/lib/hooks.sh" in lines
    assert steps[-1] == "step hooks try_every_hook"
    assert "step window-install window_install" in steps
    assert lines.index(steps[-1]) < end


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
        'PACHA_FAST_CHECK_SEED="$FIRST_SEED" step window-tests in_browser_queue window_tests "$OUT"'
    )
    assert "SEED_VARIABLE = 'PACHA_FAST_CHECK_SEED';" in FAST_CHECK_SEED.read_text(encoding="utf-8")


def test_the_nightly_audit_judges_the_python_packages_as_the_check_does() -> None:
    # Both scripts call the one function of scripts/lib/advisories.sh, so an exception passes
    # and lapses in the nightly run as it does in the check pip-audit (D-1114).
    nightly = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    lines = nightly.splitlines()

    assert 'step pip-audit python_audit "$OUT"' in lines
    assert ". scripts/lib/advisories.sh" in lines
    assert "run pip-audit" not in nightly


def test_the_nightly_run_audits_what_the_checks_of_dependencies_skip_on_a_branch() -> None:
    # A flaw that is published after a branch left main shows only here (D-1114). Both scripts
    # call the one function commitlint_audit, so the night audits commitlint's packages as the
    # check commitlint-packages does. test_cargo_deny_crates.py runs the step rust-audit, and the
    # test above holds pip-audit.
    lines = NIGHTLY_SCRIPT.read_text(encoding="utf-8").splitlines()

    assert "step rust-audit rust_audit" in lines
    assert 'step npm-audit window_audit "$OUT"' in lines
    assert "step commitlint-audit commitlint_audit" in lines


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
