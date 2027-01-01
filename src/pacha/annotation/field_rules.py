"""The rules of the observation fields that need no file and no clock (UC-43).

An organisation defines the fields that annotators answer and the values of each list. The rules
here decide which names collide, what a draft must hold and how a draft becomes a wording. They
read nothing from the module's file, so a test checks them on any input; the service and the
handlers of ``pacha.annotation.field_records`` carry them out.
"""

import dataclasses
import enum
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Final, overload

from pacha.annotation.versions import normal_wording
from pacha.shared_kernel.dtos import (
    LocalisedText,
    ObservationFieldChange,
    ObservationFieldDraft,
    SpeciesThreat,
    TextChange,
    ValueDraft,
)
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    InterfaceLanguage,
    LevelOfMeasurement,
    TaxonRank,
    ThreatCategory,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from pacha.shared_kernel.values import MultilingualText

# The error names the parameter that holds the draft, as the catalog names it, so the local API's
# answer tells the screen which input broke a rule (S1 of D-1061).
_INPUT: Final = "field"
_CHANGES_INPUT: Final = "changes"
_GIVEN_VERSION: Final = 5
_WORDS_OF_A_BINOMIAL: Final = 2


class TextPurpose(enum.StrEnum):
    """What a text change writes, as the contract of update_observation_field names it."""

    NAME = "name"
    DESCRIPTION = "description"
    DEFINITION = "definition"


# The purposes that each target takes (UC-43 main-update.1): a field has a name and a
# description, and a value has a name and a one-line definition.
_FIELD_PURPOSES: Final = frozenset({TextPurpose.NAME.value, TextPurpose.DESCRIPTION.value})
_VALUE_PURPOSES: Final = frozenset({TextPurpose.NAME.value, TextPurpose.DEFINITION.value})


def is_given(entity: uuid.UUID) -> bool:
    """Tell whether PACHA gave the field or value to its organisation, which no record created.

    PACHA derives the identifier of each default field and value from the founding record, as a
    UUID of version 5, and every record's identifier is a UUID of version 7 (D-580). The first
    change of a given entity therefore names no record that it replaces, and its body's version
    is 2.

    Args:
        entity: The field, value or setting.

    Returns:
        True for a default field or value.
    """
    return entity.version == _GIVEN_VERSION


def level_for(kind: FieldKind) -> LevelOfMeasurement:
    """Give the level of measurement that PACHA sets from a field's kind (UC-43 main-create.1).

    A number is measured on a ratio scale. The other kinds hold names, so they are nominal. An
    organisation never gives the level, since a wrong one would change the agreement measure of
    every answer (D-704).

    Args:
        kind: The field's kind.

    Returns:
        The level.
    """
    return LevelOfMeasurement.RATIO if kind is FieldKind.NUMBER else LevelOfMeasurement.NOMINAL


def names_of(wording: MultilingualText) -> frozenset[str]:
    """Give the names that a wording holds, in every language, in the form that I-72 compares.

    Two names are the same when they differ only in letter case, in the Unicode form of their
    accents or in the spaces between words.

    Args:
        wording: A name with its translations.

    Returns:
        The compared form of the original and of each translation.
    """
    return frozenset(
        normal_wording(text) for text in (wording.original, *wording.translations.values())
    )


def holds_name(wording: MultilingualText, names: frozenset[str]) -> bool:
    """Tell whether a wording holds any of the compared names, in any of its languages.

    Args:
        wording: The holder's name with its translations.
        names: The compared names that another field or value wants (``names_of``).

    Returns:
        True when the two share a name (I-72, UC-43 E1).
    """
    return not names_of(wording).isdisjoint(names)


def wording_of(
    original: str, language: InterfaceLanguage, translations: Iterable[LocalisedText]
) -> MultilingualText:
    """Join a name and its translations into one wording (UC-43 main-create.1; D-806, D-807).

    A translation that is empty or repeats the language of the original is left out, because a
    missing translation shows the name as written.

    Args:
        original: The text as the author wrote it.
        language: The language of the original.
        translations: The texts in the other languages.

    Returns:
        The wording, whose texts have one space between words.
    """
    return MultilingualText(
        original=" ".join(original.split()),
        original_language=language,
        translations={
            each.language: " ".join(each.text.split())
            for each in translations
            if each.language is not language and each.text.strip()
        },
    )


def definition_of(
    language: InterfaceLanguage, definitions: Iterable[LocalisedText]
) -> MultilingualText | None:
    """Join the one-line definitions of a value into one wording, or None for no definition.

    The definition in the language of the value's name is the original. A draft that gives
    definitions only in other languages takes the first as its original, so the wording is never
    without one (D-807, D-808).

    Args:
        language: The language of the value's name.
        definitions: The definitions the draft gives, one per language.

    Returns:
        The wording, or None when the draft gives no definition.
    """
    written = [each for each in definitions if each.text.strip()]
    if not written:
        return None
    original = next((each for each in written if each.language is language), written[0])
    return wording_of(original.text, original.language, written)


def repeated_value_name(rows: Iterable[ValueDraft]) -> str | None:
    """Find the first row whose name an earlier row of the same list holds already (I-72).

    Two values of one field never share a name, in any language and whatever the capitals. A row
    without a name is no value, so it never repeats.

    Args:
        rows: The rows of the list, in the order the actor wrote them.

    Returns:
        The name of the first row that repeats an earlier one, or None when the names differ.
    """
    taken: set[str] = set()
    for row in rows:
        if not row.name.strip():
            continue
        names = names_of(wording_of(row.name, row.original_language, row.name_translations))
        if not names.isdisjoint(taken):
            return row.name
        taken |= names
    return None


def refuse_unfit_draft(draft: ObservationFieldDraft) -> None:
    """Refuse a draft that breaks what PACHA's screen assures before it saves (UC-43 main-create.1).

    The screen offers a number field only with its unit, range and tolerance, one answer per
    animal and no list of values, and offers no second species field (P3 and P4 of
    create_observation_field; I-15, I-50). A call that comes round the screen is refused here, so
    that no record holds a field that I-15 or I-50 forbids.

    Args:
        draft: The draft of the new field.

    Raises:
        InvalidInputError: The draft is a species field, or a number field without its unit,
            range or tolerance, with several answers or with a list of values, or an individual
            field with a list of values, or a name that is empty.
    """
    problem = _problem_of(draft)
    if problem is not None:
        raise InvalidInputError(_INPUT, problem)


def _problem_of(draft: ObservationFieldDraft) -> str | None:
    # Each pair holds a rule and its reason in one table, so a new rule is one more line and no
    # working line changes (C13 of D-1066). The first broken rule gives the message.
    rules = [
        (not draft.name.strip(), "its name is empty"),
        (draft.kind is FieldKind.SPECIES, "the organisation has its species field already (I-50)"),
        (
            draft.kind is FieldKind.INDIVIDUAL and bool(draft.values),
            "an individual field holds no list of values (I-50)",
        ),
        *(_number_rules(draft) if draft.kind is FieldKind.NUMBER else _list_rules(draft)),
    ]
    return next((reason for broken, reason in rules if broken), None)


def _list_rules(draft: ObservationFieldDraft) -> list[tuple[bool, str]]:
    has_number = draft.unit is not None or draft.range is not None or draft.tolerance is not None
    return [(has_number, "only a number field has a unit, a range and a tolerance (I-15)")]


def _number_rules(draft: ObservationFieldDraft) -> list[tuple[bool, str]]:
    unit_missing = draft.unit is None or not draft.unit.strip()
    return [
        (
            unit_missing or draft.range is None,
            "a number field needs its unit and its range (D-803)",
        ),
        (
            draft.tolerance is None or draft.tolerance < 0,
            "a number field needs a tolerance of at least 0 (D-803)",
        ),
        (
            draft.range is not None and draft.range.lowest > draft.range.highest,
            "the lowest of its range is above the highest (D-803)",
        ),
        (
            bool(draft.values) or bool(draft.values_per_answer),
            "a number field takes one value per answer and holds no list of values (I-15)",
        ),
        (
            draft.answer_granularity is not AnswerGranularity.ONE_ANSWER_PER_ANIMAL,
            "a number field takes one answer per animal (D-804)",
        ),
    ]


@overload
def with_text(
    wording: MultilingualText, language: InterfaceLanguage, text: str
) -> MultilingualText: ...


@overload
def with_text(
    wording: MultilingualText | None, language: InterfaceLanguage, text: str
) -> MultilingualText | None: ...


def with_text(
    wording: MultilingualText | None, language: InterfaceLanguage, text: str
) -> MultilingualText | None:
    """Replace the text of one language in a wording (UC-43 main-update.1, Q8 to Q11).

    A text in the wording's original language replaces the original. A text in another language
    replaces that translation, or removes it when the text is empty, since a missing translation
    shows the original (D-806). A wording that does not exist yet starts with the text as its
    original, which only a description or a definition can lack.

    Args:
        wording: The current wording, or None when the field or value has none.
        language: The language that she wrote.
        text: What she wrote there.

    Returns:
        The new wording, whose texts have one space between words; None when there was no wording
        and she wrote nothing.

    Raises:
        InvalidInputError: The text is empty and replaces the original, which is never empty.
    """
    written = " ".join(text.split())
    if wording is None:
        if not written:
            return None
        return MultilingualText(original=written, original_language=language, translations={})
    if language is wording.original_language:
        if not written:
            message = "the original text of a name, a description or a definition is never empty"
            raise InvalidInputError(_CHANGES_INPUT, message)
        return dataclasses.replace(wording, original=written)
    translations = {
        each: kept for each, kept in wording.translations.items() if each is not language
    }
    if written:
        translations[language] = written
    return dataclasses.replace(wording, translations=translations)


def texts_for(
    changes: Iterable[TextChange], purpose: TextPurpose, value: FieldValueId | None
) -> list[TextChange]:
    """Pick the text changes that write one purpose of the field or of one value, in order.

    Args:
        changes: The text changes of the whole change.
        purpose: What they write.
        value: The value they write; None for the field itself.

    Returns:
        The matching changes, in the order she gave them, so a later one replaces an earlier
        one of the same language.
    """
    return [each for each in changes if each.value == value and each.purpose == purpose.value]


@overload
def reworded(current: MultilingualText, texts: Iterable[TextChange]) -> MultilingualText: ...


@overload
def reworded(
    current: MultilingualText | None, texts: Iterable[TextChange]
) -> MultilingualText | None: ...


def reworded(
    current: MultilingualText | None, texts: Iterable[TextChange]
) -> MultilingualText | None:
    """Apply text changes, one after the other, to a name, a description or a definition.

    Args:
        current: The wording now, or None for a field or value that has none.
        texts: The changes that write it, from ``texts_for``.

    Returns:
        The wording after the changes; ``current`` when there are none.
    """
    wording = current
    for each in texts:
        wording = with_text(wording, each.language, each.text)
    return wording


@dataclasses.dataclass(frozen=True, slots=True)
class NameClash:
    """A name that a change gives and the name that holds it already (UC-43 E1).

    Attributes:
        written: The name that the change gives, as she wrote it.
        holder: The name of the value or species that holds it, as its author wrote it, so the
            refusal can say which one (UC-43 E1, step 1).
    """

    written: str
    holder: str


@dataclasses.dataclass(frozen=True, slots=True)
class SpeciesName:
    """A species' common name beside its scientific name.

    Attributes:
        common: The name that the species' value shows, as its author wrote it.
        scientific: The scientific name, as written.
    """

    common: str
    scientific: str


class HeldNames:
    """The names that fields, values and species hold, each with the text of its holder.

    A name is the compared form of ``names_of`` or ``normal_wording``, so two names that differ
    only in capitals, accents or spaces are one (I-72). The first holder of a name keeps it.
    """

    def __init__(self) -> None:
        """Start with no name held."""
        self._holders: dict[str, str] = {}

    def hold(self, names: Iterable[str], holder: str) -> None:
        """Record that a holder holds each name, unless an earlier holder holds it.

        Args:
            names: The compared names.
            holder: The name of the value, field or species that holds them, such as «Puma».
        """
        for name in names:
            self._holders.setdefault(name, holder)

    def holder_of(self, names: Iterable[str]) -> str | None:
        """Find the holder of the first name that is held.

        Args:
            names: The compared names that someone wants.

        Returns:
            The holder, or None when every name is free. The names go in sorted order, so a
            wording that clashes with two holders always names the same one.
        """
        return next((self._holders[name] for name in sorted(names) if name in self._holders), None)


def clashing_name(
    kept: Iterable[MultilingualText], new: Iterable[MultilingualText]
) -> NameClash | None:
    """Find the first new wording that holds a name which a kept or an earlier new wording holds.

    Two names are the same in any language and whatever the capitals (I-72). Two kept wordings
    never clash with each other here, since they stood side by side before the change.

    Args:
        kept: The names of the values that the change leaves as they are.
        new: The names that the change adds or writes, in the order she gave them.

    Returns:
        The first new wording whose name clashes, with the wording that holds it; None when
        every new name is free.
    """
    taken = HeldNames()
    for wording in kept:
        taken.hold(names_of(wording), wording.original)
    for wording in new:
        names = names_of(wording)
        held = taken.holder_of(names)
        if held is not None:
            return NameClash(wording.original, held)
        taken.hold(names, wording.original)
    return None


def clashing_scientific_name(
    kept: Iterable[SpeciesName], new: Iterable[SpeciesName]
) -> NameClash | None:
    """Find the first new scientific name that a kept or an earlier new species holds already.

    Names compare whatever their capitals and spaces, so «puma  concolor» is «Puma concolor».

    Args:
        kept: The species that the organisation holds, retired ones too.
        new: The species that the change adds, in the order she gave them.

    Returns:
        The first new scientific name that clashes, with the common name of the species that
        holds it, or None when every new name is free (UC-43 E1).
    """
    taken = HeldNames()
    for species in kept:
        taken.hold([normal_wording(species.scientific)], species.common)
    for species in new:
        compared = [normal_wording(species.scientific)]
        held = taken.holder_of(compared)
        if held is not None:
            return NameClash(species.scientific, held)
        taken.hold(compared, species.common)
    return None


type GroupKey = tuple[TaxonRank, str]
"""A group's rank and its compared name, which tell two groups apart (D-768)."""


@dataclasses.dataclass(frozen=True, slots=True)
class GroupName:
    """The name and rank of a class, an order or a family that a row writes (D-768).

    Attributes:
        rank: Class, order or family.
        name: The name as the table writes it, with one space between words.
    """

    rank: TaxonRank
    name: str

    @property
    def key(self) -> GroupKey:
        """Give what tells two groups apart: the rank and the compared name."""
        return self.rank, normal_wording(self.name)


def groups_of(row: ValueDraft) -> tuple[GroupName, ...]:
    """Give the class, the order and the family that a row writes, from the widest to the finest.

    Args:
        row: The value that the row gives.

    Returns:
        The groups that the row names; a rank that the row leaves empty gives none.
    """
    written = (
        (TaxonRank.CLASS, row.taxon_class),
        (TaxonRank.ORDER, row.taxon_order),
        (TaxonRank.FAMILY, row.taxon_family),
    )
    return tuple(
        GroupName(rank, " ".join(name.split())) for rank, name in written if name and name.strip()
    )


def finest_group(row: ValueDraft) -> GroupName | None:
    """Give the group that a species joins: its family, else its order, else its class.

    Args:
        row: The value that the row gives.

    Returns:
        The finest group that the row names, or None when it names none; a species with no group
        counts at no rank above its genus (D-293).
    """
    named = groups_of(row)
    return named[-1] if named else None


def rank_of(scientific_name: str, groups: Sequence[GroupName] = ()) -> TaxonRank:
    """Give the rank that a scientific name denotes: a binomial a species, one word a genus.

    The design asks for «the rank of its name» and gives no table of ranks, so the rule reads
    what the name and its row show (UC-43 V2, D-293). A row whose name repeats its own family,
    order or class is that group: Felidae in a row of the family Felidae is a family. Read as a
    genus, it would vote against every genus of its own family.

    Args:
        scientific_name: The name, such as «Tapirus pinchaque» or «Tapirus».
        groups: The class, order and family that the row writes (``groups_of``).

    Returns:
        The rank of the row's group that has this name, else the species for a name of two words
        or more and the genus for a name of one.
    """
    repeated = [group.rank for group in groups if group.key[1] == normal_wording(scientific_name)]
    if repeated:
        # The groups run from the widest to the finest, and the finest says the most.
        return repeated[-1]
    return (
        TaxonRank.SPECIES
        if len(scientific_name.split()) >= _WORDS_OF_A_BINOMIAL
        else TaxonRank.GENUS
    )


class Refusal(enum.StrEnum):
    """Why a row of a table is refused and adds no value (UC-43 E1.2)."""

    NAME_HELD_BY_VALUE = "another value of the field holds the name"
    NAME_HELD_BY_FIELD = "a field of the organisation holds the name"
    SCIENTIFIC_NAME_HELD = "another species holds the scientific name"
    NO_NAME = "the row gives no name"
    NO_SCIENTIFIC_NAME = "the row gives no scientific name"


@dataclasses.dataclass(frozen=True, slots=True)
class RefusedRow:
    """A row that adds no value, with the rule that refused it (UC-43 E1.2).

    Attributes:
        name: The row's name as written, or its scientific name or first cell when it gives none.
        why: The rule that refused it.
        holder: The field, value or species that holds the name, or None for a row that lacks a
            cell that the field needs.
    """

    name: str
    why: Refusal
    holder: str | None = None


def refuse_unfit_change(
    changes: ObservationFieldChange,
    *,
    fixed: bool,
    kind: FieldKind,
    values: Collection[FieldValueId],
    retired: Collection[FieldValueId],
) -> None:
    """Refuse a change that breaks what PACHA's screen assures before it saves (UC-43 Update).

    The screen offers no rename or retirement of a fixed field, writes only the texts that its
    target has, names only values of the field, and gives values only to a list field and to the
    species field, each species with its scientific name (P3 and P4 of update_observation_field;
    D-802, I-15). It lists only species of the species field, lists no retired species and never
    moves one species both ways (D-284). A call that comes round the screen is refused here, so
    that no record holds what those rules forbid.

    Args:
        changes: The change she wants to save.
        fixed: Whether the field is one of PACHA's two fixed fields.
        kind: The field's kind.
        values: The identifiers of the field's values, retired ones included.
        retired: The identifiers of the values that are retired now.

    Raises:
        InvalidInputError: The change renames or retires a fixed field, writes a purpose that its
            target lacks, names a value that the field does not hold, adds values to a number
            or an individual field, adds a species without its scientific name, lists a value of
            another field than the species field or a retired species, or lists and unlists one
            species at once.
    """
    problem = _problem_of_change(
        changes, fixed=fixed, kind=kind, values=frozenset(values)
    ) or _problem_of_the_list(changes, kind=kind, retired=frozenset(retired))
    if problem is not None:
        raise InvalidInputError(_CHANGES_INPUT, problem)


def _problem_of_change(
    changes: ObservationFieldChange,
    *,
    fixed: bool,
    kind: FieldKind,
    values: frozenset[FieldValueId],
) -> str | None:
    # Each pair holds a rule and its reason, as in _problem_of, so a new rule is one more line.
    named = {each.value for each in changes.text_changes if each.value is not None}
    named |= changes.species_joining_list | changes.species_leaving_list
    takes_values = kind in {FieldKind.LIST_OF_VALUES, FieldKind.SPECIES}
    rules = [
        (
            fixed
            and (changes.field_retired or any(each.value is None for each in changes.text_changes)),
            "PACHA keeps this field fixed, so it is neither renamed nor retired (D-802, I-15)",
        ),
        (
            any(
                each.purpose not in (_FIELD_PURPOSES if each.value is None else _VALUE_PURPOSES)
                for each in changes.text_changes
            ),
            "a field takes a name and a description, and a value a name and a definition",
        ),
        (
            not (named | changes.retired_values) <= values,
            "a value that the change names does not belong to the field",
        ),
        (
            bool(changes.added_values) and not takes_values,
            "only a list field and the species field take values (I-15)",
        ),
        (
            kind is FieldKind.SPECIES
            and any(not (each.scientific_name or "").strip() for each in changes.added_values),
            "a species is added with its scientific name (UC-43 V2)",
        ),
    ]
    return next((reason for broken, reason in rules if broken), None)


def _problem_of_the_list(
    changes: ObservationFieldChange, *, kind: FieldKind, retired: frozenset[FieldValueId]
) -> str | None:
    # The rules of the two sets that change the list of species identified individually
    # (D-284). _problem_of_change already refused a value that the field does not hold.
    joining, leaving = changes.species_joining_list, changes.species_leaving_list
    rules = [
        (
            bool(joining | leaving) and kind is not FieldKind.SPECIES,
            "only a species of the species field is identified individually (D-284)",
        ),
        (
            bool(joining & (retired | changes.retired_values)),
            "a species that joins the list is current, and this one is retired (D-284)",
        ),
        (bool(joining & leaving), "a species cannot join and leave the list in one change"),
    ]
    return next((reason for broken, reason in rules if broken), None)


def name_dependents(dependents: Sequence[str], field: str) -> str:
    """Name the fields that depend on a field, with a verb that agrees with their number.

    The refusals of a retirement and of a deletion name the same dependents (UC-43 E11). An error
    message is a text that a person reads, so it is grammatical for one dependent and for several
    (D-1063).

    Args:
        dependents: The names of the fields that depend on it, at least one.
        field: The name of the field that they depend on.

    Returns:
        «Lleva cría» depends on «Largo de la cola» for one dependent, and «A», «B» depend on «X»
        for several.
    """
    named = ", ".join(f"«{each}»" for each in dependents)
    verb = "depends" if len(dependents) == 1 else "depend"
    return f"{named} {verb} on «{field}»"


def dependency_circle(
    field: ObservationFieldId,
    chosen: Iterable[ObservationFieldId],
    depends_on: Mapping[ObservationFieldId, Collection[ObservationFieldId]],
) -> list[ObservationFieldId] | None:
    """Find a circle that the chosen dependencies would close through the fields they depend on.

    The walk follows the dependencies of the other fields as they stand, and stops at the field
    itself, whose own dependencies the change replaces (UC-43 E9, I-14, D-805).

    Args:
        field: The field whose dependencies change.
        chosen: The fields that it will depend on.
        depends_on: What each other field depends on now.

    Returns:
        The circle from the field back to itself, such as «Sexo, Lleva cría, Sexo», or None when
        the new dependencies close none. The first circle in the order of the identifiers.
    """
    for first in sorted(chosen, key=str):
        path = _path_to(first, field, depends_on, set())
        if path is not None:
            return [field, *path]
    return None


def _path_to(
    start: ObservationFieldId,
    goal: ObservationFieldId,
    depends_on: Mapping[ObservationFieldId, Collection[ObservationFieldId]],
    seen: set[ObservationFieldId],
) -> list[ObservationFieldId] | None:
    if start == goal:
        return [goal]
    if start in seen:
        return None
    seen.add(start)
    for next_field in sorted(depends_on.get(start, ()), key=str):
        path = _path_to(next_field, goal, depends_on, seen)
        if path is not None:
            return [start, *path]
    return None


def most_threatened(
    settings: Iterable[SpeciesThreat], values: Collection[FieldValueId]
) -> SpeciesThreat | None:
    """Pick the setting of the most threatened species among the values that a merge replaces.

    A species is more threatened when either of its two categories stands higher on the scale of
    ``ThreatCategory``, which runs from Extinct down to Not Evaluated, and a species with no
    category stands below them all. Of two equal species the one that is sensitive wins, and then
    the lower identifier, so that the same values always give the same setting (UC-43 V3, D-946).

    Args:
        settings: The threat settings of the rule version in force.
        values: The values that the merge or the split replaces.

    Returns:
        The setting of the most threatened species among them; None when the version gives none of
        them a setting.
    """
    held = {str(each) for each in values}
    return min(
        (each for each in settings if str(each.species) in held),
        key=lambda each: (_severity(each), not each.sensitive, str(each.species)),
        default=None,
    )


def _severity(setting: SpeciesThreat) -> int:
    # The index on the scale of ThreatCategory; a missing category stands one place below its end
    # (D-946).
    scale = tuple(ThreatCategory)
    return min(
        scale.index(category) if category is not None else len(scale)
        for category in (setting.iucn, setting.national)
    )
