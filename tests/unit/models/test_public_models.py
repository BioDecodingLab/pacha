"""Unit tests of the table of public models that a release can download (S12 of D-1061).

The dialog of UC-28 names a public source, a name, a version and a size, and the table holds the
address and the digest that a download needs. Every line here is invented, except the shipped
table, whose lines the first tests read.
"""

import dataclasses
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.public_models import PUBLIC_MODELS, PublicModel, public_model_of
from pacha.models.rules import default_detection_threshold
from pacha.shared_kernel.dtos import ModelToImport
from tests.support.model_files import public_choice

DIGEST: Final = "0123456789abcdef" * 4


def _line(**changes: object) -> PublicModel:
    line = PublicModel(
        source="Invented Wildlife Lab",
        name="Invented Detector",
        version="v2",
        size="compact",
        address="https://example.org/models/invented.onnx",
        file_name="invented.onnx",
        sha256=DIGEST,
        weights_bytes=1_000,
        input_size=640,
        categories=("animal", "person"),
    )
    # mypy cannot match a keyword of a test to the field that it names.
    return dataclasses.replace(line, **changes)  # type: ignore[arg-type]  # The test names its field.


def _choice(line: PublicModel, **changes: str | None) -> ModelToImport:
    return public_choice(line).model_copy(update=changes)


def test_the_first_line_is_the_ultralytics_build_of_megadetector_v6_from_its_publisher() -> None:
    first = PUBLIC_MODELS[0]

    assert (first.source, first.name, first.version, first.size) == (
        "Microsoft AI for Good",
        "MegaDetector",
        "v6",
        "MDV6-yolov9-c",
    )
    assert first.categories == ("animal", "person", "vehicle")


def test_the_ultralytics_build_never_takes_the_size_or_the_threshold_of_the_mit_build() -> None:
    # D-965 names the MIT build «MDV6-mit-yolov9-c» and gives only it a threshold of 0.2.
    build = PUBLIC_MODELS[0]

    assert build.size != "MDV6-mit-yolov9-c"
    assert default_detection_threshold(build.name, build.version, build.size) is None


def test_every_shipped_line_downloads_over_https_and_keeps_a_whole_onnx_file() -> None:
    for line in PUBLIC_MODELS:
        assert line.address.startswith("https://")
        assert line.file_name.endswith(".onnx")


def test_no_two_shipped_lines_name_the_same_model() -> None:
    names = [(line.source, line.name, line.version, line.size) for line in PUBLIC_MODELS]

    assert len(set(names)) == len(names)


def test_a_line_gives_the_row_of_the_dialog_with_its_four_texts_and_no_weights_file() -> None:
    line = _line()

    row = line.to_import()

    assert row == ModelToImport(
        public_source="Invented Wildlife Lab",
        weights_file=None,
        model_name="Invented Detector",
        model_version="v2",
        model_size="compact",
    )
    assert public_model_of(row, (line,)) == line


def test_a_choice_that_names_a_line_finds_it() -> None:
    line = _line()

    assert public_model_of(_choice(line), (line,)) == line


@pytest.mark.parametrize(
    "change",
    [
        {"public_source": "Another Lab"},
        {"model_name": "Another Detector"},
        {"model_version": "v3"},
        {"model_size": "large"},
        {"public_source": None},
    ],
    ids=["source", "name", "version", "size", "no source"],
)
def test_a_choice_that_differs_in_one_text_finds_no_line(change: dict[str, str | None]) -> None:
    line = _line()

    assert public_model_of(_choice(line, **change), (line,)) is None


def test_a_file_that_a_person_gives_matches_no_line_even_under_a_public_name() -> None:
    line = _line()
    given = ModelToImport(
        public_source=None,
        weights_file="/home/a-person/invented.onnx",
        model_name=line.name,
        model_version=line.version,
        model_size=line.size,
    )

    assert public_model_of(given, (line,)) is None


@given(
    padding=st.sampled_from(["", " ", "  ", "\t"]),
    upper=st.booleans(),
)
def test_a_choice_matches_whatever_its_case_and_the_spaces_around_its_texts(
    *, padding: str, upper: bool
) -> None:
    line = _line()
    restyle = str.upper if upper else str.lower

    def typed(text: str) -> str:
        return f"{padding}{restyle(text)}{padding}"

    chosen = _choice(
        line,
        public_source=typed(line.source),
        model_name=typed(line.name),
        model_version=typed(line.version),
        model_size=typed(line.size),
    )

    assert line.matches(chosen)


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": DIGEST[:-1]},
        {"sha256": DIGEST + "0"},
        {"sha256": DIGEST.upper()},
        {"sha256": "g" * 64},
        {"file_name": "folder/invented.onnx"},
        {"file_name": "invented.pt"},
        {"file_name": ""},
        {"weights_bytes": 0},
        {"input_size": 0},
        {"categories": ()},
        {"source": " "},
        {"name": ""},
        {"version": ""},
        {"size": ""},
        {"address": ""},
    ],
    ids=[
        "63 digits",
        "65 digits",
        "upper case",
        "not hexadecimal",
        "file name in a folder",
        "file name not ONNX",
        "no file name",
        "no bytes",
        "no input",
        "no categories",
        "blank source",
        "no name",
        "no version",
        "no size",
        "no address",
    ],
)
def test_a_line_that_no_download_could_use_or_check_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"needs|names"):
        _line(**change)


def test_a_line_of_one_byte_and_one_pixel_stands() -> None:
    line = _line(weights_bytes=1, input_size=1, categories=("animal",))

    assert (line.weights_bytes, line.input_size) == (1, 1)
