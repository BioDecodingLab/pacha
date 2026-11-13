"""Build the text of one generated Python file, with the imports that its names need.

A generated file names types from several places: its own classes, the shared kernel and
the standard library. The file writes every outside name through a placeholder, and only
when the whole file is known does it choose how to import each name. A name that two places
share, such as the DTO ``Answer`` and Annotation's class ``Answer``, then gets the name of
its module in front, ``dtos.Answer``, while every other name stays bare.
"""

import builtins
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final

from tools.skeletons.prose import Doc
from tools.skeletons.types import TypeExpr, render


@dataclass(frozen=True, slots=True, order=True)
class Symbol:
    """A name and the module that defines it.

    Attributes:
        module: The module's dotted path, such as ``pacha.shared_kernel.dtos``.
        name: The name inside the module.
    """

    module: str
    name: str


# The names of the standard library and of Pydantic that the generated files use.
LIBRARY: Final[Mapping[str, Symbol]] = {
    "BaseModel": Symbol("pydantic", "BaseModel"),
    "ConfigDict": Symbol("pydantic", "ConfigDict"),
    "Mapping": Symbol("collections.abc", "Mapping"),
    "NewType": Symbol("typing", "NewType"),
    "Path": Symbol("pathlib", "Path"),
    "Protocol": Symbol("typing", "Protocol"),
    "Self": Symbol("typing", "Self"),
    "StrEnum": Symbol("enum", "StrEnum"),
    "UUID": Symbol("uuid", "UUID"),
    "dataclass": Symbol("dataclasses", "dataclass"),
    "date": Symbol("datetime", "date"),
    "datetime": Symbol("datetime", "datetime"),
    "time": Symbol("datetime", "time"),
    "timedelta": Symbol("datetime", "timedelta"),
}
# The module datetime comes in as dt, because a field may bear the name of a type, such as
# a DTO's field «date», and a bare type name in a later annotation would then name the field.
_DATETIME: Final = "datetime"

# Pylint's check of similar lines finds the same body in every skeleton, and its limit of
# 1,000 lines meets the files that hold a whole class diagram.
_SAME_BODIES: Final = (
    "# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it."
)
_LONG: Final = (
    "# pylint: disable=too-many-lines  # The generator writes every item of the design here."
)
_LONG_FILE: Final = 900
_MARK: Final = "\x00"
_SPLIT: Final = "\x01"


@dataclass
class SourceFile:
    """The text of one generated file and the outside names it uses.

    Attributes:
        module: The dotted path of the file's module.
        resolve: Finds where a type name lives, given the name and the file asking.
        local: The classes that the file defines; they take a bare name.
        bound: The classes already defined at the point the file has reached; a name of the
            file that is not bound yet appears in quotes, because Python evaluates each
            annotation when it reads it.
        used: The outside names that the file uses.
        catalog_first: Whether a name refers first to the catalog's types of the kernel, as
            in the signature of an operation.
    """

    module: str
    resolve: Callable[[str, "SourceFile"], Symbol]
    local: set[str] = field(default_factory=set)
    bound: set[str] = field(default_factory=set)
    used: set[Symbol] = field(default_factory=set)
    catalog_first: bool = False

    def name(self, symbol: Symbol) -> str:
        """Give the placeholder of an outside name, or the bare name of a local one.

        Args:
            symbol: The name and its module.

        Returns:
            The text to write where the name goes.
        """
        if symbol.module == self.module:
            return symbol.name
        self.used.add(symbol)
        return f"{_MARK}{symbol.module}{_SPLIT}{symbol.name}{_MARK}"

    def library(self, name: str) -> str:
        """Give the text of a name of the standard library or of Pydantic.

        Args:
            name: The name, such as ``dataclass``.

        Returns:
            The text to write where the name goes.
        """
        return self.name(LIBRARY[name])

    def annotation(self, expr: TypeExpr) -> str:
        """Write a type as an annotation of this file.

        Args:
            expr: The type, already normalised.

        Returns:
            The annotation, in quotes when it names a class of this file not yet defined.
        """
        unbound: list[str] = []

        def reference(name: str) -> str:
            symbol = self.resolve(name, self)
            if symbol.module == self.module and name not in self.bound:
                unbound.append(name)
            return self.name(symbol)

        text = render(expr, reference)
        return f'"{text}"' if unbound else text

    def _imports(self) -> tuple[list[str], dict[Symbol, str]]:
        """Choose the import lines and the text of each outside name the file uses.

        A name stays bare unless the file defines it too, two modules share it or Python has
        a built-in of that name; such a name gets its module's name in front.
        """
        by_name: dict[str, set[str]] = {}
        for symbol in self.used:
            by_name.setdefault(symbol.name, set()).add(symbol.module)
        bare: dict[str, list[str]] = {}
        whole: set[str] = set()
        texts: dict[Symbol, str] = {}
        for symbol in sorted(self.used):
            if symbol.module == _DATETIME:
                whole.add("import datetime as dt")
                texts[symbol] = f"dt.{symbol.name}"
            elif (
                symbol.name in self.local
                or len(by_name[symbol.name]) > 1
                or symbol.name in dir(builtins)
            ):
                parent, _, last = symbol.module.rpartition(".")
                whole.add(f"from {parent} import {last}" if parent else f"import {last}")
                texts[symbol] = f"{last}.{symbol.name}"
            else:
                bare.setdefault(symbol.module, []).append(symbol.name)
                texts[symbol] = symbol.name
        lines = whole | {f"from {module} import {', '.join(n)}" for module, n in bare.items()}
        return sorted(lines), texts

    def finish(self, docstring: str, body: Iterable[str], header: Iterable[str] = ()) -> str:
        """Write the whole file: its docstring, its header lines, its imports and its body.

        Args:
            docstring: The module's docstring, quotes included.
            body: The blocks of code after the imports.
            header: Lines, such as a pylint switch, between the docstring and the imports.

        Returns:
            The file's text.
        """
        imports, texts = self._imports()
        text = "\n\n\n".join(block.strip("\n") for block in body)
        for symbol, written in texts.items():
            text = text.replace(f"{_MARK}{symbol.module}{_SPLIT}{symbol.name}{_MARK}", written)
        lines = list(header)
        if "raise NotImplementedError" in text:
            lines.append(_SAME_BODIES)
        if text.count("\n") > _LONG_FILE:
            lines.append(_LONG)
        parts = [docstring, "\n".join(lines), "\n".join(imports), text]
        return "\n\n".join(part for part in parts if part) + "\n"


def class_header(
    name: str,
    bases: Iterable[str],
    doc: Doc,
    checks: Mapping[str, str] | None = None,
) -> str:
    """Write the first lines of a class: its statement and its docstring.

    A class that bears the name of a Python built-in, such as the catalog's ImportWarning,
    keeps the design's name, and its statement says so to Ruff and Pylint. Any other check
    that the statement silences comes with its reason.

    Args:
        name: The class's name.
        bases: The texts of its base classes.
        doc: Its docstring.
        checks: The checks of Pylint to silence on the class, each with its reason.

    Returns:
        The lines.
    """
    written = ", ".join(bases)
    statement = f"class {name}({written}):" if written else f"class {name}:"
    silenced = dict(checks or {})
    if name in dir(builtins):
        statement += "  # noqa: A001 -- the design names this class."
        silenced["redefined-builtin"] = "The design names this class."
    if silenced:
        # Pylint applies disable-next to the class's own line, which keeps that line short.
        reasons = " ".join(dict.fromkeys(silenced.values()))
        statement = f"# pylint: disable-next={','.join(silenced)}  # {reasons}\n{statement}"
    return f"{statement}\n{doc.render(4)}"
