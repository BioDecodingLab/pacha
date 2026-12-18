"""The settings that a split, a merge and a restriction give through the rule version in force.

The tests build a rule version and a field in memory, act on one method of the rule and assert the
setting it makes, so no database is open (UC-43 V3, V5; D-946, D-955).
"""

import datetime as dt
import uuid
from typing import Final

from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.domain import (
    ConsensusRule,
    FieldConsensusSetting,
    ObservationField,
    RuleSettings,
    SpeciesConsensusSetting,
)
from pacha.annotation.field_rules import level_for
from pacha.shared_kernel.dtos import SpeciesThreat
from pacha.shared_kernel.enumerations import FieldKind, ThreatCategory
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    OrganisationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SpeciesId,
)
from tests.support.fields import draft, value_row
from tests.support.value_replacement_contract import species_draft

_MADE_AT: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_LATER: Final = _MADE_AT + dt.timedelta(minutes=5)
_RULE_ID: Final = RecordId(uuid.UUID(int=8))


def _rule(*threats: SpeciesThreat) -> ConsensusRule:
    return ConsensusRule(
        id=_RULE_ID,
        number=RuleVersionNumber(3),
        organisation=OrganisationId(uuid.UUID(int=3)),
        signed_by=PersonId(uuid.UUID(int=1)),
        signed_at=_MADE_AT,
        values=DEFAULT_RULE,
        settings=RuleSettings(species=threats),
    )


def _species_field() -> ObservationField:
    return ObservationField.create(
        OrganisationId(uuid.UUID(int=3)),
        draft("Especie", kind=FieldKind.SPECIES),
        level_for(FieldKind.SPECIES),
        made_at=_MADE_AT,
    )


def test_a_new_species_takes_the_setting_of_the_species_it_replaces() -> None:
    old = SpeciesId(uuid.UUID(int=21))
    rule = _rule(
        SpeciesThreat(species=old, iucn=ThreatCategory.VULNERABLE, national=None, sensitive=True)
    )
    new = _species_field().add_values(
        [species_draft("Venado andino", "Mazama andina")], added_at=_LATER
    )

    (setting,) = rule.add_species_settings(new, {FieldValueId(old)}, made_at=_LATER)

    assert (setting.rule, setting.species, setting.field) == (
        _RULE_ID,
        SpeciesId(new[0].id),
        new[0].field,
    )
    assert (setting.iucn_category, setting.national_category, setting.sensitive) == (
        ThreatCategory.VULNERABLE,
        None,
        True,
    )


def test_a_species_whose_old_values_hold_no_setting_takes_no_category_and_no_mark() -> None:
    new = _species_field().add_values(
        [species_draft("Venado andino", "Mazama andina")], added_at=_LATER
    )

    (setting,) = _rule().add_species_settings(
        new, {FieldValueId(uuid.UUID(int=21))}, made_at=_LATER
    )

    assert (setting.iucn_category, setting.national_category, setting.sensitive) == (
        None,
        None,
        False,
    )


def test_a_merge_takes_the_setting_of_the_most_threatened_value_it_joins() -> None:
    plain, worse = SpeciesId(uuid.UUID(int=21)), SpeciesId(uuid.UUID(int=22))
    rule = _rule(
        SpeciesThreat(species=plain, iucn=ThreatCategory.VULNERABLE, national=None, sensitive=True),
        SpeciesThreat(
            species=worse,
            iucn=ThreatCategory.ENDANGERED,
            national=ThreatCategory.NEAR_THREATENED,
            sensitive=False,
        ),
    )
    new = _species_field().add_values(
        [species_draft("Venado unido", "Mazama unida")], added_at=_LATER
    )

    (setting,) = rule.add_species_settings(
        new, {FieldValueId(plain), FieldValueId(worse)}, made_at=_LATER
    )

    assert (setting.iucn_category, setting.national_category, setting.sensitive) == (
        ThreatCategory.ENDANGERED,
        ThreatCategory.NEAR_THREATENED,
        False,
    )


def test_only_a_species_takes_a_setting() -> None:
    plain_field = ObservationField.create(
        OrganisationId(uuid.UUID(int=3)),
        draft("Pelaje"),
        level_for(FieldKind.LIST_OF_VALUES),
        made_at=_MADE_AT,
    )
    new = plain_field.add_values([value_row("Claro")], added_at=_LATER)

    assert _rule().add_species_settings(new, set(), made_at=_LATER) == []


def test_each_new_species_has_a_setting_of_its_own_in_the_order_given() -> None:
    new = _species_field().add_values(
        [species_draft("Uno", "Mazama una"), species_draft("Dos", "Mazama dos")], added_at=_LATER
    )

    settings = _rule().add_species_settings(new, set(), made_at=_LATER)

    assert [each.species for each in settings] == [each.id for each in new]
    assert len({each.record for each in settings}) == 2
    assert all(isinstance(each, SpeciesConsensusSetting) for each in settings)


def test_the_body_of_a_species_setting_names_its_rule_species_field_categories_and_mark() -> None:
    old = SpeciesId(uuid.UUID(int=21))
    rule = _rule(
        SpeciesThreat(species=old, iucn=ThreatCategory.ENDANGERED, national=None, sensitive=True)
    )
    new = _species_field().add_values([species_draft("Uno", "Mazama una")], added_at=_LATER)

    (setting,) = rule.add_species_settings(new, {FieldValueId(old)}, made_at=_LATER)

    assert setting.body() == {
        "rule": str(_RULE_ID),
        "species": str(new[0].id),
        "field": str(new[0].field),
        "iucn_category": "Endangered",
        "national_category": None,
        "sensitive": True,
    }


def test_a_restricted_field_asks_the_agreeing_answers_that_she_chose() -> None:
    field = ObservationField.create(
        OrganisationId(uuid.UUID(int=3)),
        draft("Madriguera"),
        level_for(FieldKind.LIST_OF_VALUES),
        made_at=_MADE_AT,
    )
    restriction = RecordId(uuid.UUID(int=31))

    setting = _rule().restrict_field(field, 4, restriction=restriction, made_at=_LATER)

    assert isinstance(setting, FieldConsensusSetting)
    assert setting.body() == {
        "rule": str(_RULE_ID),
        "field": str(field.id),
        "agreeing_answers": 4,
        "restriction": str(restriction),
    }
    assert setting.record == setting.id
