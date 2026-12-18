"""Unit tests of the folders of models: one folder per model, read by the worker (S6 of D-1061).

A folder holds the weights file and ``model.json``, which says the side of the input and the
categories. The folder takes shape in a hidden folder and moves into place whole, so Synchronisation
never moves half of one. Every folder here lies in the test's own temporary folder.
"""

import uuid
from pathlib import Path

import pytest

from pacha.models.local_models import (
    DESCRIPTION_FILE,
    FILLING_FOLDER,
    INCOMING_FOLDER,
    LocalFillingModel,
    LocalModelFiles,
    ModelFolders,
)
from pacha.models.model_reader import ModelDescription
from pacha.shared_kernel.identifiers import ModelId

DESCRIBED = ModelDescription(input_size=640, categories=("animal", "person", "vehicle"))


def _model() -> ModelId:
    return ModelId(uuid.uuid4())


def _weights(folder: Path, content: bytes = b"weights") -> Path:
    path = folder / "given.onnx"
    path.write_bytes(content)
    return path


def test_a_folder_is_named_by_the_identifier_of_its_model(tmp_path: Path) -> None:
    model = _model()

    assert ModelFolders(tmp_path / "models").folder_of(model) == tmp_path / "models" / str(model)


def test_a_placed_model_gives_its_weights_its_input_size_and_its_categories(tmp_path: Path) -> None:
    model = _model()
    folders = ModelFolders(tmp_path / "models")
    folders.place(model, _weights(tmp_path), "weights.onnx", DESCRIBED, copy=True)

    runnable = LocalModelFiles(tmp_path / "models").runnable(model)

    assert runnable.weights == (folders.folder_of(model) / "weights.onnx",)
    assert runnable.settings.input_size == 640
    assert runnable.categories == ("animal", "person", "vehicle")


def test_a_copy_leaves_the_file_where_it_was_and_a_move_does_not(tmp_path: Path) -> None:
    folders = ModelFolders(tmp_path / "models")
    kept, moved = _weights(tmp_path, b"kept"), tmp_path / "moved.part"
    moved.write_bytes(b"moved")

    folders.place(_model(), kept, "a.onnx", DESCRIBED, copy=True)
    folders.place(_model(), moved, "b.onnx", DESCRIBED, copy=False)

    assert kept.read_bytes() == b"kept"
    assert not moved.exists()


def test_a_placed_folder_holds_only_the_weights_and_the_description(tmp_path: Path) -> None:
    model = _model()
    folders = ModelFolders(tmp_path / "models")

    folders.place(model, _weights(tmp_path), "weights.onnx", DESCRIBED, copy=True)

    assert sorted(path.name for path in folders.folder_of(model).iterdir()) == [
        DESCRIPTION_FILE,
        "weights.onnx",
    ]
    assert not list((tmp_path / "models" / INCOMING_FOLDER).iterdir())


def test_a_folder_that_exists_is_never_replaced(tmp_path: Path) -> None:
    model = _model()
    folders = ModelFolders(tmp_path / "models")
    folders.place(model, _weights(tmp_path, b"first"), "weights.onnx", DESCRIBED, copy=True)

    with pytest.raises(FileExistsError):
        folders.place(model, _weights(tmp_path, b"second"), "weights.onnx", DESCRIBED, copy=True)

    assert (folders.folder_of(model) / "weights.onnx").read_bytes() == b"first"
    assert not list((tmp_path / "models" / INCOMING_FOLDER).iterdir())


def test_a_weights_file_that_does_not_exist_leaves_no_folder_and_nothing_in_the_hidden_folder(
    tmp_path: Path,
) -> None:
    model = _model()
    folders = ModelFolders(tmp_path / "models")

    with pytest.raises(FileNotFoundError):
        folders.place(model, tmp_path / "absent.onnx", "weights.onnx", DESCRIBED, copy=True)

    assert not folders.folder_of(model).exists()
    assert not list((tmp_path / "models" / INCOMING_FOLDER).iterdir())


def test_the_part_file_of_a_download_lies_in_the_hidden_folder(tmp_path: Path) -> None:
    part = ModelFolders(tmp_path / "models").part_file("abc")

    assert part == tmp_path / "models" / INCOMING_FOLDER / "abc.part"
    assert part.parent.is_dir()


def test_no_model_identifier_starts_with_the_hidden_folders_dot() -> None:
    # Synchronisation reads each folder of models whose name is an identifier and no other (S6).
    assert not str(uuid.uuid4()).startswith(".")
    assert INCOMING_FOLDER.startswith(".")


def test_a_model_without_a_folder_has_no_weights_to_run(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no description"):
        LocalModelFiles(tmp_path / "models").runnable(_model())


def test_a_folder_whose_weights_file_is_missing_has_no_weights_to_run(tmp_path: Path) -> None:
    model = _model()
    folders = ModelFolders(tmp_path / "models")
    folders.place(model, _weights(tmp_path), "weights.onnx", DESCRIBED, copy=True)
    (folders.folder_of(model) / "weights.onnx").unlink()

    with pytest.raises(FileNotFoundError, match="no weights file"):
        LocalModelFiles(tmp_path / "models").runnable(model)


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "{}",
        '{"weights": "w.onnx", "input_size": "640", "categories": ["a"]}',
        '{"weights": "w.onnx", "input_size": 640, "categories": [1]}',
        '{"weights": "w.onnx", "input_size": 640, "categories": ["a"], "extra": 1}',
    ],
    ids=["text", "empty", "input as text", "category as number", "unknown field"],
)
def test_a_damaged_description_is_refused(tmp_path: Path, text: str) -> None:
    model = _model()
    folder = tmp_path / "models" / str(model)
    folder.mkdir(parents=True)
    (folder / DESCRIPTION_FILE).write_text(text, encoding="utf-8")

    with pytest.raises(ValueError, match="damaged"):
        LocalModelFiles(tmp_path / "models").runnable(model)


@pytest.mark.parametrize("name", ["../outside.onnx", "sub/folder.onnx", "/absolute.onnx"])
def test_a_description_that_names_a_file_outside_the_folder_is_refused(
    tmp_path: Path, name: str
) -> None:
    # Any member can write into the shared folder, so a copied description may lie (S6).
    model = _model()
    folder = tmp_path / "models" / str(model)
    folder.mkdir(parents=True)
    text = f'{{"weights": "{name}", "input_size": 640, "categories": ["a"]}}'
    (folder / DESCRIPTION_FILE).write_text(text, encoding="utf-8")

    with pytest.raises(ValueError, match="outside its folder"):
        LocalModelFiles(tmp_path / "models").runnable(model)


def _filling_folder(models: Path, description: str | None) -> Path:
    """Place the folder that a release ships for the filling model, with or without its text."""
    folder = models / FILLING_FOLDER
    folder.mkdir(parents=True)
    (folder / "tracker.onnx").write_bytes(b"weights")
    if description is not None:
        (folder / DESCRIPTION_FILE).write_text(description, encoding="utf-8")
    return folder


def test_a_computer_whose_release_placed_no_filling_folder_has_no_filling_model(
    tmp_path: Path,
) -> None:
    assert LocalFillingModel(tmp_path / "models").filling_model() is None


def test_the_filling_folder_gives_its_weights_and_the_side_of_its_input(tmp_path: Path) -> None:
    description = '{"weights": "tracker.onnx", "input_size": 256, "categories": []}'
    folder = _filling_folder(tmp_path / "models", description)

    model = LocalFillingModel(tmp_path / "models").filling_model()

    assert model is not None
    assert model.weights == (folder / "tracker.onnx",)
    assert model.settings.input_size == 256
    assert not model.categories


def test_a_filling_folder_without_its_description_is_a_fault_and_no_missing_model(
    tmp_path: Path,
) -> None:
    _filling_folder(tmp_path / "models", None)

    with pytest.raises(FileNotFoundError, match="the filling model"):
        LocalFillingModel(tmp_path / "models").filling_model()
