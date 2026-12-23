"""The vote on a species field at each rank: which ranks are Final and what the others need.

`tests.support.cats` gives the species list and the points of each answer. What sends a species to
the experts lies in `test_rank_waits`.
"""

import dataclasses
from collections.abc import Sequence
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.annotation.consensus.judgement import (
    RuleVersion,
    RuleVersions,
    judge,
)
from pacha.annotation.consensus.ranks import agrees_with, answers_disagree
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape
from pacha.annotation.consensus.taxa import (
    RANKS,
    Lineage,
    SpeciesList,
    Taxon,
    reaches,
    taxon_named,
)
from pacha.annotation.subscriber import REBUILT
from pacha.shared_kernel.bus import EVERY_ROW
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    FinalKind,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldValueId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.cats import (
    BIG_CATS,
    CANIDAE_TAXON,
    CARNIVORA_TAXON,
    CAT_GROUPS,
    CLASS,
    CONCOLOR,
    CULPAEUS,
    EXPERT,
    FAMILY,
    FELIDAE,
    FELIDAE_TAXON,
    FIELD,
    GENUS,
    GENUS_ACCEPTED,
    LEOPARDUS,
    LINEAGES,
    MAMMALIA_TAXON,
    NOBODY,
    ORDER,
    PUMA,
    RULE,
    SMALL_CATS,
    SPECIES,
    TIGRINUS,
    UNLISTED,
    UNPLACED_FOX,
    WIEDII,
    YAGOUAROUNDI,
    cats_with,
    judge_cats,
    ranks_of,
    value_numbered,
    version_at,
)
from tests.support.votes import vote

# --- Each rank becomes Final on its own (D-293, D-702)


def test_two_species_of_one_genus_make_the_genus_final_and_leave_the_species_open() -> None:
    judged = judge_cats(FIELD, TIGRINUS, TIGRINUS, WIEDII)

    assert (judged.state, judged.final_kind, judged.final_values) == (
        FieldState.OPEN,
        None,
        frozenset(),
    )
    assert [(each.rank, each.value) for each in judged.final_ranks] == [
        (GENUS, LEOPARDUS),
        (FAMILY, FELIDAE),
        (ORDER, None),
        (CLASS, None),
    ]
    # PACHA still asks the species, where tigrinus leads by one annotator's points: two more
    # annotators take the lead from 1.39 to 4.16, past 2.94.
    assert (judged.lead, judged.answers_still_needed) == (1_386_294, 2)
    assert judged.values_ahead == frozenset({TIGRINUS})


def test_a_rank_needs_three_people_and_the_lead_of_the_rule() -> None:
    assert ranks_of(judge_cats(FIELD, TIGRINUS, WIEDII)) == []
    # Three against one lead by 2.77 at the genus, below 2.94, and all four agree on the family.
    assert ranks_of(judge_cats(FIELD, TIGRINUS, WIEDII, LEOPARDUS, CONCOLOR)) == [
        FAMILY,
        ORDER,
        CLASS,
    ]


def test_answers_that_share_only_the_order_make_the_order_and_the_class_final() -> None:
    judged = judge_cats(FIELD, TIGRINUS, CONCOLOR, CULPAEUS)

    assert [(each.rank, each.taxon) for each in judged.final_ranks] == [
        (ORDER, str(CARNIVORA_TAXON)),
        (CLASS, str(MAMMALIA_TAXON)),
    ]


def test_a_coarser_answer_supports_no_species() -> None:
    cats = (TIGRINUS, TIGRINUS, LEOPARDUS)

    judged, asked = judge_cats(GENUS_ACCEPTED, *cats), judge_cats(FIELD, *cats)

    # Three people agree on the genus, and only two of them name the species.
    assert ranks_of(judged)[0] is GENUS
    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({LEOPARDUS}))
    # Where PACHA asks the species, tigrinus is the value ahead of the Open field (D-530).
    assert (asked.state, asked.values_ahead) == (FieldState.OPEN, frozenset({TIGRINUS}))


def test_a_species_that_is_final_carries_its_genus_though_two_pumas_split_the_votes() -> None:
    judged = judge_cats(FIELD, *[TIGRINUS] * 5, *[CONCOLOR] * 2, *[YAGOUAROUNDI] * 2)

    # Tigrinus leads each puma by 4.16 points. Leopardus leads Puma by only 1.39, yet agreement
    # at one rank is agreement at every rank above it (D-293).
    assert judged.state is FieldState.FINAL
    assert [(each.rank, each.value) for each in judged.final_ranks][:2] == [
        (SPECIES, TIGRINUS),
        (GENUS, LEOPARDUS),
    ]


def test_a_rank_takes_its_name_from_the_agreeing_values_that_have_one() -> None:
    unplaced = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups={}, species_group=SMALL_CATS)
    shape = dataclasses.replace(FIELD, species=cats_with((WIEDII, unplaced)))

    # The list gives wiedii no family. The genus that the three agree on holds tigrinus too, and
    # tigrinus belongs to Felidae.
    assert ranks_of(judge_cats(shape, TIGRINUS, TIGRINUS, WIEDII)) == [GENUS, FAMILY, ORDER, CLASS]


def test_a_final_species_without_a_family_takes_none_from_the_cats_against_it() -> None:
    cats = (TIGRINUS, WIEDII, LEOPARDUS, CONCOLOR, YAGOUAROUNDI, PUMA)
    foxes = [vote(UNPLACED_FOX), vote(UNPLACED_FOX, role=EXPERT)]

    judged = judge([*foxes, *(vote(cat) for cat in cats)], FIELD, RULE)

    # The fox leads each cat by 3.48 points, and the six cats together lead it by 3.45 at the
    # family. Nobody knows the fox's family, so Felidae is no rank of a field Final as the fox.
    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({UNPLACED_FOX}))
    assert ranks_of(judged) == [SPECIES, GENUS]


# --- The accepted rank decides when PACHA stops asking (D-294, D-702)


@pytest.mark.parametrize(
    ("accepted", "state", "values"),
    [
        (SPECIES, FieldState.OPEN, frozenset()),
        (GENUS, FieldState.FINAL, frozenset({LEOPARDUS})),
        (FAMILY, FieldState.FINAL, frozenset({LEOPARDUS})),
    ],
)
def test_the_field_is_final_once_its_settled_rank_is_the_accepted_one_or_finer(
    accepted: TaxonRank, state: FieldState, values: frozenset[FieldValueId]
) -> None:
    shape = dataclasses.replace(FIELD, accepted_ranks={SMALL_CATS: accepted})

    judged = judge_cats(shape, TIGRINUS, WIEDII, LEOPARDUS)

    assert (judged.state, judged.final_values) == (state, values)


def test_a_field_final_at_a_genus_that_the_list_lacks_names_it_by_its_taxon_alone() -> None:
    listed = {value: each for value, each in LINEAGES.items() if value != LEOPARDUS}
    shape = dataclasses.replace(GENUS_ACCEPTED, species=SpeciesList(listed))

    judged = judge_cats(shape, TIGRINUS, TIGRINUS, WIEDII)

    assert (judged.state, judged.final_kind) == (FieldState.FINAL, FinalKind.VALUE)
    assert judged.final_values == frozenset()
    assert (judged.final_ranks[0].taxon, judged.final_ranks[0].value) == ("genus leopardus", None)
    # The screen names the genus by the values that the answers for it gave.
    assert [each.option for each in judged.options] == [f"{TIGRINUS},{WIEDII}"]


def test_values_of_two_groups_wait_for_the_species() -> None:
    both = dataclasses.replace(FIELD, accepted_ranks={SMALL_CATS: FAMILY, BIG_CATS: FAMILY})

    assert judge_cats(both, TIGRINUS, WIEDII, LEOPARDUS).state is FieldState.FINAL
    # The family is Final, and no single group holds the three values that agree on it.
    judged = judge_cats(both, TIGRINUS, WIEDII, CONCOLOR)
    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, FAMILY)


def test_a_value_in_no_group_waits_for_the_species() -> None:
    alone = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups=CAT_GROUPS)
    shape = dataclasses.replace(GENUS_ACCEPTED, species=cats_with((WIEDII, alone)))

    # The genus is enough for tigrinus alone, and no single group holds both species.
    judged = judge_cats(shape, TIGRINUS, TIGRINUS, WIEDII)

    assert (judged.state, ranks_of(judged)[0]) == (FieldState.OPEN, GENUS)


def test_the_group_of_the_settled_rank_decides_and_not_the_group_of_a_coarser_one() -> None:
    stray = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups={})
    shape = dataclasses.replace(
        FIELD, species=cats_with((WIEDII, stray)), accepted_ranks={SMALL_CATS: FAMILY}
    )

    judged = judge_cats(shape, TIGRINUS, TIGRINUS, LEOPARDUS, LEOPARDUS, WIEDII)

    # Four small cats make Felidae Final, where their family is enough. The settled rank is the
    # genus, on which wiedii agrees too, and wiedii stands in no group (D-702).
    assert (judged.state, ranks_of(judged)[:2]) == (FieldState.OPEN, [GENUS, FAMILY])


def test_an_open_field_asks_no_rank_above_the_one_that_is_final() -> None:
    stray = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups={})
    shape = dataclasses.replace(
        FIELD, species=cats_with((WIEDII, stray)), accepted_ranks={SMALL_CATS: FAMILY}
    )
    answers = (TIGRINUS, TIGRINUS, LEOPARDUS, WIEDII)

    judged = judge_cats(shape, *answers)
    after = [judge_cats(shape, *answers, *[TIGRINUS] * more).state for more in (1, 2)]

    # The genus is Final, and wiedii stands in no group, so PACHA asks the species. The family
    # lacks one answer only, yet it would finish nothing: the field keeps its finest Final rank.
    assert ranks_of(judged)[0] is GENUS
    assert (judged.answers_still_needed, judged.more_annotators) == (2, 2)
    assert after == [FieldState.OPEN, FieldState.FINAL]


def test_an_open_field_asks_the_coarsest_rank_that_would_make_it_final() -> None:
    answers = (CONCOLOR, TIGRINUS, WIEDII)

    judged = judge_cats(GENUS_ACCEPTED, *answers)
    after = [judge_cats(GENUS_ACCEPTED, *answers, *[TIGRINUS] * more).state for more in (1, 2)]

    # Only the family is Final. The genus is enough for a small cat and lacks two answers, one
    # fewer than the species lacks.
    assert ranks_of(judged)[0] is FAMILY
    assert (judged.answers_still_needed, judged.more_annotators) == (2, 2)
    assert after == [FieldState.OPEN, FieldState.FINAL]


@pytest.mark.parametrize(
    ("accepted", "name", "family", "order"),
    [
        (ORDER, "Lycalopex culpaeus", "Canidae", "Carnivora"),
        (CLASS, "Mazama rufina", "Cervidae", "Artiodactyla"),
    ],
    ids=["a fox shares the order", "a deer shares the class"],
)
def test_an_open_field_asks_a_rank_above_the_family_where_one_group_accepts_it(
    accepted: TaxonRank, name: str, family: str, order: str
) -> None:
    groups = {
        FAMILY: taxon_named(FAMILY, family),
        ORDER: taxon_named(ORDER, order),
        CLASS: MAMMALIA_TAXON,
    }
    other = Lineage.of(UNLISTED, name, SPECIES, groups=groups, species_group=SMALL_CATS)
    listed, ranks = cats_with((UNLISTED, other)), {SMALL_CATS: accepted}
    shape = dataclasses.replace(FIELD, species=listed, accepted_ranks=ranks)
    votes = [vote(TIGRINUS), vote(UNLISTED)]

    # The two tie at every finer rank and agree at the accepted one, which lacks one answer.
    assert judge(votes, shape, RULE).answers_still_needed == 1
    assert not answers_disagree(votes, listed, ranks)


def test_the_newest_version_of_the_rule_gives_the_accepted_rank() -> None:
    answers = [vote(TIGRINUS, minute=1), vote(TIGRINUS, minute=2), vote(WIEDII, minute=3)]
    plain, genus = RuleVersion(RULE), RuleVersion(RULE, accepted_ranks={SMALL_CATS: GENUS})

    def under(*later: tuple[ArrivalKey, RuleVersion]) -> FieldState:
        return judge(answers, FIELD, RuleVersions(plain, later)).state

    assert under() is FieldState.OPEN
    assert under(version_at(10, genus)) is FieldState.FINAL
    assert under(version_at(10, genus), version_at(20, plain)) is FieldState.OPEN


# --- What a coarser answer says at the finer ranks


def test_a_coarser_answer_for_another_taxon_counts_against_the_species() -> None:
    accepted = dataclasses.replace(FIELD, accepted_ranks={BIG_CATS: GENUS})

    three = judge_cats(accepted, TIGRINUS, TIGRINUS, TIGRINUS, PUMA)
    four = judge_cats(accepted, TIGRINUS, TIGRINUS, TIGRINUS, TIGRINUS, PUMA)

    assert (three.state, three.lead) == (FieldState.OPEN, 2_772_588)
    assert [(each.option, each.points) for each in three.options] == [
        (str(TIGRINUS), 4_158_882),
        (str(PUMA), 1_386_294),
    ]
    assert (four.state, four.final_values) == (FieldState.FINAL, frozenset({TIGRINUS}))


def test_a_genus_that_outweighs_the_species_leads_no_species() -> None:
    accepted = dataclasses.replace(FIELD, accepted_ranks={BIG_CATS: GENUS})

    judged = judge_cats(accepted, TIGRINUS, PUMA, PUMA, PUMA, PUMA)

    # Four answer Puma, so the one answer for a species trails by three annotators' points, and
    # the genus, which leads, is what an export of open fields takes (D-530).
    assert (judged.state, judged.values_ahead) == (FieldState.FINAL, frozenset())
    assert judged.final_values == frozenset({PUMA})
    behind = judge_cats(FIELD, TIGRINUS, PUMA, PUMA)
    assert (behind.state, behind.lead, behind.values_ahead) == (
        FieldState.OPEN,
        -1_386_294,
        frozenset({PUMA}),
    )
    assert [each.option for each in behind.options] == [str(TIGRINUS), str(PUMA)]


def test_a_species_that_nobody_named_counts_the_genus_that_will_stand_against_it() -> None:
    genera = [vote(value, on_hand=NOBODY) for value in (LEOPARDUS, PUMA)]
    species = [vote(TIGRINUS, on_hand=NOBODY) for _ in range(5)]

    none, four, five = (judge([*genera, *species[:n]], FIELD, RULE) for n in (0, 4, 5))

    # The genus Puma stands against any species of Leopardus. The waiver asks 4.18 points, and
    # four answers for tigrinus lead that genus by 4.16.
    assert none.answers_still_needed == 5
    assert (four.state, four.answers_still_needed) == (FieldState.OPEN, 1)
    assert five.state is FieldState.FINAL


@pytest.mark.parametrize(
    ("values", "answers_behind"),
    [
        ((LEOPARDUS,), 0),
        ((LEOPARDUS, FELIDAE), 0),
        ((LEOPARDUS, PUMA), 1),
        ((LEOPARDUS, PUMA, PUMA), 1),
        ((LEOPARDUS, LEOPARDUS, PUMA, PUMA, PUMA), 2),
    ],
)
def test_a_species_that_nobody_named_starts_behind_the_genera_that_disagree(
    values: Sequence[FieldValueId], answers_behind: int
) -> None:
    # The next answers agree with the genus that leads, so only the other genus stands against.
    assert judge_cats(FIELD, *values).lead == -1_386_294 * answers_behind


def test_a_species_outside_the_final_genus_is_not_ahead() -> None:
    pumas = (CONCOLOR, CONCOLOR, YAGOUAROUNDI, YAGOUAROUNDI, PUMA)

    judged = judge([vote(TIGRINUS, role=EXPERT), *(vote(each) for each in pumas)], FIELD, RULE)

    # The expert's tigrinus leads each puma species by 0.70 points, and the genus Puma is Final
    # with a lead of 3.46. An export records that genus until its species is Final (D-293, D-530).
    assert judged.options[0].option == str(TIGRINUS)
    assert judged.final_ranks[0].value == PUMA
    assert judged.values_ahead == frozenset({PUMA})


@pytest.mark.parametrize(
    ("values", "ahead"), [((TIGRINUS,), TIGRINUS), ((TIGRINUS, WIEDII), LEOPARDUS)]
)
def test_the_finest_value_that_leads_is_ahead_while_no_rank_is_final(
    values: Sequence[FieldValueId], ahead: FieldValueId
) -> None:
    judged = judge_cats(FIELD, *values)

    # Two species that tie put neither ahead, and both belong to the genus that leads (D-530).
    assert (judged.final_ranks, judged.values_ahead) == ((), frozenset({ahead}))


def test_the_genus_of_the_leader_says_nothing_against_it() -> None:
    judged = judge_cats(GENUS_ACCEPTED, TIGRINUS, TIGRINUS, TIGRINUS, LEOPARDUS)

    assert (judged.state, judged.lead, judged.final_values) == (
        FieldState.FINAL,
        4_158_882,
        frozenset({TIGRINUS}),
    )


def test_a_species_without_a_family_counts_at_no_rank_above_its_genus() -> None:
    alone = judge_cats(FIELD, UNPLACED_FOX, UNPLACED_FOX, UNPLACED_FOX)
    beside = judge_cats(FIELD, TIGRINUS, CONCOLOR, FELIDAE, UNPLACED_FOX)

    assert ranks_of(alone) == [SPECIES, GENUS]
    # Three name the family Felidae. The list cannot say whether the fox belongs to it, so the
    # fox stays against it, and 2.77 points are too few.
    assert ranks_of(beside) == []


def test_two_genera_without_a_family_do_not_stand_together_against_one() -> None:
    bush_dog = value_numbered(320)
    unplaced = Lineage.of(bush_dog, "Speothos venaticus", SPECIES, groups={CLASS: MAMMALIA_TAXON})
    shape = dataclasses.replace(FIELD, species=cats_with((bush_dog, unplaced)))
    cats = (TIGRINUS, WIEDII, CONCOLOR, FELIDAE)

    # Four cats lead one genus by 4.16 points, and two answers for one genus by 2.77.
    assert FAMILY in ranks_of(judge_cats(shape, *cats, UNPLACED_FOX, bush_dog))
    assert FAMILY not in ranks_of(judge_cats(shape, *cats, UNPLACED_FOX, UNPLACED_FOX))


def test_two_species_of_a_genus_without_a_family_stand_together_against_one() -> None:
    unplaced = [
        (value, Lineage.of(value, name, SPECIES, groups={}))
        for value, name in ((TIGRINUS, "Leopardus tigrinus"), (WIEDII, "Leopardus wiedii"))
    ]
    shape = dataclasses.replace(FIELD, species=cats_with(*unplaced))

    # Four pumas lead the two Leopardus by 2.77 points at the family. Against each one alone they
    # would lead by 4.16, and the family would be Final.
    judged = judge_cats(shape, TIGRINUS, WIEDII, *[CONCOLOR] * 2, *[YAGOUAROUNDI] * 2)

    assert ranks_of(judged) == []


def test_a_genus_agrees_with_its_leading_species_whose_family_nobody_knows() -> None:
    margay = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups={}, species_group=SMALL_CATS)
    votes = [vote(WIEDII), vote(WIEDII), vote(LEOPARDUS)]

    # The family is enough for a small cat, and the margay that leads there names none. The genus
    # is then enough too, and all three name it.
    assert not answers_disagree(votes, cats_with((WIEDII, margay)), {SMALL_CATS: FAMILY})


def test_two_genera_agree_where_one_group_accepts_their_family() -> None:
    cat = Lineage.of(
        TIGRINUS, "Leopardus tigrinus", SPECIES, groups=CAT_GROUPS, species_group=BIG_CATS
    )
    listed, votes = cats_with((TIGRINUS, cat)), [vote(TIGRINUS), vote(CONCOLOR)]

    assert not answers_disagree(votes, listed, {BIG_CATS: FAMILY})
    assert answers_disagree(votes, listed, {BIG_CATS: GENUS})


def test_two_species_agree_on_a_genus_beside_an_answer_that_names_only_their_family() -> None:
    votes = [vote(FELIDAE), vote(TIGRINUS), vote(WIEDII)]

    # Felidae stands in no group and says nothing about the genus, so the genus is enough for the
    # two species. The three share the family, where Felidae meets the other two.
    assert not answers_disagree(votes, SpeciesList(LINEAGES), {SMALL_CATS: GENUS})


def test_a_family_that_nobody_knows_finishes_no_field() -> None:
    fox = Lineage.of(UNPLACED_FOX, "Lycalopex sechurae", SPECIES, groups={}, species_group=BIG_CATS)
    shape = dataclasses.replace(
        FIELD, species=cats_with((UNPLACED_FOX, fox)), accepted_ranks={BIG_CATS: FAMILY}
    )

    # The family is enough for the fox's group, and the list does not say which family it is.
    # The answer Felidae sends the genus and the species to an expert, so no rank is Final.
    judged = judge_cats(shape, *[UNPLACED_FOX] * 4, FELIDAE)

    assert (judged.state, judged.final_ranks) == (FieldState.OPEN, ())
    assert judged.more_experts == 1


def test_an_open_field_shows_no_lead_at_a_family_that_nobody_knows() -> None:
    fox = Lineage.of(UNPLACED_FOX, "Lycalopex sechurae", SPECIES, groups={}, species_group=BIG_CATS)
    shape = dataclasses.replace(
        FIELD, species=cats_with((UNPLACED_FOX, fox)), accepted_ranks={BIG_CATS: FAMILY}
    )

    judged = judge_cats(shape, *[UNPLACED_FOX] * 3, CONCOLOR, WIEDII)

    # The two cats stand together at the family, where the fox leads them by one answer. More
    # foxes make the genus Final and never the family, so the field shows the genus' two answers.
    assert (judged.state, judged.lead) == (FieldState.OPEN, 2_772_588)


def test_a_genus_whose_species_name_two_families_names_neither() -> None:
    dog = {FAMILY: CANIDAE_TAXON, ORDER: CARNIVORA_TAXON, CLASS: MAMMALIA_TAXON}
    stray = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups=dog)
    shape = dataclasses.replace(FIELD, species=cats_with((WIEDII, stray)))

    assert ranks_of(judge_cats(shape, TIGRINUS, TIGRINUS, WIEDII)) == [GENUS, ORDER, CLASS]


def test_a_family_that_leads_its_own_vote_is_final_over_a_genus_of_two_families() -> None:
    dog = {FAMILY: CANIDAE_TAXON, ORDER: CARNIVORA_TAXON, CLASS: MAMMALIA_TAXON}
    stray = Lineage.of(WIEDII, "Leopardus wiedii", SPECIES, groups=dog)
    shape = dataclasses.replace(FIELD, species=cats_with((WIEDII, stray)))

    judged = judge_cats(shape, *[TIGRINUS] * 3, WIEDII, CONCOLOR)

    # The three tigrinus belong to the genus and to the family, and four of five answer Felidae.
    assert [each.taxon for each in judged.final_ranks][1:2] == [FELIDAE_TAXON]


def test_a_value_without_a_name_stands_for_itself_in_its_species_group() -> None:
    nameless = Lineage.of(UNLISTED, " ", GENUS, groups=CAT_GROUPS, species_group=SMALL_CATS)

    assert nameless == Lineage(SPECIES, {SPECIES: Taxon(str(UNLISTED))}, SMALL_CATS)


def test_several_values_of_one_answer_stand_together_as_one_species() -> None:
    together = SpeciesList(LINEAGES).lineage_of((WIEDII, TIGRINUS))

    assert together == Lineage(SPECIES, {SPECIES: Taxon(f"{TIGRINUS},{WIEDII}")})


def test_a_family_names_itself_and_no_finer_taxon() -> None:
    family = Lineage.of(FELIDAE, "Felidae", FAMILY, groups={})

    assert family.taxa == {FAMILY: FELIDAE_TAXON}


def test_a_genus_listed_twice_gives_every_computer_the_same_value() -> None:
    again = value_numbered(399)
    genus = Lineage.of(again, "Leopardus", GENUS, groups=CAT_GROUPS, species_group=SMALL_CATS)
    shape = dataclasses.replace(GENUS_ACCEPTED, species=cats_with((again, genus)))

    assert judge_cats(shape, TIGRINUS, WIEDII, again).final_values == frozenset({LEOPARDUS})


def test_an_open_field_names_the_genus_it_asks_by_the_value_of_the_list() -> None:
    judged = judge_cats(GENUS_ACCEPTED, TIGRINUS, WIEDII)

    assert [(each.option, each.points) for each in judged.options] == [(str(LEOPARDUS), 2_772_588)]


def test_an_open_field_names_each_option_by_what_its_answers_gave() -> None:
    kitten = value_numbered(322)
    herpailurus = Lineage.of(
        kitten, "Herpailurus yagouaroundi", SPECIES, groups=CAT_GROUPS, species_group=SMALL_CATS
    )
    listed = {value: each for value, each in LINEAGES.items() if value != FELIDAE}
    shape = dataclasses.replace(
        FIELD,
        species=SpeciesList({**listed, kitten: herpailurus}),
        accepted_ranks={SMALL_CATS: FAMILY},
    )

    judged = judge([vote(TIGRINUS), vote(kitten), vote(kind=AnswerKind.NOT_VISIBLE)], shape, RULE)

    # The list holds no value for Felidae, so the family goes by the two species answered, in the
    # order that every computer gives them.
    assert [each.option for each in judged.options] == [f"{TIGRINUS},{kitten}", "not visible"]


def test_not_visible_is_an_answer_at_every_rank() -> None:
    unseen = [vote(kind=AnswerKind.NOT_VISIBLE) for _ in range(3)]

    judged = judge(unseen, GENUS_ACCEPTED, RULE)
    disputed = judge([*unseen, vote(LEOPARDUS)], GENUS_ACCEPTED, RULE)

    assert (judged.state, judged.final_kind) == (FieldState.FINAL, FinalKind.NOT_VISIBLE)
    assert not judged.final_ranks
    assert (disputed.state, disputed.lead) == (FieldState.OPEN, 2_772_588)


def test_a_value_without_a_row_in_the_species_list_names_itself_alone() -> None:
    judged = judge_cats(FIELD, UNLISTED, UNLISTED, UNLISTED)

    assert (judged.state, ranks_of(judged)) == (FieldState.FINAL, [SPECIES])


@pytest.mark.parametrize("rows", [0, 2], ids=["no row in the list", "a row without a name"])
def test_two_values_that_the_list_does_not_name_never_agree(rows: int) -> None:
    values = (UNLISTED, value_numbered(311))
    nameless = [(each, Lineage.of(each, "", SPECIES, groups={})) for each in values[:rows]]
    shape = dataclasses.replace(FIELD, species=cats_with(*nameless))

    judged = judge_cats(shape, UNLISTED, UNLISTED, values[1])

    assert (judged.state, judged.lead) == (FieldState.OPEN, 1_386_294)


def test_a_sensitive_species_asks_the_strict_rule_at_every_rank() -> None:
    strict = dataclasses.replace(GENUS_ACCEPTED, sensitive_values=frozenset({TIGRINUS}))

    judged = judge_cats(strict, TIGRINUS, WIEDII, WIEDII)
    confirmed = judge([vote(TIGRINUS), vote(WIEDII), vote(LEOPARDUS, role=EXPERT)], strict, RULE)

    assert (judged.state, judged.final_ranks) == (FieldState.OPEN, ())
    assert (confirmed.state, ranks_of(confirmed)[0]) == (FieldState.FINAL, GENUS)


# --- What an answer agrees with once the field is Final


@pytest.mark.parametrize(
    ("answer", "agrees"),
    [(TIGRINUS, True), (LEOPARDUS, True), (FELIDAE, True), (WIEDII, False), (PUMA, False)],
)
def test_a_value_agrees_with_a_final_species_at_the_coarser_of_their_ranks(
    answer: FieldValueId, *, agrees: bool
) -> None:
    final = judge_cats(FIELD, TIGRINUS, TIGRINUS, TIGRINUS).final_ranks

    assert agrees_with(LINEAGES[answer], final) is agrees


@pytest.mark.parametrize("table", ["field_of_a_sequence_final_ranks", "species_taxonomic_group"])
def test_a_replay_clears_the_tables_of_the_ranks_before_it_writes_them_again(table: str) -> None:
    # Only the handlers write these rows, so a replay may clear them all (C52 of D-1079).
    assert REBUILT[table] is EVERY_ROW


# --- Properties


PLACED: Final = tuple(value for value in LINEAGES if value != UNPLACED_FOX)
"""The values whose family, order and class the list gives."""


@st.composite
def _fields(
    draw: st.DrawFn, values: Sequence[FieldValueId] = (*LINEAGES, UNLISTED)
) -> tuple[FieldShape, list[CountedAnswer], list[int]]:
    """Draw a field's accepted ranks, its answers and another order of their arrival."""
    accepted = draw(
        st.dictionaries(st.sampled_from([SMALL_CATS, BIG_CATS]), st.sampled_from(RANKS))
    )
    given_answers = draw(
        st.lists(
            st.tuples(
                st.none() | st.sampled_from(values),
                st.sampled_from([Role.ANNOTATOR, Role.EXPERT, Role.SPECIALIST]),
                st.booleans(),
            ),
            max_size=8,
        )
    )
    answers = [
        vote(
            *(() if value is None else (value,)),
            kind=AnswerKind.NOT_VISIBLE if value is None else AnswerKind.VALUE,
            role=role,
            flagged=flagged,
        )
        for value, role, flagged in given_answers
    ]
    order = draw(st.permutations(range(len(answers))))
    return dataclasses.replace(FIELD, accepted_ranks=accepted), answers, list(order)


def _arriving(answers: Sequence[CountedAnswer], order: Sequence[int]) -> list[CountedAnswer]:
    # Every answer keeps its author and its value, and takes the arrival of another place.
    return [
        dataclasses.replace(answers[each], arrival=answers[place].arrival)
        for place, each in enumerate(order)
    ]


@given(_fields())
def test_the_order_of_the_answers_never_changes_a_rank(
    field: tuple[FieldShape, list[CountedAnswer], list[int]],
) -> None:
    shape, answers, order = field

    first = judge(answers, shape, RULE)
    second = judge(_arriving(answers, order), shape, RULE)

    assert (first.state, first.final_ranks, first.final_values, first.lead) == (
        second.state,
        second.final_ranks,
        second.final_values,
        second.lead,
    )
    assert (first.answers_still_needed, first.options, first.values_ahead) == (
        second.answers_still_needed,
        second.options,
        second.values_ahead,
    )


@given(_fields(PLACED))
@example((FIELD, [vote(TIGRINUS), vote(TIGRINUS), vote(WIEDII)], [0, 1, 2]))
def test_every_rank_above_the_settled_rank_is_final_with_the_taxon_that_holds_it(
    field: tuple[FieldShape, list[CountedAnswer], list[int]],
) -> None:
    shape, answers, _ = field

    ranks = {each.rank: each.taxon for each in judge(answers, shape, RULE).final_ranks}

    settled = min(ranks, key=RANKS.index, default=None)
    if settled is not None:
        # Every value of one taxon has the same taxa above it in this list.
        inside = next(
            each for each in LINEAGES.values() if each.taxa.get(settled) == ranks[settled]
        )
        assert ranks == {
            rank: taxon for rank, taxon in inside.taxa.items() if reaches(settled, rank)
        }
