"""What sends the species of a sequence to the experts, and what ends its wait.

A coarser answer than PACHA asks sends the species as a flag does (UC-02 V3), and so does a rank
that is Final above the one PACHA asks (D-293). While no expert is active, the rule waives her and
the species may become Final without her (D-273). `tests.support.cats` gives the species list and
the points of each answer.
"""

import dataclasses
import uuid
from collections.abc import Sequence

import pytest

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.history import Spell
from pacha.annotation.consensus.judgement import (
    FieldJudgement,
    RuleVersion,
    RuleVersions,
    judge,
)
from pacha.annotation.consensus.ranks import annotators_agreeing
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape
from pacha.annotation.consensus.taxa import Lineage
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    FinalKind,
    ReviewReason,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, SpeciesGroupId
from tests.support.cats import (
    BIG_CATS,
    CAT_GROUPS,
    CONCOLOR,
    EXPERT,
    FAMILY,
    FELIDAE,
    FIELD,
    GENUS,
    GENUS_ACCEPTED,
    LEOPARDUS,
    NOBODY,
    ONLY_SELMA,
    PUMA,
    RULE,
    SELMA,
    SMALL_CATS,
    SPECIES,
    TIGRINUS,
    UNLISTED,
    WIEDII,
    YAGOUAROUNDI,
    cats_with,
    judge_cats,
    ranks_of,
    reasons_of,
    value_numbered,
    version_at,
)
from tests.support.votes import vote


def _with_a_condor() -> FieldShape:
    # The list gives the condor no family, order or class, so it shares no taxon with a cat.
    condor = Lineage.of(UNLISTED, "Vultur gryphus", SPECIES, groups={})
    return dataclasses.replace(FIELD, species=cats_with((UNLISTED, condor)))


def _with_a_complete_genus(*also: SpeciesGroupId) -> FieldShape:
    # The genus Leopardus stands in a group of its own, where a genus is enough. Whoever answers it
    # leaves nothing open, while its two species and the pumas still need their species, except
    # those in the groups of `also`.
    alone = SpeciesGroupId(uuid.UUID(int=903))
    genus = Lineage.of(LEOPARDUS, "Leopardus", GENUS, groups=CAT_GROUPS, species_group=alone)
    return dataclasses.replace(
        FIELD,
        species=cats_with((LEOPARDUS, genus)),
        accepted_ranks=dict.fromkeys((alone, *also), GENUS),
    )


# --- A coarser answer than PACHA asks sends the finer ranks to the experts (UC-02 V3)


def test_a_genus_sends_the_species_to_the_experts_and_leaves_the_genus_free() -> None:
    answers = [vote(LEOPARDUS), *[vote(TIGRINUS) for _ in range(4)]]

    held = judge(answers, FIELD, RULE)
    expert = judge([*answers, vote(TIGRINUS, role=EXPERT)], FIELD, RULE)

    # Four annotators agree on the species, and it waits for an expert as after a flag.
    assert (held.state, held.more_annotators, held.more_experts) == (FieldState.OPEN, 0, 1)
    assert held.history.flag is not None
    assert held.history.flag.holds
    assert ranks_of(held)[0] is GENUS
    assert (expert.state, expert.final_values) == (FieldState.FINAL, frozenset({TIGRINUS}))
    assert expert.history.flag is not None
    assert not expert.history.flag.holds


@pytest.mark.parametrize(
    ("answer", "accepted", "sent"),
    [
        (LEOPARDUS, SPECIES, True),
        (LEOPARDUS, GENUS, False),
        (LEOPARDUS, FAMILY, False),
        (FELIDAE, GENUS, True),
        (TIGRINUS, SPECIES, False),
    ],
)
def test_only_an_answer_coarser_than_the_accepted_rank_goes_to_the_experts(
    answer: FieldValueId, accepted: TaxonRank, *, sent: bool
) -> None:
    shape = dataclasses.replace(FIELD, accepted_ranks={SMALL_CATS: accepted})

    assert (judge_cats(shape, answer).history.flag is not None) is sent


def test_an_answer_that_gives_no_vote_sends_nothing_to_the_experts() -> None:
    judged = judge([vote(LEOPARDUS, role=None)], FIELD, RULE)

    assert judged.history.flag is None


def test_an_expert_who_names_only_the_genus_leaves_the_species_for_another_expert() -> None:
    genus = vote(LEOPARDUS, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)
    second = ExpertsOnHand(ONLY_SELMA.experts | {PersonId(uuid.UUID(int=901))}, frozenset())

    alone = judge([genus], FIELD, RULE)
    answered = judge(
        [genus, vote(TIGRINUS, role=EXPERT, author=901, on_hand=second), vote(TIGRINUS)],
        FIELD,
        RULE,
    )

    assert (alone.state, alone.needs_another_expert) == (FieldState.OPEN, True)
    assert (answered.state, answered.final_values) == (FieldState.FINAL, frozenset({TIGRINUS}))


@pytest.mark.parametrize(
    ("shape", "reasons"),
    [(FIELD, {ReviewReason.FLAG}), (GENUS_ACCEPTED, set())],
    ids=["the genus leaves its species open", "the genus is enough"],
)
def test_a_genus_keeps_its_reason_after_an_expert_whose_answer_leaves_the_field_open(
    shape: FieldShape, reasons: set[ReviewReason]
) -> None:
    answers = [vote(LEOPARDUS), vote(kind=AnswerKind.NOT_VISIBLE, role=EXPERT)]

    judged = judge(answers, shape, RULE)

    # An expert counts as two people and the rule asks three, so the genus still stands beside an
    # Open field (UC-06 V5).
    assert (judged.state, reasons_of(judged)) == (FieldState.OPEN, reasons)


def test_an_expert_who_names_the_accepted_genus_ends_the_hold_of_a_flag() -> None:
    answers = [
        vote(TIGRINUS, flagged=True),
        vote(WIEDII),
        vote(LEOPARDUS, role=EXPERT),
    ]

    assert judge(answers, GENUS_ACCEPTED, RULE).state is FieldState.FINAL
    # The same answers leave the species held where PACHA asks it.
    assert judge(answers, FIELD, RULE).state is FieldState.OPEN


@pytest.mark.parametrize("kind", [AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])
def test_an_expert_who_names_no_value_ends_the_hold_of_a_flag(kind: AnswerKind) -> None:
    flagged = vote(TIGRINUS, flagged=True)

    judged = judge([flagged, *(vote(kind=kind, role=EXPERT) for _ in range(2))], FIELD, RULE)

    assert (judged.state, judged.final_kind) == (FieldState.FINAL, FinalKind(kind.value))
    assert judged.history.flag == Spell(flagged.arrival, holds=False)


def test_an_expert_s_unknown_ends_the_hold_of_a_flag_at_the_genus_too() -> None:
    cats = [vote(value) for value in (*[TIGRINUS] * 3, *[WIEDII] * 3)]
    unknown = vote(kind=AnswerKind.UNKNOWN, role=EXPERT)

    judged = judge([vote(TIGRINUS, flagged=True), unknown, *cats], GENUS_ACCEPTED, RULE)

    assert (judged.state, ranks_of(judged)[0]) == (FieldState.FINAL, GENUS)


def test_an_answer_that_leaves_another_genus_open_keeps_the_field_with_the_experts() -> None:
    # The genus is enough for a small cat and not for a big one, so only the first answer calls
    # an expert. She may tell which puma it is while the annotators disagree on the genus.
    answers = [vote(PUMA), vote(LEOPARDUS), vote(TIGRINUS)]

    tied, led = (judge(answers[:count], GENUS_ACCEPTED, RULE) for count in (2, 3))

    waiting = Spell(answers[0].arrival, holds=True)
    assert (tied.state, tied.history.flag) == (FieldState.OPEN, waiting)
    assert (led.history.flag, led.history.disagreement) == (waiting, None)


def test_a_waived_answer_that_leaves_another_genus_open_still_gives_the_reason() -> None:
    answers = [vote(value, on_hand=NOBODY) for value in (PUMA, TIGRINUS, TIGRINUS)]

    judged = judge(answers, GENUS_ACCEPTED, RULE)

    # The genus Puma disagrees at the genus, which PACHA asks of a small cat, and leaves open the
    # species that it asks of a big one. The open species tells the expert more.
    assert ranks_of(judged)[0] is FAMILY
    assert reasons_of(judged) == {ReviewReason.FLAG}


@pytest.mark.parametrize(("agreeing", "state"), [(3, FieldState.OPEN), (4, FieldState.FINAL)])
def test_without_an_active_expert_the_species_needs_the_sensitive_lead(
    agreeing: int, state: FieldState
) -> None:
    answers = [vote(value, on_hand=NOBODY) for value in (LEOPARDUS, *[TIGRINUS] * agreeing)]

    judged = judge(answers, FIELD, RULE)

    # Three annotators lead by 4.16 points and the waiver of D-273 asks 4.18.
    assert (judged.state, judged.final_under_waiver) == (state, state is FieldState.FINAL)


def test_a_field_that_stands_final_keeps_the_ranks_it_became_final_with() -> None:
    cats = (LEOPARDUS, *[TIGRINUS] * 4)
    answers = [vote(value, on_hand=NOBODY) for value in (*cats, WIEDII)]

    final, disputed = (judge(answers[:count], FIELD, RULE) for count in (len(cats), len(answers)))

    # The margay takes the species' lead to 4.16 points, below 4.18, and a field Final under the
    # waiver stays Final until an expert answers it (D-947).
    assert (disputed.state, disputed.lead) == (FieldState.FINAL, 4_158_882)
    assert ranks_of(final)[0] is SPECIES
    assert disputed.final_ranks == final.final_ranks


def test_a_species_final_under_the_waiver_never_falls_back_to_its_genus() -> None:
    answers = [vote(PUMA, on_hand=NOBODY), *(vote(TIGRINUS, on_hand=NOBODY) for _ in range(5))]
    sixth = vote(TIGRINUS, on_hand=ONLY_SELMA)
    expert = vote(LEOPARDUS, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)

    made = judge(answers, GENUS_ACCEPTED, RULE)
    kept = judge([*answers, sixth], GENUS_ACCEPTED, RULE)
    answered = judge([*answers, sixth, expert], GENUS_ACCEPTED, RULE)

    # Without the waiver the genus Puma holds the species for an expert, and the genus Leopardus
    # would be Final alone. The waiver's ground stands until an expert answers (D-947).
    waiting = Spell(answers[-1].arrival, holds=True)
    for judged in (made, kept):
        assert (judged.final_values, judged.final_under_waiver) == (frozenset({TIGRINUS}), True)
        assert judged.history.flag == waiting
    # The field shows the six answers against one at the species, its settled rank.
    assert (kept.lead, kept.options[0].option) == (6_931_470, str(TIGRINUS))
    assert (answered.final_values, answered.final_under_waiver) == (frozenset({LEOPARDUS}), False)
    assert answered.history.flag == Spell(answers[-1].arrival, holds=False)


def test_a_waived_reading_of_the_genus_leaves_the_species_that_the_waiver_made_final() -> None:
    flagged = vote(TIGRINUS, flagged=True, on_hand=NOBODY)
    cats = [vote(value, on_hand=NOBODY) for value in (*[TIGRINUS] * 4, WIEDII)]

    judged = judge([flagged, *cats], GENUS_ACCEPTED, RULE)

    # The margay takes the species' lead to 4.16 points, below 4.18, and the waiver makes the
    # genus Final with 6.93.
    assert (judged.lead, judged.final_values) == (4_158_882, frozenset({TIGRINUS}))


def test_a_genus_that_stands_final_shows_the_lead_of_the_genus() -> None:
    flagged = vote(TIGRINUS, flagged=True, on_hand=NOBODY)
    cats = [vote(value, on_hand=NOBODY) for value in (TIGRINUS, TIGRINUS, WIEDII, WIEDII)]

    judged = judge([flagged, *cats, vote(WIEDII, on_hand=ONLY_SELMA)], GENUS_ACCEPTED, RULE)

    # The last margay finds an expert on hand, so the flag holds every rank again. The field
    # stands Final at its genus, where all five agree.
    assert (judged.final_values, judged.final_under_waiver) == (frozenset({LEOPARDUS}), True)
    assert judged.lead == 6_931_470


def test_the_waiver_keeps_no_species_whose_genus_gives_way_to_another() -> None:
    both = dataclasses.replace(FIELD, accepted_ranks={SMALL_CATS: GENUS, BIG_CATS: GENUS})
    first = [
        vote(TIGRINUS, author=author, flagged=author == 901, on_hand=NOBODY)
        for author in range(901, 906)
    ]
    again = [
        vote(value, author=author, on_hand=ONLY_SELMA)
        for author, value in enumerate((*[CONCOLOR] * 3, *[YAGOUAROUNDI] * 2), start=901)
    ]

    made, corrected = judge(first, both, RULE), judge([*first, *again], both, RULE)

    # The five now agree on the genus Puma, which is coarser than tigrinus and does not hold it.
    assert (made.final_values, made.final_under_waiver) == (frozenset({TIGRINUS}), True)
    assert (corrected.state, corrected.final_values) == (FieldState.FINAL, frozenset({PUMA}))


def test_the_waiver_keeps_a_species_of_which_only_the_family_is_final_again() -> None:
    kitten = value_numbered(322)
    herpailurus = Lineage.of(
        kitten, "Herpailurus yagouaroundi", SPECIES, groups=CAT_GROUPS, species_group=SMALL_CATS
    )
    shape = dataclasses.replace(
        FIELD, species=cats_with((kitten, herpailurus)), accepted_ranks={SMALL_CATS: FAMILY}
    )
    flagged = vote(TIGRINUS, flagged=True, on_hand=NOBODY)
    cats = [vote(value, on_hand=NOBODY) for value in (*[TIGRINUS] * 4, kitten)]

    judged = judge([flagged, *cats], shape, RULE)

    # The last cat leaves tigrinus and its genus 4.16 points ahead, below 4.18. The family, two
    # ranks above the species, is Final with 6.93.
    assert (judged.lead, judged.final_values) == (4_158_882, frozenset({TIGRINUS}))


def test_a_field_final_as_not_visible_under_the_waiver_stays_final_beside_a_species() -> None:
    answers = [
        vote(TIGRINUS, flagged=True, on_hand=NOBODY),
        *(vote(kind=AnswerKind.NOT_VISIBLE, on_hand=NOBODY) for _ in range(4)),
        vote(TIGRINUS, on_hand=ONLY_SELMA),
    ]

    judged = judge(answers, FIELD, RULE)

    # Not visible names no taxon, so the field stands Final at no rank until an expert answers.
    assert (judged.state, judged.final_kind) == (FieldState.FINAL, FinalKind.NOT_VISIBLE)
    assert (judged.final_ranks, judged.final_under_waiver) == ((), True)


def test_a_species_final_under_one_waiver_waits_for_the_experts_of_a_later_one() -> None:
    marked = dataclasses.replace(FIELD, sensitive_values=frozenset({WIEDII}))
    answers = [vote(PUMA, on_hand=NOBODY), *(vote(TIGRINUS, on_hand=NOBODY) for _ in range(5))]
    margay = vote(WIEDII, on_hand=NOBODY)

    judged = judge([*answers, margay], marked, RULE)

    # The sensitive margay asks for experts too, so tigrinus is Final under both waivers now. The
    # third cat made the family Final, which sent the species to the experts.
    assert judged.final_values == frozenset({TIGRINUS})
    assert judged.history.flag == Spell(answers[2].arrival, holds=True)
    assert judged.history.sensitive == Spell(margay.arrival, holds=True)


def test_a_species_final_without_a_waiver_gives_way_to_its_genus() -> None:
    judged = judge_cats(GENUS_ACCEPTED, TIGRINUS, TIGRINUS, TIGRINUS, WIEDII)

    # Three tigrinus lead one margay by 2.77 points, below 2.94, and nothing keeps the species.
    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({LEOPARDUS}))


def test_a_waiver_keeps_no_species_that_its_authors_took_back() -> None:
    first = [
        vote(value, author=author, on_hand=NOBODY)
        for author, value in enumerate((PUMA, *[TIGRINUS] * 5), start=901)
    ]
    again = [vote(CONCOLOR, author=author, on_hand=ONLY_SELMA) for author in range(901, 907)]

    judged = judge([*first, *again], GENUS_ACCEPTED, RULE)

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({CONCOLOR}))


# --- A field Final only at a coarser rank sends its species to the experts (D-293, UC-37 main.1)


@pytest.mark.parametrize(
    "values", [(LEOPARDUS, LEOPARDUS, LEOPARDUS), (TIGRINUS, TIGRINUS, LEOPARDUS)]
)
def test_a_genus_on_which_everyone_agrees_sends_its_species_for_no_disagreement(
    values: Sequence[FieldValueId],
) -> None:
    answers = [vote(value, on_hand=NOBODY) for value in values]
    against = vote(kind=AnswerKind.NOT_VISIBLE, on_hand=NOBODY)

    sent = judge(answers, FIELD, RULE)
    disputed = judge([*answers, against], FIELD, RULE)

    # The waiver lifts the hold of the coarser answer, and the species still goes to the experts
    # from the arrival that made the genus Final.
    waiting = Spell(answers[2].arrival, holds=True)
    assert (sent.state, ranks_of(sent)[0]) == (FieldState.OPEN, GENUS)
    assert (sent.history.flag, sent.history.disagreement) == (waiting, None)
    # One answer against the three leaves no rank Final. The coarser answer still stands, so the
    # field stays with the experts for that reason alone (UC-06 V5).
    assert not disputed.final_ranks
    assert (disputed.history.flag, disputed.history.disagreement) == (waiting, None)


def test_a_genus_that_is_complete_in_its_own_group_still_sends_the_species() -> None:
    answers = [
        vote(TIGRINUS),
        vote(TIGRINUS),
        vote(LEOPARDUS),
        vote(kind=AnswerKind.NOT_VISIBLE),
    ]

    judged, against = (judge(answers[:count], _with_a_complete_genus(), RULE) for count in (3, 4))

    # Nobody flags, nobody disagrees and each answer is complete, yet tigrinus needs its species.
    waiting = Spell(answers[2].arrival, holds=True)
    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, GENUS)
    assert (judged.history.flag, judged.history.disagreement) == (waiting, None)
    # One answer against leaves no rank Final, and the genus still names no species (UC-06 V5).
    assert not against.final_ranks
    assert (against.history.flag, against.history.disagreement) == (waiting, None)


def test_a_complete_family_sends_a_species_that_stands_in_no_group() -> None:
    alone = SpeciesGroupId(uuid.UUID(int=904))
    family = Lineage.of(FELIDAE, "Felidae", FAMILY, groups=CAT_GROUPS, species_group=alone)
    cat = Lineage.of(TIGRINUS, "Leopardus tigrinus", SPECIES, groups=CAT_GROUPS)
    listed = cats_with((FELIDAE, family), (TIGRINUS, cat))
    shape = dataclasses.replace(FIELD, species=listed, accepted_ranks={alone: FAMILY})

    judged = judge_cats(shape, TIGRINUS, TIGRINUS, FELIDAE)

    # The family is all that PACHA asks of its author. Tigrinus needs its species in any case.
    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, FAMILY)
    assert reasons_of(judged) == {ReviewReason.FLAG}


def test_a_complete_genus_gives_the_reason_once_the_species_beside_it_agree() -> None:
    answers = [
        vote(TIGRINUS),
        vote(WIEDII, author=901),
        vote(LEOPARDUS),
        vote(TIGRINUS, author=901),
    ]

    judged = judge(answers, _with_a_complete_genus(), RULE)

    # The genus stays Final while the margay becomes a tigrinus, so one reason follows the other
    # at the same arrival and the field never leaves the queue.
    assert judged.history.disagreement == Spell(answers[2].arrival, holds=False)
    assert judged.history.flag == Spell(answers[3].arrival, holds=True)


def test_a_complete_genus_against_the_species_that_leads_is_a_disagreement() -> None:
    accepted = dataclasses.replace(FIELD, accepted_ranks={BIG_CATS: GENUS})

    judged = judge_cats(accepted, TIGRINUS, TIGRINUS, TIGRINUS, PUMA)

    # The genus Puma is all that PACHA asks of a big cat, so its author left nothing open. She
    # disagrees with the three who name tigrinus, and only the family of both is Final.
    assert ranks_of(judged)[0] is FAMILY
    assert reasons_of(judged) == {ReviewReason.ANSWERS_DISAGREE}


@pytest.mark.parametrize(
    ("shape", "reason"),
    [(FIELD, ReviewReason.FLAG), (_with_a_complete_genus(), ReviewReason.ANSWERS_DISAGREE)],
    ids=["the genus leaves its species open", "the genus is complete"],
)
def test_a_species_that_a_genus_sent_waits_for_one_reason_once_another_is_named(
    shape: FieldShape, reason: ReviewReason
) -> None:
    cats = (TIGRINUS, TIGRINUS, LEOPARDUS, WIEDII)

    judged = judge([vote(cat, on_hand=NOBODY) for cat in cats], shape, RULE)

    # Three answers made the genus Final before the margay came. The margay tells the expert more
    # than a complete genus does, and less than a genus whose author could not name the species.
    assert ranks_of(judged)[0] is GENUS
    assert reasons_of(judged) == {reason}


def test_two_species_disagree_beside_a_genus_that_no_group_holds_with_them() -> None:
    judged = judge_cats(_with_a_complete_genus(SMALL_CATS), TIGRINUS, WIEDII, LEOPARDUS)

    # The genus is enough for the two species, and it would be for each answer alone. No single
    # group holds all three answers, so PACHA asks the species, on which the two disagree.
    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, GENUS)
    assert reasons_of(judged) == {ReviewReason.ANSWERS_DISAGREE}


def test_a_genus_written_twice_in_two_groups_sends_its_species() -> None:
    again = value_numbered(324)
    genus = Lineage.of(again, "Leopardus", GENUS, groups=CAT_GROUPS, species_group=BIG_CATS)
    twice = dataclasses.replace(
        FIELD,
        species=cats_with((again, genus)),
        accepted_ranks={SMALL_CATS: GENUS, BIG_CATS: GENUS},
    )

    judged = judge_cats(twice, LEOPARDUS, LEOPARDUS, again)

    # Each answer is complete, and no single group holds all three, so the field stays Open under
    # its Final genus. The experts are told, although nobody named a species.
    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, GENUS)
    assert reasons_of(judged) == {ReviewReason.FLAG}


@pytest.mark.parametrize("other", [WIEDII, PUMA], ids=["another species", "another genus"])
def test_two_cats_go_to_no_expert_before_a_rank_is_final(other: FieldValueId) -> None:
    answers = [vote(value, on_hand=NOBODY) for value in (TIGRINUS, other)]

    assert reasons_of(judge(answers, FIELD, RULE)) == set()


def test_two_species_whose_genus_is_final_go_to_the_experts_until_one_is_final() -> None:
    answers = [vote(TIGRINUS), vote(TIGRINUS), vote(WIEDII), vote(TIGRINUS), vote(TIGRINUS)]
    open_at_first, sent, agreed = (judge(answers[:count], FIELD, RULE) for count in (2, 3, 5))

    assert open_at_first.history.disagreement is None
    assert sent.history.disagreement == Spell(answers[2].arrival, holds=True)
    # No answer holds the species, so annotators who agree may still make it Final (D-702).
    assert (sent.more_annotators, sent.more_experts, sent.needs_another_expert) == (2, 1, False)
    assert agreed.state is FieldState.FINAL
    assert agreed.history.disagreement == Spell(answers[2].arrival, holds=False)


def test_a_species_stays_with_the_experts_while_its_answers_disagree() -> None:
    shape = _with_a_condor()
    third = vote(TIGRINUS, author=901, minute=3)
    answers = [
        vote(TIGRINUS, minute=1),
        vote(WIEDII, author=902, minute=2),
        third,
        vote(UNLISTED, author=903, minute=4),
    ]

    def after(*taken_back: int) -> FieldJudgement:
        # Each of these people answers again, and the new answer gives no vote.
        again = [
            vote(kind=AnswerKind.UNKNOWN, role=None, author=author, minute=minute)
            for minute, author in enumerate(taken_back, start=5)
        ]
        return judge([*answers, *again], shape, RULE)

    disputed, one_against_one, alone = after(), after(903, 901), after(903, 901, 902)

    # The condor leaves no rank Final, and so do two people alone. The field leaves the experts
    # only once nobody disagrees any more (UC-06 V5).
    assert (disputed.final_ranks, one_against_one.final_ranks) == ((), ())
    waiting = Spell(third.arrival, holds=True)
    assert (disputed.history.disagreement, one_against_one.history.disagreement) == (
        waiting,
        waiting,
    )
    assert alone.state is FieldState.OPEN
    assert alone.history.disagreement == Spell(third.arrival, holds=False)
    assert alone.history.flag is None


def test_two_species_stay_with_the_experts_after_an_expert_who_sees_no_cat() -> None:
    cats = [vote(TIGRINUS), vote(TIGRINUS), vote(WIEDII)]

    judged = judge([*cats, vote(kind=AnswerKind.NOT_VISIBLE, role=EXPERT)], FIELD, RULE)

    # Her answer leads the species and leaves no rank Final. The two species still disagree.
    assert (judged.final_ranks, judged.values_ahead) == ((), frozenset({LEOPARDUS}))
    assert judged.history.disagreement == Spell(cats[2].arrival, holds=True)


@pytest.mark.parametrize("kind", [AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])
def test_two_species_whose_genus_is_enough_agree_while_an_answer_without_a_taxon_leads(
    kind: AnswerKind,
) -> None:
    cats = [vote(value, on_hand=ONLY_SELMA) for value in (TIGRINUS, WIEDII)]
    puma = vote(CONCOLOR, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)
    no_taxon = vote(kind=kind, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)

    sent = judge([*cats, puma], GENUS_ACCEPTED, RULE)
    corrected = judge([*cats, puma, no_taxon], GENUS_ACCEPTED, RULE)

    # Only the expert disagreed. The two cats left share a genus that is enough for both, so the
    # field leaves the experts although her new answer leaves no rank Final (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.ANSWERS_DISAGREE}
    assert (corrected.final_ranks, reasons_of(corrected)) == ((), set())


def _around_the_correction(
    shape: FieldShape,
    cats: Sequence[FieldValueId],
    corrected: FieldValueId,
    *,
    flagged: bool = False,
    on_hand: ExpertsOnHand = NOBODY,
) -> tuple[FieldJudgement, FieldJudgement]:
    # Three annotators name the cats, which makes a coarser rank Final, and a fourth sees none,
    # which leaves no rank Final. The first one then corrects her answer. With no active expert, no
    # flag holds the field by itself, so only the wait of each cause keeps it with the experts.
    answers = [
        vote(cat, author=900 + minute, minute=minute, on_hand=on_hand)
        for minute, cat in enumerate(cats, start=1)
    ]
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, minute=4, on_hand=on_hand)
    again = vote(corrected, author=901, minute=5, flagged=flagged, on_hand=on_hand)
    sent = judge([*answers, unseen], shape, RULE)
    after = judge([*answers, unseen, again], shape, RULE)
    assert (sent.final_ranks, after.final_ranks) == ((), ())
    return sent, after


@pytest.mark.parametrize(
    ("shape", "cats", "corrected", "reason"),
    [
        (FIELD, (LEOPARDUS, TIGRINUS, TIGRINUS), TIGRINUS, ReviewReason.FLAG),
        (FIELD, (LEOPARDUS, TIGRINUS, TIGRINUS), WIEDII, ReviewReason.FLAG),
        (FIELD, (WIEDII, TIGRINUS, TIGRINUS), TIGRINUS, ReviewReason.ANSWERS_DISAGREE),
        (GENUS_ACCEPTED, (CONCOLOR, TIGRINUS, TIGRINUS), WIEDII, ReviewReason.ANSWERS_DISAGREE),
        (
            _with_a_complete_genus(),
            (WIEDII, TIGRINUS, LEOPARDUS),
            TIGRINUS,
            ReviewReason.ANSWERS_DISAGREE,
        ),
        (_with_a_complete_genus(), (PUMA, TIGRINUS, LEOPARDUS), TIGRINUS, ReviewReason.FLAG),
        (
            _with_a_complete_genus(BIG_CATS),
            (LEOPARDUS, TIGRINUS, TIGRINUS),
            PUMA,
            ReviewReason.FLAG,
        ),
        (_with_a_complete_genus(), (FELIDAE, TIGRINUS, TIGRINUS), LEOPARDUS, ReviewReason.FLAG),
        (GENUS_ACCEPTED, (FELIDAE, LEOPARDUS, TIGRINUS), WIEDII, ReviewReason.FLAG),
        (GENUS_ACCEPTED, (FELIDAE, LEOPARDUS, TIGRINUS), CONCOLOR, ReviewReason.FLAG),
    ],
    ids=[
        "a genus becomes the species that the others name",
        "a genus becomes another species",
        "a species becomes the one that the others name",
        "another genus becomes the one that is enough",
        "a complete genus stands beside the species that disagreed",
        "a complete genus stands beside the genus that left its species open",
        "a complete genus becomes a complete genus of other cats",
        "a family becomes a complete genus",
        "a genus that is enough for its species stands beside the family",
        "a genus that is enough for its species stands beside a cat of another group",
    ],
)
def test_a_species_leaves_the_experts_once_the_answer_that_sent_it_is_corrected(
    shape: FieldShape,
    cats: Sequence[FieldValueId],
    corrected: FieldValueId,
    reason: ReviewReason,
) -> None:
    sent, left = _around_the_correction(shape, cats, corrected)

    # The cause ends while no rank is Final, so no other cause begins (UC-06 V5).
    assert (reasons_of(sent), reasons_of(left)) == ({reason}, set())


@pytest.mark.parametrize(
    ("shape", "doubtful", "corrected", "reason"),
    [
        (FIELD, WIEDII, TIGRINUS, ReviewReason.ANSWERS_DISAGREE),
        (
            dataclasses.replace(FIELD, accepted_ranks={BIG_CATS: GENUS}),
            PUMA,
            TIGRINUS,
            ReviewReason.ANSWERS_DISAGREE,
        ),
        (_with_a_complete_genus(), LEOPARDUS, TIGRINUS, ReviewReason.FLAG),
        (FIELD, WIEDII, WIEDII, ReviewReason.ANSWERS_DISAGREE),
        (_with_a_complete_genus(), LEOPARDUS, LEOPARDUS, ReviewReason.FLAG),
    ],
    ids=[
        "another species",
        "another genus, complete",
        "the genus of the species, complete",
        "another species, named again with the flag",
        "the genus of the species, named again with the flag",
    ],
)
def test_a_flag_never_takes_over_the_wait_of_the_complete_answer_that_it_corrects(
    shape: FieldShape, doubtful: FieldValueId, corrected: FieldValueId, reason: ReviewReason
) -> None:
    cats = (doubtful, TIGRINUS, TIGRINUS)

    sent, left = _around_the_correction(shape, cats, corrected, flagged=True)

    # The flagged answer gives no vote (D-292), and the two that vote name tigrinus. A waived flag
    # sends the species to the experts only once a rank is Final (UC-37 main.1), and none is.
    assert (reasons_of(sent), reasons_of(left)) == ({reason}, set())


def test_a_doubt_that_becomes_a_flag_keeps_its_place_in_the_queue() -> None:
    cats = (LEOPARDUS, TIGRINUS, TIGRINUS)

    sent, flagged = _around_the_correction(FIELD, cats, TIGRINUS, flagged=True)

    # The genus left the species open as a flag does (UC-02 V3), and its author still doubts.
    assert sent.history.flag is not None
    assert sent.history.flag.holds
    assert flagged.history.flag == sent.history.flag


def test_a_complete_genus_keeps_the_species_whatever_else_comes_and_goes_beside_it() -> None:
    shape, cats = _with_a_complete_genus(SMALL_CATS), (FELIDAE, LEOPARDUS, TIGRINUS)

    sent, corrected = _around_the_correction(shape, cats, WIEDII)

    # The family left the species open too, and its author now names another species. The genus
    # still stands beside tigrinus, and no single group holds the two (UC-06 V5).
    assert sent.history.flag is not None
    assert sent.history.flag.holds
    assert corrected.history.flag == sent.history.flag
    assert reasons_of(corrected) == {ReviewReason.FLAG}


def test_a_complete_genus_keeps_the_species_after_another_animal_led() -> None:
    cats = [vote(value, on_hand=ONLY_SELMA) for value in (TIGRINUS, TIGRINUS, LEOPARDUS)]
    pumas, unseen = (
        [
            vote(*values, kind=kind, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA),
            vote(*values, kind=kind, author=901, on_hand=ONLY_SELMA),
        ]
        for kind, values in ((AnswerKind.VALUE, (CONCOLOR,)), (AnswerKind.NOT_VISIBLE, ()))
    )

    answers = [*cats, *pumas, *unseen]
    sent, led, disputed, left = (
        judge(answers[:count], _with_a_complete_genus(BIG_CATS), RULE) for count in (3, 5, 6, 7)
    )

    # Puma concolor leads for a while and the genus Leopardus stands throughout. One puma left
    # still disagrees, although no rank is Final any more. Once both authors take it back, the
    # genus gives the reason again (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.FLAG}
    assert reasons_of(led) == {ReviewReason.ANSWERS_DISAGREE}
    assert (disputed.final_ranks, reasons_of(disputed)) == ((), {ReviewReason.ANSWERS_DISAGREE})
    assert (left.final_ranks, reasons_of(left)) == ((), {ReviewReason.FLAG})


def test_a_complete_genus_that_arrives_beside_a_doubt_keeps_the_species_after_it() -> None:
    answers = [
        vote(FELIDAE, author=901, on_hand=NOBODY),
        *(vote(value, on_hand=NOBODY) for value in (TIGRINUS, TIGRINUS, LEOPARDUS)),
        *(vote(kind=AnswerKind.NOT_VISIBLE, on_hand=NOBODY) for _ in range(2)),
        vote(TIGRINUS, author=901, on_hand=NOBODY),
    ]

    judged = judge(answers, _with_a_complete_genus(), RULE)

    # The family sent the species first, and the genus came while the family was still Final. No
    # rank is Final once the family's author names tigrinus, and the genus still stands.
    assert not judged.final_ranks
    assert judged.history.flag == Spell(answers[2].arrival, holds=True)


def test_a_complete_genus_begins_no_wait_beside_species_that_already_disagree() -> None:
    cats = (FELIDAE, WIEDII, TIGRINUS, LEOPARDUS)
    answers = [vote(cat, author=900 + at, on_hand=NOBODY) for at, cat in enumerate(cats, start=1)]
    unseen = [vote(kind=AnswerKind.NOT_VISIBLE, on_hand=NOBODY) for _ in range(2)]
    again = [vote(TIGRINUS, author=author, on_hand=NOBODY) for author in (901, 902)]

    judged = judge([*answers, *unseen, *again], _with_a_complete_genus(), RULE)

    # The genus came while the family's doubt and the disagreement waited. Both are taken back
    # while no rank is Final, so nothing sends the species (UC-37 main.1).
    assert (judged.final_ranks, reasons_of(judged)) == ((), set())


@pytest.mark.parametrize(
    "on_hand", [NOBODY, ONLY_SELMA], ids=["no active expert", "one active expert"]
)
def test_answers_that_still_disagree_keep_the_species_once_the_doubt_is_gone(
    on_hand: ExpertsOnHand,
) -> None:
    cats = (LEOPARDUS, TIGRINUS, WIEDII)

    sent, disputed = _around_the_correction(FIELD, cats, TIGRINUS, on_hand=on_hand)

    # Two species stood beside the genus while a rank was Final, and both still stand. The doubt
    # gave the reason, also where it held the field for an active expert.
    assert reasons_of(sent) == {ReviewReason.FLAG}
    assert reasons_of(disputed) == {ReviewReason.ANSWERS_DISAGREE}


def test_two_genera_that_disagreed_keep_the_species_once_the_doubt_is_gone() -> None:
    accepted = dataclasses.replace(FIELD, accepted_ranks={BIG_CATS: GENUS})
    answers = [
        vote(LEOPARDUS, author=901, on_hand=NOBODY),
        vote(LEOPARDUS, author=902, on_hand=NOBODY),
        vote(PUMA, on_hand=NOBODY),
        vote(kind=AnswerKind.NOT_VISIBLE, on_hand=NOBODY),
        vote(TIGRINUS, author=901, on_hand=NOBODY),
        vote(TIGRINUS, author=902, on_hand=NOBODY),
    ]

    sent, corrected = (judge(answers[:count], accepted, RULE) for count in (3, 6))

    # The two genera disagreed while the family was Final, before anybody named a species. The
    # genus Puma is complete, so only the disagreement is left (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.FLAG}
    assert (corrected.final_ranks, reasons_of(corrected)) == ((), {ReviewReason.ANSWERS_DISAGREE})


def test_species_that_disagree_wait_once_a_sensitive_species_gives_the_reason_no_more() -> None:
    marked = dataclasses.replace(FIELD, sensitive_values=frozenset({TIGRINUS}))
    answers = [
        vote(TIGRINUS, author=901, on_hand=ONLY_SELMA),
        vote(TIGRINUS, on_hand=ONLY_SELMA),
        vote(TIGRINUS, on_hand=ONLY_SELMA),
        vote(WIEDII, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA),
        *(vote(kind=AnswerKind.NOT_VISIBLE, on_hand=ONLY_SELMA) for _ in range(3)),
        vote(WIEDII, author=901, on_hand=ONLY_SELMA),
    ]

    sent, corrected = (judge(answers[:count], marked, RULE) for count in (7, 8))

    # The expert's margay made the genus Final beside three tigrinus. Now the margay leads with
    # her answer, so tigrinus waits for no expert, and the two species still disagree (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.SENSITIVE_SPECIES}
    assert (corrected.final_ranks, reasons_of(corrected)) == ((), {ReviewReason.ANSWERS_DISAGREE})


def test_a_species_leaves_the_experts_once_a_version_accepts_the_genus_that_sent_it() -> None:
    answers = [
        vote(LEOPARDUS, minute=1, on_hand=ONLY_SELMA),
        vote(TIGRINUS, minute=2, on_hand=ONLY_SELMA),
        vote(TIGRINUS, minute=3, on_hand=ONLY_SELMA),
        vote(kind=AnswerKind.NOT_VISIBLE, minute=4, on_hand=ONLY_SELMA),
    ]
    accepting = version_at(5, RuleVersion(RULE, accepted_ranks={SMALL_CATS: GENUS}))

    judged = judge(answers, FIELD, RuleVersions(RuleVersion(RULE), (accepting,)))

    # Three agree on the genus, which is enough now. The fourth answer keeps it from Final, and no
    # answer leaves a finer rank open.
    assert (judged.state, reasons_of(judged)) == (FieldState.OPEN, set())


@pytest.mark.parametrize(
    ("flagged_at", "reason"),
    [(5, ReviewReason.FLAG), (7, ReviewReason.ANSWERS_DISAGREE)],
    ids=["the genus stays final", "no rank stays final"],
)
def test_a_waived_flag_gives_the_reason_only_where_a_rank_is_final_after_it(
    flagged_at: int, reason: ReviewReason
) -> None:
    cats = [
        vote(value, minute=minute, on_hand=NOBODY)
        for minute, value in enumerate((*[TIGRINUS] * 3, WIEDII), start=1)
    ]
    flagged = vote(TIGRINUS, minute=flagged_at, flagged=True, on_hand=NOBODY)
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, minute=6, on_hand=NOBODY)

    judged = judge([*cats, flagged, unseen], FIELD, RULE)

    # The flag asks 4.18 points of the genus, which leads by 5.55 before «not visible» and by 4.16
    # after it. The two species disagree since the fourth answer, whatever the flag says.
    assert not judged.final_ranks
    assert reasons_of(judged) == {reason}


def test_a_species_that_was_final_goes_to_the_experts_only_after_a_rank_is_final_again() -> None:
    shape = _with_a_condor()
    answers = [
        vote(TIGRINUS, minute=1),
        vote(TIGRINUS, minute=2),
        vote(WIEDII, author=901, minute=3),
        vote(TIGRINUS, author=901, minute=4),
        vote(UNLISTED, minute=5),
    ]

    agreed, reopened = (judge(answers[:count], shape, RULE) for count in (4, 5))

    # The third person corrects her margay, so the species is Final and the wait ends. The condor
    # reopens the field with no rank Final, and annotators may finish it again.
    ended = Spell(answers[2].arrival, holds=False)
    assert (agreed.state, agreed.history.disagreement) == (FieldState.FINAL, ended)
    assert (reopened.state, reopened.final_ranks) == (FieldState.OPEN, ())
    assert reopened.history.disagreement == ended


def test_two_species_whose_genus_is_enough_go_to_no_expert() -> None:
    judged = judge_cats(GENUS_ACCEPTED, TIGRINUS, TIGRINUS, WIEDII)

    assert (judged.state, judged.history.disagreement) == (FieldState.FINAL, None)


@pytest.mark.parametrize(
    ("named", "flagged"), [(LEOPARDUS, False), (TIGRINUS, True)], ids=["the genus", "a flag"]
)
def test_a_doubt_beside_two_species_sends_them_for_that_reason_alone(
    named: FieldValueId, *, flagged: bool
) -> None:
    answers = [vote(TIGRINUS), vote(WIEDII), vote(TIGRINUS), vote(named, flagged=flagged)]

    judged = judge(answers, FIELD, RULE)

    assert judged.history.flag == Spell(answers[3].arrival, holds=True)
    assert judged.history.disagreement == Spell(answers[2].arrival, holds=False)


@pytest.mark.parametrize("named", [WIEDII, LEOPARDUS], ids=["another species", "the genus"])
def test_a_sensitive_species_that_two_annotators_name_goes_for_that_reason_alone(
    named: FieldValueId,
) -> None:
    strict = dataclasses.replace(_with_a_complete_genus(), sensitive_values=frozenset({TIGRINUS}))
    answers = [*[vote(TIGRINUS) for _ in range(3)], vote(named, role=EXPERT)]

    judged = judge(answers, strict, RULE)

    # The expert's answer makes the genus Final, and tigrinus still leads without an expert.
    assert ranks_of(judged)[0] is GENUS
    assert judged.history.sensitive == Spell(answers[1].arrival, holds=True)
    assert reasons_of(judged) == {ReviewReason.SENSITIVE_SPECIES}


@pytest.mark.parametrize(
    ("doubt", "agreeing", "reasons"),
    [
        (vote(TIGRINUS, flagged=True, minute=1), 1, {ReviewReason.FLAG}),
        (
            vote(TIGRINUS, flagged=True, minute=1),
            2,
            {ReviewReason.FLAG, ReviewReason.SENSITIVE_SPECIES},
        ),
        (
            vote(PUMA, role=EXPERT, minute=1),
            2,
            {ReviewReason.FLAG, ReviewReason.SENSITIVE_SPECIES},
        ),
    ],
    ids=["one beside a flag", "two beside a flag", "two beside an expert's genus"],
)
def test_two_who_agree_without_a_flag_send_a_sensitive_species_beside_a_doubt(
    doubt: CountedAnswer, agreeing: int, reasons: set[ReviewReason]
) -> None:
    marked = dataclasses.replace(FIELD, sensitive_values=frozenset({TIGRINUS}))
    plain = [vote(TIGRINUS, minute=minute) for minute in range(2, 2 + agreeing)]

    judged = judge([doubt, *plain], marked, RULE)

    # A flagged answer gives no vote (D-292), so its author is none of the two who must agree
    # (D-944). The doubt keeps a reason of its own beside theirs.
    assert reasons_of(judged) == reasons


def test_two_annotators_who_agree_on_a_genus_keep_a_sensitive_field_with_the_experts() -> None:
    third = value_numbered(323)
    puma = Lineage.of(third, "Puma pumoides", SPECIES, groups=CAT_GROUPS, species_group=BIG_CATS)
    strict = dataclasses.replace(
        GENUS_ACCEPTED,
        species=cats_with((third, puma)),
        sensitive_values=frozenset({TIGRINUS}),
    )
    answers = [vote(TIGRINUS), vote(WIEDII, author=901)]
    pumas = [vote(CONCOLOR), vote(YAGOUAROUNDI), vote(third)]
    taken_back = vote(kind=AnswerKind.NOT_VISIBLE, author=901)

    outvoted = judge([*answers, *pumas], strict, RULE)
    withdrawn = judge([*answers, *pumas, taken_back], strict, RULE)

    # The genus is enough for the two small cats, and the three pumas make PACHA ask the species,
    # where no two people agree. The two still agree, so the field waits for an expert and takes
    # no annotator (D-944), until one of them takes her answer back.
    assert outvoted.history.sensitive == Spell(answers[1].arrival, holds=True)
    assert outvoted.more_annotators == 0
    assert withdrawn.history.sensitive == Spell(answers[1].arrival, holds=False)


@pytest.mark.parametrize(
    ("answers", "agreed"),
    [
        ([vote(TIGRINUS), vote(WIEDII), vote(CONCOLOR)], 2),
        ([vote(TIGRINUS), vote(LEOPARDUS)], 2),
        ([vote(CONCOLOR), vote(YAGOUAROUNDI)], 1),
        ([vote(TIGRINUS), vote(CONCOLOR)], 1),
        ([vote(TIGRINUS), vote(WIEDII, role=EXPERT)], 1),
        ([vote(kind=AnswerKind.NOT_VISIBLE)] * 2, 0),
    ],
    ids=[
        "two species of a genus that is enough",
        "a species and its genus",
        "two species of a genus that is not enough",
        "two species that share the family alone",
        "an expert is no annotator",
        "not visible names no taxon",
    ],
)
def test_annotators_agree_on_a_taxon_that_needs_no_finer_rank(
    answers: Sequence[CountedAnswer], agreed: int
) -> None:
    listed, accepted = cats_with(), GENUS_ACCEPTED.accepted_ranks

    assert annotators_agreeing(answers, listed, accepted) == agreed
