"""The figures of a classifier: its validation figures per field and its most probable categories.

A run records its validation figures per category (C15) and per field (C116), and an evaluation
keeps each crop's five most probable categories with their probabilities (D-829). A classifier's
outputs hold its fields' categories one field after the other (D-847), so each field reads its
own slice of the outputs. These rules need NumPy only, so the worker scores without PyTorch.
"""

from collections.abc import Iterator, Sequence
from typing import Final

import numpy as np
import numpy.typing as npt

from pacha.models.worker_messages import FieldMetricFigures, LearnedField, RankedCategory
from pacha.shared_kernel.dtos import CategoryMetricFigure

type Scores = npt.NDArray[np.float32]
"""A classifier's outputs, one row per crop."""

RANKED: Final = 5
"""The most probable categories that a prediction keeps (D-829)."""

SUM_TOLERANCE: Final = 1e-4
"""How far from 1 a row of a model's own probabilities may add up, as float32 rounds them."""


def field_slices(fields: Sequence[LearnedField]) -> Iterator[tuple[LearnedField, slice]]:
    """Give each field with the slice of the outputs that holds its categories.

    Args:
        fields: The fields in the order of the model's outputs.

    Yields:
        Each field and its slice, such as 0 to 9 for nine species.
    """
    start = 0
    for learned in fields:
        end = start + len(learned.categories)
        yield learned, slice(start, end)
        start = end


def probabilities(logits: Scores) -> Scores:
    """Turn one field's outputs into probabilities that add up to 1 for each crop.

    Some exported models end in their own softmax, and a second one would flatten their figures,
    such as 0.95 into 0.71 between two categories. Outputs that are probabilities already
    therefore stay as they are (D-130; row W22 of the design page).

    Args:
        logits: The field's slice of the outputs.

    Returns:
        The outputs when every row holds probabilities, else the softmax of each row.
    """
    # Raw outputs add up to 1 with no value below 0 only by a rare accident, so the test cannot
    # mistake them for probabilities in practice.
    if (logits >= 0).all() and np.allclose(logits.sum(axis=1), 1.0, rtol=0, atol=SUM_TOLERANCE):
        return logits.astype(np.float32)
    # Subtracting each row's largest output keeps the exponentials finite and leaves the
    # probabilities unchanged.
    shifted = np.exp(logits - logits.max(axis=1, keepdims=True))
    result: Scores = (shifted / shifted.sum(axis=1, keepdims=True)).astype(np.float32)
    return result


def shares_by_field(
    outputs: Scores, fields: Sequence[LearnedField], rows: int
) -> Iterator[tuple[LearnedField, Scores]]:
    """Give each field with the probabilities of its categories for each row of a model's outputs.

    Args:
        outputs: A classifier's outputs, one row per crop.
        fields: The fields in the order of the model's outputs.
        rows: The number of crops that the model read.

    Yields:
        Each field and the probabilities of its slice, one row per crop.

    Raises:
        ValueError: The outputs hold another number of rows or categories than the crops and the
            fields.
    """
    width = sum(len(learned.categories) for learned in fields)
    if outputs.shape != (rows, width):
        problem = (
            f"the model gives outputs of {outputs.shape}, while its fields hold {width} categories"
            f" and the count of crops is {rows}"
        )
        raise ValueError(problem)
    for learned, part in field_slices(fields):
        yield learned, probabilities(outputs[:, part])


def ranked(
    row: Scores, categories: Sequence[str], kept: int | None = RANKED
) -> tuple[RankedCategory, ...]:
    """Give the most probable categories of one crop, the most probable first.

    Args:
        row: The probabilities of one crop for one field.
        categories: The field's categories, in the order of the row.
        kept: How many categories to give, five for an evaluation (D-829), or None for all of
            them, as an inference run keeps (D-130).

    Returns:
        The kept most probable categories, or all of them when the field has fewer; a tie keeps
        the model's order.
    """
    order = np.argsort(-row, kind="stable")[:kept]
    return tuple(
        RankedCategory(category=categories[index], probability=float(row[index])) for index in order
    )


def field_figures(
    learned: LearnedField, predicted: Sequence[int], answers: Sequence[int | None]
) -> FieldMetricFigures:
    """Measure one field on the validation crops.

    Args:
        learned: The field and its categories.
        predicted: The position of the category that the model gave each crop.
        answers: The position of the people's answer for each crop, or None without one.

    Returns:
        The field's accuracy and macro F1, and each category's precision, recall and F1. A
        category that no crop has gets no recall and no F1, one that the model gave no crop gets
        no precision, and the macro F1 averages the categories that some crop has. A field
        without answered crops gets no accuracy.
    """
    answered = [
        (guess, answer)
        for guess, answer in zip(predicted, answers, strict=True)
        if answer is not None
    ]
    hits = sum(guess == answer for guess, answer in answered)
    figures = tuple(
        _category_figures(name, position, answered)
        for position, name in enumerate(learned.categories)
    )
    held = [figure.f1 for figure in figures if figure.f1 is not None]
    return FieldMetricFigures(
        field=learned.field,
        validation_accuracy=hits / len(answered) if answered else None,
        macro_f1=sum(held) / len(held) if held else None,
        categories=figures,
    )


def _category_figures(
    name: str, position: int, answered: Sequence[tuple[int, int]]
) -> CategoryMetricFigure:
    hits = sum(guess == answer == position for guess, answer in answered)
    given = sum(guess == position for guess, _ in answered)
    held = sum(answer == position for _, answer in answered)
    precision = hits / given if given else None
    recall = hits / held if held else None
    f1 = None
    if recall is not None:
        # The harmonic mean of the two shares equals twice the hits over the crops given the
        # category plus the crops that have it, a form that also gives 0, without a division
        # by 0, to a category that the model never named right.
        f1 = 2 * hits / (given + held)
    return CategoryMetricFigure(category=name, precision=precision, recall=recall, f1=f1)
