"""The rules that every acceptance step shares, and the tables of each step's operations.

The QA agent writes each scenario of a use case in Gherkin, and pytest-bdd runs it against the
service layer (D-1047, D-1051). Each feature file has a table beside its test module, written by
tools/scenario_steps: one row per step that realises a step of the use case, with the operations
that the design's map of use-case steps names for it. The steps of every feature file share one
definition per keyword, in conftest.py, which applies the following rules:

1. A scenario reports pending while one operation of its rows keeps its skeleton body, so the
   suite starts green before any code (D-1114, D-1119).
2. Any step that reaches a skeleton body also reports pending, whether it arranges, acts or reads.
3. A step with a row calls each operation that its row names, through the module's service.
4. A Then step holds, and it leaves the state as it found it.

Each use case's scenario binding, tests/scenario_bindings/<package>/uc_NN.py, performs the steps;
the coder of the use case's operations writes it. The bindings live outside the protected folder,
while the steps' texts, their operations and the rules above stay here, out of the coder's reach
(D-1047).
"""

import ast
import contextlib
import enum
import functools
import importlib
import inspect
import json
import re
import textwrap
import types
import typing
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, Self

import pytest

PENDING: Final = "pending:"
"""The start of the reason of a pending test; the operation contract tests use the same words."""

STEPS: Final = Path(__file__).parent
"""The folder of the step definitions, which holds one table per feature file."""

FEATURES: Final = STEPS.parent / "features"
"""The folder of the feature files, which pyproject.toml names as pytest-bdd's base folder."""

BINDINGS: Final = "tests.scenario_bindings"
"""The package that holds one scenario binding per use case, in one package per module."""

_QUOTED: Final = re.compile(r'"([^"]*)"|«([^»]*)»')
_NUMBER: Final = re.compile(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?(?![\w-])")
_FLOW_TAG: Final = re.compile(r"flow-(?P<flow>[\w-]+)")
_USE_CASE_TAG: Final = re.compile(r"UC-\d{2}")


class Keyword(enum.StrEnum):
    """The three kinds of Gherkin step; And and But take the kind of the step before them."""

    GIVEN = "given"
    WHEN = "when"
    THEN = "then"


class Cqs(enum.StrEnum):
    """Whether an operation changes state, a command, or only reads it, a query."""

    COMMAND = "command"
    QUERY = "query"


@dataclass(frozen=True)
class Operation:
    """One operation of the catalog that a step calls.

    Attributes:
        name: The operation's name, which is also its service method's name.
        cqs: Whether the operation changes state or only reads it.
        module: The core's module that owns the operation, such as annotation.
        service: The name of that module's service class, such as Annotation.
    """

    name: str
    cqs: Cqs
    module: str
    service: str

    @property
    def service_class(self) -> type:
        """The module's service class, imported from pacha.<module>.service."""
        found: object = getattr(
            importlib.import_module(f"pacha.{self.module}.service"), self.service
        )
        assert isinstance(found, type), f"pacha.{self.module}.service.{self.service} is no class"
        return found

    @property
    def method(self) -> Callable[..., object]:
        """The service method that carries out the operation, as its class defines it."""
        found = vars(self.service_class).get(self.name)
        assert inspect.isfunction(found), f"{self.service} has no method {self.name}"
        return typing.cast("Callable[..., object]", found)


@dataclass(frozen=True)
class StepRow:
    """One step of a feature file that realises steps of its use case.

    Attributes:
        line: The step's line in the feature file.
        keyword: The step's kind, after And and But take the kind before them.
        text: The step's text as the feature file writes it, outline names kept.
        realises: The use-case steps it realises, such as main.3 or UC-07 V5.2.
        operations: The operations that the design's map names for those steps.
    """

    line: int
    keyword: Keyword
    text: str
    realises: tuple[str, ...]
    operations: tuple[Operation, ...]


@dataclass(frozen=True)
class FeatureTable:
    """The rows of one feature file, read from the table beside its test module.

    Attributes:
        feature: The feature file's path under tests/acceptance/features/.
        use_case: The use case that the feature file tells, such as UC-05.
        rows: The rows by the line of their step.
    """

    feature: str
    use_case: str
    rows: Mapping[int, StepRow]

    @classmethod
    def read(cls, path: Path) -> Self:
        """Read a table that tools/scenario_steps wrote.

        Args:
            path: The table's file.

        Returns:
            The table.
        """
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = (_row(entry) for entry in data["steps"])
        return cls(data["feature"], data["use_case"], {row.line: row for row in rows})

    def operations_of(self, lines: frozenset[int]) -> tuple[Operation, ...]:
        """Return the operations of the rows on some lines, each once, in the rows' order.

        Args:
            lines: The lines of one scenario's steps.

        Returns:
            Those operations.
        """
        found = (op for line, row in self.rows.items() if line in lines for op in row.operations)
        return tuple(dict.fromkeys(found))


def _row(entry: Mapping[str, typing.Any]) -> StepRow:
    """Build one row from its entry in a table's file."""
    operations = tuple(
        Operation(op["name"], Cqs(op["cqs"]), op["module"], op["service"])
        for op in entry["operations"]
    )
    keyword = Keyword(entry["keyword"])
    return StepRow(entry["line"], keyword, entry["text"], tuple(entry["realises"]), operations)


def table_path(feature: str) -> Path:
    """Return the path of a feature file's table, beside the feature's test module.

    Args:
        feature: The feature file's path under tests/acceptance/features/.

    Returns:
        tests/acceptance/steps/<module folder>/<feature stem>.json.
    """
    return (STEPS / feature).with_suffix(".json")


@functools.cache
def table_of(feature: str) -> FeatureTable:
    """Read a feature file's table once per test process.

    Args:
        feature: The feature file's path under tests/acceptance/features/.

    Returns:
        The table, or an empty one for a feature file whose steps realise no operation yet.
    """
    path = table_path(feature)
    if not path.exists():
        return FeatureTable(feature, "", {})
    return FeatureTable.read(path)


@dataclass(frozen=True)
class GherkinStep:
    """The parts of a step that pytest-bdd parsed and that a binding reads.

    Attributes:
        text: The step's text, with the values of an outline's example filled in.
        line: The step's line in the feature file.
        example: The outline example's values by name; empty outside an outline.
        datatable: The data table's rows, the header first; None without one.
        docstring: The step's text block; None without one.
    """

    text: str
    line: int
    example: Mapping[str, str]
    datatable: tuple[tuple[str, ...], ...] | None
    docstring: str | None


@dataclass(frozen=True)
class Step:
    """One step of a running scenario, as a scenario binding receives it.

    Attributes:
        use_case: The scenario's use case, such as UC-05.
        flow: The scenario's flow, from its tag: main, V1, E13 or main-create.
        scenario: The scenario's title.
        keyword: The step's kind, after And and But take the kind before them.
        parsed: The step as the feature file gives it: its text, line, example, table and block.
        row: The step's row in its feature file's table; None for a step that names no operation.
    """

    use_case: str
    flow: str
    scenario: str
    keyword: Keyword
    parsed: GherkinStep
    row: StepRow | None = None

    @property
    def text(self) -> str:
        """The step's text, with the values of an outline's example filled in."""
        return self.parsed.text

    @property
    def realises(self) -> tuple[str, ...]:
        """The use-case steps that the step realises; empty when it has no row."""
        return () if self.row is None else self.row.realises

    @property
    def operations(self) -> tuple[Operation, ...]:
        """The operations that the step must call; empty when it has no row."""
        return () if self.row is None else self.row.operations

    @property
    def quoted(self) -> tuple[str, ...]:
        """The texts between double quotes or guillemets, in order, such as a name or a code."""
        return tuple(
            next(g for g in match.groups() if g is not None)
            for match in _QUOTED.finditer(self.text)
        )

    @property
    def numbers(self) -> tuple[str, ...]:
        """The numbers outside quotes, in order, as the step writes them, such as 31 or 4,000."""
        return tuple(_NUMBER.findall(_QUOTED.sub("", self.text)))


class ScenarioWorld(Protocol):
    """One fresh state of the core, with its stores and fakes in a folder of its own."""

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.
        """

    def snapshot(self) -> bytes:
        """Return a digest of every store of the world and of everything its fakes kept."""


WorldOpener = Callable[[Path], AbstractContextManager[ScenarioWorld]]
"""A binding's open_world: it opens a fresh world in the folder it receives and closes it."""


def keeps_skeleton_body(code: Callable[..., object] | types.CodeType) -> bool:
    """Tell whether a function, or its code object, holds only a docstring and a raise.

    The skeleton generator gave every operation a body that only raises NotImplementedError
    (D-1114), so this body means that the operation's task has not merged yet.

    Args:
        code: A function or a code object of the core.

    Returns:
        Whether its body still only raises NotImplementedError.
    """
    try:
        source = textwrap.dedent(inspect.getsource(code))
    except (OSError, TypeError):
        return False
    match ast.parse(source).body:
        case [ast.FunctionDef(body=body)]:
            pass
        case _:
            return False
    match body:
        case [ast.Expr(value=ast.Constant(value=str())), *rest]:
            statements = rest
        case _:
            statements = body
    match statements:
        case [ast.Raise(exc=ast.Name(id="NotImplementedError"))]:
            return True
        case [ast.Raise(exc=ast.Call(func=ast.Name(id="NotImplementedError")))]:
            return True
    return False


def pending_operations(operations: tuple[Operation, ...]) -> tuple[str, ...]:
    """Return the names of the operations that keep their skeleton bodies.

    Args:
        operations: The operations of a scenario's rows.

    Returns:
        Those names, in the given order.
    """
    return tuple(op.name for op in operations if keeps_skeleton_body(op.method))


def skeleton_reached(error: NotImplementedError) -> str | None:
    """Name the core's function whose skeleton body raised an error, if one did.

    Args:
        error: An error that a binding let through.

    Returns:
        The function's qualified name, or None when the error came from anywhere else.
    """
    frames = list(_frames(error.__traceback__))
    if not frames:
        return None
    code = frames[-1].f_code
    module = str(frames[-1].f_globals.get("__name__", ""))
    if module.startswith("pacha.") and keeps_skeleton_body(code):
        return f"{module}.{code.co_qualname}"
    return None


def _frames(trace: types.TracebackType | None) -> Iterator[types.FrameType]:
    """Yield the frames of a traceback, the outermost first."""
    while trace is not None:
        yield trace.tb_frame
        trace = trace.tb_next


@contextlib.contextmanager
def recording(operations: tuple[Operation, ...]) -> Iterator[list[str]]:
    """Record the calls of some operations while a step runs, through their service classes.

    Each method is wrapped on its class, so the call reaches the method that the binding's
    service instance would reach anyway, and the original returns when the step ends.

    Args:
        operations: The operations to watch.

    Yields:
        The names of the watched operations called so far, in the order of the calls.
    """
    calls: list[str] = []
    with pytest.MonkeyPatch.context() as patch:
        for op in operations:
            patch.setattr(op.service_class, op.name, _watched(op.name, op.method, calls))
        yield calls


def _watched(name: str, method: Callable[..., object], calls: list[str]) -> Callable[..., object]:
    """Wrap a service method so that each call adds the operation's name to a list."""

    @functools.wraps(method)
    def watched(*arguments: object, **keywords: object) -> object:
        calls.append(name)
        return method(*arguments, **keywords)

    return watched


def opener_of(package: str, use_case: str) -> WorldOpener:
    """Find the function that opens a world for a use case's scenarios.

    Args:
        package: The core's module whose folder holds the feature file, such as annotation.
        use_case: The use case, such as UC-05.

    Returns:
        The binding's open_world.

    Raises:
        pytest.fail.Exception: The use case has no scenario binding, or it lacks open_world.
    """
    stem = f"uc_{use_case.removeprefix('UC-')}"
    name = f"{BINDINGS}.{package}.{stem}"
    path = f"tests/scenario_bindings/{package}/{stem}.py"
    try:
        binding = importlib.import_module(name)
    except ModuleNotFoundError as missing:
        # Only a missing binding means «write it»; a binding that imports a missing module
        # is a fault of the binding, which the test shows as it is.
        if missing.name is None or not name.startswith(missing.name):
            raise
        pytest.fail(f"every operation of {use_case}'s scenario has a body: write {path}")
    opener = getattr(binding, "open_world", None)
    if not callable(opener):
        pytest.fail(f"{path} has no function open_world(folder)")
    return typing.cast("WorldOpener", opener)


@dataclass(frozen=True)
class RunningScenario:
    """The scenario that a test runs: its feature file, use case, flow and the lines of its steps.

    Attributes:
        feature: The feature file's path under tests/acceptance/features/.
        use_case: The use case of its tag, such as UC-05.
        flow: The flow of its tag, such as main or E13.
        title: The scenario's title.
        lines: The lines of its steps, the Background's included.
    """

    feature: str
    use_case: str
    flow: str
    title: str
    lines: frozenset[int]

    @classmethod
    def from_tags(
        cls, feature: str, title: str, tags: frozenset[str], lines: frozenset[int]
    ) -> Self:
        """Read the use case and the flow from a scenario's tags.

        Args:
            feature: The feature file's path under tests/acceptance/features/.
            title: The scenario's title.
            tags: The tags of the scenario, its rule and its feature.
            lines: The lines of its steps.

        Returns:
            The running scenario.

        Raises:
            pytest.fail.Exception: The tags lack a use case or a flow, or hold two of either.
        """
        use_cases = sorted(tag for tag in tags if _USE_CASE_TAG.fullmatch(tag))
        flows = sorted(m["flow"] for m in map(_FLOW_TAG.fullmatch, tags) if m is not None)
        if len(use_cases) != 1 or len(flows) != 1:
            pytest.fail(
                f"«{title}» needs one use-case tag and one flow tag, and has {sorted(tags)}"
            )
        return cls(feature, use_cases[0], flows[0], title, lines)

    @property
    def package(self) -> str:
        """The core's module whose folder holds the feature file, such as annotation."""
        return Path(self.feature).parts[0]

    @property
    def operations(self) -> tuple[Operation, ...]:
        """Every operation that the rows of the scenario's steps name."""
        return table_of(self.feature).operations_of(self.lines)

    def pending_reason(self) -> str | None:
        """Say why the scenario is pending, or return None when every operation has a body.

        Returns:
            The reason, starting with the pending prefix, or None.
        """
        waiting = pending_operations(self.operations)
        if not waiting:
            return None
        names = ", ".join(waiting)
        return f"{PENDING} {self.use_case} flow {self.flow} waits for {names}, still skeletons"

    def step(self, keyword: Keyword, step: GherkinStep) -> Step:
        """Describe one of the scenario's steps for its binding.

        Args:
            keyword: The step's kind, after And and But take the kind before them.
            step: The step as pytest-bdd parsed it.

        Returns:
            The step, with its row's use-case steps and operations.
        """
        row = table_of(self.feature).rows.get(step.line)
        return Step(self.use_case, self.flow, self.title, keyword, step, row)


def perform(world: ScenarioWorld, step: Step) -> None:
    """Hand a step to its world, and check the rules that every step obeys.

    Args:
        world: The scenario's world.
        step: The step to perform.

    Raises:
        pytest.skip.Exception: The step reached an operation that keeps its skeleton body.
    """
    before = world.snapshot() if step.keyword is Keyword.THEN else b""
    with recording(step.operations) as calls:
        try:
            held = _dispatch(world, step)
        except NotImplementedError as error:
            reached = skeleton_reached(error)
            if reached is None:
                raise
            pytest.skip(f"{PENDING} «{step.text}» reaches {reached}, still a skeleton")
    missing = [op.name for op in step.operations if op.name not in calls]
    assert not missing, f"«{step.text}» did not call {', '.join(missing)}, which its row names"
    if step.keyword is Keyword.THEN:
        assert held, f"«{step.text}» does not hold"
        assert world.snapshot() == before, f"«{step.text}» changed the state it reads"


def _dispatch(world: ScenarioWorld, step: Step) -> bool:
    """Call the world's method of the step's kind; a Given or a When always counts as held."""
    match step.keyword:
        case Keyword.GIVEN:
            world.given(step)
        case Keyword.WHEN:
            world.when(step)
        case Keyword.THEN:
            return world.then(step)
    return True
