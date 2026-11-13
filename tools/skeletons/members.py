"""Write the members of a generated class: attributes, methods and their docstrings.

An operation's docstring states its design contract: the preconditions, the postconditions,
the effects outside PACHA's files, the records it writes, the data of its result and its
exceptions, each with the use-case steps and decisions that ask for it. Any other method's
docstring states its kind, in the terms of Object-Oriented Analysis and Design for
Information Systems, and the steps of the operations that call it.
"""

import builtins
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final

from tools.skeletons.classes import TABLE as CLASSES
from tools.skeletons.design import Concept, Contract, DesignClass, Method, Operation, Outcome
from tools.skeletons.goals import TABLE as GOALS
from tools.skeletons.placement import design_type, parameter
from tools.skeletons.prose import TABLE as SUMMARIES
from tools.skeletons.prose import Doc, cited, clean, first_sentence, listed, sentence, spaced
from tools.skeletons.source import SourceFile
from tools.skeletons.types import NONE, UNION, TypeExpr

# What each kind of method of the class diagrams does, in the terms of
# Object-Oriented Analysis and Design for Information Systems, Ch. 12 and 13.
KIND_TEXT: Final[Mapping[str, str]] = {
    "basic_command": "Basic command: changes one attribute or one link of this object.",
    "basic_query": "Basic query: returns stored data and changes nothing.",
    "create": "Creates an object of this class with its mandatory attributes and links.",
    "delegate": "Delegated step: carries out part of an operation on the data this object holds.",
    "delegate_query": "Delegated query: answers from the data this object holds, changing nothing.",
    "derived_query": "Derived query: computes its answer from stored data and changes nothing.",
    "destroy": "Destroys this object.",
    "port_command": "Asks the outside service behind this port to act.",
    "service_command": "Asks this service to act.",
    "service_query": "Asks this service for data and changes nothing.",
    "view_query": "Reads data that another module offers through this read-only view.",
}

NO_CONDITION: Final = "The contract states no precondition on this argument."
_OVERRIDE_REASON: Final = "The class diagram gives this kind its own signature."
_MOST_LOCALS: Final = 15
# A guard that starts with one of these words already reads as a condition.
_CONDITION_WORDS: Final = ("for ", "when ", "if ", "after ", "while ", "once ", "unless ")
_MOST_PUBLIC_METHODS: Final = 20
# Ruff and Pylint both count the arguments after self and stop at five.
_MOST_ARGUMENTS: Final = 5
_MOST_STEPS: Final = 8
_LEADING_CODE: Final = re.compile(r"^((?:C\d+ of )?[A-Z][A-Za-z]*-\d+[^:]*?):\s+(.+)$")


class Form(Enum):
    """How a generated method is written."""

    BODY = "a body that raises NotImplementedError"
    CLASS = "a class method whose body raises NotImplementedError"
    PROTOCOL = "a protocol member, whose body is its docstring"


@dataclass(frozen=True, slots=True)
class Signature:
    """A method's name, parameters and result.

    Attributes:
        name: The method's name.
        params: Each parameter's name, type and whether it collects any number of
            arguments.
        returns: The result's type.
        override: Whether the method replaces a method of a general class with other types,
            which mypy refuses unless the line says why.
        checks: The checks of Pylint that the method's first line silences, such as
            arguments-renamed for a kind that renames a parameter of its general class.
        defaults: The parameters that take a default, because a message of the sequence
            diagrams leaves them out and their type implies the value of an absent argument.
    """

    name: str
    params: tuple[tuple[str, TypeExpr, bool], ...]
    returns: TypeExpr
    override: bool = False
    checks: tuple[str, ...] = ()
    defaults: frozenset[str] = frozenset()


def operation_signature(operation: Operation) -> Signature:
    """Read the catalog's signature of an operation.

    Args:
        operation: The operation.

    Returns:
        Its signature.
    """
    return Signature(
        name=operation.name,
        params=tuple((name, design_type(text), False) for name, text in operation.params),
        returns=design_type(operation.returns),
    )


def default_of(expr: TypeExpr) -> str | None:
    """Give the value that an absent argument of a type implies, if the type implies one.

    Args:
        expr: The parameter's type.

    Returns:
        None for an optional type, an empty frozenset for a frozenset, or nothing for any
        other type, whose argument a call must give.
    """
    if expr.name == UNION and NONE in expr.args:
        return "None"
    return "frozenset()" if expr.name == "frozenset" else None


def method_signature(method: Method, name: str | None = None) -> Signature:
    """Read a class diagram's signature of a method.

    A parameter that a message of the sequence diagrams leaves out takes the default that its
    type implies, so the method accepts the call as the diagram writes it.

    Args:
        method: The method.
        name: The name to write, when it differs from the diagram's.

    Returns:
        Its signature.
    """
    params = tuple(parameter(text) for text in method.params)
    return Signature(
        name=name or method.name,
        params=params,
        returns=design_type(method.returns),
        defaults=frozenset(
            param
            for param, expr, star in params
            if param in method.omitted and not star and default_of(expr) is not None
        ),
    )


def _is_flag(expr: TypeExpr) -> bool:
    """Tell whether a parameter is a flag, which Ruff wants passed by keyword (FBT001)."""
    return expr.name == "bool" or (expr.name == UNION and TypeExpr("bool") in expr.args)


def render_method(
    source: SourceFile,
    signature: Signature,
    doc: Doc,
    *,
    form: Form,
    reason: str,
) -> str:
    """Write one method with its docstring and its body.

    A flag, a parameter of type bool, and every parameter after it are keyword-only, so a
    call reads ``set_read(read=True)`` instead of a bare ``True`` (Robust Python, Ch. 11). A
    parameter with a default and every parameter after it are keyword-only too, so a call
    names each optional value it gives and Python accepts a later parameter without one.

    Args:
        source: The file that holds the method.
        signature: The method's signature.
        doc: Its docstring.
        form: How to write it.
        reason: Why the design fixes the signature, for the comments that silence a check.

    Returns:
        The method's lines.
    """
    params, positional = _parameters(source, signature, form=form, reason=reason)
    result = source.annotation(signature.returns)
    lines = ["    @classmethod"] if form is Form.CLASS else []
    head = _pragmas(signature, positional, reason)
    if head or any(comment for _, comment in params):
        lines.append(f"    def {signature.name}({head}")
        lines += [f"        {text},{comment}" for text, comment in params]
        lines.append(f"    ) -> {result}:")
    else:
        written = ", ".join(text for text, _ in params)
        lines.append(f"    def {signature.name}({written}) -> {result}:")
    lines.append(doc.render(8))
    if form is not Form.PROTOCOL:
        lines.append("        raise NotImplementedError")
    return "\n".join(lines)


def _parameters(
    source: SourceFile,
    signature: Signature,
    *,
    form: Form,
    reason: str,
) -> tuple[list[tuple[str, str]], int]:
    """Write each parameter with the comment it needs, and count the positional ones."""
    params: list[tuple[str, str]] = [("cls" if form is Form.CLASS else "self", "")]
    keyword_only = False
    positional = 0
    for name, expr, star in signature.params:
        default = default_of(expr) if name in signature.defaults else None
        if not star and not keyword_only and (_is_flag(expr) or default is not None):
            keyword_only = True
            params.append(("*", ""))
        positional += 0 if star or keyword_only else 1
        comment = (
            f"  # noqa: A002  # pylint: disable=redefined-builtin  # {reason}"
            if name in dir(builtins)
            else ""
        )
        text = f"{'*' if star else ''}{name}: {source.annotation(expr)}"
        params.append((f"{text} = {default}" if default else text, comment))
    return params, positional


def methods_of(
    source: SourceFile,
    design_class: DesignClass,
    *,
    form: Form,
    reason: str,
) -> list[str]:
    """Write every method of a class of the class diagrams with the docstring of its kind.

    Args:
        source: The file that holds the class.
        design_class: The class.
        form: How to write each method.
        reason: Why the design fixes the signatures, for the comments that silence a check.

    Returns:
        Each method's lines.
    """
    return [
        render_method(
            source, method_signature(method), helper_doc(method), form=form, reason=reason
        )
        for method in design_class.methods
    ]


def _pragmas(signature: Signature, positional: int, reason: str) -> str:
    """Write the comments of a method's first line that silence a check, with their reason.

    mypy reads a type: ignore only as the line's first comment, so it comes first. The reason
    comes last, behind a # of its own, because Pylint ends its comment at the next # and the
    check silenced-checks wants the words of the reason after the line's last silencing
    comment (docs/checks.md).
    """
    arguments = sum(1 for _, _, star in signature.params if not star)
    codes: list[str] = []
    checks = list(signature.checks)
    if arguments > _MOST_ARGUMENTS:
        codes.append("PLR0913")
        checks.append("too-many-arguments")
    if positional > _MOST_ARGUMENTS:
        codes.append("PLR0917")
        checks.append("too-many-positional-arguments")
    # Pylint counts the arguments, self or cls included, among the local variables.
    if arguments + 1 > _MOST_LOCALS:
        checks.append("too-many-locals")
    parts = ["# type: ignore[override]"] if signature.override else []
    if codes:
        parts.append(f"# noqa: {', '.join(codes)}")
    if checks:
        parts.append(f"# pylint: disable={','.join(checks)}")
    if not parts:
        return ""
    own_signature = not codes and (signature.override or bool(signature.checks))
    parts.append(f"# {_OVERRIDE_REASON if own_signature else reason}")
    return "  " + "  ".join(parts)


def steps_text(steps: Sequence[str]) -> str:
    """Name the steps of the operations' paths that call a method.

    Args:
        steps: Each step, such as «cancel_task 2».

    Returns:
        One sentence, or an empty text when no step calls the method.
    """
    if not steps:
        return ""
    shown = list(steps[:_MOST_STEPS])
    if len(steps) > _MOST_STEPS:
        shown.append(f"{len(steps) - _MOST_STEPS} more")
    return f"Steps that call it: {listed(shown)}."


def helper_doc(method: Method) -> Doc:
    """Write the docstring of a method of a class diagram that is no operation.

    Args:
        method: The method.

    Returns:
        Its docstring.
    """
    doc = Doc(KIND_TEXT.get(method.kind, "A method of the class diagram."))
    doc.paragraph(steps_text(method.called_at))
    return doc


def operation_doc(operation: Operation, contract: Contract) -> Doc:
    """Write the docstring of an operation from its design contract.

    Args:
        operation: The operation of the catalog.
        contract: Its design contract.

    Returns:
        Its docstring.
    """
    # The catalog's first sentence opens the docstring, and the contract's goal adds only the
    # facts that the sentence lacks, so each fact appears once (goals.py). The catalog's later
    # sentences stay out, since the contract states the same rules with their sources.
    first, _ = first_sentence(clean(operation.doc))
    statement = GOALS.statement(
        first, SUMMARIES.rest_of(first), sentence(clean(contract.goal)), _sections(contract)
    )
    doc = Doc(statement.summary)
    steps = f"Use-case steps: {', '.join(contract.called_by)}." if contract.called_by else ""
    doc.paragraph(f"{statement.goal} {steps}".strip())
    names = {name for name, _ in operation.params}
    on_argument: dict[str, list[str]] = {}
    general: list[tuple[str, str]] = []
    for condition in contract.pre:
        text = cited(condition.text, condition.source)
        if condition.kind == "parameter" and condition.param in names:
            on_argument.setdefault(condition.param, []).append(text)
        else:
            general.append((condition.id, text))
    doc.section("Preconditions", general)
    doc.section("Postconditions", [(outcome.id, _guarded(outcome)) for outcome in contract.post])
    doc.section(
        "Effects outside PACHA's files",
        [("", cited(effect.what, effect.source)) for effect in contract.outside_effects],
    )
    if contract.arrival:
        doc.section("Arrival", [("", sentence(clean(contract.arrival)))])
    doc.section("Records", [("", cited(record.type, record.source)) for record in contract.records])
    doc.section(
        "Args",
        [
            (name, " ".join(on_argument.get(name, [])) or NO_CONDITION)
            for name, _ in operation.params
        ],
    )
    if contract.result is not None and contract.result.fields:
        doc.section(
            "Returns",
            [
                ("", "Each field of the result and the data it comes from:"),
                *((field.field, sentence(clean(field.origin))) for field in contract.result.fields),
            ],
        )
    doc.section(
        "Raises",
        [(raised.name, cited(raised.condition, raised.source)) for raised in contract.exceptions],
    )
    return doc


def _sections(contract: Contract) -> str:
    """Join the texts that the sections of an operation's docstring state."""
    texts = [condition.text for condition in contract.pre]
    texts += [f"{outcome.guard or ''} {outcome.text}" for outcome in contract.post]
    texts += [effect.what for effect in contract.outside_effects]
    texts += [record.type for record in contract.records]
    texts += [raised.condition for raised in contract.exceptions]
    texts.append(contract.arrival or "")
    if contract.result is not None:
        texts += [field.origin for field in contract.result.fields]
    return clean(" ".join(texts))


def _guarded(outcome: Outcome) -> str:
    """Write a postcondition with the condition under which it holds, if it has one."""
    text = sentence(clean(outcome.text))
    if not outcome.guard:
        return text
    guard = clean(outcome.guard)
    if not guard.lower().startswith(_CONDITION_WORDS):
        guard = f"if {guard}"
    return f"{guard[0].upper()}{guard[1:]}: {text[0].lower()}{text[1:]}"


def _reordered(text: str) -> str:
    """Move a leading code, as in «D-1059: the list lives in the core», to the end."""
    found = _LEADING_CODE.match(text)
    if not found:
        return text
    rest = found.group(2)
    return f"{rest[0].upper()}{rest[1:].rstrip('.')} ({found.group(1)})."


def class_text(
    design_class: DesignClass,
    concepts: Mapping[str, Concept],
    glossary: Mapping[str, str],
) -> str:
    """Give the text that describes a class: its concept's or its term's definition, or its rule.

    The text that classes.json writes for a class takes the place of all three.

    Args:
        design_class: The class.
        concepts: The concepts of the conceptual model, by identifier.
        glossary: The definitions of the repository's glossary, by term in lower case.

    Returns:
        The text, cleaned for the repository.
    """
    concept = concepts.get(design_class.source.get("model", ""))
    term = glossary.get(spaced(design_class.name).lower())
    rule = clean(design_class.source.get("rule", ""))
    if concept is not None and clean(concept.definition):
        found = sentence(clean(concept.definition))
    elif term:
        found = sentence(clean(term))
    else:
        found = _reordered(sentence(rule)) if rule else f"The {spaced(design_class.name)}."
    # A class that the design describes only by a designer's note, such as «Spare key (S10);
    # D-1004», takes the text that classes.json writes for it (classes.py).
    return CLASSES.text_of(design_class.name, found)


def kinds_text(
    name: str,
    children: Sequence[str],
    parent: str | None,
    *,
    abstract: bool,
    changed: Sequence[str] = (),
) -> str:
    """Say where a class sits in its generalisation.

    A kind replaces its general class everywhere only while it keeps the signatures of the
    general class's methods (C11 of D-1066), so a kind that changes one says which.

    Args:
        name: The class.
        children: Its specific classes.
        parent: Its general class, if any.
        abstract: Whether every object is one of its kinds.
        changed: The methods to which the kind gives another signature than its general
            class gives them.

    Returns:
        One or two sentences, or an empty text.
    """
    parts: list[str] = []
    if parent and changed:
        methods = (
            f"method {changed[0]} takes" if len(changed) == 1 else f"methods {listed(changed)} take"
        )
        parts.append(
            f"A kind of {parent} whose {methods} another signature; point O9 of "
            "docs/code-layout.md gives the decision (C11 of D-1066).",
        )
    elif parent:
        parts.append(f"A kind of {parent}, which it can replace everywhere (C11 of D-1066).")
    kinds = sorted(children)
    if len(kinds) == 1:
        parts.append(f"The one kind of {name} is {kinds[0]}.")
    elif kinds:
        parts.append(f"The kinds of {name} are {listed(kinds)}.")
    if abstract:
        one_of = f"a {kinds[0]}" if len(kinds) == 1 else "one of these kinds"
        parts.append(f"Every {spaced(name)} is {one_of}.")
    return " ".join(parts)


def crowded(public_methods: int) -> dict[str, str]:
    """Silence Pylint's limit of 20 public methods on a class that the design fills.

    Args:
        public_methods: The number of the class's public methods.

    Returns:
        The check to silence with its reason, or nothing below the limit.
    """
    if public_methods <= _MOST_PUBLIC_METHODS:
        return {}
    return {"too-many-public-methods": "The design gives each method."}
