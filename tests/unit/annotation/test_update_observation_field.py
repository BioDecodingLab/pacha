"""The rules, the classes and the refusals of update_observation_field (UC-43 Update).

The first group checks the pure rules of ``field_rules`` with their classes and boundary values,
and two properties: a text reads back in the language that she wrote, and a field that depends
only on fields below it in an order never closes a circle (I-14). The second checks the next
versions that the data classes make. The third checks the command through the service and the
real file: each kind of change, each refusal and the order in which the refusals apply (UC-43 E1,
E4, E9, E11).
"""

import dataclasses
import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import FieldValue, NumberField, ObservationField, Species
from pacha.annotation.field_rules import (
    NameClash,
    SpeciesName,
    TextPurpose,
    clashing_name,
    clashing_scientific_name,
    dependency_circle,
    groups_of,
    is_given,
    level_for,
    rank_of,
    refuse_unfit_change,
    reworded,
    texts_for,
    with_text,
    wording_of,
)
from pacha.shared_kernel.dtos import ObservationFieldChange, TextChange, ValueDraft
from pacha.shared_kernel.enumerations import FieldKind, InterfaceLanguage, TaxonRank
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    RecordId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.values import MultilingualText
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.clock import START, FakeClock
from tests.support.field_update_contract import change, text
from tests.support.fields import (
    ENGLISH,
    SPANISH,
    draft,
    value_row,
)

_FOUNDING = founding_record(FakeClock())
_BEHAVIOUR = "Qué hace"


def _wording(original: str, english: str | None = None) -> MultilingualText:
    return MultilingualText(
        original=original,
        original_language=SPANISH,
        translations={} if english is None else {ENGLISH: english},
    )


def _field(number: int) -> ObservationFieldId:
    return ObservationFieldId(uuid.UUID(int=number))


def _value(number: int) -> FieldValueId:
    return FieldValueId(uuid.UUID(int=number))


# The rules.


def test_a_text_in_the_original_language_replaces_the_original() -> None:
    held = _wording("Sexo", english="Sex")

    assert with_text(held, SPANISH, "  Sexo   biológico ") == _wording("Sexo biológico", "Sex")


def test_a_text_in_another_language_replaces_or_adds_its_translation() -> None:
    held = _wording("Sexo", english="Sex")

    assert with_text(held, ENGLISH, "Sex of the animal") == _wording("Sexo", "Sex of the animal")
    assert with_text(_wording("Sexo"), ENGLISH, "Sex") == held


def test_an_empty_text_removes_the_translation_and_never_the_original() -> None:
    held = _wording("Sexo", english="Sex")

    assert with_text(held, ENGLISH, "  ") == _wording("Sexo")
    with pytest.raises(InvalidInputError, match="never empty"):
        with_text(held, SPANISH, " ")


def test_a_wording_that_does_not_exist_starts_with_the_text_she_wrote() -> None:
    assert with_text(None, ENGLISH, "Junto a la cámara") == MultilingualText(
        "Junto a la cámara", ENGLISH, {}
    )
    assert with_text(None, SPANISH, "  ") is None


@given(
    original=st.text(alphabet="abcdef ", min_size=1).filter(lambda each: each.strip() != ""),
    written=st.text(alphabet="abcdef ", min_size=1).filter(lambda each: each.strip() != ""),
    language=st.sampled_from(list(InterfaceLanguage)),
)
def test_a_text_reads_back_in_the_language_that_she_wrote(
    original: str, written: str, language: InterfaceLanguage
) -> None:
    held = wording_of(original, SPANISH, ())

    changed = with_text(held, language, written)

    spaced = " ".join(written.split())
    assert (changed.original if language is SPANISH else changed.translations[language]) == spaced
    assert changed.original_language is SPANISH


def test_of_two_texts_for_one_language_the_later_one_stays() -> None:
    texts = [
        TextChange(value=None, purpose="name", language=SPANISH, text="Primero"),
        TextChange(value=None, purpose="name", language=SPANISH, text="Segundo"),
    ]

    assert reworded(_wording("Sexo"), texts).original == "Segundo"
    assert reworded(_wording("Sexo"), []) == _wording("Sexo")


def test_the_texts_of_one_purpose_and_one_target_are_picked_in_order() -> None:
    value = _value(7)
    mixed = [
        text("name", "Del campo"),
        text("description", "Descripción"),
        text("name", "Del valor", value=value),
        text("definition", "Definición", value=value),
    ]

    assert [each.text for each in texts_for(mixed, TextPurpose.NAME, None)] == ["Del campo"]
    assert [each.text for each in texts_for(mixed, TextPurpose.NAME, value)] == ["Del valor"]
    assert [each.text for each in texts_for(mixed, TextPurpose.DEFINITION, value)] == ["Definición"]


@pytest.mark.parametrize(
    ("kept", "new", "clash"),
    [
        (["Venado"], ["venado"], ("venado", "Venado")),
        (["Venado"], [" VENADO  "], (" VENADO  ", "Venado")),
        ([("Cérvido", "Deer")], ["Otro", ("Algo", "deer")], ("Algo", "Cérvido")),
        (["Venado"], ["Puma", "puma"], ("puma", "Puma")),
        (["Venado", "Puma"], ["puma"], ("puma", "Puma")),
        # Of two kept wordings that hold one name, the first is the holder.
        (["Puma", "puma"], ["PUMA"], ("PUMA", "Puma")),
        (["Venado"], ["Venados"], None),
        ([], [], None),
        # Two kept names that clash say nothing about the change, which only adds new names.
        (["Puma", "puma"], ["Jaguar"], None),
    ],
)
def test_a_new_name_clashes_with_a_kept_name_or_an_earlier_new_one(
    kept: list[object], new: list[object], clash: tuple[str, str] | None
) -> None:
    def wordings(names: list[object]) -> list[MultilingualText]:
        return [
            _wording(*each) if isinstance(each, tuple) else _wording(str(each)) for each in names
        ]

    found = clashing_name(wordings(kept), wordings(new))

    assert (None if found is None else (found.written, found.holder)) == clash


def test_a_name_that_two_holders_hold_names_the_first_in_the_order_of_the_names() -> None:
    # A wording that clashes with two holders always names the same one, whatever the hash seed.
    kept = [_wording("Venado", "Deer"), _wording("Lobo", "Wolf")]

    found = clashing_name(kept, [_wording("Wolf", "Deer")])

    assert found == NameClash("Wolf", "Venado")


@pytest.mark.parametrize(
    ("kept", "new", "clash"),
    [
        (
            [("Puma", "Puma concolor")],
            [("Puma andino", "puma  CONCOLOR")],
            ("puma  CONCOLOR", "Puma"),
        ),
        (
            [],
            [("Tapir", "Tapirus pinchaque"), ("Danta", "tapirus pinchaque")],
            ("tapirus pinchaque", "Tapir"),
        ),
        ([("Oso", "Ursus"), ("Puma", "Puma")], [("Gato", "puma")], ("puma", "Puma")),
        # Of two kept species that hold one scientific name, the first is the holder.
        ([("Puma", "Puma"), ("Gato", "puma")], [("Otro", "PUMA")], ("PUMA", "Puma")),
        ([("Puma", "Puma concolor")], [("Yaguarundí", "Puma yagouaroundi")], None),
    ],
)
def test_a_scientific_name_clashes_whatever_its_capitals_and_spaces(
    kept: list[tuple[str, str]], new: list[tuple[str, str]], clash: tuple[str, str] | None
) -> None:
    found = clashing_scientific_name(
        [SpeciesName(*each) for each in kept], [SpeciesName(*each) for each in new]
    )

    assert (None if found is None else (found.written, found.holder)) == clash


@pytest.mark.parametrize(
    ("name", "rank"),
    [
        ("Tapirus pinchaque", TaxonRank.SPECIES),
        ("Tapirus", TaxonRank.GENUS),
        ("  Tapirus  ", TaxonRank.GENUS),
        ("Leopardus pardalis pardalis", TaxonRank.SPECIES),
    ],
)
def test_a_name_of_two_words_is_a_species_and_a_name_of_one_a_genus(
    name: str, rank: TaxonRank
) -> None:
    assert rank_of(name) is rank


@pytest.mark.parametrize(
    ("name", "family", "rank"),
    [
        ("Felidae", "Felidae", TaxonRank.FAMILY),
        (" felidae ", "Felidae", TaxonRank.FAMILY),
        ("Felis", "Felidae", TaxonRank.GENUS),
        ("Carnivora", "Felidae", TaxonRank.ORDER),
        # A row that repeats one name for its order and its family takes the finer rank.
        ("Carnivora", "Carnivora", TaxonRank.FAMILY),
    ],
)
def test_a_name_that_repeats_a_group_of_its_own_row_takes_that_group_s_rank(
    name: str, family: str, rank: TaxonRank
) -> None:
    row = _row("Felino", scientific=name).model_copy(
        update={"taxon_order": "Carnivora", "taxon_family": family}
    )

    assert rank_of(name, groups_of(row)) is rank


def test_a_field_that_depends_on_itself_is_a_circle_of_one_step() -> None:
    assert dependency_circle(_field(1), {_field(1)}, {}) == [_field(1), _field(1)]


def test_a_circle_names_each_field_from_the_chosen_one_back() -> None:
    graph = {_field(2): {_field(3)}, _field(3): {_field(1)}}

    assert dependency_circle(_field(1), {_field(2)}, graph) == [
        _field(1),
        _field(2),
        _field(3),
        _field(1),
    ]


def test_a_diamond_closes_no_circle() -> None:
    graph = {_field(2): {_field(4)}, _field(3): {_field(4)}, _field(1): {_field(4)}}

    assert dependency_circle(_field(1), {_field(2), _field(3)}, graph) is None


def test_a_circle_between_two_other_fields_ends_the_walk() -> None:
    graph = {_field(2): {_field(3)}, _field(3): {_field(2)}}

    assert dependency_circle(_field(1), {_field(2)}, graph) is None


def test_the_first_circle_in_the_order_of_the_identifiers_is_named() -> None:
    graph = {_field(2): {_field(1)}, _field(3): {_field(1)}}

    assert dependency_circle(_field(1), {_field(3), _field(2)}, graph) == [
        _field(1),
        _field(2),
        _field(1),
    ]


def test_of_two_circles_the_one_through_the_lowest_identifier_is_named() -> None:
    # A set of the two identifiers iterates 8 before 1, so only the sort puts 1 first.
    graph = {_field(1): {_field(5)}, _field(8): {_field(5)}}

    assert dependency_circle(_field(5), {_field(8), _field(1)}, graph) == [
        _field(5),
        _field(1),
        _field(5),
    ]


def test_a_walk_takes_the_lowest_identifier_first_where_two_paths_lead_back() -> None:
    graph = {
        _field(2): {_field(8), _field(1)},
        _field(1): {_field(5)},
        _field(8): {_field(5)},
    }

    assert dependency_circle(_field(5), {_field(2)}, graph) == [
        _field(5),
        _field(2),
        _field(1),
        _field(5),
    ]


@given(
    size=st.integers(min_value=2, max_value=8),
    edges=st.sets(st.tuples(st.integers(0, 7), st.integers(0, 7))),
    data=st.data(),
)
def test_fields_that_depend_only_on_lower_fields_never_close_a_circle(
    size: int, edges: set[tuple[int, int]], data: st.DataObject
) -> None:
    graph: dict[ObservationFieldId, set[ObservationFieldId]] = {}
    for above, below in edges:
        if below < above < size:
            graph.setdefault(_field(above + 1), set()).add(_field(below + 1))
    top = _field(size + 1)
    chosen = data.draw(st.sets(st.integers(1, size)))

    assert dependency_circle(top, {_field(each) for each in chosen}, graph) is None


def _row(name: str, *, scientific: str | None = None) -> ValueDraft:
    return value_row(name).model_copy(update={"scientific_name": scientific})


@pytest.mark.parametrize(
    ("changes", "kind", "fixed", "problem"),
    [
        (change(retired=True), FieldKind.NUMBER, True, "fixed"),
        (change(texts=(text("name", "Otro"),)), FieldKind.LIST_OF_VALUES, True, "fixed"),
        (change(texts=(text("definition", "Otra"),)), FieldKind.LIST_OF_VALUES, False, "takes a"),
        (
            change(texts=(text("description", "Otra", value=_value(1)),)),
            FieldKind.LIST_OF_VALUES,
            False,
            "takes a",
        ),
        (change(texts=(text("colour", "Rojo"),)), FieldKind.LIST_OF_VALUES, False, "takes a"),
        (change(retired_values=frozenset({_value(9)})), FieldKind.LIST_OF_VALUES, False, "belong"),
        (
            change(texts=(text("name", "Otro", value=_value(9)),)),
            FieldKind.LIST_OF_VALUES,
            False,
            "belong",
        ),
        (change(added=(_row("Baja"),)), FieldKind.NUMBER, False, "only a list"),
        (change(added=(_row("Baja"),)), FieldKind.INDIVIDUAL, False, "only a list"),
        (change(added=(_row("Zorro"),)), FieldKind.SPECIES, False, "scientific name"),
        (
            change(added=(_row("Zorro", scientific=" "),)),
            FieldKind.SPECIES,
            False,
            "scientific name",
        ),
    ],
)
def test_a_change_that_breaks_what_the_screen_assures_is_refused(
    changes: ObservationFieldChange, kind: FieldKind, *, fixed: bool, problem: str
) -> None:
    with pytest.raises(InvalidInputError, match=problem) as refused:
        refuse_unfit_change(changes, fixed=fixed, kind=kind, values=[_value(1)], retired=[])

    assert refused.value.location == "changes"


@pytest.mark.parametrize(
    ("changes", "kind", "fixed"),
    [
        (change(), FieldKind.LIST_OF_VALUES, False),
        (change(texts=(text("name", "Otro", value=_value(1)),)), FieldKind.LIST_OF_VALUES, True),
        (change(retired_values=frozenset({_value(1)})), FieldKind.LIST_OF_VALUES, True),
        (change(added=(_row("Zorro", scientific="Lycalopex culpaeus"),)), FieldKind.SPECIES, False),
        (change(added=(_row("Baja"),)), FieldKind.LIST_OF_VALUES, False),
        (
            change(texts=(text("description", "Otra"), text("definition", "D", value=_value(1)))),
            FieldKind.NUMBER,
            False,
        ),
    ],
)
def test_a_change_that_fits_the_field_is_not_refused(
    changes: ObservationFieldChange, kind: FieldKind, *, fixed: bool
) -> None:
    refuse_unfit_change(changes, fixed=fixed, kind=kind, values=[_value(1)], retired=[])


def test_only_a_uuid_of_version_five_is_a_field_that_pacha_gave() -> None:
    assert is_given(uuid.uuid5(uuid.NAMESPACE_URL, "founding"))
    assert not is_given(uuid.UUID(int=3))
    assert not is_given(uuid.uuid4())


# The next versions.


def _created(*names: str, kind: FieldKind = FieldKind.LIST_OF_VALUES) -> ObservationField:
    # A field of version 1 that holds values, as the reading of a field that an expert created.
    new_field = ObservationField.create(
        ORGANISATION,
        draft("Altura", english="Height", kind=kind),
        level_for(kind),
        made_at=START,
    )
    rows = [value_row(each) for each in names]
    return dataclasses.replace(new_field, values=tuple(new_field.add_values(rows, added_at=START)))


def test_the_next_version_of_a_created_field_replaces_the_version_it_changes() -> None:
    first = _created()
    later = START + dt.timedelta(minutes=5)

    second = first.revise(
        _wording("Altura del pasto"), None, retired=False, depends_on=None, made_at=later
    )
    third = second.revise(None, None, retired=True, depends_on={_field(2)}, made_at=later)

    assert (second.version, second.supersedes) == (2, first.record)
    assert (third.version, third.supersedes) == (3, second.record)
    assert third.record not in {first.record, second.record}
    assert (third.name, third.retired, third.depends_on) == (
        second.name,
        True,
        frozenset({_field(2)}),
    )
    assert second.description == first.description
    assert second.id == first.id


def test_the_first_change_of_a_field_that_pacha_gave_replaces_no_record() -> None:
    given = dataclasses.replace(
        _created(), id=ObservationFieldId(uuid.uuid5(uuid.NAMESPACE_URL, "sex"))
    )
    given = dataclasses.replace(given, record=RecordId(given.id))

    first = given.revise(None, None, retired=True, depends_on=None, made_at=START)
    second = first.revise(None, None, retired=True, depends_on=None, made_at=START)

    assert (first.version, first.supersedes) == (2, None)
    assert (second.version, second.supersedes) == (3, first.record)


def test_a_retired_field_stays_retired_and_a_field_keeps_what_the_change_leaves_out() -> None:
    described = wording_of("Junto a la cámara", SPANISH, ())
    first = dataclasses.replace(
        _created(), retired=True, depends_on=frozenset({_field(3)}), description=described
    )

    second = first.revise(None, None, retired=False, depends_on=None, made_at=START)
    cleared = first.revise(None, None, retired=False, depends_on=set(), made_at=START)

    assert second.retired
    assert second.depends_on == {_field(3)}
    assert (second.name, second.description) == (first.name, described)
    assert cleared.depends_on == frozenset()


def test_a_number_field_keeps_its_unit_in_its_next_version() -> None:
    number = NumberField(
        **{
            each.name: getattr(_created(kind=FieldKind.LIST_OF_VALUES), each.name)
            for each in dataclasses.fields(ObservationField)
        }
        | {"kind": FieldKind.NUMBER},
        unit="cm",
    )

    later = number.revise(None, None, retired=True, depends_on=None, made_at=START)

    assert isinstance(later, NumberField)
    assert later.body()["unit"] == "cm"


def test_a_field_has_changed_when_its_version_in_force_is_another_record() -> None:
    first = _created()
    second = first.revise(None, None, retired=True, depends_on=None, made_at=START)

    assert not first.has_changed_since(first.record)
    assert second.has_changed_since(first.record)
    assert not second.has_changed_since(second.record)


def test_a_value_changes_its_name_its_definition_and_its_retirement_in_a_new_version() -> None:
    field = _created("Baja", "Alta")
    low, high = field.values
    low = dataclasses.replace(low, camtrap_term="low", shown_first=True)
    field = dataclasses.replace(field, values=(low, high))

    renamed = field.revise_values(
        [
            text("name", "Muy baja", value=low.id),
            text("name", "Low", value=low.id, english=True),
            text("definition", "Hasta la rodilla", value=low.id),
        ],
        {high.id},
        made_at=START + dt.timedelta(minutes=5),
    )

    assert [each.id for each in renamed] == [low.id, high.id]
    assert renamed[0].name == _wording("Muy baja", "Low")
    assert renamed[0].definition == _wording("Hasta la rodilla")
    assert (renamed[0].version, renamed[0].supersedes) == (2, low.record)
    assert not renamed[0].retired
    assert renamed[1].retired
    assert renamed[1].name == high.name
    assert (renamed[0].position, renamed[0].added_at) == (low.position, low.added_at)
    assert (renamed[0].camtrap_term, renamed[0].shown_first) == ("low", True)


def test_a_value_that_would_hold_what_it_holds_gets_no_version() -> None:
    field = _created("Baja", "Alta")
    low, high = field.values
    retired = dataclasses.replace(high, retired=True)
    field = dataclasses.replace(field, values=(low, retired))

    revised = field.revise_values([text("name", "Baja", value=low.id)], {retired.id}, made_at=START)

    assert not revised


def test_a_retired_value_stays_retired_in_its_next_version_and_a_value_keeps_what_is_left_out() -> (
    None
):
    (value,) = _created("Baja").values
    retired = dataclasses.replace(
        value, retired=True, definition=wording_of("Hasta la rodilla", SPANISH, ())
    )

    later = retired.revise(None, None, retired=False, identified_individually=False, made_at=START)

    assert later.retired
    assert (later.name, later.definition) == (retired.name, retired.definition)


def test_a_retired_value_that_the_change_leaves_alone_gets_no_version() -> None:
    field = _created("Baja", "Alta")
    low, high = field.values
    field = dataclasses.replace(field, values=(dataclasses.replace(low, retired=True), high))

    revised = field.revise_values([text("name", "Muy alta", value=high.id)], set(), made_at=START)

    assert [each.id for each in revised] == [high.id]


def test_the_first_change_of_a_value_that_pacha_gave_replaces_no_record() -> None:
    field = _created("Baja")
    given = dataclasses.replace(
        field.values[0], id=FieldValueId(uuid.uuid5(uuid.NAMESPACE_URL, "low"))
    )
    given = dataclasses.replace(given, record=RecordId(given.id))

    first = given.revise(None, None, retired=True, identified_individually=False, made_at=START)

    assert (first.version, first.supersedes) == (2, None)
    assert first.record_type == FieldValue.record_type


def test_a_species_row_makes_a_species_with_the_rank_of_its_scientific_name() -> None:
    species_field = _created(kind=FieldKind.SPECIES)
    rows = [
        _row("Zorro andino", scientific="Lycalopex culpaeus"),
        _row("Zorro", scientific="Lycalopex"),
        _row(" ", scientific="Puma concolor"),
    ]

    added = species_field.add_values(rows, added_at=START, first_position=4)

    assert all(isinstance(each, Species) for each in added)
    assert [
        (each.scientific_name, each.rank, each.position)
        for each in added
        if isinstance(each, Species)
    ] == [
        ("Lycalopex culpaeus", TaxonRank.SPECIES, 4),
        ("Lycalopex", TaxonRank.GENUS, 5),
    ]
    # A row that leaves its guild and its Camtrap DP term empty holds none, and a scientific name
    # keeps one space between its words.
    bare = species_field.add_values(
        [
            _row("Puma", scientific=" Puma   concolor ").model_copy(
                update={"feeding_guild": "", "camtrap_term": ""}
            )
        ],
        added_at=START,
    )
    assert isinstance(bare[0], Species)
    assert (bare[0].feeding_guild, bare[0].camtrap_term) == (None, None)
    assert bare[0].scientific_name == "Puma concolor"
    body = added[0].body()
    assert body["scientific_name"] == "Lycalopex culpaeus"
    assert (body["rank"], body["feeding_guild"], body["taxonomic_group"]) == ("species", None, None)
    assert body["value"] == str(added[0].id)
    assert body["field"] == str(species_field.id)
    assert added[0].record_type == "Species"
    assert isinstance(added[0], Species)
    assert not added[0].sensitive


def test_the_body_of_a_species_names_its_group_when_it_joins_one() -> None:
    species_field = _created(kind=FieldKind.SPECIES)
    added = species_field.add_values(
        [_row("Zorro andino", scientific="Lycalopex culpaeus")], added_at=START
    )[0]
    assert isinstance(added, Species)
    group = TaxonomicGroupId(uuid.UUID(int=77))

    body = dataclasses.replace(added, taxonomic_group=group).body()

    assert body["taxonomic_group"] == str(group)
