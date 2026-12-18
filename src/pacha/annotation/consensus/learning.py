"""How a calibration learns each person's reliability from the answers that experts checked.

A reliability starts at its role's average in the organisation and moves toward the person's
record, the share of her checked answers that were right, as far as her checked answers allow
(D-714). The number used is her right answers plus K times the average, divided by her checked
answers plus K: K acts as K imaginary answers at the average, the strength of the pull (D-722).
For example, 9 right of 10 random checks, pulled toward 0.81 with K = 20, gives
(9 + 20 x 0.81) / (10 + 20) = 0.84.

Each person keeps two scores, one for easy fields from the random checks and one for hard fields
from the escalated checks, each pulled toward its own average, and the two mix by her share of
each kind of work (D-738). With 400 easy fields and 40 hard ones, an easy score of 0.84 and a
hard score of 0.71 mix to 400/440 x 0.84 + 40/440 x 0.71 = 0.83. The mix then stays inside its
role's range, and a value beyond a bound is held at the bound and marked (D-708).

K is estimated once for annotators and once for experts, a specialist pooled with the experts,
from how much the people of the role differ (D-722). The functions here are pure: they read
counts and return numbers, so every computer that reads the same counts learns the same values
(TC-12).
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.shared_kernel.identifiers import PersonId

MIN_SPREAD: Final = 0.02
"""The smallest spread of the people's true reliabilities that the estimate of K accepts.

The pull carries a safety margin that keeps it from ever becoming total (D-722): when the
people of a role seem not to differ at all, the spread stays at two points of reliability. K then
stays finite, so every checked answer still moves its author, by at least 1 / (n + K) of the way.
The decision names a weak prior on the spread and no figure, so the code takes 0.02, which a
later decision may change in this one place.
"""

MIN_STRENGTH: Final = 1.0
"""The weakest pull: one imaginary answer at the role's average.

The estimate of K falls under 1 only when the people differ by more than the binomial spread
allows, so the floor keeps a person with one checked answer off the bound of her range.
"""

FLAG_LEVEL: Final = 0.05
"""The chance under which an annotator's agreement with the experts is flagged (D-960)."""


@dataclass(frozen=True)
class Tally:
    """Checked answers and how many of them were right.

    Attributes:
        right: The answers that agreed with the Final value of a field an expert confirmed.
        checked: Every answer that an expert checked, right or wrong.
    """

    right: int
    checked: int

    def __post_init__(self) -> None:
        """Refuse a negative count and more right answers than checked ones.

        Raises:
            ValueError: When a count is negative or right exceeds checked.
        """
        if not 0 <= self.right <= self.checked:
            message = f"{self.right} right of {self.checked} checked is no tally"
            raise ValueError(message)

    def __add__(self, other: "Tally") -> "Tally":
        """Add two tallies, such as a person's easy and hard checks.

        Args:
            other: The other tally.

        Returns:
            The sums of right and checked answers.
        """
        return Tally(self.right + other.right, self.checked + other.checked)

    def pulled(self, average: float, strength: float) -> float:
        """Pull the share of right answers toward an average with K imaginary answers.

        Args:
            average: The role's average, which the imaginary answers carry.
            strength: K, the number of imaginary answers; positive.

        Returns:
            (right + K x average) / (checked + K): the average itself with no checked answer.
        """
        return (self.right + strength * average) / (self.checked + strength)


NO_CHECKS: Final = Tally(0, 0)
"""The tally of a person or a role with no checked answer."""


@dataclass(frozen=True)
class CellRecord:
    """A person's record on one species group or one field, split by the kind of field.

    Attributes:
        easy: Her answers on fields that experts checked at random (D-721).
        hard: Her answers on fields that reached the experts by escalation (D-738).
        easy_fields: The easy fields of this group or field that she answered.
        hard_fields: The hard fields of this group or field that she answered.
    """

    easy: Tally = NO_CHECKS
    hard: Tally = NO_CHECKS
    easy_fields: int = 0
    hard_fields: int = 0

    @property
    def total(self) -> Tally:
        """Her checked answers of both kinds together, which her record on the screen shows."""
        return self.easy + self.hard

    def __add__(self, other: "CellRecord") -> "CellRecord":
        """Add two records, such as her answers on two fields of one species group.

        Args:
            other: The other record.

        Returns:
            The sums of each tally and each count of fields.
        """
        return CellRecord(
            self.easy + other.easy,
            self.hard + other.hard,
            self.easy_fields + other.easy_fields,
            self.hard_fields + other.hard_fields,
        )

    def easy_share(self) -> float:
        """Give the share of her work that easy fields took, which weighs her easy score (D-738).

        She worked at least every field that an expert checked of hers, so a count of fields
        that falls under the checked answers of its kind is raised to them. With no field of
        either kind, the two kinds weigh the same.

        Returns:
            Easy fields divided by all her fields of this group or field.
        """
        easy = max(self.easy_fields, self.easy.checked)
        hard = max(self.hard_fields, self.hard.checked)
        if easy + hard == 0:
            return 0.5
        return easy / (easy + hard)


@dataclass(frozen=True)
class RoleRange:
    """The range inside which a learned reliability of a role stays (D-700, D-708).

    Attributes:
        low: The lowest reliability: above one half, so an answer never counts against its value.
        high: The highest: under 1, so no single answer outweighs any number of others.
    """

    low: float
    high: float

    def hold(self, value: float) -> tuple[float, bool]:
        """Hold a value inside the range and say whether a bound held it.

        Args:
            value: The learned value.

        Returns:
            The value or the bound it passed, and True only when it lay beyond a bound; a value
            equal to a bound stays unmarked.
        """
        if value > self.high:
            return self.high, True
        if value < self.low:
            return self.low, True
        return value, False


RANGES: Final[Mapping[PeerGroup, RoleRange]] = MappingProxyType(
    {PeerGroup.ANNOTATORS: RoleRange(0.51, 0.99), PeerGroup.EXPERTS: RoleRange(0.51, 0.995)}
)
"""Each role's range: 0.51 to 0.99 for an annotator, 0.51 to 0.995 for an expert or a
specialist (D-708, UC-47 E4)."""


@dataclass(frozen=True)
class Pull:
    """One role's averages and the strength of its pull, which a calibration keeps (A123).

    Attributes:
        average: The share of right answers over every checked answer of the role.
        easy_average: The same over the random checks, toward which easy scores move.
        hard_average: The same over the escalated checks, toward which hard scores move.
        strength: K, the imaginary answers at the average that each score starts from.
    """

    average: float
    easy_average: float
    hard_average: float
    strength: float


@dataclass(frozen=True)
class Learned:
    """One person's learned reliability on one species group or one field.

    Attributes:
        value: The reliability that the rule uses, inside the role's range.
        easy_score: Her score on easy fields, pulled toward the role's easy average.
        hard_score: Her score on hard fields, pulled toward the role's hard average.
        at_bound: Whether the mix lay beyond a bound of the range and the bound holds it (D-708).
    """

    value: float
    easy_score: float
    hard_score: float
    at_bound: bool


def role_pull(people: Iterable[CellRecord], starting: float) -> Pull:
    """Learn a role's averages and the strength of its pull from its people's checked answers.

    Each average is the share of right answers over every checked answer of its kind, and the
    rule's starting value of the role before any check (D-722). K comes from the spread of the
    people's records around the average, net of the spread that chance alone gives (the method
    of moments of the beta-binomial model, Efron and Morris 1975):

    - spread² = (Σ n_i (p_i - p)² - p(1 - p)(m - 1)) / (N - Σ n_i² / N), over the m people with
      a checked answer, N of them in all;
    - K = p(1 - p) / spread² - 1, with the spread held at MIN_SPREAD or more and K at
      MIN_STRENGTH or more.

    Args:
        people: Each person's record on every group and field together.
        starting: The role's starting reliability in the rule in force (UC-37).

    Returns:
        The role's pull.
    """
    records = [person for person in people if person.total.checked > 0]
    easy = sum((person.easy for person in records), NO_CHECKS)
    hard = sum((person.hard for person in records), NO_CHECKS)
    every = easy + hard
    average = _share(every, starting)
    return Pull(
        average=average,
        easy_average=_share(easy, starting),
        hard_average=_share(hard, starting),
        strength=_strength([person.total for person in records], average),
    )


def learn(record: CellRecord, pull: Pull, bounds: RoleRange) -> Learned:
    """Learn one person's reliability on one species group or one field (D-714, D-722, D-738).

    Args:
        record: Her checked answers and her fields of both kinds.
        pull: Her role's averages and strength.
        bounds: Her role's range.

    Returns:
        Her two scores, their mix by her share of each kind of work, and the bound's mark.
    """
    easy_score = record.easy.pulled(pull.easy_average, pull.strength)
    hard_score = record.hard.pulled(pull.hard_average, pull.strength)
    share = record.easy_share()
    value, at_bound = bounds.hold(share * easy_score + (1 - share) * hard_score)
    return Learned(value, easy_score, hard_score, at_bound)


def flagged_annotators(
    records: Mapping[PersonId, Tally], level: float = FLAG_LEVEL
) -> frozenset[PersonId]:
    """Flag the annotators who agree with the experts more often than chance explains (D-960).

    Each annotator's right answers are tested against the share of the other annotators: the
    chance of as many right answers or more, at the others' share, is the binomial tail. Under
    the level, chance explains her agreement badly, and the calibration flags her. A flag weighs
    nothing in the vote. For example, 39 right of 40 against the others' 78% has a chance near
    0.0002, and she is flagged; 34 of 40 has a chance near 0.27, and she is not.

    Args:
        records: Each annotator's checked answers.
        level: The chance under which an annotator is flagged.

    Returns:
        The flagged annotators; nobody when fewer than two annotators have a checked answer.
    """
    checked = {person: tally for person, tally in records.items() if tally.checked > 0}
    everyone = sum(checked.values(), NO_CHECKS)
    flagged: set[PersonId] = set()
    for person, tally in checked.items():
        others = Tally(everyone.right - tally.right, everyone.checked - tally.checked)
        if others.checked == 0:
            continue
        if _upper_tail(tally, others.right / others.checked) < level:
            flagged.add(person)
    return frozenset(flagged)


def _share(tally: Tally, starting: float) -> float:
    # A role with no checked answer of a kind keeps the rule's starting value (D-722).
    return starting if tally.checked == 0 else tally.right / tally.checked


def _strength(records: list[Tally], average: float) -> float:
    variance = average * (1 - average)
    total = sum(record.checked for record in records)
    # One person, or nobody, shows no spread between people, so the safety margin alone sets
    # the pull (D-722).
    spread = MIN_SPREAD**2
    effective = total - sum(record.checked**2 for record in records) / total if total else 0.0
    if len(records) > 1 and effective > 0:
        between = sum(
            record.checked * (record.right / record.checked - average) ** 2 for record in records
        )
        spread = max(spread, (between - variance * (len(records) - 1)) / effective)
    return max(MIN_STRENGTH, variance / spread - 1)


def _upper_tail(tally: Tally, share: float) -> float:
    # The exact binomial chance of tally.right right answers or more in tally.checked, so the
    # flag never depends on a normal approximation of a small count.
    return math.fsum(
        math.comb(tally.checked, right) * share**right * (1 - share) ** (tally.checked - right)
        for right in range(tally.right, tally.checked + 1)
    )
