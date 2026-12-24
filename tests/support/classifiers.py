"""A tiny classifier in ONNX, which the worker's tests of naming boxes build.

The repository holds no model weights (C23 of D-1066), so a test writes this classifier into its
own folder. Its output is the mean red, green and blue of the crop times the weights of each
category, so a test knows from the colours of a photo which crop the classifier read.
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from onnx import TensorProto, helper, numpy_helper

from tests.support.detectors import save_model


def tiny_classifier(path: Path, weights: Sequence[Sequence[float]], input_size: int) -> Path:
    """Write the tiny classifier's ONNX file, whose batch is fixed at one crop.

    A model imported from outside may fix its batch at 1, so the tiny one does too.

    Args:
        path: The file to write, inside the test's folder.
        weights: Three rows, for red, green and blue, with one value per category.
        input_size: The side of the classifier's square input.

    Returns:
        The path of the written file.
    """
    matrix = np.array(weights, dtype=np.float32)
    nodes = [
        helper.make_node("ReduceMean", ["images"], ["means"], axes=[2, 3], keepdims=0),
        helper.make_node("MatMul", ["means", "weights"], ["output"]),
    ]
    graph = helper.make_graph(
        nodes,
        "tiny_classifier",
        inputs=[
            helper.make_tensor_value_info(
                "images", TensorProto.FLOAT, [1, 3, input_size, input_size]
            )
        ],
        outputs=[helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, matrix.shape[1]])],
        initializer=[numpy_helper.from_array(matrix, "weights")],
    )
    return save_model(graph, path)
