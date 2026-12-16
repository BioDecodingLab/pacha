"""List the scenarios of some use cases as passing, failing or pending.

A coder and both reviewers need to see at once which scenarios of a change's use cases pass
and which still wait for an operation, so that a missing flow shows before review (D-1047,
D-1119). The tool reads each use case's page in docs/use-cases/ for its flows and for the
feature files it links, runs the step module of each file, and prints one line per scenario:

    passing  UC-05  main  The annotator hands back her assignment (<file>:21)
    pending  UC-05  V3    The annotator withdraws (<file>:40) - pending: UC-05 flow V3 waits for ...
    pending  UC-05  E7    no scenario tags this flow

A scenario is pending when pytest skips it, which the step runtime does while an operation of
the scenario keeps its skeleton body, and when no test ran it. It fails when a test of it fails
in its setup, its call or its teardown. A Scenario Outline runs once per row; its worst row
decides. A test that no scenario made, such as a plain function in a step module, shows apart
when it fails. The scenario list informs and fails nothing: the exit status is 1 only when
pytest stops before it can report, as with an import error in a step module.

    python -m tools.flow_coverage UC-05 UC-12
    python -m tools.flow_coverage --named-in commit-message.txt --named-in pull-request-body.md
"""

import argparse
import os
import re
import subprocess  # nosec B404 # the tool runs pytest, the repository's own test runner.
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final, Literal

from gherkin.errors import ParserError
from pydantic import BaseModel, ConfigDict

from tools.scenario_flows import (
    FEATURES,
    USE_CASES,
    FlowCode,
    Scenario,
    UseCaseCode,
    flow_of,
    read_flows,
    read_scenarios,
    use_cases_of,
)

# One step module runs each feature file, in the same folder of this tree (D-1047, docs/testing.md).
STEPS: Final = Path("tests/acceptance/steps")
# The plugin of tools/flow_coverage_plugin.py, which pytest imports through «-p».
PLUGIN: Final = "tools.flow_coverage_plugin"
NO_TEST: Final = "no test ran this scenario"
NO_SCENARIO: Final = "no scenario tags this flow"

_USE_CASE: Final = re.compile(r"\bUC-\d{2}\b")
# A link's target holds no space or bracket, so it stays whole when the line around it wraps.
_FEATURE_LINK: Final = re.compile(r"\]\(([^)\s]+\.feature)\)")
# pytest exits with 0 when every test passed, 1 when one failed and 5 when it collected none; each
# still leaves the file of results, so the scenario list shows a failing scenario and a module
# that holds no scenario yet, as it must for a change in progress (D-1119). Any other status means
# that pytest stopped before it could report.
_PYTEST_REPORTED: Final = frozenset({0, 1, 5})


class Outcome(Enum):
    """What a scenario's tests did, the worst of them first."""

    FAILING = "failing"
    PENDING = "pending"
    PASSING = "passing"


_OUTCOME_OF: Final[Mapping[str, Outcome]] = {
    "failed": Outcome.FAILING,
    "skipped": Outcome.PENDING,
    "passed": Outcome.PASSING,
}


@dataclass(frozen=True, slots=True)
class FeatureLine:
    """The line of a scenario in its feature file.

    Attributes:
        path: The feature file, resolved so that pytest-bdd's path and the tool's path match.
        line: The line of the scenario's keyword.
    """

    path: Path
    line: int


@dataclass(frozen=True, slots=True)
class Result:
    """The outcome of one phase of one test, as the plugin recorded it.

    Attributes:
        nodeid: The test's pytest id.
        scenario: The scenario that the test ran, or None when no scenario made the test.
        outcome: What the test did.
        reason: The first line of why the test failed or was skipped; empty for a passed test.
    """

    nodeid: str
    scenario: FeatureLine | None
    outcome: Outcome
    reason: str


@dataclass(frozen=True, slots=True)
class Entry:
    """One line of the scenario list: a scenario, or a flow that no scenario tags.

    Attributes:
        use_case: The use case that the line belongs to.
        flows: The flows that the scenario's tags name; one for a flow without a scenario.
        outcome: Whether it passes, fails or waits.
        name: The scenario's name, or the sentence that says no scenario tags the flow.
        place: The scenario's file and line in the form that editors open, or None.
        reason: Why it fails or waits; empty when it passes.
    """

    use_case: UseCaseCode
    flows: tuple[FlowCode, ...]
    outcome: Outcome
    name: str
    place: str | None
    reason: str


class _Line(BaseModel):
    # The plugin's file crosses into the tool here, so Pydantic checks it strictly (D-1047).
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    nodeid: str
    feature: str | None
    line: int | None
    outcome: Literal["passed", "failed", "skipped"]
    reason: str


def use_cases_named(text: str) -> list[UseCaseCode]:
    """Find the use cases that a text names, such as a commit message.

    Args:
        text: Any text.

    Returns:
        Each code such as «UC-05» once, in alphabetical order. A longer number, such as
        «UC-123», names none.
    """
    return sorted({UseCaseCode(code) for code in _USE_CASE.findall(text)})


def features_linked(page: Path, text: str) -> list[Path]:
    """Read the feature files that a use-case page links.

    Args:
        page: The page's path; a link is relative to the folder that holds it.
        text: The page's Markdown.

    Returns:
        Each linked feature file once, in alphabetical order, with the link's «..» resolved.
    """
    targets = {Path(os.path.normpath(page.parent / link)) for link in _FEATURE_LINK.findall(text)}
    return sorted(targets)


def feature_files(page: Path, text: str, use_case: UseCaseCode, features: Path) -> list[Path]:
    """Give the feature files of a use case.

    Some pages of docs/use-cases/ link no feature file, so a page without a link to a file that
    exists falls back to the file's own naming rule: «uc_05_<title>.feature» for UC-05, anywhere
    under the features folder.

    Args:
        page: The use case's page.
        text: The page's Markdown.
        use_case: The use case's code.
        features: The folder of the feature files.

    Returns:
        The files, in alphabetical order; empty when the use case has none.
    """
    linked = [path for path in features_linked(page, text) if path.is_file()]
    if linked:
        return linked
    number = use_case.removeprefix("UC-")
    return sorted(features.rglob(f"uc_{number}_*.feature"))


def step_module(feature: Path, features: Path, steps: Path) -> Path:
    """Name the step module that runs a feature file.

    tests/acceptance/steps/ keeps one module for each feature file, in the folder of the same
    name and with «test_» before the file's name.

    Args:
        feature: A feature file under the features folder.
        features: The folder of the feature files.
        steps: The folder of the step modules.

    Returns:
        The module's path, which may not exist.
    """
    return steps / feature.parent.relative_to(features) / f"test_{feature.stem}.py"


def parse_results(text: str) -> list[Result]:
    """Read the file that the plugin wrote.

    Args:
        text: The file's contents, one JSON object per line.

    Returns:
        One result per line, in the order the tests ended.

    Raises:
        pydantic.ValidationError: A line does not hold the plugin's fields.
    """
    lines = (_Line.model_validate_json(line) for line in text.splitlines())
    return [
        Result(
            line.nodeid,
            None
            if line.feature is None or line.line is None
            else FeatureLine(Path(line.feature).resolve(), line.line),
            _OUTCOME_OF[line.outcome],
            line.reason,
        )
        for line in lines
    ]


def worst_by_scenario(results: Iterable[Result]) -> dict[FeatureLine, Result]:
    """Keep the worst result of each scenario.

    A Scenario Outline gives one test for each row, and a test gives one result for its call and
    one for each phase that did not pass, so a scenario may have several. A failing result
    outweighs a pending one, and a pending one a passing one; the first of equal results stays.

    Args:
        results: Every result of the run.

    Returns:
        The worst result for each scenario; results with no scenario drop out.
    """
    rank = list(Outcome)
    worst: dict[FeatureLine, Result] = {}
    for result in results:
        if result.scenario is None:
            continue
        kept = worst.get(result.scenario)
        if kept is None or rank.index(result.outcome) < rank.index(kept.outcome):
            worst[result.scenario] = result
    return worst


def entries_of(
    use_case: UseCaseCode,
    flows: frozenset[FlowCode],
    scenarios: Sequence[Scenario],
    results: Mapping[FeatureLine, Result],
) -> list[Entry]:
    """List the scenarios of a use case, then each flow of its page that no scenario tags.

    Args:
        use_case: The use case's code.
        flows: The flows that its page lists.
        scenarios: The scenarios of its feature files that carry its tag, in file order.
        results: The worst result of each scenario that a test ran.

    Returns:
        One entry for each scenario, then one for each missing flow in alphabetical order.
    """
    entries: list[Entry] = []
    tagged: set[FlowCode] = set()
    for scenario in scenarios:
        named = sorted({flow for tag in scenario.tags if (flow := flow_of(tag)) is not None})
        tagged.update(named)
        result = results.get(FeatureLine(scenario.path.resolve(), scenario.line))
        outcome, reason = (
            (Outcome.PENDING, NO_TEST) if result is None else (result.outcome, result.reason)
        )
        entries.append(
            Entry(use_case, tuple(named), outcome, scenario.name, scenario.place, reason)
        )
    entries.extend(
        Entry(use_case, (flow,), Outcome.PENDING, NO_SCENARIO, None, "")
        for flow in sorted(flows - tagged)
    )
    return entries


def render(entry: Entry) -> str:
    """Write one entry as one line of the scenario list.

    Args:
        entry: The entry.

    Returns:
        The state, the use case, the flows, the name, the place and the reason.
    """
    line = f"{entry.outcome.value:<7}  {entry.use_case}  {', '.join(entry.flows) or '-':<11}"
    line = f"{line}  {entry.name}"
    if entry.place is not None:
        line = f"{line} ({entry.place})"
    return f"{line} - {entry.reason}" if entry.reason else line


def heading(use_case: UseCaseCode, entries: Sequence[Entry]) -> str:
    """Count the entries of a use case by outcome.

    Args:
        use_case: The use case's code.
        entries: Its entries.

    Returns:
        A line such as «UC-05: 3 passing, 0 failing, 6 pending».
    """
    counts = ", ".join(
        f"{sum(entry.outcome is outcome for entry in entries)} {outcome.value}"
        for outcome in (Outcome.PASSING, Outcome.FAILING, Outcome.PENDING)
    )
    return f"{use_case}: {counts}"


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the scenario list is the tool's output, which a coder reads.


def run_scenarios(
    modules: Sequence[Path], results: Path, jobs: int
) -> subprocess.CompletedProcess[str]:
    """Run the step modules with pytest and record each scenario's outcome.

    Args:
        modules: The step modules that exist.
        results: The file that the plugin writes.
        jobs: The number of pytest-xdist workers; 0 runs the tests in pytest's own process.

    Returns:
        The finished process, with its output captured.
    """
    # «no:cacheprovider» keeps the run from writing a .pytest_cache folder into the project, so
    # the scenario list leaves the tree as it found it. «worksteal» gives an idle worker the work
    # of a busy one, as the check tests do, so one slow scenario does not hold the others. «-q»
    # keeps the output short for the tail that the tool prints when pytest stops (D-1119).
    command = [
        sys.executable,
        "-m",
        "pytest",
        *map(str, modules),
        "-p",
        PLUGIN,
        f"--flow-results={results}",
        "-p",
        "no:cacheprovider",
        "-n",
        str(jobs),
        "--dist",
        "worksteal",
        "-q",
    ]
    return subprocess.run(  # noqa: S603 -- pytest of this interpreter, with no shell.
        command,  # nosec B603 # the paths come from the repository's own folders.
        capture_output=True,
        text=True,
        check=False,
    )


def _use_case_code(text: str) -> UseCaseCode:
    if _USE_CASE.fullmatch(text) is None:
        message = f"{text!r} is no use case code such as UC-05"
        raise argparse.ArgumentTypeError(message)
    return UseCaseCode(text)


@dataclass(frozen=True, slots=True)
class _Options:
    """What the command line asked for, typed once so that mypy checks every later use.

    Attributes:
        use_cases: The use cases that the arguments name.
        named_in: The files whose text names more use cases.
        jobs: The number of pytest-xdist workers; 0 runs the tests in pytest's own process.
        pages: The folder of the use-case pages.
        features: The folder of the feature files.
        steps: The folder of the step modules.
    """

    use_cases: tuple[UseCaseCode, ...]
    named_in: tuple[Path, ...]
    jobs: int
    pages: Path
    features: Path
    steps: Path


def _parse(argv: Sequence[str] | None) -> _Options:
    parser = argparse.ArgumentParser(prog="python -m tools.flow_coverage", description=__doc__)
    parser.add_argument(
        "use_cases", nargs="*", type=_use_case_code, help="the use cases to list, as UC-05"
    )
    parser.add_argument(
        "--named-in",
        action="append",
        default=[],
        type=Path,
        metavar="FILE",
        help="also list each use case that the text of FILE names; repeat for more files",
    )
    parser.add_argument("--jobs", type=int, default=4, help="pytest-xdist workers; 0 for none")
    parser.add_argument("--use-cases", dest="pages", type=Path, default=USE_CASES)
    parser.add_argument("--features", type=Path, default=FEATURES)
    parser.add_argument("--steps", type=Path, default=STEPS)
    arguments = parser.parse_args(argv)
    # argparse types each attribute as Any; the fields of _Options give them their types here.
    return _Options(
        tuple(arguments.use_cases),
        tuple(arguments.named_in),
        arguments.jobs,
        arguments.pages,
        arguments.features,
        arguments.steps,
    )


@dataclass(frozen=True, slots=True)
class _Listing:
    """What the tool read of one use case before any test ran."""

    use_case: UseCaseCode
    flows: frozenset[FlowCode]
    scenarios: tuple[Scenario, ...]


@dataclass(frozen=True, slots=True)
class _Reading:
    """What the tool read of every named use case before any test ran.

    Attributes:
        listings: One for each use case whose page exists.
        problems: One sentence for each page that is missing and each feature file that is no
            valid Gherkin.
    """

    listings: tuple[_Listing, ...]
    problems: tuple[str, ...]


def _read_listings(named: Iterable[UseCaseCode], options: _Options) -> _Reading:
    listings: list[_Listing] = []
    problems: list[str] = []
    for use_case in sorted(named):
        page = options.pages / f"{use_case}.md"
        if not page.is_file():
            problems.append(f"{use_case}: no page {page.as_posix()}")
            continue
        text = page.read_text(encoding="utf-8")
        scenarios: list[Scenario] = []
        for path in feature_files(page, text, use_case, options.features):
            try:
                read = read_scenarios(path, path.read_text(encoding="utf-8"))
            except ParserError as error:
                problems.append(f"{path}: not valid Gherkin: {error}")
            else:
                scenarios.extend(
                    scenario for scenario in read if use_case in use_cases_of(scenario.tags)
                )
        listings.append(_Listing(use_case, read_flows(text), tuple(scenarios)))
    return _Reading(tuple(listings), tuple(problems))


def _modules_of(listings: Iterable[_Listing], options: _Options) -> list[Path]:
    paths = {scenario.path for listing in listings for scenario in listing.scenarios}
    modules = (step_module(path, options.features, options.steps) for path in sorted(paths))
    return [module for module in modules if module.is_file()]


def _results_of(modules: Sequence[Path], jobs: int) -> list[Result] | None:
    """Run the modules, or give none when pytest stopped before it reported."""
    if not modules:
        return []
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "flow-results.jsonl"
        process = run_scenarios(modules, file, jobs)
        if process.returncode not in _PYTEST_REPORTED:
            _print(f"pytest stopped with status {process.returncode} before it reported:")
            for line in (process.stdout + process.stderr).splitlines()[-20:]:
                _print(f"  {line}")
            return None
        return parse_results(file.read_text(encoding="utf-8"))


def _named(options: _Options) -> set[UseCaseCode]:
    """Collect the use cases that the command line and the named files give."""
    named = set(options.use_cases)
    for file in options.named_in:
        # A stray byte in a commit message or a pull request's body must not stop the scenario list.
        named.update(use_cases_named(file.read_text(encoding="utf-8", errors="replace")))
    return named


def _print_list(listings: Sequence[_Listing], results: Sequence[Result]) -> None:
    worst = worst_by_scenario(results)
    for listing in listings:
        entries = entries_of(listing.use_case, listing.flows, listing.scenarios, worst)
        _print(heading(listing.use_case, entries))
        for entry in entries:
            _print(f"  {render(entry)}")
    # A test that no scenario made, such as a plain function in a step module, has no line of its
    # own, so the scenario list shows its failure apart; hiding it would hide a failing test.
    for result in results:
        if result.scenario is None and result.outcome is Outcome.FAILING:
            _print(f"failing  outside any scenario: {result.nodeid} - {result.reason}")


def main(argv: Sequence[str] | None = None) -> int:
    """List the scenarios of the named use cases.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when the scenario list was made, even if scenarios fail or wait, and 1 when pytest
        stopped before it could report.
    """
    options = _parse(argv)
    named = _named(options)
    if not named:
        _print("flow coverage: no use case is named")
        return 0
    reading = _read_listings(named, options)
    results = _results_of(_modules_of(reading.listings, options), options.jobs)
    if results is None:
        return 1
    for problem in reading.problems:
        _print(problem)
    _print_list(reading.listings, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
