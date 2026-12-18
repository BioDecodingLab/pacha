"""What a field needs to become Final under one version's values, case by case (D-945).

The rule page shows, before a coordinator signs, how many agreeing annotators and experts make a
field Final in five cases (UC-37 main.2). Each case asks the vote's own demand
(pacha.annotation.consensus.demand), so the page and the vote never disagree (C17 of D-1066).
At a target of 0.975 and a minimum of two agreeing people, an ordinary species needs three
annotators, 98.46% sure, or one expert beside one annotator; two annotators reach only 94.1%.

A case lists one mix for each count of experts, from none upwards, when that mix takes fewer
people than every mix with fewer experts. Two experts are therefore no mix of an ordinary
species at those values, since one expert and one annotator are as few people. Two cases take
annotators only: a sensitive species' species while the organisation has no active expert, which
waives the experts (D-273, D-947), and a blank, whose minimum UC-37 main.1 gives in annotators
beside the detector's vote (D-978, D-1008).

Every percent rounds down, so a field below its target never shows the target (UC-37 rules).
The functions read no file and no clock.
"""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass, replace
from decimal import ROUND_FLOOR, Context, Decimal, localcontext
from typing import Final

from pacha.annotation.consensus.demand import Demand, ExpertsDemand
from pacha.annotation.consensus.rule import (
    MILLIONTHS,
    PEOPLE_OF_AN_EXPERT,
    Points,
    Rule,
    Standing,
)
from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.dtos import AgreeingCombination, FinalityRequirement
from pacha.shared_kernel.enumerations import FinalityCase

SURENESS_STEPS: Final = 10_000
"""The steps of one in which a sureness rounds down: 0.98461 shows as 0.9846, that is 98.46%."""

BLANK_DISAGREEMENT: Final = 1
"""The further answers that one animal answer asks of a blank that was about to become Final.

The animal answer disputes the blank, which then waits for one expert's answer in the blank
review (D-247, D-277).
"""

# Forty digits keep the exponential exact far beyond the rounding to four decimals, so no
# computer's floating point decides a shown percent (TC-12).
_EXACT: Final = Context(prec=40)


_NO_HEAD_START: Final = Points(0)
"""The points of a field that no detector's vote starts."""


@dataclass(frozen=True)
class _Case:
    """One case of finality and the demand of the vote in that case.

    Attributes:
        case: The case.
        demand: What the vote demands of the agreeing answers.
        head_start: Points that the field holds before any answer: the detector's vote on a
            blank when it found nothing (D-1008); 0 otherwise.
        annotators_only: Whether only mixes without experts count in the case.
    """

    case: FinalityCase
    demand: Demand
    head_start: Points = _NO_HEAD_START
    annotators_only: bool = False

    def standing(self, annotators: int, experts: int, *, against: int = 0) -> Standing:
        """Give the standing of agreeing annotators and experts against disagreeing annotators.

        Args:
            annotators: The agreeing annotators.
            experts: The agreeing experts or specialists.
            against: The annotators who answer another option.

        Returns:
            The standing of the agreeing option, each answer at its role's starting reliability.
        """
        demand = self.demand
        lead = (
            self.head_start
            + annotators * demand.per_annotator
            + experts * demand.per_expert
            - against * demand.per_annotator
        )
        people = annotators + PEOPLE_OF_AN_EXPERT * experts
        return Standing("agreeing", Points(lead), people, experts)


def finality_requirements(values: RuleValues) -> tuple[FinalityRequirement, ...]:
    """Give, for each case of finality, the mixes of agreeing people that make a field Final.

    Args:
        values: The values of the version being set, each inside its range.

    Returns:
        One requirement per case, in the order of FinalityCase.
    """
    return tuple(
        _requirement(each, values.answers_before_experts) for each in _cases(Rule.of(values))
    )


def sureness(lead: Points) -> float:
    """Give the probability that a lead stands for, rounded down to four decimals.

    A lead of L points stands for the probability 1 / (1 + e^-L), the inverse of the log-odds
    that the vote adds (D-691). Three annotators at 0.80 lead by 4.158883 points, which is
    64 / 65 = 0.984615, shown as 0.9846.

    Args:
        lead: The lead, in whole millionths of a point.

    Returns:
        The probability, rounded down to the ten-thousandth.
    """
    with localcontext(_EXACT):
        probability = 1 / (1 + (-Decimal(lead) / MILLIONTHS).exp())
        steps = (probability * SURENESS_STEPS).to_integral_value(rounding=ROUND_FLOOR)
        return float(steps / SURENESS_STEPS)


def _cases(rule: Rule) -> tuple[_Case, ...]:
    # A sensitive species asks the sensitive target of its species field, its count, its sex and
    # its life stage. Only its species field also asks experts, waived while no expert is
    # active (D-741, D-786, D-947).
    ordinary = Demand(rule.target, rule.minimum_people, rule.annotator, rule.expert)
    strict = replace(ordinary, target=rule.sensitive.target)
    experts = ExpertsDemand(rule.sensitive.experts, rule.sensitive.annotators_beside_one_expert)
    blank = rule.blank
    return (
        _Case(FinalityCase.ORDINARY_SPECIES, ordinary),
        _Case(FinalityCase.SENSITIVE_SPECIES_SPECIES_WITH_EXPERT, replace(strict, experts=experts)),
        _Case(FinalityCase.SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT, strict, annotators_only=True),
        _Case(FinalityCase.SENSITIVE_SPECIES_COUNT_SEX_OR_LIFE_STAGE, strict),
        _Case(
            FinalityCase.BLANK,
            Demand(rule.target, blank.minimum_people, blank.annotator, blank.expert),
            head_start=blank.detector,
            annotators_only=True,
        ),
    )


def _requirement(case: _Case, answers_before_experts: int) -> FinalityRequirement:
    combinations = tuple(_mixes(case))
    return FinalityRequirement(
        case=case.case,
        combinations=combinations,
        disagreement=_disagreement(case, combinations[0], answers_before_experts),
    )


def _mixes(case: _Case) -> Iterator[AgreeingCombination]:
    # The count of experts grows until a mix needs no annotator, since one more expert then
    # only adds a person. A mix enters when it takes fewer people than every mix before it.
    fewest_people: int | None = None
    for experts in itertools.count():
        annotators = _fewest_annotators(case, experts)
        if annotators is not None and (
            fewest_people is None or annotators + experts < fewest_people
        ):
            fewest_people = annotators + experts
            lead = case.standing(annotators, experts).lead
            yield AgreeingCombination(
                annotators=annotators, experts=experts, confidence=sureness(lead)
            )
        if case.annotators_only or annotators == 0:
            return


def _fewest_annotators(case: _Case, experts: int) -> int | None:
    # The arithmetic gives the fewest annotators at once, and the vote's own demand confirms it,
    # so the vote stays the one judge of what is Final (D-1046).
    demand = case.demand
    if demand.experts is not None and experts == 0:
        return None
    short = demand.target - case.head_start - experts * demand.per_expert
    by_points = max(0, -(-short // demand.per_annotator))
    by_people = max(0, demand.minimum_people - PEOPLE_OF_AN_EXPERT * experts)
    beside = 0
    if demand.experts is not None and experts < demand.experts.experts:
        beside = demand.experts.annotators_beside_one_expert
    annotators = max(by_points, by_people, beside)
    while not demand.met_by(case.standing(annotators, experts)):
        annotators += 1
    return annotators


def _disagreement(case: _Case, first: AgreeingCombination, answers_before_experts: int) -> int:
    # One annotator who answers another option takes her points from the lead and adds no
    # agreeing person. Further agreeing annotators answer until the field holds the answers
    # before the experts, the disagreeing one among them; the field then goes to the experts,
    # and the number counts the experts it takes instead (UC-37 main.2). A case of annotators
    # only has no expert to go to, so it counts annotators throughout (D-273, D-947).
    if case.case is FinalityCase.BLANK:
        return BLANK_DISAGREEMENT
    annotators = first.annotators
    while not case.demand.met_by(case.standing(annotators, first.experts, against=1)):
        if not case.annotators_only and annotators + 1 >= answers_before_experts:
            return _experts_after(case, annotators, first.experts)
        annotators += 1
    return annotators - first.annotators


def _experts_after(case: _Case, annotators: int, experts: int) -> int:
    # Each expert adds her points and her two places, so the count always ends (D-691).
    more = 1
    while not case.demand.met_by(case.standing(annotators, experts + more, against=1)):
        more += 1
    return more
