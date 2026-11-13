"""Write the files of one module: its service, subscriber, domain classes, ports and errors.

Each module gets five files. service.py holds the service class, whose public methods are
exactly the module's operations of the catalog (S1 of D-1061); the class diagram's other
methods of the service are its internal steps, which only the service calls, so their names
start with an underscore. subscriber.py holds the class that reacts to records (D-1056).
domain.py holds the entities, values and other classes of the class diagram; ports.py holds
a protocol for each outside service (C12 of D-1066); errors.py holds the exceptions that
the module's contracts name.
"""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from typing import Final

from tools.skeletons.design import DesignClass, Method, ModuleDesign
from tools.skeletons.members import (
    Form,
    Signature,
    class_text,
    crowded,
    helper_doc,
    kinds_text,
    method_signature,
    methods_of,
    operation_doc,
    operation_signature,
    render_method,
)
from tools.skeletons.placement import Placement, design_type, module_opaque_of, parameter
from tools.skeletons.prose import Doc, cited, clean, listed, module_doc, spaced
from tools.skeletons.source import SourceFile, Symbol, class_header
from tools.skeletons.types import TypeExpr

_OPERATION_REASON: Final = "The catalog fixes this operation's parameters (S1 of D-1061)."
_METHOD_REASON: Final = "The class diagram fixes this method's parameters."
# The modules whose names read as common nouns take an article in a sentence.
_TITLES: Final = {"Desktop shell": "the Desktop shell", "Field register": "the Field register"}


class ModuleWriter:
    """Writes the five files of one module."""

    def __init__(self, placement: Placement, module: ModuleDesign) -> None:
        """Keep the placement and the module.

        Args:
            placement: The homes of all types.
            module: The module to write.
        """
        self.placement = placement
        self.module = module
        self.design = placement.design
        self.names = placement.module_names[module.package]
        self.title = _TITLES.get(module.name, module.name)

    def _source(self, file: str) -> SourceFile:
        source = SourceFile(
            module=f"pacha.{self.module.package}.{file}",
            resolve=self.placement.resolver(self.module.package),
        )
        source.local = {name for name, home in self.names.items() if home == file}
        return source

    def _classes(self, file: str) -> list[DesignClass]:
        return [c for c in self.module.classes if self.names.get(c.name) == file]

    def files(self) -> Iterator[tuple[str, str]]:
        """Write every file of the module.

        Yields:
            Each file's path below the module's package and its text.
        """
        yield "service.py", self.service()
        yield "subscriber.py", self.subscriber()
        yield "domain.py", self.domain()
        yield "ports.py", self.ports()
        yield "errors.py", self.errors()

    def service(self) -> str:
        """Write the service class with one public method per operation.

        Returns:
            The file's text.
        """
        module = self.module
        source = self._source("service")
        design_class = next(c for c in module.classes if c.name == module.service)
        operations = set(module.operations)
        doc = Doc(
            f"Runs the {len(module.operations)} operations of the catalog that {self.title} owns.",
        )
        doc.paragraph(
            "Each public method is one operation of the operations catalog, with the "
            "catalog's signature and the design contract in its docstring; the local API "
            "gives each operation an address of its own (S1 of D-1061). The private methods "
            "are the internal steps that the class diagram gives this class, and only this "
            "class calls them.",
        )
        blocks = [class_header(module.service, [], doc, crowded(len(module.operations)))]
        source.catalog_first = True
        for name in module.operations:
            operation = self.design.operations[name]
            blocks.append(
                render_method(
                    source,
                    operation_signature(operation),
                    operation_doc(operation, self.design.contracts[name]),
                    form=Form.BODY,
                    reason=_OPERATION_REASON,
                ),
            )
        source.catalog_first = False
        for method in design_class.methods:
            if method.name in operations:
                continue
            blocks.append(
                render_method(
                    source,
                    method_signature(method, f"_{method.name}"),
                    helper_doc(method),
                    form=Form.BODY,
                    reason=_METHOD_REASON,
                ),
            )
        text = module_doc(
            f"The operations of {self.title}, one method of {module.service} each.",
            "Each operation keeps the catalog's name and signature, and its docstring states "
            "its design contract: the preconditions, the postconditions and the exceptions, "
            "each with the use-case steps and decisions behind it. A body raises "
            "NotImplementedError until the task that builds the operation fills it (D-1114).",
        )
        return source.finish(text, ["\n\n".join(blocks)])

    def subscriber(self) -> str:
        """Write the class that reacts to the records the module subscribes to.

        Returns:
            The file's text.
        """
        source = self._source("subscriber")
        found = self._classes("subscriber")
        blocks: list[str] = []
        for design_class in found:
            doc = Doc(f"Reacts to the records that {self.title} subscribes to (D-1056).")
            doc.paragraph(
                "The subscriber keeps its checkpoint, the arrival position of the last record "
                "it handled, in the module's own file. It catches up from the record files at "
                "every start and handles a record twice without effect (C52 of D-1079, "
                "D-1091). It keeps one adapter per old version of each record type that the "
                "module owns (D-1093).",
            )
            blocks.append(self._class_body(source, design_class, doc, [], dataclass=False))
            source.bound.add(design_class.name)
        text = module_doc(
            f"The subscriber of {self.title}, which reacts to records (D-1056).",
            "The records come from the other modules and from the other computers alike.",
        )
        return source.finish(text, blocks)

    def domain(self) -> str:
        """Write the entities, values and other classes of the module's class diagram.

        Returns:
            The file's text.
        """
        module = self.module
        source = self._source("domain")
        blocks: list[str] = []
        base = source.library("dataclass")
        for name, users in sorted(module_opaque_of(self.placement, module.package).items()):
            doc = Doc("The class diagrams name this type without its fields.")
            doc.paragraph(
                f"{users_sentence(users)} The task that first needs its fields gives them.",
            )
            blocks.append(f"@{base}(frozen=True, slots=True)\n{class_header(name, [], doc)}")
            source.bound.add(name)
        for design_class in self._ordered(self._classes("domain")):
            parent = module.parents.get(design_class.name)
            children = [c for c, p in module.parents.items() if p == design_class.name]
            doc = Doc(class_text(design_class, self.design.concepts, self.design.glossary))
            doc.paragraph(
                kinds_text(
                    design_class.name,
                    children,
                    parent,
                    abstract=design_class.abstract,
                    changed=self._changed(design_class),
                ),
            )
            bases = [source.annotation(design_type(parent))] if parent else []
            value = design_class.stereotype == "value"
            blocks.append(self._class_body(source, design_class, doc, bases, dataclass=value))
            source.bound.add(design_class.name)
        text = module_doc(
            f"The domain classes of {self.title}: its entities, values and other classes.",
            "Each class keeps the attributes and the method signatures of the class diagram. "
            "A value is a frozen data class (C8 of D-1066), and a kind of a general class "
            "inherits from it, since it can replace the general class everywhere (C11 of "
            "D-1066). A method's body raises NotImplementedError until the task that needs it "
            "fills it (D-1114).",
        )
        return source.finish(text, blocks)

    def _ordered(self, classes: list[DesignClass]) -> list[DesignClass]:
        """Put each general class before its kinds, since Python needs a base class first."""
        by_name = {c.name: c for c in classes}
        placed: list[DesignClass] = []

        def visit(design_class: DesignClass) -> None:
            if design_class in placed:
                return
            parent = self.module.parents.get(design_class.name)
            if parent in by_name:
                visit(by_name[parent])
            placed.append(design_class)

        for design_class in classes:
            visit(design_class)
        return placed

    def _inherited(self, name: str) -> dict[str, Method]:
        """Collect the methods of a class's general classes, the nearest first."""
        found: dict[str, Method] = {}
        by_name = {c.name: c for c in self.module.classes}
        parent = self.module.parents.get(name)
        while parent is not None and parent in by_name:
            for method in by_name[parent].methods:
                found.setdefault(method.name, method)
            parent = self.module.parents.get(parent)
        return found

    def _changed(self, design_class: DesignClass) -> list[str]:
        """Name the methods to which a kind gives another signature than its general class."""
        inherited = self._inherited(design_class.name)
        changed: list[str] = []
        for method in design_class.methods:
            other = inherited.get(method.name)
            if other is not None:
                signature = self._overriding(method_signature(method), other, method)
                if signature.override or signature.checks:
                    changed.append(method.name)
        return changed

    def _overriding(self, signature: Signature, general: Method, specific: Method) -> Signature:
        """Mark a method that replaces its general class's method with another signature.

        mypy accepts the same types of parameters in the same order, whatever their names,
        and a result of the same type or of one of its kinds. Pylint refuses another number
        of parameters, and another name for one of them.
        """
        old = [parameter(text) for text in general.params]
        new = [parameter(text) for text in specific.params]
        wanted, given = design_type(general.returns), design_type(specific.returns)
        while given != wanted and given.name in self.module.parents:
            given = TypeExpr(self.module.parents[given.name])
        types_differ = [p[1:] for p in old] != [p[1:] for p in new]
        checks: tuple[str, ...] = ()
        if len(old) != len(new):
            checks = ("arguments-differ",)
        elif [p[0] for p in old] != [p[0] for p in new]:
            checks = ("arguments-renamed",)
        return replace(signature, override=types_differ or given != wanted, checks=checks)

    def _attributes(
        self, source: SourceFile, design_class: DesignClass, *, frozen: bool
    ) -> list[str]:
        """Write a class's attributes, then the attributes that keep its links to other modules.

        A name that the class also gives a method stays a method, as Python keeps one of the two.
        """
        lines: list[str] = []
        methods = {method.name for method in design_class.methods}
        for attribute in design_class.attributes:
            if attribute.name not in methods:
                expr = design_type(attribute.type, frozen=frozen)
                lines.append(f"    {attribute.name}: {source.annotation(expr)}")
        known = {attribute.name for attribute in design_class.attributes} | methods
        for link in self.module.foreign.get(design_class.name, ()):
            name, expr, _ = parameter(link)
            if name not in known:
                lines.append(f"    {name}: {source.annotation(expr)}")
        return lines

    def _methods(self, source: SourceFile, design_class: DesignClass) -> list[str]:
        """Write a class's methods; a method that creates the object is a class method."""
        methods: list[str] = []
        inherited = self._inherited(design_class.name)
        for method in design_class.methods:
            signature = method_signature(method)
            other = inherited.get(method.name)
            if other is not None:
                signature = self._overriding(signature, other, method)
            create = method.kind == "create"
            if create and signature.returns.name == design_class.name:
                signature = replace(signature, returns=TypeExpr("Self"))
            methods.append(
                render_method(
                    source,
                    signature,
                    helper_doc(method),
                    form=Form.CLASS if create else Form.BODY,
                    reason=_METHOD_REASON,
                ),
            )
        return methods

    def _class_body(
        self,
        source: SourceFile,
        design_class: DesignClass,
        doc: Doc,
        bases: list[str],
        *,
        dataclass: bool,
    ) -> str:
        public = sum(1 for method in design_class.methods if not method.name.startswith("_"))
        checks = dict(crowded(public))
        if self.module.parents.get(design_class.name) and self._inherited(design_class.name):
            checks["abstract-method"] = "Its inherited bodies are skeletons."
        header = class_header(design_class.name, bases, doc, checks)
        if dataclass:
            header = f"@{source.library('dataclass')}(frozen=True, slots=True)\n{header}"
        lines = self._attributes(source, design_class, frozen=dataclass)
        parts = [header, "\n".join(lines)] if lines else [header]
        return "\n\n".join(parts + self._methods(source, design_class))

    def ports(self) -> str:
        """Write a protocol for each outside service that the module uses (C12 of D-1066).

        Returns:
            The file's text.
        """
        source = self._source("ports")
        blocks: list[str] = []
        for design_class in self._classes("ports"):
            subject = spaced(design_class.name.removesuffix("Port"))
            doc = Doc(f"Hides the {subject} behind a protocol, so a test plugs in a fake.")
            rule = clean(design_class.source.get("rule", ""))
            doc.paragraph(f"Design source: {rule}." if rule else "")
            methods = methods_of(source, design_class, form=Form.PROTOCOL, reason=_METHOD_REASON)
            header = class_header(design_class.name, [source.library("Protocol")], doc)
            blocks.append("\n\n".join([header, *methods]))
            source.bound.add(design_class.name)
        text = module_doc(
            f"The ports of {self.title}: a protocol for each outside service it uses.",
            "A test plugs a fake in behind each protocol, and an adapter serves it in PACHA "
            "(C12 of D-1066).",
        )
        return source.finish(text, blocks)

    def errors(self) -> str:
        """Write the exceptions that the module's contracts name.

        Returns:
            The file's text.
        """
        source = self._source("errors")
        base = source.name(self.placement.kernel_symbol("ContractError") or _contract_error())
        blocks = []
        for kind in self.module.exceptions:
            doc = Doc(cited(kind.meaning, kind.source))
            blocks.append(class_header(kind.name, [base], doc))
        text = module_doc(
            f"The exceptions that the contracts of {self.title} name.",
            "Each exception keeps the contract's name, which the local API sends to the "
            "window with its status code.",
        )
        return source.finish(text, blocks)


def users_sentence(users: Iterable[str]) -> str:
    """Name the classes that use a type, with the verb in the number that they need.

    Args:
        users: The names of the classes, in any order.

    Returns:
        One sentence, such as «BackgroundTask uses it.» or «Card and Medium use it.».
    """
    names = sorted(users)
    return f"{listed(names)} {'uses' if len(names) == 1 else 'use'} it."


def _contract_error() -> Symbol:
    return Symbol("pacha.shared_kernel.errors", "ContractError")
