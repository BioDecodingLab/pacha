"""Contract tests of the three ports that task MD-SOURCE serves, each on its fake and its adapter.

A fake serves a port in the tests of the other modules, and an adapter serves it in PACHA, so both
must keep the same promises (C12 of D-1066). Each test states one promise of a port and runs on
both servers through a harness that arranges the same scene for each: a model that runs, one that
does not, a download that fails, and a disk with a set room. The promises come from the ports'
docstrings in ``pacha.models.ports``.
"""

import shutil
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Final, NamedTuple

import pytest

from pacha.models.downloads import Download, RequestsTransport
from pacha.models.local_models import LocalModelFiles
from pacha.models.model_source import ModelSource
from pacha.models.ports import ModelFilesPort, ModelSourceError, ModelSourcePort, StoreRoom
from pacha.shared_kernel.dtos import DownloadOutcome, ModelToImport
from pacha.shared_kernel.enumerations import DownloadFault
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView
from tests.support.classification import FakeModelFiles
from tests.support.detectors import TINY_INPUT
from tests.support.model_files import (
    CATEGORIES,
    ModelServer,
    detector_bytes,
    detector_file,
    file_choice,
    model_server,
    public_choice,
    public_line,
)
from tests.support.models import FakeRoom, FakeSource
from tests.support.module_files import ModuleFiles

CONTENT: Final = detector_bytes(153_600)
MEGABYTE: Final = 1_000_000


# The model source


class SourceScene(ABC):
    """One server of ModelSourcePort, with the scenes that every server must play."""

    port: ModelSourcePort

    @abstractmethod
    def runs(self) -> ModelToImport:
        """Give a model that PACHA can run, which the source stores without a fault."""

    @abstractmethod
    def does_not_run(self) -> ModelToImport:
        """Give a model that PACHA cannot run."""

    @abstractmethod
    def fails_to_download(self) -> ModelToImport:
        """Give a public model whose download fails, and say so to the source."""

    @abstractmethod
    def holds(self, model: ModelId) -> bool:
        """Tell whether the source holds the weights stored for the identifier."""

    @abstractmethod
    def lists(self) -> list[ModelToImport]:
        """Give the rows that the source's table of public models holds, in any order."""

    @abstractmethod
    def requests(self) -> int:
        """Count the requests that the source made to its public sources so far."""


class FakeSourceScene(SourceScene):
    """The fake, which a test arranges by hand."""

    def __init__(self) -> None:
        """Make a fake that knows three invented models."""
        self.fake = FakeSource(
            categories={"Runs": CATEGORIES},
            sizes={"Runs": 12.5},
            broken={"Broken"},
            failing={"Fails"},
            downloads={
                "Fails": DownloadOutcome(
                    download_fault=DownloadFault.DOWNLOAD_FAILED, received=140.0, expected=224.0
                )
            },
        )
        self.port = self.fake

    def runs(self) -> ModelToImport:
        """Give the model that the fake knows to run."""
        return _named("Runs")

    def does_not_run(self) -> ModelToImport:
        """Give the model that the fake marks broken."""
        return _named("Broken")

    def fails_to_download(self) -> ModelToImport:
        """Give the model whose download the fake stops."""
        return _named("Fails")

    def holds(self, model: ModelId) -> bool:
        """Tell whether the fake noted the weights."""
        return model in self.fake.folders

    def lists(self) -> list[ModelToImport]:
        """Give the two rows that the fake holds."""
        self.fake.public = [_named("Runs"), _named("Fails")]
        return list(self.fake.public)

    def requests(self) -> int:
        """Give zero, since a fake reaches no public source."""
        return 0


class AdapterSourceScene(SourceScene):
    """The adapter, over an invented public source and the tiny detector."""

    def __init__(self, root: Path, server: ModelServer) -> None:
        """Make an adapter over a table of one invented line and a file that opens."""
        self.root = root / "models"
        self.server = server
        server.files["runs.onnx"] = CONTENT
        server.files["fails.onnx"] = CONTENT
        self.runs_line = public_line(CONTENT, server.address("runs.onnx"), name="Runs")
        self.fails_line = public_line(CONTENT, server.address("fails.onnx"), name="Fails")
        download = Download(RequestsTransport(), (), _no_wait)
        table = (self.runs_line, self.fails_line)
        self.port = ModelSource(self.root, table=table, download=download)
        self.file = detector_file(root / "given.onnx")

    def runs(self) -> ModelToImport:
        """Give the public model of the table that downloads well."""
        return public_choice(self.runs_line)

    def does_not_run(self) -> ModelToImport:
        """Give a file that is no model."""
        broken = self.file.with_name("photos.zip")
        broken.write_bytes(b"PK\x03\x04")
        return file_choice(broken, name="Broken")

    def fails_to_download(self) -> ModelToImport:
        """Give the public model whose file the server stops answering."""
        self.server.statuses = [503]
        return public_choice(self.fails_line)

    def holds(self, model: ModelId) -> bool:
        """Tell whether the folder of the model holds a weights file."""
        return any((self.root / str(model)).glob("*.onnx"))

    def lists(self) -> list[ModelToImport]:
        """Give the rows of the two lines of the table."""
        return [public_choice(self.runs_line), public_choice(self.fails_line)]

    def requests(self) -> int:
        """Count the requests that the invented public source answered."""
        return len(self.server.ranges)


def _named(name: str) -> ModelToImport:
    return ModelToImport(
        public_source="Invented Wildlife Lab",
        weights_file=None,
        model_name=name,
        model_version="v1",
        model_size="compact",
    )


def _no_wait(seconds: float) -> None:
    del seconds  # A retry in a test costs no time.


@pytest.fixture(params=["fake", "adapter"])
def scene(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[SourceScene]:
    if request.param == "fake":
        yield FakeSourceScene()
        return
    with model_server() as server:
        yield AdapterSourceScene(tmp_path, server)


def test_a_model_that_runs_is_runnable_has_a_size_and_names_categories(scene: SourceScene) -> None:
    chosen = scene.runs()

    assert scene.port.check_runnable(chosen) is True
    assert scene.port.weights_size(chosen) > 0
    categories = scene.port.categories_of(chosen)
    assert categories
    assert all(name.strip() for name in categories)


def test_a_model_that_does_not_run_is_not_runnable(scene: SourceScene) -> None:
    assert scene.port.check_runnable(scene.does_not_run()) is False


def test_stored_weights_belong_to_the_identifier_that_the_service_gives(scene: SourceScene) -> None:
    model = ModelId(uuid.uuid4())

    scene.port.store_weights(scene.runs(), model)

    assert scene.holds(model)
    assert not scene.holds(ModelId(uuid.uuid4()))


def test_a_download_that_fails_stores_nothing_raises_the_source_s_error_and_is_reported(
    scene: SourceScene,
) -> None:
    chosen = scene.fails_to_download()
    model = ModelId(uuid.uuid4())

    with pytest.raises(ModelSourceError):
        scene.port.store_weights(chosen, model)

    outcome = scene.port.last_download(chosen)
    assert not scene.holds(model)
    assert outcome.download_fault is DownloadFault.DOWNLOAD_FAILED
    assert 0 <= outcome.received <= outcome.expected


def test_the_public_models_are_the_rows_of_the_table_without_a_weights_file_and_cost_no_request(
    scene: SourceScene,
) -> None:
    expected = scene.lists()

    listed = scene.port.public_models()

    assert sorted(listed, key=repr) == sorted(expected, key=repr)
    assert all(row.weights_file is None for row in listed)
    assert scene.requests() == 0


# The free room of the store


class RoomScene(ABC):
    """One server of StoreRoom, whose disk a test sets."""

    port: StoreRoom

    @abstractmethod
    def room_of(self, megabytes: float) -> StoreRoom:
        """Give the port as it reads a disk with this free room."""


class FakeRoomScene(RoomScene):
    """The fake, which keeps the room that a test sets."""

    def room_of(self, megabytes: float) -> StoreRoom:
        """Give a fake with the room."""
        return FakeRoom(free=megabytes)


class _Usage(NamedTuple):
    total: int
    used: int
    free: int


class ViewRoomScene(RoomScene):
    """MediaView, which reads the disk of Media's local store."""

    def __init__(self, files: ModuleFiles, patch: pytest.MonkeyPatch) -> None:
        """Make the view over empty files and a folder of the local store that does not exist."""
        batches = BatchView(files.owner_file(Module.ANNOTATION))
        deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
        store = files.folder / "media"
        self.view = MediaView(
            files.owner_file(Module.MEDIA), batches, deployments, local_store=store
        )
        self.patch = patch

    def room_of(self, megabytes: float) -> StoreRoom:
        """Give the view over a disk that reports the room."""
        usage = _Usage(total=10**12, used=0, free=round(megabytes * MEGABYTE))
        self.patch.setattr(shutil, "disk_usage", lambda _folder: usage)
        return self.view


@pytest.fixture(params=["fake", "view"])
def room_scene(
    request: pytest.FixtureRequest, module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> RoomScene:
    if request.param == "fake":
        return FakeRoomScene()
    return ViewRoomScene(module_files, monkeypatch)


@pytest.mark.parametrize("megabytes", [0.0, 0.5, 150.0, 4_000.25])
def test_the_free_room_is_the_room_of_the_disk_in_megabytes(
    room_scene: RoomScene, megabytes: float
) -> None:
    assert room_scene.room_of(megabytes).free_room() == pytest.approx(megabytes)


def test_the_free_room_changes_with_the_disk(room_scene: RoomScene) -> None:
    before = room_scene.room_of(300.0).free_room()
    after = room_scene.room_of(100.0).free_room()

    assert before - after == pytest.approx(200.0)


# The files of a stored model


class FilesScene(ABC):
    """One server of ModelFilesPort, with a model whose weights it holds."""

    port: ModelFilesPort

    @abstractmethod
    def holds(self, model: ModelId) -> None:
        """Arrange that the server holds a model's weights."""


class FakeFilesScene(FilesScene):
    """The fake, which keeps one weights file for each model."""

    def __init__(self, folder: Path) -> None:
        """Make a fake over a folder that holds the weights file."""
        self.folder = folder
        self.fake = FakeModelFiles(categories=CATEGORIES, input_size=TINY_INPUT)
        self.port = self.fake

    def holds(self, model: ModelId) -> None:
        """Write a weights file and give it to the fake."""
        self.fake.weights[model] = detector_file(self.folder / f"{model}.onnx")


class AdapterFilesScene(FilesScene):
    """The adapter, over the folders that a source fills."""

    def __init__(self, folder: Path) -> None:
        """Make an adapter and a source that fills its folder of models."""
        self.root = folder / "models"
        self.file = detector_file(folder / "given.onnx")
        self.source = ModelSource(self.root, table=())
        self.port = LocalModelFiles(self.root)

    def holds(self, model: ModelId) -> None:
        """Store the file as the model's weights."""
        self.source.store_weights(file_choice(self.file), model)


@pytest.fixture(params=["fake", "adapter"])
def files_scene(request: pytest.FixtureRequest, tmp_path: Path) -> FilesScene:
    if request.param == "fake":
        return FakeFilesScene(tmp_path)
    return AdapterFilesScene(tmp_path)


def test_a_stored_model_gives_one_onnx_file_a_positive_input_and_its_categories(
    files_scene: FilesScene,
) -> None:
    model = ModelId(uuid.uuid4())
    files_scene.holds(model)

    runnable = files_scene.port.runnable(model)

    assert len(runnable.weights) == 1
    assert runnable.weights[0].is_file()
    assert runnable.weights[0].suffix == ".onnx"
    assert runnable.settings.input_size == TINY_INPUT
    assert runnable.categories == CATEGORIES


def test_two_stored_models_keep_their_own_weights(files_scene: FilesScene) -> None:
    first, second = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
    files_scene.holds(first)
    files_scene.holds(second)

    assert files_scene.port.runnable(first).weights != files_scene.port.runnable(second).weights
