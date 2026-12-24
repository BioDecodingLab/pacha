"""The crops that a classifier reads, cut from their media when a job reads them.

Crops are cut when a run reads them and never stored (S6 of D-1061). Each crop is resized to the
model's square input, with its values scaled to 0 to 1 in the RGB channels, the layout that both
the training in PyTorch and the scoring in ONNX Runtime read, so that a model scores what it
learned on.
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING, Final

import numpy as np
from PIL import Image

from pacha.models.worker_messages import Crop
from pacha.shared_kernel.dtos import Box
from pacha_worker.detection import Pixels, open_photo

if TYPE_CHECKING:
    from pathlib import Path

CHANNELS: Final = 3
"""The colour channels of a crop: red, green and blue."""


def cut(photo: Image.Image, box: Box, size: int) -> Pixels:
    """Cut one box out of its photo and resize it to the model's square input.

    Args:
        photo: The photo in RGB.
        box: The rectangle relative to the photo.
        size: The side of the model's square input, in pixels.

    Returns:
        The crop as an array of shape [3, size, size] with values from 0 to 1.
    """
    width, height = photo.size
    left = min(round(box.bbox_x * width), width - 1)
    top = min(round(box.bbox_y * height), height - 1)
    # A box keeps at least one pixel, so a box that rounds to nothing still gives the model an
    # input instead of failing the job.
    right = max(left + 1, round((box.bbox_x + box.bbox_width) * width))
    bottom = max(top + 1, round((box.bbox_y + box.bbox_height) * height))
    part = photo.crop((left, top, right, bottom)).resize((size, size), Image.Resampling.BILINEAR)
    pixels: Pixels = np.asarray(part, dtype=np.float32).transpose(2, 0, 1) / 255.0
    return pixels


def cut_all(crops: Sequence[Crop], size: int) -> Pixels:
    """Cut several crops, reading each of their media once.

    Args:
        crops: The crops, in the order of the rows to give.
        size: The side of the model's square input, in pixels.

    Returns:
        An array of shape [crops, 3, size, size].

    Raises:
        OSError: A medium cannot be read; Pillow's UnidentifiedImageError is one.
    """
    photos: dict[Path, Image.Image] = {}
    rows = np.empty((len(crops), CHANNELS, size, size), dtype=np.float32)
    for index, crop in enumerate(crops):
        if crop.medium not in photos:
            photos[crop.medium] = open_photo(crop.medium)
        rows[index] = cut(photos[crop.medium], crop.box, size)
    return rows
