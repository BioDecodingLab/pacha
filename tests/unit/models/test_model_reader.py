"""Unit tests of the reader that opens a model's file with ONNX Runtime (TC-5, UC-28 E1).

Each test writes the tiny detector of the worker's tests into its own folder, with the metadata
that an Ultralytics export carries, and opens it with the real ONNX Runtime. The reader gives the
core a side and some categories, and refuses a file that no model PACHA can run.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.models.model_reader import ModelDescription, OnnxReader, describe_session
from tests.support.detectors import TINY_INPUT, Candidate
from tests.support.model_files import CATEGORIES, detector_file


def _describe(path: Path) -> ModelDescription | None:
    return OnnxReader().describe(path)


def test_a_detector_with_names_gives_its_input_and_its_categories_in_output_order(
    tmp_path: Path,
) -> None:
    file = detector_file(tmp_path / "detector.onnx")

    assert _describe(file) == ModelDescription(input_size=TINY_INPUT, categories=CATEGORIES)


def test_a_detector_without_names_gives_each_category_its_position(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "detector.onnx", names=None)

    assert _describe(file) == ModelDescription(input_size=TINY_INPUT, categories=("0", "1"))


def test_a_detector_whose_input_is_open_reads_its_side_from_its_metadata(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "detector.onnx", imgsz=(640, 640), dynamic_input=True)

    assert _describe(file) == ModelDescription(input_size=640, categories=CATEGORIES)


def test_an_open_input_without_a_declared_side_is_no_model_pacha_can_run(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "detector.onnx", dynamic_input=True)

    assert _describe(file) is None


def test_names_that_do_not_match_the_fixed_output_describe_a_damaged_file(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "detector.onnx", names=("animal", "person", "vehicle"))

    assert _describe(file) is None


@pytest.mark.parametrize(
    "names",
    [("animal", ""), ("animal", "  ")],
    ids=["empty name", "blank name"],
)
def test_a_category_without_a_name_describes_a_damaged_file(
    tmp_path: Path, names: tuple[str, ...]
) -> None:
    file = detector_file(tmp_path / "detector.onnx", names=names)

    assert _describe(file) is None


@pytest.mark.parametrize("declared", [(640, 480), (0, 0), (-32, -32)])
def test_an_input_that_declares_no_square_of_pixels_is_no_model_pacha_can_run(
    tmp_path: Path, declared: tuple[int, int]
) -> None:
    file = detector_file(tmp_path / "detector.onnx", imgsz=declared, dynamic_input=True)

    assert _describe(file) is None


def test_a_detector_of_three_categories_names_all_three(tmp_path: Path) -> None:
    three = (
        Candidate(centre=(8.0, 8.0), size=(8.0, 8.0), weights=(0.9, 0.1, 0.0)),
        Candidate(centre=(24.0, 20.0), size=(10.0, 6.0), weights=(0.0, 0.5, 0.2)),
    )
    file = detector_file(
        tmp_path / "three.onnx", names=("animal", "person", "vehicle"), candidates=three
    )

    assert _describe(file) == ModelDescription(
        input_size=TINY_INPUT, categories=("animal", "person", "vehicle")
    )


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"", "an empty file"),
        (b"PK\x03\x04 a compressed folder of photos", "a compressed folder"),
        (b"not a model at all", "a text"),
    ],
    ids=["empty", "zip", "text"],
)
def test_a_file_that_is_no_model_is_refused(tmp_path: Path, content: bytes, reason: str) -> None:
    file = tmp_path / "given.onnx"
    file.write_bytes(content)

    assert _describe(file) is None, reason


def test_a_model_cut_short_is_refused(tmp_path: Path) -> None:
    whole = detector_file(tmp_path / "whole.onnx").read_bytes()
    cut = tmp_path / "cut.onnx"
    cut.write_bytes(whole[: len(whole) - 1])

    assert _describe(cut) is None


def test_a_missing_file_and_a_folder_are_refused(tmp_path: Path) -> None:
    assert _describe(tmp_path / "absent.onnx") is None
    assert _describe(tmp_path) is None


@dataclass(frozen=True)
class _Node:
    shape: Sequence[object]
    type: str = "tensor(float)"


@dataclass(frozen=True)
class _Meta:
    custom_metadata_map: Mapping[str, str]


@dataclass(frozen=True)
class _Session:
    """A session that reports what a test sets, for the shapes that no tiny file can show."""

    inputs: Sequence[_Node]
    outputs: Sequence[_Node]
    metadata: Mapping[str, str]

    def get_inputs(self) -> Sequence[_Node]:
        return self.inputs

    def get_outputs(self) -> Sequence[_Node]:
        return self.outputs

    def get_modelmeta(self) -> _Meta:
        return _Meta(self.metadata)


_IMAGE = _Node([1, 3, 640, 640])
_NAMES = {"names": "{0: 'animal', 1: 'person', 2: 'vehicle'}"}


def test_an_output_that_leaves_its_rows_open_takes_its_categories_from_the_file_s_names() -> None:
    # The publisher's export leaves the rows and the boxes of its output open.
    session = _Session([_IMAGE], [_Node([1, "rows", "boxes"])], _NAMES)

    assert describe_session(session) == ModelDescription(
        input_size=640, categories=("animal", "person", "vehicle")
    )


def test_an_output_that_leaves_its_rows_open_and_a_file_without_names_count_no_category() -> None:
    session = _Session([_IMAGE], [_Node([1, "rows", "boxes"])], {})

    assert describe_session(session) is None


@pytest.mark.parametrize(
    ("rows", "categories"),
    [(4, 0), (5, 1), (7, 3)],
    ids=["no category", "one", "three"],
)
def test_a_detector_s_fixed_rows_hold_four_for_the_box_and_one_for_each_category(
    rows: int, categories: int
) -> None:
    session = _Session([_IMAGE], [_Node([1, rows, 8400])], {})

    described = describe_session(session)

    assert (described.categories if described else ()) == tuple(map(str, range(categories)))


def test_a_classifier_s_fixed_output_gives_one_category_for_each_column() -> None:
    session = _Session([_IMAGE], [_Node([1, 3])], {})

    assert describe_session(session) == ModelDescription(input_size=640, categories=("0", "1", "2"))


@pytest.mark.parametrize(
    "session",
    [
        _Session([], [_Node([1, 5, 8])], {}),
        _Session([_IMAGE, _IMAGE], [_Node([1, 5, 8])], {}),
        _Session([_IMAGE], [], {}),
        _Session([_IMAGE], [_Node([1, 5, 8]), _Node([1, 5, 8])], {}),
        _Session([_Node([1, 3, 640, 640], "tensor(int64)")], [_Node([1, 5, 8])], {}),
        _Session([_Node([1, 640, 640])], [_Node([1, 5, 8])], {}),
        _Session([_Node([1, 3, 640, 480])], [_Node([1, 5, 8])], {}),
        _Session([_IMAGE], [_Node([1, 5, 8, 2])], {}),
    ],
    ids=[
        "no input",
        "two inputs",
        "no output",
        "two outputs",
        "input of whole numbers",
        "input of three dimensions",
        "input that is no square",
        "output of four dimensions",
    ],
)
def test_a_model_that_reads_no_single_float_image_or_gives_no_single_output_is_refused(
    session: _Session,
) -> None:
    assert describe_session(session) is None
