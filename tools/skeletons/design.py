"""Read the design files and merge them into one description of the code to write.

Each reader model keeps only the keys that the generator uses and ignores the rest, so a new
key in a design file changes nothing here. The merge follows four rules that the design
files imply:

1. Annotation's class diagram comes in two files, BC1a and BC1b, which one module merges.
2. A view, the record envelope, the outbox and the trusted clock serve every module, so the
   shared kernel holds them once (D-1038, D-1050).
3. Where two class diagrams give one view method two signatures, the signature that more
   steps call wins, and the generator reports the other.
4. The catalog's signature of an operation wins over a class diagram that differs from it,
   because the contracts and the local API follow the catalog (S1 of D-1061).

An enumeration keeps the catalog's values and gains each value that the conceptual model or a
contract adds. A parameter that a message of the sequence diagrams leaves out is marked, so
the method can give it the default that the call implies.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from tools.skeletons.types import NONE, UNION, normalise, parse_type


class _Reader(BaseModel):
    """Reads one object of a design file and ignores the keys that the generator skips."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class Operation(_Reader):
    """One operation of the operations catalog."""

    name: str
    cqs: str
    params: tuple[tuple[str, str], ...]
    returns: str
    doc: str


class Identifier(_Reader):
    """One typed identifier of the catalog."""

    name: str
    concept: str
    base: str | None = None


class Dto(_Reader):
    """One data transfer object of the catalog."""

    name: str
    fields: tuple[tuple[str, str], ...]
    doc: str


class Enumeration(_Reader):
    """One enumeration of the catalog or of the conceptual model."""

    name: str
    values: tuple[str, ...]


class _CatalogTypes(_Reader):
    ids: tuple[Identifier, ...]
    dtos: tuple[Dto, ...]
    enums: tuple[Enumeration, ...]


class _Catalog(_Reader):
    operations: tuple[Operation, ...]
    types: _CatalogTypes


class _Context(_Reader):
    id: str
    operations: tuple[str, ...]


class _Contexts(_Reader):
    contexts: tuple[_Context, ...]


class Condition(_Reader):
    """One precondition of a contract."""

    id: str
    kind: str
    param: str | None = None
    text: str
    source: tuple[str, ...] = ()


class Raised(_Reader):
    """One exception of a contract, with the condition that raises it."""

    name: str
    condition: str
    source: tuple[str, ...] = ()


class Outcome(_Reader):
    """One postcondition of a contract."""

    id: str
    text: str
    guard: str | None = None


class Effect(_Reader):
    """One effect of a contract on a service outside PACHA's own files."""

    what: str
    source: tuple[str, ...] = ()


class WrittenRecord(_Reader):
    """One kind of record that a contract writes."""

    type: str
    source: tuple[str, ...] = ()


class ResultField(_Reader):
    """One field of a query's result, with the data it comes from."""

    field: str
    origin: str = Field(alias="from")


class Result(_Reader):
    """The result of a query."""

    type: str
    fields: tuple[ResultField, ...] = ()


class Contract(_Reader):
    """The design contract of one operation."""

    op: str
    goal: str
    called_by: tuple[str, ...] = ()
    pre: tuple[Condition, ...] = ()
    exceptions: tuple[Raised, ...] = ()
    post: tuple[Outcome, ...] = ()
    outside_effects: tuple[Effect, ...] = ()
    records: tuple[WrittenRecord, ...] = ()
    arrival: str | None = None
    result: Result | None = None


class ExceptionKind(_Reader):
    """One exception that a module's contracts name, with its meaning."""

    name: str
    meaning: str
    source: tuple[str, ...] = ()


class _ContractsFile(_Reader):
    module_name: str
    service: str
    contracts: tuple[Contract, ...]
    exceptions: tuple[ExceptionKind, ...]


class Attribute(_Reader):
    """One attribute of a design class."""

    name: str
    type: str
    origin: str = Field(default="", alias="from")


class Method(_Reader):
    """One method of a design class, with the steps of the paths that call it.

    Attributes:
        omitted: The parameters that a message of the sequence diagrams leaves out; the
            loader fills them, since the class diagram does not hold them.
    """

    name: str
    kind: str
    params: tuple[str, ...]
    returns: str
    called_at: tuple[str, ...] = Field(default=(), alias="from")
    omitted: tuple[str, ...] = ()


class DesignClass(_Reader):
    """One class of a design class diagram."""

    name: str
    stereotype: str
    abstract: bool = False
    source: Mapping[str, str] = Field(default_factory=dict)
    attributes: tuple[Attribute, ...] = ()
    methods: tuple[Method, ...] = ()


class _Generalisation(_Reader):
    general: str
    specific: tuple[str, ...]


class _Foreign(_Reader):
    local: str
    kept_as: str


class _Lifeline(_Reader):
    id: str
    class_name: str = Field(alias="class")


class _Message(_Reader):
    to: str
    name: str
    args: tuple[str, ...] = ()


class _SequenceDiagram(_Reader):
    lifelines: tuple[_Lifeline, ...]
    messages: tuple[_Message, ...]


class _SequenceFile(_Reader):
    diagrams: tuple[_SequenceDiagram, ...]


@dataclass(frozen=True, slots=True)
class _Call:
    """One message of a sequence diagram: the class it reaches, the method and the arguments."""

    owner: str
    method: str
    args: tuple[str, ...]


class _DiagramFile(_Reader):
    classes: tuple[DesignClass, ...]
    generalizations: tuple[_Generalisation, ...] = ()
    foreign: tuple[_Foreign, ...] = ()


class ModelDecision(_Reader):
    """One decision that the conceptual model cites for an enumeration."""

    id: str
    what: str


class ModelEnumeration(_Reader):
    """One enumeration of the conceptual model."""

    name: str
    values: tuple[str, ...]
    decisions: tuple[ModelDecision, ...] = ()
    note: str | None = None


class Concept(_Reader):
    """One concept of the conceptual model, with its definition."""

    id: str
    name: str
    definition: str = ""


class _Primitive(_Reader):
    name: str
    structure: str


class _ConceptualModel(_Reader):
    enumerations: tuple[ModelEnumeration, ...]
    concepts: tuple[Concept, ...]
    primitives: tuple[_Primitive, ...] = ()


@dataclass(frozen=True, slots=True)
class ModuleKey:
    """Where one bounded context lives in the code and in the design files.

    Attributes:
        key: The bounded context's code, such as BC7.
        package: The package of the core that holds the module.
        files: The suffixes of the module's design files, such as BC1a and BC1b.
    """

    key: str
    package: str
    files: tuple[str, ...]


# The seven packages that the scaffold created, one per bounded context (ADR-0003, D-1039).
MODULE_KEYS: Final = (
    ModuleKey("BC1", "annotation", ("BC1a", "BC1b")),
    ModuleKey("BC2", "synchronisation", ("BC2",)),
    ModuleKey("BC3", "models", ("BC3",)),
    ModuleKey("BC4", "field_register", ("BC4",)),
    ModuleKey("BC5", "media", ("BC5",)),
    ModuleKey("BC6", "publication", ("BC6",)),
    ModuleKey("BC7", "desktop_shell", ("BC7",)),
)

# The record envelope, the outbox and the trusted clock serve every module, so the kernel
# holds them once (D-1050); every module writes its records through the outbox (D-1056).
KERNEL_CLASSES: Final = frozenset({"Record", "RecordOutbox", "TrustedClock", "Interval"})
_ATTRIBUTE: Final = re.compile(r"^[a-z_][a-z0-9_]*: [A-Za-z0-9_\[\], |]+$")


@dataclass(frozen=True, slots=True)
class Conflict:
    """Two signatures that two class diagrams give one method of a shared class.

    Attributes:
        owner: The class that holds the method.
        method: The method's name.
        kept: The signature that the generator wrote, with the files that give it.
        dropped: The signature that the generator left out, with the files that give it.
    """

    owner: str
    method: str
    kept: str
    dropped: str


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One frozen record of a module's design.
class ModuleDesign:
    """Everything that the generator writes for one module.

    Attributes:
        key: The bounded context's code, such as BC7.
        package: The package of the core that holds the module.
        name: The module's name, such as «Desktop shell».
        service: The name of the service class that holds the module's operations.
        operations: The names of the module's operations, in the catalog's order.
        exceptions: The exceptions that the module's contracts name.
        classes: The module's own design classes, merged across its design files.
        parents: The general class of each specific class.
        foreign: The attributes that keep each class's links to other modules.
    """

    key: str
    package: str
    name: str
    service: str
    operations: tuple[str, ...]
    exceptions: tuple[ExceptionKind, ...]
    classes: tuple[DesignClass, ...]
    parents: Mapping[str, str]
    foreign: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class SharedClass:
    """A class of the shared kernel, merged from the class diagrams of every module.

    Attributes:
        design: The merged class.
        readers: The names of the modules whose class diagrams list it.
    """

    design: DesignClass
    readers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One frozen record of the design files.
class Design:
    """The design files, read and merged.

    Attributes:
        operations: The operations of the catalog, by name.
        identifiers: The typed identifiers of the catalog.
        dtos: The data transfer objects of the catalog.
        enumerations: The enumerations of the catalog, then the model's that the catalog
            lacks.
        model_enumerations: The enumerations of the conceptual model, by name.
        concepts: The concepts of the conceptual model, by identifier.
        contracts: The design contract of each operation, by operation.
        modules: The seven modules.
        shared: The classes that the shared kernel holds, by name.
        owners: The module whose class diagram defines each module class, by class name.
        conflicts: The method signatures that the merge left out.
        glossary: The definitions of docs/glossary.md, by term in lower case.
        primitives: The structure of each value type of the conceptual model, by name, such
            as «frequency: CalibrationFrequency; day, hour: Integer» for Schedule.
        additions: The enumeration values that the conceptual model or a contract adds to
            the catalog's, one line each.
        omissions: The mandatory parameters that a message leaves out, one line per method.
    """

    operations: Mapping[str, Operation]
    identifiers: tuple[Identifier, ...]
    dtos: tuple[Dto, ...]
    enumerations: tuple[Enumeration, ...]
    model_enumerations: Mapping[str, ModelEnumeration]
    concepts: Mapping[str, Concept]
    contracts: Mapping[str, Contract]
    modules: tuple[ModuleDesign, ...]
    shared: Mapping[str, SharedClass]
    owners: Mapping[str, ModuleDesign]
    conflicts: tuple[Conflict, ...]
    glossary: Mapping[str, str]
    primitives: Mapping[str, str] = field(default_factory=dict)
    additions: tuple[str, ...] = ()
    omissions: tuple[str, ...] = ()


_LINK: Final = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_ASIDE: Final = re.compile(r"\s*\([^)]*\)")
_GLOSSARY_COLUMNS: Final = 4


def read_glossary(path: Path) -> dict[str, str]:
    """Read the definitions of the repository's glossary, one row per term.

    Args:
        path: The glossary page, docs/glossary.md.

    Returns:
        Each definition without its links, by term in lower case and without its aside.
    """
    found: dict[str, str] = {}
    last = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) < _GLOSSARY_COLUMNS:
            continue
        if set(cells[0]) <= {"-", ":"}:
            # The row above a table's separator is the table's heading, no term.
            found.pop(last, None)
            continue
        last = _ASIDE.sub("", cells[0]).strip().lower()
        found.setdefault(last, _LINK.sub(r"\1", cells[2]))
    return found


def _read(path: Path) -> bytes:
    return path.read_bytes()


def _signature(method: Method) -> str:
    return f"{method.name}({', '.join(method.params)}) -> {method.returns}"


def _merge_class(versions: Sequence[DesignClass]) -> DesignClass:
    """Merge one class that several diagram files list, keeping each member's first form."""
    attributes: dict[str, Attribute] = {}
    methods: dict[str, Method] = {}
    for version in versions:
        for attribute in version.attributes:
            attributes.setdefault(attribute.name, attribute)
        for method in version.methods:
            known = methods.get(method.name)
            if known is None:
                methods[method.name] = method
            elif known.params == method.params and known.returns == method.returns:
                steps = tuple(dict.fromkeys((*known.called_at, *method.called_at)))
                methods[method.name] = known.model_copy(update={"called_at": steps})
    first = versions[0]
    return first.model_copy(
        update={
            "abstract": any(version.abstract for version in versions),
            "attributes": tuple(attributes.values()),
            "methods": tuple(methods.values()),
        },
    )


def _uses(forms: Sequence[tuple[str, Method]]) -> str:
    """Write one signature with the modules whose class diagrams give it."""
    modules = ", ".join(sorted({module for module, _ in forms}))
    return f"{_signature(forms[0][1])} ({modules})"


def _choose(
    owner: str,
    by_signature: Mapping[str, list[tuple[str, Method]]],
) -> tuple[Method, list[Conflict]]:
    """Keep the signature of a method that the most steps call, and report the others."""
    ranked = sorted(
        by_signature.values(),
        key=lambda uses: (-sum(len(method.called_at) for _, method in uses), uses[0][0]),
    )
    kept = ranked[0]
    steps = tuple(dict.fromkeys(step for _, method in kept for step in method.called_at))
    chosen = kept[0][1].model_copy(update={"called_at": steps})
    conflicts = [
        Conflict(owner=owner, method=chosen.name, kept=_uses(kept), dropped=_uses(other))
        for other in ranked[1:]
    ]
    return chosen, conflicts


def _merge_shared(
    name: str,
    versions: Sequence[tuple[str, DesignClass]],
) -> tuple[SharedClass, list[Conflict]]:
    """Merge a kernel class across modules; the signature called by more steps wins."""
    forms: dict[str, dict[str, list[tuple[str, Method]]]] = {}
    attributes: dict[str, Attribute] = {}
    for module, version in versions:
        for attribute in version.attributes:
            attributes.setdefault(attribute.name, attribute)
        for method in version.methods:
            by_signature = forms.setdefault(method.name, {})
            by_signature.setdefault(_signature(method), []).append((module, method))
    methods: list[Method] = []
    conflicts: list[Conflict] = []
    for by_signature in forms.values():
        chosen, found = _choose(name, by_signature)
        methods.append(chosen)
        conflicts.extend(found)
    merged = versions[0][1].model_copy(
        update={"attributes": tuple(attributes.values()), "methods": tuple(methods)},
    )
    readers = tuple(dict.fromkeys(module for module, _ in versions))
    return SharedClass(design=merged, readers=readers), conflicts


def _module_classes(diagrams: Iterable[_DiagramFile]) -> tuple[DesignClass, ...]:
    versions: dict[str, list[DesignClass]] = {}
    for diagram in diagrams:
        for design_class in diagram.classes:
            if design_class.stereotype != "view" and design_class.name not in KERNEL_CLASSES:
                versions.setdefault(design_class.name, []).append(design_class)
    return tuple(_merge_class(found) for found in versions.values())


def _foreign(diagrams: Iterable[_DiagramFile]) -> dict[str, tuple[str, ...]]:
    """Collect the attributes that keep each class's links to classes of other modules."""
    foreign: dict[str, list[str]] = {}
    for diagram in diagrams:
        for link in diagram.foreign:
            kept = foreign.setdefault(link.local, [])
            # A link kept in another module's records, which the diagram describes in words,
            # adds no attribute to this class.
            if _ATTRIBUTE.match(link.kept_as) and link.kept_as not in kept:
                kept.append(link.kept_as)
    return {name: tuple(kept) for name, kept in foreign.items()}


@dataclass(frozen=True, slots=True)
class _ModuleFiles:
    """What the design files of one module give: the module, its contracts, its shared classes."""

    module: ModuleDesign
    contracts: tuple[Contract, ...]
    shared: tuple[tuple[str, DesignClass], ...]
    calls: tuple[_Call, ...]
    texts: tuple[str, ...]


def _load_module(
    folder: Path, module_key: ModuleKey, catalog: _Catalog, owned: set[str]
) -> _ModuleFiles:
    """Read the contracts and the class diagrams of one module."""
    design = folder / "p4" / "design"
    contract_files = [
        _ContractsFile.model_validate_json(_read(design / f"contracts_{suffix}.json"))
        for suffix in module_key.files
    ]
    diagrams = [
        _DiagramFile.model_validate_json(_read(design / f"dcd_{suffix}.json"))
        for suffix in module_key.files
    ]
    exceptions: dict[str, ExceptionKind] = {}
    for contract_file in contract_files:
        for kind in contract_file.exceptions:
            exceptions.setdefault(kind.name, kind)
    name = contract_files[0].module_name
    module = ModuleDesign(
        key=module_key.key,
        package=module_key.package,
        name=name,
        service=contract_files[0].service,
        operations=tuple(op.name for op in catalog.operations if op.name in owned),
        exceptions=tuple(exceptions.values()),
        classes=_module_classes(diagrams),
        parents={
            specific: generalisation.general
            for diagram in diagrams
            for generalisation in diagram.generalizations
            for specific in generalisation.specific
        },
        foreign=_foreign(diagrams),
    )
    shared = tuple(
        (name, design_class)
        for diagram in diagrams
        for design_class in diagram.classes
        if design_class.stereotype == "view" or design_class.name in KERNEL_CLASSES
    )
    return _ModuleFiles(
        module=module,
        contracts=tuple(contract for file in contract_files for contract in file.contracts),
        shared=shared,
        calls=_calls(design, module_key.files),
        texts=tuple(
            (design / f"contracts_{suffix}.json").read_text(encoding="utf-8")
            for suffix in module_key.files
        ),
    )


def _calls(design: Path, suffixes: Iterable[str]) -> tuple[_Call, ...]:
    """Read every message of a module's sequence diagrams with the class that it reaches."""
    found: list[_Call] = []
    for suffix in suffixes:
        diagrams = _SequenceFile.model_validate_json(_read(design / f"isd_{suffix}.json"))
        for diagram in diagrams.diagrams:
            lanes = {lifeline.id: lifeline.class_name for lifeline in diagram.lifelines}
            found.extend(
                _Call(lanes[message.to], message.name, message.args) for message in diagram.messages
            )
    return tuple(found)


def _shared_classes(
    loaded: Iterable[_ModuleFiles],
) -> tuple[dict[str, SharedClass], list[Conflict]]:
    """Merge each class of the shared kernel across the class diagrams of every module."""
    versions: dict[str, list[tuple[str, DesignClass]]] = {}
    for files in loaded:
        for module_name, design_class in files.shared:
            versions.setdefault(design_class.name, []).append((module_name, design_class))
    shared: dict[str, SharedClass] = {}
    conflicts: list[Conflict] = []
    for name, found in versions.items():
        shared[name], reported = _merge_shared(name, found)
        conflicts.extend(reported)
    return shared, conflicts


# A contract that widens an enumeration of the catalog says so in one phrase, such as «read as
# a StopReason, which adds WeightsDeleted and CannotContinue to the catalog's nine values».
_ADDED: Final = re.compile(
    r"(?:value of|read as an?) (?P<name>[A-Z]\w+), which adds (?P<values>[^.;()]+?) to the "
    r"catalog's",
)
_VALUE_NAME: Final = re.compile(r"^[A-Z][A-Za-z0-9]*$")
# The sequence diagrams name an argument's parameter as «name=value», and as «name?=value» when
# the parameter is optional, so both forms give the parameter they name.
_KEYWORD: Final = re.compile(r"^(\w+)\??\s*=")


def _value_key(value: str) -> str:
    """Give the key under which two writings of one value match, such as «PickedFromCard»."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(?:the|a|an)\b", "", value.lower()))


def _in_form(value: str, catalog: Sequence[str]) -> str:
    """Write a value of the model in the form of the catalog's values, such as ArrivalPhoto."""
    if catalog and all(_VALUE_NAME.match(known) for known in catalog):
        return "".join(word[:1].upper() + word[1:] for word in value.split())
    return value


def added_values(texts: Iterable[str]) -> dict[str, list[str]]:
    """Collect the values that the contracts add to enumerations of the catalog, in order.

    Args:
        texts: The texts of the contract files.

    Returns:
        The values each contract phrase adds, by enumeration, in the order they first appear.
    """
    added: dict[str, list[str]] = {}
    for text in texts:
        for found in _ADDED.finditer(" ".join(text.split())):
            values = re.split(r", | and ", found["values"])
            kept = added.setdefault(found["name"], [])
            kept.extend(v for v in values if _VALUE_NAME.match(v) and v not in kept)
    return added


def merged_values(
    catalog: Sequence[str],
    model: Sequence[str],
    contracts: Sequence[str],
) -> tuple[list[str], list[tuple[str, str]]]:
    """Merge the values of one enumeration: the catalog's, then what the model and contracts add.

    Args:
        catalog: The catalog's values, which come first and keep their form.
        model: The conceptual model's values; one that the catalog lacks, compared without
            spaces, capitals and articles, joins in the catalog's form.
        contracts: The values that the contracts add.

    Returns:
        The merged values, and each added value with its source.
    """
    values = list(catalog)
    sources: list[tuple[str, str]] = []
    for value in model:
        if all(_value_key(value) != _value_key(known) for known in values):
            values.append(_in_form(value, catalog))
            sources.append((values[-1], "the conceptual model"))
    for value in contracts:
        if value not in values:
            values.append(value)
            sources.append((value, "a contract"))
    return values, sources


def _enumerations(
    catalog: _Catalog,
    model: _ConceptualModel,
    contract_texts: Iterable[str],
) -> tuple[tuple[Enumeration, ...], tuple[str, ...]]:
    """Give each enumeration the catalog's values and the values the model or a contract adds.

    The catalog's values come first, in the catalog's form; the model adds a value that the
    catalog lacks, written in the catalog's form, and a contract adds the values it names.
    Each enumeration of the model that the catalog lacks follows with the model's values.
    """
    in_model = {enumeration.name: enumeration for enumeration in model.enumerations}
    by_contract = added_values(contract_texts)
    found: list[Enumeration] = []
    additions: list[str] = []
    for enumeration in catalog.types.enums:
        modelled = in_model.get(enumeration.name)
        values, sources = merged_values(
            enumeration.values,
            modelled.values if modelled else (),
            by_contract.get(enumeration.name, ()),
        )
        additions.extend(f"{enumeration.name}.{value}, from {source}" for value, source in sources)
        found.append(Enumeration(name=enumeration.name, values=tuple(values)))
    known = {enumeration.name for enumeration in catalog.types.enums}
    found.extend(
        Enumeration(name=enumeration.name, values=enumeration.values)
        for enumeration in model.enumerations
        if enumeration.name not in known
    )
    return tuple(found), tuple(additions)


def left_out(params: Sequence[str], args: Sequence[str]) -> set[str]:
    """Name the parameters that a message's arguments leave out.

    An argument «name=value», an argument «name?=value» that the diagram marks optional, or a
    bare argument that bears a parameter's name gives that parameter; any other argument gives
    the next parameter still free, in order. A method that collects any number of arguments
    leaves nothing out.

    Args:
        params: The method's parameters as the class diagram writes them.
        args: The message's arguments as the sequence diagram writes them.

    Returns:
        The names of the parameters that no argument gives.
    """
    names = [text.partition(":")[0].strip() for text in params]
    if any(name.startswith("*") for name in names):
        return set()
    given: set[str] = set()
    positional = 0
    for arg in args:
        keyword = _KEYWORD.match(arg)
        if keyword and keyword[1] in names:
            given.add(keyword[1])
        elif arg in names:
            given.add(arg)
        else:
            positional += 1
    free = [name for name in names if name not in given]
    return set(free[positional:])


def _may_default(text: str) -> bool:
    """Tell whether a parameter's type has the default that an absent argument implies."""
    expr = normalise(parse_type(text), frozen=False)
    return (expr.name == UNION and NONE in expr.args) or expr.name == "frozenset"


def _method_index(
    loaded: Sequence[_ModuleFiles],
    shared: Mapping[str, SharedClass],
) -> dict[tuple[str, str], Method]:
    """Index every method of the class diagrams by its class and its name."""
    methods: dict[tuple[str, str], Method] = {}
    for files in loaded:
        for design_class in files.module.classes:
            for method in design_class.methods:
                methods[design_class.name, method.name] = method
    for name, shared_class in shared.items():
        for method in shared_class.design.methods:
            methods.setdefault((name, method.name), method)
    return methods


def _inherit(
    left: dict[tuple[str, str], set[str]],
    methods: Mapping[tuple[str, str], Method],
    parents: Mapping[str, str],
) -> None:
    """Give a kind's method what its general classes' method of that name leaves out."""
    for (owner, name), method in methods.items():
        names = {text.partition(":")[0].strip() for text in method.params}
        general = parents.get(owner)
        while general is not None:
            inherited = left.get((general, name), set()) & names
            if inherited:
                left.setdefault((owner, name), set()).update(inherited)
            general = parents.get(general)


def _mandatory(
    left: Mapping[tuple[str, str], set[str]],
    methods: Mapping[tuple[str, str], Method],
) -> tuple[str, ...]:
    """List, per method, the left-out parameters whose type implies no default."""
    lines = []
    for (owner, name), missing in sorted(left.items()):
        params = [text.partition(":") for text in methods[owner, name].params]
        mandatory = [
            param.strip()
            for param, _, text in params
            if param.strip() in missing and not _may_default(text)
        ]
        if mandatory:
            lines.append(f"{owner}.{name}: {', '.join(mandatory)}")
    return tuple(lines)


def _omissions(
    loaded: Sequence[_ModuleFiles],
    shared: Mapping[str, SharedClass],
) -> tuple[dict[tuple[str, str], set[str]], tuple[str, ...]]:
    """Find the parameters that the messages leave out, by class and method.

    A message to a kind reaches the method of its nearest general class that has it, and a
    kind's method leaves out what its general class's method leaves out, so mypy accepts the
    kind in place of the general class.
    """
    methods = _method_index(loaded, shared)
    parents = {k: v for files in loaded for k, v in files.module.parents.items()}
    left: dict[tuple[str, str], set[str]] = {}
    for call in (call for files in loaded for call in files.calls):
        owner: str | None = call.owner
        while owner is not None and (owner, call.method) not in methods:
            owner = parents.get(owner)
        if owner is not None:
            missing = left_out(methods[owner, call.method].params, call.args)
            left.setdefault((owner, call.method), set()).update(missing)
    _inherit(left, methods, parents)
    return left, _mandatory(left, methods)


def _marked(design_class: DesignClass, left: Mapping[tuple[str, str], set[str]]) -> DesignClass:
    """Give each method of a class the parameters that the messages leave out."""
    methods = tuple(
        method.model_copy(
            update={
                "omitted": tuple(
                    name
                    for text in method.params
                    if (name := text.partition(":")[0].strip())
                    in left.get((design_class.name, method.name), set())
                ),
            },
        )
        for method in design_class.methods
    )
    return design_class.model_copy(update={"methods": methods})


def _merged(
    loaded: Sequence[_ModuleFiles],
) -> tuple[tuple[ModuleDesign, ...], dict[str, SharedClass], list[Conflict], tuple[str, ...]]:
    """Merge the shared classes and mark the parameters that the messages leave out."""
    shared, conflicts = _shared_classes(loaded)
    left, omissions = _omissions(loaded, shared)
    modules = tuple(
        replace(
            files.module,
            classes=tuple(_marked(design_class, left) for design_class in files.module.classes),
        )
        for files in loaded
    )
    marked = {
        name: replace(found, design=_marked(found.design, left)) for name, found in shared.items()
    }
    return modules, marked, conflicts, omissions


def _owners(modules: Iterable[ModuleDesign]) -> dict[str, ModuleDesign]:
    """Give each module class the module whose class diagram defines it first."""
    owners: dict[str, ModuleDesign] = {}
    for module in modules:
        for design_class in module.classes:
            owners.setdefault(design_class.name, module)
    return owners


def load(folder: Path, glossary: Mapping[str, str]) -> Design:
    """Read the design files and merge them.

    Args:
        folder: The design folder, which holds ssd/, bc/, p4/design/ and model/.
        glossary: The definitions of the repository's glossary, by term in lower case.

    Returns:
        The merged design.
    """
    catalog = _Catalog.model_validate_json(_read(folder / "ssd" / "ops_catalog.json"))
    contexts = _Contexts.model_validate_json(_read(folder / "bc" / "contexts.json"))
    model = _ConceptualModel.model_validate_json(_read(folder / "model" / "model.json"))
    owned = {context.id: set(context.operations) for context in contexts.contexts}
    loaded = [_load_module(folder, key, catalog, owned[key.key]) for key in MODULE_KEYS]
    modules, shared, conflicts, omissions = _merged(loaded)
    enumerations, additions = _enumerations(
        catalog, model, (text for files in loaded for text in files.texts)
    )
    return Design(
        operations={operation.name: operation for operation in catalog.operations},
        identifiers=catalog.types.ids,
        dtos=catalog.types.dtos,
        enumerations=enumerations,
        model_enumerations={enumeration.name: enumeration for enumeration in model.enumerations},
        concepts={concept.id: concept for concept in model.concepts},
        contracts={c.op: c for files in loaded for c in files.contracts},
        modules=modules,
        shared=shared,
        owners=_owners(modules),
        conflicts=tuple(conflicts),
        glossary=glossary,
        primitives={primitive.name: primitive.structure for primitive in model.primitives},
        additions=additions,
        omissions=omissions,
    )


def check(design: Design) -> list[str]:
    """List the ways in which the design files contradict each other.

    Args:
        design: The merged design.

    Returns:
        One line per problem; an empty list when the files agree.
    """
    problems: list[str] = []
    owners = Counter(name for module in design.modules for name in module.operations)
    problems.extend(
        f"{name} belongs to {count} modules" for name, count in owners.items() if count != 1
    )
    problems.extend(
        f"{name} belongs to no module" for name in design.operations if name not in owners
    )
    problems.extend(
        f"{name} has no contract" for name in design.operations if name not in design.contracts
    )
    return problems
