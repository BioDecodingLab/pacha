"""The audit's two models on invented votes whose result is known (UC-47 step 2, D-739).

MACE learns how often each person answers from knowledge rather than guessing, and the
hierarchical Dawid-Skene model learns each person's confusions, borrowing her peers' where she
has few answers (D-725). Each scene below has a known answer: people who always agree, people who
guess one value whatever the sequence shows, and people who give one value for another. A last
property gives each model the same votes in another order and expects the same figures.
"""

import math
import random
import uuid
from collections.abc import Callable, Iterable, Sequence
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.audit import ModelFit
from pacha.annotation.consensus.audit_models import (
    Ballot,
    Label,
    PeerGroup,
    Voter,
    hierarchical_dawid_skene,
    mace,
)
from pacha.shared_kernel.enumerations import AnswerKind
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, PersonId

DEER: Final = FieldValueId(uuid.UUID(int=1))
GOAT: Final = FieldValueId(uuid.UUID(int=2))
PUMA: Final = FieldValueId(uuid.UUID(int=3))
TAPIR: Final = FieldValueId(uuid.UUID(int=4))
BROCKET: Final = FieldValueId(uuid.UUID(int=5))
# The text of this value, «80000000-…», sorts after the others, while a set of values holds it
# first, so a model that forgot to order the values by their text would break a tie otherwise.
ZEBRA: Final = FieldValueId(uuid.UUID(int=2**127))
DISPUTED: Final = FieldOfASequenceId(uuid.UUID(int=999))

MODELS: Final[Sequence[Callable[[Iterable[Ballot]], ModelFit]]] = (mace, hierarchical_dawid_skene)


def _field(number: int) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(int=1_000 + number))


def _annotator(number: int) -> Voter:
    return Voter(PersonId(uuid.UUID(int=5_000 + number)), PeerGroup.ANNOTATORS)


def _expert(number: int) -> Voter:
    return Voter(PersonId(uuid.UUID(int=5_000 + number)), PeerGroup.EXPERTS)


def _agreeing_trio() -> list[Ballot]:
    # Three annotators give one value on each of twelve fields, three values in turn.
    values = (DEER, GOAT, PUMA)
    return [
        Ballot(_field(number), _annotator(person), values[number % 3])
        for number in range(12)
        for person in range(3)
    ]


def _habitual_guessers() -> list[Ballot]:
    # Five knowers name the true value of twelve fields. Four guessers answer brocket deer on
    # three fields in four and another value on the fourth. On the disputed field the four
    # guessers answer brocket deer and one knower answers goat, which the rule makes Final as
    # brocket deer: four annotators lead one by 4.16 points, above the 2.94 it needs.
    truths = (DEER, GOAT, PUMA, TAPIR)
    ballots: list[Ballot] = []
    for number in range(12):
        truth = truths[number % 4]
        ballots += [Ballot(_field(number), _annotator(knower), truth) for knower in range(5)]
        ballots += [
            Ballot(
                _field(number),
                _annotator(10 + guesser),
                truths[(number + guesser) % 4] if (number + guesser) % 4 == 0 else BROCKET,
            )
            for guesser in range(4)
        ]
    ballots.append(Ballot(DISPUTED, _annotator(0), GOAT))
    ballots += [Ballot(DISPUTED, _annotator(10 + guesser), BROCKET) for guesser in range(4)]
    return ballots


def _confusers() -> list[Ballot]:
    # Four knowers name the true value of sixteen fields: eight deer, four goats, four pumas.
    # Three confusers answer brocket deer wherever the deer stands and the true value elsewhere.
    # Only the three confusers answer the disputed field, all brocket deer.
    truths = (DEER,) * 8 + (GOAT,) * 4 + (PUMA,) * 4
    ballots: list[Ballot] = []
    for number, truth in enumerate(truths):
        ballots += [Ballot(_field(number), _annotator(knower), truth) for knower in range(4)]
        ballots += [
            Ballot(_field(number), _annotator(20 + confuser), BROCKET if truth == DEER else truth)
            for confuser in range(3)
        ]
    ballots += [Ballot(DISPUTED, _annotator(20 + confuser), BROCKET) for confuser in range(3)]
    return ballots


@pytest.mark.parametrize("model", MODELS)
def test_three_annotators_who_always_agree_leave_each_field_nearly_certain(
    model: Callable[[Iterable[Ballot]], ModelFit],
) -> None:
    ballots = _agreeing_trio()

    fit = model(ballots)

    assert {field: estimate.label for field, estimate in fit.estimates.items()} == {
        ballot.field: ballot.label for ballot in ballots
    }
    assert min(estimate.probability for estimate in fit.estimates.values()) > 0.999


def test_mace_learns_the_competence_that_even_guesses_give_three_agreeing_annotators() -> None:
    # Each annotator gives each of three values on four of her twelve fields, so her guesses
    # stay a third on each value. A right answer of hers is then knowing with the share
    # k = c / (c + (1 - c) / 3), and her competence is c = (12k + 1) / (12 + 2) with its imagined
    # answers. Together these give 28c^2 - 24c - 1 = 0. The fields end 99.99% sure, which keeps
    # her competence within 0.001 of the root.
    root = (24 + math.sqrt(24**2 + 4 * 28)) / (2 * 28)

    fit = mace(_agreeing_trio())

    assert fit.competence[_annotator(0)] == pytest.approx(root, abs=0.001)


def test_mace_learns_that_habitual_guessers_seldom_answer_from_knowledge() -> None:
    fit = mace(_habitual_guessers())

    knowers = [fit.competence[_annotator(knower)] for knower in range(5)]
    guessers = [fit.competence[_annotator(10 + guesser)] for guesser in range(4)]
    assert min(knowers) > 0.85
    assert max(guessers) < 0.25


@pytest.mark.parametrize("model", MODELS)
def test_both_models_trust_one_knower_over_four_habitual_guessers(
    model: Callable[[Iterable[Ballot]], ModelFit],
) -> None:
    fit = model(_habitual_guessers())

    assert fit.estimates[DISPUTED].label == GOAT
    assert fit.estimates[DISPUTED].probability > 0.9


def test_the_hierarchical_model_finds_the_value_that_a_confusion_hides() -> None:
    fit = hierarchical_dawid_skene(_confusers())

    assert fit.confusions[_annotator(20)][DEER, BROCKET] > 0.8
    assert fit.estimates[DISPUTED].label == DEER
    assert fit.estimates[DISPUTED].probability > 0.9


def test_a_value_true_on_no_field_keeps_one_imagined_field_of_the_prior() -> None:
    # Brocket deer stands true on no field of the confusers' scene, yet its one imagined field
    # keeps the model from ruling it out on the disputed field: without it, deer would reach
    # 99.99999%.
    fit = hierarchical_dawid_skene(_confusers())

    assert fit.estimates[DISPUTED].probability < 0.99


def test_mace_leaves_a_person_whom_everyone_contradicts_one_imagined_knowing_answer() -> None:
    # Five annotators agree on eight fields, and a sixth gives another value on each of them.
    # Her eight answers are guesses, so her competence is one imagined knowing answer over her
    # eight answers and two imagined ones: 1 / 10.
    values = (DEER, GOAT, PUMA, TAPIR, BROCKET)
    ballots: list[Ballot] = []
    for number in range(8):
        ballots += [
            Ballot(_field(number), _annotator(peer), values[number % 4]) for peer in range(5)
        ]
        ballots.append(Ballot(_field(number), _annotator(9), values[number % 4 + 1]))

    fit = mace(ballots)

    assert fit.competence[_annotator(9)] == pytest.approx(1 / 10, abs=1e-6)


def test_mace_leaves_one_vote_among_five_values_likely_but_short_of_certain() -> None:
    # Three annotators agree on ten fields over five values, and one of them alone answers the
    # disputed field. Each value that she did not give keeps her chance of guessing it.
    values = (DEER, GOAT, PUMA, TAPIR, BROCKET)
    ballots = [
        Ballot(_field(number), _annotator(person), values[number % 5])
        for number in range(10)
        for person in range(3)
    ]
    ballots.append(Ballot(DISPUTED, _annotator(0), GOAT))

    fit = mace(ballots)

    assert fit.estimates[DISPUTED].label == GOAT
    assert 0.5 < fit.estimates[DISPUTED].probability < 0.95


def test_the_hierarchical_model_believes_a_value_that_a_reliable_annotator_names_first() -> None:
    # Three annotators agree on twelve fields over three values. One of them names the tapir on
    # the disputed field, the first tapir of the observation field: with no answer behind the
    # tapir, her row starts from her group's accuracy, so her answer stands.
    values = (DEER, GOAT, PUMA)
    ballots = [
        Ballot(_field(number), _annotator(person), values[number % 3])
        for number in range(12)
        for person in range(3)
    ]
    ballots.append(Ballot(DISPUTED, _annotator(0), TAPIR))

    fit = hierarchical_dawid_skene(ballots)

    assert fit.estimates[DISPUTED].label == TAPIR


def test_mace_never_prefers_a_value_that_no_vote_of_the_field_named() -> None:
    # MACE reads a vote as knowing or as a guess, never as one value given for another, so the
    # three confusers' agreement keeps brocket deer ahead of the deer that nobody named there.
    fit = mace(_confusers())

    assert fit.estimates[DISPUTED].label == BROCKET


def test_a_person_with_one_answer_borrows_the_confusions_of_her_own_peers() -> None:
    # On twelve deer fields one annotator in three gives goat, in turn, and experts never do; on
    # six goat fields everyone gives goat. A new expert and a new annotator each answer goat
    # once, on a field of their own.
    ballots: list[Ballot] = []
    for number in range(18):
        truth = DEER if number < 12 else GOAT
        ballots += [Ballot(_field(number), _expert(expert), truth) for expert in range(3)]
        ballots += [
            Ballot(
                _field(number),
                _annotator(10 + annotator),
                GOAT if (number + annotator) % 3 == 0 else truth,
            )
            for annotator in range(3)
        ]
    newcomers = (_expert(30), _annotator(31))
    ballots += [Ballot(_field(40 + index), voter, GOAT) for index, voter in enumerate(newcomers)]

    fit = hierarchical_dawid_skene(ballots)

    expert_slip = fit.confusions[_expert(30)][DEER, GOAT]
    annotator_slip = fit.confusions[_annotator(31)][DEER, GOAT]
    assert expert_slip < 0.2 < annotator_slip


def test_a_group_s_accuracy_starts_from_one_imagined_right_and_one_imagined_wrong_answer() -> None:
    # Two annotators agree on two fields, one deer and one goat. Were both fields certain, the
    # group's accuracy would be (4 + 1) / (4 + 2) = 5/6. Pulled toward it as two answers, the
    # group gives deer on a goat (2 * 1/6) / 4 = 1/12 of the time, and each annotator, pulled
    # toward her group as two answers, (2 * 1/12) / 3 = 1/18. Each field ends 99.6% sure, so the
    # figure lands near 0.059.
    ballots = [
        Ballot(_field(number), _annotator(person), value)
        for number, value in enumerate((DEER, GOAT))
        for person in range(2)
    ]

    fit = hierarchical_dawid_skene(ballots)

    assert fit.confusions[_annotator(0)][GOAT, DEER] == pytest.approx(1 / 18, abs=0.005)


def test_a_person_with_many_answers_keeps_her_own_confusions() -> None:
    # One annotator gives goat for every deer on 40 fields, where her peers never err.
    ballots: list[Ballot] = []
    for number in range(40):
        ballots += [Ballot(_field(number), _annotator(peer), DEER) for peer in range(4)]
        ballots.append(Ballot(_field(number), _annotator(9), GOAT))

    fit = hierarchical_dawid_skene(ballots)

    assert fit.confusions[_annotator(9)][DEER, GOAT] > 0.9


@pytest.mark.parametrize("model", MODELS)
def test_a_field_with_no_vote_gets_no_estimate(
    model: Callable[[Iterable[Ballot]], ModelFit],
) -> None:
    fit = model([])

    assert fit.estimates == {}


@pytest.mark.parametrize("model", MODELS)
def test_two_equally_likely_values_leave_the_first_by_its_text_ahead(
    model: Callable[[Iterable[Ballot]], ModelFit],
) -> None:
    # Two annotators split on one field, and nothing else tells them apart.
    ballots = [Ballot(DISPUTED, _annotator(1), ZEBRA), Ballot(DISPUTED, _annotator(2), DEER)]

    fit = model(ballots)

    first: Label = min(DEER, ZEBRA, key=str)
    assert fit.estimates[DISPUTED].label == first
    assert fit.estimates[DISPUTED].probability == pytest.approx(0.5)


@pytest.mark.parametrize("model", MODELS)
def test_a_field_that_three_thousand_annotators_split_evenly_stays_at_one_half(
    model: Callable[[Iterable[Ballot]], ModelFit],
) -> None:
    # Each value's likelihood is the product of 3,000 chances, whose logarithm lies near -2,000:
    # far beyond the floating point's range unless the shares start from the top score.
    ballots = [
        Ballot(DISPUTED, _annotator(person), DEER if person % 2 else GOAT) for person in range(3000)
    ]

    fit = model(ballots)

    assert fit.estimates[DISPUTED].probability == pytest.approx(0.5)


_VOTERS: Final = tuple(
    Voter(PersonId(uuid.UUID(int=5_000 + number)), peers)
    for number in range(3)
    for peers in PeerGroup
)
_LABELS: Final[Sequence[Label]] = (DEER, GOAT, PUMA, AnswerKind.NOT_VISIBLE)


@st.composite
def _ballots(draw: st.DrawFn) -> list[Ballot]:
    # Up to six fields, each answered by some of six voters in both groups, over three values
    # and not visible, so the votes of one field and of one voter add up in many orders.
    ballots: list[Ballot] = []
    for number in range(draw(st.integers(min_value=1, max_value=6))):
        voters = draw(st.lists(st.sampled_from(_VOTERS), min_size=1, max_size=5, unique=True))
        ballots += [
            Ballot(_field(number), voter, draw(st.sampled_from(_LABELS))) for voter in voters
        ]
    return ballots


@pytest.mark.parametrize("model", MODELS)
@given(ballots=_ballots(), shuffler=st.randoms(use_true_random=False))
def test_the_votes_in_any_order_give_the_same_figures(
    model: Callable[[Iterable[Ballot]], ModelFit],
    ballots: list[Ballot],
    shuffler: random.Random,
) -> None:
    reordered = shuffler.sample(ballots, len(ballots))

    assert model(reordered) == model(ballots)
