"""The rules of the observation fields that need no file and no clock (UC-43).

An organisation defines the fields that annotators answer and the values of each list. The rules
here decide which names collide, what a draft must hold and how a draft becomes a wording. They
read nothing from the module's file, so a test checks them on any input; the service and the
handlers of ``pacha.annotation.field_records`` carry them out.
"""

from collections.abc import Iterable
from typing import Final

from pacha.annotation.versions import normal_wording
from pacha.shared_kernel.dtos import LocalisedText, ObservationFieldDraft, ValueDraft
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    InterfaceLanguage,
    LevelOfMeasurement,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.values import MultilingualText

# The error names the parameter that holds the draft, as the catalog names it, so the local API's
# answer tells the screen which input broke a rule (S1 of D-1061).
_INPUT: Final = "field"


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
