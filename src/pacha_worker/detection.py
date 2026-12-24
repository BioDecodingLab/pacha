"""The detector that the worker runs with ONNX Runtime, from a photo to its boxes.

The worker reads a detector in the layout of an Ultralytics export, the form of MegaDetector v6
in ONNX: one input of shape [1, 3, S, S], an RGB image scaled to 0 to 1, and one output of shape
[1, 4 + C, N]. Each of the N candidates gives its centre, width and height in input pixels and
one score per category, C of them. The photo enters letterboxed: scaled to fit S by S without
distortion and centred on grey, as the model saw its training images. The installer carries
ONNX Runtime only, so the worker runs a detector on the processor of any computer (C49 of
D-1075).
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

import numpy as np
import numpy.typing as npt
import onnxruntime  # type: ignore[import-untyped]  # ONNX Runtime has no types; _Session has.
import pi_heif
from PIL import Image, ImageEnhance, UnidentifiedImageError

from pacha.models.worker_messages import DetectedBox, JobSheet
from pacha.shared_kernel.dtos import Box

type Pixels = npt.NDArray[np.float32]
"""An image or a model's output as an array of 32-bit floats."""

type Corners = npt.NDArray[np.float64]
"""Boxes as their left, top, right and bottom edges, in 64-bit floats."""

OVERLAP_LIMIT: Final = 0.45
"""The overlap above which a box of a category hides a lower-scored box of the same category.

The overlap is the area that two boxes share over the area they cover together. YOLOv5, the base
of MegaDetector v5, keeps 0.45 by default, and the design gives no figure of its own.
"""

PADDING_GREY: Final = 114
"""The grey around a letterboxed photo, the value that Ultralytics pads its training images with."""

_POSITION: Final = 4
"""The values that open each candidate of the output: its centre's x and y, its width and height."""

_OUTPUT_DIMENSIONS: Final = 3

BRIGHTER_FACTOR: Final = 2.0
"""The gain of a brighter copy: each pixel's value doubles, and white caps it (UC-02 V16)."""

UNREADABLE: Final = (UnidentifiedImageError, OSError)
"""What Pillow raises for a medium it cannot read, which a job leaves out and goes on without.

Pillow raises UnidentifiedImageError for a file that is no photo and OSError for a file it
cannot read.
"""

# pi-heif teaches Pillow to open HEIC photos, which Media imports beside JPEG (D-1048).
pi_heif.register_heif_opener()


class _Input(Protocol):
    """The part of ONNX Runtime's description of an input that the worker reads."""

    @property
    def name(self) -> str:
        """The input's name, which a run takes as the key of its array."""


class _Session(Protocol):
    """The part of ONNX Runtime's session that the worker uses (C12 of D-1066)."""

    def get_inputs(self) -> Sequence[_Input]:
        """Describe the model's inputs."""

    def run(self, output_names: None, input_feed: dict[str, Pixels]) -> list[Pixels]:
        """Run the model on one input and give every output."""


@dataclass(frozen=True, slots=True)
class Frame:
    """Where a photo sits inside the letterboxed input, to map a box back onto the photo.

    Attributes:
        scale_x: Input pixels per photo pixel across.
        scale_y: Input pixels per photo pixel down.
        left: The input pixels of grey on the left of the photo.
        top: The input pixels of grey above the photo.
        width: The photo's width in pixels.
        height: The photo's height in pixels.
    """

    scale_x: float
    scale_y: float
    left: int
    top: int
    width: int
    height: int


def usable_cores() -> int:
    """Count the processor cores that this process may use.

    ONNX Runtime pins its threads to cores unless it is given their number, and pinning fails
    where the process may use only some of the cores, as on a shared cluster node.

    Returns:
        The cores of the process's affinity where the system tells it, else every core.
    """
    affinity = getattr(os, "sched_getaffinity", None)
    if affinity is not None:
        return len(affinity(0))
    return os.cpu_count() or 1


def onnx_files(sheet: JobSheet) -> tuple[Path, ...]:
    """Give the ONNX files among a job sheet's weights: the job's model, then each classifier.

    Args:
        sheet: A sheet whose weights hold one ONNX file for its model and one for each of its
            classifiers, in that order.

    Returns:
        The ONNX files in the order of the weights.

    Raises:
        ValueError: The weights hold another number of ONNX files.
    """
    found = tuple(path for path in sheet.weights if path.suffix.lower() == ".onnx")
    if len(found) != 1 + len(sheet.classifiers):
        wanted = (
            f"one ONNX file for its model and one for each of its {len(sheet.classifiers)} "
            "classifiers"
            if sheet.classifiers
            else "one ONNX file among its weights"
        )
        problem = f"a model's job names {wanted}, not {list(found)}"
        raise ValueError(problem)
    return found


def onnx_file(sheet: JobSheet) -> Path:
    """Give the ONNX file of the model that a job sheet runs, ahead of its classifiers.

    Args:
        sheet: A sheet whose weights onnx_files accepts.

    Returns:
        The model's ONNX file.

    Raises:
        ValueError: The weights hold another number of ONNX files than the sheet's models.
    """
    return onnx_files(sheet)[0]


def open_photo(path: Path) -> Image.Image:
    """Read a photo whole, in RGB.

    Args:
        path: The photo's file, JPEG or HEIC among the formats Pillow reads.

    Returns:
        The photo's pixels.
    """
    with Image.open(path) as photo:
        return photo.convert("RGB")


def brighten(photo: Image.Image) -> Image.Image:
    """Give a brighter copy of a photo, which a run reads in place of the photo as taken.

    The annotator asks for the copy when a night photo shows eyes that the detector missed
    (UC-02 V16). The design gives no factor, so the factor is the code's choice: the copy doubles
    each pixel's value and clips at white, so a shadow at 40 of 255 reaches 80.

    Args:
        photo: The photo as taken; it stays as it is, since the stored media never change.

    Returns:
        The brighter copy, a new image.
    """
    return ImageEnhance.Brightness(photo).enhance(BRIGHTER_FACTOR)


def letterbox(photo: Image.Image, size: int) -> tuple[Pixels, Frame]:
    """Fit a photo into the square input of a model without distorting it.

    Args:
        photo: The photo in RGB.
        size: The side of the model's square input, in pixels.

    Returns:
        The input as an array of shape [1, 3, size, size] with values from 0 to 1, and where
        the photo sits inside it.
    """
    width, height = photo.size
    scale = min(size / width, size / height)
    inner = (max(1, round(width * scale)), max(1, round(height * scale)))
    canvas = Image.new("RGB", (size, size), (PADDING_GREY,) * 3)
    left, top = (size - inner[0]) // 2, (size - inner[1]) // 2
    canvas.paste(photo.resize(inner, Image.Resampling.BILINEAR), (left, top))
    channels_first = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1) / 255.0
    frame = Frame(inner[0] / width, inner[1] / height, left, top, width, height)
    return np.ascontiguousarray(channels_first[np.newaxis]), frame


def boxes_from(output: Pixels, frame: Frame, lowest_score: float) -> tuple[DetectedBox, ...]:
    """Read the boxes of one photo from a detector's output.

    Each candidate takes its best category. The candidates under the lowest score drop, and a
    candidate that overlaps a better one of its category beyond OVERLAP_LIMIT drops too.

    Args:
        output: The detector's output, of shape [1, 4 + C, N].
        frame: Where the photo sits inside the input.
        lowest_score: The lowest score of a box to keep.

    Returns:
        The boxes relative to the photo, best score first.

    Raises:
        ValueError: The output has another shape, so the model is no detector of this layout.
    """
    if output.ndim != _OUTPUT_DIMENSIONS or output.shape[0] != 1 or output.shape[1] <= _POSITION:
        problem = f"a detector gives [1, 4 + categories, boxes], not an output of {output.shape}"
        raise ValueError(problem)
    corners, categories, scores = _candidates(output, frame, lowest_score)
    boxes: list[DetectedBox] = []
    for index in _kept_by_overlap(corners, scores, categories):
        box = _relative(corners[index], frame)
        if box is not None:
            category, score = int(categories[index]), float(scores[index])
            boxes.append(DetectedBox(box=box, category=category, score=score))
    return tuple(boxes)


def _candidates(
    output: Pixels, frame: Frame, lowest_score: float
) -> tuple[Pixels, npt.NDArray[np.intp], Pixels]:
    """Give the corners, best category and score of each candidate that reaches the lowest score."""
    rows = output[0].T
    scores = rows[:, _POSITION:]
    best = scores.max(axis=1)
    kept = best >= lowest_score
    return _corners(rows[kept, :_POSITION], frame), scores.argmax(axis=1)[kept], best[kept]


class OnnxDetector:
    """A detector loaded once from its ONNX weights, which then finds the boxes of each photo.

    Attributes:
        input_size: The side of the model's square input, in pixels.
    """

    def __init__(self, weights: Path, input_size: int) -> None:
        """Load the detector's weights into an ONNX Runtime session on the processor.

        Args:
            weights: The detector's ONNX file.
            input_size: The side of the model's square input, in pixels.
        """
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = usable_cores()
        options.inter_op_num_threads = 1
        self._session: _Session = onnxruntime.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input = self._session.get_inputs()[0].name
        self.input_size = input_size

    def detect(self, photo: Image.Image, lowest_score: float) -> tuple[DetectedBox, ...]:
        """Find the boxes of one photo.

        Args:
            photo: The photo in RGB.
            lowest_score: The lowest score of a box to keep.

        Returns:
            The boxes relative to the photo, best score first.
        """
        pixels, frame = letterbox(photo, self.input_size)
        output = self._session.run(None, {self._input: pixels})[0]
        return boxes_from(output, frame, lowest_score)


def _corners(centres_and_sizes: Pixels, frame: Frame) -> Pixels:
    """Turn centres and sizes in input pixels into the corners of each box in photo pixels."""
    x, y, width, height = centres_and_sizes.T
    left = (x - width / 2 - frame.left) / frame.scale_x
    top = (y - height / 2 - frame.top) / frame.scale_y
    right = (x + width / 2 - frame.left) / frame.scale_x
    bottom = (y + height / 2 - frame.top) / frame.scale_y
    return np.stack([left, top, right, bottom], axis=1)


def _kept_by_overlap(
    corners: Pixels, scores: Pixels, categories: npt.NDArray[np.intp]
) -> list[int]:
    """Keep the best box of each group of overlapping boxes of one category, best first."""
    # Shifting each category to a region of its own keeps boxes of two categories apart, so one
    # pass over all boxes compares only boxes of the same category.
    reach = float(np.abs(corners).max(initial=0.0)) + 1.0
    # 64-bit floats give an overlap of exactly OVERLAP_LIMIT where the boxes do, so the limit
    # itself keeps the box, as torchvision's suppression of boxes does.
    shifted: Corners = corners.astype(np.float64) + (categories * 2 * reach)[:, np.newaxis]
    order = np.argsort(-scores, kind="stable")
    kept: list[int] = []
    while order.size:
        first, rest = int(order[0]), order[1:]
        kept.append(first)
        order = rest[_overlap(shifted[first], shifted[rest]) <= OVERLAP_LIMIT]
    return kept


def _overlap(box: Corners, others: Corners) -> Corners:
    """Measure the area that a box shares with each other box over the area they cover together."""
    width = np.clip(np.minimum(box[2], others[:, 2]) - np.maximum(box[0], others[:, 0]), 0, None)
    height = np.clip(np.minimum(box[3], others[:, 3]) - np.maximum(box[1], others[:, 1]), 0, None)
    shared = width * height
    area = (box[2] - box[0]) * (box[3] - box[1])
    areas = (others[:, 2] - others[:, 0]) * (others[:, 3] - others[:, 1])
    together = area + areas - shared
    # Two boxes without area share nothing, so their overlap stays 0 instead of a division by 0.
    overlap: Corners = np.divide(shared, together, out=np.zeros_like(shared), where=together > 0)
    return overlap


def _relative(corners: Pixels, frame: Frame) -> Box | None:
    """Clip a box to the photo and give it relative to the photo, or None when nothing remains."""
    # A box's start plus its size must stay within the photo. In 32-bit floats, a box clipped at
    # the photo's edge can end a hundred-millionth past it, so the shares use 64-bit floats.
    edges: Corners = corners.astype(np.float64)
    left, right = np.clip(edges[[0, 2]], 0, frame.width) / frame.width
    top, bottom = np.clip(edges[[1, 3]], 0, frame.height) / frame.height
    if right <= left or bottom <= top:
        return None
    return Box(
        bbox_x=float(left),
        bbox_y=float(top),
        bbox_width=float(right - left),
        bbox_height=float(bottom - top),
    )
