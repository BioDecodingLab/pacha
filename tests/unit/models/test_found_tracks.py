"""The name, the number and the identifier of each track that a run finds (D-460, D-1114)."""

import uuid
from collections.abc import Sequence
from typing import Final

import pytest

from pacha.models.found_tracks import FoundTrack, TrackSettings, tracks_of
from pacha.models.joined_boxes import FoundBox
from pacha.models.worker_messages import (
    BoxClassifier,
    BoxRanking,
    LearnedField,
    RankedCategory,
)
from pacha.shared_kernel.boxes import Frame
from pacha.shared_kernel.identifiers import MediaId, ModelId, ObservationFieldId, SequenceId

_SEQUENCE: Final = SequenceId(uuid.UUID(int=7))
_DETECTOR: Final = ModelId(uuid.UUID(int=8))
_SPECIES: Final = ObservationFieldId(uuid.UUID(int=9))
_ORDER: Final[tuple[Frame, ...]] = tuple((MediaId(uuid.UUID(int=at)), None) for at in range(1, 4))


def _settings(detector: ModelId = _DETECTOR) -> TrackSettings:
    """Give a run with one classifier, whose own order of categories is tapir, deer, puma."""
    learned = LearnedField(field=_SPECIES, categories=("tapir", "deer", "puma"))
    classifier = BoxClassifier(input_size=8, fields=(learned,), detector_categories=(0,))
    return TrackSettings(detector, 0.2, (classifier,))


def _box(photo: int, left: float, score: float, **shares: float) -> FoundBox:
    ranked = tuple(
        RankedCategory(category=name, probability=share)
        for name, share in sorted(shares.items(), key=lambda item: -item[1])
    )
    rankings = (BoxRanking(classifier=0, field=_SPECIES, categories=ranked),) if ranked else ()
    return FoundBox(_ORDER[photo - 1], (left, 0.1, 0.1, 0.1), score, rankings)


def _read(boxes: Sequence[FoundBox], settings: TrackSettings) -> tuple[FoundTrack, ...]:
    return tracks_of(_SEQUENCE, {"animal": boxes}, _ORDER, settings)


@pytest.mark.parametrize(
    ("crops", "name", "mean"),
    [
        pytest.param(
            ({"tapir": 0.9, "deer": 0.05}, {"deer": 0.6, "tapir": 0.3}, {"tapir": 0.8}),
            "tapir",
            2.0 / 3,
            id="one crop names another species",
        ),
        pytest.param(
            # The deer leads one crop at 0.9 and is missing from two, so its mean is 0.3.
            ({"deer": 0.9}, {"tapir": 0.5}, {"tapir": 0.5}),
            "tapir",
            1.0 / 3,
            id="a category that a crop leaves out counts zero there",
        ),
        pytest.param(
            # The names in alphabetical order would give the puma.
            ({"puma": 0.5, "tapir": 0.25}, {"tapir": 0.5, "puma": 0.25}),
            "tapir",
            0.375,
            id="the model's own order breaks a tie",
        ),
    ],
)
def test_a_track_takes_the_category_with_the_highest_mean_over_its_crops(
    crops: tuple[dict[str, float], ...], name: str, mean: float
) -> None:
    boxes = [_box(photo, 0.1, 0.9, **shares) for photo, shares in enumerate(crops, start=1)]

    (track,) = _read(boxes, _settings())

    (named,) = track.names
    assert named.category == name
    assert named.probability == pytest.approx(mean)


def test_a_crop_under_the_threshold_names_only_a_track_that_has_no_other() -> None:
    shown = [_box(1, 0.1, 0.2, tapir=0.6), _box(2, 0.1, 0.19, deer=0.99)]
    hidden = [_box(1, 0.5, 0.1, puma=0.4), _box(2, 0.5, 0.1, puma=0.8)]

    first, second = _read([*shown, *hidden], _settings())

    assert (first.names[0].category, second.names[0].category) == ("tapir", "puma")
    assert (first.names[0].probability, second.names[0].probability) == pytest.approx((0.6, 0.6))


def test_the_numbers_follow_the_surest_box_and_the_boxes_come_surest_first() -> None:
    boxes = [_box(1, 0.1, 0.5), _box(2, 0.1, 0.6), _box(1, 0.6, 0.9), _box(2, 0.6, 0.3)]

    tracks = _read(boxes, _settings())

    assert [(each.number, [box.score for box in each.boxes]) for each in tracks] == [
        (1, [0.9, 0.3]),
        (2, [0.6, 0.5]),
    ]


def test_a_person_beside_an_animal_has_a_track_of_its_own() -> None:
    found = {"animal": [_box(1, 0.1, 0.9)], "person": [_box(1, 0.1, 0.8), _box(2, 0.1, 0.7)]}

    tracks = tracks_of(_SEQUENCE, found, _ORDER, _settings())

    assert [(each.category, len(each.boxes)) for each in tracks] == [("animal", 1), ("person", 2)]


def test_a_recompute_keeps_the_track_of_each_animal_and_another_detector_gives_others() -> None:
    boxes = [_box(1, 0.1, 0.9), _box(1, 0.6, 0.8), _box(2, 0.6, 0.15), _box(3, 0.1, 0.7)]
    before = {track.id for track in _read(boxes, _settings())}

    lower = TrackSettings(_DETECTOR, 0.1)
    again = {track.id for track in _read(list(reversed(boxes)), lower)}
    another = {track.id for track in _read(boxes, _settings(ModelId(uuid.UUID(int=99))))}

    assert (len(before), again) == (2, before)
    assert not another & before


def test_two_equal_boxes_of_one_photo_are_two_animals() -> None:
    tracks = _read([_box(1, 0.1, 0.9), _box(1, 0.1, 0.9)], _settings())

    assert len({track.id for track in tracks}) == 2
