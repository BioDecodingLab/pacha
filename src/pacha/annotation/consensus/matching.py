"""Which tracks of a sequence show one animal, from the boxes that people hold on them (UC-37).

In a blind batch each person starts a track of her own for every animal, and so do two people who
work before an exchange. The vote counts people on one animal, so two tracks become one animal
when the boxes of two people overlap enough on one photo (UC-37 main.1, UC-09 main.2, D-366,
D-687). The arbiter decided under D-1114, reopenable, which tracks may join and which one stays.

The rule reads values alone, so every computer that holds the same records finds the same animals
(D-694). ``pacha.annotation.matched_tracks`` reads those values from the module's file.
"""

import datetime as dt
import itertools
import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.identifiers import MediaId, PersonId, RecordId, TrackId
from pacha.shared_kernel.values import ArrivalKey

Rectangle = tuple[float, float, float, float]
"""A box as the record keeps it: left, top, width and height, each between 0 and 1."""

Frame = tuple[MediaId, int | None]
"""Where a box lies: the medium, and the instant in microseconds when the medium is a clip."""

BEFORE_EVERY_RECORD: Final = dt.datetime.min.replace(tzinfo=dt.UTC)
"""The arrival of a detector's track, so that it stays before any track that a person drew."""


@dataclass(frozen=True, slots=True)
class TrackWork:
    """What people did on one track.

    Attributes:
        track: The track, as their records name it.
        arrival: The place of the track's record in the order that every computer shares.
        detected: Whether the detector found the track.
        people: Who boxed or answered it.
        boxes: The box that each person holds on each frame of the track.
    """

    track: TrackId
    arrival: ArrivalKey
    detected: bool
    people: frozenset[PersonId]
    boxes: Mapping[PersonId, Mapping[Frame, Rectangle]]

    @classmethod
    def drawn(
        cls,
        track: TrackId,
        arrival: ArrivalKey,
        people: frozenset[PersonId],
        boxes: Mapping[PersonId, Mapping[Frame, Rectangle]],
    ) -> "TrackWork":
        """Describe a track that a person's record started.

        Args:
            track: The track.
            arrival: The arrival of its record.
            people: Who boxed or answered it.
            boxes: The box that each person holds on each frame of the track.

        Returns:
            The work on the track.
        """
        return cls(track, arrival, detected=False, people=people, boxes=boxes)

    @classmethod
    def by_detector(
        cls,
        track: TrackId,
        people: frozenset[PersonId],
        boxes: Mapping[PersonId, Mapping[Frame, Rectangle]],
    ) -> "TrackWork":
        """Describe a track of the detector, which comes before every drawn track.

        Args:
            track: The track.
            people: Who boxed or answered it.
            boxes: The box that each person holds on each frame of the track.

        Returns:
            The work on the track.
        """
        arrival = ArrivalKey(BEFORE_EVERY_RECORD, RecordId(track))
        return cls(track, arrival, detected=True, people=people, boxes=boxes)


def overlap(first: Rectangle, second: Rectangle) -> float:
    """Measure how much two boxes overlap, as the area they share over the area they cover.

    Args:
        first: One box.
        second: The other box.

    Returns:
        A number from 0, boxes that touch nowhere, to 1, boxes that lie on each other.
    """
    width = min(first[0] + first[2], second[0] + second[2]) - max(first[0], second[0])
    height = min(first[1] + first[3], second[1] + second[3]) - max(first[1], second[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    return shared / (first[2] * first[3] + second[2] * second[3] - shared)


def match_tracks(works: Collection[TrackWork], least_overlap: float) -> dict[TrackId, TrackId]:
    """Find the tracks of a sequence that show one animal.

    The pair with the highest overlap joins first, and equal overlaps go by the arrival of the
    tracks. A pair joins no two animals that one person told apart, and no two tracks of the
    detector. One track of each animal stays: the detector's, because the models' proposals hang
    on it, or else the track whose record arrived first (D-442).

    Args:
        works: What people did on each track of the sequence.
        least_overlap: The overlap at which two boxes match, from the rule in force.

    Returns:
        Each track that joins an animal, with the track of that animal that stays.
    """
    ordered = sorted(works, key=lambda each: each.arrival)
    pairs = [
        (value, first, second)
        for first, second in itertools.combinations(range(len(ordered)), 2)
        if (value := _overlap_of(ordered[first], ordered[second], least_overlap)) is not None
    ]
    # Each animal is the list of the places of its tracks, and the tracks of one animal share it.
    animals = {place: [place] for place in range(len(ordered))}
    for _, first, second in sorted(pairs, key=lambda each: (-each[0], each[1], each[2])):
        one, other = animals[first], animals[second]
        if one is other or _are_told_apart(
            [ordered[place] for place in one], [ordered[place] for place in other]
        ):
            continue
        one.extend(other)
        animals |= dict.fromkeys(other, one)
    joined: dict[TrackId, TrackId] = {}
    for place, each in enumerate(ordered):
        # The places follow the arrivals, and a detector's track comes before every record of a
        # person, so the lowest place of an animal is the track that stays.
        stays = min(animals[place])
        if place != stays:
            joined[each.track] = ordered[stays].track
    return joined


def _overlap_of(first: TrackWork, second: TrackWork, least: float) -> float | None:
    """Give the highest overlap of two people on two tracks, or None when no two people match.

    Two people match when their boxes overlap enough on one frame that both boxed. Their overlap
    is the mean over every such frame, as the box score of UC-09 takes it (D-687). A person who
    boxed both tracks may match herself here, and ``_are_told_apart`` then refuses the pair.
    """
    matches: list[float] = []
    for hers, theirs in itertools.product(first.boxes.values(), second.boxes.values()):
        shared = [overlap(hers[frame], theirs[frame]) for frame in hers if frame in theirs]
        if shared and max(shared) >= least:
            # An exact sum gives one mean whatever the order of the frames, so every computer
            # sorts the pairs alike.
            matches.append(math.fsum(shared) / len(shared))
    return max(matches, default=None)


def _are_told_apart(one: Collection[TrackWork], other: Collection[TrackWork]) -> bool:
    """Tell whether a person, or the detector, holds two animals where a pair would make one."""
    here = frozenset[PersonId]().union(*(each.people for each in one))
    there = frozenset[PersonId]().union(*(each.people for each in other))
    both_detected = any(each.detected for each in one) and any(each.detected for each in other)
    return both_detected or not here.isdisjoint(there)
