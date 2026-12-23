"""The taxa that a value of the species list names, from its own rank up to its class (D-293).

An answer counts at its own rank and at every rank above it, never below. The vote of each rank
therefore asks a value which taxon it names there. Leopardus tigrinus names itself at the species,
Leopardus at the genus, and at each higher rank the family, order or class that the species list
gives it (A196). The genus Leopardus names no species.

Example: a list holds Leopardus tigrinus and the genus Leopardus, both of the family Felidae.
Both name one taxon at the genus and one at the family, so two answers that differ in rank agree
at both ranks.
"""

import functools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Final, NewType

from pacha.annotation.versions import normal_wording
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, SpeciesGroupId

Taxon = NewType("Taxon", str)
"""One taxon as the vote names it: a value's identifier at the species, and the rank with the
taxon's name above it, such as «genus leopardus». The rank keeps a list's genus «unknown» apart
from an expert's answer of unknown. Two computers that add one family at once keep two groups of
its name, so the name tells that both are one family and the group's identifier would not."""

RANKS: Final = (
    TaxonRank.SPECIES,
    TaxonRank.GENUS,
    TaxonRank.FAMILY,
    TaxonRank.ORDER,
    TaxonRank.CLASS,
)
"""The ranks from the finest to the coarsest."""

type AcceptedRanks = Mapping[SpeciesGroupId, TaxonRank]
"""The accepted rank of each species group in one version of the rule (A207, D-294)."""

type Placement = Mapping[FieldValueId, SpeciesGroupId]
"""The species group of each value that one version of the rule places in a group (A67)."""

NO_PLACEMENT: Final[Placement] = MappingProxyType({})
"""A version that places no value in a group."""

NO_ACCEPTED_RANKS: Final[AcceptedRanks] = MappingProxyType({})
"""A version that sets no accepted rank, under which every field needs its species."""


def taxon_named(rank: TaxonRank, name: str) -> Taxon:
    """Name the taxon of a rank above the species.

    Args:
        rank: The genus or a rank above it.
        name: The taxon's name as the species list writes it.

    Returns:
        The taxon, which is the same for two names that differ in letter case or in spaces.
    """
    return Taxon(f"{rank.value} {normal_wording(name)}")


def reaches(rank: TaxonRank, other: TaxonRank) -> bool:
    """Tell whether a value of one rank counts at another rank.

    Args:
        rank: The value's own rank.
        other: The rank asked about.

    Returns:
        True when the value's rank is the other rank or a finer one (D-293).
    """
    return RANKS.index(rank) <= RANKS.index(other)


@dataclass(frozen=True)
class Lineage:
    """One value of the species list with the taxon it names at each rank.

    Attributes:
        rank: The value's own rank, the finest at which it names a taxon.
        taxa: The taxon at its own rank, and at each rank above it that the list gives.
        species_group: The group whose accepted rank it takes (D-294), or None.
    """

    rank: TaxonRank
    taxa: Mapping[TaxonRank, Taxon]
    species_group: SpeciesGroupId | None = None

    @classmethod
    def of(
        cls,
        value: FieldValueId,
        scientific_name: str,
        rank: TaxonRank,
        *,
        groups: Mapping[TaxonRank, Taxon],
        species_group: SpeciesGroupId | None = None,
    ) -> "Lineage":
        """Name the taxa of one value from its row of the species list.

        Args:
            value: The value.
            scientific_name: Its scientific name, whose first word is the genus of a species or
                of a genus.
            rank: Its own rank.
            groups: Its family, order and class, those that the list gives.
            species_group: Its species group, or None.

        Returns:
            The lineage, which always names a taxon at the value's own rank. A value without a
            scientific name stands for itself at the species, whatever its row says.
        """
        words = scientific_name.split()
        if not words:
            return cls(TaxonRank.SPECIES, {TaxonRank.SPECIES: Taxon(str(value))}, species_group)
        # A family of the list is the family that the rows of its species name (A196). No value
        # names a taxon finer than itself, so the genus stays out of a family's taxa below.
        named = {
            **groups,
            rank: taxon_named(rank, scientific_name),
            TaxonRank.GENUS: taxon_named(TaxonRank.GENUS, words[0]),
        }
        if rank is TaxonRank.SPECIES:
            named[rank] = Taxon(str(value))
        return cls(
            rank,
            {each: taxon for each, taxon in named.items() if reaches(rank, each)},
            species_group,
        )

    def nearest(self, rank: TaxonRank) -> Taxon:
        """Name the taxon at one rank, or at the widest finer rank that the list gives.

        Two genera whose families the list leaves out share no family that anyone knows, so each
        stands under its own name at the family. Two species of one such genus stand together
        there, since the genus holds both.

        Args:
            rank: The value's own rank or a coarser one.

        Returns:
            The taxon.
        """
        known = (each for each in self.taxa if reaches(each, rank))
        return self.taxa[max(known, key=RANKS.index)]

    def agrees(self, other: "Lineage") -> bool:
        """Tell whether two values say the same, as far as both go (D-293).

        The two meet at the coarser of their ranks. The genus Leopardus agrees with Leopardus
        tigrinus and with Leopardus wiedii, and the two species disagree.

        Args:
            other: The lineage of the other value.

        Returns:
            True when both name one taxon at the coarser rank.
        """
        met = max(self.rank, other.rank, key=RANKS.index)
        return self.taxa.get(met) == other.taxa.get(met)


@dataclass(frozen=True)
class SpeciesList:
    """The species list of one organisation, as the vote on its species field reads it.

    Attributes:
        lineages: The lineage of each value that has a row in the species list.
    """

    lineages: Mapping[FieldValueId, Lineage] = field(default_factory=dict)

    def placed_in(self, groups: Placement) -> "SpeciesList":
        """Give the list as one version of the rule groups it (A67).

        Args:
            groups: The species group of each value that the version places.

        Returns:
            The list, in which each value stands in the version's group for it, or in none.
        """
        placed = {
            value: replace(self.lineages[value], species_group=group)
            for value, group in groups.items()
            if value in self.lineages
        }
        return SpeciesList({**self.lineages, **placed})

    @functools.cached_property
    def _named(self) -> Mapping[tuple[TaxonRank, Taxon], FieldValueId]:
        # Two values may name one taxon at their own rank, such as a genus written twice, so the
        # lowest identifier gives every computer the same value.
        ordered = sorted(self.lineages.items(), key=lambda each: str(each[0]), reverse=True)
        return {(each.rank, each.taxa[each.rank]): value for value, each in ordered}

    def lineage_of(self, values: Iterable[FieldValueId]) -> Lineage:
        """Give the lineage of the one value that an answer names.

        Args:
            values: The answer's values.

        Returns:
            The value's lineage. A value without a row in the species list, such as one that a
            list of species was not given for, names itself at the species and no taxon above.
            An answer that votes at each rank names one value, since a field of several values
            has no ranks (D-688). A record that names several would name them together, as one
            species of its own.
        """
        named = sorted(values, key=str)
        if len(named) == 1 and named[0] in self.lineages:
            return self.lineages[named[0]]
        itself = Taxon(",".join(str(value) for value in named))
        return Lineage(TaxonRank.SPECIES, {TaxonRank.SPECIES: itself})

    def value_named(self, rank: TaxonRank, taxon: Taxon) -> FieldValueId | None:
        """Find the value of the list that is one taxon.

        Args:
            rank: The taxon's rank.
            taxon: The taxon.

        Returns:
            The value whose own rank and taxon these are, such as the genus Leopardus, or None
            when the list holds only species of that genus.
        """
        return self._named.get((rank, taxon))


def shared_group[Group](groups: Iterable[Group | None]) -> Group | None:
    """Give the one species group that holds every species named (D-702, UC-06 V5).

    Args:
        groups: The group of each species named, None for a species that stands in none.

    Returns:
        The group, or None when nothing is named, a species stands in no group or the species
        stand in two groups.
    """
    found = set(groups)
    return found.pop() if len(found) == 1 else None


def accepted_rank_of(lineages: Iterable[Lineage], accepted: AcceptedRanks) -> TaxonRank:
    """Give the rank at which PACHA stops asking about values that agree (D-294, D-702).

    Args:
        lineages: The lineage of each value that the agreeing answers name.
        accepted: The accepted rank of each species group in the version in force.

    Returns:
        The accepted rank of the one group that holds every value. The species when no single
        group holds them, or when the version gives the group no rank, because PACHA then stops
        asking only once the species is Final.
    """
    group = shared_group(lineage.species_group for lineage in lineages)
    return TaxonRank.SPECIES if group is None else accepted.get(group, TaxonRank.SPECIES)
