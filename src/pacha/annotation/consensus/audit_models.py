"""The two statistical models of the audit of the rule: MACE and hierarchical Dawid-Skene.

The audit checks the Final fields of one observation field with two models that read every vote
on that observation field (D-739). Each model learns figures for each person from all the fields
she answered, then estimates how likely each value is to be the true one on each field:

- MACE, Multi-Annotator Competence Estimation, learns how often each person answers from
  knowledge rather than guessing, and which values she gives when she guesses. Its authors
  propose it to find the people whom a crowd can trust (Hovy et al., through the research R8
  behind D-739).
- The hierarchical Dawid-Skene model learns how often each person gives each value when each
  value is the true one: her confusions. A person with few answers on a value borrows the
  confusions of her peers, and the peers borrow their group's accuracy (D-725).

Both models learn by expectation maximisation: they estimate every field, learn each person's
figures from those estimates, and repeat until no estimate moves by more than a millionth. MACE
starts every person at a competence of 0.5 with even guesses, and the hierarchical model starts
from each field's share of votes for each value. Example: under MACE, three annotators who agree
on twelve fields learn a competence of about 0.9, and each field's agreed value ends 99.99% sure.

Every sum over votes or fields adds whole units of 2^-40 as integers, which are exact in any
order, as the vote adds whole millionths of a point (D-1044). A model therefore gives the same
figures whatever the order of the votes and whatever the people's identifiers.

The validation report asks what a model would have decided when a field became Final (D-740). For
it, each model also takes ``deciding`` votes: it estimates their fields by the figures it learned
from the other votes, and learns nothing from them.
"""

import math
import operator
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.enumerations import AnswerKind
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, PersonId

type Label = FieldValueId | AnswerKind
"""What one vote names: a value of the field's list, not visible, or an expert's unknown."""

_UNIT: Final = 2**40
"""The units in 1 of every sum that the models add as integers."""

_MOST_ROUNDS: Final = 200
"""The rounds after which learning stops even if an estimate still moves."""

_STILL: Final = 1e-6
"""The largest move of any estimate between two rounds at which learning stops."""

# One imagined knowing answer and one imagined guess give every person a competence strictly
# between 0 and 1, so no person's figures become certain from a few answers and no logarithm
# meets 0. Each value likewise starts with one imagined guess, Laplace's rule of succession. The
# hierarchical model gives a peer group's accuracy one imagined right and one imagined wrong
# answer.
_IMAGINED_ANSWERS: Final = 1.0

# The hierarchical model counts one imagined field of each value in how often the observation
# field takes it, so a value that no field holds yet keeps a chance on every field.
_IMAGINED_FIELDS: Final = 1.0

# A person's confusions start from her peers' as if she had given two answers on each true
# value, and her peers' confusions start from their group's accuracy in the same way. A person
# with many answers on a value keeps her own record, and one with none takes her peers'.
_PEER_PULL: Final = 2.0


class PeerGroup(StrEnum):
    """The people whose confusions a person borrows in the hierarchical Dawid-Skene model.

    Annotators borrow from annotators, and experts from experts and specialists, as the
    calibration pools them (D-722).
    """

    ANNOTATORS = "annotators"
    EXPERTS = "experts"


@dataclass(frozen=True)
class Voter:
    """One person in one peer group, for whom each model learns its figures.

    A person who answered both as an annotator and as an expert counts as two voters, because the
    vote weighs each answer by the role it kept from its arrival (D-914).

    Attributes:
        person: Who answered.
        peers: The group of the role her answers carried.
    """

    person: PersonId
    peers: PeerGroup


@dataclass(frozen=True)
class Ballot:
    """One vote that the audit counts: one voter's label on one field of a sequence.

    Attributes:
        field: The field of a sequence that she answered.
        voter: Who answered, in the group of her role.
        label: What she answered.
    """

    field: FieldOfASequenceId
    voter: Voter
    label: Label


@dataclass(frozen=True)
class Estimate:
    """The label that a model finds most likely on one field, and how sure the model is.

    Attributes:
        label: The most likely label; of two equally likely, the first by its text.
        probability: How likely the model finds it, from 0 to 1.
    """

    label: Label
    probability: float


@dataclass(frozen=True)
class MaceFit:
    """What MACE learned from the votes of one observation field.

    Attributes:
        competence: How often each voter answers from knowledge rather than guessing.
        estimates: The most likely label of each field that received a vote.
    """

    competence: Mapping[Voter, float]
    estimates: Mapping[FieldOfASequenceId, Estimate]


@dataclass(frozen=True)
class DawidSkeneFit:
    """What the hierarchical Dawid-Skene model learned from the votes of one observation field.

    Attributes:
        confusions: For each voter, how often she gives each label she gave when each label is
            the true one, keyed by the pair (true label, label given).
        estimates: The most likely label of each field that received a vote.
    """

    confusions: Mapping[Voter, Mapping[tuple[Label, Label], float]]
    estimates: Mapping[FieldOfASequenceId, Estimate]


@dataclass(frozen=True)
class _Votes:
    """The ballots of one observation field, with each label as its place in `labels`."""

    labels: tuple[Label, ...]
    by_field: Mapping[FieldOfASequenceId, tuple[tuple[Voter, int], ...]]
    by_voter: Mapping[Voter, tuple[tuple[FieldOfASequenceId, int], ...]]

    @classmethod
    def of(cls, ballots: Iterable[Ballot], more_labels: Iterable[Label] = ()) -> "_Votes":
        """Index the ballots by field and by voter.

        Args:
            ballots: The votes to index, all on one observation field.
            more_labels: Labels that other votes on the observation field name.

        Returns:
            The labels in the order of their text, and each field's and each voter's votes.
        """
        listed = list(ballots)
        # The labels stand in the order of their text, which neither the order of the ballots
        # nor the people's identifiers change.
        labels = tuple(sorted({*more_labels, *(ballot.label for ballot in listed)}, key=str))
        place = {label: index for index, label in enumerate(labels)}
        by_field: defaultdict[FieldOfASequenceId, list[tuple[Voter, int]]] = defaultdict(list)
        by_voter: defaultdict[Voter, list[tuple[FieldOfASequenceId, int]]] = defaultdict(list)
        for ballot in listed:
            by_field[ballot.field].append((ballot.voter, place[ballot.label]))
            by_voter[ballot.voter].append((ballot.field, place[ballot.label]))
        return cls(
            labels,
            {field: tuple(cast) for field, cast in by_field.items()},
            {voter: tuple(cast) for voter, cast in by_voter.items()},
        )

    def beside(self, others: "_Votes") -> "_Votes":
        """Join these votes with the votes on other fields, under one list of labels.

        Args:
            others: The votes on other fields, whose labels stand at the same places.

        Returns:
            The votes of both.
        """
        voters = {**self.by_voter, **others.by_voter}
        return _Votes(
            self.labels,
            {**self.by_field, **others.by_field},
            {
                voter: (*self.by_voter.get(voter, ()), *others.by_voter.get(voter, ()))
                for voter in voters
            },
        )


def mace(ballots: Iterable[Ballot], deciding: Iterable[Ballot] = ()) -> MaceFit:
    """Learn MACE's figures from the votes of one observation field and estimate its fields.

    MACE reads each vote as a knowing answer, which names the true label, or as a guess, which
    names a label from the voter's own habit of guessing. Each field's true label starts equally
    likely among the labels of the observation field.

    Args:
        ballots: Every vote that the model learns from on one observation field.
        deciding: The votes on other fields, which the learned figures decide. A voter who gave
            no other vote decides with the figures that every voter starts from.

    Returns:
        Each learned voter's competence and each field's most likely label.
    """
    votes, decided = _learned_and_decided(ballots, deciding)
    label_count = len(votes.labels)
    # Each voter starts as likely to know as to guess, with even guesses among the L labels, so
    # each vote multiplies the first chance of its own label by L + 1.
    newcomer = _MaceFigures(0.5, {}, 0.0)
    figures = {
        voter: newcomer.covering(cast, label_count) for voter, cast in votes.by_voter.items()
    }
    shares = _mace_shares(votes, figures)
    for _ in range(_MOST_ROUNDS):
        figures = {
            voter: _MaceFigures.learn(cast, shares, figures[voter], label_count)
            for voter, cast in votes.by_voter.items()
        }
        moved = shares
        shares = _mace_shares(votes, figures)
        if _largest_move(moved, shares) <= _STILL:
            break
    deciders = {
        voter: figures.get(voter, newcomer).covering(cast, label_count)
        for voter, cast in decided.by_voter.items()
    }
    return MaceFit(
        competence={voter: learned.competence for voter, learned in figures.items()},
        estimates=_estimates({**shares, **_mace_shares(decided, deciders)}, votes.labels),
    )


def hierarchical_dawid_skene(
    ballots: Iterable[Ballot], deciding: Iterable[Ballot] = ()
) -> DawidSkeneFit:
    """Learn each voter's confusions from the votes of one observation field and estimate them.

    The model reads each vote as drawn from its voter's row of confusions for the field's true
    label, and each true label as drawn from how often the observation field takes it.

    Args:
        ballots: Every vote that the model learns from on one observation field.
        deciding: The votes on other fields, which the learned figures decide. While the model
            has learned from no vote, each of them keeps its share of votes for each label.

    Returns:
        Each learned voter's confusions at the labels she gave, and each field's most likely
        label.
    """
    votes, decided = _learned_and_decided(ballots, deciding)
    shares = _vote_shares(votes)
    rows, estimated = _dawid_skene_round(votes, shares)
    for _ in range(_MOST_ROUNDS):
        if _largest_move(shares, estimated) <= _STILL:
            break
        shares = estimated
        rows, estimated = _dawid_skene_round(votes, shares)
    learned = estimated
    if votes.by_field and decided.by_field:
        # One more round reads the decided fields beside the learned ones. Their votes add nothing
        # to any count, since their fields carry no share of any label yet, so what the learned
        # fields taught decides them alone.
        nothing: dict[FieldOfASequenceId, dict[int, float]] = {key: {} for key in decided.by_field}
        _, every = _dawid_skene_round(votes.beside(decided), {**learned, **nothing})
        estimated = {**learned, **{field: every[field] for field in decided.by_field}}
    else:
        estimated = {**learned, **_vote_shares(decided)}
    labels = votes.labels
    return DawidSkeneFit(
        confusions={
            voter: {
                (labels[true], labels[given]): share
                for given, row in given_rows.items()
                for true, share in enumerate(row)
            }
            for voter, given_rows in rows.items()
        },
        estimates=_estimates(estimated, labels),
    )


def _learned_and_decided(
    ballots: Iterable[Ballot], deciding: Iterable[Ballot]
) -> tuple[_Votes, _Votes]:
    # Both sets share one list of labels, as they share the observation field whose values the
    # labels are, so a label stands at the same place in each.
    learned, decided = list(ballots), list(deciding)
    votes = _Votes.of(learned, (ballot.label for ballot in decided))
    return votes, _Votes.of(decided, votes.labels)


def _vote_shares(votes: _Votes) -> dict[FieldOfASequenceId, dict[int, float]]:
    # The hierarchical model's start: each field's share of votes for each label.
    shares: dict[FieldOfASequenceId, dict[int, float]] = {}
    for field, cast in votes.by_field.items():
        named = [given for _, given in cast]
        shares[field] = {label: named.count(label) / len(named) for label in set(named)}
    return shares


@dataclass(frozen=True)
class _MaceFigures:
    """MACE's figures of one voter: her competence and her guesses at the labels she gave.

    Attributes:
        competence: How often she answers from knowledge.
        guesses: How often a guess of hers names each label that she gave.
        guessed: How many of her answers were guesses, as the learning counted them.
    """

    competence: float
    guesses: Mapping[int, float]
    guessed: float

    @classmethod
    def learn(
        cls,
        cast: Sequence[tuple[FieldOfASequenceId, int]],
        shares: Mapping[FieldOfASequenceId, Mapping[int, float]],
        before: "_MaceFigures",
        label_count: int,
    ) -> "_MaceFigures":
        """Learn her figures again from how likely each field's label now is.

        Args:
            cast: Her votes, each a field and the label she gave.
            shares: How likely each label of each field is, at the labels its votes gave.
            before: Her figures of the round before, which say how likely a right vote of
                hers was knowing.
            label_count: How many labels the observation field's votes give.

        Returns:
            Her figures for the next round.
        """
        knowing = 0
        guessed: defaultdict[int, int] = defaultdict(int)
        for field, label in cast:
            known = _fixed(shares[field][label] * before.knowing_share(label))
            knowing += known
            guessed[label] += _UNIT - known
        guessed_total = sum(guessed.values()) / _UNIT
        competence = (knowing / _UNIT + _IMAGINED_ANSWERS) / (len(cast) + 2 * _IMAGINED_ANSWERS)
        return cls(
            competence,
            {
                label: (count / _UNIT + _IMAGINED_ANSWERS)
                / (guessed_total + label_count * _IMAGINED_ANSWERS)
                for label, count in guessed.items()
            },
            guessed_total,
        )

    def covering(
        self, cast: Iterable[tuple[FieldOfASequenceId, int]], label_count: int
    ) -> "_MaceFigures":
        """Add how often she guesses the labels of some votes that she never gave before.

        Args:
            cast: The votes, each a field and the label she gave.
            label_count: How many labels the observation field's votes give.

        Returns:
            Her figures, with one imagined guess for each label that they lacked, as `learn`
            counts it for the labels that she gave.
        """
        unseen = _IMAGINED_ANSWERS / (self.guessed + label_count * _IMAGINED_ANSWERS)
        guesses = {label: self.guesses.get(label, unseen) for _, label in cast}
        return replace(self, guesses={**self.guesses, **guesses})

    def knowing_share(self, label: int) -> float:
        """Tell how likely a vote of hers for the true label is a knowing one.

        Args:
            label: The label she gave, assumed true.

        Returns:
            Her competence over the chance that she gives the label knowing or guessing.
        """
        return self.competence / (self.competence + (1 - self.competence) * self.guesses[label])

    def gain(self, label: int) -> int:
        """Weigh how much more her vote makes its own label likely than any other label.

        Args:
            label: The label she gave.

        Returns:
            The logarithm of her chance of giving it when it is true over her chance of giving
            it as a guess, in units of 2^-40.
        """
        guess = (1 - self.competence) * self.guesses[label]
        return _fixed(math.log((self.competence + guess) / guess))


def _mace_shares(
    votes: _Votes, figures: Mapping[Voter, _MaceFigures]
) -> dict[FieldOfASequenceId, dict[int, float]]:
    # A vote gives every label but its own the same chance, the chance of guessing it, so a
    # field's labels differ only by the gains of the votes that named them. A label that no vote
    # of the field named keeps a gain of 0, the least of all.
    shares: dict[FieldOfASequenceId, dict[int, float]] = {}
    for field, cast in votes.by_field.items():
        gains: defaultdict[int, int] = defaultdict(int)
        for voter, label in cast:
            gains[label] += figures[voter].gain(label)
        shares[field] = _normalised(gains, unnamed=len(votes.labels) - len(gains))
    return shares


def _dawid_skene_round(
    votes: _Votes, shares: Mapping[FieldOfASequenceId, Mapping[int, float]]
) -> tuple[dict[Voter, dict[int, tuple[float, ...]]], dict[FieldOfASequenceId, dict[int, float]]]:
    # One round of learning: the confusions and the prior from the shares, then the shares again.
    # A share that rounds to 0 units adds nothing, so the counts keep only the shares that do not.
    fixed = {field: _fixed_shares(field_shares) for field, field_shares in shares.items()}
    rows = _confusion_rows(votes, fixed)
    return rows, _dawid_skene_shares(votes, rows, _log_prior(fixed, len(votes.labels)))


def _confusion_rows(
    votes: _Votes, fixed: Mapping[FieldOfASequenceId, Mapping[int, int]]
) -> dict[Voter, dict[int, tuple[float, ...]]]:
    # Each voter's expected counts: for each label she gave, how much of each true label stood
    # behind it. Her peer group adds the counts of all its voters.
    tallies = {
        voter: _Tally.of((given, fixed[field]) for field, given in cast)
        for voter, cast in votes.by_voter.items()
    }
    label_count = len(votes.labels)
    group_rows = {
        group: _group_rows(
            _Tally.of(
                (given, counts)
                for voter, tally in tallies.items()
                if voter.peers is group
                for given, counts in tally.by_given.items()
            ),
            label_count,
        )
        for group in {voter.peers for voter in tallies}
    }
    # A voter with few answers on a true label borrows her group's rows there (D-725).
    return {
        voter: _pulled_rows(tally, group_rows[voter.peers], label_count)
        for voter, tally in tallies.items()
    }


@dataclass(frozen=True)
class _Tally:
    """Expected counts in units of 2^-40: for each label given, the count behind each true label.

    A true label missing from a mapping has a count of 0.
    """

    by_given: Mapping[int, Mapping[int, int]]
    by_true: Mapping[int, int]

    @classmethod
    def of(cls, counted: Iterable[tuple[int, Mapping[int, int]]]) -> "_Tally":
        """Add counts up by the label given.

        Args:
            counted: Pairs of a label given and its count behind each true label.

        Returns:
            The counts behind each label given, and their sum behind each true label.
        """
        by_given: defaultdict[int, defaultdict[int, int]] = defaultdict(lambda: defaultdict(int))
        by_true: defaultdict[int, int] = defaultdict(int)
        for given, counts in counted:
            row = by_given[given]
            for true, count in counts.items():
                row[true] += count
                by_true[true] += count
        return cls(by_given, by_true)


def _group_rows(tally: _Tally, label_count: int) -> dict[int, tuple[float, ...]]:
    # The confusions of one peer group, which its voters borrow where they have few answers,
    # pulled toward the group's accuracy. The accuracy starts from one imagined right and one
    # imagined wrong answer.
    right = sum(counts.get(given, 0) for given, counts in tally.by_given.items())
    accuracy = (right / _UNIT + _IMAGINED_ANSWERS) / (
        sum(tally.by_true.values()) / _UNIT + 2 * _IMAGINED_ANSWERS
    )
    # The group's errors spread evenly over the other labels. With one label no other label
    # exists and the share goes unused, so max only keeps the division defined.
    wrong = (1 - accuracy) / max(label_count - 1, 1)
    return _pulled_rows(
        tally,
        {
            given: [accuracy if true == given else wrong for true in range(label_count)]
            for given in tally.by_given
        },
        label_count,
    )


def _pulled_rows(
    tally: _Tally, usual: Mapping[int, Sequence[float]], label_count: int
) -> dict[int, tuple[float, ...]]:
    # Each row adds the counts to the usual shares weighed as _PEER_PULL answers, and divides by
    # the counts behind each true label plus those answers.
    wholes = [tally.by_true.get(true, 0) / _UNIT + _PEER_PULL for true in range(label_count)]
    rows: dict[int, tuple[float, ...]] = {}
    for given, counts in tally.by_given.items():
        parts = [_PEER_PULL * share for share in usual[given]]
        for true, count in counts.items():
            parts[true] += count / _UNIT
        rows[given] = tuple(part / whole for part, whole in zip(parts, wholes, strict=True))
    return rows


def _log_prior(
    fixed: Mapping[FieldOfASequenceId, Mapping[int, int]], label_count: int
) -> tuple[int, ...]:
    # How often the observation field takes each label, with one imagined field of each. The
    # logarithms leave out the division by the number of fields, the same for every label, since
    # a field's shares come out of _normalised alike with it or without it.
    totals: defaultdict[int, int] = defaultdict(int)
    for field_units in fixed.values():
        for label, units in field_units.items():
            totals[label] += units
    return tuple(
        _fixed(math.log(totals[label] / _UNIT + _IMAGINED_FIELDS)) for label in range(label_count)
    )


def _dawid_skene_shares(
    votes: _Votes,
    rows: Mapping[Voter, Mapping[int, Sequence[float]]],
    log_prior: Sequence[int],
) -> dict[FieldOfASequenceId, dict[int, float]]:
    logs = {
        voter: {
            given: [round(math.log(share) * _UNIT) for share in row]
            for given, row in by_given.items()
        }
        for voter, by_given in rows.items()
    }
    shares: dict[FieldOfASequenceId, dict[int, float]] = {}
    for field, cast in votes.by_field.items():
        scores = list(log_prior)
        for voter, given in cast:
            scores = list(map(operator.add, scores, logs[voter][given]))
        shares[field] = _normalised(dict(enumerate(scores)))
    return shares


def _normalised(scores: Mapping[int, int], unnamed: int = 0) -> dict[int, float]:
    # Turns logarithms in units of 2^-40 into shares that add up to 1. `unnamed` labels each
    # score 0 and stand outside the mapping. Every score is taken from the top one before the
    # exponential, which keeps the exponentials within the floating point's range. math.fsum
    # adds exactly, so the total does not depend on the order of the labels.
    top = max(scores.values())
    weights = {label: math.exp((score - top) / _UNIT) for label, score in scores.items()}
    # Only MACE leaves labels unnamed, and its named labels score above 0, so their term stays
    # below `unnamed`. The hierarchical model's scores may lie far below 0, where the term's
    # exponential would overflow, so a call without unnamed labels never computes it.
    rest = unnamed * math.exp(-top / _UNIT) if unnamed else 0.0
    total = math.fsum([*weights.values(), rest])
    return {label: weight / total for label, weight in weights.items()}


def _largest_move(
    before: Mapping[FieldOfASequenceId, Mapping[int, float]],
    after: Mapping[FieldOfASequenceId, Mapping[int, float]],
) -> float:
    return max(
        (
            abs(share - before[field].get(label, 0.0))
            for field, field_shares in after.items()
            for label, share in field_shares.items()
        ),
        default=0.0,
    )


def _estimates(
    shares: Mapping[FieldOfASequenceId, Mapping[int, float]], labels: Sequence[Label]
) -> dict[FieldOfASequenceId, Estimate]:
    # max keeps the first of equal shares, and the labels stand in the order of their text.
    estimates: dict[FieldOfASequenceId, Estimate] = {}
    for field, field_shares in shares.items():
        label, probability = max(sorted(field_shares.items()), key=lambda item: item[1])
        estimates[field] = Estimate(labels[label], probability)
    return estimates


def _fixed_shares(shares: Mapping[int, float]) -> dict[int, int]:
    # A field's shares in whole units, without the shares that round to 0 units.
    return {label: units for label, share in shares.items() if (units := round(share * _UNIT))}


def _fixed(number: float) -> int:
    # A number in whole units of 2^-40, so that sums of such numbers are exact in any order.
    return round(number * _UNIT)
