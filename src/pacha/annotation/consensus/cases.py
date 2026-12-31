"""The cases of the consensus rule that one reading of a field falls under, and what each asks.

The general rule asks a lead and three agreeing people (D-691). A blank, a sensitive species, a
flag and a disputed blank each change what the rule demands or make the field wait for an expert
(D-246, D-277, D-741). A species field reads its cases at each rank of the taxonomy, since an
answer may leave only the finer ranks open (D-293, pacha.annotation.consensus.ranks).
pacha.annotation.consensus.judgement weighs a field under these cases.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from pacha.annotation.consensus.demand import Demand, ExpertsDemand, Mix
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.ranks import leaves_finer_rank_open, speaks_at
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    Rule,
    Standing,
    value_option,
)
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, Role, TaxonRank


@dataclass(frozen=True)
class Waiver:
    """Which experts the rule waives for one reading, from the experts on hand (D-273)."""

    flag: bool
    sensitive: bool

    @classmethod
    def at(cls, on_hand: ExpertsOnHand | None) -> "Waiver":
        """Read which experts the people on hand waive.

        Args:
            on_hand: The experts and specialists on hand, or None when PACHA does not know them.

        Returns:
            The waiver; PACHA waives nothing where it does not know who was on hand.
        """
        if on_hand is None:
            return NO_WAIVER
        return cls(flag=on_hand.waive_flag(), sensitive=on_hand.waive_sensitive())


NO_WAIVER: Final = Waiver(flag=False, sensitive=False)


@dataclass(frozen=True)
class Need:
    """What one reading of a field still needs if every next answer agrees with its leader.

    Attributes:
        answers: The fewest further agreeing answers, whatever their roles.
        annotators: The further agreeing annotators that an annotation batch takes.
        experts: The further agreeing experts or specialists that a review batch takes.
        mixes: The mixes of experts and annotators that each make the field Final, which the
            review screen names without naming the value they would agree on (UC-16 main.2).
    """

    answers: int
    annotators: int
    experts: int
    mixes: tuple[Mix, ...] = ()


NOTHING_NEEDED: Final = Need(answers=0, annotators=0, experts=0)


def names_sensitive_species(kept: Iterable[CountedAnswer], shape: FieldShape) -> bool:
    """Tell whether any current answer names a sensitive species (D-948).

    Args:
        kept: The current answers.
        shape: The observation field, with the values that the rule in force marks sensitive.

    Returns:
        True when one current answer names one sensitive value.
    """
    return any(not given.values.isdisjoint(shape.sensitive_values) for given in kept)


@dataclass(frozen=True)
class Case:
    """Which of the rule's cases one reading of a field's current answers falls under.

    Attributes:
        blank_leads: The blank leads the vote.
        disputed: Someone answered blank, and an animal answer or a detection disputes it.
        flag: A flag, an annotator's unknown or an answer that leaves this rank open waits for
            an expert's answer.
        flagged: One of those three stands among the current answers, whether or not an expert has
            answered since. The field's queue entry waits while it stands and the field is not
            Final (UC-06 V5).
        hold: The field waits for an expert's answer before it may become Final.
        strict: A species field where a current answer names a sensitive species (D-948).
        sensitive_animal: A field that describes an animal of a sensitive species: its
            individual, its count, its sex or its life stage (D-727, D-948).
    """

    blank_leads: bool
    disputed: bool
    flag: bool
    flagged: bool
    hold: bool
    strict: bool
    sensitive_animal: bool

    @classmethod
    def of(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The answers, the field, its vote and the three marks of a reading.
        cls,
        kept: Sequence[CountedAnswer],
        shape: FieldShape,
        leader: str,
        waiver: Waiver,
        *,
        boxed: bool,
        rank: TaxonRank = TaxonRank.SPECIES,
    ) -> "Case":
        """Read the cases of a field's current answers under one waiver.

        Args:
            kept: The current answers.
            shape: The observation field behind the field of the sequence.
            leader: The leading option of the field's vote.
            waiver: The experts that this reading waives.
            boxed: Whether a box of the detector on the field's sequence had arrived.
            rank: The rank whose vote is read; a field without ranks ignores it.

        Returns:
            The cases.
        """
        blank = shape.blank_value
        blank_leads = blank is not None and leader == value_option(blank)
        # An answer that reports an animal disputes a blank even when some of its values are
        # not visible, and so does any box of the detector (D-277, D-978).
        disputed = any(blank in given.values for given in kept) and (
            boxed or any(shape.animal_value in given.values for given in kept)
        )
        # An expert's or a specialist's own answer, with no doubt on it, ends the hold of a
        # flag and of a disputed blank; the rule then decides as usual (D-246). An expert who can
        # name only the genus answers the genus and leaves the species for another expert, so her
        # answer ends the hold only of the ranks it speaks at (UC-16 V3).
        answered = any(
            given.role in EXPERT_ROLES and not given.flagged and speaks_at(given, rank, shape)
            for given in kept
        )
        # An answer coarser than PACHA asks sends the finer ranks to the experts as a flag does,
        # and its own rank stays free to become Final (UC-02 V3).
        flagged = any(
            raises_doubt(given)
            or (leaves_finer_rank_open(given, shape) and not speaks_at(given, rank, shape))
            for given in kept
        )
        flag = not answered and flagged
        return cls(
            blank_leads=blank_leads,
            disputed=disputed,
            flag=flag,
            flagged=flagged,
            hold=(flag and not waiver.flag) or (disputed and blank_leads and not answered),
            strict=shape.kind is FieldKind.SPECIES and names_sensitive_species(kept, shape),
            sensitive_animal=shape.animal_is_sensitive,
        )

    def demand(self, rule: Rule, waiver: Waiver) -> Demand:
        """Give what the rule demands of the field's standings in these cases.

        Args:
            rule: The rule in force.
            waiver: The experts that this reading waives.

        Returns:
            The target, the people and, for a sensitive species, the experts it demands.
        """
        if self.blank_leads:
            # A blank keeps its own minimum of people and its own weights (D-277, D-692). A
            # waived flag asks it the stricter lead, as it asks every field (D-273, UC-02 V4).
            target = rule.sensitive.target if self.flag and waiver.flag else rule.target
            blank = rule.blank
            return Demand(target, blank.minimum_people, blank.annotator, blank.expert)
        ordinary = Demand(rule.target, rule.minimum_people, rule.annotator, rule.expert)
        if self.strict and not waiver.sensitive:
            experts = ExpertsDemand(
                rule.sensitive.experts, rule.sensitive.annotators_beside_one_expert
            )
            return replace(ordinary, target=rule.sensitive.target, experts=experts)
        if self.strict or self.sensitive_animal or (self.flag and waiver.flag):
            # A waived expert leaves the stricter lead alone to make the field Final (D-273). A
            # field that describes a sensitive animal asks it too: its individual, its count, its
            # sex and its life stage (D-727, D-948). D-286's expert on the individual waits.
            return replace(ordinary, target=rule.sensitive.target)
        return ordinary

    def need(self, demand: Demand, rule: Rule, standings: Sequence[Standing]) -> Need:
        """Count what a field that is not Final still needs if every next answer agrees.

        Every standing must meet the demand, so the neediest standing decides each count.

        Args:
            demand: What the rule demands in these cases, under this reading's waiver.
            rule: The rule in force.
            standings: The standings of the field's contests, the leading contest first.

        Returns:
            The fewest further answers, the annotators that an annotation batch takes, and the
            experts that a review batch takes.
        """
        still = max(demand.still_for(standing) for standing in standings)
        # A held field and a leading unknown wait for an expert's answer, since an annotator's
        # unknown is a flag and no annotator ends a hold (D-246, D-564, D-914).
        annotators = 0
        if not self.hold and standings[0].option != AnswerKind.UNKNOWN.value:
            annotators = max(demand.annotators_for(standing) for standing in standings)
        # The first expert or specialist who agrees ends a flag and a hold, and with the flag the
        # stricter lead of a waived flag. Her answer also carries her grant, which ends the
        # waiver of a sensitive species' experts. Her count therefore reads the demand without
        # a waiver, which no flag and no hold change (D-246, D-273, D-947).
        unwaived = self.demand(rule, NO_WAIVER)
        experts = max(unwaived.experts_for(standing) for standing in standings)
        # The field is not Final as it stands, so it needs at least one more answer and at least
        # one more expert. Three agreeing annotators beside a flag meet the rule, yet the field
        # waits for the expert who ends the hold (D-246).
        neediest = max(standings, key=demand.still_for)
        mixes = demand.mixes_for(neediest, annotators=annotators, experts=max(experts, 1))
        return Need(max(still, 1), annotators, max(experts, 1), mixes)


def annotators_answering(kept: Sequence[CountedAnswer]) -> int:
    """Count the annotators whose current answers count on a field, one of each person (UC-06 V5).

    Args:
        kept: The field's current counted answers.

    Returns:
        The number of annotators, without the experts and specialists who answered.
    """
    return len({each.author for each in kept if each.role is Role.ANNOTATOR})


def raises_doubt(given: CountedAnswer) -> bool:
    """Tell whether an answer sends its field to an expert.

    An annotator's unknown is a flag too (D-564).

    Args:
        given: A current answer.

    Returns:
        True for a flagged answer and for an annotator's unknown.
    """
    return given.flagged or (given.kind is AnswerKind.UNKNOWN and given.role is Role.ANNOTATOR)
