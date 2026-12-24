"""A tiny detector in the layout of an Ultralytics export, which the worker's tests build.

The repository holds no model weights (C23 of D-1066), so a test writes this detector into its
own folder. The detector ignores what a photo shows: it gives fixed candidates whose scores grow
with the photo's mean brightness. A white photo of the detector's input size therefore gives each
candidate its weight as its score, and a black photo gives every score 0, so a test predicts every
box. The worker reads the same layout from MegaDetector v6 in ONNX (pacha_worker/detection.py).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
from PIL import Image

from pacha.models.local_models import MODELS_FOLDER, ModelFolders
from pacha.models.model_reader import ModelDescription
from pacha.shared_kernel.identifiers import ModelId

TINY_INPUT: Final = 32
"""The side, in pixels, of the tiny detector's square input."""

# Opset 17 keeps ReduceMean's axes as an attribute, which the helper writes simply, and every
# ONNX Runtime of the last years reads it.
_OPSET: Final = 17
# ONNX Runtime 1.32 reads files of IR version 10 and below.
_IR_VERSION: Final = 10


@dataclass(frozen=True, slots=True)
class Candidate:
    """One candidate box of the tiny detector, in input pixels.

    Attributes:
        centre: The box's centre, x then y.
        size: The box's width and height.
        weights: The score of each category for a white photo.
    """

    centre: tuple[float, float]
    size: tuple[float, float]
    weights: tuple[float, ...]


CANDIDATES: Final = (
    Candidate(centre=(8.0, 8.0), size=(8.0, 8.0), weights=(0.9, 0.1)),
    # Overlaps the first box of category 0 by 49 of 79 square pixels, about 0.62, so it drops.
    Candidate(centre=(9.0, 9.0), size=(8.0, 8.0), weights=(0.6, 0.0)),
    Candidate(centre=(24.0, 20.0), size=(10.0, 6.0), weights=(0.0, 0.5)),
    # Lies under the lowest kept score of 0.05 even on a white photo.
    Candidate(centre=(16.0, 28.0), size=(4.0, 4.0), weights=(0.04, 0.0)),
    # Covers the first box exactly, but of category 1, so it stays.
    Candidate(centre=(8.0, 8.0), size=(8.0, 8.0), weights=(0.0, 0.3)),
)
"""Five candidates of two categories, which leave three boxes on a white photo."""


def tiny_detector(
    path: Path,
    candidates: Sequence[Candidate] = CANDIDATES,
    input_size: int = TINY_INPUT,
) -> Path:
    """Write the tiny detector's ONNX file.

    Args:
        path: The file to write, inside the test's folder.
        candidates: The detector's fixed candidates, all with as many categories.
        input_size: The side of the detector's square input.

    Returns:
        The path of the written file.
    """
    categories = len(candidates[0].weights)
    positions = np.array(
        [[[*candidate.centre, *candidate.size] for candidate in candidates]], dtype=np.float32
    ).transpose(0, 2, 1)
    weights = np.array(
        [[candidate.weights for candidate in candidates]], dtype=np.float32
    ).transpose(0, 2, 1)
    nodes = [
        helper.make_node("ReduceMean", ["images"], ["brightness"], axes=[1, 2, 3], keepdims=1),
        helper.make_node("Reshape", ["brightness", "scalar_shape"], ["scale"]),
        helper.make_node("Mul", ["scale", "weights"], ["scores"]),
        helper.make_node("Concat", ["positions", "scores"], ["output0"], axis=1),
    ]
    graph = helper.make_graph(
        nodes,
        "tiny_detector",
        inputs=[
            helper.make_tensor_value_info(
                "images", TensorProto.FLOAT, [1, 3, input_size, input_size]
            )
        ],
        outputs=[
            helper.make_tensor_value_info(
                "output0", TensorProto.FLOAT, [1, 4 + categories, len(candidates)]
            )
        ],
        initializer=[
            numpy_helper.from_array(positions, "positions"),
            numpy_helper.from_array(weights, "weights"),
            numpy_helper.from_array(np.array([1, 1, 1], dtype=np.int64), "scalar_shape"),
        ],
    )
    return save_model(graph, path)


def save_model(graph: onnx.GraphProto, path: Path) -> Path:
    """Write a tiny model's graph as an ONNX file that the worker's ONNX Runtime reads.

    Args:
        graph: The model's graph.
        path: The file to write, inside the test's folder.

    Returns:
        The path of the written file.
    """
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", _OPSET)])
    model.ir_version = _IR_VERSION
    onnx.checker.check_model(model)
    onnx.save(model, path)
    return path


def uniform_photo(path: Path, grey: int, size: tuple[int, int] = (TINY_INPUT, TINY_INPUT)) -> Path:
    """Write an invented photo of one grey, in PNG, so every pixel keeps its exact value.

    Args:
        path: The file to write, inside the test's folder.
        grey: The value of every pixel, from 0 for black to 255 for white.
        size: The photo's width and height.

    Returns:
        The path of the written file.
    """
    Image.new("RGB", size, (grey, grey, grey)).save(path, format="PNG")
    return path


def place_tiny_detector(folder: Path, model: ModelId, categories: tuple[str, ...]) -> None:
    """Put the tiny detector's files where the cloud store's copy of a model arrives (S6).

    Args:
        folder: PACHA's data folder.
        model: The stored model that the files belong to.
        categories: The names of the detector's categories, in their order.
    """
    ModelFolders(folder / MODELS_FOLDER).place(
        model,
        tiny_detector(folder / "tiny.onnx"),
        "weights.onnx",
        ModelDescription(input_size=TINY_INPUT, categories=categories),
        copy=True,
    )
