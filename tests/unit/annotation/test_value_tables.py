"""The rules that read a table of values and decide which rows a field takes (UC-43 V2, E1.2, E7).

Each rule works on a table and the names that the field, its values and the organisation hold, so
nothing here opens a file or a clock. The figures are those of UC-43 V2: a table of 44 species, two
of which the field holds already, adds 42 and names the two that it refused. The names are invented
(D-1082, C32 of D-1070).
"""

import uuid
from collections.abc import Callable, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.field_rules import (
    GroupName,
    HeldNames,
    Refusal,
    SpeciesName,
    finest_group,
    groups_of,
)
from pacha.annotation.value_tables import (
    Part,
    TableRows,
    category_of,
    heading_key,
    missing_column,
    read_rows,
    refuse_foreign_values,
    refuse_unfit_field,
    sort_rows,
    threat_categories_of,
    unlisted_groups,
)
from pacha.shared_kernel.dtos import ValueDraft
from pacha.shared_kernel.enumerations import (
    FieldKind,
    InterfaceLanguage,
    TaxonRank,
    ThreatCategory,
    ThreatList,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId
from pacha.shared_kernel.values import MultilingualText
from tests.support.fields import SPANISH
from tests.support.value_tables import (
    list_table,
    numbered_species,
    species_row,
    species_table,
    table,
)

_NO_NAMES: tuple[MultilingualText, ...] = ()


def _sorted(
    rows: Sequence[Sequence[str]],
    *,
    kind: FieldKind = FieldKind.SPECIES,
    values: Sequence[MultilingualText] = _NO_NAMES,
    fields: Sequence[MultilingualText] = _NO_NAMES,
    species: Sequence[SpeciesName] = (),
) -> TableRows:
    return sort_rows(
        read_rows(species_table(*rows)),
        kind=kind,
        value_names=values,
        field_names=fields,
        species=species,
    )


def _names(rows: Sequence[ValueDraft]) -> list[str]:
    return [each.name for each in rows]


def _wording(name: str, english: str | None = None) -> MultilingualText:
    translations = () if english is None else ((InterfaceLanguage.ENGLISH, english),)
    return MultilingualText(
        original=name, original_language=SPANISH, translations=dict(translations)
    )


# The figures of UC-43 V2.


def test_a_table_of_44_species_with_two_that_the_field_holds_adds_42_and_names_the_two() -> None:
    rows = numbered_species(44)
    held = [
        SpeciesName(common="Oso andino", scientific="Genus3 species3"),
        SpeciesName(common="Puma", scientific="Genus40 species40"),
    ]

    sorted_rows = _sorted(rows, species=held)

    assert len(sorted_rows.free) == 42
    assert [(each.name, each.why, each.holder) for each in sorted_rows.refused] == [
        ("Especie 3", Refusal.SCIENTIFIC_NAME_HELD, "Oso andino"),
        ("Especie 40", Refusal.SCIENTIFIC_NAME_HELD, "Puma"),
    ]
    assert "Especie 3" not in _names(sorted_rows.free)


def test_the_two_rows_of_the_field_that_hold_a_name_are_refused_and_the_others_added() -> None:
    held = [_wording("Oso andino"), _wording("Puma")]
    rows = [
        species_row("Oso andino", "Tremarctos ornatus"),
        species_row("Tapir de montaña", "Tapirus pinchaque"),
        species_row("Puma", "Puma concolor"),
    ]

    sorted_rows = _sorted(rows, values=held)

    assert _names(sorted_rows.free) == ["Tapir de montaña"]
    assert [each.name for each in sorted_rows.refused] == ["Oso andino", "Puma"]


# Reading the headings.


@pytest.mark.parametrize(
    ("heading", "key"),
    [
        ("Nombre científico", "nombre cientifico"),
        ("  CATEGORÍA   UICN ", "categoria uicn"),
        ("scientific_name", "scientific name"),
        ("Feeding-Guild", "feeding guild"),
    ],
)
def test_a_heading_compares_without_capitals_accents_or_extra_spaces(
    heading: str, key: str
) -> None:
    assert heading_key(heading) == key


def test_a_heading_names_its_part_in_spanish_or_in_english() -> None:
    spanish = table(("Nombre", "Nombre científico"), [("Puma", "Puma concolor")])
    english = table(("Name", "Scientific name"), [("Cougar", "Puma concolor")])

    assert [read_rows(each)[0].draft.name for each in (spanish, english)] == ["Puma", "Cougar"]
    assert [read_rows(each)[0].draft.original_language for each in (spanish, english)] == [
        InterfaceLanguage.SPANISH,
        InterfaceLanguage.ENGLISH,
    ]


def test_a_name_in_the_other_language_is_the_translation_of_the_first_name_column() -> None:
    read = read_rows(list_table(("Se revuelca", "Wallows", "Se tumba en el barro", "wallowing")))

    draft = read[0].draft
    assert draft.name == "Se revuelca"
    assert [(each.language, each.text) for each in draft.name_translations] == [
        (InterfaceLanguage.ENGLISH, "Wallows")
    ]
    assert [each.text for each in draft.definitions] == ["Se tumba en el barro"]
    assert draft.camtrap_term == "wallowing"


def test_the_language_of_the_first_name_column_is_the_original_even_when_it_is_english() -> None:
    read = read_rows(table(("Name", "Nombre"), [("Wallows", "Se revuelca")]))

    draft = read[0].draft
    assert (draft.name, draft.original_language) == ("Wallows", InterfaceLanguage.ENGLISH)
    assert [(each.language, each.text) for each in draft.name_translations] == [
        (InterfaceLanguage.SPANISH, "Se revuelca")
    ]


def test_a_row_with_its_name_only_in_the_other_language_has_that_language_as_original() -> None:
    read = read_rows(list_table(("", "Wallows", "", ""), ("Se baña", "Bathes", "", "")))

    assert [
        (each.draft.name, each.draft.original_language, len(each.draft.name_translations))
        for each in read
    ] == [("Wallows", InterfaceLanguage.ENGLISH, 0), ("Se baña", InterfaceLanguage.SPANISH, 1)]


def test_the_cells_of_a_row_are_the_parts_that_its_headings_name() -> None:
    read = read_rows(
        species_table(
            species_row(
                "Zorro andino",
                " Lycalopex  culpaeus",
                taxon_class="Mammalia",
                order="Carnivora",
                family="Canidae",
                iucn="VU",
                national="En peligro",
                guild="carnivoro",
            )
        )
    )

    draft = read[0].draft
    assert draft.scientific_name == "Lycalopex culpaeus"
    assert (draft.taxon_class, draft.taxon_order, draft.taxon_family) == (
        "Mammalia",
        "Carnivora",
        "Canidae",
    )
    assert (draft.iucn_category, draft.national_category) == (
        ThreatCategory.VULNERABLE,
        ThreatCategory.ENDANGERED,
    )
    assert draft.feeding_guild == "carnivoro"


def test_a_blank_row_gives_no_value_and_a_short_row_reads_its_missing_cells_as_empty() -> None:
    read = read_rows(
        table(("Nombre", "Nombre científico"), [("", " "), ("Puma",), ("Tapir", "Tapirus")])
    )

    assert [(each.draft.name, each.draft.scientific_name) for each in read] == [
        ("Puma", None),
        ("Tapir", "Tapirus"),
    ]


def test_a_heading_that_nothing_names_is_no_part_and_a_part_given_twice_takes_the_first_text() -> (
    None
):
    read = read_rows(
        table(("Nombre", "Notas", "Nombre", "Gremio"), [("Puma", "grande", "Otro", "carnivoro")])
    )

    assert read[0].draft.name == "Puma"
    assert read[0].draft.feeding_guild == "carnivoro"


def test_a_part_that_two_columns_name_takes_the_first_column_that_holds_a_text() -> None:
    both = table(
        ("Nombre", "Nombre científico", "Scientific name"),
        [("Puma", "Puma concolor", "Felis concolor"), ("Tapir", "", "Tapirus pinchaque")],
    )

    assert [each.draft.scientific_name for each in read_rows(both)] == [
        "Puma concolor",
        "Tapirus pinchaque",
    ]


_CELLS: dict[Part, tuple[str, object]] = {
    Part.IUCN_CATEGORY: ("VU", ThreatCategory.VULNERABLE),
    Part.NATIONAL_CATEGORY: ("VU", ThreatCategory.VULNERABLE),
}
_READ_BACK: dict[Part, Callable[[ValueDraft], object]] = {
    Part.NAME: lambda draft: draft.name,
    Part.DEFINITION: lambda draft: draft.definitions[0].text if draft.definitions else None,
    Part.SCIENTIFIC_NAME: lambda draft: draft.scientific_name,
    Part.CLASS: lambda draft: draft.taxon_class,
    Part.ORDER: lambda draft: draft.taxon_order,
    Part.FAMILY: lambda draft: draft.taxon_family,
    Part.IUCN_CATEGORY: lambda draft: draft.iucn_category,
    Part.NATIONAL_CATEGORY: lambda draft: draft.national_category,
    Part.FEEDING_GUILD: lambda draft: draft.feeding_guild,
    Part.CAMTRAP_TERM: lambda draft: draft.camtrap_term,
}
# The headings that ``value_tables`` reads, in Spanish and in English.
_PROMISED_HEADINGS = [
    ("Nombre", Part.NAME),
    ("Nombre común", Part.NAME),
    ("Name", Part.NAME),
    ("Common name", Part.NAME),
    ("Definición", Part.DEFINITION),
    ("Definition", Part.DEFINITION),
    ("Nombre científico", Part.SCIENTIFIC_NAME),
    ("Scientific name", Part.SCIENTIFIC_NAME),
    ("Clase", Part.CLASS),
    ("Class", Part.CLASS),
    ("Orden", Part.ORDER),
    ("Order", Part.ORDER),
    ("Familia", Part.FAMILY),
    ("Family", Part.FAMILY),
    ("Categoría UICN", Part.IUCN_CATEGORY),
    ("UICN", Part.IUCN_CATEGORY),
    ("IUCN category", Part.IUCN_CATEGORY),
    ("IUCN", Part.IUCN_CATEGORY),
    ("Categoría nacional", Part.NATIONAL_CATEGORY),
    ("Nacional", Part.NATIONAL_CATEGORY),
    ("National category", Part.NATIONAL_CATEGORY),
    ("National", Part.NATIONAL_CATEGORY),
    ("Gremio trófico", Part.FEEDING_GUILD),
    ("Gremio", Part.FEEDING_GUILD),
    ("Feeding guild", Part.FEEDING_GUILD),
    ("Guild", Part.FEEDING_GUILD),
    ("Término Camtrap DP", Part.CAMTRAP_TERM),
    ("Camtrap DP term", Part.CAMTRAP_TERM),
    ("Camtrap term", Part.CAMTRAP_TERM),
]


@pytest.mark.parametrize(("heading", "part"), _PROMISED_HEADINGS)
def test_each_heading_that_the_page_promises_names_its_part(heading: str, part: Part) -> None:
    cell, expected = _CELLS.get(part, ("cell", "cell"))

    read = read_rows(table((heading,), [(cell,)]))

    assert _READ_BACK[part](read[0].draft) == expected


# The columns that a table lacks (E7).


@pytest.mark.parametrize(
    ("headings", "kind", "lacks"),
    [
        (("Nombre científico",), FieldKind.LIST_OF_VALUES, Part.NAME),
        (("Nombre científico",), FieldKind.SPECIES, Part.NAME),
        (("Nombre común",), FieldKind.SPECIES, Part.SCIENTIFIC_NAME),
        (("Nombre común",), FieldKind.LIST_OF_VALUES, None),
        (("Nombre común", "Nombre científico"), FieldKind.SPECIES, None),
    ],
)
def test_a_table_lacks_the_name_and_for_the_species_field_the_scientific_name(
    headings: tuple[str, ...], kind: FieldKind, lacks: Part | None
) -> None:
    assert missing_column(table(headings, []), kind) is lacks


# The categories of a cell.


@pytest.mark.parametrize(
    ("cell", "category"),
    [
        ("Vulnerable", ThreatCategory.VULNERABLE),
        ("vu", ThreatCategory.VULNERABLE),
        ("CR", ThreatCategory.CRITICALLY_ENDANGERED),
        ("Critically Endangered", ThreatCategory.CRITICALLY_ENDANGERED),
        ("En peligro crítico", ThreatCategory.CRITICALLY_ENDANGERED),
        ("Casi amenazada", ThreatCategory.NEAR_THREATENED),
        ("Preocupación menor", ThreatCategory.LEAST_CONCERN),
        ("No evaluado", ThreatCategory.NOT_EVALUATED),
        ("Extinta en estado silvestre", ThreatCategory.EXTINCT_IN_THE_WILD),
        ("Datos insuficientes", ThreatCategory.DATA_DEFICIENT),
        ("amenazado", None),
        ("", None),
    ],
)
def test_a_cell_names_a_category_by_its_name_its_code_or_its_spanish_name(
    cell: str, category: ThreatCategory | None
) -> None:
    assert category_of(cell) is category


def test_a_row_gives_one_proposal_for_each_list_that_names_a_category() -> None:
    read = read_rows(
        species_table(
            species_row("Zorro", "Lycalopex culpaeus", iucn="Vulnerable"),
            species_row("Puma", "Puma concolor", iucn="NT", national="EN"),
            species_row("Tapir", "Tapirus pinchaque"),
        )
    )

    assert [threat_categories_of(each.draft) for each in read] == [
        ((ThreatList.IUCN, ThreatCategory.VULNERABLE),),
        (
            (ThreatList.IUCN, ThreatCategory.NEAR_THREATENED),
            (ThreatList.NATIONAL, ThreatCategory.ENDANGERED),
        ),
        (),
    ]


# The rows that a field refuses (E1.2).


def test_a_name_that_a_value_holds_in_the_other_language_or_in_other_capitals_is_held() -> None:
    held = [_wording("Venado", "Deer")]
    rows = [
        species_row("DEER", "Odocoileus virginianus"),
        species_row("venado", "Mazama rufina"),
        species_row("Tapir", "Tapirus pinchaque"),
    ]

    sorted_rows = _sorted(rows, values=held)

    assert _names(sorted_rows.free) == ["Tapir"]
    assert [each.why for each in sorted_rows.refused] == [Refusal.NAME_HELD_BY_VALUE] * 2
    assert [each.holder for each in sorted_rows.refused] == ["Venado", "Venado"]


def test_a_name_that_a_field_of_the_organisation_holds_is_refused_and_names_that_field() -> None:
    sorted_rows = _sorted(
        [species_row("sexo", "Genus sp")], kind=FieldKind.LIST_OF_VALUES, fields=[_wording("Sexo")]
    )

    assert _names(sorted_rows.free) == []
    assert [(each.why, each.holder) for each in sorted_rows.refused] == [
        (Refusal.NAME_HELD_BY_FIELD, "Sexo")
    ]


def test_a_scientific_name_that_another_species_holds_is_refused_whatever_its_capitals() -> None:
    sorted_rows = _sorted(
        [species_row("Puma andino", "puma  CONCOLOR")],
        species=[SpeciesName(common="Puma", scientific="Puma concolor")],
    )

    assert [(each.name, each.why, each.holder) for each in sorted_rows.refused] == [
        ("Puma andino", Refusal.SCIENTIFIC_NAME_HELD, "Puma")
    ]


def test_a_scientific_name_that_a_species_holds_is_no_concern_of_a_list_field() -> None:
    sorted_rows = _sorted(
        [species_row("Puma andino", "Puma concolor")],
        kind=FieldKind.LIST_OF_VALUES,
        species=[SpeciesName(common="Puma", scientific="Puma concolor")],
    )

    assert _names(sorted_rows.free) == ["Puma andino"]


def test_the_second_of_two_equal_rows_is_refused_and_names_the_first() -> None:
    sorted_rows = _sorted(
        [species_row("Puma", "Puma concolor"), species_row("PUMA", "Otro nombre")]
    )

    assert _names(sorted_rows.free) == ["Puma"]
    assert [(each.name, each.why, each.holder) for each in sorted_rows.refused] == [
        ("PUMA", Refusal.NAME_HELD_BY_VALUE, "Puma")
    ]


def test_the_second_of_two_rows_with_one_scientific_name_is_refused() -> None:
    sorted_rows = _sorted(
        [species_row("Puma", "Puma concolor"), species_row("Cougar", "Puma concolor")]
    )

    assert _names(sorted_rows.free) == ["Puma"]
    assert [(each.name, each.why) for each in sorted_rows.refused] == [
        ("Cougar", Refusal.SCIENTIFIC_NAME_HELD)
    ]


def test_a_refused_row_holds_no_name_for_the_rows_after_it() -> None:
    sorted_rows = _sorted(
        [
            species_row("Puma", "Puma concolor"),
            species_row("Puma", "Otro nombre"),
            species_row("Otro nombre", "Otro nombre"),
        ]
    )

    assert _names(sorted_rows.free) == ["Puma", "Otro nombre"]


def test_a_row_without_a_name_or_without_a_scientific_name_is_refused_with_its_label() -> None:
    sorted_rows = _sorted(
        [
            species_row("", "Puma concolor"),
            species_row("Tapir", ""),
            ("", "", "Mammalia"),
        ]
    )

    assert [(each.name, each.why) for each in sorted_rows.refused] == [
        ("Puma concolor", Refusal.NO_NAME),
        ("Tapir", Refusal.NO_SCIENTIFIC_NAME),
        ("Mammalia", Refusal.NO_NAME),
    ]


def test_a_list_row_needs_no_scientific_name() -> None:
    sorted_rows = sort_rows(
        read_rows(list_table(("Se revuelca", "", "", ""))),
        kind=FieldKind.LIST_OF_VALUES,
        value_names=(),
        field_names=(),
        species=(),
    )

    assert _names(sorted_rows.free) == ["Se revuelca"]


def test_a_row_whose_category_cell_names_no_category_is_added_and_proposes_nothing() -> None:
    # «VU A2cd» is the usual way to write a category with its criteria (UC-43 V2.1, Q2).
    rows = [
        species_row("Zorro", "Lycalopex culpaeus", iucn="VU A2cd", national="muy raro"),
        species_row("Puma", "Puma concolor", iucn="VU A2cd", national="EN"),
        species_row("Tapir", "Tapirus pinchaque", iucn="NT", national="VU A2cd"),
    ]

    sorted_rows = _sorted(rows)

    assert not sorted_rows.refused
    assert [threat_categories_of(each) for each in sorted_rows.free] == [
        (),
        ((ThreatList.NATIONAL, ThreatCategory.ENDANGERED),),
        ((ThreatList.IUCN, ThreatCategory.NEAR_THREATENED),),
    ]


def test_a_row_with_two_things_wrong_names_the_first_rule_that_refuses_it() -> None:
    held = [_wording("Puma")]

    sorted_rows = _sorted([species_row("Puma", "")], values=held)

    assert [each.why for each in sorted_rows.refused] == [Refusal.NO_SCIENTIFIC_NAME]


def test_the_rows_refused_for_a_held_name_are_apart_from_the_rows_that_lack_a_cell() -> None:
    held = [_wording("Puma")]
    rows = [
        species_row("Puma", "Puma concolor"),
        species_row("Gato", ""),
        species_row("", "Tapirus pinchaque"),
        species_row("Tapir", "Tapirus bairdii"),
    ]

    sorted_rows = _sorted(rows, values=held)

    assert [each.name for each in sorted_rows.in_use] == ["Puma"]
    assert [(each.name, each.why) for each in sorted_rows.incomplete] == [
        ("Gato", Refusal.NO_SCIENTIFIC_NAME),
        ("Tapirus pinchaque", Refusal.NO_NAME),
    ]


def test_a_name_that_two_holders_hold_names_the_holder_of_the_first_name_in_order() -> None:
    # The holder must not depend on the order in which a caller lists the names, which a set of
    # words leaves to the hash seed.
    held = HeldNames()
    held.hold(["deer"], "Venado")
    held.hold(["wolf"], "Lobo")

    assert held.holder_of(["wolf", "deer"]) == "Venado"


# Every row is added or refused, never both.

_LABELS = st.sampled_from(["Puma", "puma", "Venado", "VENADO", "Tapir", "Oso", "oso", "Zorro"])
_SCIENTIFIC = st.sampled_from(["Puma concolor", "puma  concolor", "Mazama rufina", "Tapirus", ""])
_ROWS = st.lists(st.tuples(_LABELS | st.just(""), _SCIENTIFIC), max_size=12)
_HELD = st.lists(_LABELS, max_size=3)


@given(rows=_ROWS, held=_HELD)
def test_every_row_of_a_table_is_either_added_or_named_as_refused_never_both(
    rows: list[tuple[str, str]], held: list[str]
) -> None:
    # A row with no cell filled is the blank last line of a pasted table and counts as no row.
    rows = [(name, scientific) for name, scientific in rows if name or scientific]
    table_rows = [species_row(name, scientific) for name, scientific in rows]
    value_names = [_wording(name) for name in held]

    sorted_rows = _sorted(table_rows, values=value_names)

    # Each row has one outcome, so the two lists together hold as many rows as the table has, and
    # the rows that the field takes stay in the table's order.
    assert len(sorted_rows.free) + len(sorted_rows.refused) == len(rows)
    assert [(each.name, each.scientific_name) for each in sorted_rows.free] == _expected_free(
        rows, held
    )


def _expected_free(rows: list[tuple[str, str]], held: list[str]) -> list[tuple[str, str]]:
    # The model of the rule on plain pairs: a row is free when it gives both names and neither a
    # held value nor an earlier free row holds its name or its scientific name.
    names = {name.casefold() for name in held}
    sciences: set[str] = set()
    free: list[tuple[str, str]] = []
    for name, scientific in rows:
        science = " ".join(scientific.casefold().split())
        if not name or not scientific or name.casefold() in names or science in sciences:
            continue
        names.add(name.casefold())
        sciences.add(science)
        free.append((name, " ".join(scientific.split())))
    return free


# Groups.


def _draft(**given: str | None) -> ValueDraft:
    return read_rows(
        species_table(
            species_row(
                "Zorro",
                "Lycalopex culpaeus",
                taxon_class=given.get("taxon_class") or "",
                order=given.get("order") or "",
                family=given.get("family") or "",
            )
        )
    )[0].draft


def test_a_row_names_its_class_its_order_and_its_family_from_the_widest_to_the_finest() -> None:
    row = _draft(taxon_class="Mammalia", order="Carnivora", family="Canidae")

    assert groups_of(row) == (
        GroupName(TaxonRank.CLASS, "Mammalia"),
        GroupName(TaxonRank.ORDER, "Carnivora"),
        GroupName(TaxonRank.FAMILY, "Canidae"),
    )
    assert finest_group(row) == GroupName(TaxonRank.FAMILY, "Canidae")


def test_a_group_keeps_one_space_between_the_words_of_a_draft_that_holds_more() -> None:
    # A draft that a caller builds by hand may keep the spaces of a pasted cell.
    row = _draft().model_copy(update={"taxon_family": "  Canidae   sp "})

    assert groups_of(row) == (GroupName(TaxonRank.FAMILY, "Canidae sp"),)


@pytest.mark.parametrize(
    ("given", "rank"),
    [
        ({"taxon_class": "Mammalia", "order": "Carnivora"}, TaxonRank.ORDER),
        ({"taxon_class": "Mammalia"}, TaxonRank.CLASS),
        ({"family": "Canidae"}, TaxonRank.FAMILY),
    ],
)
def test_a_species_joins_the_finest_group_that_its_row_names(
    given: dict[str, str], rank: TaxonRank
) -> None:
    group = finest_group(_draft(**given))

    assert group is not None
    assert group.rank is rank


def test_a_row_that_names_no_class_no_order_and_no_family_joins_no_group() -> None:
    row = _draft()

    assert not groups_of(row)
    assert finest_group(row) is None


def test_the_groups_that_the_list_lacks_come_once_in_the_order_of_the_rows() -> None:
    rows = [
        _draft(taxon_class="Mammalia", order="Carnivora", family="Canidae"),
        _draft(taxon_class="mammalia", order="Carnivora", family="Felidae"),
        _draft(taxon_class="Aves", order="Passeriformes", family="Canidae"),
    ]
    listed = {(TaxonRank.ORDER, "carnivora")}

    assert unlisted_groups(rows, listed) == [
        GroupName(TaxonRank.CLASS, "Mammalia"),
        GroupName(TaxonRank.FAMILY, "Canidae"),
        GroupName(TaxonRank.FAMILY, "Felidae"),
        GroupName(TaxonRank.CLASS, "Aves"),
        GroupName(TaxonRank.ORDER, "Passeriformes"),
    ]


def test_a_name_that_two_ranks_share_is_two_groups() -> None:
    row = _draft(order="Felidae", family="Felidae")

    assert [each.rank for each in unlisted_groups([row], {(TaxonRank.ORDER, "felidae")})] == [
        TaxonRank.FAMILY
    ]


# The rows that the screen never offers.


@pytest.mark.parametrize(
    ("kind", "fixed"),
    [
        (FieldKind.NUMBER, False),
        (FieldKind.INDIVIDUAL, False),
        (FieldKind.LIST_OF_VALUES, True),
    ],
)
def test_a_field_that_takes_no_table_is_refused(kind: FieldKind, *, fixed: bool) -> None:
    with pytest.raises(InvalidInputError):
        refuse_unfit_field(kind=kind, fixed=fixed)


@pytest.mark.parametrize("kind", [FieldKind.LIST_OF_VALUES, FieldKind.SPECIES])
def test_a_list_field_and_the_species_field_take_a_table(kind: FieldKind) -> None:
    refuse_unfit_field(kind=kind, fixed=False)


def test_a_mark_on_a_value_that_the_field_does_not_hold_is_refused() -> None:
    held = [FieldValueId(uuid.UUID(int=1)), FieldValueId(uuid.UUID(int=2))]

    refuse_foreign_values({held[0]}, held)
    refuse_foreign_values(set(), held)
    with pytest.raises(InvalidInputError):
        refuse_foreign_values({held[0], FieldValueId(uuid.UUID(int=3))}, held)


def test_a_row_with_no_name_is_named_by_its_scientific_name_whatever_cell_comes_first() -> None:
    sorted_rows = sort_rows(
        read_rows(
            table(("Familia", "Nombre científico", "Nombre"), [("Felidae", "Puma concolor", "")])
        ),
        kind=FieldKind.SPECIES,
        value_names=(),
        field_names=(),
        species=(),
    )

    assert [(each.name, each.why) for each in sorted_rows.refused] == [
        ("Puma concolor", Refusal.NO_NAME)
    ]
