"""The naming of the detector's boxes: each classifier of a sheet reads the crops of its boxes.

A species model names the animals in the current detector's boxes, and the model of another field
does the same for its field (UC-33 V1). Crops are cut when the run reads them and never stored
(S6 of D-1061), with the resize and the values of pacha_worker.crops, so a model scores what it
learned on. No confidence threshold applies, so each box gets its most probable categories with
their probabilities, ranked (D-130). A species model has thousands of categories, which would
make one box take 165 kB on the pipe and in the journal of a run, so a box keeps 20 (D-1114).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
from PIL import Image

from pacha.models.worker_messages import BoxClassifier, BoxRanking, DetectedBox
from pacha_worker.crops import cut
from pacha_worker.figures import ranked, shares_by_field
from pacha_worker.scoring import Classifier

NAMED_CATEGORIES: Final = 20
"""The most probable categories of a field that a classifier sends for each box (D-1114)."""


@dataclass(frozen=True, slots=True)
class LoadedClassifier:
    """A classifier of a job sheet with the model that it loaded.

    Attributes:
        settings: What the sheet says of the classifier.
        model: The loaded model.
    """

    settings: BoxClassifier
    model: Classifier


def name_boxes(
    photo: Image.Image,
    boxes: Sequence[DetectedBox],
    classifiers: Sequence[LoadedClassifier],
) -> tuple[DetectedBox, ...]:
    """Give each box with the rankings of every classifier that reads its category.

    Args:
        photo: The photo that the detector read, in RGB, from which each box's crop is cut.
        boxes: The boxes that the detector found in the photo.
        classifiers: The sheet's classifiers, in its order.

    Returns:
        The boxes in the same order, each with its rankings.

    Raises:
        ValueError: A model's outputs do not match the categories of its fields.
    """
    return tuple(
        DetectedBox(
            box=found.box,
            category=found.category,
            score=found.score,
            rankings=_rankings(photo, found, classifiers),
        )
        for found in boxes
    )


def _rankings(
    photo: Image.Image, found: DetectedBox, classifiers: Sequence[LoadedClassifier]
) -> tuple[BoxRanking, ...]:
    """Rank one box with each classifier that reads its category, field by field."""
    rankings: list[BoxRanking] = []
    for position, classifier in enumerate(classifiers):
        if found.category not in classifier.settings.detector_categories:
            continue
        # The model reads one crop per call, since a model imported from outside may fix its
        # batch at 1. The memory then stays the same however many boxes a photo holds.
        crop = cut(photo, found.box, classifier.settings.input_size)[np.newaxis]
        outputs = classifier.model.outputs(crop)
        rankings.extend(
            BoxRanking(
                classifier=position,
                field=learned.field,
                categories=ranked(shares[0], learned.categories, kept=NAMED_CATEGORIES),
            )
            for learned, shares in shares_by_field(outputs, classifier.settings.fields, rows=1)
        )
    return tuple(rankings)
