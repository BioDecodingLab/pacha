"""The figures of the validation report: shares with their interval, and who agrees with whom."""

import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.audit_models import Label
from pacha.annotation.consensus.taxa import SpeciesList
from pacha.annotation.consensus.validation import (
    VALIDATION_SIZE,
    agreement_with_others,
    margin_of_error,
    share_of,
)
from pacha.shared_kernel.enumerations import AnswerKind
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, SequenceId
from tests.support.cats import CONCOLOR, LEOPARDUS, LINEAGES, TIGRINUS, WIEDII

DEER: Final = FieldValueId(uuid.UUID(int=11))
PUMA: Final = FieldValueId(uuid.UUID(int=12))
VALERIA, IRENE, BEATRIZ, GRETA = (PersonId(uuid.UUID(int=number)) for number in range(1, 5))
ONE: Final = SequenceId(uuid.UUID(int=21))
NO_SPECIES: Final = SpeciesList()

_UNSEEN: Final = AnswerKind.NOT_VISIBLE
_UNKNOWN: Final = AnswerKind.UNKNOWN

SCORES: Final = st.lists(
    st.integers(1, 4).flatmap(lambda held: st.tuples(st.integers(0, held), st.just(held))),
    min_size=1,
    max_size=40,
)


@pytest.mark.parametrize(("sequences", "margin"), [(100, 0.0427), (460, 0.0199), (1, 0.4272)])
def test_the_margin_shrinks_with_the_root_of_the_sequences(sequences: int, margin: float) -> None:
    assert margin_of_error(sequences) == pytest.approx(margin, abs=5e-5)


def test_a_check_of_no_sequence_has_no_margin() -> None:
    with pytest.raises(ValueError, match="at least 1 sequence"):
        margin_of_error(0)


def test_a_thousand_sequences_validate_a_rule() -> None:
    # The report's own tests shrink the size to write few rows, so only this test reads it (D-272).
    assert VALIDATION_SIZE == 1000


@given(scores=SCORES)
def test_a_share_lies_in_an_interval_that_every_computer_computes_alike(
    scores: list[tuple[int, int]],
) -> None:
    measured = share_of(scores, "accuracy")

    assert measured is not None
    held = sum(each for _, each in scores)
    assert measured.value == pytest.approx(sum(right for right, _ in scores) / held)
    assert 0 <= measured.low <= measured.high <= 1
    assert share_of(reversed(scores), "accuracy") == measured


def test_the_interval_of_a_share_matches_the_normal_one() -> None:
    # 80 right of 400 give a standard error of 0.02, so the interval spans 3.92 points each side.
    measured = share_of([(1, 1)] * 80 + [(0, 1)] * 320, "accuracy")

    assert measured is not None
    assert measured.low == pytest.approx(0.2 - 0.0392, abs=0.006)
    assert measured.high == pytest.approx(0.2 + 0.0392, abs=0.006)


def test_a_sequence_without_an_item_says_nothing_of_a_share() -> None:
    assert share_of([(0, 0)], "accuracy") is None
    assert share_of([(1, 1), (0, 0)], "accuracy") == share_of([(1, 1)], "accuracy")


def test_an_expert_is_compared_only_where_the_other_two_agree() -> None:
    answers = {ONE: [{VALERIA: DEER, IRENE: DEER, BEATRIZ: PUMA}]}
    assert agreement_with_others(answers, NO_SPECIES) == {BEATRIZ: [(0, 1)]}


def test_two_of_three_other_experts_who_agree_are_enough() -> None:
    answers = {ONE: [{VALERIA: DEER, IRENE: DEER, BEATRIZ: DEER, GRETA: PUMA}]}
    assert agreement_with_others(answers, NO_SPECIES) == {
        VALERIA: [(1, 1)],
        IRENE: [(1, 1)],
        BEATRIZ: [(1, 1)],
        GRETA: [(0, 1)],
    }


def test_an_expert_agrees_on_a_sequence_when_she_agrees_on_each_of_its_fields() -> None:
    same, different = {VALERIA: DEER, IRENE: DEER}, {VALERIA: PUMA, IRENE: DEER}
    for fields in ([same, different], [different, same]):
        compared = agreement_with_others({ONE: fields}, NO_SPECIES)
        assert compared == {VALERIA: [(0, 1)], IRENE: [(0, 1)]}


@pytest.mark.parametrize(
    ("said", "agrees"),
    [
        pytest.param((TIGRINUS, TIGRINUS, LEOPARDUS), (1, 1, 1), id="its-genus"),
        pytest.param((TIGRINUS, LEOPARDUS, WIEDII), (1, None, 1), id="two-species-of-the-genus"),
        pytest.param((TIGRINUS, LEOPARDUS, CONCOLOR), (None, None, 0), id="another-genus"),
        pytest.param((TIGRINUS, WIEDII, CONCOLOR), (None, None, None), id="no-genus-named"),
        pytest.param((LEOPARDUS, TIGRINUS, TIGRINUS, WIEDII), (1, 1, 1, 0), id="the-finest"),
        pytest.param((TIGRINUS, TIGRINUS, _UNSEEN), (None, None, 0), id="not-visible"),
        pytest.param((_UNSEEN, _UNSEEN, _UNKNOWN), (None, None, 0), id="unknown"),
    ],
)
def test_an_expert_is_compared_with_the_finest_taxon_that_most_others_gave(
    said: tuple[Label, ...], agrees: tuple[int | None, ...]
) -> None:
    # An answer counts at its own rank and at every rank above it (D-293). None marks an expert
    # whose colleagues share no answer, so she is compared with nobody (D-742).
    people = (VALERIA, IRENE, BEATRIZ, GRETA)[: len(said)]
    answers = {ONE: [dict(zip(people, said, strict=True))]}

    compared = agreement_with_others(answers, SpeciesList(LINEAGES))

    assert compared == {
        person: [(right, 1)]
        for person, right in zip(people, agrees, strict=True)
        if right is not None
    }


def test_an_expert_alone_on_a_sequence_is_compared_with_nobody() -> None:
    assert not agreement_with_others({ONE: [{VALERIA: DEER}]}, NO_SPECIES)
