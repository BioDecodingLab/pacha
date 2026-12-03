"""Unit tests of the order of the fields she answers and of the texts that come with them (UC-02).

The annotation screen lists each field after the fields it depends on, and the others by name
(A66, D-805). A wording travels as its original and its translations side by side (D-806, D-807).
"""

import random
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.answering import FieldToPlace, fields_in_order, translations_of
from pacha.shared_kernel.dtos import LocalisedText
from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import MultilingualText


def _field(name: str, *depends_on: ObservationFieldId) -> FieldToPlace:
    return FieldToPlace(
        field=ObservationFieldId(uuid.uuid4()), name=name, depends_on=frozenset(depends_on)
    )


def _names(placed: tuple[ObservationFieldId, ...], fields: list[FieldToPlace]) -> list[str]:
    by_field = {each.field: each.name for each in fields}
    return [by_field[field] for field in placed]


def test_fields_without_dependencies_follow_by_name() -> None:
    fields = [_field("Sexo"), _field("Cuántos"), _field("Especie")]

    placed = fields_in_order(fields)

    assert _names(placed, fields) == ["Cuántos", "Especie", "Sexo"]


def test_a_field_follows_the_field_it_depends_on_even_when_its_name_comes_first() -> None:
    species = _field("Especie")
    count = _field("Cuántos", species.field)
    fields = [count, species]

    placed = fields_in_order(fields)

    assert _names(placed, fields) == ["Especie", "Cuántos"]


def test_the_order_follows_the_names_wherever_the_dependencies_allow_it() -> None:
    # «Cuántos» depends on «Especie», and «Edad» depends on nothing. The order stays by name
    # wherever the dependency allows it, so «Edad» comes before «Cuántos».
    species = _field("Especie")
    count = _field("Cuántos", species.field)
    age = _field("Edad")
    fields = [count, species, age]

    placed = fields_in_order(fields)

    assert _names(placed, fields) == ["Edad", "Especie", "Cuántos"]


def test_a_dependency_outside_the_fields_she_is_asked_holds_no_field_back() -> None:
    outside = ObservationFieldId(uuid.uuid4())
    fields = [_field("Sexo", outside), _field("Cuántos")]

    placed = fields_in_order(fields)

    assert _names(placed, fields) == ["Cuántos", "Sexo"]


def test_names_compare_without_case_and_accents_before_the_accents_break_a_tie() -> None:
    # The identifiers run against the names, so a tie that the identifier broke would reverse
    # the three eagles.
    eagles = [
        FieldToPlace(ObservationFieldId(uuid.UUID(int=number)), name, frozenset())
        for number, name in ((1, "Águila"), (2, "aguila"), (3, "Aguila"))
    ]
    fields = [_field("Zorro"), *eagles, _field("ábaco")]

    placed = fields_in_order(fields)

    # «ábaco» sorts first by its letters. The three eagles tie on their letters, and the name as
    # written then orders them by code point: a capital «A», then «a», then the accented «Á».
    assert _names(placed, fields) == ["ábaco", "Aguila", "aguila", "Águila", "Zorro"]


def test_two_fields_with_the_same_name_keep_one_order_whatever_the_input_order() -> None:
    first, second = _field("Sexo"), _field("Sexo")

    forward = fields_in_order([first, second])
    backward = fields_in_order([second, first])

    assert forward == backward


def test_a_circle_of_dependencies_still_places_every_field_once() -> None:
    # PACHA refuses a circle when a coordinator saves it (D-805); the order still never loses a
    # field if a store holds one.
    one, other = uuid.uuid4(), uuid.uuid4()
    first = FieldToPlace(ObservationFieldId(one), "Beta", frozenset({ObservationFieldId(other)}))
    second = FieldToPlace(ObservationFieldId(other), "Alfa", frozenset({ObservationFieldId(one)}))
    alone = _field("Gamma")

    placed = fields_in_order([first, second, alone])

    # «Gamma» waits for nothing, so it comes first; no field is then ready, so «Alfa», the waiting
    # field that comes first by name, goes next.
    assert placed == (alone.field, second.field, first.field)


def test_a_field_that_depends_on_itself_is_still_placed() -> None:
    identifier = ObservationFieldId(uuid.uuid4())
    itself = FieldToPlace(identifier, "Sexo", frozenset({identifier}))

    assert fields_in_order([itself]) == (identifier,)


def test_no_field_gives_no_order() -> None:
    assert not fields_in_order([])


@st.composite
def _acyclic_fields(draw: st.DrawFn) -> list[FieldToPlace]:
    # Each field may depend only on fields drawn before it, so no circle can form; a dependency
    # on a fresh identifier stands for a field outside her list.
    names = draw(st.lists(st.text(max_size=6), max_size=8))
    identifiers = [ObservationFieldId(uuid.UUID(int=n)) for n, _ in enumerate(names, start=1)]
    outside = ObservationFieldId(uuid.UUID(int=999))
    made: list[FieldToPlace] = []
    for position, (identifier, name) in enumerate(zip(identifiers, names, strict=True)):
        earlier = [*identifiers[:position], outside]
        picked = draw(st.lists(st.sampled_from(earlier), unique=True, max_size=3))
        made.append(FieldToPlace(identifier, name, frozenset(picked)))
    return made


@given(fields=_acyclic_fields(), seed=st.randoms(use_true_random=False))
def test_every_field_appears_once_after_each_field_it_depends_on(
    fields: list[FieldToPlace], seed: random.Random
) -> None:
    shuffled = list(fields)
    seed.shuffle(shuffled)

    placed = fields_in_order(shuffled)

    assert sorted(placed, key=str) == sorted((each.field for each in fields), key=str)
    position = {field: index for index, field in enumerate(placed)}
    for each in fields:
        for needed in each.depends_on & position.keys():
            assert position[needed] < position[each.field]


@given(fields=_acyclic_fields(), seed=st.randoms(use_true_random=False))
def test_the_order_does_not_depend_on_the_order_of_the_input(
    fields: list[FieldToPlace], seed: random.Random
) -> None:
    shuffled = list(fields)
    seed.shuffle(shuffled)

    assert fields_in_order(shuffled) == fields_in_order(fields)


def test_a_wording_gives_its_translations_one_per_language() -> None:
    wording = MultilingualText(
        original="Especie",
        original_language=InterfaceLanguage.SPANISH,
        translations={InterfaceLanguage.ENGLISH: "Species"},
    )

    assert translations_of(wording) == (
        LocalisedText(language=InterfaceLanguage.ENGLISH, text="Species"),
    )


def test_a_wording_without_translations_gives_none() -> None:
    wording = MultilingualText("Especie", InterfaceLanguage.SPANISH, {})

    assert not translations_of(wording)


def test_translations_come_in_the_order_of_their_languages() -> None:
    wording = MultilingualText(
        "Sexo",
        InterfaceLanguage.SPANISH,
        {InterfaceLanguage.SPANISH: "Sexo", InterfaceLanguage.ENGLISH: "Sex"},
    )

    languages = [each.language for each in translations_of(wording)]

    assert languages == [InterfaceLanguage.ENGLISH, InterfaceLanguage.SPANISH]
