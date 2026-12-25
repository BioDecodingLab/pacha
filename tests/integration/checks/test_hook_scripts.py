"""Run the hook scripts of scripts/hooks/ in folders of the tests' own (C21, C22 of D-1066).

The scripts of git run in throwaway repositories. The script of Pylint runs with a stand-in for
uv, which takes the place of Pylint's two parts, since a real run takes minutes (D-1114).
"""

import contextlib
import os
import random
import select
import shutil
import signal
import string
import subprocess
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import pytest

from tests.support.default_signals import with_default_signals

REPOSITORY = Path(__file__).resolve().parents[3]
HOOKS = REPOSITORY / "scripts" / "hooks"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"
GITLEAKS = shutil.which("gitleaks")
# The arguments that uv receives for each of Pylint's two parts. The check of every pull request
# rests on scripts/hooks/pylint.sh alone. If the script lost a folder or disabled one message more,
# the check would stay green on code that Pylint should stop (D-1114).
CORE_PART = "run --frozen --quiet pylint src tools"
TESTS_PART = (
    "run --frozen --quiet pylint --disable=missing-function-docstring,redefined-outer-name tests"
)
# The stand-in for uv plays the part of Pylint that its arguments give. It writes them on the pipe
# ANNOUNCE and waits for the end of the pipe RELEASE, which the test holds open. It then writes a
# line on each of its outputs. The part that FAILING gives ends with 16, as Pylint does after a
# message of convention.
STAND_IN_UV = """#!/usr/bin/env bash
part="$*"
echo "$part" >&"$ANNOUNCE"
read -r <&"$RELEASE"
echo "$part: a message"
echo "$part: an error" >&2
if [ "$part" = "$FAILING" ]; then exit 16; fi
"""
# A run of the Pylint script that still goes on after this many seconds is killed, which ends each
# wait of its test, so a broken script fails its test and never hangs it (D-1119).
DEADLINE_SECONDS = 20.0


def _run(command: list[str], folder: Path, env: dict[str, str] | None = None) -> int:
    result = subprocess.run(  # noqa: S603 -- the test runs git, bash and the repository's own hooks.
        command, cwd=folder, env=env, capture_output=True, text=True, check=False
    )
    return result.returncode


def _git(folder: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=Invented Tester", "-c", "user.email=tester@example.invalid"]
    assert _run([GIT, *identity, "-c", "commit.gpgsign=false", *arguments], folder) == 0


def _fake_token() -> str:
    # The token is built at run time, so no secret-like text sits in this file; a fixed seed
    # keeps the run repeatable (D-1119).
    alphabet = string.ascii_letters + string.digits
    return "ghp_" + "".join(random.Random(7).choices(alphabet, k=36))  # noqa: S311 -- a test token, not a secret.


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    (tmp_path / "README.md").write_text("An invented project.\n")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "--quiet", "-m", "docs: start")
    return tmp_path


needs_gitleaks = pytest.mark.skipif(
    GITLEAKS is None, reason="gitleaks is not on the PATH of this computer"
)


@needs_gitleaks
def test_gitleaks_passes_a_clean_change(repository: Path) -> None:
    (repository / "notes.md").write_text("The hooks run first.\n")
    _git(repository, "add", "notes.md")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 0


@needs_gitleaks
def test_gitleaks_stops_a_staged_token(repository: Path) -> None:
    (repository / "settings.toml").write_text(f'github = "{_fake_token()}"\n')
    _git(repository, "add", "settings.toml")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 1


@needs_gitleaks
def test_gitleaks_finds_a_token_that_a_later_commit_deleted(repository: Path) -> None:
    (repository / "settings.toml").write_text(f'github = "{_fake_token()}"\n')
    _git(repository, "add", "settings.toml")
    _git(repository, "commit", "--quiet", "-m", "chore: add settings")
    _git(repository, "rm", "--quiet", "settings.toml")
    _git(repository, "commit", "--quiet", "-m", "chore: remove settings")

    assert _run([BASH, str(HOOKS / "gitleaks.sh")], repository) == 1


@pytest.mark.parametrize(
    ("branch", "verdict"), [("refs/heads/main", 1), ("refs/heads/task/f0x", 0)]
)
def test_a_push_reaches_main_only_through_a_pull_request(
    tmp_path: Path, branch: str, verdict: int
) -> None:
    env = {**os.environ, "PRE_COMMIT_REMOTE_BRANCH": branch}

    assert _run([BASH, str(HOOKS / "no-push-to-main.sh")], tmp_path, env) == verdict


@dataclass(frozen=True)
class PylintRun:
    """A started scripts/hooks/pylint.sh, whose two parts wait until the test releases them.

    Attributes:
        script: The bash process that runs the script.
        announcements: The pipe on which each part writes its arguments as it starts. The pipe
            ends once the script and both parts have ended.
        release: The pipe that holds the parts back until the test closes it.
    """

    script: subprocess.Popen[str]
    announcements: TextIO
    release: TextIO

    def started_parts(self) -> set[str]:
        """Wait until two parts run, and give the arguments of each."""
        return {self.announcements.readline().strip() for _ in range(2)}

    def has_ended_whole(self) -> bool:
        """Tell, without a wait, whether the script and both parts have ended."""
        return self.announcements in select.select([self.announcements], [], [], 0)[0]


def _kill_group(leader: int) -> None:
    """Kill every process that is left of the group that the given process leads or led."""
    # mypy checks the code as Windows too, whose os module lacks killpg, so it needs this test.
    if sys.platform != "win32":
        # A finished run left no process in its group, so a missing group is no fault.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(leader, signal.SIGKILL)


@contextlib.contextmanager
def _pylint_run(folder: Path, failing: str = "") -> Iterator[PylintRun]:
    """Start the Pylint script with the stand-in for uv, and stop whatever the test leaves running.

    Args:
        folder: The test's own folder, which receives the stand-in and, in «outputs», the files
            that the script makes.
        failing: The part that fails, CORE_PART or TESTS_PART, or an empty text for neither.

    Yields:
        The started run.
    """
    stand_in = folder / "bin" / "uv"
    stand_in.parent.mkdir()
    stand_in.write_text(STAND_IN_UV, encoding="utf-8")
    stand_in.chmod(0o755)
    (folder / "outputs").mkdir()
    announce_read, announce_write = os.pipe()
    release_read, release_write = os.pipe()
    environment = os.environ | {
        "PATH": os.pathsep.join([str(stand_in.parent), os.environ["PATH"]]),
        "TMPDIR": str(folder / "outputs"),
        "ANNOUNCE": str(announce_write),
        "RELEASE": str(release_read),
        "FAILING": failing,
    }
    with (
        os.fdopen(announce_read, encoding="utf-8") as announcements,
        os.fdopen(release_write, "w", encoding="utf-8") as release,
        subprocess.Popen(  # noqa: S603 -- the test runs the repository's own hook script.
            with_default_signals([BASH, str(HOOKS / "pylint.sh")]),
            env=environment,
            stdout=subprocess.PIPE,
            text=True,
            pass_fds=(announce_write, release_read),
            # The parts share the script's process group, so one kill reaches all three.
            start_new_session=True,
        ) as script,
    ):
        # Only the run holds these two ends now, so the announcements end with its last process.
        os.close(announce_write)
        os.close(release_read)
        deadline = threading.Timer(DEADLINE_SECONDS, _kill_group, (script.pid,))
        deadline.start()
        try:
            yield PylintRun(script, announcements, release)
        finally:
            deadline.cancel()
            _kill_group(script.pid)


needs_posix = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no process groups and hands on no numbered pipe"
)


@needs_posix
def test_the_two_parts_of_pylint_run_at_once(tmp_path: Path) -> None:
    with _pylint_run(tmp_path) as run:
        started = run.started_parts()
        run.release.close()
        status = run.script.wait()

    assert started == {CORE_PART, TESTS_PART}
    assert status == 0


@needs_posix
@pytest.mark.parametrize("failing", [CORE_PART, TESTS_PART], ids=["core", "tests"])
def test_a_failing_part_of_pylint_fails_the_script_after_both_whole_outputs(
    tmp_path: Path, failing: str
) -> None:
    with _pylint_run(tmp_path, failing) as run:
        run.release.close()
        output, _ = run.script.communicate()

    assert run.script.returncode == 1
    assert output.splitlines() == [
        f"{CORE_PART}: a message",
        f"{CORE_PART}: an error",
        f"{TESTS_PART}: a message",
        f"{TESTS_PART}: an error",
    ]


@needs_posix
@pytest.mark.parametrize("name", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_a_signal_stops_both_parts_of_pylint_and_leaves_no_file(tmp_path: Path, name: str) -> None:
    stop_signal = signal.Signals[name]
    with _pylint_run(tmp_path) as run:
        started = run.started_parts()
        run.script.send_signal(stop_signal)
        status = run.script.wait()
        ended_whole = run.has_ended_whole()

    assert started == {CORE_PART, TESTS_PART}
    assert status == 128 + stop_signal
    assert ended_whole
    assert not any((tmp_path / "outputs").iterdir())
