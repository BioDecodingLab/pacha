"""Tests that the release job of installers.yml keeps the private half of the release key safe.

The job «sign» is the only place that reads GitHub's secret RELEASE_SIGNING_KEY (C26 of D-1066,
C50 of D-1075). These tests read the workflow as text, as the neighbouring test of the workflows'
starts does, since pyproject.toml declares no YAML reader. They hold the rules that keep the key
out of other jobs, out of logs and out of a candidate's run: one step reads the secret, the job
runs only at a release tag, it installs no more than its group of packages and it caches nothing.
Two more tests keep an excepted flaw out of every signed version (D-1114).
"""

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "installers.yml"
SECRET = "RELEASE_SIGNING_KEY"  # noqa: S105 -- the name of a GitHub secret, never its value.
# A line that opens a job or a step: a job at two spaces under `jobs:`, a step as a list item.
_JOB = re.compile(r"^  (?P<name>[A-Za-z_][\w-]*):\s*$")
_STEP = re.compile(r"^      - ")
_COMMIT = re.compile(r"@[0-9a-f]{40}\b")
# Keys that let a step fail without stopping the job, or run after another step failed.
_OUTLIVES_A_FAILURE = re.compile(r"^\s+(?:- )?(?:if|continue-on-error):", re.MULTILINE)
# Commands that print the environment, or every command that runs, into the job's log.
_PRINTS = re.compile(r"\b(printenv|set -x|set -o xtrace)\b|\becho\b|\benv\s*(\||$)")


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _job(name: str) -> list[str]:
    """Give the lines of one job, from its key to the line before the next job's key."""
    lines = _text().splitlines()
    start = lines.index(f"  {name}:")
    end = next((i for i in range(start + 1, len(lines)) if _JOB.match(lines[i])), len(lines))
    return lines[start:end]


def _steps(job: list[str]) -> list[list[str]]:
    """Split a job's lines into its steps, leaving out the comments that sit between them.

    A comment above a step would otherwise count as a line of the step before it.
    """
    code = [line for line in job if not line.lstrip().startswith("#")]
    starts = [i for i, line in enumerate(code) if _STEP.match(line)]
    return [code[a:b] for a, b in zip(starts, [*starts[1:], len(code)], strict=True)]


def test_only_one_line_of_the_workflow_reads_the_secret() -> None:
    reading = [line for line in _text().splitlines() if f"secrets.{SECRET}" in line]

    assert _text().count("secrets.") == 1
    assert len(reading) == 1


def test_the_one_step_that_reads_the_secret_is_the_signing_step_of_the_sign_job() -> None:
    holders = [step for step in _steps(_job("sign")) if any(SECRET in line for line in step)]

    assert len(holders) == 1
    text = "\n".join(holders[0])
    assert "name: Write and sign one version record for each installer" in text
    assert "python -m tools.release_sign" in text


def test_the_secret_reaches_the_tool_only_through_an_environment_variable_of_that_step() -> None:
    step = next(s for s in _steps(_job("sign")) if any(SECRET in line for line in s))
    text = "\n".join(step)

    environment, command = text.split("        run:", maxsplit=1)
    assert f"          PACHA_RELEASE_SIGNING_KEY: ${{{{ secrets.{SECRET} }}}}" in environment
    # An argument would show in the process list and in the job's log.
    assert "secrets." not in command


def test_the_sign_job_runs_only_at_a_release_tag_never_at_a_candidate() -> None:
    job = _job("sign")

    assert "    if: github.ref_type == 'tag' && !contains(github.ref_name, '-')" in job


def test_the_sign_job_waits_for_the_three_installers() -> None:
    assert "    needs: installer" in _job("sign")


def test_the_sign_job_may_read_the_repository_and_nothing_more() -> None:
    job = _job("sign")

    index = job.index("    permissions:")
    assert job[index + 1] == "      contents: read"
    assert not job[index + 2].startswith("      ")


def test_the_sign_job_keeps_no_cache_and_no_credentials() -> None:
    text = "\n".join(_job("sign"))

    assert "enable-cache: false" in text
    assert "enable-cache: true" not in text
    assert "persist-credentials: false" in text
    assert "actions/cache" not in text


def test_the_sign_job_installs_only_its_group_of_packages() -> None:
    text = "\n".join(_job("sign"))

    assert "uv sync --frozen --only-group release" in text
    assert "uv sync --frozen\n" not in text


def test_the_sign_job_refuses_an_excepted_flaw_before_it_reads_the_secret() -> None:
    steps = ["\n".join(step) for step in _steps(_job("sign"))]
    refusing = [i for i, step in enumerate(steps) if "-m tools.pip_audit_exceptions" in step]
    signing = next(i for i, step in enumerate(steps) if SECRET in step)

    assert len(refusing) == 1
    # The option ends its line, so no «|| true» after it hides a refusal from the job.
    assert re.search(r"--release audit-exceptions\.json$", steps[refusing[0]], re.MULTILINE)
    assert refusing[0] < signing
    assert not [step for step in steps if _OUTLIVES_A_FAILURE.search(step)]


def _imported_names(module: Path) -> set[str]:
    """Give each name that a module imports, with its dots, such as «tools.npm_lock.LockFile»."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_the_refusal_imports_only_the_packages_that_the_sign_job_installs() -> None:
    """Any other package is missing in the job, which would then stop at every release tag."""
    groups = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    installed = {re.split(r"\W", package)[0] for package in groups["dependency-groups"]["release"]}
    waiting, read, others = ["pip_audit_exceptions"], set[str](), set[str]()

    while waiting:
        module = waiting.pop()
        read.add(module)
        for name in _imported_names(ROOT / "tools" / f"{module}.py"):
            package, _, rest = name.partition(".")
            if package != "tools":
                others.add(package)
            elif (imported := rest.split(".")[0]) not in read:
                waiting.append(imported)

    # The filter reaches npm_registry only through npm_audit_exceptions, so the walk went on past
    # the filter's own imports.
    assert "npm_registry" in read
    assert others - sys.stdlib_module_names <= installed


def test_the_sign_job_prints_neither_the_environment_nor_its_commands() -> None:
    commands = [line for line in _job("sign") if not line.strip().startswith("#")]

    assert not [line for line in commands if _PRINTS.search(line)]


def test_every_action_of_the_sign_job_is_pinned_to_a_commit() -> None:
    uses = [line for line in _job("sign") if "uses:" in line]

    assert len(uses) >= 4
    for line in uses:
        assert _COMMIT.search(line), f"{line.strip()} names no commit"


@pytest.mark.parametrize("trigger", ["pull_request", "pull_request_target", "workflow_run"])
def test_no_event_that_gives_a_fork_the_secret_starts_the_workflow(trigger: str) -> None:
    on_block = _text().split("\njobs:", maxsplit=1)[0]

    assert trigger not in on_block
