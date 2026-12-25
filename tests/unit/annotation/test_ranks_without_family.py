"""Which answers disagree where the species list leaves a rank out of a row (UC-43 V2).

A coordinator may add a species with no family, order or class. Its answers still agree with those
of another species of its genus, where one group holds the two and the genus is enough (D-293,
D-702). They agree with no other animal. The family is enough for a small cat, and the order for a
bat. `tests.support.cats` gives the rest of the list and the points of each answer.
"""

import dataclasses
import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.ranks import answers_disagree
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Rule
from pacha.annotation.consensus.taxa import Lineage, taxon_named
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, ReviewReason
from pacha.shared_kernel.identifiers import FieldValueId, SpeciesGroupId
from tests.support.cats import (
    CANIDAE_TAXON,
    CLASS,
    CONCOLOR,
    EXPERT,
    FAMILY,
    FIELD,
    GENUS,
    MAMMALIA_TAXON,
    NOBODY,
    ONLY_SELMA,
    ORDER,
    RULE,
    SELMA,
    SMALL_CATS,
    SPECIES,
    TIGRINUS,
    UNLISTED,
    UNPLACED_FOX,
    WIEDII,
    cats_with,
    judge_cats,
    ranks_of,
    reasons_of,
    value_numbered,
)
from tests.support.votes import vote

_BUSH_DOG: Final = Lineage.of(
    UNLISTED,
    "Speothos venaticus",
    SPECIES,
    groups={CLASS: MAMMALIA_TAXON},
    species_group=SMALL_CATS,
)
"""A dog that the list places in no family. It shares the group of the small cats, whose family is
enough, so only the missing family sets it apart from a cat."""


def _listing(value: FieldValueId, row: Lineage) -> FieldShape:
    # The list with this row, where the family is enough for a small cat.
    return dataclasses.replace(
        FIELD, species=cats_with((value, row)), accepted_ranks={SMALL_CATS: FAMILY}
    )


def _with_a_margay(species_group: SpeciesGroupId | None) -> FieldShape:
    margay = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups={}, species_group=species_group)
    return _listing(WIEDII, margay)


def _annotators_name(
    *cats: FieldValueId, on_hand: ExpertsOnHand = ONLY_SELMA
) -> list[CountedAnswer]:
    return [vote(cat, on_hand=on_hand) for cat in cats]


def _annotators_see_none(
    number: int, *, on_hand: ExpertsOnHand = ONLY_SELMA
) -> list[CountedAnswer]:
    return [vote(kind=AnswerKind.NOT_VISIBLE, on_hand=on_hand) for _ in range(number)]


def test_two_species_of_a_genus_agree_at_a_family_that_the_list_gives_one_of_them() -> None:
    cats = [*_annotators_see_none(3), *_annotators_name(*[TIGRINUS] * 4, WIEDII)]
    puma = vote(CONCOLOR, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)
    shape = _with_a_margay(SMALL_CATS)

    # Ten annotators' answers come before the experts here, so these eight do not send the field
    # to the experts by their number alone (D-986).
    patient = Rule.of(dataclasses.replace(DEFAULT_RULE, answers_before_experts=10))
    sent = judge([*cats, puma], shape, patient)
    corrected = judge([*cats, puma, unseen], shape, patient)

    # One group holds both species and accepts the family, so the genus that they share is enough
    # too. The field therefore leaves the experts once the expert takes her puma back (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.ANSWERS_DISAGREE}
    assert (corrected.final_ranks, reasons_of(corrected)) == ((), set())


def test_two_species_disagree_under_a_final_genus_that_is_not_enough_for_both() -> None:
    marked = dataclasses.replace(_with_a_margay(None), sensitive_values=frozenset({TIGRINUS}))
    answers = [
        *_annotators_see_none(2, on_hand=NOBODY),
        *_annotators_name(*[TIGRINUS] * 5, WIEDII, on_hand=NOBODY),
    ]

    judged = judge(answers, marked, RULE)

    # Six agree on the genus, and no group holds both species, so the Final genus leaves the
    # species open, on which the two disagree (UC-37 main.1). Without «not visible», tigrinus and
    # its family would be Final too, and that family is enough for tigrinus alone.
    assert ranks_of(judged) == [GENUS, FAMILY, ORDER, CLASS]
    assert reasons_of(judged) == {ReviewReason.ANSWERS_DISAGREE}


def test_a_flagged_answer_never_changes_the_rank_at_which_the_others_disagree() -> None:
    cats = _annotators_name(TIGRINUS, TIGRINUS, WIEDII)
    flagged = vote(TIGRINUS, author=901, flagged=True, on_hand=ONLY_SELMA)
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, author=901, on_hand=ONLY_SELMA)
    answers = [*cats, flagged, unseen]

    sent, doubted, corrected = (
        judge(answers[:count], _with_a_margay(None), RULE) for count in (3, 4, 5)
    )

    # The flag holds every rank of the field for the expert, and it gives no vote (D-292). No
    # group holds the two species that the other three name, so those three go on disagreeing. The
    # field waits for that reason once the flag is gone (UC-06 V5).
    assert reasons_of(sent) == {ReviewReason.ANSWERS_DISAGREE}
    assert reasons_of(doubted) == {ReviewReason.FLAG}
    assert (corrected.final_ranks, reasons_of(corrected)) == (
        (),
        {ReviewReason.ANSWERS_DISAGREE},
    )


def test_two_species_that_no_group_holds_disagree_once_no_rank_is_final() -> None:
    cats = _annotators_name(TIGRINUS, WIEDII)
    second = vote(TIGRINUS, author=901, on_hand=ONLY_SELMA)
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, author=901, on_hand=ONLY_SELMA)

    sent, corrected = (
        judge(answers, _with_a_margay(None), RULE)
        for answers in ([*cats, second], [*cats, second, unseen])
    )

    # The family is enough for the tigrinus that is left and not for the wiedii, although the two
    # share a genus. Neither of them was taken back, so the field stays doubtful (UC-06 V5).
    assert (ranks_of(sent)[0], reasons_of(sent)) == (GENUS, {ReviewReason.ANSWERS_DISAGREE})
    assert (corrected.final_ranks, reasons_of(corrected)) == (
        (),
        {ReviewReason.ANSWERS_DISAGREE},
    )


def test_three_bats_disagree_where_each_pair_agrees_at_another_rank() -> None:
    lituratus, perspicillata, jamaicensis = (value_numbered(each) for each in (331, 332, 333))
    bats = SpeciesGroupId(uuid.UUID(int=903))
    family = {FAMILY: taxon_named(FAMILY, "Phyllostomidae")}
    order = {ORDER: taxon_named(ORDER, "Chiroptera")}
    rows = [
        (value, Lineage.of(value, name, SPECIES, groups=groups, species_group=bats))
        for value, name, groups in (
            (lituratus, "Artibeus lituratus", {**order, CLASS: MAMMALIA_TAXON}),
            (perspicillata, "Carollia perspicillata", {**family, **order, CLASS: MAMMALIA_TAXON}),
            (jamaicensis, "Artibeus jamaicensis", {**family, CLASS: MAMMALIA_TAXON}),
        )
    ]
    shape = dataclasses.replace(FIELD, species=cats_with(*rows), accepted_ranks={bats: ORDER})
    named = _annotators_name(lituratus, lituratus, perspicillata, jamaicensis)
    unseen = vote(kind=AnswerKind.NOT_VISIBLE, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)

    sent, answered = (judge(answers, shape, RULE) for answers in (named, [*named, unseen]))

    # The two Artibeus share their genus, perspicillata shares its order with one of them and its
    # family with the other, and the four answers share the class alone, which is not enough. The
    # species therefore goes to the experts (UC-37 main.1). It waits there after an expert sees no
    # bat, because none of the four was taken back (UC-06 V5).
    assert (ranks_of(sent), reasons_of(sent)) == ([CLASS], {ReviewReason.ANSWERS_DISAGREE})
    assert (answered.final_ranks, reasons_of(answered)) == (
        (),
        {ReviewReason.ANSWERS_DISAGREE},
    )


def test_two_animals_disagree_at_a_family_that_the_list_gives_one_of_them() -> None:
    judged = judge_cats(_listing(UNLISTED, _BUSH_DOG), TIGRINUS, TIGRINUS, UNLISTED)

    # The three share the class alone. The list does not say that the bush dog is a cat, so it
    # stands against tigrinus at the family, and the experts are told (UC-37 main.1).
    assert ranks_of(judged) == [CLASS]
    assert reasons_of(judged) == {ReviewReason.ANSWERS_DISAGREE}


@pytest.mark.parametrize("other", [TIGRINUS, UNLISTED], ids=["a cat", "a dog without a family"])
def test_an_animal_without_a_family_disagrees_there_with_every_other(other: FieldValueId) -> None:
    fox = Lineage.of(
        UNPLACED_FOX, "Lycalopex sechurae", SPECIES, groups={}, species_group=SMALL_CATS
    )
    listed = cats_with((UNLISTED, _BUSH_DOG), (UNPLACED_FOX, fox))
    votes = [vote(UNPLACED_FOX), vote(other)]

    assert answers_disagree(votes, listed, {SMALL_CATS: FAMILY})


def test_two_species_of_a_genus_agree_at_the_family_where_the_list_gives_them_two() -> None:
    stray = Lineage.of(
        WIEDII,
        "Leopardus wiedii",
        SPECIES,
        groups={FAMILY: CANIDAE_TAXON},
        species_group=SMALL_CATS,
    )
    votes = [vote(TIGRINUS), vote(WIEDII)]

    assert not answers_disagree(votes, cats_with((WIEDII, stray)), {SMALL_CATS: FAMILY})
