"""Read from the class diagrams what each module's SQLite file must keep.

The class diagrams, p4/design/dcd_*.json, stay outside the repository. This module takes from
them only what the tables need: each entity class with its attributes and its general class,
each stored link with its ends and its implementation, each identifier that a class keeps of
another module's data, and each qualifier by which the module looks rows up. The command writes
that extract to tools/module_tables/design.json, so the tests check the tables against it where
the design files are absent.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import Module

HERE: Final = Path(__file__).resolve().parent
EXTRACT: Final = HERE / "design.json"

# Each class diagram names its module by the code of its bounded context.
MODULE_OF_CONTEXT: Final[Mapping[str, Module]] = {
    "BC1": Module.ANNOTATION,
    "BC2": Module.SYNCHRONISATION,
    "BC3": Module.MODELS,
    "BC4": Module.FIELD_REGISTER,
    "BC5": Module.MEDIA,
    "BC6": Module.PUBLICATION,
    "BC7": Module.DESKTOP_SHELL,
}
_MANY: Final = re.compile(r"\*")
_NAMED_COLUMN: Final = re.compile(r"(?P<name>[a-z_][a-z0-9_]*): (?P<type>.+)")
_WORD: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class LinkKind(StrEnum):
    """How a module's file keeps one association between two of its entity classes."""

    COLUMN = "column"
    """The row at the many end, or at the optional end, keeps the other end's identifier."""

    PAIRS = "pairs"
    """A table of linked pairs keeps one row per link, the book's association proxy (§14.3.3)."""

    ASSOCIATION_CLASS = "association class"
    """The rows of the association class keep both ends of each link (§14.2.8)."""


@dataclass(frozen=True)
class Attribute:
    """One attribute of an entity class, with its type as the class diagram writes it.

    Attributes:
        name: The attribute's name, such as ``serial_number``.
        type: The design type, such as ``Optional[str]`` or ``frozenset[PersonId]``.
    """

    name: str
    type: str


@dataclass(frozen=True)
class EntityClass:
    """One entity class of a module, whose rows the module's file keeps.

    Attributes:
        name: The class's name, such as ``CardMedium``.
        abstract: Whether only kinds of the class have instances.
        general: The class of which this class is a kind, or None.
        attributes: The class's attributes, in the class diagram's order.
    """

    name: str
    abstract: bool
    general: str | None
    attributes: tuple[Attribute, ...]


@dataclass(frozen=True)
class End:
    """One end of an association.

    Attributes:
        class_name: The class at this end.
        role: The role by which the other end names this end, such as ``previous``.
        multiplicity: How many instances of this end one instance of the other end links.
        qualifier: The qualifier written at this end, such as ``role: Role``, or None.
    """

    class_name: str
    role: str
    multiplicity: str
    qualifier: str | None = None

    @property
    def many(self) -> bool:
        """Tell whether one instance of the other end may link several instances of this end."""
        return bool(_MANY.search(self.multiplicity))


@dataclass(frozen=True)
class Link:
    """One association between two entity classes of a module that the module's file keeps.

    Attributes:
        code: The association's code in the conceptual model, such as ``A34``.
        kind: How the file keeps the association.
        a: The first end.
        b: The second end.
        association_class: The association class, for a link of that kind; None otherwise.
    """

    code: str
    kind: LinkKind
    a: End
    b: End
    association_class: str | None = None


@dataclass(frozen=True)
class Kept:
    """An identifier that one class keeps of another module's data, read through a view.

    Attributes:
        code: The association's code in the conceptual model.
        class_name: The class whose rows keep the identifier.
        attribute: The kept identifier as an attribute, such as ``organisation: OrganisationId``.
    """

    code: str
    class_name: str
    attribute: Attribute


@dataclass(frozen=True)
class Lookup:
    """The names by which the module's service looks rows of one class up.

    Attributes:
        class_name: The class whose rows the service looks up.
        names: The qualifier's names, in snake case, such as ``deployment``.
    """

    class_name: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class ModuleDesign:
    """What one module's file must keep, as the module's class diagrams give it.

    Attributes:
        module: The module that owns the file.
        classes: The entity classes, by name.
        links: The stored associations between them, by code.
        kept: The identifiers of other modules' data that its classes keep.
        lookups: The qualifiers by which its service looks rows up.
    """

    module: Module
    classes: tuple[EntityClass, ...]
    links: tuple[Link, ...] = ()
    kept: tuple[Kept, ...] = ()
    lookups: tuple[Lookup, ...] = field(default=())


class DesignError(ValueError):
    """Two class diagrams of one module contradict each other, or a note cannot be read."""


def snake(name: str) -> str:
    """Write a design name in snake case, the form of every table and column.

    Args:
        name: A class name, a role or an attribute, such as ``FieldOfASequence`` or ``keptAnswers``.

    Returns:
        The name in snake case, such as ``field_of_a_sequence`` or ``kept_answers``.
    """
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _kind(association: Mapping[str, object]) -> LinkKind:
    text = str(association.get("implementation", ""))
    if association.get("assoc_class"):
        return LinkKind.ASSOCIATION_CLASS
    ends = [_end(association, key) for key in ("end_a", "end_b")]
    if "pairs" in text or "link table" in text or all(end.many for end in ends):
        return LinkKind.PAIRS
    return LinkKind.COLUMN


def _end(association: Mapping[str, object], key: str) -> End:
    end = association[key]
    if not isinstance(end, Mapping):
        message = f"association {association.get('model')} lacks its {key}"
        raise DesignError(message)
    name = association["a" if key == "end_a" else "b"]
    return End(str(name), str(end["role"]), str(end["mult"]), end.get("qualifier"))


@dataclass
class _Gathered:
    """What the class diagrams of one module give, while the reader merges them."""

    attributes: dict[str, dict[str, Attribute]] = field(default_factory=dict)
    abstract: dict[str, bool] = field(default_factory=dict)
    general: dict[str, str] = field(default_factory=dict)
    links: dict[str, Link] = field(default_factory=dict)
    kept: dict[tuple[str, str], Kept] = field(default_factory=dict)
    lookups: dict[str, list[str]] = field(default_factory=dict)

    def add_class(self, design_class: Mapping[str, object]) -> None:
        """Merge one entity class into what the diagrams gave before."""
        name = str(design_class["name"])
        known = self.attributes.setdefault(name, {})
        for item in _items(design_class.get("attributes")):
            attribute = Attribute(str(item["name"]), str(item["type"]))
            if known.setdefault(attribute.name, attribute) != attribute:
                message = f"two class diagrams give {name}.{attribute.name} two types"
                raise DesignError(message)
        self.abstract[name] = self.abstract.get(name, False) or bool(design_class.get("abstract"))

    def add_generalization(self, generalization: Mapping[str, object]) -> None:
        """Note the general class of each kind that one generalization names."""
        general = str(generalization["general"])
        specifics = generalization.get("specific") or generalization.get("specifics") or []
        for specific in specifics if isinstance(specifics, list) else []:
            if self.general.setdefault(str(specific), general) != general:
                message = f"{specific} is a kind of two classes"
                raise DesignError(message)

    def add_link(self, association: Mapping[str, object]) -> None:
        """Keep one stored association, once, though both diagrams of a module hold it."""
        code = str(association["model"])
        link = Link(
            code,
            _kind(association),
            _end(association, "end_a"),
            _end(association, "end_b"),
            str(association["assoc_class"]) if association.get("assoc_class") else None,
        )
        earlier = self.links.setdefault(code, link)
        if (earlier.a, earlier.b, earlier.association_class) != (
            link.a,
            link.b,
            link.association_class,
        ):
            message = f"two class diagrams give association {code} two different ends"
            raise DesignError(message)

    def add_lookup(self, association: Mapping[str, object]) -> None:
        """Keep the names of the qualifier by which the service looks rows of a class up."""
        end = association.get("end_b")
        qualifier = end.get("qualifier") if isinstance(end, Mapping) else None
        if not qualifier:
            return
        names = self.lookups.setdefault(str(association["b"]), [])
        for part in re.split(r"[,;]", str(qualifier)):
            word = part.split(":")[0].strip()
            if _WORD.fullmatch(word) and snake(word) not in names:
                names.append(snake(word))

    def add_kept(self, foreign: Mapping[str, object]) -> None:
        """Keep an identifier of another module's data that one class of the module keeps."""
        named = _NAMED_COLUMN.fullmatch(str(foreign["kept_as"]))
        if named is None:
            # Such a note says that another class's records keep the identifier, as A210 says
            # of the JobSetting records, so no column of this class keeps it.
            return
        attribute = Attribute(named["name"], named["type"])
        kept = Kept(str(foreign["model"]), str(foreign["local"]), attribute)
        self.kept.setdefault((kept.class_name, attribute.name), kept)


def _items(value: object) -> list[Mapping[str, object]]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def _gather(diagrams: list[Mapping[str, object]]) -> _Gathered:
    gathered = _Gathered()
    for diagram in diagrams:
        for design_class in _items(diagram.get("classes")):
            if design_class.get("stereotype") == "entity":
                gathered.add_class(design_class)
        for generalization in _items(diagram.get("generalizations")):
            gathered.add_generalization(generalization)
        for foreign in _items(diagram.get("foreign")):
            gathered.add_kept(foreign)
    # A link may join a class of the module's other diagram, so the links wait for every class.
    for diagram in diagrams:
        for association in _items(diagram.get("associations")):
            _gather_link(gathered, association)
    return gathered


def _gather_link(gathered: _Gathered, association: Mapping[str, object]) -> None:
    if str(association.get("implementation", "")).startswith("Derived"):
        return
    if association.get("a") in gathered.attributes and association.get("b") in gathered.attributes:
        gathered.add_link(association)
    elif association.get("b") in gathered.attributes:
        gathered.add_lookup(association)


def module_design(module: Module, diagrams: Iterable[Mapping[str, object]]) -> ModuleDesign:
    """Merge the class diagrams of one module into what its file must keep.

    A class that two diagrams of the module hold, as Annotation's two diagrams do, keeps the
    attributes of both. A derived association keeps nothing, since the module computes it, and an
    association with a class outside the module's entities adds only the qualifier by which the
    module's service looks rows up.

    Args:
        module: The module.
        diagrams: The parsed class diagrams of the module.

    Returns:
        The module's design, sorted by name and code, so that a new run gives the same extract.

    Raises:
        DesignError: When two diagrams give one attribute two types, one class two general
            classes, or one association two pairs of ends.
    """
    diagrams = list(diagrams)
    gathered = _gather(diagrams)
    classes = tuple(
        EntityClass(
            name, gathered.abstract[name], gathered.general.get(name), tuple(attributes.values())
        )
        for name, attributes in sorted(gathered.attributes.items())
    )
    known = set(gathered.attributes)
    return ModuleDesign(
        module,
        classes,
        tuple(link for _, link in sorted(gathered.links.items())),
        tuple(kept for key, kept in sorted(gathered.kept.items()) if key[0] in known),
        tuple(Lookup(name, tuple(names)) for name, names in sorted(gathered.lookups.items())),
    )


def read_design(folder: Path) -> tuple[ModuleDesign, ...]:
    """Read the class diagrams of every module from the design folder.

    Args:
        folder: The design folder, which holds p4/design/dcd_*.json.

    Returns:
        One design per module, in the order of the Module enumeration.
    """
    by_module: dict[Module, list[Mapping[str, object]]] = {module: [] for module in Module}
    for path in sorted((folder / "p4" / "design").glob("dcd_*.json")):
        diagram = json.loads(path.read_text(encoding="utf-8"))
        by_module[MODULE_OF_CONTEXT[diagram["module"]]].append(diagram)
    return tuple(module_design(module, diagrams) for module, diagrams in by_module.items())


def to_json(designs: Iterable[ModuleDesign]) -> str:
    """Write the designs as the text of design.json.

    Args:
        designs: The designs of the modules.

    Returns:
        The JSON text, indented, with a line end at its close.
    """
    return json.dumps([asdict(design) for design in designs], indent=1, ensure_ascii=False) + "\n"


def _end_from(item: Mapping[str, object]) -> End:
    qualifier = item.get("qualifier")
    return End(
        str(item["class_name"]),
        str(item["role"]),
        str(item["multiplicity"]),
        str(qualifier) if qualifier is not None else None,
    )


def _attribute_from(item: Mapping[str, object]) -> Attribute:
    return Attribute(str(item["name"]), str(item["type"]))


def from_json(text: str) -> tuple[ModuleDesign, ...]:
    """Read the designs back from the text of design.json.

    Args:
        text: The JSON text that to_json wrote.

    Returns:
        The designs, equal to those that to_json received.
    """
    designs = []
    for item in json.loads(text):
        classes = tuple(
            EntityClass(
                entry["name"],
                entry["abstract"],
                entry["general"],
                tuple(_attribute_from(attribute) for attribute in entry["attributes"]),
            )
            for entry in item["classes"]
        )
        links = tuple(
            Link(
                entry["code"],
                LinkKind(entry["kind"]),
                _end_from(entry["a"]),
                _end_from(entry["b"]),
                entry["association_class"],
            )
            for entry in item["links"]
        )
        kept = tuple(
            Kept(entry["code"], entry["class_name"], _attribute_from(entry["attribute"]))
            for entry in item["kept"]
        )
        lookups = tuple(
            Lookup(entry["class_name"], tuple(entry["names"])) for entry in item["lookups"]
        )
        designs.append(ModuleDesign(Module(item["module"]), classes, links, kept, lookups))
    return tuple(designs)
