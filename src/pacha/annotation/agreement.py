"""Krippendorff's alpha, its 95% interval and its mark, for one field of a scope (UC-09).

A coordinator measures how much annotators agree on the sequences they worked in common. Each
sequence of the scope holds units, one for each field row, and each unit holds the values that the
people gave. Alpha corrects the agreement for chance: 1 is perfect agreement and 0 is what
chance alone gives (D-350). The functions here read no file, so a test checks each rule on a few
numbers.

The coincidence matrix and the three distances follow Krippendorff's definition of alpha: nominal
values differ by 1, ordinal values by the share of answers between them, and ratio values by the
square of their difference over their sum. The interval re-picks whole sequences 1,000 times, so the
animals and fields of one sequence stay together (D-366, D-795).
"""

import hashlib
import math
import random
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import LineChance
from pacha.shared_kernel.enumerations import AgreementMark, LevelOfMeasurement, NoAlphaReason
from pacha.shared_kernel.identifiers import SequenceId

RELIABLE_LINE: Final = 0.800
"""Krippendorff's customary minimum for relying on the labels (UC-09 rules, D-795)."""

TENTATIVE_LINE: Final = 0.667
"""The line above which Krippendorff allows tentative conclusions (UC-09 rules, D-795)."""

LINES: Final = (RELIABLE_LINE, TENTATIVE_LINE)
"""The lines whose chance of being passed the detail shows (UC-09 rules, D-795)."""

REFERENCE_OVERLAP: Final = 0.875
"""The overlap of hand-drawn boxes with boxes fitted to experts' outlines, 0.87 to 0.88 (D-705)."""

RESAMPLES: Final = 1000
"""How many times the interval re-picks the scope's sequences (UC-09 rules, D-366)."""

_BOUNDS: Final = (0.025, 0.975)
"""The quantiles that bound a 95% interval."""

_Z_ONE_SIDED_95: Final = 1.645
"""The normal deviate for a 5% chance of accepting a too-low alpha."""

_MIN_DEFINED_RESAMPLES: Final = 100
"""The fewest re-picked sets that must give an alpha before the interval means anything."""

Pair = tuple[Hashable, Hashable]
"""An ordered pair of values that two people gave on one unit."""


@dataclass(frozen=True, slots=True)
class Unit:
    """What the people who answered one field row gave, one value for each person.

    Attributes:
        sequence: The sequence that holds the row, which a re-pick keeps whole.
        values: The value of each person who answered with one; an unknown is no answer and stays
            out (UC-09 step 2).
    """

    sequence: SequenceId
    values: tuple[Hashable, ...]


@dataclass(frozen=True, slots=True)
class Figure:  # pylint: disable=too-many-instance-attributes  # One figure of the report.
    """The agreement on one field, or on one value of a field.

    Attributes:
        alpha: Krippendorff's alpha, or None when it is undefined.
        low: The lower end of the 95% interval, or None when the sample is too small.
        high: The upper end, or None on the same terms.
        raw_agreement: The share of paired answers that agree.
        chance_below: For each line, the share of re-picked sets whose alpha fell below it.
        mark: What the lower end allows to conclude, or None with no interval.
        reason: Why alpha is undefined, or None.
        several: How many sequences hold a unit that more than one person answered.
        single: How many sequences hold only units with one answer.
    """

    alpha: float | None
    low: float | None
    high: float | None
    raw_agreement: float
    chance_below: tuple[LineChance, ...]
    mark: AgreementMark | None
    reason: NoAlphaReason | None
    several: int
    single: int


def coincidences(units: Iterable[Unit]) -> dict[SequenceId, dict[Pair, float]]:
    """Count, for each sequence, how often two values meet in a unit (Krippendorff's matrix).

    A unit of m answers gives each ordered pair of its answers the weight 1/(m-1), so a unit that
    three people answered weighs as much as the pairs it holds. A unit of one answer pairs with
    nothing and leaves no trace.

    Args:
        units: The units of the field.

    Returns:
        The weight of each ordered pair, by sequence; a sequence with no pairable unit is absent.
    """
    found: dict[SequenceId, dict[Pair, float]] = {}
    for unit in units:
        count = len(unit.values)
        if count < 2:  # noqa: PLR2004  # One answer pairs with nothing.
            continue
        weight = 1.0 / (count - 1)
        matrix = found.setdefault(unit.sequence, defaultdict(float))
        for first, one in enumerate(unit.values):
            for second, other in enumerate(unit.values):
                if first != second:
                    matrix[(one, other)] += weight
    return found


def _marginals(pairs: Mapping[Pair, float]) -> dict[Hashable, float]:
    totals: dict[Hashable, float] = defaultdict(float)
    for (value, _), weight in pairs.items():
        totals[value] += weight
    return totals


def _number(value: Hashable) -> float:
    """Read a ratio or ordinal value as a number; the reads give no other kind at these levels."""
    if not isinstance(value, int | float):
        message = f"a value at an ordinal or ratio level is a number, not {value!r}"
        raise TypeError(message)
    return float(value)


def _distance(
    level: LevelOfMeasurement, totals: Mapping[Hashable, float]
) -> Callable[[Hashable, Hashable], float]:
    """Give the squared distance between two values at a level of measurement."""
    if level is LevelOfMeasurement.NOMINAL:
        return lambda one, other: float(one != other)
    if level is LevelOfMeasurement.RATIO:

        def ratio(one: Hashable, other: Hashable) -> float:
            first, second = _number(one), _number(other)
            return 0.0 if first == second else ((first - second) / (first + second)) ** 2

        return ratio

    def between(one: Hashable, other: Hashable) -> float:
        low, high = sorted((_number(one), _number(other)))
        inside = math.fsum(w for each, w in totals.items() if low <= _number(each) <= high)
        return (inside - (totals[one] + totals[other]) / 2) ** 2

    return between


def alpha_of(pairs: Mapping[Pair, float], level: LevelOfMeasurement) -> float | None:
    """Compute Krippendorff's alpha from a coincidence matrix.

    Args:
        pairs: The weight of each ordered pair of values.
        level: The field's level of measurement.

    Returns:
        1 minus the observed over the expected disagreement, or None when fewer than two answers
        pair or every answer gives one value, since chance then explains everything.
    """
    totals = _marginals(pairs)
    total = math.fsum(totals.values())
    if total <= 1.0:
        return None
    distance = _distance(level, totals)
    observed = math.fsum(weight * distance(one, other) for (one, other), weight in pairs.items())
    expected = math.fsum(
        totals[one] * totals[other] * distance(one, other) for one in totals for other in totals
    ) / (total - 1.0)
    return None if expected == 0.0 else 1.0 - observed / expected


def raw_agreement_of(pairs: Mapping[Pair, float]) -> float:
    """Give the share of paired answers that agree, which is the percent agreement before chance.

    Args:
        pairs: The weight of each ordered pair of values.

    Returns:
        The weight of the pairs of equal values over the whole weight; 0 with no pair.
    """
    whole = math.fsum(pairs.values())
    return 0.0 if whole == 0.0 else math.fsum(w for (a, b), w in pairs.items() if a == b) / whole


def seed_of(*parts: str) -> int:
    """Make the seed of a re-pick from the names of what it measures, so a run repeats exactly.

    Args:
        parts: The texts that name the measure, such as a field and the sequences of its scope.

    Returns:
        A number that depends on every part and on their order.
    """
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big")


def resampled_alphas(
    by_sequence: Mapping[SequenceId, Mapping[Pair, float]], level: LevelOfMeasurement, seed: int
) -> list[float]:
    """Re-pick the sequences with replacement and compute alpha on each picked set.

    Args:
        by_sequence: The coincidence weights of each sequence.
        level: The field's level of measurement.
        seed: The seed of the picks.

    Returns:
        The alphas that are defined, from the least to the greatest.
    """
    names = sorted(by_sequence)
    # The seeded draw only picks sequences to re-pick and guards no secret, so a repeatable
    # generator is the point (D-366).
    picks = random.Random(seed)  # noqa: S311  # nosec B311  # A repeatable pick, not a secret.
    found = []
    for _ in range(RESAMPLES):
        merged: dict[Pair, float] = defaultdict(float)
        for name in picks.choices(names, k=len(names)):
            for pair, weight in by_sequence[name].items():
                merged[pair] += weight
        alpha = alpha_of(merged, level)
        if alpha is not None:
            found.append(alpha)
    return sorted(found)


def interval_of(alphas: Sequence[float]) -> tuple[float, float] | None:
    """Read the 95% interval off the sorted alphas of the re-picked sets.

    Args:
        alphas: The defined alphas, sorted.

    Returns:
        The 2.5th and the 97.5th percentile, or None when too few re-picks gave an alpha.
    """
    if len(alphas) < _MIN_DEFINED_RESAMPLES:
        return None
    low, high = (alphas[round(share * (len(alphas) - 1))] for share in _BOUNDS)
    return low, high


def mark_of(low: float) -> AgreementMark:
    """Give the mark that the lower end of the interval earns (UC-09 rules, D-795).

    Args:
        low: The lower end of the 95% interval.

    Returns:
        «Se puede confiar» from 0.800, «Conclusiones tentativas» from 0.667, «No alcanza» below.
    """
    if low >= RELIABLE_LINE:
        return AgreementMark.CAN_BE_TRUSTED
    if low >= TENTATIVE_LINE:
        return AgreementMark.TENTATIVE_CONCLUSIONS
    return AgreementMark.NOT_ENOUGH


def sequences_needed(smallest_share: float, observers: int) -> float:
    """Give the sequences that Krippendorff's guidance asks for before an alpha of 0.800 is safe.

    The guidance sets the smallest sample from the least frequent value's share p, the number of
    observers m and the lowest alpha accepted: z^2 (1 + a)(3 - a) / (4 m (1 - a) p (1 - p)), with
    z for a 5% chance of accepting a too-low alpha and a at the reliable line. The rarer a value,
    the more sequences it asks for (UC-09 rules, D-795).

    Args:
        smallest_share: The share of the least frequent value among the values given.
        observers: How many people answered, at least two.

    Returns:
        The number of sequences, or infinity when a value never occurs or always occurs.
    """
    spread = smallest_share * (1.0 - smallest_share)
    if spread <= 0.0:
        return math.inf
    line = RELIABLE_LINE
    return (
        _Z_ONE_SIDED_95**2
        * (1.0 + line)
        * (3.0 - line)
        / (4.0 * max(observers, 2) * (1.0 - line) * spread)
    )


def chance_below_lines(picked: Sequence[float]) -> tuple[LineChance, ...]:
    """Give, for each line, the share of the re-picked sets whose alpha fell below it (D-795).

    A set whose alpha equals the line has not fallen below it, so the line itself counts as passed.

    Args:
        picked: The alphas of the re-picked sets.

    Returns:
        One entry for each line; none when no re-pick gave an alpha.
    """
    if not picked:
        return ()
    return tuple(
        LineChance(line=line, chance_below=sum(1 for each in picked if each < line) / len(picked))
        for line in LINES
    )


def figure_of(  # pylint: disable=too-many-locals  # One measure: alpha, interval and mark.
    units: Sequence[Unit], level: LevelOfMeasurement, *, seed_name: str, smallest_share: float
) -> Figure:
    """Measure the agreement on one field, or on one value, over its units.

    Args:
        units: The units of the field over the scope's sequences.
        level: The level of measurement that sets the distance between two values.
        seed_name: The text that names this measure, for the seed of the re-picks.
        smallest_share: The share of the least frequent value among the values given.

    Returns:
        Alpha, its interval and mark, the raw agreement and the counts of sequences; with the
        reason when alpha is undefined, and no interval below the guidance's minimum sample.
    """
    by_sequence = coincidences(units)
    pairs: dict[Pair, float] = defaultdict(float)
    for matrix in by_sequence.values():
        for pair, weight in matrix.items():
            pairs[pair] += weight
    alpha = alpha_of(pairs, level)
    answered = {unit.sequence for unit in units}
    several = len(by_sequence)
    single = len(answered) - several
    raw = raw_agreement_of(pairs)
    if alpha is None:
        reason = (
            NoAlphaReason.NO_SEQUENCE_WITH_TWO_PEOPLE
            if not by_sequence
            else NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE
        )
        return Figure(
            alpha=None,
            low=None,
            high=None,
            raw_agreement=raw,
            chance_below=(),
            mark=None,
            reason=reason,
            several=several,
            single=single,
        )
    observers = max(len(unit.values) for unit in units)
    if several < sequences_needed(smallest_share, observers):
        return Figure(
            alpha=alpha,
            low=None,
            high=None,
            raw_agreement=raw,
            chance_below=(),
            mark=None,
            reason=None,
            several=several,
            single=single,
        )
    picked = resampled_alphas(
        by_sequence, level, seed_of(seed_name, *sorted(str(each) for each in by_sequence))
    )
    bounds = interval_of(picked)
    chance = chance_below_lines(picked)
    if bounds is None:
        return Figure(
            alpha=alpha,
            low=None,
            high=None,
            raw_agreement=raw,
            chance_below=chance,
            mark=None,
            reason=None,
            several=several,
            single=single,
        )
    return Figure(
        alpha=alpha,
        low=bounds[0],
        high=bounds[1],
        raw_agreement=raw,
        chance_below=chance,
        mark=mark_of(bounds[0]),
        reason=None,
        several=several,
        single=single,
    )
