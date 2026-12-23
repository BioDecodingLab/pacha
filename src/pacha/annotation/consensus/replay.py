"""What each method of deciding a field would have decided when the field became Final.

The validation report compares the consensus rule with three other methods: plain majority, MACE
and the hierarchical Dawid-Skene model (UC-47 V2, D-724). Each method decides a field only with
what PACHA knew when that field became Final (D-740). A model that learned from later answers
would look better on the report than it could be in use.

A model learns from every vote known at an instant. To refit it at each field's instant would
take one fit per field, so the fields go in blocks, in the order in which they became Final. The
models learn once at each block's first instant, and a new block starts once the votes known have
grown by half. A block's own fields teach nothing to the model that decides them, and nothing
that arrived later enters. A few dozen fits therefore cover millions of votes.

Example: 1,000 votes were known when a field became Final on 3 August, and 1,500 on 9 August. The
fields that became Final between the two days are decided by what the first 1,000 votes teach.
"""

import bisect
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.audit import AuditMethod, decided_label
from pacha.annotation.consensus.audit_models import (
    Ballot,
    Label,
    hierarchical_dawid_skene,
    mace,
)
from pacha.annotation.consensus.finality import sureness
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.ranks import FinalRank
from pacha.annotation.consensus.rule import arrival_order
from pacha.shared_kernel.enumerations import AnswerKind, FieldState, ValidationMethod
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.values import ArrivalKey

LEARNING_METHODS: Final[Mapping[ValidationMethod, AuditMethod]] = MappingProxyType(
    {
        ValidationMethod.MACE: mace,
        ValidationMethod.HIERARCHICAL_DAWID_SKENE: hierarchical_dawid_skene,
    }
)
"""The methods that learn figures for each person, which are the audit's models (D-739)."""

_GROWTH: Final = 1.5
"""How much the known votes grow before the models learn again: half as many votes more."""


@dataclass(frozen=True)
class Decision:
    """What one method decides on one field.

    Attributes:
        label: The value, not visible or unknown. None in one of two cases: the method decides
            nothing, as when two values tie, or the rule decided a taxon that the list holds no
            value of, which `final_ranks` then names.
        sureness: How sure the method is of it, from 0 to 1.
        final_ranks: The ranks at which the rule made a species field Final, the settled rank
            first (D-293). The other methods give a label and no rank.
    """

    label: Label | None
    sureness: float
    final_ranks: tuple[FinalRank, ...] = ()


NO_DECISION: Final = Decision(None, 0.0)
"""What a method decides on a field where nothing leads."""


@dataclass(frozen=True)
class FieldAsKnown:
    """A checked field with the votes that PACHA held when the field became Final.

    Attributes:
        field: The field of the sequence.
        instant: The arrival at which it became Final.
        votes: The votes that had arrived by then, one for each author.
    """

    field: FieldOfASequenceId
    instant: ArrivalKey
    votes: tuple[Ballot, ...]


type Teacher = Callable[[ArrivalKey], Iterable[Ballot]]
"""Gives every vote known at an arrival."""


def by_the_rule(judgement: FieldJudgement) -> Decision:
    """Give what the consensus rule decides from its judgement of a field.

    A species field may be Open while a coarser rank than PACHA asks is Final. The rule then
    decides the finest value that leads inside the Final taxon, or the Final taxon itself while no
    finer value leads (D-293, D-530). Not visible and an expert's unknown are votes too (D-564,
    D-748), so either decides a field that it leads while no value is ahead and no rank is Final.

    Args:
        judgement: The judgement, at the instant, of a field that takes one value per answer.

    Returns:
        The Final answer, or the answer that leads while the field is not Final, with the ranks
        that are Final. The sureness is that of the answer decided, so an Open species field gives
        it at the rank of that answer, which may differ from the rank that PACHA asks (UC-47 V2).
    """
    ranks = judgement.final_ranks
    if judgement.state is FieldState.FINAL:
        return Decision(decided_label(judgement), sureness(judgement.lead), ranks)
    # When the list lacks the Final genus, the value ahead may be its family, which would count as
    # right against another genus of that family. The Final genus says more, so it decides.
    ahead = judgement.values_ahead.difference(each.value for each in ranks[1:])
    label: Label | None = next(iter(ahead), None)
    if label is None and not ranks:
        label = _kind_ahead(judgement)
        if label is None:
            return NO_DECISION
    return Decision(label, sureness(judgement.decided_lead), ranks)


def _kind_ahead(judgement: FieldJudgement) -> AnswerKind | None:
    # Not visible and unknown name no value, so only the leading option of the vote tells that one
    # of them leads. A tie stays out (D-530). A lead below 0 stays out too, since answers at a
    # coarser rank then outweigh the option.
    kinds = {AnswerKind.NOT_VISIBLE.value, AnswerKind.UNKNOWN.value}
    if judgement.lead > 0 and judgement.options[0].option in kinds:
        return AnswerKind(judgement.options[0].option)
    return None


def by_majority(votes: Iterable[Ballot]) -> Decision:
    """Give what plain majority decides: the label that most people gave.

    Args:
        votes: The votes on one field, which all weigh the same.

    Returns:
        The label with its share of the votes; nothing on a tie or with no vote.
    """
    counted = Counter(vote.label for vote in votes)
    if not counted:
        return NO_DECISION
    most = max(counted.values())
    leaders = [label for label, count in counted.items() if count == most]
    if len(leaders) > 1:
        return NO_DECISION
    return Decision(leaders[0], most / counted.total())


def by_model(
    method: AuditMethod,
    fields: Iterable[FieldAsKnown],
    arrivals: Iterable[ArrivalKey],
    taught: Teacher,
) -> dict[FieldOfASequenceId, Decision]:
    """Give what a model decides on each checked field of one observation field.

    Args:
        method: The model.
        fields: The checked fields.
        arrivals: The arrival of every vote on the observation field, which times the refits.
        taught: Gives the votes that the model may learn from at an instant.

    Returns:
        The model's decision on each field.
    """
    decided: dict[FieldOfASequenceId, Decision] = {}
    for block in blocks(fields, arrivals):
        # The votes that a fit decides on never teach it, or a field would vouch for itself.
        held_back = {each.field for each in block}
        lessons = [vote for vote in taught(block[0].instant) if vote.field not in held_back]
        fit = method(lessons, [vote for each in block for vote in each.votes])
        for each in block:
            estimate = fit.estimates.get(each.field)
            decided[each.field] = (
                NO_DECISION if estimate is None else Decision(estimate.label, estimate.probability)
            )
    return decided


def blocks(
    fields: Iterable[FieldAsKnown], arrivals: Iterable[ArrivalKey]
) -> list[tuple[FieldAsKnown, ...]]:
    """Cut the checked fields into the blocks that one fit of a model decides.

    Args:
        fields: The checked fields, in any order.
        arrivals: The arrival of every vote on the observation field.

    Returns:
        The blocks, in the order in which their fields became Final. Every field of a block
        became Final before the known votes had grown by half since the block's first field.
    """
    known = sorted(arrival_order(arrival) for arrival in arrivals)
    found: list[list[FieldAsKnown]] = []
    limit = 0.0
    for each in sorted(fields, key=lambda field: (arrival_order(field.instant), str(field.field))):
        votes = bisect.bisect_right(known, arrival_order(each.instant))
        if not found or votes >= limit:
            found.append([])
            limit = votes * _GROWTH
        found[-1].append(each)
    return [tuple(block) for block in found]
