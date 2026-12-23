"""How each method of the validation report decides a field, with what PACHA knew by then (D-740).

Plain majority takes the label that most people gave. A model decides the fields of one block with
one fit, and a new block starts once the known votes have grown by half.
"""

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.audit import ModelFit
from pacha.annotation.consensus.audit_models import (
    Ballot,
    Estimate,
    PeerGroup,
    Voter,
    hierarchical_dawid_skene,
    mace,
)
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.replay import (
    NO_DECISION,
    Decision,
    FieldAsKnown,
    blocks,
    by_majority,
    by_model,
    by_the_rule,
)
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape
from pacha.annotation.consensus.taxa import SpeciesList
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.cats import (
    CONCOLOR,
    EXPERT,
    FELIDAE,
    FIELD,
    GENUS,
    GENUS_ACCEPTED,
    LEOPARDUS,
    LINEAGES,
    RULE,
    TIGRINUS,
    WIEDII,
    judge_cats,
)
from tests.support.cats import PUMA as PUMA_GENUS
from tests.support.votes import START, vote

DEER: Final = FieldValueId(uuid.UUID(int=11))
PUMA: Final = FieldValueId(uuid.UUID(int=12))
SPECIES_FIELD: Final = FieldShape(FieldKind.SPECIES, several_values=False)
ONE_ANNOTATOR: Final = 0.7999
"""How sure the rule is of an answer that leads by one annotator, who is right 80% of the time."""
THREE_ANNOTATORS: Final = 0.9846
"""How sure the rule is of an answer that leads by three annotators."""


@dataclass
class _Fit:
    estimates: Mapping[FieldOfASequenceId, Estimate]


def ballot(field: int, person: int, label: FieldValueId) -> Ballot:
    voter = Voter(PersonId(uuid.UUID(int=person)), PeerGroup.ANNOTATORS)
    return Ballot(FieldOfASequenceId(uuid.UUID(int=field)), voter, label)


def arrival(minute: int) -> ArrivalKey:
    return ArrivalKey(START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=minute)))


def known_at(field: int, minute: int) -> FieldAsKnown:
    asked = FieldOfASequenceId(uuid.UUID(int=field))
    return FieldAsKnown(asked, arrival(minute), (ballot(field, 1, DEER),))


def cats_without(*values: FieldValueId, shape: FieldShape = FIELD) -> FieldShape:
    held = {each: cat for each, cat in LINEAGES.items() if each not in values}
    return replace(shape, species=SpeciesList(held))


def test_majority_takes_the_label_of_most_people_with_its_share() -> None:
    votes = [ballot(1, 1, DEER), ballot(1, 2, DEER), ballot(1, 3, PUMA)]
    assert by_majority(votes) == Decision(DEER, 2 / 3)


def test_majority_decides_nothing_on_a_tie_or_without_a_vote() -> None:
    # A method that decides nothing is not sure of anything, so the confidence fit leaves it out.
    nothing = Decision(None, 0.0)
    assert by_majority([ballot(1, 1, DEER), ballot(1, 2, PUMA)]) == nothing
    assert by_majority([]) == nothing


@pytest.mark.parametrize(
    ("answer", "decision"),
    [
        (vote(DEER), Decision(DEER, ONE_ANNOTATOR)),
        (vote(kind=AnswerKind.NOT_VISIBLE), Decision(AnswerKind.NOT_VISIBLE, ONE_ANNOTATOR)),
        (vote(role=EXPERT, kind=AnswerKind.UNKNOWN), Decision(AnswerKind.UNKNOWN, 0.97)),
    ],
    ids=["a-value", "not-visible", "an-experts-unknown"],
)
def test_the_rule_decides_an_open_field_by_the_one_answer_ahead(
    answer: CountedAnswer, decision: Decision
) -> None:
    judged = judge([answer], SPECIES_FIELD, RULE)
    assert judged.state is FieldState.OPEN
    assert by_the_rule(judged) == decision


@pytest.mark.parametrize(
    "answers",
    [
        (vote(DEER), vote(PUMA)),
        (
            vote(role=EXPERT, kind=AnswerKind.NOT_VISIBLE),
            vote(role=EXPERT, kind=AnswerKind.UNKNOWN),
        ),
    ],
    ids=["two-values", "not-visible-and-unknown"],
)
def test_the_rule_decides_nothing_on_a_tie(answers: Sequence[CountedAnswer]) -> None:
    assert by_the_rule(judge(answers, SPECIES_FIELD, RULE)) == NO_DECISION


def test_the_rule_decides_no_not_visible_that_coarser_answers_outweigh() -> None:
    # Two annotators name the genus Leopardus and two the genus Puma, so not visible is the only
    # answer at the species and starts behind them. The four name Felidae together, but the list
    # holds no such value and the rule asks nine people, so no value is ahead and no rank is Final.
    answers = [vote(kind=AnswerKind.NOT_VISIBLE)]
    answers += [vote(genus) for genus in (LEOPARDUS, LEOPARDUS, PUMA_GENUS, PUMA_GENUS)]
    judged = judge(answers, cats_without(FELIDAE), replace(RULE, minimum_people=9))
    assert judged.lead < 0

    assert by_the_rule(judged) == NO_DECISION


def test_the_rule_decides_no_leading_genus_that_the_list_lacks() -> None:
    # The two species tie, and two people are too few to make their genus Final. The genus leads,
    # yet neither it nor its family is a value of the list, so the rule has no answer to give.
    shape = cats_without(LEOPARDUS, FELIDAE, shape=GENUS_ACCEPTED)
    judged = judge_cats(shape, TIGRINUS, WIEDII)
    assert judged.lead > 0

    assert by_the_rule(judged) == NO_DECISION


@pytest.mark.parametrize("genus", [LEOPARDUS, None], ids=["listed", "unlisted"])
def test_the_rule_decides_an_open_species_field_by_its_final_genus(
    genus: FieldValueId | None,
) -> None:
    # Two annotators name each species of Leopardus, so the genus is Final while PACHA still asks
    # the species. The list holds their family Felidae, which says less than the genus (D-293). One
    # annotator who names Puma concolor makes the genus lead by three answers and the family by
    # five.
    shape = FIELD if genus else cats_without(LEOPARDUS)
    judged = judge_cats(shape, TIGRINUS, TIGRINUS, WIEDII, WIEDII, CONCOLOR)
    assert judged.state is FieldState.OPEN

    decision = by_the_rule(judged)

    assert (decision.label, decision.sureness) == (genus, THREE_ANNOTATORS)
    assert decision.final_ranks[0].taxon == LINEAGES[LEOPARDUS].taxa[GENUS]


def test_the_rule_decides_a_final_genus_over_a_not_visible_that_leads_the_species() -> None:
    # Eight annotators split over two species, and five find the species not visible. Not visible
    # leads each species by one answer. The genus leads not visible by three and is Final (D-293).
    answers = [vote(species) for species in (TIGRINUS, WIEDII) for _ in range(4)]
    answers += [vote(kind=AnswerKind.NOT_VISIBLE) for _ in range(5)]
    judged = judge(answers, cats_without(LEOPARDUS), RULE)
    assert judged.state is FieldState.OPEN

    decision = by_the_rule(judged)

    assert (decision.label, decision.sureness) == (None, THREE_ANNOTATORS)
    assert decision.final_ranks[0].taxon == LINEAGES[LEOPARDUS].taxa[GENUS]


@pytest.mark.parametrize(
    ("shape", "minimum_people"),
    [(FIELD, 3), (GENUS_ACCEPTED, 4)],
    ids=["its-genus-is-final", "the-rule-asks-its-genus"],
)
def test_the_rule_is_as_sure_of_the_species_ahead_as_its_own_vote(
    shape: FieldShape, minimum_people: int
) -> None:
    # The genus leads by three answers and the species that the rule decides by one. The genus is
    # Final where three people are enough, and it is the rank that PACHA asks where it is accepted.
    answers = [vote(TIGRINUS), vote(TIGRINUS), vote(WIEDII)]
    judged = judge(answers, shape, replace(RULE, minimum_people=minimum_people))
    assert judged.state is FieldState.OPEN

    decision = by_the_rule(judged)

    assert (decision.label, decision.sureness) == (TIGRINUS, ONE_ANNOTATOR)


@given(
    votes=st.lists(st.integers(0, 400), min_size=1, max_size=60),
    finals=st.lists(st.integers(0, 400), min_size=1, max_size=30, unique=True),
)
def test_a_block_ends_before_the_known_votes_grow_by_half(
    votes: list[int], finals: list[int]
) -> None:
    fields = [known_at(number, minute) for number, minute in enumerate(finals, start=1)]

    cut = blocks(fields, [arrival(minute) for minute in votes])

    def known(field: FieldAsKnown) -> int:
        return sum(arrival(minute).stamp <= field.instant.stamp for minute in votes)

    in_order = [each for block in cut for each in block]
    assert in_order == sorted(fields, key=lambda each: each.instant.stamp)
    for block in cut:
        assert all(known(each) < 1.5 * known(block[0]) for each in block[1:])
    for earlier, later in pairwise(cut):
        assert known(later[0]) >= 1.5 * known(earlier[0])


def test_a_model_learns_only_from_what_was_taught_at_the_start_of_the_block() -> None:
    asked: list[ArrivalKey] = []
    early, late = known_at(1, 10), known_at(2, 11)
    lesson = ballot(3, 1, PUMA)

    def taught(instant: ArrivalKey) -> list[Ballot]:
        asked.append(instant)
        return [*early.votes, lesson, *late.votes]

    def model(ballots: Sequence[Ballot], deciding: Sequence[Ballot] = ()) -> ModelFit:
        assert ballots == [lesson], "a vote that the fit decides on taught it"
        first = deciding[0].field
        return _Fit({first: Estimate(DEER, 0.9)})

    decided = by_model(model, [late, early], [arrival(1), arrival(2), arrival(3)], taught)

    assert asked == [early.instant]
    assert decided == {early.field: Decision(DEER, 0.9), late.field: NO_DECISION}


def test_a_deciding_vote_teaches_no_model_who_errs() -> None:
    lessons = [ballot(field, person, DEER) for field in range(1, 9) for person in (1, 2)]
    lessons += [ballot(field, 3, PUMA if field % 2 else DEER) for field in range(1, 9)]
    checked = [ballot(99, 1, PUMA), ballot(99, 2, PUMA), ballot(99, 3, DEER)]

    alone, deciding = mace(lessons), mace(lessons, checked)
    assert deciding.competence == alone.competence
    assert deciding.estimates[checked[0].field].label == PUMA

    learned, decided = (
        hierarchical_dawid_skene(lessons),
        hierarchical_dawid_skene(lessons, checked),
    )
    assert decided.confusions == learned.confusions
    assert decided.estimates[checked[0].field].label == PUMA


def test_a_model_that_learned_from_no_vote_decides_by_its_starting_figures() -> None:
    # The hierarchical model keeps each label's share of the votes. MACE takes a voter to know the
    # answer as often as she guesses between the two labels, so each vote makes its own label three
    # times as likely, and two votes against one leave 3 to 1.
    asked = [ballot(1, 1, DEER), ballot(1, 2, DEER), ballot(1, 3, PUMA)]

    by_shares, by_guesses = (
        model([], asked).estimates[asked[0].field] for model in (hierarchical_dawid_skene, mace)
    )

    assert (by_shares.label, by_guesses.label) == (DEER, DEER)
    assert by_shares.probability == pytest.approx(2 / 3)
    assert by_guesses.probability == pytest.approx(3 / 4)


def test_a_field_reads_the_same_whatever_other_fields_the_fit_decides_beside_it() -> None:
    # The fields of one block are decided in one fit, and how often each label occurs comes only
    # from the fields that taught the model.
    lessons = [ballot(field, person, DEER) for field in range(1, 9) for person in (1, 2)]
    lessons += [ballot(field, 3, PUMA if field % 2 else DEER) for field in range(1, 9)]
    asked = [ballot(99, 1, DEER), ballot(99, 3, PUMA)]
    beside = [ballot(field, 3, PUMA) for field in range(100, 120)]

    for model in (mace, hierarchical_dawid_skene):
        alone, together = model(lessons, asked), model(lessons, [*asked, *beside])
        assert together.estimates[asked[0].field] == alone.estimates[asked[0].field]


def test_mace_believes_a_voter_it_knows_over_one_whose_first_vote_it_reads() -> None:
    labels = {field: PUMA if field % 2 else DEER for field in range(1, 21)}
    lessons = [ballot(field, person, labels[field]) for field in labels for person in (1, 2)]
    asked = [ballot(99, 1, DEER), ballot(99, 4, PUMA)]

    fit = mace(lessons, asked)

    # Each voter starts as likely to guess as to know, and the first voter has earned more.
    assert fit.competence[asked[0].voter] > 0.5
    assert fit.estimates[asked[0].field].label == DEER
