"""What a model's file says of itself: whether ONNX Runtime opens it, its input and its categories.

A model made by a third party enters through the anticorruption layer of UC-28 (TC-5). This
module is the one place that reads such a file: it gives the core the side of the model's input
and the model's own categories as plain values, and no name that the file's format uses reaches
the rest of the core. The worker runs the model; the core only opens the file to check it
(D-1058).
"""

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

# pylint: disable-next=unused-import  # Only the import's effect counts: it sets the telemetry switch.
import pacha_worker  # noqa: F401  # Sets ONNX Runtime's telemetry switch before the library loads.

# isort: split
# pylint: disable-next=wrong-import-order  # The switch above must come before ONNX Runtime loads.
import onnxruntime  # type: ignore[import-untyped]  # ONNX Runtime has no types; _Session has.

# pylint: disable-next=wrong-import-order  # The switch above must come before ONNX Runtime loads.
from onnxruntime.capi import (  # type: ignore[import-untyped]  # The module has no types either.
    onnxruntime_pybind11_state as ort_errors,
)

_FLOAT_IMAGE: Final = "tensor(float)"
_IMAGE_RANK: Final = 4
_BOX_ROWS: Final = 4
"""The rows of a detector's output that hold a box (its centre and its size) before the scores."""
_DETECTOR_RANK: Final = 3
_CLASSIFIER_RANK: Final = 2
_SQUARE: Final = 2
"""The numbers that give a square's width and height."""
_QUIET: Final = 3
"""ONNX Runtime's log level for errors only; a warning on a file that opens is no news."""

# ONNX Runtime raises one class per kind of fault, and none of them has a common base of its own.
# A file that is no model raises one of these when the session opens, and UC-28 E1 answers it
# with a refusal, not with a fault of the core.
_UNREADABLE: Final = (
    ort_errors.Fail,
    ort_errors.InvalidArgument,
    ort_errors.InvalidGraph,
    ort_errors.InvalidProtobuf,
    ort_errors.NoSuchFile,
    ort_errors.RuntimeException,
)


@dataclass(frozen=True, slots=True)
class ModelDescription:
    """What PACHA reads from a model's file.

    Attributes:
        input_size: The side, in pixels, of the square image that the model reads.
        categories: The model's own categories, in the order of its output. A file that names
            no category gives each one its position, «0», «1» and so on.
    """

    input_size: int
    categories: tuple[str, ...]


class ModelReader(Protocol):
    """Reads a model's file, so that a test plugs in a fake (C12 of D-1066)."""

    def describe(self, path: Path) -> ModelDescription | None:
        """Open the file as a model and describe it.

        Args:
            path: The file.

        Returns:
            What the file says of itself, or None when it is no model that PACHA can run: it
            does not open, it reads no square image, or it names no category.
        """


class _Node(Protocol):
    """The part of ONNX Runtime's description of an input or an output that PACHA reads."""

    @property
    def shape(self) -> Sequence[object]:
        """The dimensions: a number, or a name or None where the size is not fixed."""

    @property
    def type(self) -> str:
        """The element type, such as «tensor(float)»."""


class _Meta(Protocol):
    """The part of a model's metadata that PACHA reads."""

    @property
    def custom_metadata_map(self) -> Mapping[str, str]:
        """The texts that the tool which wrote the file attached to it."""


class _Session(Protocol):
    """The part of ONNX Runtime's session that PACHA uses."""

    def get_inputs(self) -> Sequence[_Node]:
        """Describe the model's inputs."""

    def get_outputs(self) -> Sequence[_Node]:
        """Describe the model's outputs."""

    def get_modelmeta(self) -> _Meta:
        """Give the model's metadata."""


class OnnxReader:
    """Serves ModelReader with ONNX Runtime, on the processor and on one thread.

    One thread keeps the check light: a session with its default settings starts a thread for
    each core of the computer, which a check of one file does not need.
    """

    def describe(self, path: Path) -> ModelDescription | None:
        """Open the file with ONNX Runtime and describe it.

        Args:
            path: The file.

        Returns:
            What the file says of itself, or None when it is no model that PACHA can run.
        """
        if not path.is_file():
            return None
        options = onnxruntime.SessionOptions()
        options.log_severity_level = _QUIET
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        try:
            session: _Session = onnxruntime.InferenceSession(
                str(path), options, providers=["CPUExecutionProvider"]
            )
        except _UNREADABLE:
            return None
        return describe_session(session)


def describe_session(session: _Session) -> ModelDescription | None:
    """Describe an opened model, or refuse a model that reads no square image.

    A detector gives one output of [batch, 4 + categories, boxes], and a classifier one of
    [batch, categories]; the output's position of a category is the category's number.

    Args:
        session: The opened model.

    Returns:
        The description, or None when the model has no single image input or no category.
    """
    inputs, outputs = session.get_inputs(), session.get_outputs()
    if len(inputs) != 1 or len(outputs) != 1:
        return None
    image = inputs[0]
    if image.type != _FLOAT_IMAGE or len(image.shape) != _IMAGE_RANK:
        return None
    metadata = session.get_modelmeta().custom_metadata_map
    side = _input_side(image.shape, metadata)
    categories = _categories(outputs[0].shape, metadata)
    if side is None or not categories:
        return None
    return ModelDescription(input_size=side, categories=categories)


def _input_side(shape: Sequence[object], metadata: Mapping[str, str]) -> int | None:
    """Read the side of the input from its fixed height and width, or from the file's metadata."""
    height, width = shape[2], shape[3]
    if isinstance(height, int) and isinstance(width, int):
        return height if height == width and height > 0 else None
    # A model whose input has no fixed size says its own, as the Ultralytics export does, and
    # the worker needs the side to letterbox each photo (D-1058).
    declared = _literal(metadata.get("imgsz"))
    if (
        isinstance(declared, list | tuple)
        and len(declared) == _SQUARE
        and declared[0] == declared[1]
    ):
        side = declared[0]
        return side if isinstance(side, int) and side > 0 else None
    return None


def _categories(shape: Sequence[object], metadata: Mapping[str, str]) -> tuple[str, ...]:
    """Read the categories from the file's names, or count them from the output's shape."""
    count = _counted(shape)
    if "names" not in metadata:
        return tuple(str(position) for position in range(count or 0))
    names = _literal(metadata["names"])
    if not isinstance(names, dict) or set(names) != set(range(len(names))):
        return ()
    ordered = tuple(names[position] for position in range(len(names)))
    if not all(isinstance(name, str) and name.strip() for name in ordered):
        return ()
    # A file whose fixed output holds another number of categories than it names is damaged, so
    # a mapping built from its names would put a category on the wrong output (UC-28 E1).
    return ordered if count is None or count == len(ordered) else ()


def _counted(shape: Sequence[object]) -> int | None:
    """Count the categories that the output's shape fixes, or None where it fixes none."""
    if len(shape) == _DETECTOR_RANK and isinstance(shape[1], int):
        return max(shape[1] - _BOX_ROWS, 0)
    if len(shape) == _CLASSIFIER_RANK and isinstance(shape[1], int):
        return shape[1]
    return None


def _literal(text: str | None) -> object:
    """Read a Python literal that a tool wrote, or None when the text is missing or no literal."""
    if text is None:
        return None
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None
