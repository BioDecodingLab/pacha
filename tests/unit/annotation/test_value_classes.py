"""The classes that a table of values writes: the group, the proposal and the mark (UC-43 V2, V4).

Each class is a version or a record of its own, so these tests check what each one holds, how it
reads back as the body of its record and which version a mark makes. The names are invented
(D-1082, C32 of D-1070).
"""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.annotation.domain import (
    REJECTION_REASON,
    FieldValue,
    ObservationField,
    Species,
    TaxonomicGroup,
    ThreatCategoryProposal,
)
from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel.enumerations import (
    LevelOfMeasurement,
    TaxonRank,
    ThreatCategory,
    ThreatCategoryProposalState,
    ThreatList,
)
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, SpeciesId
from tests.support.fields import SPANISH, draft, value_row

_NOW = dt.datetime(2026, 11, 5, 10, 0, tzinfo=dt.UTC)
_LATER = _NOW + dt.timedelta(minutes=5)
_ORGANISATION = OrganisationId(uuid.UUID(int=3))
_PERSON = PersonId(uuid.UUID(int=7))


def _field_with(*names: str) -> ObservationField:
    # A field in the version in force, with the values that its rows derived.
    new_field = ObservationField.create(
        _ORGANISATION, draft("Altura"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )
    values = new_field.add_values([value_row(each) for each in names], added_at=_NOW)
    return dataclasses.replace(new_field, values=tuple(values))


def _species() -> Species:
    species_field = ObservationField.create(
        _ORGANISATION, draft("Especie"), LevelOfMeasurement.NOMINAL, made_at=_NOW
    )
    return Species.create(
        species_field,
        wording_of("Puma", SPANISH, ()),
        None,
        None,
        "Puma concolor",
        TaxonRank.SPECIES,
        None,
        None,
        _NOW,
        position=0,
    )


# The group.


def test_a_group_is_its_own_record_with_the_name_the_table_writes_with_single_spaces() -> None:
    group = TaxonomicGroup.create("  Felidae  ", TaxonRank.FAMILY, _ORGANISATION, made_at=_NOW)

    assert group.name == "Felidae"
    assert (group.rank, group.organisation) == (TaxonRank.FAMILY, _ORGANISATION)
    assert group.record_type == "TaxonomicGroup"
    assert group.body() == {
        "group": str(group.id),
        "name": "Felidae",
        "rank": "family",
        "organisation": str(_ORGANISATION),
    }


def test_each_group_takes_an_identifier_of_its_own() -> None:
    first = TaxonomicGroup.create("Felidae", TaxonRank.FAMILY, _ORGANISATION, made_at=_NOW)
    second = TaxonomicGroup.create("Felidae", TaxonRank.FAMILY, _ORGANISATION, made_at=_NOW)

    assert first.id != second.id


# The proposal.


def test_a_species_proposes_a_pending_category_of_a_list_for_the_person_who_gave_the_table() -> (
    None
):
    species = _species()

    proposal = species.propose(
        _PERSON, ThreatList.NATIONAL, ThreatCategory.ENDANGERED, made_at=_NOW
    )

    assert isinstance(proposal, ThreatCategoryProposal)
    assert (proposal.threat_list, proposal.category) == (
        ThreatList.NATIONAL,
        ThreatCategory.ENDANGERED,
    )
    assert (proposal.state, proposal.rejection_reason) == (
        ThreatCategoryProposalState.PENDING,
        None,
    )
    assert (proposal.proposed_by, proposal.species) == (_PERSON, SpeciesId(species.id))


def test_the_body_of_a_proposal_names_its_species_its_list_its_category_and_its_author() -> None:
    species = _species()
    proposal = species.propose(_PERSON, ThreatList.IUCN, ThreatCategory.VULNERABLE, made_at=_NOW)

    assert proposal.record_type == "ThreatCategoryProposal"
    assert proposal.body() == {
        "proposal": str(proposal.id),
        "species": str(species.id),
        "threat_list": "IUCN",
        "category": "Vulnerable",
        "proposed_by": str(_PERSON),
    }


def test_a_rejection_gives_the_proposal_rejected_and_adds_only_her_reason_to_its_body() -> None:
    proposal = _species().propose(_PERSON, ThreatList.IUCN, ThreatCategory.VULNERABLE, made_at=_NOW)

    rejected = proposal.reject("Listed already")

    assert (rejected.state, rejected.rejection_reason) == (
        ThreatCategoryProposalState.REJECTED,
        "Listed already",
    )
    assert rejected.body() == {**proposal.body(), REJECTION_REASON: "Listed already"}


# The mark.


def test_a_mark_makes_a_version_that_replaces_the_one_in_force_and_keeps_everything_else() -> None:
    # A retired value with a definition, so that a mark which dropped either would change it.
    value = dataclasses.replace(
        _field_with("Camina").values[0],
        definition=wording_of("Se desplaza a pie", SPANISH, ()),
        retired=True,
    )

    marked = value.show_first(shown=True, made_at=_LATER)

    assert marked.record_type == FieldValue.record_type
    assert (marked.definition, marked.retired) == (value.definition, True)
    assert (marked.version, marked.supersedes, marked.shown_first) == (2, value.record, True)
    assert marked.record != value.record
    assert dataclasses.replace(
        marked, version=1, record=value.record, supersedes=None, shown_first=False
    ) == dataclasses.replace(value)


def test_a_mark_on_a_species_is_a_field_value_that_names_no_taxon() -> None:
    marked = _species().show_first(shown=True, made_at=_LATER)

    assert marked.record_type == FieldValue.record_type
    assert "scientific_name" not in marked.body()


@pytest.mark.parametrize(
    ("marked", "changed"),
    [
        (set[str](), set[str]()),
        ({"A"}, {"A"}),
        ({"A", "B"}, {"A", "B"}),
        ({"C"}, {"C"}),
    ],
)
def test_a_mark_gives_a_version_to_each_value_that_changes_and_to_no_other(
    marked: set[str], changed: set[str]
) -> None:
    new_field = _field_with("A", "B", "C")
    names = {each.name.original: each.id for each in new_field.values}

    versions = new_field.mark_shown_first({names[each] for each in marked}, made_at=_LATER)

    assert {each.name.original for each in versions} == changed
    assert [each.position for each in versions] == sorted(each.position for each in versions)
    assert all(each.shown_first for each in versions)


def test_a_mark_that_the_values_hold_already_gives_no_version_and_a_cleared_mark_gives_one() -> (
    None
):
    new_field = _field_with("A", "B")
    marked = {new_field.values[0].id}
    first = new_field.mark_shown_first(marked, made_at=_LATER)
    after = dataclasses.replace(new_field, values=(first[0], new_field.values[1]))

    assert after.mark_shown_first(marked, made_at=_LATER) == []
    cleared = after.mark_shown_first(set(), made_at=_LATER)
    assert [(each.name.original, each.shown_first) for each in cleared] == [("A", False)]
