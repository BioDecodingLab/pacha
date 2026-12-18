"""Run `with_fetch_retries` of scripts/lib/advisories.sh with an invented cargo and sleep.

cargo-deny downloads its advisory database from github.com before it reads any crate, and on
17 December 2026 four check runs of the node, the check of main among them, failed cargo-deny
because that download could not connect. `with_fetch_retries` runs a command again while it
fails on the download, and never when it fails on a finding (D-1119). The invented cargo
answers each call as the test scripts it and writes down its arguments; the invented sleep
writes down its pause and returns at once.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
BASH = shutil.which("bash") or "bash"
COMMAND = "cargo deny --manifest-path rust/Cargo.toml check"
ARGUMENTS = "deny --manifest-path rust/Cargo.toml check"
# The line that cargo-deny 0.20.2 printed on the node when git could not reach github.com.
DOWNLOAD_FAILURE = (
    "2026-12-18 01:00:13 [ERROR] failed to fetch advisory database "
    "https://github.com/RustSec/advisory-db with cli: failed to fetch latest changes"
)
# cargo-deny 0.20.2 prints this line for a crate whose licence deny.toml does not allow. The
# line holds «failed», so the test shows that only the whole text of a failed download starts a
# new attempt.
FINDING = "error[rejected]: failed to satisfy license requirements"
FINDING_STATUS = 4
PASSED = "advisories ok, bans ok, licenses ok, sources ok"
# The invented cargo writes its arguments on a line of their own, then answers as the call's
# word in CARGO_ANSWERS says: «download» fails on the download, «finding» fails on a flaw,
# «passes» passes, and «passes-naming-a-download» passes and still prints the download's text.
FAKE_CARGO = f"""#!/bin/sh
echo "$*" >>"$CARGO_CALLS"
call=$(wc -l <"$CARGO_CALLS")
answer=$(echo "$CARGO_ANSWERS" | cut -d ' ' -f "$call")
case $answer in
  download) echo "{DOWNLOAD_FAILURE}" >&2; exit 1 ;;
  finding) echo "{FINDING}" >&2; exit {FINDING_STATUS} ;;
  passes) echo "{PASSED}" ;;
  passes-naming-a-download) echo "{DOWNLOAD_FAILURE}" >&2; echo "{PASSED}" ;;
esac
"""
FAKE_SLEEP = """#!/bin/sh
echo "$1" >>"$SLEEP_CALLS"
"""

pytestmark = pytest.mark.skipif(
    sys.platform != "linux",
    reason="the program runs the check scripts only on the node, which runs Linux",
)


@dataclass(frozen=True)
class RetriedRun:
    """What one run of `with_fetch_retries` did.

    Attributes:
        status: The run's exit status.
        output: What the run printed on its standard output.
        cargo_calls: The arguments of each call to the invented cargo, in order.
        pauses: The seconds of each call to the invented sleep, in order.
        temporary_files: The files left in the run's own temporary folder.
    """

    status: int
    output: str
    cargo_calls: tuple[str, ...]
    pauses: tuple[str, ...]
    temporary_files: tuple[Path, ...]


def _install(folder: Path, name: str, text: str) -> None:
    program = folder / name
    program.write_text(text, encoding="utf-8")
    program.chmod(0o755)


def _run(
    folder: Path,
    answers: str,
    attempts: str | None = None,
    pause: str | None = None,
) -> RetriedRun:
    """Run `with_fetch_retries` over the invented cargo, in the test's own folder.

    Args:
        folder: The test's own folder, which receives the invented programs, their logs and
            the run's temporary folder.
        answers: The invented cargo's answer to each call, such as «download passes».
        attempts: ADVISORY_FETCH_ATTEMPTS, or None to leave it unset.
        pause: ADVISORY_FETCH_PAUSE_SECONDS, or None to leave it unset.

    Returns:
        What the run did.
    """
    programs = folder / "bin"
    programs.mkdir()
    _install(programs, "cargo", FAKE_CARGO)
    _install(programs, "sleep", FAKE_SLEEP)
    cargo_calls = folder / "cargo-calls"
    cargo_calls.touch()
    pauses = folder / "sleep-calls"
    pauses.touch()
    temporary = folder / "tmp"
    temporary.mkdir()
    settings = {"ADVISORY_FETCH_ATTEMPTS": attempts, "ADVISORY_FETCH_PAUSE_SECONDS": pause}
    environment = {name: value for name, value in os.environ.items() if name not in settings}
    environment |= {name: value for name, value in settings.items() if value is not None}
    environment |= {
        "PATH": f"{programs}{os.pathsep}{os.environ.get('PATH', '')}",
        "CARGO_CALLS": str(cargo_calls),
        "CARGO_ANSWERS": answers,
        "SLEEP_CALLS": str(pauses),
        "TMPDIR": str(temporary),
    }

    # A run that never stops trying fails the test at the timeout instead of hanging it.
    result = subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        [BASH, "-c", f'. "{LIBRARY}" && with_fetch_retries {COMMAND}'],
        check=False,
        timeout=60,
        capture_output=True,
        text=True,
        env=environment,
        cwd=folder,
    )
    return RetriedRun(
        status=result.returncode,
        output=result.stdout,
        cargo_calls=tuple(cargo_calls.read_text(encoding="utf-8").splitlines()),
        pauses=tuple(pauses.read_text(encoding="utf-8").splitlines()),
        temporary_files=tuple(sorted(temporary.iterdir())),
    )


def test_a_failed_download_runs_the_command_again_until_it_passes(tmp_path: Path) -> None:
    run = _run(tmp_path, "download download passes")

    assert run.status == 0
    assert run.cargo_calls == (ARGUMENTS,) * 3
    assert run.output.splitlines()[-1] == PASSED


@pytest.mark.parametrize(
    ("attempts", "calls"), [(None, 3), ("2", 2)], ids=["unset-three", "set-to-two"]
)
def test_downloads_that_keep_failing_fail_the_command_after_the_attempts_that_the_setting_gives(
    tmp_path: Path, attempts: str | None, calls: int
) -> None:
    run = _run(tmp_path, "download download download download", attempts=attempts)

    assert run.status == 1
    assert run.cargo_calls == (ARGUMENTS,) * calls
    assert run.pauses == ("30",) * (calls - 1)
    assert run.output.splitlines()[1] == (
        f"cargo-deny could not download its advisory database in attempt 1 of {calls}; "
        "the next attempt starts in 30 s"
    )
    assert run.output.splitlines()[-2:] == [
        DOWNLOAD_FAILURE,
        f"cargo-deny could not download its advisory database in {calls} attempts",
    ]


@pytest.mark.parametrize(("pause", "seconds"), [(None, "30"), ("5", "5")], ids=["unset", "set"])
def test_each_new_attempt_waits_the_pause_that_the_setting_gives(
    tmp_path: Path, pause: str | None, seconds: str
) -> None:
    run = _run(tmp_path, "download download passes", pause=pause)

    assert run.pauses == (seconds, seconds)
    assert run.output.splitlines()[1] == (
        "cargo-deny could not download its advisory database in attempt 1 of 3; "
        f"the next attempt starts in {seconds} s"
    )


def test_a_finding_fails_the_command_at_once_with_its_own_status_and_text(
    tmp_path: Path,
) -> None:
    run = _run(tmp_path, "finding passes")

    assert run.status == FINDING_STATUS
    assert run.cargo_calls == (ARGUMENTS,)
    assert not run.pauses
    assert run.output.splitlines() == [FINDING]


def test_a_passing_command_never_runs_again_even_when_it_prints_the_text_of_a_failed_download(
    tmp_path: Path,
) -> None:
    run = _run(tmp_path, "passes-naming-a-download passes")

    assert run.status == 0
    assert run.cargo_calls == (ARGUMENTS,)


def test_the_retries_leave_no_file_of_the_output_behind(tmp_path: Path) -> None:
    run = _run(tmp_path, "download passes")

    assert run.status == 0
    assert not run.temporary_files
