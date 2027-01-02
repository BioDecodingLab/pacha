"""The tracks that a run found in a sequence, and the name that each classifier gives a track.

``pacha.models.joined_boxes`` joins the boxes of one category. This module gives each track its
identifier and its number, and it names the track from the crops of its boxes (D-460). A species
model names each crop on its own, and the crops of one animal often disagree: they did for 15 of
24 animals of real clips. A track therefore takes one name for each model and field, the category
with the highest mean probability over its crops (the arbiter's ruling of 1 January 2027, D-1114).

For example, the crops of a track give «tapir» 0.90, 0.30 and 0.80, and «deer» 0.05, 0.60 and
0.10. The means are 0.67 and 0.25, so the model proposes a tapir at 0.67.
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from pacha.models.joined_boxes import FoundBox, join_boxes, surest_first
from pacha.models.run_bodies import ProposedBox
from pacha.models.worker_messages import BoxClassifier
from pacha.shared_kernel.boxes import Frame
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, SequenceId, TrackId


@dataclass(frozen=True, slots=True)
class TrackName:
    """What one classifier named a track for one field.

    Attributes:
        classifier: The classifier's position among the sheet's classifiers.
        field: The field that the classifier named.
        category: The category with the highest mean probability, as the model names it.
        probability: That mean.
    """

    classifier: int
    field: ObservationFieldId
    category: str
    probability: float


@dataclass(frozen=True, slots=True)
class FoundTrack:
    """One animal, person or vehicle that the detector found in a sequence.

    Attributes:
        id: The track.
        number: Its number in the sequence, 1 for the track with the surest box.
        category: The detector's category, as the model names it.
        boxes: Its boxes, the surest first.
        names: What each classifier named it; empty when no classifier reads its category.
    """

    id: TrackId
    number: int
    category: str
    boxes: tuple[ProposedBox, ...]
    names: tuple[TrackName, ...]


@dataclass(frozen=True, slots=True)
class TrackSettings:
    """What a run reads the boxes of every sequence with.

    Attributes:
        detector: The detector that found the boxes.
        threshold: The run's detection threshold (D-965).
        classifiers: The classifiers of the job sheet, in its order.
    """

    detector: ModelId
    threshold: float
    classifiers: Sequence[BoxClassifier] = ()


def tracks_of(
    sequence: SequenceId,
    found: Mapping[str, Collection[FoundBox]],
    order: Sequence[Frame],
    settings: TrackSettings,
) -> tuple[FoundTrack, ...]:
    """Join the boxes of a sequence into tracks, and number and name each one.

    The numbers follow the best score, so the tracks that the screens hide under the threshold
    take the last ones, and the animals that a person sees count from 1.

    Args:
        sequence: The sequence.
        found: The boxes of each category of the detector, by the category's name.
        order: Every frame of the sequence, in the order of capture.
        settings: The detector, its threshold and the classifiers.

    Returns:
        The tracks, in the order of their numbers.
    """
    joined = [
        (category, boxes)
        for category in sorted(found)
        for boxes in join_boxes(found[category], order, settings.threshold)
    ]
    places = {frame: place for place, frame in enumerate(order)}
    identified = sorted(
        (
            -max(box.score for box in boxes),
            _identifier(sequence, settings.detector, category, boxes[0], found[category]),
            category,
            at,
        )
        for at, (category, boxes) in enumerate(joined)
    )
    return tuple(
        FoundTrack(
            id=identifier,
            number=number,
            category=category,
            boxes=tuple(
                _proposed(box)
                for box in sorted(joined[at][1], key=lambda box: (-box.score, places[box.frame]))
            ),
            names=_names(joined[at][1], settings),
        )
        for number, (_, identifier, category, at) in enumerate(identified, start=1)
    )


def _identifier(
    sequence: SequenceId,
    detector: ModelId,
    category: str,
    first: FoundBox,
    of_category: Collection[FoundBox],
) -> TrackId:
    """Derive a track's identifier from where the track starts, the same in every run.

    A later run of the same detector then gives the animal the same track, and the answers on it
    stay (D-1114). The text that the function hashes never changes, because another text would
    part each answer from its animal.
    """
    there = sorted((box for box in of_category if box.frame == first.frame), key=surest_first)
    # Two equal boxes of one photo start two tracks, so the place is that of this very box.
    place = next(at for at, box in enumerate(there, start=1) if box is first)
    medium, _ = first.frame
    start = f"models: {detector} found {category}, {place} on {medium}"
    return TrackId(uuid.uuid5(sequence, start))


def _names(boxes: Sequence[FoundBox], settings: TrackSettings) -> tuple[TrackName, ...]:
    """Name a track once for each classifier and field, by the mean over its crops.

    The crops of a shown track are its boxes at or above the threshold, since a box below may
    show a leaf. A hidden track has none there, so all its boxes count.
    """
    sure = [box for box in boxes if box.score >= settings.threshold]
    names: list[TrackName] = []
    for position, classifier in enumerate(settings.classifiers):
        for learned in classifier.fields:
            crops = [
                ranking.categories
                for box in sure or boxes
                for ranking in box.rankings
                if (ranking.classifier, ranking.field) == (position, learned.field)
            ]
            if not crops:
                continue
            shares: defaultdict[str, list[float]] = defaultdict(list)
            for ranked in (each for crop in crops for each in crop):
                shares[ranked.category].append(ranked.probability)
            # A crop that leaves a category out gave it nothing, so the mean divides by every
            # crop. ``fsum`` gives one sum whatever the order of the crops.
            means = {name: math.fsum(given) / len(crops) for name, given in shares.items()}
            highest = max(means.values())
            tied = {name for name, mean in means.items() if mean == highest}
            # The model's own order of categories breaks a tie, as it does within one crop.
            best = next((name for name in learned.categories if name in tied), min(tied))
            names.append(TrackName(position, learned.field, best, highest))
    return tuple(names)


def _proposed(box: FoundBox) -> ProposedBox:
    left, top, width, height = box.rectangle
    return ProposedBox(
        medium=box.frame[0],
        box=Box(bbox_x=left, bbox_y=top, bbox_width=width, bbox_height=height),
        score=box.score,
    )
