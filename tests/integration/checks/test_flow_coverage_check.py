"""Run the check flow-coverage of scripts/check.sh over throwaway branches and stand-in tools.

The check hands tools.flow_coverage the text that the use cases come from: the messages of the
branch's commits, and the body of the branch's pull request when gh gives one. The program
checks a detached worktree, so each test arranges the following:

- A throwaway repository on a detached HEAD that is a merge of main.
- A stand-in gh on the PATH that finds a pull request only from the branch's last commit that is
  no merge.
- A stand-in for the tool.

The test then runs the check's function as check.sh defines it (D-1047, D-1119).
"""

import re
import shutil
import subprocess
import sys
from enum import Enum
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.support.throwaway_git import isolated_git_environment

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
BASH = shutil.which("bash") or "bash"
GIT = shutil.which("git") or "git"

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119).
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="check.sh runs on the node, under Linux"
)

# The stand-in for the tool keeps its arguments, the variables that the check sets for it and the
# text that --named-in names, and returns the status that the test sets.
STAND_IN = """
run() {
  echo "$*" >"$TOOL_CALL"
  echo "$PYTEST_ADDOPTS $OPENBLAS_NUM_THREADS $OMP_NUM_THREADS $RAYON_NUM_THREADS" >"$TOOL_ENV"
  cat "${@: -1}" >"$TOOL_TEXT"
  return "$TOOL_STATUS"
}
"""


def _function(script: str, name: str) -> str:
    found = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found, f"scripts/check.sh defines no function {name}"
    return found[0]


def _git(repository: Path, environment: dict[str, str], *arguments: str) -> str:
    result = subprocess.run(  # noqa: S603 -- the test runs git on its own throwaway repository.
        [GIT, *arguments],
        capture_output=True,
        text=True,
        check=False,
        cwd=repository,
        env=environment,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class _Branch(Enum):
    """The history that a throwaway branch has when the check runs."""

    MERGED_WITH_MAIN = "two commits of its own, then a merge of main, which moved on"
    WITHOUT_MAIN = "two commits of its own, and no main to compare with"
    WITHOUT_COMMITS = "no commit of its own"


def _arrange(folder: Path, branch: _Branch) -> tuple[Path, dict[str, str], str]:
    """Make a repository on a detached HEAD, as the node checks one.

    The program's own merge of main exists only in this repository, as on the node.

    Returns:
        The repository, the environment of git in it, and the branch's last commit that is no
        merge, which is where GitHub knows the pull request from.
    """
    environment = isolated_git_environment(folder)
    repository = folder / "repository"
    repository.mkdir()
    _git(repository, environment, "init", "--quiet", "--initial-branch=main")
    _git(repository, environment, "commit", "--quiet", "--allow-empty", "-m", "chore: start main")
    if branch is not _Branch.WITHOUT_MAIN:
        _git(repository, environment, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repository, environment, "switch", "--quiet", "--create", "task/one")
    if branch is _Branch.WITHOUT_MAIN:
        _git(repository, environment, "branch", "--delete", "--force", "main")
    # The second message names its use case in its body, apart from its subject line.
    messages = (
        ("feat(annotation): hand back a batch (UC-05)",),
        ("test: add the case", "The case covers UC-12."),
    )
    for paragraphs in messages if branch is not _Branch.WITHOUT_COMMITS else ():
        arguments = [argument for paragraph in paragraphs for argument in ("-m", paragraph)]
        _git(repository, environment, "commit", "--quiet", "--allow-empty", *arguments)
    last = _git(repository, environment, "rev-parse", "HEAD")
    if branch is _Branch.MERGED_WITH_MAIN:
        _git(repository, environment, "switch", "--quiet", "main")
        _git(
            repository, environment, "commit", "--quiet", "--allow-empty", "-m", "chore: main moves"
        )
        _git(repository, environment, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(repository, environment, "switch", "--quiet", "task/one")
        _git(repository, environment, "merge", "--quiet", "--no-ff", "--no-edit", "origin/main")
    _git(repository, environment, "switch", "--quiet", "--detach")
    return repository, environment, last


class _NoBody(Enum):
    """Why gh gives no body for the search of a commit's pull request."""

    NO_PULL_REQUEST = "gh exits with status 0 and prints nothing, as while no open one holds it"
    OFFLINE = "gh fails with an error, as without a network"


def _search(commit: str) -> str:
    """Write the arguments with which the check asks GitHub for the pull request of a commit."""
    return f"pr list --state open --search {commit} --json body --jq .[0].body // empty"


def _stand_in_gh(folder: Path, *, body: str | _NoBody, commit: str) -> dict[str, str]:
    """Put a gh on the PATH that finds a pull request from the commit and nothing else.

    For the search of an open pull request by that commit, it prints the body, or it answers as
    the _NoBody member says. Any other call fails with status 2, such as «gh pr view», which
    cannot tell a detached HEAD's branch. A stand-in for timeout logs its limit and runs the
    command. Each call is logged in the file that GH_CALLS names, gh's with the value of
    GH_PROMPT_DISABLED.
    """
    bin_folder = folder / "bin"
    bin_folder.mkdir()
    gh = bin_folder / "gh"
    if body is _NoBody.OFFLINE:
        answer = "echo 'could not reach api.github.com' >&2; exit 1"
    elif body is _NoBody.NO_PULL_REQUEST:
        answer = "exit 0"
    else:
        answer = f"echo '{body}'"
    gh.write_text(
        f'#!/bin/sh\necho "$GH_PROMPT_DISABLED $*" >>"$GH_CALLS"\n'
        f'[ "$*" = "{_search(commit)}" ] || exit 2\n{answer}\n'
    )
    gh.chmod(0o755)
    timeout = bin_folder / "timeout"
    timeout.write_text('#!/bin/sh\necho "timeout $1" >>"$GH_CALLS"\nshift\nexec "$@"\n')
    timeout.chmod(0o755)
    return {"PATH": f"{bin_folder}:/usr/bin:/bin"}


class _Run(NamedTuple):
    """What one run of the check left: the process, and what the stand-in for the tool saw."""

    result: subprocess.CompletedProcess[str]
    call: str
    environment: str
    text: str
    gh_calls: str
    commit: str


def _read(file: Path) -> str:
    return file.read_text(encoding="utf-8") if file.exists() else ""


def _run_check(
    folder: Path,
    *,
    body: str | _NoBody,
    branch: _Branch = _Branch.MERGED_WITH_MAIN,
    status: int = 0,
    jobs: int = 6,
) -> _Run:
    repository, environment, commit = _arrange(folder, branch)
    environment = environment | _stand_in_gh(folder, body=body, commit=commit)
    out = folder / "out"
    out.mkdir()
    (out / "flow-coverage-text.txt").write_text("A text that an earlier run left, naming UC-77.\n")
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    program = "\n".join(
        [
            f"OUT={out}",
            f"JOBS={jobs}",
            _function(script, "branch_base"),
            STAND_IN,
            _function(script, "check_flow_coverage"),
            "check_flow_coverage",
        ]
    )
    environment |= {
        "TOOL_CALL": str(out / "call"),
        "TOOL_ENV": str(out / "env"),
        "TOOL_TEXT": str(out / "text"),
        "TOOL_STATUS": str(status),
        "GH_CALLS": str(out / "gh-calls"),
    }
    result = subprocess.run(  # noqa: S603 -- the test runs check.sh's own function in bash.
        [BASH, "-c", program],
        capture_output=True,
        text=True,
        check=False,
        cwd=repository,
        env=environment,
    )
    return _Run(
        result,
        _read(out / "call"),
        _read(out / "env"),
        _read(out / "text"),
        _read(out / "gh-calls"),
        commit,
    )


def test_the_tool_reads_the_branchs_commit_messages_and_the_pull_requests_body(
    tmp_path: Path,
) -> None:
    run = _run_check(tmp_path, body="This change also touches UC-30.")

    assert run.result.returncode == 0
    assert run.call.split() == [
        "python",
        "-m",
        "tools.flow_coverage",
        "--jobs",
        "3",
        "--named-in",
        f"{tmp_path}/out/flow-coverage-text.txt",
    ]
    assert "UC-05" in run.text
    assert "UC-12" in run.text
    assert "This change also touches UC-30." in run.text
    assert "main moves" not in run.text
    assert "UC-77" not in run.text


def test_gh_answers_within_thirty_seconds_and_never_asks_a_question(tmp_path: Path) -> None:
    run = _run_check(tmp_path, body="The body names UC-30.")

    assert run.gh_calls.splitlines() == ["timeout 30", f"1 {_search(run.commit)}"]


@pytest.mark.parametrize("no_body", list(_NoBody), ids=lambda no_body: no_body.name.lower())
def test_a_gh_that_gives_no_body_leaves_the_commit_messages_alone_and_its_error_unseen(
    tmp_path: Path, no_body: _NoBody
) -> None:
    run = _run_check(tmp_path, body=no_body)

    assert run.result.returncode == 0
    assert run.result.stderr == ""
    assert "UC-05" in run.text
    assert "UC-12" in run.text


def test_a_branch_with_no_commit_of_its_own_asks_github_for_no_pull_request(
    tmp_path: Path,
) -> None:
    run = _run_check(tmp_path, body="The body names UC-30.", branch=_Branch.WITHOUT_COMMITS)

    assert run.result.returncode == 0
    assert run.gh_calls == ""
    assert "UC-30" not in run.text


def test_a_repository_without_main_reads_the_pull_requests_body_alone(tmp_path: Path) -> None:
    run = _run_check(tmp_path, body="The body names UC-30.", branch=_Branch.WITHOUT_MAIN)

    assert run.result.returncode == 0
    assert run.text.strip() == "The body names UC-30."


def test_the_check_fails_when_the_tool_fails(tmp_path: Path) -> None:
    run = _run_check(tmp_path, body=_NoBody.NO_PULL_REQUEST, status=3)

    assert run.result.returncode == 3


@pytest.mark.parametrize(("jobs", "workers"), [(6, "3"), (4, "2"), (1, "1")])
def test_the_tool_takes_half_the_workers_of_the_check_tests_rounded_up(
    tmp_path: Path, jobs: int, workers: str
) -> None:
    run = _run_check(tmp_path, body=_NoBody.NO_PULL_REQUEST, jobs=jobs)

    assert run.call.split()[3:5] == ["--jobs", workers]


def test_the_tool_runs_with_the_thread_limits_of_the_check_tests(tmp_path: Path) -> None:
    run = _run_check(tmp_path, body=_NoBody.NO_PULL_REQUEST)

    assert run.environment.split() == ["-p", "tests.support.one_thread", "1", "1", "1"]


def test_the_scenario_list_prints_the_checks_log_below_a_heading(tmp_path: Path) -> None:
    (tmp_path / "flow-coverage.log").write_text("UC-05: 0 passing, 0 failing, 9 pending\n")
    program = "\n".join(
        [
            f"OUT={tmp_path}",
            _function(CHECK_SCRIPT.read_text(encoding="utf-8"), "print_flow_coverage"),
            "print_flow_coverage",
        ]
    )

    printed = subprocess.run(  # noqa: S603 -- the test runs check.sh's own function in bash.
        [BASH, "-c", program], capture_output=True, text=True, check=True
    ).stdout

    assert "the scenario list fails nothing" in printed
    assert printed.splitlines()[-1] == "UC-05: 0 passing, 0 failing, 9 pending"


def test_the_check_starts_with_the_others_and_its_scenario_list_prints_above_the_summary() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")

    first_wait = script.index("\nwait\n")
    summary = script.index("\nif ! summarise_checks; then")

    assert script.index("\nstart flow-coverage check_flow_coverage\n") < first_wait
    assert script.index("\nprint_flow_coverage\n") < summary
