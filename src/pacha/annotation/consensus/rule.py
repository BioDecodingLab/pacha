"""The consensus rule of one field of a sequence: a weighted vote that makes the field Final.

Each current, counted answer adds the log-odds of its author's reliability to the option it
names, ln(r / (1 - r)) points, so an annotator at 0.80 adds 1.39 points and an expert at 0.97
adds 3.48. A field becomes Final when its leading option leads the next one by the log-odds of
the target, 2.94 points at 0.95, and at least three people agree, an expert counting as two
(D-691). The Rust loop of the vote adds the points as whole millionths, so every computer reaches
the same total in any order (D-1044, D-1046).

The rule reads only the answers and the rule's parameters, and it stores nothing: the subscriber
runs it again whenever an answer, a flag or a rule version arrives (D-235, D-694). This module
holds the vote: the options of each kind of field, their points and their people. Not visible is
an option of its own, and so is an expert's unknown (D-564, D-748). A blank answer weighs half an
animal answer, and the detector's «nothing found» adds its fixed vote to the blank (D-277,
D-1008). pacha.annotation.consensus.judgement turns the standings into the field's state.
"""

import datetime as dt
import itertools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from types import MappingProxyType
from typing import Final, NewType, Protocol

import pacha_loops

from pacha.annotation.consensus.counts import count_reach
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.taxa import NO_ACCEPTED_RANKS, AcceptedRanks, SpeciesList
from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId, PersonId, SpeciesGroupId
from pacha.shared_kernel.values import ArrivalKey

Points = NewType("Points", int)
"""Points of the vote in whole millionths of a point, so 1.39 points is 1_386_294 (D-1044)."""

MILLIONTHS: Final = 1_000_000
"""The millionths in one point of the vote."""

PEOPLE_OF_ROLE: Final[Mapping[Role | None, int]] = MappingProxyType(
    {Role.ANNOTATOR: 1, Role.EXPERT: 2, Role.SPECIALIST: 2}
)
"""How many people an answer counts for among those who agree (D-691, D-786). A role missing here,
such as the coordinator's, gives no vote."""

EXPERT_ROLES: Final = frozenset({Role.EXPERT, Role.SPECIALIST})
"""The roles whose answer lifts the hold of a flag, the specialist's too (D-246, D-270)."""

PEOPLE_OF_AN_EXPERT: Final = PEOPLE_OF_ROLE[Role.EXPERT]
"""How many people an expert's or a specialist's answer counts for among those who agree."""

# Forty digits keep the logarithm exact far beyond the sixth decimal, so the rounding to millionths
# never depends on the computer's floating point (TC-12).
_EXACT: Final = Context(prec=40)


def points_of(probability: float, weight: float = 1.0) -> Points:
    """Turn a reliability or a target into points of the vote, rounded to whole millionths.

    The logarithm runs in decimal arithmetic from the number's shortest text, and the result
    rounds half to even. Every computer therefore turns 0.80 into 1_386_294 millionths whatever
    its processor (D-1044, TC-12).

    Args:
        probability: A reliability or a target confidence, strictly between 0 and 1.
        weight: The weight of the answer, 1 for an animal answer (D-692).

    Returns:
        The weight times ln(p / (1 - p)), in millionths.

    Raises:
        ValueError: When the probability is not strictly between 0 and 1, where the log-odds
            has no finite value.
    """
    if not 0.0 < probability < 1.0:
        message = f"a probability of {probability} has no log-odds"
        raise ValueError(message)
    with localcontext(_EXACT):
        share = Decimal(str(probability))
        exact = (share / (1 - share)).ln() * Decimal(str(weight)) * MILLIONTHS
        return Points(int(exact.to_integral_value(rounding=ROUND_HALF_EVEN)))


def fixed_points(points: float) -> Points:
    """Turn a parameter that a coordinator gives in points into whole millionths.

    The detector's vote on a blank is such a parameter: its 1.39 points become 1_390_000 on every
    computer, since the decimal text of the number decides and no floating point does (TC-12).

    Args:
        points: The points, as the rule's version holds them.

    Returns:
        The points in millionths, rounded half to even.
    """
    exact = Decimal(str(points)) * MILLIONTHS
    return Points(int(exact.to_integral_value(rounding=ROUND_HALF_EVEN)))


@dataclass(frozen=True)
class BlankRule:
    """The parameters of a blank's own vote (D-277, D-692, D-1008).

    Attributes:
        annotator: What an annotator's blank answer adds: the blank's weight times her log-odds.
        expert: What an expert's or a specialist's blank answer adds.
        minimum_people: The people who must answer blank, an expert counting as two.
        detector: The detector's fixed vote for the blank when it found nothing.
    """

    annotator: Points
    expert: Points
    minimum_people: int
    detector: Points

    def points_for(self, role: Role | None) -> Points:
        """Give what one blank answer of a voting role adds.

        Args:
            role: The role that the answer kept from its arrival (D-914).

        Returns:
            An expert's blank points for an expert or a specialist, else an annotator's.
        """
        return self.expert if role in EXPERT_ROLES else self.annotator


@dataclass(frozen=True)
class SensitiveRule:
    """The strict rule of a species field where an answer names a sensitive species (D-741).

    Attributes:
        target: The lead it needs, from the sensitive target: 4.18 points at 0.985 (D-727).
        experts: The agreeing experts that make it Final; a specialist counts as one (D-786).
        annotators_beside_one_expert: The agreeing annotators that make it Final beside one
            agreeing expert.
    """

    target: Points
    experts: int
    annotators_beside_one_expert: int


@dataclass(frozen=True)
class FigurePoints:
    """One person's figure for one field, in points of the vote.

    Attributes:
        animal: What her animal answer adds, at the animal weight of the rule version.
        blank: What her blank adds, at the blank weight of the rule version.
    """

    animal: Points
    blank: Points


@dataclass(frozen=True)
class LearnedPoints:
    """What each person's answers add to one observation field under the calibration in force.

    A species answer counts at its author's figure for the group of the species she named, and
    any other answer at her figure for that field (D-715). The two tables stay apart (D-723), so
    a species answer without her figure for its group never takes her figure for a field. A
    person without a figure counts at her role's starting value in the rule version in force,
    since no checked answer of hers moved it (D-695, UC-47 step 2).

    Attributes:
        fields: Her figure for this field.
        groups: Her figure for each species group, as the points of a species answer.
        group_of: The species group of each species value of this field.
    """

    fields: Mapping[PersonId, FigurePoints]
    groups: Mapping[tuple[PersonId, SpeciesGroupId], Points]
    group_of: Mapping[FieldValueId, SpeciesGroupId]

    def points_of(self, vote: "CountedAnswer", *, blank: bool) -> Points | None:
        """Give what one answer adds under the calibration.

        Args:
            vote: The answer, which names its author and its values.
            blank: Whether the answer votes for a blank, at the blank's weight.

        Returns:
            Her figure's points; None when the calibration keeps no figure of hers for the
            answer, and her role's starting value then decides.
        """
        if not blank and len(vote.values) == 1:
            group = self.group_of.get(next(iter(vote.values)))
            if group is not None:
                return self.groups.get((vote.author, group))
        figure = self.fields.get(vote.author)
        if figure is None:
            return None
        return figure.blank if blank else figure.animal


@dataclass(frozen=True)
class Rule:  # pylint: disable=too-many-instance-attributes  # The rule's parts and its calibration.
    """The parameters of the rule in force that the vote reads, in points of the vote.

    Attributes:
        target: The lead that makes a field Final, from the ordinary target (D-691).
        annotator: What an annotator's animal answer adds, at her starting reliability.
        expert: What an expert's or a specialist's animal answer adds, at her starting reliability.
        minimum_people: The people who must agree, an expert counting as two.
        count_tolerance_share: The share of the median within which a count raised by hand agrees.
        answers_before_experts: The annotators' answers after which a field that is not Final
            goes to the experts (UC-06 V5).
        blank: The parameters of a blank's own vote.
        sensitive: The parameters of a sensitive species' species field.
        learned: The figures of the calibration in force on this field; None until a calibration
            counts, and every answer then counts at its role's starting value.
    """

    target: Points
    annotator: Points
    expert: Points
    minimum_people: int
    count_tolerance_share: float
    blank: BlankRule
    sensitive: SensitiveRule
    answers_before_experts: int
    learned: LearnedPoints | None = None

    def __post_init__(self) -> None:
        """Refuse an answer that adds no point and a minimum under 1, which stop the vote.

        A starting reliability at or under one half adds no point to the vote, and the count of
        the answers still needed divides by an annotator's points, blank or animal. A minimum
        under 1 asks nobody to agree. UC-37 E1 keeps each starting reliability at 0.51 or more,
        the blank's weight at 0.1 or more and the minimum from 1 to 10, so no signed version
        reaches these cases. A value between those ranges and these limits, such as 0.505 or 11
        people, passes, since the vote works with it.

        Raises:
            ValueError: When an annotator's or an expert's answer, animal or blank, adds no
                point, or when the minimum of agreeing people is under 1.
        """
        if min(self.annotator, self.expert, self.blank.annotator, self.blank.expert) <= 0:
            message = "a starting reliability at or under one half adds no point to the vote"
            raise ValueError(message)
        if self.minimum_people < 1:
            message = f"a minimum of {self.minimum_people} agreeing people is out of range"
            raise ValueError(message)

    @classmethod
    def of(cls, values: RuleValues) -> "Rule":
        """Read the general vote's parameters from one version of the rule.

        Until a calibration learns each person's reliability, every answer counts at its role's
        starting reliability (D-695, D-940).

        Args:
            values: The version's parameters.

        Returns:
            The parameters in points.
        """
        animal = values.animal_answer_weight
        blank = values.blank_answer_weight
        return cls(
            target=points_of(values.ordinary_target),
            annotator=points_of(values.annotator_starting_reliability, animal),
            expert=points_of(values.expert_starting_reliability, animal),
            minimum_people=values.minimum_agreeing_people,
            count_tolerance_share=values.count_tolerance_share,
            answers_before_experts=values.answers_before_experts,
            blank=BlankRule(
                annotator=points_of(values.annotator_starting_reliability, blank),
                expert=points_of(values.expert_starting_reliability, blank),
                minimum_people=values.blank_minimum_annotators,
                detector=fixed_points(values.detector_blank_weight),
            ),
            sensitive=SensitiveRule(
                target=points_of(values.sensitive_target),
                experts=values.sensitive_species_experts,
                annotators_beside_one_expert=values.annotators_beside_one_expert,
            ),
        )

    def points_for(self, role: Role | None) -> Points:
        """Give what one animal answer of a voting role adds.

        Args:
            role: The role that the answer kept from its arrival (D-914).

        Returns:
            The answer's points: an expert's for an expert or a specialist, else an annotator's.
        """
        return self.expert if role in EXPERT_ROLES else self.annotator

    def points_of(self, vote: "CountedAnswer", *, blank: bool = False) -> Points:
        """Give what one answer adds: her calibrated figure, or her role's starting value.

        An accepted calibration judges every field again with its numbers (D-731), so the vote
        reads each person's figure while the counts of the answers still needed read the
        starting values (UC-07 step 4).

        Args:
            vote: The answer.
            blank: Whether the answer votes for a blank, at the blank's weight.

        Returns:
            The answer's points.
        """
        learned = None if self.learned is None else self.learned.points_of(vote, blank=blank)
        if learned is not None:
            return learned
        return self.blank.points_for(vote.role) if blank else self.points_for(vote.role)


@dataclass(frozen=True)
class CountedAnswer:  # pylint: disable=too-many-instance-attributes  # The parts the rule reads.
    """One counted answer to a field, as the rule reads it.

    Attributes:
        answer: The answer's identifier.
        author: Who answered.
        arrival: Where the answer's record arrived, the order that every computer shares (D-1091).
        role: The role its author held when it arrived, or None when no role was set (D-914).
        kind: A value, not visible, or unknown.
        values: The values chosen in a list field; empty for a number field.
        number: The number of a number field, or None.
        flagged: Whether a doubt flags the answer.
        made_at: The trusted time at which she answered (D-371), which orders her answers.
        raised_by_hand: Whether she raised the count by hand for a group too large to box
            (UC-02 E5), which lets it agree within a tolerance (D-693).
        on_hand: The experts and specialists that the organisation had at its arrival, who decide
            the waiver (D-947); None when PACHA does not know them, and then nothing is waived.
        withdraws: Whether it ends its author's older answers to the field and is no answer itself,
            as her blank on the field of an animal (D-241).
    """

    answer: ObservationId
    author: PersonId
    arrival: ArrivalKey
    role: Role | None
    kind: AnswerKind
    values: frozenset[FieldValueId]
    number: float | None
    flagged: bool
    made_at: dt.datetime
    raised_by_hand: bool = False
    on_hand: ExpertsOnHand | None = None
    withdraws: bool = False


@dataclass(frozen=True)
class NotCountedAnswer:
    """An answer that arrived and does not count, as the supersession reads it (D-370).

    Attributes:
        answer: The answer's identifier.
        author: Who answered.
        arrival: Where the answer's record arrived, the order that every computer shares (D-1091).
        made_at: The trusted time at which she answered (D-371), which orders her answers.
    """

    answer: ObservationId
    author: PersonId
    arrival: ArrivalKey
    made_at: dt.datetime


@dataclass(frozen=True)
class ListedValue:
    """One value of a field's list and the moment it joined the list.

    Attributes:
        value: The value's identifier.
        added_at: When the value joined the list; an answer made earlier gives it no vote (D-688).
    """

    value: FieldValueId
    added_at: dt.datetime


@dataclass(frozen=True)
class FieldShape:  # pylint: disable=too-many-instance-attributes  # One per fact of the field.
    """What the rule needs to know of the observation field behind a field of a sequence.

    Attributes:
        kind: Whether the field takes a list value, a number or a species.
        several_values: Whether one answer may name several values, as the behaviour does.
        values: Every value of the field's list, retired ones included.
        sensitive_values: The species that the rule in force marks as sensitive. A species
            field's values share their identifiers, and an individual field compares them with
            the species of its animal (D-696, D-727).
        blank_value: The value of the list whose Camtrap DP term is blank, such as «Vacía» of
            «Tipo de observación», or None when the list has none.
        animal_value: The value of the same list whose Camtrap DP term is animal, which reports
            an animal and so disputes a blank (D-978), or None when the list has none.
        animal_species: The species that the animal's species field is Final on, which only an
            individual field reads (D-727).
        species: The species list, by which a species field of one value per answer votes at
            every rank (D-293), or None for a field that votes on its values alone.
        accepted_ranks: The accepted rank of each species group in the rule in force (D-294).
        names_sensitive_animal: Whether an answer on the species of the field's animal names a
            sensitive species, which the count, the sex and the life stage read (D-727, D-948).
    """

    kind: FieldKind
    several_values: bool
    values: tuple[ListedValue, ...] = ()
    sensitive_values: frozenset[FieldValueId] = frozenset()
    blank_value: FieldValueId | None = None
    animal_value: FieldValueId | None = None
    animal_species: frozenset[FieldValueId] = frozenset()
    species: SpeciesList | None = None
    accepted_ranks: AcceptedRanks = NO_ACCEPTED_RANKS
    names_sensitive_animal: bool = False

    @property
    def animal_is_sensitive(self) -> bool:
        """Whether the field describes an animal of a sensitive species (D-727)."""
        return self.names_sensitive_animal or not self.animal_species.isdisjoint(
            self.sensitive_values
        )


@dataclass(frozen=True)
class _Ballot:
    """One answer's vote for one option of a contest."""

    option: str
    points: Points
    people: int
    experts: int = 0
    number: float | None = None


@dataclass(frozen=True)
class OptionVote:
    """What the voting answers gave one option of a contest, which the review screen shows.

    Attributes:
        option: The option's text, as ``option_of`` and ``value_option`` name it. An option of a
            number field is named by its count, such as «3», and the group of counts that agree
            by the count they agreed on (D-693). An option of a coarser rank is named by the
            list's value of that taxon, or by the values of the answers that gave it.
        points: The points that the answers for this option add, in millionths.
        people: The people who agree on it, an expert counting as two (D-691).
    """

    option: str
    points: Points
    people: int


@dataclass(frozen=True)
class Standing:
    """How one contest stands after the votes: the leader, its lead and its people.

    Attributes:
        option: The leading option: a value's text, a kind of answer, present or absent, or a
            taxon at one rank of a species field.
        lead: How far the leading option leads the next one. The lead falls below zero only at
            a rank of a species field, where coarser answers for another taxon outweigh the
            leader or stand against the first answer there (pacha.annotation.consensus.ranks).
        people: The people who agree on the leading option, an expert counting as two.
        experts: The experts and specialists among them, which the strict rule of a sensitive
            species counts (D-741, D-786).
        number: For a number field, the number that the leading option gives; else None.
        values: The values of the list that the leading option names, which a Final field keeps
            (A84). Not visible, unknown, absent and a number name none.
        options: What each option of the contest received, the leading option first. The Rust
            vote adds them, so the review screen shows the sums that decide the field (D-1046).
    """

    option: str
    lead: Points
    people: int
    experts: int = 0
    number: float | None = None
    values: frozenset[FieldValueId] = frozenset()
    options: tuple[OptionVote, ...] = ()

    @property
    def annotators(self) -> int:
        """The annotators who agree on the leading option."""
        return self.people - PEOPLE_OF_AN_EXPERT * self.experts


_NO_VOTE: Final = Standing("", Points(0), 0)
# The two options of each value in a field that takes several values (D-688).
_PRESENT: Final = "present"
_ABSENT: Final = "absent"


def tally(ballots: Sequence[_Ballot], leading: str | None = None) -> Standing:
    """Add the ballots of one contest with the Rust vote and find its leader.

    The Rust loop adds the points, the people and the experts of each option, so the sums exist
    once (D-1046). Options that tie order by their people, then by their text, which gives every
    computer the same leader; a tie on points leads by nothing, so it never becomes Final.

    Args:
        ballots: The ballots, one per answer.
        leading: The option whose standing is asked, which a ballot names; None asks for the
            option with the most points.

    Returns:
        The standing of the contest, with the leader first among its options and then the others
        as the vote ranked them.
    """
    options = sorted({ballot.option for ballot in ballots})
    if not options:
        return _NO_VOTE
    position = {option: place for place, option in enumerate(options)}
    places = [position[ballot.option] for ballot in ballots]
    count = len(options)
    points = pacha_loops.add_vote_points(places, [b.points for b in ballots], count)[:count]
    people = pacha_loops.add_vote_points(places, [b.people for b in ballots], count)[:count]
    experts = pacha_loops.add_vote_points(places, [b.experts for b in ballots], count)[:count]
    ranked = sorted(range(count), key=lambda place: (-points[place], -people[place], place))
    leader = ranked[0] if leading is None else position[leading]
    others = [place for place in ranked if place != leader]
    runner_up = points[others[0]] if others else 0
    numbers = [b.number for b in ballots if b.option == options[leader] and b.number is not None]
    # The screen names a count by its number. The vote keeps the options' own texts as its keys,
    # since two counts must stay two options, and only the options it hands on take the count's
    # name (D-693).
    named = {b.option: _count_text(b.number) for b in ballots if b.number is not None}
    return Standing(
        option=options[leader],
        lead=Points(points[leader] - runner_up),
        people=people[leader],
        experts=experts[leader],
        number=numbers[0] if numbers else None,
        options=tuple(
            OptionVote(
                named.get(options[place], options[place]), Points(points[place]), people[place]
            )
            for place in (leader, *others)
        ),
    )


def tally_choices(
    choices: Sequence[tuple[CountedAnswer, str]], rule: Rule, leading: str | None = None
) -> Standing:
    """Tally answers on options that the caller names, as the vote of one taxonomic rank does.

    Args:
        choices: Each voting answer with the option it chooses.
        rule: The rule in force, which gives each answer its points.
        leading: The option whose standing is asked, as ``tally`` reads it.

    Returns:
        The standing of the options.
    """
    return tally([_ballot(vote, rule, option) for vote, option in choices], leading)


def _count_text(number: float) -> str:
    # A count is a whole number of animals that the file keeps as a decimal. The screen shows it
    # as the answer's own count, ``AnswerView.count``, which is the whole number.
    return str(int(number))


def weighted_median(numbers: Sequence[tuple[float, Points]]) -> float:
    """Find the lower weighted median of numbers that carry points.

    Args:
        numbers: Each number with the points of the answer that gave it; at least one.

    Returns:
        The smallest number at which the points at or below it reach half of all the points.

    Raises:
        ValueError: When no number is given.
    """
    if not numbers:
        message = "a weighted median needs at least one number"
        raise ValueError(message)
    ordered = sorted(numbers)
    total = sum(points for _, points in ordered)
    reached = itertools.accumulate(points for _, points in ordered)
    crossing = (
        number for (number, _), upto in zip(ordered, reached, strict=True) if 2 * upto >= total
    )
    return next(crossing)


class Contest(Protocol):
    """How the voting answers of one kind of field turn into standings (C17 of D-1066)."""

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give one standing per contest of the field.

        Args:
            votes: The current answers that vote.
            rule: The rule in force.
        """


class ByValues:
    """A list or species field that takes one value per answer: the chosen value is the option.

    Not visible is an option of its own, and so is an expert's unknown (D-564, D-748). A blank
    answer adds the blank's points, and the detector's «nothing found» adds its fixed vote to the
    blank, with no person behind it, once someone answered blank (D-277, D-1008).
    """

    def __init__(self, blank: FieldValueId | None = None, detector: Points = Points(0)) -> None:
        """Keep the list's blank value and the detector's vote for it.

        Args:
            blank: The value whose Camtrap DP term is blank, or None when the list has none.
            detector: The detector's vote for the blank; 0 unless it ran and found nothing.
        """
        self._blank = None if blank is None else _value_text(frozenset({blank}))
        self._detector = detector

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give the one standing of the field.

        Args:
            votes: The current answers that vote.
            rule: The rule in force.

        Returns:
            The standing of the chosen values and kinds.
        """
        ballots = [self._ballot(vote, rule) for vote in votes]
        if self._detector > 0 and any(ballot.option == self._blank for ballot in ballots):
            # The detector counts as no person and no expert (D-272).
            ballots.append(_Ballot(str(self._blank), self._detector, people=0))
        standing = tally(ballots)
        # The leading option is the text of the values it names, which the readers of a Final
        # field need as identifiers (A84). Not visible and unknown name no value.
        named = {option_of(vote): vote.values for vote in votes if vote.kind is AnswerKind.VALUE}
        return [replace(standing, values=named.get(standing.option, frozenset()))]

    def _ballot(self, vote: CountedAnswer, rule: Rule) -> _Ballot:
        option = option_of(vote)
        return _ballot(vote, rule, option, blank=option == self._blank)


class ValueByValue:
    """A field that takes several values: each value is voted on its own, present or absent.

    An answer votes present for each value it names and absent for each value it leaves out. A
    value that joined the list after the answer gets no vote from it (D-688). A value takes part
    only once an answer given after its addition names it, so adding a value never reopens a
    field that became Final on the values it had (D-886). The field is Final when every value
    that takes part meets the rule.
    """

    def __init__(self, values: Sequence[ListedValue]) -> None:
        """Keep the field's values.

        Args:
            values: Every value of the field's list.
        """
        self._values = tuple(values)

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give one standing per value of the list that an answer names.

        Args:
            votes: The current answers that vote.
            rule: The rule in force.

        Returns:
            The standings, one per value that takes part; one empty standing when none does.
        """
        standings: list[Standing] = []
        for listed in self._values:
            # Only the answers given after the value joined the list vote on it (D-688).
            after = [vote for vote in votes if listed.added_at <= vote.made_at]
            # The value takes part once one of those answers names it, so a value added later
            # reopens no field that became Final on the values it had (D-886, UC-43 step 4). A
            # value listed before every answer that nobody names stays out too: all its votes are
            # absent, so its contest holds every point and every person, and it can neither
            # lower the lead nor add a needed answer.
            if any(listed.value in vote.values for vote in after):
                standing = tally(
                    [
                        _ballot(vote, rule, _PRESENT if listed.value in vote.values else _ABSENT)
                        for vote in after
                    ]
                )
                # A Final field keeps each value that its vote found present (A84, D-688).
                if standing.option == _PRESENT:
                    standing = replace(standing, values=frozenset({listed.value}))
                standings.append(standing)
        return standings or [_NO_VOTE]


class ExactNumber:
    """A count taken from the tracks: two counts agree only when they are equal (D-693)."""

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give the one standing of the number field.

        Args:
            votes: The current answers that vote; each gives a number.
            rule: The rule in force.

        Returns:
            The standing, whose number is the leading count.
        """
        return [tally([_ballot(v, rule, repr(number), number) for v, number in _numbered(votes)])]


class ToleratedNumber:
    """A field with a count raised by hand: that count agrees within a share of the median (D-693).

    A count raised by hand agrees when it lies within the share of the weighted median of every
    count, and never less than one animal. A count from the tracks keeps its exact match, so it
    agrees only when it equals the median. The agreeing answers form the leading option, whose
    number is their own weighted median, and every other count is an option of its own.
    """

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give the one standing of the number field.

        Args:
            votes: The current answers that vote; each gives a number.
            rule: The rule in force.

        Returns:
            The standing, whose number is the agreeing counts' weighted median.
        """
        numbered = _numbered(votes)
        if not numbered:
            return [_NO_VOTE]
        median = weighted_median([(number, rule.points_of(v)) for v, number in numbered])
        reach = count_reach(rule.count_tolerance_share, median)
        # The median is one of the counts, so at least the counts equal to it agree.
        agrees = [
            abs(number - median) <= (reach if v.raised_by_hand else 0.0) for v, number in numbered
        ]
        agreeing = [pair for pair, agreed in zip(numbered, agrees, strict=True) if agreed]
        number_agreed = weighted_median([(n, rule.points_of(v)) for v, n in agreeing])
        ballots = [
            _ballot(v, rule, "agree", number_agreed) if agreed else _ballot(v, rule, repr(n), n)
            for (v, n), agreed in zip(numbered, agrees, strict=True)
        ]
        return [tally(ballots)]


class ByKind:
    """A field that takes several values or a number, where some answers say not visible or unknown.

    The kinds of answer vote first: every answer with values or a number votes «value», beside
    not visible and an expert's unknown (D-564, D-748). When «value» leads, the answers with
    values then vote on their values, as the field's own contest asks.
    """

    def __init__(self, values: Contest) -> None:
        """Keep the contest of the answers that give values or a number.

        Args:
            values: The contest of the field's kind.
        """
        self._values = values

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give the standing of the kinds, then those of the values when values lead.

        Args:
            votes: The current answers that vote.
            rule: The rule in force.

        Returns:
            The kinds' standing alone when not visible or unknown leads, else it and the values'.
        """
        kinds = tally([_ballot(vote, rule, vote.kind.value) for vote in votes])
        if kinds.option != AnswerKind.VALUE.value:
            return [kinds]
        given = [vote for vote in votes if vote.kind is AnswerKind.VALUE]
        return [kinds, *self._values.standings(given, rule)]


def current(
    answers: Iterable[CountedAnswer], not_counted: Iterable[NotCountedAnswer] = ()
) -> tuple[list[CountedAnswer], frozenset[ObservationId]]:
    """Keep each author's newest counted answer, which supersedes every earlier answer of hers.

    "Newer" follows the time at which she answered, so an answer written offline and sent last
    stays the older one (UC-02 E12, D-241, D-371). Two answers with one write time follow the
    arrival order that every computer shares (D-694, D-1091). Her newest counted answer supersedes
    her earlier ones, and one that withdraws leaves her none. An uncounted one ends none (D-370).

    Args:
        answers: The counted answers to one field.
        not_counted: The answers to the same field that arrived and do not count.

    Returns:
        The current answers in arrival order, and the superseded ones.
    """
    counted = sorted(answers, key=_written_order)
    newest = {given.author: given for given in counted}
    standing = (given for given in newest.values() if not given.withdraws)
    kept = sorted(standing, key=lambda a: arrival_order(a.arrival))
    replaced = {given.answer for given in counted if given is not newest[given.author]}
    replaced.update(
        given.answer
        for given in not_counted
        if given.author in newest and _written_order(given) < _written_order(newest[given.author])
    )
    return kept, frozenset(replaced)


def contest_of(
    shape: FieldShape, votes: Sequence[CountedAnswer], detector: Points = Points(0)
) -> Contest:
    """Choose how a field's answers vote, from its kind and its answers (C17 of D-1066).

    Args:
        shape: The observation field behind the field of the sequence.
        votes: The current answers that vote.
        detector: The detector's vote for a blank; 0 unless it ran on the sequence and found
            nothing.

    Returns:
        The contest of the field.
    """
    values: Contest
    if shape.kind is FieldKind.NUMBER:
        values = ToleratedNumber() if any(vote.raised_by_hand for vote in votes) else ExactNumber()
    elif shape.several_values:
        values = ValueByValue(shape.values)
    else:
        return ByValues(shape.blank_value, detector)
    if all(vote.kind is AnswerKind.VALUE for vote in votes):
        return values
    return ByKind(values)


def casts_vote(given: CountedAnswer) -> bool:
    """Tell whether a current answer votes in its field's contest.

    A value votes, and so does not visible, which counts as a value (D-564). An expert's or a
    specialist's unknown votes too, so the experts' agreement can make the field Final as
    unknown, while an annotator's unknown is a flag and no vote (D-249, D-748). An answer under
    a doubt gives no vote (D-292), nor does an answer whose author held no voting role. An
    answer that her first box opened names no value yet, so it gives no vote until she gives one
    (UC-02 V7.4).

    Args:
        given: A current answer.

    Returns:
        True when the answer votes.
    """
    if given.flagged or given.role not in PEOPLE_OF_ROLE:
        return False
    if given.kind is AnswerKind.VALUE:
        return bool(given.values) or given.number is not None
    return given.kind is AnswerKind.NOT_VISIBLE or given.role in EXPERT_ROLES


def option_of(given: CountedAnswer) -> str:
    """Name the option that a voting answer chooses in a field of one value per answer.

    Args:
        given: A voting answer.

    Returns:
        The text of its values for a value, else the kind of answer, not visible or unknown.
    """
    if given.kind is AnswerKind.VALUE:
        return _value_text(given.values)
    return given.kind.value


def deciding_options(standings: Sequence[Standing]) -> tuple[OptionVote, ...]:
    """Pick the options of the contest that holds a field's lead back, the leading option first.

    The judge takes the smallest lead among a field's contests, so the contest that gives that
    lead is the one whose options explain it; the first of two equal leads wins. A field of one
    value per answer has a single contest, whose options are the ones the vote ranked (D-691).
    A field that takes several values has one contest of present against absent for each value
    (D-688), and the shown options are those of the value that leads by least.

    Args:
        standings: The standings of the field's contests, which the contest gave.

    Returns:
        The options of the contest with the smallest lead; none when nobody voted.
    """
    return min(standings, key=lambda standing: standing.lead).options


def answer_points(
    votes: Sequence[CountedAnswer], rule: Rule, shape: FieldShape
) -> dict[ObservationId, Points]:
    """Give what each voting answer adds to its option, the points that a ballot of it carries.

    Args:
        votes: The current answers of the field.
        rule: The rule in force.
        shape: The observation field behind the field of the sequence.

    Returns:
        The points of each answer that votes; an answer that gives no vote has no entry.
    """
    blank = None if shape.blank_value is None else value_option(shape.blank_value)
    return {
        given.answer: _ballot(given, rule, option_of(given), blank=option_of(given) == blank).points
        for given in votes
        if casts_vote(given)
    }


def value_option(value: FieldValueId) -> str:
    """Name the option of an answer that chooses one value.

    Args:
        value: The value.

    Returns:
        The option's text, the same on every computer.
    """
    return _value_text(frozenset({value}))


def arrival_order(arrival: ArrivalKey) -> tuple[dt.datetime, int]:
    """Give the key that orders records as every computer orders them (D-694, D-1091).

    Args:
        arrival: A record's arrival key.

    Returns:
        The later notary stamp, then the record's identifier, which breaks a tie.
    """
    return arrival.stamp, arrival.record.int


def _written_order(given: CountedAnswer | NotCountedAnswer) -> tuple[dt.datetime, dt.datetime, int]:
    # The write time comes first, since she wrote one answer later whichever reached the cloud
    # store first (UC-02 E12). The arrival order only breaks a tie, and every computer shares it
    # (D-694, D-1091).
    return (given.made_at, *arrival_order(given.arrival))


def _value_text(values: frozenset[FieldValueId]) -> str:
    # One text per set of values, the same on every computer, names the option.
    return ",".join(sorted(str(value) for value in values))


def _ballot(
    vote: CountedAnswer,
    rule: Rule,
    option: str,
    number: float | None = None,
    *,
    blank: bool = False,
) -> _Ballot:
    # Only answers whose role votes reach a contest (casts_vote), so the table holds the role.
    points = rule.points_of(vote, blank=blank)
    experts = 1 if vote.role in EXPERT_ROLES else 0
    return _Ballot(option, points, PEOPLE_OF_ROLE.get(vote.role, 0), experts=experts, number=number)


def _numbered(votes: Sequence[CountedAnswer]) -> list[tuple[CountedAnswer, float]]:
    # An answer of kind value to a number field always carries its number (Answer.read_values).
    return [(vote, vote.number) for vote in votes if vote.number is not None]


def ahead_of(standings: Sequence[Standing]) -> tuple[float | None, frozenset[FieldValueId]]:
    """Give the number or the values that a vote puts ahead on a field that is not Final.

    A tie stays out (D-530), so a standing that leads by nothing gives no number and no value.
    Where the answers differ in kind, the kinds vote first, and a tie there leaves the whole field
    out, since its vote cannot tell whether the field shows values at all. A field that takes
    several values votes each value on its own, so a tie leaves only that value out (D-688).

    Args:
        standings: The standings of the field's contests, the first of which votes first.

    Returns:
        The number ahead, or None, and the values ahead.
    """
    first = standings[0]
    if first.option == AnswerKind.VALUE.value and first.lead == 0:
        return None, frozenset()
    leading = [standing for standing in standings if standing.lead > 0]
    number = next((s.number for s in leading if s.number is not None), None)
    return number, frozenset(value for standing in leading for value in standing.values)


def final_kind_of(leader: str) -> FinalKind:
    """Tell the kind with which a field becomes Final, from the option that leads it.

    Args:
        leader: The leading option: a kind of answer that names no value, or an answer's value.

    Returns:
        The kind «not visible» or «unknown» when that kind leads, and a value otherwise.
    """
    if leader in {AnswerKind.NOT_VISIBLE.value, AnswerKind.UNKNOWN.value}:
        return FinalKind(leader)
    return FinalKind.VALUE
