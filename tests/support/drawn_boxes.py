"""Boxes that a person draws, for the tests that edit tracks."""

from pacha.shared_kernel.dtos import BoxSummary
from pacha.shared_kernel.enumerations import BoxOrigin
from pacha.shared_kernel.identifiers import MediaId


def placed_box(media: MediaId) -> BoxSummary:
    """Give a box that a person draws on the medium.

    Args:
        media: The photo or clip.

    Returns:
        The box.
    """
    return BoxSummary(
        media=media,
        bbox_x=0.2,
        bbox_y=0.3,
        bbox_width=0.4,
        bbox_height=0.5,
        origin=BoxOrigin.PLACED_BY_PERSON,
    )
