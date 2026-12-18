"""The rule page reads the version in force, its species and the pending proposals from the file.

Each test founds an organisation in Annotation's real SQLite file, whose expert proposed a
category for its species, and a second organisation in the same file, whose rows the queries of
UC-37 must leave out.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import ParameterChange, RestrictedFieldAgreement, SpeciesThreat
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, SpeciesId
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.rule_contract import RuleScene, field_of, proposal_record_of


@dataclass
class _TwoOrganisations:
    """The scene's organisation and a second one, which marks its own species sensitive.

    Attributes:
        scene: The founded organisation, whose coordinator asks.
        foreign: The second organisation's sensitive species.
    """

    scene: RuleScene
    foreign: SpeciesId


@pytest.fixture
def organisations(tmp_path: Path) -> Iterator[_TwoOrganisations]:
    """Found both organisations in a file of the test's own."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RuleScene.found(world)
        world.people.give(scene.proposal_record.author, Role.EXPERT)
        other = founding_record(
            world.clock, organisation=OrganisationId(uuid.uuid4()), founder=PersonId(uuid.uuid4())
        )
        world.arrive(other)
        foreign = SpeciesId(uuid.uuid4())
        scene.add_species(
            foreign, "Tapirus alienus", sensitive=True, field=field_of(other, FieldRole.SPECIES)
        )
        world.arrive(proposal_record_of(world, foreign))
        yield _TwoOrganisations(scene, foreign)


def test_the_rule_lists_only_its_organisation_s_marked_species_as_sensitive(
    organisations: _TwoOrganisations,
) -> None:
    scene = organisations.scene
    unmarked = SpeciesId(uuid.uuid4())
    scene.add_species(unmarked, "Dasyprocta inventa")
    scene.change(1)

    shown = scene.world.service.get_consensus_rule(scene.coordinator)

    assert shown.parameters.sensitive_species == frozenset({scene.species})


def test_a_species_with_no_setting_shows_no_category_and_its_own_mark(
    organisations: _TwoOrganisations,
) -> None:
    scene = organisations.scene
    unmarked = SpeciesId(uuid.uuid4())
    scene.add_species(unmarked, "Dasyprocta inventa")
    scene.change(1)

    threat = scene.world.service.get_species_threat(scene.coordinator, unmarked)

    # Version 2 gives the scene's species its categories and its sensitive mark, not this one.
    assert threat == SpeciesThreat(species=unmarked, iucn=None, national=None, sensitive=False)


def test_the_proposals_run_from_the_oldest_without_a_rejected_or_a_foreign_one(
    organisations: _TwoOrganisations,
) -> None:
    scene = organisations.scene
    world = scene.world
    world.service.reject_threat_category_proposal(
        scene.coordinator, scene.proposal, "the national list has not changed"
    )
    world.arrive(scene.written())
    pending = []
    for _ in range(4):
        world.clock.advance(dt.timedelta(minutes=1))
        pending.append(proposal_record_of(world, scene.species))
        world.people.give(pending[-1].author, Role.EXPERT)
    for record in reversed(pending):
        world.arrive(record)

    listed = world.service.list_threat_category_proposals(scene.coordinator)

    # The list runs from the oldest proposal to the newest, whatever order they arrived in.
    assert [each.proposal for each in listed] == [each.identifier for each in pending]


def test_a_version_shows_the_agreeing_answers_it_changed_of_a_restricted_field(
    organisations: _TwoOrganisations,
) -> None:
    scene = organisations.scene
    sex = scene.field(FieldRole.SEX)
    scene.change(
        1, restricted_field_agreements=(RestrictedFieldAgreement(field=sex, agreeing_answers=2),)
    )
    scene.change(
        2, restricted_field_agreements=(RestrictedFieldAgreement(field=sex, agreeing_answers=3),)
    )

    shown = scene.world.service.get_consensus_rule(scene.coordinator)

    assert shown.replaced == (
        ParameterChange(
            parameter=f"restricted_field_agreements[{sex}].agreeing_answers", before=2, after=3
        ),
    )
