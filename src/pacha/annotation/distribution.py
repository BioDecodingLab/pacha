"""The rules behind what a coordinator reads when she gives batches to people (UC-07, UC-52 V8).

The functions here are pure: they take the figures that the queries read from Annotation's file
and return what the screens show. The notice of a silent assignment, the suggestion to keep or
discard a person's answers, the answers that a coordinator may read, and the people that a batch
may still take each have one rule here. The rules stay apart from the reads that feed them, so a
change of policy touches one place and no query (C15 of D-1066).
"""

import datetime as dt
import math
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.offers import median_time
from pacha.shared_kernel.enumerations import AnswerKind, DiscardSuggestion
from pacha.shared_kernel.identifiers import FieldValueId, PersonId

Z_AT_5_PERCENT: Final = 1.6448536269514722
"""The one-sided limit of a test at 5%: a z-score below its negative is a difference that chance
explains in under 5% of cases (D-549, D-967)."""

AnswerKey = tuple[AnswerKind, tuple[FieldValueId, ...], float | None]
"""What an answer says: its kind, the identifiers of its values in order, and its number."""


@dataclass(frozen=True)
class Tally:
    """How many answers matched the leading answer out of those compared.

    Attributes:
        hits: The answers that match the leading answer of the others.
        total: The answers compared.
    """

    hits: int
    total: int

    @property
    def share(self) -> float | None:
        """The share of matches, or None when nothing was compared."""
        return None if self.total == 0 else self.hits / self.total


def _z(person: Tally, others: Tally) -> float:
    """Give how many standard errors the person's match share lies above the others' share.

    The test pools both groups, since under chance both share one rate (two-proportion z test).
    Equal groups with no variation give 0, which no test at 5% calls a difference.
    """
    pooled = (person.hits + others.hits) / (person.total + others.total)
    spread = pooled * (1 - pooled) * (1 / person.total + 1 / others.total)
    if spread == 0:
        return 0.0
    return ((person.hits / person.total) - (others.hits / others.total)) / math.sqrt(spread)


def suggestion_for(person: Tally, others: Tally) -> DiscardSuggestion:
    """Suggest whether to keep or discard the person's answers on one field (D-549, D-967).

    PACHA suggests discarding the field when the person's match share lies below the others' by
    more than chance explains, by a one-sided test at 5%. It says it cannot judge yet when the
    others answered too few, which is the case where the test finds no difference even if the
    person matched none of them.

    Example: a person who matches 29 of 50 answers, beside others who match 92 of 100, lies 5.0
    standard errors below them, so PACHA suggests discarding. Against others who match 1 of 1,
    a person with 1 answer of her own gives at most 1.4 errors below even with no match, so
    PACHA cannot judge yet.

    Args:
        person: Her matches of her own answers with the others' leading answer.
        others: The matches of each other person's answer with the leading answer of the rest.

    Returns:
        Keep, discard, or cannot judge yet.
    """
    if person.total == 0 or others.total == 0:
        return DiscardSuggestion.CANNOT_JUDGE_YET
    if _z(Tally(0, person.total), others) > -Z_AT_5_PERCENT:
        return DiscardSuggestion.CANNOT_JUDGE_YET
    if _z(person, others) < -Z_AT_5_PERCENT:
        return DiscardSuggestion.DISCARD
    return DiscardSuggestion.KEEP


def leading_answer(votes: Iterable[AnswerKey]) -> AnswerKey | None:
    """Give the answer that most people gave, or None when none leads alone.

    Args:
        votes: One answer for each person.

    Returns:
        The answer with strictly more votes than every other, or None for no vote or a tie.
    """
    ranked = Counter(votes).most_common(2)
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return None
    return ranked[0][0]


def silent_since(
    last_answer_at: dt.datetime | None,
    issued_at: dt.datetime,
    now: dt.datetime,
    notice_days: int,
) -> dt.date | None:
    """Give the day since which an assignment has had no answer, once the notice's days passed.

    The days count from the last answer, or from the day the assignment was issued when its
    person has not answered (UC-07 V6). An assignment is silent from the notice's last day on.

    Example: an assignment issued on 28 September with no answer is silent on 12 October, 14
    days later, and gives the date 28 September.

    Args:
        last_answer_at: When its person last answered, or None.
        issued_at: When the assignment was issued.
        now: The trusted time.
        notice_days: The days of the notice in force (UC-07 V7).

    Returns:
        The day of the last answer or of the issue, or None while the days have not passed.
    """
    since = issued_at if last_answer_at is None else last_answer_at
    if now - since < dt.timedelta(days=notice_days):
        return None
    return since.astimezone(dt.UTC).date()


def time_per_answer(sequence_times: Iterable[tuple[dt.timedelta, int]]) -> dt.timedelta:
    """Give the median time that one answer takes, from how long each answered sequence took.

    The answers that a person gave together on a sequence share its time on her screen (D-414), so
    each of them took the sequence's time divided by their number. A batch needs answers, not
    sequence screens, so the minutes still needed multiply this time by the answers still needed.

    Example: Ana answered the species and the count of a sequence in 44 seconds, 22 seconds for
    each answer, and Bea answered the species of another in 30 seconds. The three answers took 22,
    22 and 30 seconds, so the median is 22 seconds.

    Args:
        sequence_times: For each person and sequence, the time on her screen and the answers she
            gave on it.

    Returns:
        The median time of one answer; zero when no answer was timed, since no figure exists to
        promise one.
    """
    each_answer = [taken // answers for taken, answers in sequence_times for _ in range(answers)]
    return median_time((), each_answer)


def answered_within(answered_at: dt.datetime | None, now: dt.datetime, notice_days: int) -> bool:
    """Tell whether the person answered inside the days of the notice (UC-07 V1.1).

    Args:
        answered_at: When she last answered, or None.
        now: The trusted time.
        notice_days: The days of the notice in force.

    Returns:
        True when she answered less than the days ago.
    """
    return answered_at is not None and now - answered_at < dt.timedelta(days=notice_days)


def readable(
    *,
    own: bool,
    final: bool,
    shown_by_her: bool,
    is_expert: bool,
    still_to_answer: bool,
) -> bool:
    """Tell whether a coordinator reads one person's answer on a field.

    An answer on a Final field is open to her. Another answer stays hidden while she holds the
    expert role, since she would review it blind (D-744), and while the sequence is still hers to
    answer in a batch she holds, since her own answer must stay independent (D-1018). She lifts
    either hiding one field at a time by showing the answers on purpose (UC-52 step 4).

    Args:
        own: The answer is the coordinator's own.
        final: The field is Final.
        shown_by_her: She showed the answers of the field on purpose.
        is_expert: She holds the expert role.
        still_to_answer: She holds a batch with a field of the sequence still waiting for her.

    Returns:
        True when she may read the answer.
    """
    if own or final or shown_by_her:
        return True
    return not (is_expert or still_to_answer)


def people_allowed(answered: Collection[Collection[PersonId]], more: Iterable[int]) -> int:
    """Give how many people the neediest field takes if everyone agrees (D-541, D-901).

    A field takes the people who already answered it and the further agreeing answers that its
    vote still needs. The batch takes as many people as its neediest field takes.

    Example: a field that two people answered and that needs one more agreeing answer takes 3.

    Args:
        answered: The people who answered each open field, in the order of ``more``.
        more: The further agreeing people that each open field takes.

    Returns:
        The people the batch may have; 0 when no field is open.
    """
    return max(
        (len(people) + extra for people, extra in zip(answered, more, strict=True)), default=0
    )


def match_tallies(
    votes: Mapping[PersonId, AnswerKey], person: PersonId
) -> tuple[int, int, int, int]:
    """Count how the person's answer and each other answer match the leading answer of the rest.

    The person's answer is compared with the leading answer of the others. Each other answer is
    compared with the leading answer of everyone else but herself and the person, which is how
    often the others match each other (UC-07 V1.1, D-550).

    Example: Ana answers tapir, Bea tapir, Cal deer. For Cal as the person, her deer meets the
    leading tapir (miss), and Ana and Bea have only one other answer each, so Ana's tapir meets
    Bea's tapir (hit) and Bea's meets Ana's (hit).

    Args:
        votes: The answers on one field of one sequence, by person.
        person: The person under review.

    Returns:
        Her hits, her answers compared, the others' hits and the others' answers compared; a
        count of 0 for each side that has nothing to compare.
    """
    others = {who: key for who, key in votes.items() if who != person}
    if person not in votes:
        return 0, 0, 0, 0
    lead = leading_answer(others.values())
    hers = (0, 0) if lead is None else (int(votes[person] == lead), 1)
    hits = total = 0
    for who, key in others.items():
        rest = leading_answer(k for other, k in others.items() if other != who)
        if rest is not None:
            hits += int(key == rest)
            total += 1
    return hers[0], hers[1], hits, total
