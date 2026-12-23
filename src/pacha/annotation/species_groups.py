"""The species groups of one version of the consensus rule, and the rules that they keep.

A coordinator forms a species group among the parameters of the rule, with its name, its species
and its accepted rank, so a group begins with the version that gives its rank (UC-37 main.1,
D-294, the arbiter's ruling of 22 December 2026 under D-1114). A version gives some groups whole
and leaves the others out. A group that it leaves out passes on from the version replaced, less
the species that the new version places elsewhere (A67).

Example: version 7 holds «Large mammals» with the deer and the tapir. Version 8 gives only
«Deer», a new group with the deer. Version 8 then holds «Deer» with the deer and «Large mammals»
with the tapir.

The classes here read no file and no clock, so a test checks the rules on any groups.
"""

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final, Self

from pacha.annotation.versions import normal_wording
from pacha.shared_kernel.dtos import AcceptedRank
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import OrganisationId, SpeciesGroupId, SpeciesId
from pacha.shared_kernel.records import new_record_id

_LOCATION: Final = "accepted_ranks"
"""The parameter that holds the groups, which a refusal names."""


@dataclass(frozen=True, kw_only=True)
class SpeciesGroup:
    """A group of the organisation's species that the consensus rule treats together.

    Example: small rodents. Each version of the rule gives the group an accepted rank and its
    species. No later version changes the group's name.

    Attributes:
        id: The group's identifier, which every later version keeps.
        name: The name that the coordinator gave it (C44).
        organisation: The organisation whose species it groups (A187).
    """

    id: SpeciesGroupId
    name: str
    organisation: OrganisationId

    @classmethod
    def create(cls, name: str, organisation: OrganisationId, *, made_at: dt.datetime) -> Self:
        """Form a group that no version of the rule holds yet.

        Steps that call it: update_consensus_rule 8.

        Args:
            name: The name that the coordinator gives it, kept with single spaces.
            organisation: The organisation whose species it groups.
            made_at: The trusted time of the signature, which starts the new identifier (D-580).

        Returns:
            The group.
        """
        return cls(
            id=SpeciesGroupId(new_record_id(made_at)),
            name=" ".join(name.split()),
            organisation=organisation,
        )


@dataclass(frozen=True, kw_only=True)
class PlacedGroup:
    """A species group with what one version of the rule gives it.

    Attributes:
        group: The group.
        accepted_rank: The rank at which PACHA stops asking about its species (A207, D-294).
        species: The species that it holds, a genus as well as a species (A67). The group may hold
            none.
    """

    group: SpeciesGroup
    accepted_rank: TaxonRank
    species: frozenset[SpeciesId] = frozenset()


@dataclass(frozen=True)
class SpeciesGroups:
    """The groups that one version of the rule holds, which always keep the rules of a group.

    Every group has a name, and no two groups share one, whatever its capitals and spaces (C44).
    No two groups hold one species (A67). A group that the version replaced held keeps its name.
    The rules count the groups that the version leaves out, because they pass on to it.

    Attributes:
        given: The groups that the version's parameters give, each whole.
        replaced: The groups that the version replaced held; none for a version read alone.

    Raises:
        InvalidInputError: The groups break one of these rules.
    """

    given: tuple[PlacedGroup, ...] = ()
    replaced: tuple[PlacedGroup, ...] = ()

    def __post_init__(self) -> None:
        """Check the rules, so that no version is signed, judged or read with broken groups."""
        held = self.held
        names = [normal_wording(each.group.name) for each in held]
        if "" in names:
            raise InvalidInputError(_LOCATION, "a species group has no name")
        if len(set(names)) < len(names):
            raise InvalidInputError(_LOCATION, "two species groups share a name")
        if len({each.group.id for each in held}) < len(held):
            raise InvalidInputError(_LOCATION, "a species group is given twice")
        if len(self.group_of) < sum(len(each.species) for each in held):
            raise InvalidInputError(_LOCATION, "a species stands in two species groups")
        kept = {each.group.id: each.group.name for each in self.replaced}
        if any(kept.get(each.group.id, each.group.name) != each.group.name for each in self.given):
            raise InvalidInputError(_LOCATION, "a species group keeps the name it was formed with")

    @classmethod
    def of(
        cls,
        items: Iterable[AcceptedRank],
        organisation: OrganisationId,
        replaced: "SpeciesGroups",
        *,
        made_at: dt.datetime,
    ) -> Self:
        """Take the groups that a coordinator gives over the version in force.

        Args:
            items: The groups of her parameters; one without an identifier forms a group.
            organisation: The organisation whose rule she sets.
            replaced: The groups of the version in force.
            made_at: The trusted time, which starts the identifier of each new group (D-580).

        Returns:
            The groups of the version that she sets.

        Raises:
            InvalidInputError: The groups break a rule of this class.
        """
        return cls(
            tuple(
                PlacedGroup(
                    group=SpeciesGroup.create(each.name, organisation, made_at=made_at)
                    if each.species_group is None
                    else SpeciesGroup(
                        id=each.species_group, name=each.name, organisation=organisation
                    ),
                    accepted_rank=each.rank,
                    species=each.species,
                )
                for each in items
            ),
            replaced.held,
        )

    @classmethod
    def at_arrival(cls, given: Iterable[PlacedGroup], in_force: tuple[PlacedGroup, ...]) -> Self:
        """Take the groups of a signed version over those in force when it arrives.

        Two coordinators may each form a group of one name over the same version, on two computers.
        The change that arrives first counts, and the other one is lost (D-698). A version signed
        over the lost change still counts, and it gives its group under another identifier than the
        group in force has. Two groups never share a name (C44), so the two are one group. It keeps
        the identifier and the name in force, and it takes the accepted rank and the species that
        the version gives.

        Example: «Deer» is in force with the tapir. A version arrives that gives another «Deer»
        with the deer. The «Deer» in force then holds the deer and no longer the tapir.

        Args:
            given: The groups that the version's record gives, each whole.
            in_force: The groups in force at its arrival, which it replaces.

        Returns:
            The groups of the version.

        Raises:
            InvalidInputError: The groups break a rule of this class.
        """
        named = {normal_wording(each.group.name): each.group for each in in_force}
        return cls(
            tuple(
                replace(each, group=named.get(normal_wording(each.group.name), each.group))
                for each in given
            ),
            in_force,
        )

    @property
    def held(self) -> tuple[PlacedGroup, ...]:
        """Every group that the version holds: those it gives, then those that pass on to it."""
        given = {each.group.id for each in self.given}
        placed = frozenset[SpeciesId]().union(*(each.species for each in self.given))
        return (
            *self.given,
            *(
                replace(each, species=each.species - placed)
                for each in self.replaced
                if each.group.id not in given
            ),
        )

    @property
    def group_of(self) -> Mapping[SpeciesId, SpeciesGroupId]:
        """The group of each species that the version places (A67)."""
        return MappingProxyType(
            {species: each.group.id for each in self.held for species in each.species}
        )

    @property
    def accepted_ranks(self) -> Mapping[SpeciesGroupId, TaxonRank]:
        """The accepted rank of each group that the version holds (I-54)."""
        return MappingProxyType({each.group.id: each.accepted_rank for each in self.held})

    def as_parameters(self) -> tuple[AcceptedRank, ...]:
        """Give each group in the form in which a coordinator sets it again.

        Returns:
            One item for each group that the version holds, with its identifier.
        """
        return tuple(
            AcceptedRank(
                species_group=each.group.id,
                name=each.group.name,
                rank=each.accepted_rank,
                species=each.species,
            )
            for each in self.held
        )


NO_GROUPS: Final = SpeciesGroups()
"""The groups of a version that holds none, such as version 1, which the founding gives."""
