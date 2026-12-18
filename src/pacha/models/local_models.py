"""This computer's folders of models: one folder per model, which the worker reads (S6 of D-1061).

Each model keeps its weights in a folder of its own, named by the model's identifier, inside the
folder «models» of the data folder. The folder holds the weights file and ``model.json``, which
says the side of the model's input and its categories. Synchronisation's ``WeightFiles`` moves
each model's folder to the shared folder and to the other computers once the exchange runs it, so
a computer that receives the files reads the model as the computer that imported it does (D-263,
S6 of D-1061). No code runs that move yet, so until then the weights stay on the computer that
imported them. The worker reads the weights from the folder and never opens a database (D-1058).
"""

import shutil
import uuid
from pathlib import Path, PurePosixPath
from typing import Final

from pydantic import ValidationError

from pacha.models.model_reader import ModelDescription
from pacha.models.ports import RunnableModel
from pacha.models.worker_messages import RunSettings
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ModelId

MODELS_FOLDER: Final = "models"
"""The folder of the data folder that holds one folder per model."""

DESCRIPTION_FILE: Final = "model.json"
"""The file of a model's folder that says its input size and its categories."""

INCOMING_FOLDER: Final = ".incoming"
"""The hidden folder of the folder of models where a download waits and a model's folder is made.

Its name starts with a dot, and no model's identifier does, so Synchronisation's move never reads
it as a model's folder (S6 of D-1061).
"""


class StoredDescription(FrozenModel):
    """The text of ``model.json``: what the worker needs of a model besides its weights file.

    Attributes:
        weights: The name of the ONNX file in the model's folder.
        input_size: The side, in pixels, of the square image that the model reads.
        categories: The model's own categories, in the order of its output.
    """

    weights: str
    input_size: int
    categories: tuple[str, ...]


class ModelFolders:
    """Places a model's files in its folder and finds them again."""

    def __init__(self, root: Path) -> None:
        """Keep the folder of models.

        Args:
            root: This computer's folder of models; it need not exist yet.
        """
        self._root = root

    def folder_of(self, model: ModelId) -> Path:
        """Give the folder that holds a model's weights, which may not exist.

        Args:
            model: The model.

        Returns:
            The folder, named by the model's identifier.
        """
        return self._root / str(model)

    def part_file(self, name: str) -> Path:
        """Give the part file where the download named so keeps what arrived.

        Args:
            name: A name that tells the download from every other, such as the weights' digest.

        Returns:
            The part file's path; its folder is made when it does not exist.
        """
        folder = self._root / INCOMING_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{name}.part"

    def place(
        self, model: ModelId, weights: Path, name: str, described: ModelDescription, *, copy: bool
    ) -> None:
        """Put a model's weights file and its description in the model's folder.

        The folder takes shape in the hidden folder and moves into place in one step, so another
        computer's copy never reads half a folder.

        Args:
            model: The model.
            weights: The weights file.
            name: The weights file's name in the folder, a plain name that ends in «.onnx».
            described: What the file says of itself.
            copy: True to copy the file, which a person gave and keeps; False to move it, as a
                downloaded part file moves, so the weights never take room twice.

        Raises:
            FileExistsError: When the model's folder exists already.
            OSError: When the disk refuses a write, such as when it is full. What the call
                made in the hidden folder goes before the error leaves.
        """
        incoming = self._root / INCOMING_FOLDER
        incoming.mkdir(parents=True, exist_ok=True)
        building = incoming / f"{uuid.uuid4()}.folder"
        building.mkdir()
        try:
            if copy:
                shutil.copyfile(weights, building / name)
            else:
                weights.replace(building / name)
            stored = StoredDescription(
                weights=name, input_size=described.input_size, categories=described.categories
            )
            (building / DESCRIPTION_FILE).write_text(stored.model_dump_json(), encoding="utf-8")
            target = self.folder_of(model)
            if target.exists():
                raise FileExistsError(str(target))
            building.replace(target)
        finally:
            shutil.rmtree(building, ignore_errors=True)


class LocalModelFiles:
    """Serves ModelFilesPort from the folders that ``ModelFolders`` fills.

    The worker runs the weights that this adapter names, with the settings and the categories
    that the model's description gives (D-1058).
    """

    def __init__(self, root: Path) -> None:
        """Keep the folder of models.

        Args:
            root: This computer's folder of models.
        """
        self._folders = ModelFolders(root)

    def runnable(self, model: ModelId) -> RunnableModel:
        """Give what the worker needs to run a model whose folder this computer holds.

        Args:
            model: A model whose weights this computer holds.

        Returns:
            The model's weights file, the settings of its jobs and its categories.

        Raises:
            FileNotFoundError: When this computer holds no folder, no description or no weights
                file of the model, such as before the cloud store's copy arrives.
            ValueError: When the description is no valid text or names a file outside the folder.
        """
        return runnable_in(self._folders.folder_of(model), f"model {model}")


FILLING_FOLDER: Final = "filling"
"""The folder of the folder of models that holds the filling model, which a release ships (D-469).

Synchronisation moves only the folders of the models that records list, so no record names this
one, and the release places the files there, as the installer carries them (S6 of D-1061).
"""


class LocalFillingModel:
    """Serves FillingModelPort from the folder ``filling`` of the folder of models (D-469).

    The folder holds the ONNX file of the filling model and a ``model.json`` that names the file,
    gives the side of the model's input and lists no categories, since a tracker names none.
    """

    def __init__(self, root: Path) -> None:
        """Keep the folder of models.

        Args:
            root: This computer's folder of models.
        """
        self._folder = root / FILLING_FOLDER

    def filling_model(self) -> RunnableModel | None:
        """Give the filling model's weights and settings, or None when this computer has none.

        Returns:
            The model, or None when the release placed no folder, which leaves tracks as they are.

        Raises:
            ValueError: When the folder's description is damaged or names a file outside it.
            FileNotFoundError: When the folder holds a description but not the weights file.
        """
        if not self._folder.is_dir():
            return None
        return runnable_in(self._folder, "the filling model")


def runnable_in(folder: Path, label: str) -> RunnableModel:
    """Read what the worker needs of a model from its folder.

    Args:
        folder: The folder of a model, with its weights file and ``model.json``.
        label: What the folder holds, for the message of a failure.

    Returns:
        The model's weights file, the settings of its jobs and its categories.

    Raises:
        FileNotFoundError: When the folder holds no description or no weights file.
        ValueError: When the description is no valid text or names a file outside the folder.
    """
    try:
        text = (folder / DESCRIPTION_FILE).read_text(encoding="utf-8")
    except FileNotFoundError as error:
        message = f"this computer holds no description of the weights of {label}"
        raise FileNotFoundError(message) from error
    try:
        stored = StoredDescription.model_validate_json(text)
    except ValidationError as error:
        message = f"the description of the weights of {label} is damaged"
        raise ValueError(message) from error
    if PurePosixPath(stored.weights).name != stored.weights:
        message = f"the description of {label} names a file outside its folder"
        raise ValueError(message)
    weights = folder / stored.weights
    if not weights.is_file():
        message = f"this computer holds no weights file of {label}"
        raise FileNotFoundError(message)
    return RunnableModel(
        weights=(weights,),
        settings=RunSettings(input_size=stored.input_size),
        categories=stored.categories,
    )
