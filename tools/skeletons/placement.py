"""Decide which file holds each type, so every name has one home.

The shared kernel holds what crosses module boundaries: the catalog's identifiers,
enumerations and DTOs, the record envelope, the views and the data structures the views
return (D-1038, D-1050). A module holds its own classes. A type that the design names
without defining it goes to the kernel when the kernel or two modules use it, and to its one
module otherwise.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final

from tools.skeletons.design import Design, DesignClass, ModuleDesign
from tools.skeletons.source import LIBRARY, SourceFile, Symbol
from tools.skeletons.types import TypeExpr, names_in, normalise, parse_type

KERNEL: Final = "pacha.shared_kernel"

# The values that the conceptual model defines as primitives with a rule (Object-Oriented Analysis
# and Design for Information Systems, §8.2.5), plus the interval and the arrival key, which
# kernel.py writes by hand.
HANDWRITTEN_VALUES: Final = frozenset(
    {"ArrivalKey", "Estimate", "Extent", "Fingerprint", "Interval", "MultilingualText"}
    | {"Schedule"},
)
# The record envelope and its verdict (D-580, D-370).
RECORD_TYPES: Final = frozenset({"Record", "Verdict"})
KERNEL_SERVICES: Final = frozenset({"RecordOutbox", "TrustedClock"})
# A name that ends in Id is an identifier, even where the catalog lacks it (C7 of D-1066).
_IDENTIFIER: Final = re.compile(r"^[A-Z][A-Za-z0-9]*Id$")


def design_type(text: str, *, frozen: bool = False) -> TypeExpr:
    """Read and normalise one type of a design file.

    Args:
        text: The type as the design file writes it.
        frozen: Whether the type belongs to a frozen value.

    Returns:
        The type that the code writes.
    """
    return normalise(parse_type(text), frozen=frozen)


def parameter(text: str) -> tuple[str, TypeExpr, bool]:
    """Read one parameter of a class diagram's method, such as ``*records: Record``.

    Args:
        text: The parameter as the class diagram writes it.

    Returns:
        Its name, its type and whether it collects any number of arguments.
    """
    name, _, written = text.partition(":")
    return name.strip().lstrip("*"), design_type(written), name.strip().startswith("*")


def _class_names(design_class: DesignClass, kept_as: Iterable[str] = ()) -> set[str]:
    found: set[str] = set()
    for attribute in design_class.attributes:
        found |= names_in(design_type(attribute.type))
    for link in kept_as:
        found |= names_in(parameter(link)[1])
    for method in design_class.methods:
        for text in method.params:
            found |= names_in(parameter(text)[1])
        found |= names_in(design_type(method.returns))
    return found


def _attribute_names(design_class: DesignClass, kept_as: Iterable[str]) -> set[str]:
    found: set[str] = set()
    for attribute in design_class.attributes:
        found |= names_in(design_type(attribute.type))
    for link in kept_as:
        found |= names_in(parameter(link)[1])
    return found


def module_file(design_class: DesignClass, module: ModuleDesign) -> str:
    """Give the file of a module that holds one of its classes.

    Args:
        design_class: The class.
        module: The module that owns it.

    Returns:
        The file's name without its suffix.
    """
    if design_class.name == module.service:
        return "service"
    if design_class.name == f"{module.service.removesuffix('Service')}Subscriber":
        return "subscriber"
    if design_class.stereotype == "port":
        return "ports"
    return "domain"


@dataclass
class Placement:
    """The home of every type that the generated files name.

    Attributes:
        design: The merged design.
        catalog: The catalog's identifiers, enumerations and DTOs, by the kernel file that
            holds each.
        kernel: The kernel's other names, by the kernel file that holds each.
        reads: The module classes whose data the views return, by name, with their owner.
        kernel_opaque: The types that the design names without fields and the kernel holds.
        module_opaque: The same types held by one module, by module package.
        module_names: Each module's own names, by package, with the file of each.
    """

    design: Design
    catalog: dict[str, str] = field(default_factory=dict)
    kernel: dict[str, str] = field(default_factory=dict)
    reads: dict[str, tuple[DesignClass, ModuleDesign]] = field(default_factory=dict)
    kernel_opaque: set[str] = field(default_factory=set)
    module_opaque: dict[str, set[str]] = field(default_factory=dict)
    module_names: dict[str, dict[str, str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Place every type: first the kernel's own, then by the closure of their uses."""
        self._place_own_names()
        pending: set[str] = set()
        for shared in self.design.shared.values():
            pending |= _class_names(shared.design)
        self._close(pending)
        uses = self._module_uses()
        self._close({name for name, users in uses.items() if self._elsewhere(name, users)})
        for name, users in uses.items():
            if self._known(name, None):
                continue
            if _IDENTIFIER.match(name):
                self.catalog[name] = "identifiers"
            elif len(users) > 1:
                self.kernel_opaque.add(name)
            else:
                self.module_opaque.setdefault(next(iter(users)), set()).add(name)
        self.kernel.update(dict.fromkeys(self.reads, "views"))
        self.kernel.update(dict.fromkeys(self.kernel_opaque, "values"))
        for package, names in self.module_opaque.items():
            self.module_names[package].update(dict.fromkeys(names, "domain"))

    def _place_own_names(self) -> None:
        """Place the catalog's types, the kernel's own classes and each module's classes."""
        design = self.design
        self.catalog.update(dict.fromkeys((i.name for i in design.identifiers), "identifiers"))
        self.catalog.update(dict.fromkeys((e.name for e in design.enumerations), "enumerations"))
        self.catalog.update(dict.fromkeys((d.name for d in design.dtos), "dtos"))
        self.kernel.update({"FrozenModel": "frozen", "ContractError": "errors"})
        self.kernel.update(dict.fromkeys(HANDWRITTEN_VALUES, "values"))
        self.kernel.update(dict.fromkeys(RECORD_TYPES, "records"))
        self.kernel.update(dict.fromkeys(KERNEL_SERVICES, "services"))
        handwritten = KERNEL_SERVICES | RECORD_TYPES | HANDWRITTEN_VALUES
        views = [name for name in design.shared if name not in handwritten]
        self.kernel.update(dict.fromkeys(views, "views"))
        for module in design.modules:
            names = {c.name: module_file(c, module) for c in module.classes}
            names.update(dict.fromkeys((kind.name for kind in module.exceptions), "errors"))
            self.module_names[module.package] = names

    def _module_uses(self) -> dict[str, set[str]]:
        """List the types that the modules name and nobody has placed, with their users."""
        uses: dict[str, set[str]] = {}
        for module in self.design.modules:
            for design_class in module.classes:
                kept = module.foreign.get(design_class.name, ())
                for name in _class_names(design_class, kept):
                    if not self._known(name, module.package):
                        uses.setdefault(name, set()).add(module.package)
        return uses

    def _elsewhere(self, name: str, users: set[str]) -> bool:
        """Tell whether a module names a class that another module owns."""
        owner = self.design.owners.get(name)
        return owner is not None and owner.package not in users

    def _known(self, name: str, package: str | None) -> bool:
        return (
            name in LIBRARY
            or name in self.catalog
            or name in self.kernel
            or name in self.reads
            or name in self.kernel_opaque
            or (package is not None and name in self.module_names[package])
        )

    def _close(self, pending: set[str]) -> None:
        """Add to the kernel each class that a kernel class names, and what that class names."""
        while pending:
            name = pending.pop()
            if self._known(name, None):
                continue
            owner = self.design.owners.get(name)
            if owner is None and _IDENTIFIER.match(name):
                self.catalog[name] = "identifiers"
                continue
            if owner is None:
                self.kernel_opaque.add(name)
                continue
            found = next(c for c in owner.classes if c.name == name)
            self.reads[name] = (found, owner)
            pending |= _attribute_names(found, owner.foreign.get(name, ()))

    def defined_in(self, file: str) -> set[str]:
        """List the names that one file of the kernel defines.

        Args:
            file: The file's name without its suffix, such as ``dtos``.

        Returns:
            The names.
        """
        homes = (*self.catalog.items(), *self.kernel.items())
        return {name for name, home in homes if home == file}

    def kernel_symbol(self, name: str) -> Symbol | None:
        """Give the symbol of a name of the library or of the kernel, the catalog's first.

        Args:
            name: A type name.

        Returns:
            The symbol, or None when neither holds the name.
        """
        return LIBRARY.get(name) or self.catalog_symbol(name) or self.other_symbol(name)

    def catalog_symbol(self, name: str) -> Symbol | None:
        """Give the symbol of an identifier, enumeration or DTO of the catalog.

        Args:
            name: A type name.

        Returns:
            The symbol, or None when the catalog lacks the name.
        """
        home = self.catalog.get(name)
        return Symbol(f"{KERNEL}.{home}", name) if home else None

    def other_symbol(self, name: str) -> Symbol | None:
        """Give the symbol of a kernel name that is not the catalog's.

        Args:
            name: A type name.

        Returns:
            The symbol, or None when the kernel lacks the name.
        """
        home = self.kernel.get(name)
        return Symbol(f"{KERNEL}.{home}", name) if home else None

    def resolver(self, package: str | None) -> "Resolver":
        """Make the resolver of the files of one module, or of the kernel when package is None.

        Args:
            package: The module's package, or None for the kernel.

        Returns:
            The resolver.
        """
        return Resolver(self, package)


@dataclass(frozen=True, slots=True)
class Resolver:
    """Finds the home of a type name for the files of one module or of the kernel.

    A name that is both a DTO and a view, such as MediaView, names the DTO in a type, since
    a view returns rows and never itself. A module's own class wins over the kernel, except
    in the signature of an operation, whose types come from the catalog (S1 of D-1061).

    Attributes:
        placement: The homes of all types.
        package: The module's package, or None for the kernel.
    """

    placement: Placement
    package: str | None

    def __call__(self, name: str, source: SourceFile) -> Symbol:
        """Give the home of a name.

        Args:
            name: The type name.
            source: The file that asks; its flag catalog_first prefers the catalog.

        Returns:
            The symbol.

        Raises:
            KeyError: No file holds the name.
        """
        placement = self.placement
        catalog = placement.catalog_symbol(name)
        other = placement.other_symbol(name)
        local = None
        if self.package is not None:
            home = placement.module_names[self.package].get(name)
            local = Symbol(f"pacha.{self.package}.{home}", name) if home else None
        if self.package is None:
            order: tuple[Symbol | None, ...] = (catalog, other)
        elif source.catalog_first:
            order = (catalog, local, other)
        else:
            order = (local, catalog, other)
        found = LIBRARY.get(name) or next((symbol for symbol in order if symbol), None)
        if found is None:
            message = f"no file holds the type {name} named in {source.module}"
            raise KeyError(message)
        return found


def module_opaque_of(placement: Placement, package: str) -> Mapping[str, set[str]]:
    """List the opaque types of a module with the classes that name each.

    Args:
        placement: The homes of all types.
        package: The module's package.

    Returns:
        The classes that name each opaque type, by type.
    """
    names = placement.module_opaque.get(package, set())
    module = next(m for m in placement.design.modules if m.package == package)
    users: dict[str, set[str]] = {name: set() for name in names}
    for design_class in module.classes:
        kept = module.foreign.get(design_class.name, ())
        for name in _class_names(design_class, kept) & names:
            users[name].add(design_class.name)
    return users
