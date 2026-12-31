"""The rules that shape the offer of batches: the filters, the expected time and the recommendation.

A person who asks for batches sees each one with the time it should take her, and PACHA
recommends one of them by three criteria, applied in order (UC-01 main.2, V3; D-414). The service
reads the facts from the module's file and the other modules' views; these functions only decide.
"""

import datetime as dt
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Final

from pacha.annotation.consensus.ranks import FinalRank, agrees_with
from pacha.annotation.consensus.taxa import SpeciesList
from pacha.shared_kernel.dtos import BatchOffer, DurationTerm, DurationTerms
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BatchFilter,
    FinalKind,
    RecommendationCriterion,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    FieldValueId,
    PersonId,
)
from pacha.shared_kernel.values import alphabetical_key

OWN_MEDIAN_FROM: Final = 30
"""The timed sequences of one kind after which her own median replaces the organisation's."""

BEST_KIND_FROM: Final = 30
"""Her answers of each kind on fields that became Final before the kind she answers best counts."""

_MAJORITY: Final = 0.5
# A batch counts as a night batch, or as one with proposals, when more than half of its media or
# of its sequences are so (UC-01 V3.1).


def is_night_batch(night_share: float) -> bool:
    """Tell whether more than half of a batch's media were taken at night (UC-01 V3.1).

    Args:
        night_share: The share of night media among the batch's timed media, from 0 to 1.

    Returns:
        True for a night batch; a batch of exactly half night media is a day batch.
    """
    return night_share > _MAJORITY


def is_batch_with_proposals(proposal_share: float) -> bool:
    """Tell whether more than half of a batch's sequences carry proposals (UC-01 V3.1).

    Args:
        proposal_share: The share of the batch's sequences that carry a proposal, from 0 to 1.

    Returns:
        True for a batch with proposals.
    """
    return proposal_share > _MAJORITY


def matches(choice: BatchFilter, *, night: bool, with_proposals: bool) -> bool:
    """Tell whether a batch matches the filter that the person picked (UC-01 V3).

    Args:
        choice: The filter; All matches every batch.
        night: Whether the batch is a night batch.
        with_proposals: Whether the batch is a batch with proposals.

    Returns:
        True when the batch belongs in the filtered list.
    """
    match choice:
        case BatchFilter.ALL:
            return True
        case BatchFilter.DAY:
            return not night
        case BatchFilter.NIGHT:
            return night
        case BatchFilter.WITH_PROPOSALS:
            return with_proposals
        case BatchFilter.WITHOUT_PROPOSALS:
            return not with_proposals


def held_here(total_size: int, local_size: int) -> bool:
    """Tell whether this computer holds every medium of a batch, the helper heldHere of the offer.

    The class diagram gives the media view no heldHere, so the contract's helper compares the
    two sizes that the view does give, as D-1120 turned four other names into helpers. A batch
    without media holds nothing to review here, so it is never held. For example, a review
    batch of 1.8 GB is held once the local store keeps all 1.8 GB, and not while 1.2 GB arrived.

    Args:
        total_size: The bytes of the batch's media, wherever they lie.
        local_size: The bytes of those media that the local store keeps.

    Returns:
        True when the batch has media and the local store keeps all of them.
    """
    return 0 < total_size == local_size


def sort_alphabetically(codes: Iterable[str]) -> tuple[str, ...]:
    """Put the codes of a batch's deployments in alphabetical order (UC-01 main.2).

    The window shows the codes as a list, and every computer must show one batch's deployments in
    the same order, whatever order the files gave them. Case and accents do not decide, so
    «st09» stands beside «ST09», and the code's own text orders two codes that otherwise tie.
    A code that comes twice stays twice.

    Args:
        codes: The code of each deployment of the batch.

    Returns:
        The codes in alphabetical order.
    """
    return tuple(sorted(codes, key=lambda code: (alphabetical_key(code), code)))


@dataclass(frozen=True)
class SequenceTimes:
    """The times that answered sequences took, apart for sequences with and without proposals.

    Each time is how long one sequence stayed on the person's screen (UC-02, D-414).

    Attributes:
        with_proposals: The times of sequences that carried a proposal.
        without_proposals: The times of the other sequences.
    """

    with_proposals: tuple[dt.timedelta, ...] = ()
    without_proposals: tuple[dt.timedelta, ...] = ()


@dataclass(frozen=True)
class OfferTimes:
    """The times that the expected duration reads: hers, and the whole organisation's.

    Attributes:
        mine: Her times.
        organisation: Everyone's times, hers included.
    """

    mine: SequenceTimes = field(default_factory=SequenceTimes)
    organisation: SequenceTimes = field(default_factory=SequenceTimes)


@dataclass(frozen=True)
class TimedSequence:
    """How long one answered sequence stayed on the screen of the person who answered it.

    Attributes:
        author: The person who answered it.
        with_proposal: Whether the sequence carried a proposal.
        taken: The time on her screen.
    """

    author: PersonId
    with_proposal: bool
    taken: dt.timedelta


def offer_times(timed: Iterable[TimedSequence], person: PersonId) -> OfferTimes:
    """Sort the timed sequences into her times and the organisation's, each by kind.

    The organisation's times hold hers too, since she belongs to it (UC-01 main.2).

    Example: Ada took 40 seconds on a sequence with a proposal and Bea 60 seconds on another.
    Ada's times hold 40 seconds, and the organisation's hold 40 and 60 seconds.

    Args:
        timed: Every timed sequence of every person.
        person: The person who asks.

    Returns:
        Her times and the organisation's.
    """
    everyone = list(timed)
    return OfferTimes(
        mine=_times_of([t for t in everyone if t.author == person]),
        organisation=_times_of(everyone),
    )


def _times_of(timed: list[TimedSequence]) -> SequenceTimes:
    return SequenceTimes(
        with_proposals=tuple(t.taken for t in timed if t.with_proposal),
        without_proposals=tuple(t.taken for t in timed if not t.with_proposal),
    )


def median_time(own: Sequence[dt.timedelta], organisation: Sequence[dt.timedelta]) -> dt.timedelta:
    """Give the time per sequence of one kind, as the offer and the distribution multiply it.

    Her own median counts once she has answered 30 sequences of the kind, and the organisation's
    median stands in before that (UC-01 main.2). A kind that nobody has timed yet takes no time,
    since no figure exists to promise one.

    Example: 31 sequences at a median of 44 seconds give 44 seconds, whatever the organisation's.

    Args:
        own: Her times on sequences of the kind.
        organisation: Everyone's times on sequences of the kind, hers included.

    Returns:
        The median time per sequence, zero when nobody has timed the kind.
    """
    timed, _ = _times_that_count(own, organisation)
    return _median_of(timed) or dt.timedelta(0)


def _times_that_count(
    own: Sequence[dt.timedelta], organisation: Sequence[dt.timedelta]
) -> tuple[Sequence[dt.timedelta], bool]:
    # The median and the word on whose it is come from one choice, so the offer never calls the
    # organisation's median hers (UC-01 main.2, D-414).
    hers = len(own) >= OWN_MEDIAN_FROM
    return (own if hers else organisation), hers


def _median_of(timed: Sequence[dt.timedelta]) -> dt.timedelta | None:
    if not timed:
        return None
    # The median of an even count lies halfway between two times, so it may hold a half
    # microsecond, which a duration cannot; it rounds to the nearest microsecond.
    middle = statistics.median(t // dt.timedelta(microseconds=1) for t in timed)
    return dt.timedelta(microseconds=round(middle))


def duration_terms(left_with: int, left_without: int, times: OfferTimes) -> DurationTerms:
    """Give the two products that make a batch's expected time, one for each kind of sequence.

    The screen shows the products apart, so that she sees how PACHA made the estimate (D-414).

    Example: 88 sequences with proposals at her median of 44 seconds give one term of 88 times
    44 seconds, and no sequence without proposals gives an empty second term.

    Args:
        left_with: Her sequences left that carry a proposal.
        left_without: Her other sequences left.
        times: Her times and the organisation's.

    Returns:
        The term of each kind: her sequences left, the median that multiplies them and whether
        the median is hers. A kind that nobody has timed has no median.
    """
    mine, organisation = times.mine, times.organisation
    return DurationTerms(
        with_proposals=_duration_term(left_with, mine.with_proposals, organisation.with_proposals),
        without_proposals=_duration_term(
            left_without, mine.without_proposals, organisation.without_proposals
        ),
    )


def _duration_term(
    sequences: int, own: Sequence[dt.timedelta], organisation: Sequence[dt.timedelta]
) -> DurationTerm:
    timed, hers = _times_that_count(own, organisation)
    return DurationTerm(sequences=sequences, median_time=_median_of(timed), own_median=hers)


def expected_duration(terms: DurationTerms) -> dt.timedelta:
    """Give how long a batch should take her: the sum of the two products of its terms.

    A kind that nobody has timed adds no time, since no figure exists to promise one.

    Example: 88 sequences at 44 seconds take 3,872 seconds, about 1 hour 5 minutes
    (UC-01 main.2).

    Args:
        terms: The sequences and the median time of each kind.

    Returns:
        The expected duration.
    """
    return sum(
        (
            term.sequences * term.median_time
            for term in (terms.with_proposals, terms.without_proposals)
            if term.median_time is not None
        ),
        dt.timedelta(0),
    )


@dataclass(frozen=True)
class GivenAnswer:
    """What one of her answers says, as the score compares it with what the Final field took.

    Attributes:
        kind: Whether she named a value, said not visible or said unknown.
        values: The values of the list that she named, none on a number field.
        number: The count that she gave on a number field.
    """

    kind: AnswerKind
    values: frozenset[FieldValueId] = frozenset()
    number: float | None = None


@dataclass(frozen=True)
class FinalTaxa:
    """The ranks at which a species field is Final, with the list that places species in ranks.

    Attributes:
        species: The species list of the field.
        ranks: The ranks at which the field is Final, the settled rank first; at least one.
    """

    species: SpeciesList
    ranks: tuple[FinalRank, ...]


@dataclass(frozen=True)
class FinalOutcome:
    """What a Final field took.

    Attributes:
        kind: Whether it is Final as a value, as not visible or as unknown.
        values: The values that it keeps and that its list held when she answered (D-886).
        number: The number that a number field reached.
        taxa: The Final ranks of a species field, or None for any other field.
    """

    kind: FinalKind
    values: frozenset[FieldValueId] = frozenset()
    number: float | None = None
    taxa: FinalTaxa | None = None


def answer_matches(given: GivenAnswer, outcome: FinalOutcome) -> bool:
    """Tell whether her answer names what the Final field took (UC-01 main.2).

    Not visible and unknown keep no value and no number, so an answer of either kind matches a
    field Final as the same. A species answer meets the Final ranks at the coarser of the two
    ranks, as the calibration judges it: the genus Leopardus matches a field Final as
    Leopardus tigrinus (D-293).

    Args:
        given: Her answer.
        outcome: What the field took.

    Returns:
        True when her answer matches.
    """
    # The two enumerations write «value», «not visible» and «unknown» alike, so their texts
    # compare.
    if given.kind.value != outcome.kind.value:
        return False
    if outcome.taxa is not None:
        lineage = outcome.taxa.species.lineage_of(given.values)
        return agrees_with(lineage, outcome.taxa.ranks)
    return (given.values, given.number) == (outcome.values, outcome.number)


@dataclass(frozen=True)
class JudgedAnswer:
    """One of her answers on a Final field, as the score counts it.

    Attributes:
        night: Whether its sequence is a night sequence.
        matched: Whether it names what the field took.
    """

    night: bool
    matched: bool


@dataclass(frozen=True)
class KindScores:
    """How well a person answers day and night sequences.

    A score is the share of her answers that matched the value that the field took when it became
    Final (UC-01 main.2).

    Attributes:
        day: Her score on day sequences.
        night: Her score on night sequences.
        day_count: Her answers on day sequences whose field became Final.
        night_count: Her answers on night sequences whose field became Final.
    """

    day: float = 0.0
    night: float = 0.0
    day_count: int = 0
    night_count: int = 0

    @classmethod
    def of(cls, judged: Iterable[JudgedAnswer]) -> "KindScores":
        """Count her answers on each kind of sequence and the share of each kind that matched.

        Example: 30 day answers of which 27 matched give a day score of 0.9 on 30 answers.

        Args:
            judged: Her answers on Final fields.

        Returns:
            Her scores; a kind without an answer scores 0 on 0 answers.
        """
        day: list[bool] = []
        night: list[bool] = []
        for answer in judged:
            (night if answer.night else day).append(answer.matched)
        return cls(_share(day), _share(night), len(day), len(night))

    def best_kind_is_night(self) -> bool | None:
        """Tell which kind she answers best, once 30 of her answers of each kind count.

        Returns:
            True for night, False for day, or None while either kind has fewer than 30 answers on
            Final fields or both kinds score the same.
        """
        if min(self.day_count, self.night_count) < BEST_KIND_FROM or self.day == self.night:
            return None
        return self.night > self.day


def _share(matched: list[bool]) -> float:
    return sum(matched) / len(matched) if matched else 0.0


@dataclass(frozen=True)
class Candidate:
    """One offered batch as the recommendation compares it.

    Attributes:
        batch: The batch.
        code: Its readable code, which breaks a tie that all three criteria leave.
        priority: The rank the experts set, 1 for the highest; None for a batch without one.
        night: Whether it is a night batch.
        expected: How long it should take her.
    """

    batch: BatchId
    code: BatchCode
    priority: int | None
    night: bool
    expected: dt.timedelta


@dataclass(frozen=True)
class OfferedBatch:
    """An offered annotation batch, as the list shows it and as the recommendation compares it.

    Attributes:
        offer: What the list shows her.
        candidate: What the recommendation reads of the same batch.
    """

    offer: BatchOffer
    candidate: Candidate


@dataclass(frozen=True)
class Recommendation:
    """The batch that PACHA recommends, and the criterion that picked it (UC-01 main.2).

    Attributes:
        batch: The recommended batch.
        criterion: The criterion that the offer names beside the batch.
    """

    batch: BatchId
    criterion: RecommendationCriterion


@dataclass(frozen=True)
class UnfinishedAssignment:
    """A batch assignment that is Issued or Being worked, as the offer's queries read it.

    Attributes:
        assignment: The assignment.
        batch: Its batch.
        holder: The person who works it.
        counted: Whether its take's record arrived among the first that the batch's limit
            allows; False while the record waits, since only the arrival decides (D-370).
    """

    assignment: AssignmentId
    batch: BatchId
    holder: PersonId
    counted: bool


@dataclass(frozen=True, order=True)
class RecommendationRank:
    """Where one batch stands against another; the lower rank comes first in the offer.

    The fields stand in the order of the criteria, and the data class compares them in that
    order (UC-01 main.2, D-414). The code comes last, so that two batches never tie and every
    computer lists them alike.

    Attributes:
        unranked: Whether the experts gave the batch no priority, so a ranked batch comes first.
        priority: The rank the experts set, 1 for the highest; 0 for an unranked batch.
        other_kind: Whether the batch is of the kind she does not answer best, once one is known.
        expected: How long the batch should take her.
        code: The batch's readable code.
    """

    unranked: bool
    priority: int
    other_kind: bool
    expected: dt.timedelta
    code: BatchCode


def recommendation_rank(candidate: Candidate, *, best_night: bool | None) -> RecommendationRank:
    """Rank a batch for the order of the offer and for the pick of the recommended one.

    The list and the recommendation both read this rank, so the recommended batch is always
    first (D-1114).

    Args:
        candidate: The batch as the recommendation compares it.
        best_night: The kind she answers best, True for night and False for day, or None while
            no kind is known to be her best.

    Returns:
        The batch's rank.
    """
    return RecommendationRank(
        unranked=candidate.priority is None,
        priority=candidate.priority or 0,
        other_kind=best_night is not None and candidate.night is not best_night,
        expected=candidate.expected,
        code=candidate.code,
    )


def in_recommendation_order(candidates: Iterable[Candidate], scores: KindScores) -> list[Candidate]:
    """Put the offered batches in the order of the recommendation, the recommended one first.

    Batches come by priority, rank 1 before rank 2 and an unranked batch after every ranked one,
    then by the kind she answers best, once known, then by the shorter time, then by code.

    Args:
        candidates: The offered batches.
        scores: How well she answers day and night sequences.

    Returns:
        The batches in that order.
    """
    best_night = scores.best_kind_is_night()
    return sorted(candidates, key=lambda each: recommendation_rank(each, best_night=best_night))


def recommend(candidates: Sequence[Candidate], scores: KindScores) -> Recommendation | None:
    """Pick the batch that PACHA recommends, and the criterion that picked it.

    The criteria apply in order: the highest priority, then the kind she answers best, then the
    shortest expected time (UC-01 main.2, D-414). The pick is the first batch of the order of the
    offer, and the criterion named is the one that sets it apart from the second. A tie after all
    three goes to the first code, and the shortest time names it, since the pick takes her no
    longer than the others.

    Example: two batches of the same priority, while she has too few answers on Final fields,
    leave the shortest time to decide: 20 minutes beats 1 hour 5 minutes.

    Args:
        candidates: The offered batches that match her filter.
        scores: How well she answers day and night sequences.

    Returns:
        The recommended batch and its criterion, or None when nothing is offered.
    """
    if not candidates:
        return None
    ordered = in_recommendation_order(candidates, scores)
    best_night = scores.best_kind_is_night()
    first, *others = [recommendation_rank(each, best_night=best_night) for each in ordered]
    criterion = RecommendationCriterion.SHORTEST_TIME
    if others:
        second = others[0]
        if (first.unranked, first.priority) != (second.unranked, second.priority):
            criterion = RecommendationCriterion.HIGHEST_PRIORITY
        elif first.other_kind is not second.other_kind:
            criterion = RecommendationCriterion.BEST_KIND
    return Recommendation(ordered[0].batch, criterion)
