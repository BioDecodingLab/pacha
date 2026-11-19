"""The starting values of the four default list fields, pinned one by one.

A founding record must give the same rows on every computer and in every replay, so no release
edits a starting value once it ships (C52 of D-1079). These tests pin each value's names, its
definition, its Camtrap DP term and its position, as the planner decided them on 18 November
2026 (D-1114, D-807, D-808, D-353). Each test reads only the module's constants (C18 of
D-1066).
"""

import dataclasses

import pytest

from pacha.annotation.defaults import DEFAULT_FIELDS, DefaultField, DefaultValue, FieldRole
from pacha.shared_kernel.enumerations import FieldKind, InterfaceLanguage

_ENGLISH = InterfaceLanguage.ENGLISH

# Each value of the observation type, the sex and the life stage: its field, its position, its
# Spanish name, its English name and its Camtrap DP term.
_TERMED_VALUES = [
    (FieldRole.OBSERVATION_TYPE, 0, "Animal", "Animal", "animal"),
    (FieldRole.OBSERVATION_TYPE, 1, "Persona", "Person", "human"),
    (FieldRole.OBSERVATION_TYPE, 2, "Vehículo", "Vehicle", "vehicle"),
    (FieldRole.OBSERVATION_TYPE, 3, "Vacía", "Blank", "blank"),
    (FieldRole.SEX, 0, "Macho", "Male", "male"),
    (FieldRole.SEX, 1, "Hembra", "Female", "female"),
    (FieldRole.LIFE_STAGE, 0, "Adulto", "Adult", "adult"),
    (FieldRole.LIFE_STAGE, 1, "Juvenil", "Juvenile", "subadult"),
    (FieldRole.LIFE_STAGE, 2, "Cría", "Young", "juvenile"),
]

# Each value of «Qué hace» in its position: its Spanish name, its English name and its
# definition in both languages (D-808).
_BEHAVIOURS = [
    ("Camina", "Walks", "Avanza al paso.", "Moves at a walk."),
    ("Corre", "Runs", "Avanza a la carrera.", "Moves at a run."),
    (
        "Come",
        "Eats",
        "Come, pasta, ramonea u hoza en busca de comida.",
        "Eats, grazes, browses or roots for food.",
    ),
    ("Bebe", "Drinks", "Toma agua.", "Takes water."),
    (
        "Olfatea",
        "Sniffs",
        "Huele el suelo, una planta, el aire u otro animal.",
        "Smells the ground, a plant, the air or another animal.",
    ),
    (
        "Marca",
        "Marks",
        "Deja olor, orina, heces o rasguños para marcar su territorio.",
        "Leaves scent, urine, dung or scratches to mark its territory.",
    ),
    (
        "Vigila",
        "Watches",
        "Se detiene alerta, con la cabeza alta.",
        "Stops, alert, with its head up.",
    ),
    ("Mira la cámara", "Looks at the camera", "Mira hacia la cámara.", "Looks towards the camera."),
    ("Descansa", "Rests", "Está echado, sentado o quieto.", "Lies, sits or stands still."),
    (
        "Se acicala",
        "Grooms",
        "Se lame, se rasca o se limpia.",
        "Licks, scratches or cleans itself.",
    ),
    (
        "Con otro animal",
        "With another animal",
        "Se relaciona con otro animal: juega, pelea, lo sigue o lo amamanta.",
        "Interacts with another animal: plays, fights, follows or nurses it.",
    ),
    (
        "Trepa o está posado",
        "Climbs or perches",
        "Sube a un árbol o a una roca, o está posado en lo alto.",
        "Climbs a tree or a rock, or perches up high.",
    ),
]

# The terms that Camtrap DP 1.0.2 allows in each column that a termed field writes to.
_STANDARD_TERMS = {
    FieldRole.OBSERVATION_TYPE: {"animal", "human", "vehicle", "blank", "unknown", "unclassified"},
    FieldRole.SEX: {"female", "male"},
    FieldRole.LIFE_STAGE: {"adult", "subadult", "juvenile"},
}


def _field(role: FieldRole) -> DefaultField:
    return next(default for default in DEFAULT_FIELDS if default.role == role)


def _spanish_names(role: FieldRole) -> list[str]:
    return [value.name.original for value in _field(role).values]


@pytest.mark.parametrize(
    ("role", "position", "spanish", "english", "term"),
    _TERMED_VALUES,
    ids=[f"{row[0].value}-{row[2]}" for row in _TERMED_VALUES],
)
def test_each_termed_value_keeps_its_names_its_camtrap_dp_term_and_its_position(
    role: FieldRole, position: int, spanish: str, english: str, term: str
) -> None:
    value = _field(role).values[position]

    assert value.name.original == spanish
    assert value.name.translations == {_ENGLISH: english}
    assert value.camtrap_term == term
    assert value.definition is None


@pytest.mark.parametrize(
    ("position", "behaviour"), list(enumerate(_BEHAVIOURS)), ids=[row[0] for row in _BEHAVIOURS]
)
def test_each_behaviour_keeps_its_names_its_definition_and_its_position(
    position: int, behaviour: tuple[str, str, str, str]
) -> None:
    spanish, english, definition, english_definition = behaviour

    value = _field(FieldRole.BEHAVIOUR).values[position]

    assert value.name.original == spanish
    assert value.name.translations == {_ENGLISH: english}
    assert value.definition is not None
    assert value.definition.original == definition
    assert value.definition.translations == {_ENGLISH: english_definition}
    assert value.camtrap_term is None


def test_each_list_holds_exactly_the_values_of_the_ruling_in_their_order() -> None:
    assert _spanish_names(FieldRole.OBSERVATION_TYPE) == ["Animal", "Persona", "Vehículo", "Vacía"]
    assert _spanish_names(FieldRole.SEX) == ["Macho", "Hembra"]
    assert _spanish_names(FieldRole.LIFE_STAGE) == ["Adulto", "Juvenil", "Cría"]
    assert _spanish_names(FieldRole.BEHAVIOUR) == [row[0] for row in _BEHAVIOURS]
    assert len(_field(FieldRole.BEHAVIOUR).values) == 12


def test_only_the_four_list_fields_start_with_values() -> None:
    with_values = [default.role for default in DEFAULT_FIELDS if default.values]
    lists = [default.role for default in DEFAULT_FIELDS if default.kind is FieldKind.LIST_OF_VALUES]

    assert with_values == lists
    assert lists == [
        FieldRole.OBSERVATION_TYPE,
        FieldRole.SEX,
        FieldRole.LIFE_STAGE,
        FieldRole.BEHAVIOUR,
    ]


def test_every_name_and_definition_is_spanish_with_one_english_translation() -> None:
    # D-807 ships both languages of every default name.
    for default in DEFAULT_FIELDS:
        for value in default.values:
            texts = [value.name] if value.definition is None else [value.name, value.definition]
            for text in texts:
                assert text.original_language is InterfaceLanguage.SPANISH, text
                assert set(text.translations) == {_ENGLISH}, text
                assert text.original.strip() == text.original != "", text


def test_no_two_values_of_one_field_share_a_name_in_either_language() -> None:
    # The subscriber derives a value's identifier from its Spanish name, and an annotator tells
    # two values apart by their names.
    for default in DEFAULT_FIELDS:
        spanish = [value.name.original for value in default.values]
        english = [value.name.translations[_ENGLISH] for value in default.values]
        assert len(set(spanish)) == len(spanish), default.role
        assert len(set(english)) == len(english), default.role


@pytest.mark.parametrize(
    "role", list(_STANDARD_TERMS), ids=[role.value for role in _STANDARD_TERMS]
)
def test_each_camtrap_dp_term_is_one_that_the_standard_allows_in_its_column(
    role: FieldRole,
) -> None:
    terms = [value.camtrap_term for value in _field(role).values]

    assert set(terms) <= _STANDARD_TERMS[role]
    assert len(set(terms)) == len(terms)


def test_no_list_holds_an_unknown_a_not_visible_or_an_unclassified_value() -> None:
    # An answer of kind unknown or not visible holds no value (D-564, D-748, D-254), and
    # unclassified marks an observation that nobody classified.
    answers_of_their_own = {"No sé", "No se ve", "Unknown", "Not visible", "Unclassified"}
    for default in DEFAULT_FIELDS:
        for value in default.values:
            names = {value.name.original, value.name.translations[_ENGLISH]}
            assert names.isdisjoint(answers_of_their_own), value
            assert value.camtrap_term not in {"unknown", "unclassified"}, value


def test_the_life_stage_lists_the_stages_in_the_reverse_of_the_ordinal_order_of_d_793() -> None:
    # D-793 weighs a disagreement by the distance between «Cría», «Juvenil» and «Adulto», in that
    # order, and a reversed list keeps every distance.
    assert list(reversed(_spanish_names(FieldRole.LIFE_STAGE))) == ["Cría", "Juvenil", "Adulto"]


def test_a_starting_value_is_frozen() -> None:
    value = _field(FieldRole.SEX).values[0]

    with pytest.raises(dataclasses.FrozenInstanceError):
        value.camtrap_term = "female"  # type: ignore[misc]  # The test proves that the class is frozen.


def test_a_value_has_no_term_and_no_definition_unless_it_names_them() -> None:
    value = DefaultValue(_field(FieldRole.SEX).values[0].name)

    assert value.camtrap_term is None
    assert value.definition is None
