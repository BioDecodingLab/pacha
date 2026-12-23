"""The vote on a species field at each rank of the taxonomy, which makes each rank Final alone.

Every answer votes at its own rank and at every rank above it (D-293), so one species field holds
five votes, one for each rank from the species to the class. The consensus rule judges each vote
by its own demand, and the settled rank is the finest rank that is Final (D-702). The field becomes
Final once the accepted rank of its species group, or a finer rank, is Final (D-294).

Example: two annotators answer Leopardus tigrinus and a third answers Leopardus wiedii, each at
1.39 points. At the species, tigrinus leads by 1.39 points. At the genus, the three agree on
Leopardus with 4.16 points, which passes the 2.94 that the rule asks, so the genus is Final and
the species is not.

An answer says nothing about a rank finer than its own, with one exception. An answer that names
another taxon than the leader's is against the leader at the finer ranks too: whoever answers the
genus Puma did not see Leopardus tigrinus. Her answer is then an option of its own there, as
another species is, and it never becomes the leader.
"""

import itertools
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    Points,
    Rule,
    Standing,
    casts_vote,
    tally_choices,
    value_option,
)
from pacha.annotation.consensus.taxa import (
    RANKS,
    AcceptedRanks,
    Lineage,
    SpeciesList,
    Taxon,
    accepted_rank_of,
    reaches,
)
from pacha.shared_kernel.enumerations import AnswerKind, TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId


@dataclass(frozen=True)
class FinalRank:
    """One rank at which a species field is Final.

    Attributes:
        rank: The rank.
        taxon: The taxon that the answers agreed on.
        value: The value of the list that is that taxon, or None when the list holds only finer
            values of it, such as two species of one genus.
    """

    rank: TaxonRank
    taxon: Taxon
    value: FieldValueId | None


@dataclass(frozen=True)
class RankVote:
    """The vote on a species field at one rank.

    Whether the answers disagree, and whether a complete one leaves the species open, are facts of
    the whole vote. `answers_disagree` and `complete_answer_leaves_species_open` tell them.

    Attributes:
        rank: The rank.
        standing: How the vote stands. Its values hold the list's value of the leading taxon.
        agreeing: The lineage of each value that the answers for the leader name; empty when not
            visible or unknown leads, and when nobody voted at the rank.
        placed: Whether the leader may make the rank Final. Species whose family the list leaves
            out name no family, so their answers support none (UC-43 V2).
        suffices: Whether PACHA stops asking once this rank is Final (D-294, D-702).
    """

    rank: TaxonRank
    standing: Standing
    agreeing: tuple[Lineage, ...]
    placed: bool
    suffices: bool

    def taxon_at(self, rank: TaxonRank) -> Taxon | None:
        """Give the taxon that the agreeing answers share at this rank or at a coarser one.

        Args:
            rank: The rank asked about.

        Returns:
            The taxon, or None when the list gives the agreeing values no taxon at the rank, or
            gives them several.
        """
        shared = {each.taxa[rank] for each in self.agreeing if rank in each.taxa}
        return next(iter(shared)) if len(shared) == 1 else None

    def holds(self, finer: "RankVote") -> bool:
        """Tell whether the leader here holds the leader of the same rank or a finer one.

        Args:
            finer: The vote of this rank or of a finer one.

        Returns:
            True when one value agrees with both leaders, as Leopardus tigrinus does where
            Leopardus leads the genus and Felidae the family.
        """
        return any(lineage in self.agreeing for lineage in finer.agreeing)


def rank_votes(
    votes: Sequence[CountedAnswer], species: SpeciesList, accepted: AcceptedRanks, rule: Rule
) -> tuple[RankVote, ...]:
    """Hold the vote of every rank over the voting answers of one species field.

    Args:
        votes: The current answers that vote.
        species: The species list.
        accepted: The accepted rank of each species group in the version in force.
        rule: The rule in force.

    Returns:
        One vote for each rank, the species first and the class last. A rank at which nobody has
        answered yet has no leader, and its lead tells how far the first answer there starts
        behind.
    """
    held = [_vote_at(rank, votes, species, accepted, rule) for rank in RANKS]
    answered = next((vote.standing for vote in held if vote.standing.options), None)
    if answered is None:
        return tuple(held)
    # The next answers name a species of one genus only, so the answers for another genus will
    # stand against them. With the genera Leopardus and Puma answered once each, a species starts
    # one answer behind, whichever of the two genera it belongs to.
    behind = Points(answered.lead - answered.options[0].points)
    return tuple(
        vote
        if vote.standing.options
        else replace(vote, standing=replace(vote.standing, lead=behind))
        for vote in held
    )


def annotators_agreeing(
    votes: Iterable[CountedAnswer], species: SpeciesList, accepted: AcceptedRanks
) -> int:
    """Count the annotators who agree on a taxon that needs no finer rank.

    The field of a sensitive species goes to the experts once enough annotators agree (D-944).
    They still agree when other answers lead the vote. Two annotators may agree on the genus
    Leopardus, which is enough for a small cat, while three others name three species of Puma.

    Args:
        votes: The current answers that vote.
        species: The species list.
        accepted: The accepted rank of each species group in the version in force.

    Returns:
        The most annotators who agree on one taxon whose own group needs no finer rank.
    """
    named = [
        species.lineage_of(vote.values)
        for vote in votes
        if vote.kind is AnswerKind.VALUE and vote.role not in EXPERT_ROLES
    ]
    together: defaultdict[tuple[TaxonRank, Taxon], list[Lineage]] = defaultdict(list)
    for lineage in named:
        for rank, taxon in lineage.taxa.items():
            together[rank, taxon].append(lineage)
    return max(
        (
            len(agreeing)
            for (rank, _), agreeing in together.items()
            if reaches(rank, accepted_rank_of(agreeing, accepted))
        ),
        default=0,
    )


def final_ranks(votes: Sequence[RankVote], species: SpeciesList) -> tuple[FinalRank, ...]:
    """Name every rank that is Final, given the ranks whose own vote meets the rule.

    Ranks nest, so agreement at one rank is agreement at every rank above it (D-293). A species
    may lead by enough while its genus does not, when two species of another genus split the
    answers against it. The genus of the agreed species is then Final with it. A species whose
    family the list leaves out may lead while several cats together make Felidae lead. The list
    does not place that species in Felidae, so Felidae is not Final with it.

    Args:
        votes: The votes that meet the rule, the finest rank first.
        species: The species list.

    Returns:
        The ranks that are Final with their taxa, the finest first. The list's families, orders
        and classes give the ranks above the genus, and a rank without a taxon stays out.
    """
    nested = [vote for vote in votes if vote.holds(votes[0])]
    reached: list[FinalRank] = []
    for rank in RANKS:
        taxa = (vote.taxon_at(rank) for vote in nested if reaches(vote.rank, rank))
        taxon = next((each for each in taxa if each is not None), None)
        if taxon is not None:
            reached.append(FinalRank(rank, taxon, species.value_named(rank, taxon)))
    return tuple(reached)


def agrees_with(lineage: Lineage, final: Sequence[FinalRank]) -> bool:
    """Tell whether a value says the same as a Final species field, as far as both go (D-293).

    The two meet at the coarser of their ranks. Leopardus tigrinus agrees with a field Final at the
    genus Leopardus, and the genus Leopardus agrees with a field Final as Leopardus tigrinus.

    Args:
        lineage: The value's lineage.
        final: The ranks at which the field is Final, the settled rank first; at least one.

    Returns:
        True when both name one taxon at the coarser rank.
    """
    return lineage.agrees(settled_lineage(final))


def settled_lineage(final: Sequence[FinalRank]) -> Lineage:
    """Give the lineage of the taxon that a species field is Final at.

    The list may hold no value of that taxon, so the lineage comes from the Final ranks.

    Args:
        final: The ranks at which the field is Final, the settled rank first; at least one.

    Returns:
        The taxon of the settled rank, with the Final taxa above it.
    """
    return Lineage(final[0].rank, {each.rank: each.taxon for each in final})


def speaks_at(given: CountedAnswer, rank: TaxonRank, shape: FieldShape) -> bool:
    """Tell whether an answer says something about one rank of its field.

    Args:
        given: The answer.
        rank: The rank.
        shape: The observation field behind the field of the sequence.

    Returns:
        False only for an answer on a species field whose value is coarser than the rank. Not
        visible and unknown are answers to every rank.
    """
    if shape.species is None or given.kind is not AnswerKind.VALUE:
        return True
    return reaches(shape.species.lineage_of(given.values).rank, rank)


def leaves_finer_rank_open(given: CountedAnswer, shape: FieldShape) -> bool:
    """Tell whether an answer names a coarser rank than PACHA asks of the animal it names.

    PACHA then sends the finer ranks to the experts by itself, as a flag sends a whole field
    (UC-02 V3, UC-16 V3). An answer at the accepted rank of its species group is complete.

    Args:
        given: The answer.
        shape: The observation field behind the field of the sequence, with the accepted ranks of
            the version in force.

    Returns:
        True when the answer votes for a value coarser than the accepted rank of its group.
    """
    if shape.species is None or given.kind is not AnswerKind.VALUE or not casts_vote(given):
        return False
    lineage = shape.species.lineage_of(given.values)
    return not reaches(lineage.rank, accepted_rank_of([lineage], shape.accepted_ranks))


def rank_asked(votes: Sequence[RankVote], final: Iterable[RankVote]) -> TaxonRank:
    """Give the rank that PACHA asks of a species field (D-294, D-702).

    Agreement at the coarsest rank that is enough finishes the field first. A Final rank that is
    not enough leaves the finer ranks open (UC-37 main.1), so PACHA asks one of those.

    Example: the family is enough for a small cat, and the list gives Leopardus wiedii no family
    and no group. Two annotators answer Leopardus tigrinus and a third answers wiedii. No group
    holds the two species of their Final genus, so PACHA asks the species. The family would be
    enough for tigrinus alone.

    Args:
        votes: The vote of each rank, the species first and the class last.
        final: Those of them that are Final.

    Returns:
        The coarsest rank that is enough for the answers that agree there, that the list names
        for them, and that is finer than every Final rank that is not enough.
    """
    not_enough = [vote.rank for vote in final if not vote.suffices]
    # The species is always enough, so one rank is left in any vote.
    return next(
        vote.rank
        for vote in reversed(votes)
        if vote.suffices
        and vote.placed
        and not any(reaches(rank, vote.rank) for rank in not_enough)
    )


def answers_disagree(
    votes: Iterable[CountedAnswer], species: SpeciesList, accepted: AcceptedRanks
) -> bool:
    """Tell whether the answers on a species field disagree on the animal (UC-37 main.1).

    They agree when one rank meets both of the following conditions, and disagree otherwise:

    1. The rank is enough for every answer at that rank or a finer one. One species group holds
       those answers and accepts the rank or a coarser one. The species is always enough (D-702).
    2. No two of all the answers differ there. A coarser answer meets the others at its own rank.

    Any rank may be that one, because ranks nest (D-293). Where a group accepts the family, two of
    its species that share a genus agree through it, also where the list gives one of them no
    family. Not visible and unknown name no taxon, so they disagree with no animal.

    Example: the genus is enough for a small cat. Leopardus tigrinus and Leopardus wiedii agree
    on it, also while not visible leads the vote. A Puma concolor beside them disagrees with both.

    Args:
        votes: The current answers that vote.
        species: The species list.
        accepted: The accepted rank of each species group in the version in force.

    Returns:
        True when two answers differ at every rank that is enough.
    """
    named = [species.lineage_of(vote.values) for vote in votes if vote.kind is AnswerKind.VALUE]
    return not any(_agree_at(rank, named, accepted) for rank in RANKS)


def complete_answer_leaves_species_open(
    votes: Iterable[CountedAnswer], species: SpeciesList, accepted: AcceptedRanks
) -> bool:
    """Tell whether PACHA asks a finer rank than a complete answer names (D-702, UC-37 main.1).

    An answer is complete when its own species group accepts its rank (UC-02 V3). PACHA still
    asks a finer rank where another answer names the same taxon and no single group holds the
    two. Which taxon leads the vote plays no part.

    Example: the genus Leopardus is enough in a group of its own, and Leopardus tigrinus stands
    in another group. PACHA asks the species of the two, and the genus names none.

    Args:
        votes: The current answers that vote.
        species: The species list.
        accepted: The accepted rank of each species group in the version in force.

    Returns:
        True when a complete answer names a coarser rank than PACHA asks of it and of another
        answer that names the same taxon at its rank.
    """
    named = [species.lineage_of(vote.values) for vote in votes if vote.kind is AnswerKind.VALUE]
    return any(
        reaches(coarser.rank, accepted_rank_of([coarser], accepted))
        and _holds([other], coarser)
        and not reaches(coarser.rank, accepted_rank_of([coarser, other], accepted))
        for coarser, other in itertools.permutations(named, 2)
    )


def _vote_at(
    rank: TaxonRank,
    votes: Sequence[CountedAnswer],
    species: SpeciesList,
    accepted: AcceptedRanks,
    rule: Rule,
) -> RankVote:
    named = {
        vote.answer: species.lineage_of(vote.values)
        for vote in votes
        if vote.kind is AnswerKind.VALUE
    }
    choices: list[tuple[CountedAnswer, str]] = []
    coarser: list[tuple[CountedAnswer, Lineage]] = []
    for vote in votes:
        lineage = named.get(vote.answer)
        if lineage is None:
            choices.append((vote, vote.kind.value))
        elif reaches(lineage.rank, rank):
            # A species whose family the list leaves out may or may not belong to the family that
            # leads, so at that rank it stays an option of its own, under its genus.
            choices.append((vote, lineage.nearest(rank)))
        else:
            coarser.append((vote, lineage))
    # A rank at which nobody answered has no leader, so no coarser answer can be against one.
    leader = tally_choices(choices, rule).option
    agreeing = tuple(
        named[vote.answer] for vote, option in choices if option == leader and vote.answer in named
    )
    if choices:
        choices += [
            (vote, lineage.taxa[lineage.rank])
            for vote, lineage in coarser
            if not _holds(agreeing, lineage)
        ]
    standing = tally_choices(choices, rule, leader)
    value = species.value_named(rank, Taxon(leader))
    names = _screen_names(choices, rank, species)
    return RankVote(
        rank,
        replace(
            standing,
            values=frozenset() if value is None else frozenset({value}),
            options=tuple(replace(each, option=names[each.option]) for each in standing.options),
        ),
        agreeing,
        placed=all(rank in lineage.taxa for lineage in agreeing),
        suffices=reaches(rank, accepted_rank_of(agreeing, accepted)),
    )


def _holds(agreeing: Iterable[Lineage], coarser: Lineage) -> bool:
    # The coarser answer agrees with the leader as far as it goes when it names the taxon to
    # which the leader belongs, as Leopardus does with Leopardus tigrinus.
    taxon = coarser.taxa[coarser.rank]
    return any(lineage.taxa.get(coarser.rank) == taxon for lineage in agreeing)


def _agree_at(rank: TaxonRank, named: Sequence[Lineage], accepted: AcceptedRanks) -> bool:
    # A coarser answer says nothing about the rank, so its group plays no part in what is enough.
    reaching = [lineage for lineage in named if reaches(lineage.rank, rank)]
    enough = reaches(rank, accepted_rank_of(reaching, accepted))
    return enough and not any(_differ_at(rank, *pair) for pair in itertools.combinations(named, 2))


def _differ_at(rank: TaxonRank, one: Lineage, other: Lineage) -> bool:
    # A value says nothing below its own rank, so the two meet at the coarsest of the three ranks.
    # As in the vote, a species whose family the list leaves out stands at the family under its
    # genus, apart from the values that name their family.
    met = max(rank, one.rank, other.rank, key=RANKS.index)
    return one.nearest(met) != other.nearest(met)


def _screen_names(
    choices: Iterable[tuple[CountedAnswer, str]], rank: TaxonRank, species: SpeciesList
) -> dict[str, str]:
    # The window words an option from the identifiers of the list's values. A taxon is therefore
    # named by its own value where the list has one, else by every value that the answers for it
    # gave, joined as AnswerView joins the values of one answer.
    given: dict[str, set[FieldValueId]] = {}
    for vote, option in choices:
        given.setdefault(option, set()).update(vote.values)
    names: dict[str, str] = {}
    for option, values in given.items():
        own = species.value_named(rank, Taxon(option))
        if own is not None:
            names[option] = value_option(own)
        else:
            names[option] = ",".join(sorted(str(value) for value in values)) or option
    return names
