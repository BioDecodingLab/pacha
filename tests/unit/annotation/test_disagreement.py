"""Unit tests of the rule by which people disagree on one field (UC-09 V3.3, D-744).

The rule is pure, so the examples give each class of answers and its boundary, and the Hypothesis
properties give the laws that must hold for any answers: the order of the answers never matters,
a person never disagrees with herself, and a coarser rank never finds more disagreement than a
finer one (Robust Python, Chapter 23).
"""

import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.disagreement import (
    PersonAnswer,
    RankedGroup,
    SpeciesTaxa,
    people_disagree,
    taxon_of,
)
from pacha.shared_kernel.enumerations import AnswerKind, TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, TaxonomicGroupId

ANA, BEA, CAL = (PersonId(uuid.UUID(int=number)) for number in (1, 2, 3))
TIGRILLO, MARGAY, OCELOT, PUMA = (
    FieldValueId(uuid.UUID(int=number)) for number in (11, 12, 13, 14)
)
FELIDAE, FELIFORMIA = (TaxonomicGroupId(uuid.UUID(int=number)) for number in (31, 32))
# The three small cats share a family group, and the puma belongs to an order's group.
NAMES = {
    TIGRILLO: SpeciesTaxa("Leopardus tigrinus", RankedGroup(FELIDAE, TaxonRank.FAMILY)),
    MARGAY: SpeciesTaxa("Leopardus wiedii", RankedGroup(FELIDAE, TaxonRank.FAMILY)),
    OCELOT: SpeciesTaxa("Leopardus pardalis"),
    PUMA: SpeciesTaxa("Puma concolor", RankedGroup(FELIFORMIA, TaxonRank.ORDER)),
}


def _gave(author: PersonId, *values: FieldValueId, number: float | None = None) -> PersonAnswer:
    return PersonAnswer(author, AnswerKind.VALUE, frozenset(values), number)


def _said(author: PersonId, kind: AnswerKind) -> PersonAnswer:
    return PersonAnswer(author, kind, frozenset(), None)


def test_two_people_who_name_different_species_disagree() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, MARGAY)]

    assert people_disagree(answers, None, NAMES)


def test_two_people_who_name_the_same_species_agree() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, TIGRILLO)]

    assert not people_disagree(answers, None, NAMES)


def test_two_species_of_one_genus_agree_at_the_genus_and_differ_at_the_species() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, MARGAY)]

    assert people_disagree(answers, TaxonRank.SPECIES, NAMES)
    assert not people_disagree(answers, TaxonRank.GENUS, NAMES)


def test_the_genus_is_the_same_whatever_the_case_of_its_name() -> None:
    names = {TIGRILLO: SpeciesTaxa("Leopardus tigrinus"), MARGAY: SpeciesTaxa("leopardus wiedii")}

    assert not people_disagree([_gave(ANA, TIGRILLO), _gave(BEA, MARGAY)], TaxonRank.GENUS, names)


def test_species_of_two_genera_differ_at_the_genus_too() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, PUMA)]

    assert people_disagree(answers, TaxonRank.GENUS, NAMES)


def test_one_person_alone_never_disagrees() -> None:
    assert not people_disagree([_gave(ANA, TIGRILLO)], None, NAMES)
    assert not people_disagree([], None, NAMES)


def test_a_person_who_answered_twice_is_read_by_both_answers_together() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(ANA, MARGAY), _gave(BEA, TIGRILLO)]

    assert people_disagree(answers, None, NAMES)
    assert not people_disagree([_gave(ANA, TIGRILLO), _gave(ANA, MARGAY)], None, NAMES)


def test_an_answer_of_unknown_is_no_answer() -> None:
    answers = [_gave(ANA, TIGRILLO), _said(BEA, AnswerKind.UNKNOWN)]

    assert not people_disagree(answers, None, NAMES)


def test_not_visible_is_a_position_of_its_own() -> None:
    assert people_disagree([_gave(ANA, TIGRILLO), _said(BEA, AnswerKind.NOT_VISIBLE)], None, NAMES)
    assert not people_disagree(
        [_said(ANA, AnswerKind.NOT_VISIBLE), _said(BEA, AnswerKind.NOT_VISIBLE)], None, NAMES
    )


def test_not_visible_differs_from_a_value_answer_that_names_nothing() -> None:
    answers = [_said(ANA, AnswerKind.NOT_VISIBLE), _said(BEA, AnswerKind.VALUE)]

    assert people_disagree(answers, None, NAMES)


def test_a_value_chosen_by_one_person_and_not_the_other_is_a_disagreement() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, TIGRILLO, MARGAY)]

    assert people_disagree(answers, None, NAMES)


def test_two_numbers_disagree_when_they_differ_by_any_amount() -> None:
    assert people_disagree([_gave(ANA, number=2), _gave(BEA, number=3)], None, {})
    assert not people_disagree([_gave(ANA, number=2), _gave(BEA, number=2)], None, {})


def test_a_value_of_no_species_stands_for_itself_at_any_rank() -> None:
    sex_f, sex_m = FieldValueId(uuid.UUID(int=21)), FieldValueId(uuid.UUID(int=22))

    assert taxon_of(sex_f, TaxonRank.GENUS, NAMES) == str(sex_f)
    assert people_disagree([_gave(ANA, sex_f), _gave(BEA, sex_m)], TaxonRank.GENUS, NAMES)


def test_a_species_with_no_name_stands_for_itself_at_the_genus() -> None:
    unnamed = {TIGRILLO: SpeciesTaxa("")}

    assert taxon_of(TIGRILLO, TaxonRank.GENUS, unnamed) == str(TIGRILLO)


def test_the_genus_is_the_first_word_of_the_name_in_lower_case() -> None:
    assert taxon_of(MARGAY, TaxonRank.GENUS, NAMES) == "leopardus"
    assert taxon_of(MARGAY, TaxonRank.SPECIES, NAMES) == str(MARGAY)
    assert taxon_of(MARGAY, None, NAMES) == str(MARGAY)


def test_two_species_of_one_family_agree_at_the_family_and_differ_at_the_species() -> None:
    answers = [_gave(ANA, TIGRILLO), _gave(BEA, MARGAY)]

    assert not people_disagree(answers, TaxonRank.FAMILY, NAMES)
    assert people_disagree(answers, TaxonRank.SPECIES, NAMES)


def test_a_species_without_a_group_of_the_asked_rank_stands_for_itself() -> None:
    # The ocelot joins no group, and the puma's group is an order, so neither names a family.
    assert taxon_of(OCELOT, TaxonRank.FAMILY, NAMES) == str(OCELOT)
    assert taxon_of(PUMA, TaxonRank.FAMILY, NAMES) == str(PUMA)
    assert people_disagree([_gave(ANA, TIGRILLO), _gave(BEA, OCELOT)], TaxonRank.FAMILY, NAMES)
    assert people_disagree([_gave(ANA, PUMA), _gave(BEA, OCELOT)], TaxonRank.FAMILY, NAMES)


def test_the_group_of_a_species_names_its_taxon_at_the_rank_of_the_group_only() -> None:
    assert taxon_of(PUMA, TaxonRank.ORDER, NAMES) == str(FELIFORMIA)
    assert taxon_of(PUMA, TaxonRank.CLASS, NAMES) == str(PUMA)
    assert taxon_of(TIGRILLO, TaxonRank.FAMILY, NAMES) == str(FELIDAE)
    assert taxon_of(TIGRILLO, TaxonRank.ORDER, NAMES) == str(TIGRILLO)


_PEOPLE = st.sampled_from([ANA, BEA, CAL])
_VALUES = st.sampled_from(list(NAMES))
_ANSWERS = st.builds(
    PersonAnswer,
    author=_PEOPLE,
    kind=st.sampled_from(list(AnswerKind)),
    values=st.frozensets(_VALUES, max_size=3),
    number=st.none() | st.floats(min_value=0, max_value=5, allow_nan=False),
)
_RANKS = st.sampled_from([None, *TaxonRank])


@given(data=st.data(), answers=st.lists(_ANSWERS, max_size=6), rank=_RANKS)
def test_the_order_of_the_answers_never_changes_the_verdict(
    data: st.DataObject, answers: list[PersonAnswer], rank: TaxonRank | None
) -> None:
    shuffled = data.draw(st.permutations(answers))

    assert people_disagree(shuffled, rank, NAMES) == people_disagree(answers, rank, NAMES)


@given(answers=st.lists(_ANSWERS, max_size=6), rank=_RANKS)
def test_answers_of_one_person_never_disagree(
    answers: list[PersonAnswer], rank: TaxonRank | None
) -> None:
    alone = [PersonAnswer(ANA, one.kind, one.values, one.number) for one in answers]

    assert not people_disagree(alone, rank, NAMES)


@given(answers=st.lists(_ANSWERS, max_size=6), coarser=st.sampled_from(list(TaxonRank)))
def test_a_coarser_rank_never_finds_a_disagreement_that_the_species_does_not(
    answers: list[PersonAnswer], coarser: TaxonRank
) -> None:
    if people_disagree(answers, coarser, NAMES):
        assert people_disagree(answers, TaxonRank.SPECIES, NAMES)


@given(
    kind=st.sampled_from(list(AnswerKind)),
    values=st.frozensets(_VALUES, max_size=3),
    people=st.lists(_PEOPLE, min_size=2, max_size=3, unique=True),
    rank=_RANKS,
)
def test_people_who_give_one_answer_agree(
    kind: AnswerKind,
    values: frozenset[FieldValueId],
    people: list[PersonId],
    rank: TaxonRank | None,
) -> None:
    answers = [PersonAnswer(person, kind, values, None) for person in people]

    assert not people_disagree(answers, rank, NAMES)


@given(answers=st.lists(_ANSWERS, max_size=6), rank=_RANKS)
def test_an_answer_of_unknown_added_by_anyone_changes_nothing(
    answers: list[PersonAnswer], rank: TaxonRank | None
) -> None:
    unknown = _said(CAL, AnswerKind.UNKNOWN)

    assert people_disagree([*answers, unknown], rank, NAMES) == people_disagree(
        answers, rank, NAMES
    )
