"""The rules that the species groups of a version keep (C44, A67, D-294)."""

import datetime as dt
import uuid
from collections.abc import Mapping
from dataclasses import replace
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.annotation.domain import ConsensusRule, RuleSettings
from pacha.annotation.rule_records import read_version
from pacha.annotation.species_groups import SpeciesGroups
from pacha.shared_kernel.dtos import AcceptedRank
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import SpeciesGroupId, SpeciesId
from pacha.shared_kernel.records import new_record_id
from tests.support.clock import START
from tests.support.rule_contract import bare_parameters
from tests.support.rule_versions import COORDINATOR, FIRST, ORGANISATION, groups_in, record_of

DEER: Final = SpeciesId(uuid.UUID(int=21))
TAPIR: Final = SpeciesId(uuid.UUID(int=22))
MOUSE: Final = SpeciesId(uuid.UUID(int=23))
MAMMALS: Final = SpeciesGroupId(uuid.UUID(int=31))
RODENTS: Final = SpeciesGroupId(uuid.UUID(int=32))


def _group(
    name: str,
    *species: SpeciesId,
    group: SpeciesGroupId | None = None,
    rank: TaxonRank = TaxonRank.GENUS,
) -> AcceptedRank:
    return AcceptedRank(species_group=group, name=name, rank=rank, species=frozenset(species))


def _over(replaced: SpeciesGroups, *items: AcceptedRank) -> SpeciesGroups:
    return SpeciesGroups.of(items, ORGANISATION, replaced, made_at=START)


IN_FORCE: Final = _over(
    SpeciesGroups(),
    _group("Large mammals", DEER, TAPIR, group=MAMMALS),
    _group("Small rodents", MOUSE, group=RODENTS),
)


@pytest.mark.parametrize(
    ("items", "problem"),
    [
        ((_group("Bats"), _group("  bats ")), "share a name"),
        ((_group("Night  birds"), _group("Night birds")), "share a name"),
        ((_group("LARGE mammals"),), "share a name"),
        ((_group(""),), "no name"),
        ((_group("   "),), "no name"),
        ((_group("Bats", DEER), _group("Birds", DEER, TAPIR)), "stands in two"),
        ((_group("Big mammals", DEER, group=MAMMALS),), "keeps the name"),
        ((_group("large mammals", DEER, group=MAMMALS),), "keeps the name"),
        ((_group("", group=MAMMALS),), "no name"),
        (
            (
                _group("Large mammals", DEER, group=MAMMALS),
                _group("Other mammals", TAPIR, group=MAMMALS),
            ),
            "given twice",
        ),
    ],
    ids=[
        "names that differ in capitals and outer spaces",
        "names that differ in inner spaces",
        "the name of a group that she leaves out",
        "an empty name",
        "a name of spaces",
        "a species in two groups",
        "another name for a formed group",
        "other capitals for a formed group",
        "no name for a formed group",
        "one group given twice",
    ],
)
def test_groups_that_break_a_rule_are_refused(
    items: tuple[AcceptedRank, ...], problem: str
) -> None:
    with pytest.raises(InvalidInputError, match=problem) as refused:
        _over(IN_FORCE, *items)

    assert refused.value.location == "accepted_ranks"


def test_a_new_group_takes_a_species_from_a_group_that_she_leaves_out() -> None:
    groups = _over(IN_FORCE, _group("Deer", DEER))

    held = {each.group.name: each.species for each in groups.held}
    assert held == {"Deer": {DEER}, "Large mammals": {TAPIR}, "Small rodents": {MOUSE}}
    assert groups.accepted_ranks.keys() >= {MAMMALS, RODENTS}


def test_a_group_of_a_name_in_force_gives_that_group_its_rank_and_its_species_alone() -> None:
    in_force = _over(SpeciesGroups(), _group("Deer", TAPIR, group=MAMMALS))
    another = _over(SpeciesGroups(), _group("DEER", DEER, group=RODENTS, rank=TaxonRank.SPECIES))

    arrived = SpeciesGroups.at_arrival(another.given, in_force.held)

    # The tapir stood in the group in force, and the version that arrives leaves it out.
    assert arrived.as_parameters() == (_group("Deer", DEER, group=MAMMALS, rank=TaxonRank.SPECIES),)


def test_a_group_may_hold_no_species() -> None:
    groups = _over(IN_FORCE, _group("Large mammals", group=MAMMALS), _group("Bats"))

    # The list that she gives for a group is whole, so both of its species leave it.
    assert groups.group_of == {MOUSE: RODENTS}
    assert [each.group.name for each in groups.held] == ["Large mammals", "Bats", "Small rodents"]


def test_a_new_group_takes_an_identifier_that_starts_with_the_time_of_the_signature() -> None:
    signed_at = START + dt.timedelta(hours=3)

    version = ConsensusRule.create(
        ORGANISATION,
        COORDINATOR,
        signed_at,
        replace(FIRST, settings=RuleSettings(groups=IN_FORCE)),
        bare_parameters(
            accepted_ranks=(_group(" Night   birds "), _group("Large mammals", group=MAMMALS))
        ),
    )

    birds, mammals = version.settings.groups.given
    # The first 13 characters of a UUID of version 7 hold its time in milliseconds (D-580).
    assert str(birds.group.id)[:13] == str(new_record_id(signed_at))[:13]
    assert (birds.group.name, birds.group.organisation) == ("Night birds", ORGANISATION)
    assert mammals.group.id == MAMMALS


def _signed(*items: AcceptedRank) -> ConsensusRule:
    return ConsensusRule.create(
        ORGANISATION, COORDINATOR, START, FIRST, bare_parameters(accepted_ranks=items)
    )


def test_the_body_lists_each_group_whole_with_its_species_in_order() -> None:
    version = _signed(_group("Mammals", TAPIR, MOUSE, DEER))

    (given,) = version.settings.groups.given
    assert version.body()["accepted_ranks"] == [
        {
            "species_group": str(given.group.id),
            "name": "Mammals",
            "rank": "genus",
            "species": [str(DEER), str(TAPIR), str(MOUSE)],
        }
    ]
    read = read_version(record_of(version))
    assert read is not None
    assert read[1].settings.groups.held == version.settings.groups.held


@pytest.mark.parametrize(
    "change",
    [
        {"name": "birds"},
        {"name": " "},
        {"species": [str(DEER), str(MOUSE)]},
        {"species_group": None},
        {"species": None},
        {"rank": "tribe"},
    ],
    ids=[
        "two groups of one name",
        "a group without a name",
        "a species in two groups",
        "a group without its identifier",
        "a group without a species list",
        "an unknown rank",
    ],
)
def test_a_body_whose_groups_break_a_rule_gives_no_version(change: Mapping[str, JsonValue]) -> None:
    record = record_of(_signed(_group("Birds", DEER), _group("Bats", MOUSE)))
    birds, bats = groups_in(record)

    broken = {**record.body, "accepted_ranks": [birds, {**bats, **change}]}

    assert read_version(record) is not None
    assert read_version(record.model_copy(update={"body": broken})) is None


_SPECIES: Final = [SpeciesId(uuid.UUID(int=100 + each)) for each in range(6)]
_GROUPS: Final = [SpeciesGroupId(uuid.UUID(int=200 + each)) for each in range(4)]


@st.composite
def _placements(draw: st.DrawFn) -> tuple[AcceptedRank, ...]:
    # Some of the four groups, each species in one of them at most.
    named = draw(st.lists(st.sampled_from(_GROUPS), unique=True))
    place = {each: draw(st.sampled_from([None, *named])) for each in _SPECIES}
    return tuple(
        AcceptedRank(
            species_group=group,
            name=f"group {group}",
            rank=draw(st.sampled_from(TaxonRank)),
            species=frozenset(each for each, chosen in place.items() if chosen == group),
        )
        for group in named
    )


@given(versions=st.lists(_placements(), min_size=1, max_size=4))
def test_the_groups_of_a_version_follow_the_versions_one_by_one(
    versions: list[tuple[AcceptedRank, ...]],
) -> None:
    # The model keeps one group for each species and one rank for each group. Each version empties
    # the groups that it gives and then places its species.
    place: dict[SpeciesId, SpeciesGroupId | None] = {}
    ranks: dict[SpeciesGroupId | None, TaxonRank] = {}
    groups = SpeciesGroups()
    for items in versions:
        groups = _over(groups, *items)
        given_now = {each.species_group for each in items}
        place = {species: group for species, group in place.items() if group not in given_now}
        place |= {species: each.species_group for each in items for species in each.species}
        ranks |= {each.species_group: each.rank for each in items}

    assert groups.group_of == place
    assert groups.accepted_ranks == ranks
