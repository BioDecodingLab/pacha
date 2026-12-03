"""Check that each flow of a use case has its Gherkin scenario, by the scenarios' tags.

The scenarios of the use cases become the acceptance tests, one scenario per flow at least
(D-1047, D-412). Each scenario carries its use case and its flow as tags, such as «@UC-14
@flow-V1», as rule 4 of docs/testing.md asks. The flows come from the use-case pages of
docs/use-cases/: the main flow, and each row or item of the sections «Variants» and
«Exceptions» (C29 of D-1070).

A CRUDL use case splits its main flow into basic paths, and each path is a flow of its own,
tagged «@flow-main-create», «@flow-main-retrieve», «@flow-main-update» or
«@flow-main-delete». A page lists its paths as the items of «Basic paths», such as «1.
Create:», or as the subheadings of «Main flow», such as «### Create». The listing that leads
to the paths may take «@flow-main-list», as ssd/op_map.json names it main.list; a page never
requires it, because only some pages describe the listing as a step.

The check fails when a scenario lacks either tag, names a flow that its use case's page does
not list, or names a use case without a page. It also fails when a use case has scenarios
but one of its flows has none. The QA agent writes the scenarios one group of use cases at a
time, so a use case without any scenario passes, unless «--all» asks for every use case, as
the release gate does (D-412).

    python -m tools.scenario_flows [--all] [--features DIR] [--use-cases DIR]
"""

import argparse
import re
import sys
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NewType

from gherkin.errors import ParserError
from gherkin.parser import Parser
from pydantic import BaseModel, ConfigDict

UseCaseCode = NewType("UseCaseCode", str)
FlowCode = NewType("FlowCode", str)

MAIN: Final = FlowCode("main")
# The listing that leads to the basic paths of a CRUDL use case (docs/testing.md).
MAIN_LIST: Final = FlowCode("main-list")
FEATURES: Final = Path("tests/acceptance/features")
USE_CASES: Final = Path("docs/use-cases")

_USE_CASE_TAG: Final = re.compile(r"@(UC-\d{2})")
# The flow tags of rule 4 of docs/testing.md: the main flow, one of its basic paths or its
# listing, a variant or an exception.
_FLOW_TAG: Final = re.compile(r"@flow-(main(?:-(?:create|retrieve|update|delete|list))?|[VE]\d+)")
_PAGE: Final = re.compile(r"UC-\d{2}\.md")
_SECTION: Final = re.compile(r"##\s+(.+?)\s*")
_MAIN_SECTIONS: Final = frozenset({"Main flow", "Basic paths"})
_BRANCH_SECTIONS: Final = frozenset({"Variants", "Exceptions"})
# A flow sits in a table row, «| V1 | ...», or in a list item, «- **V1:** ...».
_BRANCH_ROW: Final = re.compile(r"\|\s*([VE]\d+)\s*\||-\s+\*\*([VE]\d+):\*\*")
# A basic path sits in a numbered item, «1. Create: ...», or under a subheading, «### Create».
_PATH: Final = re.compile(
    r"(?:\d+\.\s+(Create|Retrieve|Update|Delete):|###\s+(Create|Retrieve|Update|Delete)\s*$)"
)


class _Frozen(BaseModel):
    # The parser's output crosses into PACHA's code here, so Pydantic checks it strictly
    # (D-1047); the parser's other keys, such as steps and ids, matter to no rule here.
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _Location(_Frozen):
    line: int


class _Tag(_Frozen):
    name: str


class _Examples(_Frozen):
    tags: list[_Tag]


class _Scenario(_Frozen):
    location: _Location
    name: str
    tags: list[_Tag]
    examples: list[_Examples]


class _RuleChild(_Frozen):
    scenario: _Scenario | None = None


class _Rule(_Frozen):
    tags: list[_Tag]
    children: list[_RuleChild]


class _FeatureChild(_Frozen):
    scenario: _Scenario | None = None
    rule: _Rule | None = None


class _Feature(_Frozen):
    tags: list[_Tag]
    children: list[_FeatureChild]


class _Document(_Frozen):
    feature: _Feature | None = None


@dataclass(frozen=True, slots=True)
class Scenario:
    """One scenario with every tag it inherits from its feature, rule and examples.

    Attributes:
        path: The feature file.
        line: The line of the scenario's keyword.
        name: The scenario's name.
        tags: The tags of the scenario, its rule, its feature and its examples.
    """

    path: Path
    line: int
    name: str
    tags: frozenset[str]

    @property
    def place(self) -> str:
        """Give the file and line in the form that editors open."""
        return f"{self.path}:{self.line}"


def _names(tags: Sequence[_Tag]) -> set[str]:
    return {tag.name for tag in tags}


def _scenario(path: Path, scenario: _Scenario, inherited: set[str]) -> Scenario:
    tags = inherited | _names(scenario.tags)
    for examples in scenario.examples:
        tags |= _names(examples.tags)
    return Scenario(path, scenario.location.line, scenario.name, frozenset(tags))


def read_scenarios(path: Path, text: str) -> list[Scenario]:
    """Read the scenarios of one feature file.

    Args:
        path: The feature file, named in each scenario.
        text: The file's contents.

    Returns:
        The scenarios in the order of the file.

    Raises:
        ParserError: The file is not valid Gherkin.
    """
    document = _Document.model_validate(Parser().parse(text))
    if document.feature is None:
        return []
    feature_tags = _names(document.feature.tags)
    scenarios: list[Scenario] = []
    for child in document.feature.children:
        if child.scenario is not None:
            scenarios.append(_scenario(path, child.scenario, feature_tags))
        if child.rule is not None:
            rule_tags = feature_tags | _names(child.rule.tags)
            scenarios.extend(
                _scenario(path, grandchild.scenario, rule_tags)
                for grandchild in child.rule.children
                if grandchild.scenario is not None
            )
    return scenarios


def read_flows(text: str) -> frozenset[FlowCode]:
    """Read the flows that a use-case page lists.

    Args:
        text: The page's Markdown.

    Returns:
        Each basic path of the main flow, such as «main-create», or «main» when the main
        flow has no paths, and each variant and exception.
    """
    flows: set[FlowCode] = set()
    paths: set[FlowCode] = set()
    has_main = False
    section = ""
    for line in text.splitlines():
        heading = _SECTION.fullmatch(line)
        if heading is not None:
            section = heading.group(1)
            has_main = has_main or section in _MAIN_SECTIONS
        elif section in _MAIN_SECTIONS and (path := _PATH.match(line)) is not None:
            paths.add(FlowCode(f"main-{(path.group(1) or path.group(2)).lower()}"))
        elif section in _BRANCH_SECTIONS and (row := _BRANCH_ROW.match(line)) is not None:
            flows.add(FlowCode(row.group(1) or row.group(2)))
    if has_main:
        flows |= paths or {MAIN}
    return frozenset(flows)


def accepted_flows(flows: frozenset[FlowCode]) -> frozenset[FlowCode]:
    """Give the flows that a scenario of a use case may name.

    Args:
        flows: The flows that the use case's page lists.

    Returns:
        The page's flows, and the listing «main-list» when the main flow has basic paths.
    """
    has_paths = any(flow.startswith(f"{MAIN}-") for flow in flows)
    return flows | {MAIN_LIST} if has_paths else flows


def flow_of(tag: str) -> FlowCode | None:
    """Map a scenario's tag to the flow it names.

    Args:
        tag: A tag as Gherkin writes it, with its «@», such as «@flow-E2».

    Returns:
        The flow, such as «main», «main-create» or «E2», or None when the tag names no flow.
    """
    match = _FLOW_TAG.fullmatch(tag)
    return FlowCode(match.group(1)) if match else None


def use_cases_of(tags: frozenset[str]) -> list[UseCaseCode]:
    """List the use cases that a scenario's tags name.

    Args:
        tags: The scenario's tags.

    Returns:
        The use cases in alphabetical order.
    """
    matches = (_USE_CASE_TAG.fullmatch(tag) for tag in tags)
    return sorted(UseCaseCode(match.group(1)) for match in matches if match is not None)


def _page_of(use_case: UseCaseCode) -> str:
    # The folder's own separator makes «docs\use-cases/UC-14.md» on Windows, while a writer
    # looks for the page as docs/testing.md names it, so the message uses «/» (D-1047).
    return f"{USE_CASES.as_posix()}/{use_case}.md"


def _scenario_problems(
    scenario: Scenario,
    pages: Mapping[UseCaseCode, frozenset[FlowCode]],
    covered: dict[UseCaseCode, set[FlowCode]],
) -> Iterator[str]:
    use_cases = use_cases_of(scenario.tags)
    flows = {flow for tag in scenario.tags if (flow := flow_of(tag)) is not None}
    if len(use_cases) != 1:
        found = ", ".join(f"@{code}" for code in use_cases) or "none"
        yield f"{scenario.place}: «{scenario.name}» needs one tag such as @UC-14 (found {found})"
        return
    use_case = use_cases[0]
    if not flows:
        yield (
            f"{scenario.place}: «{scenario.name}» needs a flow tag such as @flow-main, @flow-V1"
            " or @flow-E2"
        )
        return
    if use_case not in pages:
        yield f"{scenario.place}: @{use_case} has no page {_page_of(use_case)} for its flows"
        return
    covered[use_case].update(flows)
    for flow in sorted(flows - accepted_flows(pages[use_case])):
        yield f"{scenario.place}: {use_case} lists no flow {flow} in {_page_of(use_case)}"


def check(
    scenarios: Sequence[Scenario],
    pages: Mapping[UseCaseCode, frozenset[FlowCode]],
    *,
    every_use_case: bool,
) -> list[str]:
    """Compare the scenarios' tags with the flows of the use-case pages.

    Args:
        scenarios: Every scenario of the feature files.
        pages: The flows of each use case, by its code.
        every_use_case: Whether a use case without any scenario fails too.

    Returns:
        One problem per line; none when every flow that must have a scenario has one.
    """
    covered: dict[UseCaseCode, set[FlowCode]] = defaultdict(set)
    problems = [
        problem
        for scenario in scenarios
        for problem in _scenario_problems(scenario, pages, covered)
    ]
    for use_case, flows in sorted(pages.items()):
        if use_case not in covered:
            if every_use_case:
                problems.append(f"{use_case}: no scenario yet")
            continue
        missing = sorted(flows - covered[use_case])
        if missing:
            problems.append(f"{use_case}: no scenario for {', '.join(missing)}")
    return problems


def read_pages(folder: Path) -> dict[UseCaseCode, frozenset[FlowCode]]:
    """Read the flows of every use-case page.

    Args:
        folder: The folder of the use-case pages.

    Returns:
        The flows of each use case, by its code.
    """
    return {
        UseCaseCode(page.stem): read_flows(page.read_text(encoding="utf-8"))
        for page in folder.iterdir()
        if _PAGE.fullmatch(page.name)
    }


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the check's output is the list of problems that the writer reads.


def main(argv: Sequence[str] | None = None) -> int:
    """Check the tags of every feature file against the use-case pages.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when every flow that must have a scenario has one, and 1 otherwise.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.scenario_flows", description=__doc__)
    parser.add_argument("--all", action="store_true", help="fail for a use case without scenarios")
    parser.add_argument("--features", type=Path, default=FEATURES, help="the feature files")
    parser.add_argument("--use-cases", type=Path, default=USE_CASES, help="the use-case pages")
    arguments = parser.parse_args(argv)
    pages = read_pages(arguments.use_cases)
    scenarios: list[Scenario] = []
    problems: list[str] = []
    for path in sorted(arguments.features.rglob("*.feature")):
        try:
            scenarios.extend(read_scenarios(path, path.read_text(encoding="utf-8")))
        except ParserError as error:
            problems.append(f"{path}: not valid Gherkin: {error}")
    problems.extend(check(scenarios, pages, every_use_case=arguments.all))
    for problem in problems:
        _print(problem)
    tested = len(set().union(*(use_cases_of(scenario.tags) for scenario in scenarios)))
    _print(f"scenario flows: {len(scenarios)} scenarios over {tested} of {len(pages)} use cases")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
