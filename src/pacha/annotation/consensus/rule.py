"""The consensus rule of one field of a sequence: a weighted vote that makes the field Final.

Each current, counted answer adds the log-odds of its author's reliability to the option it
names, ln(r / (1 - r)) points, so an annotator at 0.80 adds 1.39 points and an expert at 0.97
adds 3.48. A field becomes Final when its leading option leads the next one by the log-odds of
the target, 2.94 points at 0.95, and at least three people agree, an expert counting as two
(D-691). The Rust loop of the vote adds the points as whole millionths, so every computer reaches
the same total in any order (D-1044, D-1046).

The rule reads only the answers and the rule's parameters, and it stores nothing: the subscriber
runs it again whenever an answer, a flag or a rule version arrives (D-235, D-694). This module
holds the general rule. Sensitive species, blanks, an expert's unknown and the waiver of an absent
expert extend it in a later task.
"""

import datetime as dt
import itertools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from types import MappingProxyType
from typing import Final, NewType, Protocol

import pacha_loops

from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId, PersonId
from pacha.shared_kernel.values import ArrivalKey

Points = NewType("Points", int)
"""Points of the vote in whole millionths of a point, so 1.39 points is 1_386_294 (D-1044)."""

MILLIONTHS: Final = 1_000_000
"""The millionths in one point of the vote."""

PEOPLE_OF_ROLE: Final[Mapping[Role | None, int]] = MappingProxyType(
    {Role.ANNOTATOR: 1, Role.EXPERT: 2, Role.SPECIALIST: 2}
)
"""How many people an answer counts for among those who agree: an expert or a specialist counts
as two (D-691, D-786). A role missing here, such as the coordinator's, gives no vote."""

EXPERT_ROLES: Final = frozenset({Role.EXPERT, Role.SPECIALIST})
"""The roles whose answer lifts the hold of a flag (D-246); a specialist answers as an expert
(D-270)."""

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


@dataclass(frozen=True)
class Rule:
    """The parameters of the rule in force that the general vote reads, in points of the vote.

    Attributes:
        target: The lead that makes a field Final, from the ordinary target (D-691).
        annotator: What an annotator's animal answer adds, at her starting reliability.
        expert: What an expert's or a specialist's animal answer adds, at her starting reliability.
        minimum_people: The people who must agree, an expert counting as two.
        count_tolerance_share: The share of the median within which a count raised by hand agrees.
    """

    target: Points
    annotator: Points
    expert: Points
    minimum_people: int
    count_tolerance_share: float

    def __post_init__(self) -> None:
        """Refuse a reliability at or under one half and a minimum under 1, which stop the vote.

        A starting reliability at or under one half adds no point to the vote, and
        answers_still_needed divides by an annotator's points. A minimum under 1 asks nobody to
        agree. UC-37 E1 keeps each starting reliability at 0.51 or more and the minimum from 1 to
        10, so no signed version reaches these cases. A value between those ranges and these
        limits, such as 0.505 or 11 people, passes, since the vote works with it.

        Raises:
            ValueError: When an annotator's or an expert's answer adds no point, or when the
                minimum of agreeing people is under 1.
        """
        if self.annotator <= 0 or self.expert <= 0:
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
        weight = values.animal_answer_weight
        return cls(
            target=points_of(values.ordinary_target),
            annotator=points_of(values.annotator_starting_reliability, weight),
            expert=points_of(values.expert_starting_reliability, weight),
            minimum_people=values.minimum_agreeing_people,
            count_tolerance_share=values.count_tolerance_share,
        )

    def points_for(self, role: Role | None) -> Points:
        """Give what one animal answer of a voting role adds.

        Args:
            role: The role that the answer kept from its arrival (D-914).

        Returns:
            The answer's points: an expert's for an expert or a specialist, else an annotator's.
        """
        return self.expert if role in EXPERT_ROLES else self.annotator

    def answers_still_needed(self, lead: Points, people: int) -> int:
        """Count the agreeing annotators' answers that would make a standing meet the rule.

        Args:
            lead: How far the leading option leads now.
            people: The people who agree on the leading option now.

        Returns:
            The smallest number of further agreeing annotators that reach both the target and
            the minimum of people; 0 when the standing meets both already.
        """
        missing_points = max(0, self.target - lead)
        # Integer division rounded up, so no floating point decides the count.
        by_lead = -(-missing_points // self.annotator)
        return max(by_lead, self.minimum_people - people)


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
class FieldShape:
    """What the rule needs to know of the observation field behind a field of a sequence.

    Attributes:
        kind: Whether the field takes a list value, a number or a species.
        several_values: Whether one answer may name several values, as the behaviour does.
        values: Every value of the field's list, retired ones included.
    """

    kind: FieldKind
    several_values: bool
    values: tuple[ListedValue, ...] = ()


@dataclass(frozen=True)
class FieldJudgement:
    """The state that the rule derives for one field of a sequence.

    Attributes:
        state: Unannotated, Open or Final.
        final_kind: How the field is Final, or None while it is not.
        final_number: The number that a Final number field reached, or None.
        lead: How far the leading option leads the next one. A field that takes several values
            gives the smallest lead among its values.
        answers_still_needed: How many more agreeing answers the rule needs.
        superseded: The answers that their author's own newer answer replaced (D-241).
    """

    state: FieldState
    final_kind: FinalKind | None
    final_number: float | None
    lead: Points
    answers_still_needed: int
    superseded: frozenset[ObservationId]


@dataclass(frozen=True)
class _Ballot:
    """One answer's vote for one option of a contest."""

    option: str
    points: Points
    people: int
    number: float | None = None


@dataclass(frozen=True)
class Standing:
    """How one contest stands after the votes: the leader, its lead and its people.

    Attributes:
        lead: How far the leading option leads the next one.
        people: The people who agree on the leading option.
        number: For a number field, the number that the leading option gives; else None.
    """

    lead: Points
    people: int
    number: float | None = None

    def meets(self, rule: Rule) -> bool:
        """Tell whether the standing reaches the target lead with enough people.

        Args:
            rule: The rule in force.

        Returns:
            True at or above the target lead with at least the minimum of people.
        """
        return self.lead >= rule.target and self.people >= rule.minimum_people


_NO_VOTE: Final = Standing(Points(0), 0)


def tally(ballots: Sequence[_Ballot]) -> Standing:
    """Add the ballots of one contest with the Rust vote and find its leader.

    The Rust loop adds the points of each option, then the people of each option, so the sums
    exist once (D-1046). Options that tie order by their people, then by their text, which gives
    every computer the same leader; a tie on points leads by nothing, so it never becomes Final.

    Args:
        ballots: The ballots, one per answer.

    Returns:
        The standing of the contest.
    """
    options = sorted({ballot.option for ballot in ballots})
    if not options:
        return _NO_VOTE
    position = {option: place for place, option in enumerate(options)}
    places = [position[ballot.option] for ballot in ballots]
    count = len(options)
    points = pacha_loops.add_vote_points(places, [b.points for b in ballots], count)[:count]
    people = pacha_loops.add_vote_points(places, [b.people for b in ballots], count)[:count]
    ranked = sorted(range(count), key=lambda place: (-points[place], -people[place], place))
    leader = ranked[0]
    runner_up = points[ranked[1]] if count > 1 else 0
    numbers = [b.number for b in ballots if b.option == options[leader] and b.number is not None]
    return Standing(
        lead=Points(points[leader] - runner_up),
        people=people[leader],
        number=numbers[0] if numbers else None,
    )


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
    """A list or species field that takes one value per answer: the chosen value is the option."""

    def standings(self, votes: Sequence[CountedAnswer], rule: Rule) -> list[Standing]:
        """Give the one standing of the field.

        Args:
            votes: The current answers that vote.
            rule: The rule in force.

        Returns:
            The standing of the chosen values.
        """
        return [tally([_ballot(vote, rule, _value_text(vote.values)) for vote in votes])]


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
                standings.append(
                    tally(
                        [
                            _ballot(
                                vote, rule, "present" if listed.value in vote.values else "absent"
                            )
                            for vote in after
                        ]
                    )
                )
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
        median = weighted_median([(number, rule.points_for(v.role)) for v, number in numbered])
        reach = max(1.0, rule.count_tolerance_share * median)
        # A count from the tracks reaches nothing beyond its own number. The median is one of
        # the counts, so at least the counts equal to it agree.
        agrees = [
            abs(number - median) <= (reach if v.raised_by_hand else 0.0) for v, number in numbered
        ]
        agreeing = [pair for pair, agreed in zip(numbered, agrees, strict=True) if agreed]
        number_agreed = weighted_median([(n, rule.points_for(v.role)) for v, n in agreeing])
        ballots = [
            _ballot(v, rule, "agree", number_agreed) if agreed else _ballot(v, rule, repr(n), n)
            for (v, n), agreed in zip(numbered, agrees, strict=True)
        ]
        return [tally(ballots)]


def current(
    answers: Iterable[CountedAnswer], not_counted: Iterable[NotCountedAnswer] = ()
) -> tuple[list[CountedAnswer], frozenset[ObservationId]]:
    """Keep each author's newest counted answer, which supersedes every earlier answer of hers.

    "Newer" follows the time at which she answered, so an answer written offline and sent last
    stays the older one (UC-02 E12, D-241, D-371). Two answers with one write time order by the
    arrival order that every computer shares, the later notary stamp and then the record's
    identifier (D-694, D-1091). Her newest counted answer supersedes her earlier answers whether
    they count or not. An answer that does not count supersedes nothing, since it takes no part
    in the vote (D-370).

    Args:
        answers: The counted answers to one field.
        not_counted: The answers to the same field that arrived and do not count.

    Returns:
        The current answers in arrival order, and the superseded ones.
    """
    counted = sorted(answers, key=_written_order)
    newest = {given.author: given for given in counted}
    kept = sorted(newest.values(), key=lambda a: _arrival_order(a.arrival))
    replaced = {given.answer for given in counted} - {given.answer for given in kept}
    replaced.update(
        given.answer
        for given in not_counted
        if given.author in newest and _written_order(given) < _written_order(newest[given.author])
    )
    return kept, frozenset(replaced)


def contest_of(shape: FieldShape, votes: Sequence[CountedAnswer]) -> Contest:
    """Choose how a field's answers vote, from its kind and its answers (C17 of D-1066).

    Args:
        shape: The observation field behind the field of the sequence.
        votes: The current answers that vote.

    Returns:
        The contest of the field.
    """
    if shape.kind is FieldKind.NUMBER:
        if any(vote.raised_by_hand for vote in votes):
            return ToleratedNumber()
        return ExactNumber()
    if shape.several_values:
        return ValueByValue(shape.values)
    return ByValues()


def judge(
    answers: Iterable[CountedAnswer],
    shape: FieldShape,
    rule: Rule,
    not_counted: Iterable[NotCountedAnswer] = (),
) -> FieldJudgement:
    """Derive the state of one field of a sequence from its counted answers.

    The field is Unannotated with no current answer and Open from the first. The field becomes
    Final when every contest of the field meets the rule and no flag waits for an expert. A flag
    keeps the field Open until an expert or a specialist gives an answer of her own that no doubt
    flags, so an expert's own flag waits for another expert (D-246, D-914). An expert's answer
    that disagrees with a Final field lowers its lead. The field reopens when the lead falls
    under the target, and stays Final with her answer counted while the rule is still met
    (D-184, D-996).

    Args:
        answers: The counted answers that arrived, superseded ones included.
        shape: The observation field behind the field of the sequence.
        rule: The rule in force.
        not_counted: The answers that arrived and do not count, which give no vote and which
            their author's newer counted answer still supersedes.

    Returns:
        The field's state and the figures that come with it.
    """
    kept, superseded = current(answers, not_counted)
    votes = [given for given in kept if _votes(given)]
    standings = contest_of(shape, votes).standings(votes, rule)
    lead = min(standing.lead for standing in standings)
    # Only a current answer's flag holds the field: she withdraws a flag by answering again
    # without it, which supersedes the flagged answer (D-245).
    flag_waits = any(given.flagged for given in kept) and not any(
        given.role in EXPERT_ROLES and not given.flagged for given in kept
    )
    final = bool(votes) and not flag_waits and all(s.meets(rule) for s in standings)
    if final:
        # Only a number field's ballots carry a number, so a list field's standing gives None.
        number = standings[0].number
        return FieldJudgement(FieldState.FINAL, FinalKind.VALUE, number, lead, 0, superseded)
    still = max(rule.answers_still_needed(s.lead, s.people) for s in standings)
    if flag_waits:
        # A held field needs at least the expert's answer that ends the hold (D-246).
        still = max(still, 1)
    state = FieldState.OPEN if kept else FieldState.UNANNOTATED
    return FieldJudgement(state, None, None, lead, still, superseded)


def _votes(given: CountedAnswer) -> bool:
    # Only a value counts as a vote, from a voting role and with no doubt on it (D-249, D-292).
    # An answer that her first box opened names no value yet, so it gives no vote until she
    # gives one (UC-02 V7.4).
    named = bool(given.values) or given.number is not None
    return (
        given.kind is AnswerKind.VALUE
        and named
        and not given.flagged
        and given.role in PEOPLE_OF_ROLE
    )


def _arrival_order(arrival: ArrivalKey) -> tuple[dt.datetime, int]:
    return arrival.stamp, arrival.record.int


def _written_order(given: CountedAnswer | NotCountedAnswer) -> tuple[dt.datetime, dt.datetime, int]:
    # The write time comes first, since she wrote one answer later whichever reached the cloud
    # store first (UC-02 E12). The arrival order only breaks a tie, and every computer shares it
    # (D-694, D-1091).
    return (given.made_at, *_arrival_order(given.arrival))


def _value_text(values: frozenset[FieldValueId]) -> str:
    # One text per set of values, the same on every computer, names the option.
    return ",".join(sorted(str(value) for value in values))


def _ballot(vote: CountedAnswer, rule: Rule, option: str, number: float | None = None) -> _Ballot:
    # judge passes on only the answers whose role votes, so the table always holds the role.
    return _Ballot(option, rule.points_for(vote.role), PEOPLE_OF_ROLE.get(vote.role, 0), number)


def _numbered(votes: Sequence[CountedAnswer]) -> list[tuple[CountedAnswer, float]]:
    # An answer of kind value to a number field always carries its number (Answer.read_values).
    return [(vote, vote.number) for vote in votes if vote.number is not None]
