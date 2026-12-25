"""Tests of the validation figures and of the ranking of a crop's categories (C15, D-829)."""

from uuid import UUID

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from pacha.models.worker_messages import LearnedField
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha_worker.figures import (
    RANKED,
    field_figures,
    field_slices,
    probabilities,
    ranked,
    shares_by_field,
)

_THREE = LearnedField(field=ObservationFieldId(UUID(int=5)), categories=("Tapir", "Puma", "Oso"))


def test_each_category_gets_its_precision_recall_and_f1() -> None:
    # Tapir: 2 of 3 named right, and 1 Puma named Tapir. Puma: 1 of 2 right. Oso: no crop.
    predicted = [0, 0, 1, 0, 1, 2]
    answers: list[int | None] = [0, 0, 0, 1, 1, None]

    figures = field_figures(_THREE, predicted, answers)

    rows = [(row.category, row.precision, row.recall, row.f1) for row in figures.categories]
    assert rows == [
        ("Tapir", 2 / 3, 2 / 3, pytest.approx(2 / 3)),
        ("Puma", 1 / 2, 1 / 2, pytest.approx(1 / 2)),
        ("Oso", None, None, None),
    ]
    assert figures.validation_accuracy == pytest.approx(3 / 5)
    assert figures.macro_f1 == pytest.approx((2 / 3 + 1 / 2) / 2)


def test_a_category_that_the_model_never_names_scores_an_f1_of_zero() -> None:
    figures = field_figures(_THREE, [0, 0], [0, 2])

    oso = figures.categories[2]
    assert (oso.precision, oso.recall, oso.f1) == (None, 0.0, 0.0)
    assert figures.macro_f1 == pytest.approx((2 / 3 + 0.0) / 2)


def test_a_field_without_answered_crops_has_no_accuracy_and_no_macro_f1() -> None:
    figures = field_figures(_THREE, [0, 1], [None, None])

    assert figures.validation_accuracy is None
    assert figures.macro_f1 is None


def test_ranking_keeps_the_five_most_probable_categories_most_probable_first() -> None:
    names = ("a", "b", "c", "d", "e", "f", "g")
    row = np.asarray([0.05, 0.3, 0.05, 0.2, 0.1, 0.25, 0.05], dtype=np.float32)

    top = ranked(row, names)

    assert [category.category for category in top] == ["b", "f", "d", "e", "a"]
    assert len(top) == RANKED


def test_a_field_with_fewer_categories_than_five_ranks_them_all() -> None:
    row = np.asarray([0.2, 0.8], dtype=np.float32)

    assert [category.category for category in ranked(row, ("Macho", "Hembra"))] == [
        "Hembra",
        "Macho",
    ]


def test_outputs_of_another_number_of_rows_than_the_crops_are_refused() -> None:
    outputs = np.zeros((2, 3), dtype=np.float32)

    with pytest.raises(ValueError, match="the count of crops is 1"):
        list(shares_by_field(outputs, [_THREE], rows=1))


def test_each_field_reads_its_own_slice_of_the_outputs() -> None:
    two = LearnedField(field=ObservationFieldId(UUID(int=6)), categories=("Macho", "Hembra"))

    slices = [part for _, part in field_slices([_THREE, two])]

    assert slices == [slice(0, 3), slice(3, 5)]


@given(
    # Whole numbers that differ keep two outputs from rounding to one probability.
    logits=arrays(
        np.float32,
        st.tuples(st.integers(1, 4), st.integers(1, 7)),
        elements=st.integers(-50, 50).map(float),
        unique=True,
    )
)
def test_probabilities_add_up_to_one_and_keep_the_order_of_the_outputs(
    logits: np.ndarray,
) -> None:
    shares = probabilities(logits)

    assert np.allclose(shares.sum(axis=1), 1.0, atol=1e-5)
    assert (np.argmax(shares, axis=1) == np.argmax(logits, axis=1)).all()


def test_a_model_that_gives_probabilities_itself_keeps_them() -> None:
    # A second softmax would show 0.71 for the first category.
    outputs = np.asarray([[0.95, 0.05]], dtype=np.float32)

    assert probabilities(outputs).tolist() == outputs.tolist()


@pytest.mark.parametrize(
    "outputs",
    [[[0.7, 0.4]], [[1.5, -0.5]], [[0.95, 0.05], [2.0, 1.0]]],
    ids=["sum", "below-zero", "one-row-of-two"],
)
def test_outputs_that_are_no_probabilities_get_the_softmax(outputs: list[list[float]]) -> None:
    logits = np.asarray(outputs, dtype=np.float32)

    shares = probabilities(logits)

    softmax = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
    assert np.allclose(shares, softmax, atol=1e-6)
