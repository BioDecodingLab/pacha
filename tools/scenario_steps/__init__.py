"""Bind each step of the acceptance scenarios to the operations that it calls.

A person writes, for each use case, which steps of its feature file realise which steps of the
use case, in tools/scenario_steps/realises/uc_NN.json. The design's map of use-case steps names
the operations of each use-case step (ssd/op_map.json). This package joins both into one table
per feature file, which the step definitions under tests/acceptance/steps/ read, and checks the
following rules:

1. Each flow, text, use-case step and operation of an input exists.
2. Each operation that the map names for a scenario's own flow is called by a step of that
   scenario, or the input says in words why the scenario never calls it.
3. Each scenario calls at least one operation, so it reports pending until its operations have
   bodies (D-1114, D-1119).
4. A Then step calls queries only, since a Then step reads and never changes the state.

The format of an input is the following:

    {"<flow>": {"<step text>": "main.3" | ["main.3", "UC-07 V5.2:discard_assignment_answers"]},
     "unrealised": {"<flow>": {"main.1:save_folder_mapping": "<the reason in words>"}}}

A flow is written as in the scenario's tag without its prefix, such as main, V1 or main-create.
A code names a step of the input's own use case, or of another when it starts with that use
case; a code with an operation after its colon names that operation only.
"""

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from pytest_bdd.parser import FeatureParser, ScenarioTemplate

FEATURES: Final = Path("tests/acceptance/features")
"""The folder of the feature files, which the QA agent writes."""

STEPS: Final = Path("tests/acceptance/steps")
"""The folder of the step definitions, where the tables and the test modules go."""

REALISES: Final = Path(__file__).parent / "realises"
"""The folder of the inputs, one per use case."""

OPERATIONS: Final = Path("tools/skeletons/operations.json")
"""The skeleton generator's list of operations, with each one's module and service."""

UNREALISED: Final = "unrealised"
"""The input's key for the operations that a scenario never calls, with the reason."""

_CODE: Final = re.compile(
    r"(?:(?P<use_case>UC-\d{2}) )?(?P<step>[\w.-]+\.\d+[a-z]?)(?::(?P<op>\w+))?"
)
_FLOW_TAG: Final = re.compile(r"flow-(?P<flow>[\w-]+)")


@dataclass(frozen=True)
class Design:
    """What the generator reads from the design and the skeletons.

    Attributes:
        steps: The operations of each use-case step, by use case and step, such as
            ("UC-05", "main.3").
        cqs: Whether each operation is a command or a query, by name.
        placements: The module and the service class of each operation, by name.
    """

    steps: Mapping[tuple[str, str], tuple[str, ...]]
    cqs: Mapping[str, str]
    placements: Mapping[str, tuple[str, str]]

    @classmethod
    def read(cls, design: Path, operations: Path = OPERATIONS) -> "Design":
        """Read the map of use-case steps, the operations catalog and the skeletons' list.

        Args:
            design: The folder of the design files, which holds ssd/.
            operations: The skeleton generator's list of operations.

        Returns:
            The design.
        """
        steps: dict[tuple[str, str], list[str]] = {}
        for key in json.loads((design / "ssd/op_map.json").read_text(encoding="utf-8")):
            use_case, step, op = key.split("|")
            steps.setdefault((use_case, step), []).append(op)
        catalog = json.loads((design / "ssd/ops_catalog.json").read_text(encoding="utf-8"))
        placed = json.loads(operations.read_text(encoding="utf-8"))
        return cls(
            {key: tuple(sorted(ops)) for key, ops in steps.items()},
            {op["name"]: op["cqs"] for op in catalog["operations"]},
            {name: (entry["module"], entry["service"]) for name, entry in placed.items()},
        )

    def operations_of_flow(self, use_case: str, flow: str) -> set[tuple[str, str]]:
        """Return each pair of a use-case step and an operation that a flow's steps name.

        Args:
            use_case: The use case, such as UC-05.
            flow: The flow as its tag writes it, such as main or main-create.

        Returns:
            The pairs, such as ("main.3", "hand_back_assignment").
        """
        # The design's map writes a path of a main flow both as main.create and as main-create,
        # while every scenario's tag writes main-create (rule 4 of docs/testing.md).
        spelled = flow.replace("-", ".")
        return {
            (step, op)
            for (case, step), ops in self.steps.items()
            if case == use_case and step.rsplit(".", 1)[0].replace("-", ".") == spelled
            for op in ops
        }


@dataclass
class Table:
    """The table of one feature file as the generator builds it, with the problems it found.

    Attributes:
        feature: The feature file's path under tests/acceptance/features/.
        use_case: The use case, such as UC-05.
        title: The feature's title.
        rows: The rows by the line of their step.
        unrealised: The operations that a flow never calls, with the reason.
        problems: Each broken rule, in words.
    """

    feature: str
    use_case: str
    title: str
    rows: dict[int, dict[str, Any]] = field(default_factory=dict)
    unrealised: list[dict[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def as_json(self) -> str:
        """Return the table's file, as the step definitions read it.

        Returns:
            The JSON text, with a final line end.
        """
        body = {
            "feature": self.feature,
            "use_case": self.use_case,
            "steps": [self.rows[line] for line in sorted(self.rows)],
            UNREALISED: self.unrealised,
        }
        return json.dumps(body, indent=2, ensure_ascii=False) + "\n"

    def test_module(self) -> str:
        """Return the test module that makes one test of each scenario of the feature file.

        Returns:
            The module's text.
        """
        return (
            f'"""The acceptance tests of {self.use_case}, {self.title}, one per scenario."""\n\n'
            "from pytest_bdd import scenarios\n\n"
            f'scenarios("{self.feature}")\n'
        )


def feature_of(use_case: str, features: Path = FEATURES) -> Path:
    """Find the feature file of a use case, named uc_NN_<title>.feature in a module's folder.

    Args:
        use_case: The use case, such as UC-05.
        features: The folder of the feature files.

    Returns:
        The feature file's path under the folder.

    Raises:
        ValueError: No feature file, or more than one, has the use case's name.
    """
    found = sorted(features.glob(f"*/uc_{use_case.removeprefix('UC-')}_*.feature"))
    if len(found) != 1:
        message = f"{use_case} needs one feature file, and {len(found)} have its name"
        raise ValueError(message)
    return found[0].relative_to(features)


def build(
    use_case: str, realises: Mapping[str, Any], design: Design, features: Path = FEATURES
) -> Table:
    """Build the table of one use case's feature file from its input.

    Args:
        use_case: The use case, such as UC-05.
        realises: The input, as uc_NN.json holds it.
        design: The map of use-case steps, the catalog and the skeletons' list.
        features: The folder of the feature files.

    Returns:
        The table, whose problems list every broken rule.
    """
    path = feature_of(use_case, features)
    feature = FeatureParser(str(features), str(path)).parse()
    table = Table(path.as_posix(), use_case, feature.name)
    scenarios = list(feature.scenarios.values())
    flows = {flow_of(scenario) for scenario in scenarios}
    rows = {flow: entries for flow, entries in realises.items() if flow != UNREALISED}
    unrealised: Mapping[str, Mapping[str, str]] = realises.get(UNREALISED, {})
    table.problems += [f"no scenario has the flow {flow}" for flow in sorted(rows.keys() - flows)]
    table.problems += [
        f"«{UNREALISED}» names the unknown flow {flow}"
        for flow in sorted(unrealised.keys() - flows)
    ]
    for flow in sorted(rows.keys() & flows):
        _add_rows(table, design, [s for s in scenarios if flow_of(s) == flow], rows[flow])
    for scenario in scenarios:
        _check_scenario(table, design, scenario, unrealised.get(flow_of(scenario), {}))
    return table


def flow_of(scenario: ScenarioTemplate) -> str:
    """Return the flow of a scenario's tag, such as main or E13; empty without one.

    Args:
        scenario: The scenario as pytest-bdd parsed it.

    Returns:
        The flow.
    """
    rule = set() if scenario.rule is None else scenario.rule.tags
    tags = scenario.tags | scenario.feature.tags | rule
    flows = sorted(m["flow"] for m in map(_FLOW_TAG.fullmatch, tags) if m is not None)
    return flows[0] if len(flows) == 1 else ""


def _own_steps(scenario: ScenarioTemplate) -> Iterator[Any]:
    """Yield a scenario's own steps, without those of its Background."""
    return (step for step in scenario.steps if step.background is None)


def _add_rows(
    table: Table, design: Design, scenarios: list[ScenarioTemplate], entries: Mapping[str, Any]
) -> None:
    """Add a row for each step of a flow's scenarios whose text the input lists."""
    steps = [step for scenario in scenarios for step in _own_steps(scenario)]
    flow = flow_of(scenarios[0])
    for text, value in entries.items():
        codes = [value] if isinstance(value, str) else list(value)
        matching = [step for step in steps if step.name == text]
        if not matching:
            table.problems.append(f"{flow}: no step reads «{text}»")
            continue
        operations = _operations(table, design, codes, f"{flow}: «{text}»")
        for step in matching:
            if step.type == "then" and any(design.cqs.get(op) != "query" for op in operations):
                table.problems.append(f"{flow}: the Then step «{text}» calls a command")
            table.rows[step.line_number] = {
                "line": step.line_number,
                "keyword": step.type,
                "text": text,
                "realises": codes,
                "operations": [_placed(design, op) for op in operations],
            }


def _operations(table: Table, design: Design, codes: list[str], where: str) -> list[str]:
    """Return the operations that some codes name, and note each code that names none."""
    found: list[str] = []
    for code in codes:
        match = _CODE.fullmatch(code)
        if match is None:
            table.problems.append(f"{where}: «{code}» is no code of a use-case step")
            continue
        named = design.steps.get((match["use_case"] or table.use_case, match["step"]), ())
        if match["op"] is not None:
            named = tuple(op for op in named if op == match["op"])
        if not named:
            table.problems.append(f"{where}: {code} names no operation of the design's map")
        found += [op for op in named if op not in found]
    return found


def _placed(design: Design, op: str) -> dict[str, str]:
    """Return an operation's entry in a row: its name, its kind, its module and its service."""
    module, service = design.placements[op]
    return {"name": op, "cqs": design.cqs[op], "module": module, "service": service}


def _check_scenario(
    table: Table, design: Design, scenario: ScenarioTemplate, unrealised: Mapping[str, str]
) -> None:
    """Check that a scenario calls each operation of its flow, or says why it never does."""
    flow = flow_of(scenario)
    if not flow:
        table.problems.append(f"«{scenario.name}» has no single flow tag")
        return
    rows = [table.rows[s.line_number] for s in _own_steps(scenario) if s.line_number in table.rows]
    realised = {
        (code.split(":")[0], op["name"])
        for row in rows
        for code in row["realises"]
        for op in row["operations"]
    }
    called = {op for _, op in realised}
    if not called:
        table.problems.append(
            f"{flow}: «{scenario.name}» calls no operation, so it cannot be pending"
        )
    excused = set()
    for code, reason in unrealised.items():
        step, _, op = code.partition(":")
        if op not in design.steps.get((table.use_case, step), ()):
            table.problems.append(
                f"{flow}: «{UNREALISED}» names {code}, which the design's map lacks"
            )
        elif op in called:
            table.problems.append(f"{flow}: «{UNREALISED}» names {code}, which a step calls")
        elif not reason.strip():
            table.problems.append(f"{flow}: «{UNREALISED}» gives no reason for {code}")
        excused.add((step, op))
        entry = {"flow": flow, "step": step, "operation": op, "reason": reason}
        if entry not in table.unrealised:
            table.unrealised.append(entry)
    for step, op in sorted(design.operations_of_flow(table.use_case, flow) - excused):
        if op not in called:
            table.problems.append(f"{flow}: «{scenario.name}» never calls {op} of {step}")
