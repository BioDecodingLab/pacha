"""How people's votes put an animal's boxes and behaviour spans in force (UC-37 main.1).

Each person who holds a box of an animal votes on each of its photos: present with a box there and
absent without one (D-366, D-687). The points and the people of the consensus rule decide, and the
weighted median of each side places the box. The spans of a behaviour go the same way (D-689).

The rule reads values alone, so every computer that holds the same records finds the same boxes
(D-694). ``pacha.annotation.voted_boxes`` reads those values from the module's file.
"""

import datetime as dt
import itertools
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Final, NewType

from pacha.annotation.consensus.matching import Frame, Rectangle, overlap
from pacha.annotation.consensus.rule import Points
from pacha.shared_kernel.identifiers import PersonId

LearnedWeight = NewType("LearnedWeight", int)
"""What a calibration learned of somebody's drawing, in whole millionths (D-709). It has a type of
its own because its scale is not that of the points, so no median may mix the two."""

_FINEST_STEP: Final = Decimal("0.000001")
"""The step to which each side of a box in force is rounded, as a share of the photo. On a photo
6,000 pixels wide, it is less than a hundredth of a pixel."""


@dataclass(frozen=True, slots=True)
class BoxVoter:
    """What one person brings to the vote on the boxes, or the spans, of one animal.

    Attributes:
        points: What her vote adds: the points of her answer on the animal's species, or her
            role's starting points when she gave none.
        people: How many people she counts as among those who agree; an expert counts as two.
        drawing: What the calibration in force learned of her drawing, or her role's average. None
            until a calibration learns it, and her points then weigh her box.
    """

    points: Points
    people: int
    drawing: LearnedWeight | None = None


@dataclass(frozen=True, slots=True)
class PresenceDemand:
    """What the vote for a box or a span must reach before the animal has it.

    Attributes:
        target: The lead of those who vote present over those who vote absent, in points.
        minimum_people: The people who must vote present, an expert counting as two.
        least_overlap: The overlap from which two boxes, or two spans, are one.
    """

    target: Points
    minimum_people: int
    least_overlap: float


@dataclass(frozen=True, slots=True)
class HeldBox:
    """The box that one person holds of an animal on one frame.

    Attributes:
        box: The box.
        on_detected_track: Whether it lies on the track that the detector found, either because
            she left the detector's box alone or because she placed hers there.
    """

    box: Rectangle
    on_detected_track: bool = False


@dataclass(frozen=True, slots=True, order=True)
class BehaviourSpan:
    """The stretch of time during which a person says that an animal did one thing.

    Attributes:
        start: When the behaviour starts.
        end: When it ends.
    """

    start: dt.datetime
    end: dt.datetime


def boxes_in_force(
    held: Mapping[PersonId, Mapping[Frame, HeldBox]],
    voters: Mapping[PersonId, BoxVoter],
    demand: PresenceDemand,
) -> dict[Frame, Rectangle]:
    """Give the animal's box on each photo where the vote puts one in force.

    Only a person who holds a box of the animal votes. An expert who answers the species of an
    animal that annotators drew therefore changes none of its boxes.

    Args:
        held: The boxes of the animal that each person holds.
        voters: What each person whose answer on the animal counts brings to the vote.
        demand: What the vote for a box must reach.

    Returns:
        The box of each such photo, or instant of a clip. Any other frame has none yet.
    """
    drawers = {person: voters[person] for person, hers in held.items() if hers and person in voters}
    found: dict[Frame, Rectangle] = {}
    for frame in {frame for person in drawers for frame in held[person]}:
        drawn = [(person, held[person][frame]) for person in drawers if frame in held[person]]
        for candidate in _candidates(drawn, lambda a, b: _are_one_box(a, b, demand.least_overlap)):
            # The lead counts every other drawer against a candidate, so one candidate of a frame
            # at most reaches a target above 0.
            if _is_there({person for person, _ in candidate}, drawers, demand):
                found[frame] = _median_box(
                    [(drawers[person], box.box) for person, box in candidate]
                )
    return found


def spans_in_force(
    marked: Mapping[PersonId, Collection[BehaviourSpan]],
    voters: Mapping[PersonId, BoxVoter],
    demand: PresenceDemand,
) -> list[BehaviourSpan]:
    """Give the spans of one behaviour that the vote puts in force on an animal.

    Args:
        marked: The spans of the behaviour that each person marked.
        voters: What each person whose answer on the animal's behaviour votes brings. A person
            among them without the span votes absent.
        demand: What the vote for a span must reach.

    Returns:
        The spans, in time order.
    """
    drawn = [(person, span) for person in voters for span in marked.get(person, ())]
    found: list[BehaviourSpan] = []
    for candidate in _candidates(drawn, lambda a, b: span_overlap(a, b) >= demand.least_overlap):
        if _is_there({person for person, _ in candidate}, voters, demand):
            starts = _weighed([(voters[person], span.start) for person, span in candidate])
            ends = _weighed([(voters[person], span.end) for person, span in candidate])
            found.append(BehaviourSpan(median_side(starts), median_side(ends)))
    return sorted(found)


def span_overlap(first: BehaviourSpan, second: BehaviourSpan) -> float:
    """Measure how much two spans overlap, as the time they share over the time they cover.

    Args:
        first: One span.
        second: The other span.

    Returns:
        A number from 0, spans that share no time, to 1, equal spans.
    """
    if first == second:
        # Two equal spans of no length share the one instant that they cover.
        return 1.0
    shared = min(first.end, second.end) - max(first.start, second.start)
    if shared <= dt.timedelta(0):
        return 0.0
    return shared / (max(first.end, second.end) - min(first.start, second.start))


def median_side[Side: (float, dt.datetime)](
    weighed: Sequence[tuple[Side, Points]] | Sequence[tuple[Side, LearnedWeight]],
) -> Side:
    """Find the weighted median of one side of a box, or of one end of a span.

    A side may lie anywhere, so it goes midway where the weight splits into two equal halves, and
    two equal people give their midpoint (D-687). ``pacha.annotation.consensus.rule``
    keeps the lower median for counts, which are whole numbers.

    Args:
        weighed: Where each person puts the side, with her weight.

    Returns:
        The place at which half of the weight lies on either side.

    Raises:
        ValueError: When nobody brings any weight.
    """
    # Reliability 0.5 is worth no points, so a side without weight neither places the median nor
    # ends the gap whose middle it takes.
    ordered = sorted((side, weight) for side, weight in weighed if weight > 0)
    if not ordered:
        message = "a weighted median needs at least one side with weight"
        raise ValueError(message)
    total = sum(weight for _, weight in ordered)
    reached = list(itertools.accumulate(weight for _, weight in ordered))
    crossing = next(place for place, upto in enumerate(reached) if 2 * upto >= total)
    low = ordered[crossing][0]
    if 2 * reached[crossing] > total:
        return low
    return low + (ordered[crossing + 1][0] - low) / 2


def _candidates[Drawn](
    drawn: Iterable[tuple[PersonId, Drawn]], are_one: Callable[[Drawn, Drawn], bool]
) -> list[list[tuple[PersonId, Drawn]]]:
    """Part what people drew into the candidates of the vote.

    Each drawing joins every candidate that holds a drawing one with it. The order in which the
    people come therefore changes no candidate.
    """
    candidates: list[list[tuple[PersonId, Drawn]]] = []
    for person, hers in drawn:
        apart: list[list[tuple[PersonId, Drawn]]] = []
        joined = [(person, hers)]
        for candidate in candidates:
            if any(are_one(hers, other) for _, other in candidate):
                joined.extend(candidate)
            else:
                apart.append(candidate)
        candidates = [*apart, joined]
    return candidates


def _are_one_box(first: HeldBox, second: HeldBox, least_overlap: float) -> bool:
    # The detector's track says already that both boxes show one animal, so a box that someone
    # moved far stays one with the detector's own (D-687).
    if first.on_detected_track and second.on_detected_track:
        return True
    return overlap(first.box, second.box) >= least_overlap


def _is_there(
    present: Collection[PersonId], voters: Mapping[PersonId, BoxVoter], demand: PresenceDemand
) -> bool:
    """Tell whether those who vote present lead by the target and are enough people."""
    lead = sum(
        each.points if person in present else -each.points for person, each in voters.items()
    )
    agreeing = sum(voters[person].people for person in present)
    return lead >= demand.target and agreeing >= demand.minimum_people


def _weighed[Side](
    placed: Sequence[tuple[BoxVoter, Side]],
) -> list[tuple[Side, Points]] | list[tuple[Side, LearnedWeight]]:
    """Give each person's side with her weight in the median.

    The points weigh every side until the calibration knows the drawing of everyone who placed
    one (D-709, D-714).
    """
    learned = [(side, voter.drawing) for voter, side in placed if voter.drawing is not None]
    if len(learned) == len(placed):
        return learned
    return [(side, voter.points) for voter, side in placed]


def _median_box(placed: Sequence[tuple[BoxVoter, Rectangle]]) -> Rectangle:
    """Put each of the four sides at its own weighted median (D-687).

    The width and the height come from the rounded sides in decimal arithmetic. Three people who
    keep a box 0.2 wide therefore get that width, where floats would give 0.20000000000000004 and
    an effect would list moves that nobody could see.
    """
    left, top, right, bottom = (
        _rounded(median_side(_weighed([(voter, side_of(box)) for voter, box in placed])))
        for side_of in _SIDES
    )
    return float(left), float(top), float(right - left), float(bottom - top)


def _rounded(side: float) -> Decimal:
    """Round a side half to even from its shortest text, as the points of the vote are (TC-12)."""
    return Decimal(str(side)).quantize(_FINEST_STEP, rounding=ROUND_HALF_EVEN)


_SIDES: tuple[Callable[[Rectangle], float], ...] = (
    lambda box: box[0],
    lambda box: box[1],
    lambda box: box[0] + box[2],
    lambda box: box[1] + box[3],
)
"""The left, the top, the right and the bottom of a box, whose record keeps a width and a height."""
