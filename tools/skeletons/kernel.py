"""Write the files of the shared kernel: the types that cross module boundaries.

The kernel holds the catalog's typed identifiers, enumerations and DTOs, the values of the
conceptual model, the record envelope and its verdict, the read-only views with the data
they return, the outbox and the trusted clock (D-1038, D-1050, C7 and C8 of D-1066).
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from typing import Final

from tools.skeletons.design import Design, DesignClass, Dto, Enumeration, ModelEnumeration
from tools.skeletons.members import (
    Form,
    class_text,
    crowded,
    methods_of,
)
from tools.skeletons.placement import KERNEL, KERNEL_SERVICES, Placement, design_type, parameter
from tools.skeletons.prose import (
    LOOK_ALIKES,
    Doc,
    cited,
    clean,
    listed,
    module_doc,
    names_someone,
    sentence,
    spaced,
)
from tools.skeletons.source import SourceFile, Symbol, class_header
from tools.skeletons.types import names_in

# The identifiers that come from outside PACHA keep the form their source gives them; every
# other identifier is a UUID version 7, made by the computer that creates the record (D-580).
_TEXT_IDENTIFIERS: Final[Mapping[str, str]] = {
    "BatchCode": "The readable code of a batch, such as ST26-0625-a71f (D-348). The code joins "
    "the survey's code, the month and day of the batch and four hexadecimal characters of the "
    "batch's identifier.",
    "ClientId": "Identifies a client registered at a storage provider, in the provider's form.",
    "ComputerKeyId": "Identifies a computer's key by its full fingerprint (D-580).",
    "EpicollectEntryId": "Identifies an entry of Epicollect5, in Epicollect5's form.",
    "StorageAccountId": "Identifies an account at a storage provider, in the provider's form.",
    "StoragePlaceId": "Identifies a place of a storage provider, in the provider's form.",
}
_PLAIN_TYPES: Final = {"str": "str", "int": "int"}
# The names that Ruff's rule S105 and Bandit's B105 read as a password or a token.
_SECRET_LIKE: Final = re.compile(r"(^|_)(PAS+WO?R?D|PASS(PHRASE)?|PWD|TOKEN|SECRETE?)($|_)")
# The decisions that the conceptual model cites for an enumeration but that record how the
# project ran: who reviews the model, and which audits checked the documents. Such decisions
# say nothing about the values, and the history lives in docs/ (D-1069), so no docstring
# copies them.
_PROCESS_DECISIONS: Final = frozenset({"D-1034", "D-1035", "D-1053", "D-1081"})
# A decision that opens with the approval of its use case or the number of its question,
# such as «UC-06 approved:», keeps only what it decided.
_HISTORY: Final = re.compile(r"^(?:UC-\d+ approved|Q\d+):\s*")
_MOST_DECISIONS: Final = 3
_MOST_USES: Final = 4

FROZEN_MODEL: Final = '''"""The base of the kernel's Pydantic models: frozen, strict and closed.

Pydantic 2 in strict mode checks the data at every boundary of PACHA (D-1047), so a
model refuses a value of the wrong type instead of converting it. A frozen model is a value:
nobody changes it after it is made, and it can sit in a set (C8 of D-1066).
"""

from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    """A frozen, strict Pydantic model that refuses unknown fields."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
'''

CONTRACT_ERROR: Final = '''"""The base of every exception that a design contract names.

A contract's exceptions are the conditions that only the operation itself can find, such as a
signature that fails its check (Object-Oriented Analysis and Design for Information Systems,
§12.3). The local API gives each one its status code and its name, so the window shows the
exception's own Spanish text.
"""


class ContractError(Exception):
    """An exception that a design contract names; each module subclasses it once per name."""
'''


def member_line(value: str) -> str:
    """Write one member of an enumeration, its name in capitals and the design's word.

    Records carry the value, so it stays as the design writes it; a character that Ruff
    reads as a look-alike of a plain one, such as an en dash, is written as its escape.

    Args:
        value: The value as the design writes it.

    Returns:
        The member's line, indented for the class body.

    Raises:
        ValueError: The value names a person, the organisation or the university (D-1082).
    """
    if names_someone(value):
        message = "an enumeration value names someone; the design must change it (D-1082)"
        raise ValueError(message)
    literal = json.dumps(value, ensure_ascii=False)
    for character in LOOK_ALIKES:
        literal = literal.replace(character, f"\\u{ord(character):04x}")
    name = member_name(value)
    line = f"    {name} = {literal}"
    if _SECRET_LIKE.search(name):
        line += "  # noqa: S105  # nosec B105 # Holds no secret."
    return line


def value_decisions(model: ModelEnumeration) -> str:
    """Write the first decisions that define an enumeration's values, each with its code.

    A decision about the project's own work, such as an audit of the documents, stays out,
    and a decision keeps what it decided without the approval or question it opens with.

    Args:
        model: The enumeration of the conceptual model.

    Returns:
        Up to three sentences, or an empty text.
    """
    told: list[str] = []
    for decision in model.decisions:
        if decision.id in _PROCESS_DECISIONS or len(told) == _MOST_DECISIONS:
            continue
        what = _HISTORY.sub("", decision.what)
        told.append(cited(f"{what[:1].upper()}{what[1:]}", [decision.id]))
    return " ".join(told)


class _Uses:
    """Collects, for each type name, the places of the design that type it, in order."""

    def __init__(self) -> None:
        self.found: dict[str, list[tuple[str, str]]] = {}

    def add(self, text: str, kind: str, use: str) -> None:
        """Record one place for each name of a type.

        Args:
            text: The type as the design writes it.
            kind: The kind of place: field, argument or result.
            use: The place, such as «FieldValueView.status».
        """
        for name in sorted(names_in(design_type(text))):
            uses = self.found.setdefault(name, [])
            if (kind, use) not in uses:
                uses.append((kind, use))


def type_uses(design: Design) -> dict[str, list[tuple[str, str]]]:
    """Find where the design types each name: DTO fields, arguments, results, attributes.

    Args:
        design: The merged design.

    Returns:
        Each use's kind and its text, such as («field», «FieldValueView.status»), by type
        name, in the order of the catalog, then of the class diagrams and of the model's values.
    """
    uses = _Uses()
    for dto in design.dtos:
        for field_name, text in dto.fields:
            uses.add(text, "field", f"{dto.name}.{field_name}")
    for operation in design.operations.values():
        for param, text in operation.params:
            uses.add(text, "argument", f"{param} of {operation.name}")
        uses.add(operation.returns, "result", operation.name)
    for design_class in (c for module in design.modules for c in module.classes):
        for attribute in design_class.attributes:
            uses.add(attribute.type, "field", f"{design_class.name}.{attribute.name}")
    for name, structure in design.primitives.items():
        for part, text in re.findall(r"(\w+): ([A-Z]\w*)", structure):
            uses.add(text, "field", f"{name}.{part}")
    return uses.found


def _use_phrase(kind: str, use: str) -> str:
    return {"argument": f"the argument {use}", "result": f"the result of {use}"}.get(kind, use)


def enumeration_summary(name: str, uses: list[tuple[str, str]]) -> str:
    """Say which field, argument or result takes an enumeration's values.

    Args:
        name: The enumeration.
        uses: Where the design types it, each as a kind and a text.

    Returns:
        A summary from the first use, and a sentence that names up to four other uses.
    """
    if not uses:
        return f"The values of the {spaced(name)}, which nothing in the design types yet."
    kind, use = uses[0]
    if kind == "result":
        summary = f"The values that {use} returns."
    elif kind == "argument":
        param, _, operation = use.partition(" of ")
        summary = f"The values that {operation} takes as {param}."
    else:
        summary = f"The values that {use} takes."
    others = [_use_phrase(kind, use) for kind, use in uses[1:]]
    if len(others) > _MOST_USES + 1:
        others = [*others[:_MOST_USES], f"{len(others) - _MOST_USES} more"]
    return f"{summary} The same values serve {listed(others)}." if others else summary


def member_name(value: str) -> str:
    """Write an enumeration value as the name of its member, its words in capitals.

    A word ends where a capital follows a lower-case letter or a digit, and also where a
    capital stands before a capitalised word, so a one-letter word keeps its own place:
    DesignAAndB becomes DESIGN_A_AND_B (C2 of D-1063).

    Args:
        value: The value as the design writes it.

    Returns:
        The member's name.
    """
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    folded = re.sub(r"([A-Z])([A-Z][a-z])", r"\1_\2", folded)
    folded = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", folded)
    return re.sub(r"[^A-Za-z0-9]+", "_", folded).strip("_").upper()


class KernelWriter:
    """Writes the files of the shared kernel from the placement of every type."""

    def __init__(self, placement: Placement) -> None:
        """Keep the placement and find where the design uses each type.

        Args:
            placement: The homes of all types.
        """
        self.placement = placement
        self.design = placement.design
        self.uses = type_uses(placement.design)

    def _source(self, file: str) -> SourceFile:
        module = f"{KERNEL}.{file}"
        source = SourceFile(module=module, resolve=self.placement.resolver(None))
        source.local = self.placement.defined_in(file)
        return source

    def files(self) -> Iterator[tuple[str, str]]:
        """Write every file of the kernel.

        Yields:
            Each file's path below src/pacha/shared_kernel and its text.
        """
        yield "frozen.py", FROZEN_MODEL
        yield "errors.py", CONTRACT_ERROR
        writers: Mapping[str, Callable[[], str]] = {
            "identifiers.py": self.identifiers,
            "enumerations.py": self.enumerations,
            "values.py": self.values,
            "dtos.py": self.dtos,
            "records.py": self.records,
            "views.py": self.views,
            "services.py": self.services,
        }
        for path, writer in writers.items():
            yield path, writer()

    def identifiers(self) -> str:
        """Write the typed identifiers: one NewType per kind of identifier (C7 of D-1066).

        Returns:
            The file's text.
        """
        source = self._source("identifiers")
        new_type = source.library("NewType")
        blocks: list[str] = []
        for identifier in self.design.identifiers:
            name = identifier.name
            base = _PLAIN_TYPES.get(identifier.base or "", source.library("UUID"))
            if name in _TEXT_IDENTIFIERS:
                base, text = "str", _TEXT_IDENTIFIERS[name]
            elif identifier.base:
                text = f"The number that identifies one {spaced(identifier.concept)} version."
            else:
                concept = identifier.concept
                subject = spaced(name.removesuffix("Id") if concept == "none" else concept)
                text = f"Identifies one {subject}."
            blocks.append(f'{name} = {new_type}("{name}", {base})\n{Doc(text).render(0)}')
        catalog = {identifier.name for identifier in self.design.identifiers}
        blocks.extend(
            f'{name} = {new_type}("{name}", {source.library("UUID")})\n'
            f'"""Identifies one {spaced(name.removesuffix("Id"))}."""'
            for name in sorted(self.placement.defined_in("identifiers") - catalog)
        )
        text = module_doc(
            "The typed identifiers of the catalog: one type of its own for each kind.",
            "Each kind of identifier has a type of its own, so mypy refuses a PersonId where a "
            "TaskId belongs (C7 of D-1066). An identifier that PACHA creates is a UUID version 7, "
            "made by the computer that creates the record (D-580); an identifier from outside "
            "PACHA keeps the form its source gives it.",
            "tools/skeletons writes this file from the operations catalog.",
        )
        return source.finish(text, ["\n\n".join(blocks)])

    def enumerations(self) -> str:
        """Write the enumerations of the catalog and those of the model it lacks.

        Returns:
            The file's text.
        """
        source = self._source("enumerations")
        base = source.library("StrEnum")
        blocks = [self._enumeration(enumeration, base) for enumeration in self.design.enumerations]
        text = module_doc(
            "The enumerations of the catalog and of the conceptual model, one class each.",
            "A fixed list of values is an enumeration (C8 of D-1066). Each member keeps the "
            "design's own word as its value, and its name is that word in capitals.",
            "tools/skeletons writes this file from the operations catalog and the conceptual "
            "model.",
        )
        return source.finish(text, blocks)

    def _enumeration(self, enumeration: Enumeration, base: str) -> str:
        doc = Doc(enumeration_summary(enumeration.name, self.uses.get(enumeration.name, [])))
        model = self.design.model_enumerations.get(enumeration.name)
        if model is not None:
            doc.paragraph(value_decisions(model))
            doc.paragraph(sentence(clean(model.note or "")))
        members = "\n".join(member_line(value) for value in enumeration.values)
        return f"{class_header(enumeration.name, [base], doc)}\n\n{members}"

    def dtos(self) -> str:
        """Write the DTOs of the catalog as frozen, strict Pydantic models.

        Returns:
            The file's text.
        """
        source = self._source("dtos")
        base = source.name(self.placement.kernel_symbol("FrozenModel") or _frozen_symbol())
        ordered = _in_order(
            {dto.name: dto for dto in self.design.dtos},
            lambda dto: {n for _, text in dto.fields for n in names_in(design_type(text))},
        )
        blocks = []
        for dto in ordered:
            blocks.append(self._dto(source, dto, base))
            source.bound.add(dto.name)
        text = module_doc(
            "The DTOs of the catalog: the data that the operations receive and return.",
            "Each DTO is a frozen Pydantic model in strict mode, which checks the data at the "
            "local API's boundary (D-1047). Inside a DTO, a list of the catalog becomes a tuple "
            "and a set a frozenset, so a DTO stays immutable and fits in a set (C8 of D-1066).",
            "tools/skeletons writes this file from the operations catalog.",
        )
        return source.finish(text, blocks)

    def _dto(self, source: SourceFile, dto: Dto, base: str) -> str:
        doc = Doc(clean(dto.doc))
        fields = [
            f"    {name}: {source.annotation(design_type(text, frozen=True))}"
            for name, text in dto.fields
        ]
        body = "\n".join(fields)
        return (
            f"{class_header(dto.name, [base], doc)}\n\n{body}"
            if fields
            else class_header(
                dto.name,
                [base],
                doc,
            )
        )

    def values(self) -> str:
        """Write the values of the model and the types the design names without fields.

        Returns:
            The file's text.
        """
        source = self._source("values")
        dataclass = source.library("dataclass")
        datetime = source.library("datetime")
        record_id = source.name(self.placement.kernel_symbol("RecordId") or _frozen_symbol())
        language = source.name(
            self.placement.kernel_symbol("InterfaceLanguage") or _frozen_symbol(),
        )
        frequency = source.name(
            self.placement.kernel_symbol("CalibrationFrequency") or _frozen_symbol(),
        )
        mapping = source.library("Mapping")
        new_type = source.library("NewType")
        base = source.name(_frozen_symbol())
        blocks = [
            _INTERVAL.format(dataclass=dataclass),
            _ARRIVAL_KEY.format(dataclass=dataclass, datetime=datetime, record_id=record_id),
            _FINGERPRINT.format(new_type=new_type),
            _MULTILINGUAL.format(dataclass=dataclass, language=language, mapping=mapping),
            _EXTENT.format(dataclass=dataclass),
            _ESTIMATE.format(dataclass=dataclass),
            _SCHEDULE.format(dataclass=dataclass, frequency=frequency),
        ]
        for name in sorted(self.placement.kernel_opaque):
            doc = Doc("The class diagrams name this type without its fields.")
            doc.paragraph(
                "The kernel holds it because a view or two modules use it. The task that first "
                "needs its fields gives them.",
            )
            blocks.append(class_header(name, [base], doc))
        text = module_doc(
            "The values of the conceptual model, and the types the design names without fields.",
            "A value of several parts with a rule of formation is one frozen data class, never "
            "changed in place (Object-Oriented Analysis and Design for Information Systems, "
            "§8.2.5; C8 of D-1066). A type that the class diagrams name without its fields is an "
            "empty frozen model until the task that first needs it gives it its fields.",
            "tools/skeletons writes this file from the conceptual model and the class diagrams.",
        )
        return source.finish(text, blocks)

    def records(self) -> str:
        """Write the record envelope and the verdict of the arrival check.

        Returns:
            The file's text.
        """
        source = self._source("records")
        base = source.name(_frozen_symbol())
        record = self.design.shared["Record"].design
        fields = [
            f"    {attribute.name}: {source.annotation(design_type(attribute.type))}"
            for attribute in record.attributes
        ]
        verdict = _VERDICT.format(enum=source.library("StrEnum"))
        source.bound.add("Verdict")
        doc = Doc(
            "One record: the envelope of eight fields with its body, and the verdict of its "
            "arrival.",
        )
        doc.paragraph(
            "Every record has the same envelope: its identifier, a UUID version 7; its type; "
            "the version of its type; its author; the computer's key, by its full fingerprint; "
            "the time it was made; the record it supersedes, if any; and its body (D-580). "
            "Each computer judges the record when it arrives and keeps the verdict with its "
            "reason (D-370). A record is the event between modules (D-1056).",
        )
        record_class = f"{class_header('Record', [base], doc)}\n\n" + "\n".join(fields)
        text = module_doc(
            "The record envelope and the verdict of the arrival check.",
            "Every act of PACHA is a signed record, and the record is the event between modules "
            "(D-265, D-1056). The kernel holds the envelope once, so every module writes and reads"
            " the same form (D-1050).",
            "tools/skeletons writes this file from the class diagram of Synchronisation and "
            "membership.",
        )
        return source.finish(text, [verdict, record_class])

    def views(self) -> str:
        """Write the read-only views and the data structures they return.

        Returns:
            The file's text.
        """
        source = self._source("views")
        base = source.name(_frozen_symbol())
        reads = self.placement.reads
        ordered = _in_order(
            {name: reads[name][0] for name in sorted(reads)},
            lambda design_class: _attribute_types(design_class, self._kept(design_class.name)),
        )
        blocks: list[str] = []
        for design_class in ordered:
            blocks.append(self._read(source, design_class, base))
            source.bound.add(design_class.name)
        for name, shared in sorted(self.design.shared.items()):
            if (
                self.placement.other_symbol(name) != Symbol(f"{KERNEL}.views", name)
                or name in reads
            ):
                continue
            blocks.append(self._view(source, shared.design, shared.readers))
            source.bound.add(name)
        text = module_doc(
            "The read-only views of every module, with the data structures they return.",
            "A module reads another module's data only through that module's views, from its file "
            "opened read-only, and the views' data structures sit in the kernel (D-1038, D-1057). "
            "Each data structure is a frozen copy of the class that owns the data, so a reader "
            "never changes it.",
            "tools/skeletons writes this file from the class diagrams of every module.",
        )
        return source.finish(text, blocks)

    def _kept(self, name: str) -> tuple[str, ...]:
        owner = self.placement.reads[name][1]
        return owner.foreign.get(name, ())

    def _read(self, source: SourceFile, design_class: DesignClass, base: str) -> str:
        owner = self.placement.reads[design_class.name][1]
        doc = Doc(class_text(design_class, self.design.concepts, self.design.glossary))
        doc.paragraph(
            f"The views return this frozen copy of the {design_class.name} that {owner.name} "
            "owns and writes (D-1038).",
        )
        lines = [
            f"    {attribute.name}: {source.annotation(design_type(attribute.type, frozen=True))}"
            for attribute in design_class.attributes
        ]
        names = {attribute.name for attribute in design_class.attributes}
        for link in self._kept(design_class.name):
            name, expr, _ = parameter(link)
            if name not in names:
                lines.append(f"    {name}: {source.annotation(expr)}")
        header = class_header(design_class.name, [base], doc)
        return f"{header}\n\n" + "\n".join(lines) if lines else header

    def _view(self, source: SourceFile, view: DesignClass, readers: tuple[str, ...]) -> str:
        doc = Doc("A read-only view of the data that another module owns.")
        doc.paragraph(
            f"The following modules read {view.name}: {'; '.join(sorted(readers))}. Each method "
            "reads the owner's SQLite file, opened read-only, and never writes it (D-1038, "
            "D-1057).",
        )
        reason = "The class diagrams fix this view's parameters."
        methods = methods_of(source, view, form=Form.BODY, reason=reason)
        header = class_header(view.name, [], doc, crowded(len(view.methods)))
        return "\n\n".join([header, *methods])

    def services(self) -> str:
        """Write the outbox and the trusted clock, which every module uses.

        Returns:
            The file's text.
        """
        source = self._source("services")
        blocks: list[str] = []
        for name in sorted(KERNEL_SERVICES):
            design_class = self.design.shared[name].design
            protocol = name == "TrustedClock"
            doc = Doc(_SERVICE_TEXT[name])
            form = Form.PROTOCOL if protocol else Form.BODY
            reason = "The class diagrams fix this service's parameters."
            methods = methods_of(source, design_class, form=form, reason=reason)
            bases = [source.library("Protocol")] if protocol else []
            blocks.append("\n\n".join([class_header(name, bases, doc), *methods]))
            source.bound.add(name)
        text = module_doc(
            "The outbox and the trusted clock, which every module uses.",
            "Every module hands its records to the outbox of Synchronisation and membership, which"
            " files the records of all modules (D-1056). No module trusts its computer's clock: "
            "the time comes from the cloud store and the notaries (D-371).",
            "tools/skeletons writes this file from the class diagrams of every module.",
        )
        return source.finish(text, blocks)


_SERVICE_TEXT: Final[Mapping[str, str]] = {
    "RecordOutbox": "Holds the records that wait to be sent, in the order they were made.",
    "TrustedClock": "Gives the time that PACHA trusts, which no computer's clock decides.",
}


def _frozen_symbol() -> Symbol:
    return Symbol(f"{KERNEL}.frozen", "FrozenModel")


def _attribute_types(design_class: DesignClass, kept: tuple[str, ...]) -> set[str]:
    found: set[str] = set()
    for attribute in design_class.attributes:
        found |= names_in(design_type(attribute.type))
    for link in kept:
        found |= names_in(parameter(link)[1])
    return found


def _in_order[T](items: Mapping[str, T], needs: Callable[[T], set[str]]) -> list[T]:
    """Order items so that each comes after the items it names, keeping the given order.

    Items in a cycle keep their given order, and the file quotes their later names.
    """
    placed: list[T] = []
    done: set[str] = set()
    visiting: set[str] = set()

    def visit(name: str) -> None:
        if name in done or name in visiting or name not in items:
            return
        visiting.add(name)
        for needed in sorted(needs(items[name])):
            visit(needed)
        visiting.discard(name)
        done.add(name)
        placed.append(items[name])

    for name in items:
        visit(name)
    return placed


_INTERVAL: Final = '''@{dataclass}(frozen=True, slots=True)
class Interval[T]:
    """A span from its start to its end, which stays open while the end is unknown.

    The conceptual model types its periods as intervals of instants, and the class diagrams add
    intervals of days and of numbers (Object-Oriented Analysis and Design for Information Systems,
    §8.2.5).

    Attributes:
        start: The first instant, day or number of the span.
        end: The last one, or None while the span stays open.
    """

    start: T
    end: T | None'''

_ARRIVAL_KEY: Final = '''@{dataclass}(frozen=True, slots=True, order=True)
class ArrivalKey:
    """The arrival position of a record, which orders the records alike on every computer.

    The key holds the later notary stamp of the record's file, then the record's identifier,
    which orders two records with the same stamp (D-1091, D-694). Each module that reacts to
    records keeps the key of the last record it handled as its checkpoint (C52 of D-1079).
    Keys compare field by field, stamp first, so sorting keys sorts records by arrival.

    Attributes:
        stamp: The later of the two notary stamps of the record's file, in UTC (D-371).
        record: The record's identifier.
    """

    stamp: {datetime}
    record: {record_id}'''

_FINGERPRINT: Final = '''Fingerprint = {new_type}("Fingerprint", str)
"""The SHA-256 hash of the bytes it identifies, as 64 hexadecimal characters (D-584)."""'''

_MULTILINGUAL: Final = '''@{dataclass}(frozen=True, slots=True)
class MultilingualText:
    """A name or a text with its translations, which change together.

    The name and its translations form one value (Object-Oriented Analysis and Design for
    Information Systems, §8.2.5). The original is never empty, and a missing translation shows the
    original as written (D-806, D-807).

    Attributes:
        original: The text as its author wrote it.
        original_language: The language of the original.
        translations: At most one translation for each language that PACHA offers.
    """

    original: str
    original_language: {language}
    translations: {mapping}[{language}, str]'''

_EXTENT: Final = '''@{dataclass}(frozen=True, slots=True)
class Extent:
    """The smallest rectangle that holds a set of positions, in WGS84 decimal degrees.

    The rule of the conceptual model: south is at most north, and west at most east.

    Attributes:
        south: The southern bound.
        west: The western bound.
        north: The northern bound.
        east: The eastern bound.
    """

    south: float
    west: float
    north: float
    east: float'''

_ESTIMATE: Final = '''@{dataclass}(frozen=True, slots=True)
class Estimate:
    """A figure with its 95% range, counted in independent units such as tracks (D-838).

    The rule of the conceptual model: low is at most value, and value at most high. The range
    travels with its figure as one value (Object-Oriented Analysis and Design for Information
    Systems, §8.2.5 and §11.11).

    Attributes:
        value: The figure.
        low: The lower end of its 95% range.
        high: The upper end of its 95% range.
    """

    value: float
    low: float
    high: float'''

_SCHEDULE: Final = '''@{dataclass}(frozen=True, slots=True)
class Schedule:
    """When a calibration runs again: a frequency, a day and an hour, given together.

    The rule of the conceptual model: the day runs from 1 to 7 for every week and from 1 to 28 for
    every month, and the hour from 0 to 23 (Object-Oriented Analysis and Design for Information
    Systems, §8.2.5 and §11.2).

    Attributes:
        frequency: Every week or every month.
        day: The day of the week or of the month.
        hour: The hour of the day.
    """

    frequency: {frequency}
    day: int
    hour: int'''

_VERDICT: Final = '''class Verdict({enum}):
    """The verdict of a record's arrival check, which every computer reaches alike.

    A record that passes the check counts. A record that fails stays in the history, marked
    not counted with its reason, and a coordinator may count it after all by a signed act of
    her own (D-370).
    """

    COUNTS = "counts"
    NOT_COUNTED = "not counted"'''
