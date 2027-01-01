"""The invented memory card of the window's core journey (D-1082, D-1119).

The card of ``main_journey`` holds random noise, which no two runs draw alike. These photos hold
flat colours, so every run draws the same pixels and a screenshot of them is stable. Each photo
stands an hour apart from the next, far beyond the grouping interval of the founding, so each one
is a sequence of its own (D-260).
"""

import io
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw

from tests.support.main_journey import CARD
from tests.support.media_samples import exif

PHOTO_TIMES: Final = (
    "2026:05:10 08:00:00",
    "2026:05:10 09:00:00",
    "2026:05:10 10:00:00",
    "2026:05:10 11:00:00",
)
"""The camera's own clock time of each photo, in UTC-5, within the deployment that
``register_a_visit`` registers. All four are in daylight, so every batch shows the same share of
night, whatever order a run gives the batches."""

_SIZE: Final = (640, 480)
_SKY: Final = (132, 148, 120)
_GROUND: Final = (96, 82, 58)
_ANIMAL: Final = (52, 40, 32)


def _photo(number: int, taken: str) -> bytes:
    """Draw one invented photo: a flat scene with a dark shape that moves to the right."""
    image = Image.new("RGB", _SIZE, _SKY)
    drawing = ImageDraw.Draw(image)
    drawing.rectangle((0, 320, 640, 480), fill=_GROUND)
    left = 90 + 90 * number
    drawing.ellipse((left, 220, left + 200, 360), fill=_ANIMAL)
    drawing.ellipse((left + 150, 190, left + 240, 260), fill=_ANIMAL)
    written = io.BytesIO()
    image.save(written, "JPEG", quality=90, exif=exif(taken))
    return written.getvalue()


def write_card(folder: Path) -> Path:
    """Write the card folder under a journey's folder.

    Args:
        folder: The journey's own folder.

    Returns:
        The card's folder, which the founder types into the import screen.
    """
    card = folder / "cards" / CARD
    photos = card / "DCIM" / "100MEDIA"
    photos.mkdir(parents=True, exist_ok=True)
    for number, taken in enumerate(PHOTO_TIMES, start=1):
        (photos / f"IMG_{number:04}.JPG").write_bytes(_photo(number, taken))
    return card
