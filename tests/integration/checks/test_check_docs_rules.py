"""Run the check «docs-rules» of scripts/check.sh and the lookup of a pull request's body.

The check reads the pages that a branch writes and, when a pull request carries the commit,
its body (D-1112, D-1117). The body comes from the file that PACHA_PR_BODY_FILE names, or from
gh, which these tests replace with a stand-in that logs its calls and applies the --jq filter
that the script passes, with jq, to the pull requests that the test lists. Each test arranges a
throwaway repository with a main, an origin/main and a branch, as test_check_pre_commit.py
does, and runs the check's own function with the repository's libraries.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.throwaway_repository import start_branch

REPOSITORY = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
BASE_LIBRARY = REPOSITORY / "scripts" / "lib" / "base.sh"
PULL_REQUEST_LIBRARY = REPOSITORY / "scripts" / "lib" / "pull_request.sh"
BASH = shutil.which("bash") or "bash"
DECISIONS = (
    "# Decisions\n\n## Rules of the code\n\n| Decision | A |\n| --- | --- |\n| D-1063 | x |\n"
)
OLDER_FAULT = "# Old\n\nThe rule is D-1063.\n"
BARE_DECISION_BODY = "Closes #1\n\nThe change follows D-1063.\n"
LINKED_BODY = (
    "Closes #1\n\nThe change follows [D-1063](../blob/main/docs/decisions.md#rules-of-the-code).\n"
)
# The stand-in answers `gh pr view` from FAKE_GH_VIEW and `gh pr list` from FAKE_GH_LIST, each
# the name of a file that holds JSON. Like gh, it keeps the fields that --json names and then
# applies the --jq filter, so a call that leaves out a field the filter reads gets nothing.
# `pr view` fails with gh's message when its file is unset, as gh does for a branch without a
# pull request; `pr list` prints an empty list then, as gh does when none matches, and fails
# when FAKE_GH_FAIL is set.
FAKE_GH = """#!/usr/bin/env bash
echo "$*" >>"$FAKE_GH_LOG"
command="$1 $2"
fields=
filter=.
while [ $# -gt 0 ]; do
  if [ "$1" = --json ]; then fields=$2; fi
  if [ "$1" = --jq ]; then filter=$2; fi
  shift
done
keep_fields() {
  jq -c --arg fields "$fields" \\
    '($fields | split(",")) as $keep | def kept: with_entries(select(.key | IN($keep[])));
     if type == "array" then map(kept) else kept end'
}
case "$command" in
  "pr view")
    [ -n "${FAKE_GH_VIEW-}" ] || { echo "no pull requests found for branch" >&2; exit 1; }
    keep_fields <"$FAKE_GH_VIEW" | jq -r "$filter" ;;
  "pr list")
    if [ -n "${FAKE_GH_FAIL-}" ]; then echo "gh: could not reach github.com" >&2; exit 1; fi
    { cat "${FAKE_GH_LIST:-/dev/null}"; [ -n "${FAKE_GH_LIST-}" ] || echo '[]'; } \\
      | keep_fields | jq -r "$filter" ;;
  *) exit 2 ;;
esac
"""

# The stand-in for timeout logs the limit it receives and runs the command that follows, so a
# test can tell that each call to gh ran under a limit.
FAKE_TIMEOUT = """#!/usr/bin/env bash
echo "$1" >>"$FAKE_TIMEOUT_LOG"
shift
exec "$@"
"""

# The program runs scripts/check.sh only on the node, which runs Linux (D-1119); the stand-in
# filters with jq, which the node and GitHub's runners hold.
pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="check.sh runs on the node, under Linux"),
    pytest.mark.skipif(shutil.which("jq") is None, reason="the stand-in for gh filters with jq"),
]


@dataclass(frozen=True)
class Setup:
    """How one run of the check is arranged.

    Attributes:
        pages: The pages that the branch writes under docs/, by name, with their texts.
        view: The body of the pull request that `gh pr view` finds, or None when it finds none.
        listed: The body of the open pull request whose head is HEAD, which `gh pr list`
            lists, or None when none has it.
        elsewhere: The body of another open pull request that holds HEAD, as a branch started
            from this one does, which `gh pr list` lists before the one whose head is HEAD.
        failing: Whether `gh pr list` fails, as it does without a network.
        body_file: The value of PACHA_PR_BODY_FILE, or None to leave it unset.
        origin: Whether origin/main exists, which the base of the run needs.
    """

    pages: Mapping[str, str]
    view: str | None = None
    listed: str | None = None
    elsewhere: str | None = None
    failing: bool = False
    body_file: str | None = None
    origin: bool = True


@dataclass(frozen=True)
class Outcome:
    """What one run of the check left behind."""

    status: int
    output: str
    gh_calls: list[str]
    limits: list[str]
    body_read: bool
    head: str


def _function(name: str) -> str:
    """Give a function of scripts/check.sh as the script defines it."""
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    start = script.index(f"\n{name}() {{\n") + len("\n")
    return script[start : script.index("\n}\n", start) + len("\n}\n")]


def _gh_answers(folder: Path, setup: Setup, head: str) -> dict[str, str]:
    """Write the JSON that the stand-in for gh answers with, and name it for the stand-in.

    Args:
        folder: The test's own folder.
        setup: The pull requests that the stand-in knows.
        head: The commit that the branch stands on.

    Returns:
        The variables of the stand-in's environment: one file for each answer it gives.
    """
    pulls = [
        {"body": body, "headRefOid": oid}
        for body, oid in ((setup.elsewhere, "0" * len(head)), (setup.listed, head))
        if body is not None
    ]
    answers = {
        "FAKE_GH_VIEW": {"body": setup.view} if setup.view is not None else None,
        "FAKE_GH_LIST": pulls or None,
    }
    environment = {"FAKE_GH_FAIL": "1"} if setup.failing else {}
    for variable, answer in answers.items():
        if answer is not None:
            (folder / variable).write_text(json.dumps(answer), encoding="utf-8")
            environment[variable] = str(folder / variable)
    return environment


def _install_stand_ins(folder: Path) -> Path:
    """Put the stand-ins for gh and timeout in a folder of their own.

    Args:
        folder: The test's own folder.

    Returns:
        The folder that holds the stand-ins, to put first on the PATH of the run.
    """
    tools = folder / "bin"
    tools.mkdir()
    for name, script in (("gh", FAKE_GH), ("timeout", FAKE_TIMEOUT)):
        stand_in = tools / name
        stand_in.write_text(script, encoding="utf-8")
        stand_in.chmod(0o755)
    return tools


def _run(folder: Path, setup: Setup) -> Outcome:
    """Run the check «docs-rules» on a throwaway branch with a stand-in for gh.

    Args:
        folder: The test's own folder.
        setup: The branch, the stand-in's answers and the environment of the run.

    Returns:
        The check's status and output, the calls that it made to gh, and whether it copied a
        body into its output folder.
    """
    repository = start_branch(
        folder,
        {"docs/decisions.md": DECISIONS, "docs/old.md": OLDER_FAULT},
        origin=setup.origin,
    )
    for name, page in setup.pages.items():
        repository.write(f"docs/{name}", page)
    repository.commit_all()
    tools = _install_stand_ins(folder)
    out = folder / "out"
    out.mkdir()
    # A test inherits the variables of the process that runs it, and a coder's whole run of
    # scripts/check.sh sets PACHA_PR_BODY_FILE. The run therefore drops the inherited value, and
    # only a case that names a body file sets the variable again (D-1119).
    environment = {
        name: value
        for name, value in repository.environment.items()
        if name != "PACHA_PR_BODY_FILE"
    } | {
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "PYTHON": sys.executable,
        "PYTHONPATH": str(REPOSITORY),
        "FAKE_GH_LOG": str(folder / "gh.log"),
        "FAKE_TIMEOUT_LOG": str(folder / "timeout.log"),
    }
    head = repository.git("rev-parse", "HEAD")
    environment |= _gh_answers(folder, setup, head)
    if setup.body_file is not None:
        environment["PACHA_PR_BODY_FILE"] = setup.body_file
    # check.sh's `run` starts a tool from the project's environment; here python is the one
    # that runs these tests, with the repository's tools on its path.
    program = "\n".join(
        [
            f". {shlex.quote(str(BASE_LIBRARY))}",
            f". {shlex.quote(str(PULL_REQUEST_LIBRARY))}",
            f"OUT={shlex.quote(str(out))}",
            'run() { if [ "$1" = python ]; then shift; "$PYTHON" "$@"; else "$@"; fi; }',
            _function("check_docs_rules"),
            "check_docs_rules",
        ]
    )
    result = subprocess.run(  # noqa: S603 -- the test runs bash on check.sh's own function.
        [BASH, "-uo", "pipefail", "-c", program],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        cwd=repository.folder,
        env=environment,
    )
    log = folder / "gh.log"
    limits = folder / "timeout.log"
    copied = out / "pull-request-body.md"
    return Outcome(
        result.returncode,
        result.stdout + result.stderr,
        log.read_text(encoding="utf-8").splitlines() if log.exists() else [],
        limits.read_text(encoding="utf-8").splitlines() if limits.exists() else [],
        copied.exists() and copied.stat().st_size > 0,
        head,
    )


def test_the_script_starts_the_check_before_its_first_wait() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")

    assert script.index("\nstart docs-rules check_docs_rules\n") < script.index("\nwait\n")


def test_a_branch_with_clean_pages_and_no_pull_request_passes_and_reads_only_the_pages(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({"clean.md": "# Clean\n\nOne sentence.\n"}))

    assert outcome.status == 0
    assert "no pull request carries this commit, so only docs/ is read" in outcome.output
    assert not outcome.body_read


def test_a_case_without_a_body_file_ignores_the_variable_of_the_run_around_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PACHA_PR_BODY_FILE", str(tmp_path / "missing.md"))

    outcome = _run(tmp_path, Setup({}))

    assert outcome.status == 0
    assert "no pull request carries this commit, so only docs/ is read" in outcome.output


def test_the_lookup_asks_for_the_branchs_pull_request_and_then_for_the_one_headed_by_the_commit(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({"clean.md": "# Clean\n\nOne sentence.\n"}))

    assert [call.split(" --json")[0] for call in outcome.gh_calls] == [
        "pr view",
        f"pr list --state open --search {outcome.head}",
    ]


def test_a_branch_whose_own_lines_break_a_rule_fails_with_the_page_and_the_line(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({"new.md": "# New\n\nThe rule is D-1063.\n"}))

    assert outcome.status == 1
    assert "docs/new.md:3: decision-link:" in outcome.output


def test_a_fault_that_main_already_holds_fails_no_branch(tmp_path: Path) -> None:
    outcome = _run(tmp_path, Setup({"clean.md": "# Clean\n\nOne sentence.\n"}))

    assert outcome.status == 0
    assert "old.md" not in outcome.output


@pytest.mark.parametrize(
    ("body", "fault"),
    [
        (BARE_DECISION_BODY, "pull-request-body.md:3: decision-link:"),
        ("Closes #1\n\n✅ Done\n", "pull-request-body.md:3: emoji:"),
        ("Closes #1\n\nCo-Authored-By: A Person <a@example.invalid>\n", "attribution-footer:"),
    ],
    ids=["a decision without its link", "an emoji", "an attribution footer"],
)
def test_the_body_that_the_environment_names_is_read_and_fails_on_its_faults(
    tmp_path: Path, body: str, fault: str
) -> None:
    named = tmp_path / "body.md"
    named.write_text(body, encoding="utf-8")

    outcome = _run(tmp_path, Setup({}, body_file=str(named)))

    assert outcome.status == 1
    assert fault in outcome.output
    assert not outcome.gh_calls


def test_a_body_with_linked_decisions_passes(tmp_path: Path) -> None:
    named = tmp_path / "body.md"
    named.write_text(LINKED_BODY, encoding="utf-8")

    outcome = _run(tmp_path, Setup({}, body_file=str(named)))

    assert (outcome.status, outcome.body_read) == (0, True)


def test_a_name_that_names_no_file_fails_the_check_and_is_no_missing_pull_request(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({}, body_file=str(tmp_path / "missing.md")))

    assert outcome.status == 1
    assert "PACHA_PR_BODY_FILE names no file" in outcome.output
    assert "only docs/ is read" not in outcome.output


def test_the_body_of_the_branchs_pull_request_is_read_and_ends_the_lookup(tmp_path: Path) -> None:
    outcome = _run(tmp_path, Setup({}, view=BARE_DECISION_BODY, listed=LINKED_BODY))

    assert outcome.status == 1
    assert "pull-request-body.md:3: decision-link:" in outcome.output
    assert [call.split(" ")[:2] for call in outcome.gh_calls] == [["pr", "view"]]


def test_the_body_of_the_pull_request_headed_by_the_commit_is_read_when_the_branch_has_none(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({}, listed="Closes #1\n\n🤖 Done\n"))

    assert outcome.status == 1
    assert "pull-request-body.md:3: emoji:" in outcome.output
    assert "no pull requests found for branch" not in outcome.output
    assert outcome.limits == ["30", "30"]


def test_the_pull_request_headed_by_the_commit_wins_over_another_that_holds_it(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({}, elsewhere=LINKED_BODY, listed=BARE_DECISION_BODY))

    assert outcome.status == 1
    assert "pull-request-body.md:3: decision-link:" in outcome.output


def test_a_pull_request_that_holds_the_commit_without_its_head_is_not_the_one_that_is_read(
    tmp_path: Path,
) -> None:
    outcome = _run(tmp_path, Setup({}, elsewhere=BARE_DECISION_BODY))

    assert outcome.status == 0
    assert "no pull request carries this commit, so only docs/ is read" in outcome.output
    assert not outcome.body_read


def test_a_failure_of_gh_fails_the_check_and_is_no_missing_pull_request(tmp_path: Path) -> None:
    outcome = _run(tmp_path, Setup({}, failing=True))

    assert outcome.status == 1
    assert "gh: could not reach github.com" in outcome.output
    assert "gh could not list the open pull requests, so the body goes unchecked" in outcome.output
    assert "only docs/ is read" not in outcome.output


def test_a_run_without_origin_main_has_no_base_and_fails_with_the_reason(tmp_path: Path) -> None:
    outcome = _run(tmp_path, Setup({}, origin=False))

    assert outcome.status == 1
    assert "the repository holds no origin/main" in outcome.output
