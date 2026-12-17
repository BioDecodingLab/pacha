"""The rule by which people disagree on one field of a sequence (UC-09 V3.3, D-744).

A coordinator who also holds the expert role shows the answers of a field not yet Final on
purpose, one field at a time, and the field leaves her review work (D-787). When she shows the
fields of a scope where people disagree, this rule picks them. It reads only the answers that
the measure of agreement counts: the current answers of annotation batches that arrived and
count, one position for each person (UC-09 step 2).

The rule lives in this module alone, so the command that shows the disagreements and the later
query that lists them read one result and cannot drift apart.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import AnswerKind, TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, TaxonomicGroupId


@dataclass(frozen=True, slots=True)
class RankedGroup:
    """The family, order or class that a species belongs to, as the comparison of answers reads it.

    The entity ``pacha.annotation.domain.TaxonomicGroup`` (C80) holds the group's name and its
    organisation. This value keeps only the two things that two answers are compared by (A196).

    Attributes:
        identifier: The group's identifier.
        rank: The rank that the group stands for.
    """

    identifier: TaxonomicGroupId
    rank: TaxonRank


@dataclass(frozen=True, slots=True)
class SpeciesTaxa:
    """What the species list says about one species, to compare answers at a coarser rank.

    Attributes:
        scientific_name: The scientific name; its first word is the genus.
        group: The species' taxonomic group, or None while it joins none.
    """

    scientific_name: str
    group: RankedGroup | None = None


@dataclass(frozen=True, slots=True)
class Position:
    """What one answer says, at the asked rank.

    Attributes:
        kind: Whether the answer gave a value, said the media do not show it, or said she cannot
            tell.
        taxa: The taxa that the answer names at the asked rank.
        number: The number of a count field, or None for any other field.
    """

    kind: AnswerKind
    taxa: frozenset[str]
    number: float | None


@dataclass(frozen=True, slots=True)
class PersonAnswer:
    """One person's current answer on one field, as the measure of agreement reads it.

    Attributes:
        author: The person who answered.
        kind: Whether she gave a value, said the media do not show it, or said she cannot tell.
        values: The values of a list or species field that she chose; empty for a number.
        number: The number of a count field, or None for any other field.
    """

    author: PersonId
    kind: AnswerKind
    values: frozenset[FieldValueId]
    number: float | None


def taxon_of(
    value: FieldValueId, taxon_rank: TaxonRank | None, species: Mapping[FieldValueId, SpeciesTaxa]
) -> str:
    """Give the taxon that a value stands for at the asked rank.

    Two species of one genus agree at the genus and differ at the species. The genus of a species
    is the first word of its scientific name, as ``rank_of`` reads a name's rank from its words.
    At the family, the order or the class, two species agree when they share the taxonomic group
    of that rank, which each species row carries. A species whose group has another rank, or none,
    names no taxon of the asked rank and stands for itself.

    Args:
        value: The value an answer chose.
        taxon_rank: The rank at which answers agree; None means the species.
        species: What the list says about each value that is a species or a genus. A value of
            another field, such as a sex, has no entry and stands for itself at any rank.

    Returns:
        The taxon's text: the genus in lower case at the genus, the group's identifier at a
        higher rank, the value's identifier otherwise.
    """
    taxa = species.get(value)
    if taxa is None:
        return str(value)
    if taxon_rank is TaxonRank.GENUS:
        words = taxa.scientific_name.split()
        return words[0].lower() if words else str(value)
    if taxa.group is not None and taxa.group.rank is taxon_rank:
        return str(taxa.group.identifier)
    return str(value)


def position_of(
    answer: PersonAnswer,
    taxon_rank: TaxonRank | None,
    species: Mapping[FieldValueId, SpeciesTaxa],
) -> Position:
    """Give what an answer says, at the asked rank.

    Args:
        answer: The answer.
        taxon_rank: The rank at which answers agree; None means the species.
        species: What the list says about each species or genus value.

    Returns:
        Its kind, the taxa it names and its number. An answer of not visible names no value, and
        counts as a position of its own (UC-09 step 2).
    """
    taxa = frozenset(taxon_of(value, taxon_rank, species) for value in answer.values)
    return Position(answer.kind, taxa, answer.number)


def people_disagree(
    answers: Collection[PersonAnswer],
    taxon_rank: TaxonRank | None,
    species: Mapping[FieldValueId, SpeciesTaxa],
) -> bool:
    """Tell whether two people gave different answers on one field.

    An answer of «unknown» is no answer and takes no part (UC-09 step 2). A field of several
    values disagrees as soon as one value is chosen by one person and not by another, because each
    value votes on its own (D-688). A person who answered twice is read by her answers together,
    so she never disagrees with herself.

    Args:
        answers: The current counted answers of annotation batches on the field.
        taxon_rank: The rank at which two species answers agree; None means the species.
        species: What the list says about each species or genus value.

    Returns:
        True when at least two people answered and their positions are not all the same.
    """
    positions_of: dict[PersonId, set[Position]] = {}
    for answer in answers:
        if answer.kind is not AnswerKind.UNKNOWN:
            positions_of.setdefault(answer.author, set()).add(
                position_of(answer, taxon_rank, species)
            )
    # One person, or none, gives one set of positions at most, so she never disagrees alone.
    return len({frozenset(positions) for positions in positions_of.values()}) > 1
