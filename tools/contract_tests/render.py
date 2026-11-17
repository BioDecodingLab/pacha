"""Read one module's design contracts and write the text of each operation's contract test.

Each test file holds its operation's contract as data: the names that the clauses use with
their definitions, the preconditions, the exceptions with their classes, the postconditions with
their guards, and a query's result. The texts pass through the cleaning of tools/skeletons, as
the operation's docstring does, and each code of the conceptual model becomes its name. The
formal notation of each clause and definition stays as the design wrote it.
"""

import json
import re
import textwrap
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from tools.skeletons.design import MODULE_KEYS
from tools.skeletons.prose import cited, clean, names_someone, sentence

WIDTH: Final = 100
"""The longest line that Ruff accepts (pyproject.toml)."""

TESTS: Final = Path("tests") / "contracts" / "operations"
"""The folder of the operation contract tests, below the repository's root."""


_SAME_TEXTS: Final = (
    "# pylint: disable=duplicate-code  # Contracts of related operations share clause texts."
)


class _Reader(BaseModel):
    """Keep only the keys of a design file that the generator uses."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class Precondition(_Reader):
    """One precondition of a contract."""

    id: str
    text: str
    ocl: str = ""
    param: str | None = None
    source: tuple[str, ...] = ()


class Raised(_Reader):
    """One exception of a contract, with the condition that raises it."""

    id: str
    name: str
    condition: str
    ocl: str = ""
    source: tuple[str, ...] = ()


class Postcondition(_Reader):
    """One postcondition of a contract."""

    id: str
    text: str
    ocl: str = ""
    guard: str | None = None


class ResultField(_Reader):
    """One field of a query's result, with the data it comes from."""

    field: str
    origin: str = Field(alias="from")


class Defined(_Reader):
    """One name that the clauses of a contract use, with what it stands for."""

    name: str
    expr: str
    reads: str = ""


class Result(_Reader):
    """The definition of a query's result."""

    body: str = ""
    fields: tuple[ResultField, ...] = ()


class Contract(_Reader):
    """The design contract of one operation."""

    op: str
    cqs: str
    goal: str
    defined: tuple[Defined, ...] = Field(default=(), alias="def")
    pre: tuple[Precondition, ...] = ()
    exceptions: tuple[Raised, ...] = ()
    post: tuple[Postcondition, ...] = ()
    result: Result | None = None


class _Concept(_Reader):
    """One concept of the conceptual model, such as C20, Organisation."""

    id: str
    name: str


class _End(_Reader):
    """One end of an association, with the role that names it."""

    role: str


class _Association(_Reader):
    """One association of the conceptual model, read from its first class to its second end."""

    id: str
    a: str
    end_b: _End


class _Model(_Reader):
    """The parts of the conceptual model that name its codes."""

    concepts: tuple[_Concept, ...]
    associations: tuple[_Association, ...]


_CODE: Final = re.compile(r"\b[CA]\d+\b(?! of D-)")
"""A code of the conceptual model, such as C20 or A64; «C12 of D-1066» is a point of a decision."""


@dataclass(frozen=True)
class ModelNames:
    """The names that replace the conceptual model's codes in the texts of the test files.

    The design's texts cite a concept or an association by its code, such as
    «C20.assignmentIdleDays» or «own store, A7». No page of the repository names a concept by its
    code, and «C20» reads like C20 of D-1066. Each code therefore becomes the name of its class or
    navigation in the core: a concept's class, such as Organisation, or an association's
    navigation from its first class, such as Batch.assignments. A reader then needs no look at the
    diagrams of docs/design.

    Attributes:
        names: The name of each code, such as «Organisation» for C20.
    """

    names: Mapping[str, str]

    def named(self, text: str) -> str:
        """Return a text with each code of the model replaced by its name.

        Args:
            text: A cleaned text of the design.

        Returns:
            The text; a code that the model lacks stays as it is.
        """
        return _CODE.sub(lambda found: self.names.get(found.group(0), found.group(0)), text)


def read_model_names(design: Path) -> ModelNames:
    """Read the name of each code of the conceptual model.

    Args:
        design: The folder of the design, which holds model/model.json.

    Returns:
        The names of the model's concepts and associations.
    """
    path = design / "model" / "model.json"
    model = _Model.model_validate_json(path.read_text(encoding="utf-8"))
    names = {concept.id: concept.name for concept in model.concepts}
    names |= {link.id: f"{link.a}.{link.end_b.role}" for link in model.associations}
    return ModelNames(names)


class ContractsFile(_Reader):
    """One design file of contracts, which covers one module or one half of Annotation."""

    service: str
    contracts: tuple[Contract, ...]


@dataclass(frozen=True)
class Placed:
    """Where an operation lives in the code, as tools/skeletons/operations.json lists it.

    Attributes:
        package: The core's module, such as annotation.
        service: The service class, such as Annotation.
    """

    package: str
    service: str


def package_of(suffix: str) -> str:
    """Return the core's module that a contracts file belongs to.

    Args:
        suffix: The file's suffix, such as BC1a.

    Returns:
        The module's package, such as annotation.

    Raises:
        KeyError: No module owns that file.
    """
    for key in MODULE_KEYS:
        if suffix in key.files:
            return key.package
    raise KeyError(suffix)


def suffixes() -> tuple[str, ...]:
    """Return the suffix of every contracts file, in the modules' order."""
    return tuple(suffix for key in MODULE_KEYS for suffix in key.files)


def read_contracts(design: Path, suffix: str) -> ContractsFile:
    """Read one contracts file of the design.

    Args:
        design: The folder of the design, which holds p4/design.
        suffix: The file's suffix, such as BC1a.

    Returns:
        The file's contracts.
    """
    path = design / "p4" / "design" / f"contracts_{suffix}.json"
    return ContractsFile.model_validate_json(path.read_text(encoding="utf-8"))


def read_placements(operations: Path) -> dict[str, Placed]:
    """Read where each operation lives from the list that tools/skeletons writes.

    Args:
        operations: The path of tools/skeletons/operations.json.

    Returns:
        Each operation's module and service, by the operation's name.
    """
    rows: Mapping[str, Mapping[str, object]] = json.loads(operations.read_text(encoding="utf-8"))
    return {name: Placed(str(row["module"]), str(row["service"])) for name, row in rows.items()}


def problems_of(
    contracts: ContractsFile, placements: Mapping[str, Placed], package: str
) -> list[str]:
    """List what stops the generator from writing a module's tests.

    Args:
        contracts: The module's contracts.
        placements: Where each operation lives.
        package: The module that owns the contracts.

    Returns:
        One line per problem: an operation that the code lacks or places elsewhere, and a
        formal clause or definition that names someone (D-1082).
    """
    found: list[str] = []
    for contract in contracts.contracts:
        placed = placements.get(contract.op)
        if placed != Placed(package, contracts.service):
            found.append(f"{contract.op}: not an operation of {package}.{contracts.service}")
        notations = [f"{item.name} {item.expr} {item.reads}" for item in contract.defined]
        notations += [condition.ocl for condition in contract.pre]
        notations += [raised.ocl for raised in contract.exceptions]
        notations += [outcome.ocl for outcome in contract.post]
        notations.append(contract.result.body if contract.result else "")
        if any(names_someone(notation) for notation in notations):
            found.append(f"{contract.op}: a formal clause names someone")
    return found


def _literal(text: str, indent: int, lead: int = 0) -> str:
    """Write a text as a Python string, split into parts that keep each line within WIDTH.

    Ruff splits no string, so the generator splits a long text at its spaces into an implicit
    concatenation inside brackets, one part per line, as Ruff indents it.

    Args:
        text: The text.
        indent: The indentation of the line that holds the string.
        lead: The characters before the string on that line, such as «ocl=».
    """
    whole = json.dumps(text, ensure_ascii=False)
    if indent + lead + len(whole) + 1 <= WIDTH:
        return whole
    room = WIDTH - indent - 4
    parts: list[str] = []
    for word in text.split(" "):
        joined = f"{parts[-1]} {word}" if parts else word
        if parts and len(json.dumps(f"{joined} ", ensure_ascii=False)) <= room:
            parts[-1] = joined
        else:
            parts.append(word)
    # Each part but the last keeps the space that follows it, so the parts join to the text.
    parts = [f"{part} " for part in parts[:-1]] + parts[-1:]
    parts = [piece for part in parts for piece in _cut(part, room)]
    inner = " " * (indent + 4)
    lines = "\n".join(f"{inner}{json.dumps(part, ensure_ascii=False)}" for part in parts)
    return f"(\n{lines}\n{' ' * indent})"


def _cut(part: str, room: int) -> list[str]:
    """Cut a part longer than a line into pieces, because OCL chains names without spaces.

    A navigation such as ``a.b[c]^set_d(e(f,`` can pass 100 characters, and Pylint counts a
    line of one word too. The pieces join to the part.
    """
    pieces: list[str] = []
    while len(json.dumps(part, ensure_ascii=False)) > room:
        end = room - 2
        while len(json.dumps(part[:end], ensure_ascii=False)) > room:
            end -= 1
        pieces.append(part[:end])
        part = part[end:]
    pieces.append(part)
    return pieces


def _argument(name: str, value: str | None, indent: int) -> str:
    """Write one keyword argument of a clause, or None when its value is absent."""
    if value is None:
        return f"{name}=None"
    return f"{name}={_literal(value, indent, len(name) + 1)}"


_BARE_STRIKE: Final = re.compile(r"\((S\d+)(?=[;)])")
"""A strike code that opens a bracket alone, as in «partition lock (S12)» or «(S12; D-924)»."""


def _reads(text: str) -> str:
    """Write where a definition's data lives, in the words of the repository.

    The cleaning drops a clause that only says how the design files record a fact, so a text
    such as «own store, a design item of S12» keeps its first part, «own store».
    """
    cleaned = clean(text) or clean(re.split(r"[,;]", text, maxsplit=1)[0])
    # A bare «(S12)» reads as point S12 of D-1061, a decision on model downloads. The code
    # says that the partition lock is an item of strike S12, which docs/domain-model defines,
    # so it keeps the word «strike», as the skeletons' cleaning writes a strike (D-1063).
    return _BARE_STRIKE.sub(r"(strike \1", cleaned)


def _definitions(contract: Contract, names: ModelNames) -> Iterator[str]:
    """Write each name of a contract's definitions as the call that creates it in the test file."""
    pad = 12
    for item in contract.defined:
        yield (
            f"Definition(\n{' ' * pad}{json.dumps(item.name)},\n"
            f"{' ' * pad}{_argument('ocl', _notation(item.expr), pad)},\n"
            f"{' ' * pad}{_argument('reads', names.named(_reads(item.reads)), pad)},\n{' ' * 8})"
        )


def _clauses(contract: Contract, names: ModelNames) -> Iterator[str]:
    """Write each clause of a contract as the call that creates it in the test file."""
    pad = 12
    for condition in contract.pre:
        text = names.named(cited(condition.text, condition.source))
        yield (
            f"Clause.precondition(\n{' ' * pad}{json.dumps(condition.id)},\n"
            f"{' ' * pad}{_literal(text, pad)},\n"
            f"{' ' * pad}{_argument('ocl', _notation(condition.ocl), pad)},\n"
            f"{' ' * pad}{_argument('param', condition.param, pad)},\n{' ' * 8})"
        )
    for raised in contract.exceptions:
        text = names.named(cited(raised.condition, raised.source))
        yield (
            f"Clause.exception(\n{' ' * pad}{json.dumps(raised.id)},\n"
            f"{' ' * pad}errors.{raised.name},\n"
            f"{' ' * pad}{_literal(text, pad)},\n"
            f"{' ' * pad}{_argument('ocl', _notation(raised.ocl), pad)},\n{' ' * 8})"
        )
    for outcome in contract.post:
        # A guard is mostly formal notation that opens with a parameter or a defined name, such
        # as «trigger = #Request», and a capital or a full stop would name something that exists
        # nowhere, so the guard keeps the text that the operation's docstring writes after «If».
        guard = names.named(clean(outcome.guard)) if outcome.guard else None
        text = names.named(sentence(clean(outcome.text)))
        yield (
            f"Clause.postcondition(\n{' ' * pad}{json.dumps(outcome.id)},\n"
            f"{' ' * pad}{_literal(text, pad)},\n"
            f"{' ' * pad}{_argument('ocl', _notation(outcome.ocl), pad)},\n"
            f"{' ' * pad}{_argument('guard', guard, pad)},\n{' ' * 8})"
        )
    if contract.result is not None:
        # The fields' sources cite the conceptual model's codes, which a reader of the test
        # cannot look up, so the text names only the fields. Their definitions live in the Returns
        # section of the operation's docstring, because a body such as «StorageFacts.of(storage,
        # account_kind)» stands for every field without naming one.
        fields = ", ".join(item.field for item in contract.result.fields)
        text = f"The result holds the fields that its definition gives: {fields}." if fields else ""
        text = text or "The query returns its result."
        yield (
            f"Clause.result(\n{' ' * pad}{_literal(text, pad)},\n"
            f"{' ' * pad}{_argument('ocl', _notation(contract.result.body), pad)},\n{' ' * 8})"
        )


def _notation(ocl: str) -> str:
    """Keep a clause's formal notation on one line, as the design wrote it."""
    return " ".join(ocl.split())


def _module_doc(contract: Contract, service: str, names: ModelNames) -> str:
    """Write the docstring of one operation's test file."""
    summary = f"The contract tests of {contract.op}, an operation of {service}."
    goal = names.named(sentence(clean(contract.goal)))
    # Most goals open with the operation's verb, such as «Returns the …», and read as a sentence
    # once the operation becomes their subject; a goal with a subject of its own stays whole.
    verb = goal.split(" ", 1)[0].rstrip(",")
    if verb.endswith("s") and verb[1:].islower():
        goal = f"The operation {goal[0].lower()}{goal[1:]}"
    rest = (
        f"{goal} The generator tools/contract_tests wrote this file from the operation's design "
        "contract, so a change of the contract reaches the file only through the generator; a "
        "coder's pull request never changes it (D-1047, D-1119)."
    )
    body = textwrap.fill(rest, WIDTH, break_on_hyphens=False, break_long_words=False)
    return f'"""{summary}\n\n{body}\n"""'


def render_test(contract: Contract, placed: Placed, names: ModelNames) -> str:
    """Write the text of one operation's contract test, before Ruff formats it.

    Args:
        contract: The operation's design contract.
        placed: Where the operation lives in the code.
        names: The names of the conceptual model's codes.

    Returns:
        The file's text.
    """
    imports = [f"from pacha.{placed.package}.service import {placed.service}"]
    if contract.exceptions:
        imports.insert(0, f"from pacha.{placed.package} import errors")
    shared = "Clause, Contract, Definition" if contract.defined else "Clause, Contract"
    imports.append(f"from tests.contracts.operations.contract import {shared}")
    clauses = "".join(f"        {clause},\n" for clause in _clauses(contract, names))
    defined = "".join(f"        {item},\n" for item in _definitions(contract, names))
    definitions = f"    definitions=(\n{defined}    ),\n" if defined else ""
    return (
        f"{_module_doc(contract, placed.service, names)}\n\n{_SAME_TEXTS}\n\n"
        + "\n".join(imports)
        + "\n\nCONTRACT = Contract(\n"
        f"    service={placed.service},\n"
        f"    operation={json.dumps(contract.op)},\n"
        f"    query={contract.cqs == 'query'},\n"
        f"{definitions}"
        f"    clauses=(\n{clauses}    ),\n)\n\n"
        "TestContract = CONTRACT.tests()\n"
    )


def path_of_test(suffix: str, operation: str) -> Path:
    """Return the path of one operation's test file below the repository's root.

    Args:
        suffix: The suffix of the contracts file, such as BC1a.
        operation: The operation's name.

    Returns:
        The path, such as tests/contracts/operations/bc1a/test_take_batch.py.
    """
    return TESTS / suffix.lower() / f"test_{operation}.py"
