"""The box score of the blind batches of a scope, from the boxes that people placed (UC-09 main.2).

In a blind batch each person draws her own boxes without the detector's, so the boxes show how
well people find the same animal on the same photo. This module takes only the boxes that people
placed, never those that the filling model added (D-798, D-476), and measures each blind batch on
its own, since the chance comes from the other photos of the same batch (D-800). It reads no file:
``pacha.annotation.service`` hands it the rows (D-1057).

Two tracks of two people are the same animal when their boxes overlap by at least half on a photo
that both boxed, the rule of the observation's box (UC-37, D-687). The score at one line of
overlap is Krippendorff's alpha, one minus the share of animals whose two boxes fail to match at
that line over the share of box pairs from different photos that fail to match. The score of the
batch is the mean over the ten lines 0.50, 0.55 and so on to 0.95 (D-796), and the score of the
scope is the mean of the batches weighted by their animals (D-800).

The design says how animals are matched only through UC-37, and it names no rule for a track
that no other person's track matches. This module takes the pair with the highest overlap first,
so that each track joins at most one animal, and counts a track left over as left out with its
reason (UC-09 main.2, D-798). Two left-over tracks of two people that share no photo are one
animal whose boxes sit on different photos, and the left-over tracks form as many such pairs
as they can, whatever their identifiers. Every other left-over track is an animal that one person
boxed, even when another person boxed a different animal on the same photo.
"""

import bisect
import itertools
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import networkx as nx

from pacha.shared_kernel.dtos import BatchBoxScore, BoxLeftOut
from pacha.shared_kernel.enumerations import BoxLeftOutReason
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId, TrackId

LINES: Final = tuple(0.50 + 0.05 * step for step in range(10))
"""The ten lines of overlap at which the score is measured, 0.50 to 0.95 (D-796)."""

SAME_ANIMAL: Final = 0.5
"""The overlap at which two people's boxes on one photo show one animal (UC-37, D-687)."""

MOST_CHANCE_PAIRS: Final = 200_000
"""The most pairs of boxes from different photos that one batch compares, taken at an even stride.

A batch of 3,000 boxes holds about 4.5 million such pairs. A stride keeps the same pairs on every
computer, so the score repeats, and the share of failing pairs then carries a sampling error of
about 0.001, under the two decimals that the figure shows (D-800).
"""

Rectangle = tuple[float, float, float, float]
"""A box as the record keeps it: left, top, width and height, each between 0 and 1."""


@dataclass(frozen=True, slots=True)
class PlacedBox:
    """One box that a person placed in a blind batch.

    Attributes:
        batch: The blind batch of her assignment.
        sequence: The sequence of the photo.
        person: The person who placed it.
        track: The animal's track, as she drew it.
        medium: The photo.
        rectangle: Where the box lies.
    """

    batch: BatchId
    sequence: SequenceId
    person: PersonId
    track: TrackId
    medium: MediaId
    rectangle: Rectangle


@dataclass(frozen=True, slots=True)
class BoxFigures:
    """What the placed boxes of the blind batches of a scope say.

    Attributes:
        score: The scope's box score, or None when no batch has a score.
        batches: The score and the animals of each batch that has one.
        mean_overlap: The mean overlap of the matched animals, or None when none matched.
        left_out: The animals left out and why, for each reason that left one out.
    """

    score: float | None
    batches: tuple[BatchBoxScore, ...]
    mean_overlap: float | None
    left_out: tuple[BoxLeftOut, ...]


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


def figures_of(boxes: Sequence[PlacedBox]) -> BoxFigures:
    """Score the blind batches of a scope.

    Args:
        boxes: The boxes placed in the scope's blind batches, with the counted answers only.

    Returns:
        The scope's score, each batch's, the mean overlap and the animals left out.
    """
    by_batch: dict[BatchId, list[PlacedBox]] = defaultdict(list)
    for each in boxes:
        by_batch[each.batch].append(each)
    scores: list[BatchBoxScore] = []
    overlaps: list[float] = []
    left_out: dict[BoxLeftOutReason, int] = defaultdict(int)
    for batch in sorted(by_batch, key=str):
        animals, missed = _animals(by_batch[batch])
        for reason, count in missed.items():
            left_out[reason] += count
        overlaps.extend(animals)
        score = _score(animals, by_batch[batch])
        if score is not None:
            scores.append(BatchBoxScore(batch=batch, score=score, animals=len(animals)))
    weight = sum(each.animals for each in scores)
    return BoxFigures(
        score=sum(each.score * each.animals for each in scores) / weight if weight else None,
        batches=tuple(scores),
        mean_overlap=sum(overlaps) / len(overlaps) if overlaps else None,
        left_out=tuple(
            BoxLeftOut(reason=reason, animals=left_out[reason])
            for reason in BoxLeftOutReason
            if left_out[reason]
        ),
    )


def _animals(boxes: Sequence[PlacedBox]) -> tuple[list[float], dict[BoxLeftOutReason, int]]:
    """Match the tracks of two people into animals, sequence by sequence.

    Returns:
        The overlap of each matched animal, and the animals left out for each reason.
    """
    tracks: dict[SequenceId, dict[tuple[PersonId, TrackId], dict[MediaId, Rectangle]]] = (
        defaultdict(dict)
    )
    for each in boxes:
        tracks[each.sequence].setdefault((each.person, each.track), {})[each.medium] = (
            each.rectangle
        )
    matched: list[float] = []
    missed: dict[BoxLeftOutReason, int] = defaultdict(int)
    for drawn in tracks.values():
        pairs = sorted(
            (
                (value, first, second)
                for first, second in itertools.combinations(sorted(drawn, key=str), 2)
                if first[0] != second[0]
                and (value := _match(drawn[first], drawn[second])) is not None
            ),
            key=lambda each: (-each[0], str(each[1]), str(each[2])),
        )
        used: set[tuple[PersonId, TrackId]] = set()
        for value, first, second in pairs:
            if first not in used and second not in used:
                used |= {first, second}
                matched.append(value)
        _count_unmatched(
            [each for each in sorted(drawn, key=str) if each not in used], drawn, missed
        )
    return matched, missed


def _match(first: Mapping[MediaId, Rectangle], second: Mapping[MediaId, Rectangle]) -> float | None:
    """Give the overlap of two tracks when they show one animal, or None when they do not.

    Two tracks show one animal when their boxes overlap by at least half on one photo that both
    boxed (UC-37, D-687). Their overlap is the mean over every photo that both boxed.
    """
    shared = [overlap(first[medium], second[medium]) for medium in first if medium in second]
    if not shared or max(shared) < SAME_ANIMAL:
        return None
    return sum(shared) / len(shared)


def _count_unmatched(
    unmatched: list[tuple[PersonId, TrackId]],
    drawn: Mapping[tuple[PersonId, TrackId], Mapping[MediaId, Rectangle]],
    missed: dict[BoxLeftOutReason, int],
) -> None:
    """Count the tracks that no track of another person matched, in a sequence.

    Two such tracks of two people that share no photo are one animal that each boxed on another
    photo. The tracks form as many such pairs as they can, whatever their identifiers, so the same
    drawing gives the same count on every computer. A track with no partner stands alone: one
    person boxed it, even when another person boxed a different animal on the same photo
    (UC-09 main.2, D-798).
    """
    partners = (
        (first, second)
        for first, second in itertools.combinations(range(len(unmatched)), 2)
        if unmatched[first][0] != unmatched[second][0]
        and drawn[unmatched[first]].keys().isdisjoint(drawn[unmatched[second]])
    )
    pairs = _most_pairs(partners)
    missed[BoxLeftOutReason.BOXES_ON_DIFFERENT_PHOTOS] += pairs
    missed[BoxLeftOutReason.BOXED_BY_ONE_PERSON] += len(unmatched) - 2 * pairs


def _most_pairs(partners: Iterable[tuple[int, int]]) -> int:
    """Count the most pairs that tracks can form when each track joins at most one.

    The tracks are the nodes of a graph and each pair of partners is an edge, so the most pairs
    are the edges of a maximum matching. Edmonds' blossom algorithm finds it, through networkx,
    and its time grows with the cube of the tracks. A sequence can hold a herd that two people
    boxed on different photos, so a search over the pairings, whose time doubles with each track,
    would stall the query. Three people can form a triangle of partners, which a matching for two
    sides only cannot handle, and every maximum matching has the same number of pairs, so the
    count does not depend on the identifiers (UC-09 main.2, D-798).

    Args:
        partners: Each pair of tracks that may join, by the positions of the two tracks.

    Returns:
        The largest number of pairs, each track in at most one.
    """
    graph = nx.Graph()
    graph.add_edges_from(partners)
    return len(nx.max_weight_matching(graph, maxcardinality=True))


def _score(animals: Sequence[float], boxes: Sequence[PlacedBox]) -> float | None:
    """Average, over the ten lines, the alpha of whether two boxes of an animal match (D-800).

    Returns:
        The batch's score, or None when it has no matched animal or no pair of boxes from
        different photos to take the chance from.
    """
    if not animals:
        return None
    chance = chance_overlaps(boxes)
    alphas = []
    for line in LINES:
        expected = bisect.bisect_left(chance, line) / len(chance) if chance else 0.0
        if expected == 0.0:
            continue
        failing = sum(1 for each in animals if each < line) / len(animals)
        alphas.append(1.0 - failing / expected)
    return sum(alphas) / len(alphas) if alphas else None


def chance_overlaps(boxes: Sequence[PlacedBox], most_pairs: int = MOST_CHANCE_PAIRS) -> list[float]:
    """Sort the overlaps of the pairs of boxes that two people placed on different photos.

    Args:
        boxes: The boxes of one batch, in the order that the file gives them.
        most_pairs: The most pairs to compare; a batch with more takes every second pair, every
            third and so on, from the first, so that the same pairs serve on every computer.

    Returns:
        The overlap of each pair taken, smallest first.
    """
    total = sum(1 for _ in _cross_pairs(boxes))
    stride = max(1, -(-total // most_pairs))
    return sorted(
        overlap(first.rectangle, second.rectangle)
        for place, (first, second) in enumerate(_cross_pairs(boxes))
        if place % stride == 0
    )


def _cross_pairs(boxes: Sequence[PlacedBox]) -> Iterator[tuple[PlacedBox, PlacedBox]]:
    """Walk the pairs of boxes that two people placed on different photos."""
    return (
        (first, second)
        for first, second in itertools.combinations(boxes, 2)
        if first.person != second.person and first.medium != second.medium
    )
