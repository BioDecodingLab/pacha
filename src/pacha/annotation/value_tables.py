"""A table of values that an expert or a coordinator gives a list field (UC-43 V2, E1.2, E7).

The screen reads the file into a ``ValueTable`` of headings and cells before it calls the
command, so nothing here opens a file (B1 of add_field_values). This module finds the part that
each heading names, turns each row into the ``ValueDraft`` that ``add_values`` takes, and decides
which rows the field takes and which it refuses. It reads no file and no clock, so a test checks
each rule on any table.

A heading names its part in Spanish or in English, whatever its capitals and accents. The design
fixes no list of headings, so ``_HEADINGS`` holds the ones that PACHA reads (UC-43 E7).
"""

import dataclasses
import enum
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import Final

from pacha.annotation.field_rules import (
    GroupKey,
    GroupName,
    HeldNames,
    Refusal,
    RefusedRow,
    SpeciesName,
    groups_of,
    names_of,
)
from pacha.annotation.versions import normal_wording
from pacha.shared_kernel.dtos import LocalisedText, ValueDraft, ValueTable
from pacha.shared_kernel.enumerations import (
    FieldKind,
    InterfaceLanguage,
    ThreatCategory,
    ThreatList,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId
from pacha.shared_kernel.values import MultilingualText

# The error names the parameter that the rule refuses, as the catalog names it, so the local API's
# answer tells the screen which input broke it (S1 of D-1061).
_FIELD_INPUT: Final = "field"
_VALUES_INPUT: Final = "values"
_SPANISH: Final = InterfaceLanguage.SPANISH
_ENGLISH: Final = InterfaceLanguage.ENGLISH


class Part(enum.StrEnum):
    """What a column of the table gives about each value."""

    NAME = "name"
    DEFINITION = "definition"
    SCIENTIFIC_NAME = "scientific name"
    CLASS = "class"
    ORDER = "order"
    FAMILY = "family"
    IUCN_CATEGORY = "IUCN category"
    NATIONAL_CATEGORY = "national category"
    FEEDING_GUILD = "feeding guild"
    CAMTRAP_TERM = "Camtrap DP term"


@dataclasses.dataclass(frozen=True, slots=True)
class _Column:
    """The part that a heading names and, for a text, the language that it is written in."""

    part: Part
    language: InterfaceLanguage | None = None


# The headings are in the compared form of ``heading_key``: lower case, no accents, one space.
_HEADINGS: Final[Mapping[str, _Column]] = MappingProxyType(
    {
        "nombre": _Column(Part.NAME, _SPANISH),
        "nombre comun": _Column(Part.NAME, _SPANISH),
        "name": _Column(Part.NAME, _ENGLISH),
        "common name": _Column(Part.NAME, _ENGLISH),
        "definicion": _Column(Part.DEFINITION, _SPANISH),
        "definition": _Column(Part.DEFINITION, _ENGLISH),
        "nombre cientifico": _Column(Part.SCIENTIFIC_NAME),
        "scientific name": _Column(Part.SCIENTIFIC_NAME),
        "clase": _Column(Part.CLASS),
        "class": _Column(Part.CLASS),
        "orden": _Column(Part.ORDER),
        "order": _Column(Part.ORDER),
        "familia": _Column(Part.FAMILY),
        "family": _Column(Part.FAMILY),
        "categoria uicn": _Column(Part.IUCN_CATEGORY),
        "uicn": _Column(Part.IUCN_CATEGORY),
        "iucn category": _Column(Part.IUCN_CATEGORY),
        "iucn": _Column(Part.IUCN_CATEGORY),
        "categoria nacional": _Column(Part.NATIONAL_CATEGORY),
        "nacional": _Column(Part.NATIONAL_CATEGORY),
        "national category": _Column(Part.NATIONAL_CATEGORY),
        "national": _Column(Part.NATIONAL_CATEGORY),
        "gremio trofico": _Column(Part.FEEDING_GUILD),
        "gremio": _Column(Part.FEEDING_GUILD),
        "feeding guild": _Column(Part.FEEDING_GUILD),
        "guild": _Column(Part.FEEDING_GUILD),
        "termino camtrap dp": _Column(Part.CAMTRAP_TERM),
        "camtrap dp term": _Column(Part.CAMTRAP_TERM),
        "camtrap term": _Column(Part.CAMTRAP_TERM),
    }
)

# The categories of the IUCN list and of the national list, which PACHA reads on the same scale
# (D-946). A cell names one by its English name, its code or its Spanish name, in either gender.
# Any other text, such as «VU A2cd», gives no proposal and leaves the row as it is (UC-43 V2.1).
_CATEGORIES: Final[Mapping[str, ThreatCategory]] = MappingProxyType(
    {
        **{category.value.casefold(): category for category in ThreatCategory},
        "ex": ThreatCategory.EXTINCT,
        "ew": ThreatCategory.EXTINCT_IN_THE_WILD,
        "cr": ThreatCategory.CRITICALLY_ENDANGERED,
        "en": ThreatCategory.ENDANGERED,
        "vu": ThreatCategory.VULNERABLE,
        "nt": ThreatCategory.NEAR_THREATENED,
        "lc": ThreatCategory.LEAST_CONCERN,
        "dd": ThreatCategory.DATA_DEFICIENT,
        "ne": ThreatCategory.NOT_EVALUATED,
        "extinto": ThreatCategory.EXTINCT,
        "extinta": ThreatCategory.EXTINCT,
        "extinto en estado silvestre": ThreatCategory.EXTINCT_IN_THE_WILD,
        "extinta en estado silvestre": ThreatCategory.EXTINCT_IN_THE_WILD,
        "en peligro critico": ThreatCategory.CRITICALLY_ENDANGERED,
        "en peligro": ThreatCategory.ENDANGERED,
        "casi amenazado": ThreatCategory.NEAR_THREATENED,
        "casi amenazada": ThreatCategory.NEAR_THREATENED,
        "preocupacion menor": ThreatCategory.LEAST_CONCERN,
        "datos insuficientes": ThreatCategory.DATA_DEFICIENT,
        "no evaluado": ThreatCategory.NOT_EVALUATED,
        "no evaluada": ThreatCategory.NOT_EVALUATED,
    }
)


# The refusals that name a holder: the query get_value_import_result reports these names as «already
# in use» and no others (UC-43 E1.2, V2.2).
_IN_USE: Final = frozenset(
    {Refusal.NAME_HELD_BY_VALUE, Refusal.NAME_HELD_BY_FIELD, Refusal.SCIENTIFIC_NAME_HELD}
)


@dataclasses.dataclass(frozen=True, slots=True)
class TableRow:
    """One row of the table as the headings read it.

    Attributes:
        draft: The value that the row gives.
        label: What names the row to a person when it is refused.
    """

    draft: ValueDraft
    label: str


@dataclasses.dataclass(frozen=True, slots=True)
class TableRows:
    """The rows of a table that the field takes and the rows that it refuses.

    Every row of the table is in exactly one of the two, and each keeps the order of the table.

    Attributes:
        free: The values to add.
        refused: The rows that add nothing, each with its reason.
    """

    free: tuple[ValueDraft, ...]
    refused: tuple[RefusedRow, ...]

    @property
    def in_use(self) -> tuple[RefusedRow, ...]:
        """Give the rows refused because a value, a field or a species already holds a name."""
        return tuple(each for each in self.refused if each.why in _IN_USE)

    @property
    def incomplete(self) -> tuple[RefusedRow, ...]:
        """Give the rows refused because they lack a cell that the field needs."""
        return tuple(each for each in self.refused if each.why not in _IN_USE)


def heading_key(heading: str) -> str:
    """Write a heading as the comparison of two headings reads it.

    Args:
        heading: The heading as the file writes it.

    Returns:
        The heading in lower case, without accents, with one space between words.
    """
    plain = "".join(
        each for each in unicodedata.normalize("NFKD", heading) if not unicodedata.combining(each)
    )
    return " ".join(plain.replace("_", " ").replace("-", " ").casefold().split())


def _columns_of(table: ValueTable) -> dict[Part, list[tuple[int, _Column]]]:
    # A part may come in two languages, such as a Spanish and an English name, so each part keeps
    # every column that names it, in the order of the file.
    found: dict[Part, list[tuple[int, _Column]]] = {}
    for place, heading in enumerate(table.column_names):
        column = _HEADINGS.get(heading_key(heading))
        if column is not None:
            found.setdefault(column.part, []).append((place, column))
    return found


def missing_column(table: ValueTable, kind: FieldKind) -> Part | None:
    """Find the column that the table lacks for the field's kind.

    Every value needs a name, and a species needs its scientific name too (UC-43 E7).

    Args:
        table: The table that the screen read from the file.
        kind: The kind of the field that takes the values.

    Returns:
        The part that no heading names, or None when the table has what the kind needs.
    """
    found = _columns_of(table)
    needed = [Part.NAME, *([Part.SCIENTIFIC_NAME] if kind is FieldKind.SPECIES else [])]
    return next((part for part in needed if part not in found), None)


def _cell(row: Sequence[str], place: int) -> str:
    # A row may hold fewer cells than the table has headings; the missing cells are empty.
    return " ".join(row[place].split()) if place < len(row) else ""


def _text(row: Sequence[str], columns: Mapping[Part, list[tuple[int, _Column]]], part: Part) -> str:
    # The first column that names the part and holds a text gives it.
    return next(
        (written for place, _ in columns.get(part, []) if (written := _cell(row, place))),
        "",
    )


def category_of(cell: str) -> ThreatCategory | None:
    """Read a threat category from a cell.

    Args:
        cell: The cell's text: an English name, a code such as «VU» or a Spanish name.

    Returns:
        The category, or None when the cell names none.
    """
    return _CATEGORIES.get(heading_key(cell))


def read_rows(table: ValueTable) -> list[TableRow]:
    """Read each row of the table as the value that it gives, and leave out the blank rows.

    The language of the first name column is the language of the value's name, and a name in the
    other language is its translation. A blank row, such as the empty last line of a pasted
    table, gives no value and is no row to refuse.

    Args:
        table: The table that the screen read from the file.

    Returns:
        The rows in the order of the table.
    """
    columns = _columns_of(table)
    name_columns = columns.get(Part.NAME, [])
    original = name_columns[0][1].language if name_columns else None
    language = original or _SPANISH
    return [
        _read(row.cells, columns, language)
        for row in table.rows
        if any(cell.strip() for cell in row.cells)
    ]


def _names_in(
    cells: Sequence[str],
    columns: Mapping[Part, list[tuple[int, _Column]]],
    language: InterfaceLanguage,
) -> dict[InterfaceLanguage, str]:
    # Two columns that name a part in one language give the text of the first.
    names: dict[InterfaceLanguage, str] = {}
    for place, column in columns.get(Part.NAME, []):
        if written := _cell(cells, place):
            names.setdefault(column.language or language, written)
    return names


def _read(
    cells: Sequence[str],
    columns: Mapping[Part, list[tuple[int, _Column]]],
    language: InterfaceLanguage,
) -> TableRow:
    names = _names_in(cells, columns, language)
    # A row that gives its name only in the other language has that language for its original.
    original = language if language in names else next(iter(names), language)
    draft = ValueDraft(
        name=names.get(original, ""),
        original_language=original,
        name_translations=tuple(
            LocalisedText(language=other, text=written)
            for other, written in names.items()
            if other is not original
        ),
        definitions=tuple(
            LocalisedText(language=column.language or language, text=written)
            for place, column in columns.get(Part.DEFINITION, [])
            if (written := _cell(cells, place))
        ),
        camtrap_term=_text(cells, columns, Part.CAMTRAP_TERM) or None,
        scientific_name=_text(cells, columns, Part.SCIENTIFIC_NAME) or None,
        taxon_class=_text(cells, columns, Part.CLASS) or None,
        taxon_order=_text(cells, columns, Part.ORDER) or None,
        taxon_family=_text(cells, columns, Part.FAMILY) or None,
        iucn_category=category_of(_text(cells, columns, Part.IUCN_CATEGORY)),
        national_category=category_of(_text(cells, columns, Part.NATIONAL_CATEGORY)),
        feeding_guild=_text(cells, columns, Part.FEEDING_GUILD) or None,
    )
    # A read row has a cell with text, so the last choice of the label always finds one.
    label = draft.name or draft.scientific_name or next(cell for cell in cells if cell.strip())
    return TableRow(draft, " ".join(label.split()))


@dataclasses.dataclass(slots=True)
class _Held:
    """The names that the field's values, the organisation's fields and its species hold."""

    values: HeldNames = dataclasses.field(default_factory=HeldNames)
    fields: HeldNames = dataclasses.field(default_factory=HeldNames)
    scientific: HeldNames = dataclasses.field(default_factory=HeldNames)

    def refusal_of(self, row: TableRow, kind: FieldKind) -> RefusedRow | None:
        """Decide whether the row is refused, and why."""
        draft = row.draft
        if not draft.name.strip():
            return RefusedRow(row.label, Refusal.NO_NAME)
        species = kind is FieldKind.SPECIES
        if species and not (draft.scientific_name or "").strip():
            return RefusedRow(row.label, Refusal.NO_SCIENTIFIC_NAME)
        names = names_of(_wording_of(draft))
        for why, held in (
            (Refusal.NAME_HELD_BY_VALUE, self.values.holder_of(names)),
            (Refusal.NAME_HELD_BY_FIELD, self.fields.holder_of(names)),
            (
                Refusal.SCIENTIFIC_NAME_HELD,
                self.scientific.holder_of([normal_wording(draft.scientific_name or "")])
                if species
                else None,
            ),
        ):
            if held is not None:
                return RefusedRow(row.label, why, held)
        return None

    def take(self, draft: ValueDraft, kind: FieldKind) -> None:
        """Record that the field takes the row, so that a later row cannot hold its names."""
        self.values.hold(names_of(_wording_of(draft)), draft.name)
        if kind is FieldKind.SPECIES:
            self.scientific.hold([normal_wording(draft.scientific_name or "")], draft.name)


def _wording_of(draft: ValueDraft) -> MultilingualText:
    return MultilingualText(
        original=draft.name,
        original_language=draft.original_language,
        translations={each.language: each.text for each in draft.name_translations},
    )


def sort_rows(
    rows: Iterable[TableRow],
    *,
    kind: FieldKind,
    value_names: Iterable[MultilingualText],
    field_names: Iterable[MultilingualText],
    species: Iterable[SpeciesName],
) -> TableRows:
    """Decide which rows the field takes and which it refuses, one row after the other.

    A row is refused when it lacks its name, or its scientific name for the species field, when a
    value of the field or a field of the organisation holds one of its names, or when another
    species holds its scientific name. The names count in every language and whatever the
    capitals, and retired values hold theirs (UC-43 E1, I-72). A row that the field takes holds
    its names from then on, so the second of two equal rows is refused (UC-43 E1.2). A cell that
    names no known category refuses nothing and gives no proposal (UC-43 V2.1, Q16).

    Args:
        rows: The rows of the table, from ``read_rows``.
        kind: The kind of the field that takes the values.
        value_names: The names of the values that the field holds, retired ones too.
        field_names: The names of the organisation's fields, retired ones too.
        species: The species that the organisation holds, retired ones too; empty for any field
            but the species field.

    Returns:
        The rows that the field takes and the rows that it refuses.
    """
    held = _Held()
    for wording in value_names:
        held.values.hold(names_of(wording), wording.original)
    for wording in field_names:
        held.fields.hold(names_of(wording), wording.original)
    for each in species:
        held.scientific.hold([normal_wording(each.scientific)], each.common)
    free: list[ValueDraft] = []
    refused: list[RefusedRow] = []
    for row in rows:
        refusal = held.refusal_of(row, kind)
        if refusal is None:
            free.append(row.draft)
            held.take(row.draft, kind)
        else:
            refused.append(refusal)
    return TableRows(tuple(free), tuple(refused))


def unlisted_groups(rows: Iterable[ValueDraft], listed: Collection[GroupKey]) -> list[GroupName]:
    """Find the groups that the rows name and the organisation's list lacks (D-768).

    Args:
        rows: The values to add.
        listed: The key of each group that the organisation holds.

    Returns:
        Each missing group once, in the order of its first row, with the spelling of that row;
        within a row, the class comes before the order and the order before the family.
    """
    missing: dict[GroupKey, GroupName] = {}
    for row in rows:
        for group in groups_of(row):
            if group.key not in listed:
                missing.setdefault(group.key, group)
    return list(missing.values())


def threat_categories_of(row: ValueDraft) -> tuple[tuple[ThreatList, ThreatCategory], ...]:
    """Give the threat categories that a row gives, the IUCN's first, each with its list.

    Args:
        row: The value that the row gives.

    Returns:
        One pair for each category that the row gives; each becomes a proposal (D-946).
    """
    given = (
        (ThreatList.IUCN, row.iucn_category),
        (ThreatList.NATIONAL, row.national_category),
    )
    return tuple((threat_list, category) for threat_list, category in given if category is not None)


def refuse_unfit_field(*, kind: FieldKind, fixed: bool) -> None:
    """Refuse a field that takes no table of values, which PACHA's screen never offers.

    The screen offers a table only for a list field and for the species field, and offers none for
    one of PACHA's two fixed fields (P3 and P4 of add_field_values; D-802, I-15). A call that
    comes round the screen is refused here, so that no record gives a number field a value.

    Args:
        kind: The field's kind.
        fixed: Whether the field is one of PACHA's two fixed fields.

    Raises:
        InvalidInputError: The field is fixed, or its kind is neither a list of values nor the
            species.
    """
    if fixed:
        message = "PACHA keeps this field fixed, so it takes no table of values (D-802, I-15)"
        raise InvalidInputError(_FIELD_INPUT, message)
    if kind not in {FieldKind.LIST_OF_VALUES, FieldKind.SPECIES}:
        message = "only a list field and the species field take values (I-15)"
        raise InvalidInputError(_FIELD_INPUT, message)


def refuse_foreign_values(marked: Collection[FieldValueId], held: Collection[FieldValueId]) -> None:
    """Refuse a mark on a value that the field does not hold, which the screen never offers.

    Args:
        marked: The values that she marks to be seen first.
        held: The values of the field, retired ones included.

    Raises:
        InvalidInputError: A marked value does not belong to the field (P3 of
            mark_values_shown_first, UC-43 V4.1).
    """
    if not set(marked) <= set(held):
        message = "a value that she marks does not belong to the field (UC-43 V4.1)"
        raise InvalidInputError(_VALUES_INPUT, message)
