"""Where a box lies and how much two boxes overlap, as the rules of several modules read them.

Annotation compares the boxes that two people hold on one animal (UC-09 main.2), and Models and
datasets compares the boxes that a detector found on two photos (D-478). Both measure the overlap
here, so the measure exists once.
"""

from pacha.shared_kernel.identifiers import MediaId

Rectangle = tuple[float, float, float, float]
"""A box as the record keeps it: left, top, width and height, each between 0 and 1."""

Frame = tuple[MediaId, int | None]
"""Where a box lies: the medium, and the instant in microseconds when the medium is a clip."""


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
