"""The rules of a merge, a split and a restriction that need no file and no clock (UC-43 V3, V5).

The tests arrange the values and the field in memory, act on one rule of the domain classes and
assert what the next version says, so no database is open (C18 of D-1066).
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import AnswerBlanking, FieldValue, ObservationField
from pacha.annotation.field_rules import level_for, most_threatened, wording_of
from pacha.shared_kernel.dtos import SpeciesThreat
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldReaders,
    InterfaceLanguage,
    ThreatCategory,
)
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationId,
    OrganisationId,
    RecordId,
    SpeciesId,
)
from tests.support.fields import draft, number_draft, value_row

_MADE_AT = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_LATER = _MADE_AT + dt.timedelta(minutes=5)
_ORGANISATION = OrganisationId(uuid.UUID(int=7))


def _field() -> ObservationField:
    # A list field of three values, which a clause merges or splits.
    names = ("Claro", "Oscuro", "Manchado")
    return ObservationField.create(
        _ORGANISATION,
        draft("Pelaje", values=tuple(value_row(each) for each in names)),
        level_for(FieldKind.LIST_OF_VALUES),
        made_at=_MADE_AT,
    )


def _threat(
    number: int,
    iucn: ThreatCategory | None = None,
    national: ThreatCategory | None = None,
    *,
    sensitive: bool = False,
) -> SpeciesThreat:
    return SpeciesThreat(
        species=SpeciesId(uuid.UUID(int=number)), iucn=iucn, national=national, sensitive=sensitive
    )


def _values_of(field: ObservationField) -> list[FieldValue]:
    # The field holds the values that add_values makes, as the service reads them back.
    rows = [value_row(each) for each in ("Claro", "Oscuro", "Manchado")]
    return field.add_values(rows, added_at=_MADE_AT)


# The most threatened species among the values that a merge replaces.


def test_most_threatened_gives_none_when_no_value_has_a_setting() -> None:
    settings = [_threat(1, ThreatCategory.ENDANGERED)]

    assert most_threatened(settings, [FieldValueId(uuid.UUID(int=2))]) is None


def test_most_threatened_reads_the_worse_of_the_two_lists() -> None:
    vulnerable = _threat(1, ThreatCategory.VULNERABLE)
    on_the_national_list = _threat(2, None, ThreatCategory.ENDANGERED)
    values = [FieldValueId(uuid.UUID(int=1)), FieldValueId(uuid.UUID(int=2))]

    assert most_threatened([vulnerable, on_the_national_list], values) == on_the_national_list


def test_most_threatened_ranks_a_species_without_a_category_below_every_category() -> None:
    uncategorised = _threat(1, sensitive=True)
    not_evaluated = _threat(2, ThreatCategory.NOT_EVALUATED)
    values = [FieldValueId(uuid.UUID(int=1)), FieldValueId(uuid.UUID(int=2))]

    assert most_threatened([uncategorised, not_evaluated], values) == not_evaluated


def test_most_threatened_leaves_out_the_species_that_the_merge_does_not_replace() -> None:
    elsewhere = _threat(1, ThreatCategory.EXTINCT)
    joined = _threat(2, ThreatCategory.LEAST_CONCERN)

    assert most_threatened([elsewhere, joined], [FieldValueId(uuid.UUID(int=2))]) == joined


def test_most_threatened_breaks_a_tie_for_the_sensitive_species_then_the_lower_identifier() -> None:
    plain = _threat(1, ThreatCategory.VULNERABLE)
    marked = _threat(3, ThreatCategory.VULNERABLE, sensitive=True)
    marked_too = _threat(2, ThreatCategory.VULNERABLE, sensitive=True)
    values = [FieldValueId(uuid.UUID(int=each)) for each in (1, 2, 3)]

    assert most_threatened([plain, marked, marked_too], values) == marked_too


_CATEGORIES = st.one_of(st.none(), st.sampled_from(ThreatCategory))
_THREATS = st.lists(
    st.builds(
        _threat,
        st.integers(min_value=1, max_value=8),
        _CATEGORIES,
        _CATEGORIES,
        sensitive=st.booleans(),
    ),
    unique_by=lambda each: each.species,
    max_size=8,
)


def _worst(setting: SpeciesThreat) -> int:
    scale = list(ThreatCategory)
    return min(
        scale.index(each) if each is not None else len(scale)
        for each in (setting.iucn, setting.national)
    )


@given(settings=_THREATS, joined=st.sets(st.integers(min_value=1, max_value=8), max_size=8))
def test_most_threatened_picks_a_setting_that_no_joined_species_outranks(
    settings: list[SpeciesThreat], joined: set[int]
) -> None:
    values = [FieldValueId(uuid.UUID(int=each)) for each in joined]
    among = [each for each in settings if each.species in {SpeciesId(v) for v in values}]

    picked = most_threatened(settings, values)

    assert (picked is None) == (not among)
    assert picked is None or (
        picked in among and all(_worst(picked) <= _worst(each) for each in among)
    )


@given(settings=_THREATS, joined=st.sets(st.integers(min_value=1, max_value=8), max_size=8))
def test_most_threatened_gives_one_setting_whatever_the_order_of_the_settings(
    settings: list[SpeciesThreat], joined: set[int]
) -> None:
    values = [FieldValueId(uuid.UUID(int=each)) for each in joined]

    assert most_threatened(settings, values) == most_threatened(settings[::-1], values)


# The retirement of a value.


def test_a_retired_value_keeps_its_name_and_names_the_values_that_replace_it() -> None:
    old, *_ = _values_of(_field())
    new = _field().add_values([value_row("Claro y oscuro")], added_at=_LATER)

    retired = old.retire(new, made_at=_LATER)

    assert (retired.retired, retired.name, retired.replaced_by) == (
        True,
        old.name,
        frozenset(each.id for each in new),
    )
    assert (retired.version, retired.supersedes) == (old.version + 1, old.record)


def test_a_second_retirement_adds_its_values_to_the_first_and_keeps_the_ones_before() -> None:
    old, *_ = _values_of(_field())
    first, second = _field().add_values([value_row("Uno"), value_row("Dos")], added_at=_LATER)

    twice = old.retire([first], made_at=_LATER).retire([second], made_at=_LATER)

    assert twice.replaced_by == {first.id, second.id}


def test_the_body_of_a_value_lists_its_replacements_in_order_and_only_when_it_has_some() -> None:
    old, *_ = _values_of(_field())
    first, second = _field().add_values([value_row("Uno"), value_row("Dos")], added_at=_LATER)

    retired = old.retire([second, first], made_at=_LATER)

    assert "replaced_by" not in old.body()
    assert retired.body()["replaced_by"] == sorted([str(first.id), str(second.id)])


def test_a_rename_after_a_merge_keeps_the_link_to_the_value_that_replaced_it() -> None:
    old, *_ = _values_of(_field())
    (new,) = _field().add_values([value_row("Uno")], added_at=_LATER)
    retired = old.retire([new], made_at=_LATER)

    renamed = retired.revise(
        wording_of("Claro antiguo", InterfaceLanguage.SPANISH, ()),
        None,
        retired=False,
        identified_individually=False,
        made_at=_LATER,
    )

    assert (renamed.replaced_by, renamed.retired) == (frozenset({new.id}), True)


def test_the_field_retires_only_its_own_values_in_the_order_of_its_list() -> None:
    field = _field()
    values = field.add_values(
        [value_row("Claro"), value_row("Oscuro"), value_row("Manchado")], added_at=_MADE_AT
    )
    with_values = ObservationField(**{**field.__dict__, "values": tuple(values)})
    (new,) = with_values.add_values([value_row("Nuevo")], added_at=_LATER, first_position=3)

    retired = with_values.retire_values({values[2].id, values[0].id}, [new], made_at=_LATER)

    assert [each.id for each in retired] == [values[0].id, values[2].id]


def test_the_field_refuses_to_retire_a_value_that_it_does_not_hold() -> None:
    field = _field()
    (new,) = field.add_values([value_row("Nuevo")], added_at=_LATER)

    with pytest.raises(ValueError, match="do not belong"):
        field.retire_values({FieldValueId(uuid.UUID(int=99))}, [new], made_at=_LATER)


# The readers of a field, and the blanking of its answers.


def test_changing_the_readers_makes_the_next_version_that_replaces_the_one_in_force() -> None:
    field = _field()

    restricted = field.change_readers(FieldReaders.COORDINATORS_ONLY, made_at=_LATER)

    assert restricted.readers is FieldReaders.COORDINATORS_ONLY
    assert (restricted.version, restricted.supersedes) == (field.version + 1, field.record)
    assert restricted.record != field.record


def test_changing_the_readers_keeps_the_unit_of_a_number_field() -> None:
    number = ObservationField.create(
        _ORGANISATION,
        number_draft("Largo de la cola", unit="cm"),
        level_for(FieldKind.NUMBER),
        made_at=_MADE_AT,
    )

    restricted = number.change_readers(FieldReaders.COORDINATORS_ONLY, made_at=_LATER)

    assert type(restricted) is type(number)
    assert restricted.body() == {**number.body(), "readers": "coordinators only", "version": 2}


def test_a_blanking_replaces_the_answers_first_record_and_holds_no_value_of_the_answer() -> None:
    field = _field()
    answers = [ObservationId(uuid.UUID(int=each)) for each in (5, 6)]

    blankings = field.blank_answers(answers, made_at=_LATER)

    assert [each.supersedes for each in blankings] == [RecordId(each) for each in answers]
    assert len({each.record for each in blankings}) == 2
    assert all(isinstance(each, AnswerBlanking) for each in blankings)
    assert blankings[0].body() == {
        "blanked": True,
        "answer": str(answers[0]),
        "field": str(field.id),
    }
