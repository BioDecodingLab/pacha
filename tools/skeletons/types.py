"""Parse the type expressions of the design files and write them as Python annotations.

The design files write types as Python does, such as ``Optional[list[MediaId]]``, with a few
names of the conceptual model, such as ``DateTime`` and ``Duration``. The parser turns a
type into a tree; the tree then becomes an annotation in which each name of PACHA's own
types goes through a callback, so the file that holds the annotation decides how to import
the name.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class TypeExpr:
    """One type: a name with its type arguments, such as ``list[MediaId]``.

    Attributes:
        name: The type's name; UNION marks a union of the arguments.
        args: The type arguments, empty for a plain name.
    """

    name: str
    args: tuple["TypeExpr", ...] = ()


UNION: Final = "|"
NONE: Final = TypeExpr("None")
ELLIPSIS: Final = TypeExpr("...")

# The conceptual model names its primitive types as its book does (Object-Oriented Analysis and
# Design for Information Systems, §8.2.5), and Python has its own name for each.
_MODEL_NAMES: Final = {
    "Boolean": "bool",
    "Date": "date",
    "DateTime": "datetime",
    "Duration": "timedelta",
    "Integer": "int",
    "Real": "float",
    "String": "str",
    "Tuple": "tuple",
}

# A container whose items the design leaves unsaid holds objects of any type.
_UNSAID_ITEMS: Final = {
    "tuple": (TypeExpr("object"), TypeExpr("...")),
    "list": (TypeExpr("object"),),
    "set": (TypeExpr("object"),),
    "frozenset": (TypeExpr("object"),),
    "dict": (TypeExpr("str"), TypeExpr("object")),
}

# Names that need no import, because Python always knows them.
BUILTIN_NAMES: Final = frozenset(
    {"None", "...", "bool", "bytes", "dict", "float", "frozenset", "int", "list"}
    | {"object", "set", "str", "tuple"},
)

_TOKEN: Final = re.compile(r"\s*(\.\.\.|[A-Za-z_][A-Za-z0-9_]*|[\[\],|*])")


def _tokens(text: str) -> Iterator[str]:
    position = 0
    text = text.strip()
    while position < len(text):
        found = _TOKEN.match(text, position)
        if found is None:
            message = f"cannot read the type {text!r} at {position}"
            raise ValueError(message)
        yield found.group(1)
        position = found.end()


class _Parser:
    """Reads one type expression by recursive descent over its tokens."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._tokens = list(_tokens(text))
        self._at = 0

    def parse(self) -> TypeExpr:
        """Read the whole text as one type, and refuse any token left over.

        Returns:
            The type as a tree.

        Raises:
            ValueError: A token follows the type.
        """
        found = self._union()
        if self._at != len(self._tokens):
            message = f"unexpected {self._tokens[self._at]!r} in the type {self._text!r}"
            raise ValueError(message)
        return found

    def _peek(self) -> str | None:
        return self._tokens[self._at] if self._at < len(self._tokens) else None

    def _take(self) -> str:
        token = self._peek()
        if token is None:
            message = f"the type {self._text!r} ends too early"
            raise ValueError(message)
        self._at += 1
        return token

    def _union(self) -> TypeExpr:
        options = [self._atom()]
        while self._peek() == UNION:
            self._take()
            options.append(self._atom())
        return options[0] if len(options) == 1 else TypeExpr(UNION, tuple(options))

    def _atom(self) -> TypeExpr:
        name = self._take()
        if self._peek() != "[":
            return TypeExpr(name)
        self._take()
        args = [self._union()]
        while self._peek() == ",":
            self._take()
            args.append(self._union())
        if self._take() != "]":
            message = f"a bracket is missing in the type {self._text!r}"
            raise ValueError(message)
        return TypeExpr(name, tuple(args))


def parse_type(text: str) -> TypeExpr:
    """Read one type expression of a design file.

    Args:
        text: The type as the design file writes it, such as ``Optional[MediaId]``.

    Returns:
        The type as a tree.

    Raises:
        ValueError: The text is no type expression.
    """
    return _Parser(text).parse()


def _union(options: tuple[TypeExpr, ...]) -> TypeExpr:
    """Flatten a union, drop repeated options and put None last, as Python writes unions."""
    flat: list[TypeExpr] = []
    for option in options:
        for part in option.args if option.name == UNION else (option,):
            if part not in flat:
                flat.append(part)
    if NONE in flat:
        flat.remove(NONE)
        flat.append(NONE)
    return flat[0] if len(flat) == 1 else TypeExpr(UNION, tuple(flat))


def normalise(expr: TypeExpr, *, frozen: bool) -> TypeExpr:
    """Turn a design type into the type that the code writes.

    ``Optional[X]`` becomes ``X | None``, and each name of the conceptual model becomes its
    Python name. An interval without an argument is an interval of instants, as the model
    types every period ``Interval<DateTime>``, and a container without arguments holds
    objects of any type. Inside a frozen value, a list becomes a tuple and a set a
    frozenset, so the value stays immutable and hashable (C8 of D-1066).

    Args:
        expr: The type as the design file writes it.
        frozen: Whether the type belongs to a frozen value.

    Returns:
        The type that the code writes.
    """
    if expr.name == "Optional":
        return _union((normalise(expr.args[0], frozen=frozen), NONE))
    args = tuple(normalise(arg, frozen=frozen) for arg in expr.args)
    if expr.name == UNION:
        return _union(args)
    name = _MODEL_NAMES.get(expr.name, expr.name)
    if name == "Interval" and not args:
        args = (TypeExpr("datetime"),)
    if not args and name in _UNSAID_ITEMS:
        args = _UNSAID_ITEMS[name]
    if frozen and name == "list":
        return TypeExpr("tuple", (*args, ELLIPSIS))
    if frozen and name == "set":
        return TypeExpr("frozenset", args)
    return TypeExpr(name, args)


def names_in(expr: TypeExpr) -> set[str]:
    """List the names in a type that need an import or a definition.

    Args:
        expr: The type.

    Returns:
        The names, without Python's built-in ones.
    """
    found = set() if expr.name in BUILTIN_NAMES or expr.name == UNION else {expr.name}
    for arg in expr.args:
        found |= names_in(arg)
    return found


def render(expr: TypeExpr, reference: Callable[[str], str]) -> str:
    """Write a type as a Python annotation.

    Args:
        expr: The type.
        reference: Gives the text that names one of PACHA's types in the file being written.

    Returns:
        The annotation's text.
    """
    if expr.name == UNION:
        return " | ".join(render(option, reference) for option in expr.args)
    head = expr.name if expr.name in BUILTIN_NAMES else reference(expr.name)
    if not expr.args:
        return head
    return f"{head}[{', '.join(render(arg, reference) for arg in expr.args)}]"
