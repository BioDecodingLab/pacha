"""The figures of the validation report, each a share over sequences with its 95% interval.

A sequence's fields share their media and their annotators, so they are no separate evidence. The
margin of every figure therefore counts sequences: PACHA picks as many sequences as it has, with
replacement, 1,000 times, and reads the interval off the shares of the picked sets (D-740).

Picking sequences one by one is not needed. Two sequences that hold the same number of right
items out of the same number are alike, so one pick of the whole set draws how many times each
kind of sequence appears. The distribution of the shares stays the same, and a figure over
100,000 sequences takes milliseconds.

Example: the rule is right on 399 of 412 sequences, 96.8%. The picked sets give shares from about
95.1% to 98.5% once the lowest and the highest 2.5% are left out.
"""

import random
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from typing import Final

from pacha.annotation.agreement import RESAMPLES, interval_of, seed_of
from pacha.annotation.consensus.audit_models import Label
from pacha.annotation.consensus.taxa import RANKS, Lineage, SpeciesList, Taxon, reaches
from pacha.shared_kernel.dtos import IntervalMeasure
from pacha.shared_kernel.enumerations import AnswerKind, TaxonRank
from pacha.shared_kernel.identifiers import PersonId, SequenceId

VALIDATION_SIZE: Final = 1000
"""The sequences that validating the rule needs (D-272)."""

SURE: Final = 0.95
"""How sure a method declares the fields whose share right tells whether its confidence fits."""

_EXPECTED_ERROR: Final = 0.05
"""The experts' error at which the experts' check states its precision (D-743)."""

_STANDARD_ERRORS: Final = 1.96
"""The standard errors on each side of a share that hold 95% of its samples."""

type Score = tuple[int, int]
"""How many items of one sequence were right, and how many it holds."""


def margin_of_error(sequences: int) -> float:
    """Give the margin within which a check of some sequences measures an error near 5%.

    Example: 100 sequences measure it to within 4.3 points, and 460 to within 2.0 (D-743).

    Args:
        sequences: The sequences that the experts check, at least 1.

    Returns:
        The margin on each side, as a share.

    Raises:
        ValueError: The check holds no sequence, so it measures nothing.
    """
    if sequences < 1:
        message = f"an experts' check needs at least 1 sequence, and {sequences} was given"
        raise ValueError(message)
    spread: float = (_EXPECTED_ERROR * (1 - _EXPECTED_ERROR) / sequences) ** 0.5
    return _STANDARD_ERRORS * spread


def share_of(scores: Iterable[Score], name: str) -> IntervalMeasure | None:
    """Give the share of right items over some sequences, with its 95% interval.

    Args:
        scores: The score of each sequence; one that holds no item says nothing.
        name: The name of the figure, which seeds the picks, so each call gives one interval.

    Returns:
        The share with its interval, or None when no sequence holds an item.
    """
    kinds = Counter(score for score in scores if score[1] > 0)
    if not kinds:
        return None
    ordered = sorted(kinds.items())
    # The seeded picks measure a spread and guard no secret, so a repeatable generator is the
    # point (D-366).
    seed = seed_of(name, *(f"{right}/{held}x{count}" for (right, held), count in ordered))
    picks = random.Random(seed)  # noqa: S311  # nosec B311  # A repeatable pick, not a secret.
    shares = sorted(_picked_share(ordered, picks) for _ in range(RESAMPLES))
    interval = interval_of(shares)
    assert interval is not None  # noqa: S101  # nosec B101  # Every pick holds an item.
    return IntervalMeasure(value=_share(ordered), low=interval[0], high=interval[1])


def _picked_share(ordered: list[tuple[Score, int]], picks: random.Random) -> float:
    # The counts of the kinds in one pick follow a multinomial, drawn one kind after another.
    left = waiting = sum(count for _, count in ordered)
    picked: list[tuple[Score, int]] = []
    for score, count in ordered:
        drawn = left if count == waiting else picks.binomialvariate(left, count / waiting)
        picked.append((score, drawn))
        left -= drawn
        waiting -= count
    return _share(picked)


def _share(scored: Iterable[tuple[Score, int]]) -> float:
    right = held = 0
    for (each_right, each_held), count in scored:
        right += each_right * count
        held += each_held * count
    return right / held


def agreement_with_others(
    answers: Mapping[SequenceId, Collection[Mapping[PersonId, Label]]], species: SpeciesList
) -> dict[PersonId, list[Score]]:
    """Compare each expert with the answer that most of the other experts gave (D-742).

    An answer counts at its own rank and at every rank above it, so whoever names Leopardus
    tigrinus gives the genus Leopardus too (D-293). The others share the finest of their answers
    that more than half of them gave in this way. An expert agrees on a sequence when she agrees
    with the shared answer on every field that has one, and two species are compared at the
    coarser of their ranks.

    Example: two experts name Leopardus and Leopardus tigrinus, so they share the genus Leopardus,
    and a third who names Puma concolor disagrees with them. Two who name Leopardus tigrinus and
    Leopardus wiedii share no answer, since neither of them named the genus.

    Args:
        answers: For each sequence, each expert's blind label on each of its fields.
        species: The species that the labels may name; a value outside it agrees only with itself.

    Returns:
        For each expert, 1 or 0 of 1 for each sequence on which she was compared.
    """
    compared: dict[PersonId, list[Score]] = defaultdict(list)
    for fields in answers.values():
        verdicts: dict[PersonId, bool] = {}
        for labels in fields:
            said = {person: _lineage_of(label, species) for person, label in labels.items()}
            for person, hers in said.items():
                shared = _shared_by_most([each for other, each in said.items() if other != person])
                if shared is not None:
                    verdicts[person] = verdicts.get(person, True) and hers.agrees(shared)
        for person, agrees in verdicts.items():
            compared[person].append((int(agrees), 1))
    return dict(compared)


def _lineage_of(label: Label, species: SpeciesList) -> Lineage:
    if isinstance(label, AnswerKind):
        # Not visible and unknown name no taxon, so each stands alone and agrees only with itself.
        return Lineage(TaxonRank.SPECIES, {TaxonRank.SPECIES: Taxon(label.value)})
    return species.lineage_of([label])


def _shared_by_most(said: Collection[Lineage]) -> Lineage | None:
    # Only a taxon that somebody named may be shared, since any two mammals agree at their class.
    shared = [
        named
        for named in said
        if 2 * sum(reaches(each.rank, named.rank) and each.agrees(named) for each in said)
        > len(said)
    ]
    return min(shared, key=lambda named: RANKS.index(named.rank), default=None)
