"""Integration tests of the model source: a public model's download and a file's copy (UC-28).

The source reads an invented public source over HTTP, opens the tiny detector with the real ONNX
Runtime, and stores each model's weights in a folder named by the model's identifier (S6 of
D-1061). Each refusal has its boundary values: a download cut short or one byte over, bytes with
another SHA-256, and a file that is no model.
"""

import dataclasses
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.downloads import Download, RequestsTransport
from pacha.models.errors import ModelNotRunnable
from pacha.models.local_models import DESCRIPTION_FILE, INCOMING_FOLDER, LocalModelFiles
from pacha.models.model_source import ModelSource
from pacha.models.ports import ModelSourceError
from pacha.shared_kernel.dtos import ModelToImport
from pacha.shared_kernel.enumerations import DownloadFault
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import ModelId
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

# The tiny detector, padded to span several reads of the download, so that a cut leaves some bytes
# in the part file. The source opens the bytes that arrive, so they must form a model.
CONTENT: Final = detector_bytes(307_200)
NAME: Final = "tiny-detector.onnx"
# Bytes of a PyTorch checkpoint, which ONNX Runtime does not open.
CHECKPOINT: Final = b"PK\x03\x04 the weights of a checkpoint"


def _model() -> ModelId:
    return ModelId(uuid.uuid4())


def _no_wait(seconds: float) -> None:
    del seconds  # A retry in a test costs no time.


class Arranged:
    """A source over a table of one invented line and an invented public source."""

    def __init__(self, root: Path, server: ModelServer, pauses: tuple[float, ...] = (0.0,)) -> None:
        """Serve the invented file and make a source over a table that holds its line."""
        server.files[NAME] = CONTENT
        self.server = server
        self.root = root / "models"
        self.line = public_line(CONTENT, server.address(NAME))
        self.choice = public_choice(self.line)
        download = Download(RequestsTransport(), pauses, _no_wait)
        self.source = ModelSource(self.root, table=(self.line,), download=download)

    def folder_of(self, model: ModelId) -> Path:
        """Give the folder that the source would fill for the model."""
        return self.root / str(model)


@pytest.fixture
def arranged(tmp_path: Path) -> Iterator[Arranged]:
    with model_server() as server:
        yield Arranged(tmp_path, server)


# A public model: the table decides what is runnable, how large it is and what it names.


def test_a_public_model_of_the_table_is_runnable_and_names_its_categories_before_any_download(
    arranged: Arranged,
) -> None:
    assert arranged.source.check_runnable(arranged.choice)
    assert arranged.source.categories_of(arranged.choice) == list(CATEGORIES)
    assert arranged.server.ranges == []


@pytest.mark.parametrize(
    ("size", "megabytes"),
    [(999_999, 0.999999), (1_000_000, 1.0), (224_000_001, 224.000001)],
    ids=["a byte under a megabyte", "a megabyte", "a byte over 224 megabytes"],
)
def test_a_public_model_weighs_what_the_table_says_in_megabytes_of_a_million_bytes(
    arranged: Arranged, size: int, megabytes: float
) -> None:
    line = dataclasses.replace(arranged.line, weights_bytes=size)
    source = ModelSource(arranged.root, table=(line,))

    assert source.weights_size(public_choice(line)) == megabytes


@pytest.mark.parametrize(
    "change",
    [
        {"public_source": "Another Lab"},
        {"model_name": "Another Detector"},
        {"model_version": "v9"},
        {"model_size": "large"},
    ],
    ids=["source", "name", "version", "size"],
)
def test_a_public_model_that_is_not_in_the_table_is_no_model_to_download(
    arranged: Arranged, change: dict[str, str]
) -> None:
    unknown = arranged.choice.model_copy(update=change)

    assert not arranged.source.check_runnable(unknown)
    assert arranged.source.categories_of(unknown) == []
    with pytest.raises(InvalidInputError):
        arranged.source.weights_size(unknown)
    with pytest.raises(InvalidInputError):
        arranged.source.store_weights(unknown, _model())


# A public model's download: the weights land in the model's folder or nowhere.


def test_a_download_stores_the_weights_and_the_description_in_the_model_s_folder(
    arranged: Arranged,
) -> None:
    model = _model()

    arranged.source.store_weights(arranged.choice, model)

    folder = arranged.folder_of(model)
    assert sorted(path.name for path in folder.iterdir()) == [DESCRIPTION_FILE, NAME]
    assert (folder / NAME).read_bytes() == CONTENT
    runnable = LocalModelFiles(arranged.root).runnable(model)
    assert runnable.weights == (folder / NAME,)
    assert runnable.settings.input_size == TINY_INPUT
    assert runnable.categories == CATEGORIES


def test_a_finished_download_leaves_no_part_file_and_no_half_folder_behind(
    arranged: Arranged,
) -> None:
    arranged.source.store_weights(arranged.choice, _model())

    assert not list((arranged.root / INCOMING_FOLDER).iterdir())


def test_two_downloads_of_one_model_fill_two_folders_of_their_own(arranged: Arranged) -> None:
    first, second = _model(), _model()

    arranged.source.store_weights(arranged.choice, first)
    arranged.source.store_weights(arranged.choice, second)

    assert (arranged.folder_of(first) / NAME).read_bytes() == CONTENT
    assert (arranged.folder_of(second) / NAME).read_bytes() == CONTENT


def test_a_download_cut_short_at_every_try_fails_and_reports_what_arrived(
    arranged: Arranged,
) -> None:
    model = _model()
    arranged.server.cuts, arranged.server.cut_after = 10, 100_000

    with pytest.raises(ModelSourceError, match="failed"):
        arranged.source.store_weights(arranged.choice, model)

    outcome = arranged.source.last_download(arranged.choice)
    assert outcome.download_fault is DownloadFault.DOWNLOAD_FAILED
    # Two tries ran, and each kept the one whole read of 65,536 bytes before its cut.
    assert (outcome.received, outcome.expected) == (131_072.0, float(len(CONTENT)))
    assert not arranged.folder_of(model).exists()


def test_a_new_import_after_a_failure_continues_from_the_part_file(arranged: Arranged) -> None:
    model = _model()
    arranged.server.cuts, arranged.server.cut_after = 10, 100_000
    with pytest.raises(ModelSourceError):
        arranged.source.store_weights(arranged.choice, model)
    arranged.server.cuts = 0
    arranged.server.ranges.clear()

    arranged.source.store_weights(arranged.choice, model)

    assert arranged.server.ranges == ["bytes=131072-"]
    assert (arranged.folder_of(model) / NAME).read_bytes() == CONTENT


def test_a_download_that_ends_well_clears_the_report_of_the_failure_before_it(
    arranged: Arranged,
) -> None:
    arranged.server.statuses = [503, 503]
    with pytest.raises(ModelSourceError):
        arranged.source.store_weights(arranged.choice, _model())
    assert arranged.source.last_download(arranged.choice).received == 0.0

    arranged.source.store_weights(arranged.choice, _model())

    with pytest.raises(UnknownIdentifierError):
        arranged.source.last_download(arranged.choice)


def test_a_refused_address_fails_the_download_with_nothing_received(arranged: Arranged) -> None:
    del arranged.server.files[NAME]

    with pytest.raises(ModelSourceError):
        arranged.source.store_weights(arranged.choice, _model())

    outcome = arranged.source.last_download(arranged.choice)
    assert (outcome.download_fault, outcome.received) == (DownloadFault.DOWNLOAD_FAILED, 0.0)


@pytest.mark.parametrize(
    ("served", "label"),
    [
        (CONTENT[:-1] + b"\x00", "one byte of another value"),
        (CONTENT + b"\x00", "one byte more"),
        (b"\x01" + CONTENT[1:], "the first byte of another value"),
    ],
    ids=["last byte", "one byte more", "first byte"],
)
def test_bytes_with_another_digest_arrive_damaged_and_are_dropped(
    arranged: Arranged, served: bytes, label: str
) -> None:
    arranged.server.files[NAME] = served
    model = _model()

    with pytest.raises(ModelSourceError, match="damaged"):
        arranged.source.store_weights(arranged.choice, model)

    outcome = arranged.source.last_download(arranged.choice)
    assert outcome.download_fault is DownloadFault.FILE_DAMAGED, label
    assert (outcome.received, outcome.expected) == (float(len(served)), float(len(served)))
    assert not arranged.folder_of(model).exists()
    assert not list((arranged.root / INCOMING_FOLDER).iterdir())


def _serving(arranged: Arranged, content: bytes) -> tuple[ModelSource, ModelToImport]:
    """Serve other bytes, and make a source whose line gives their digest and size.

    The line still says what the tiny detector reads: its input and its two categories.
    """
    arranged.server.files[NAME] = content
    line = public_line(content, arranged.server.address(NAME))
    download = Download(RequestsTransport(), (0.0,), _no_wait)
    return ModelSource(arranged.root, table=(line,), download=download), public_choice(line)


@pytest.mark.parametrize(
    "content",
    [b"PK\x03\x04 the weights of a checkpoint", b"not a model", bytes(range(256)) * 1_200],
    ids=["checkpoint", "text", "bytes"],
)
def test_bytes_with_the_digest_of_the_line_that_form_no_model_register_nothing(
    arranged: Arranged, content: bytes
) -> None:
    source, chosen = _serving(arranged, content)
    model = _model()

    with pytest.raises(ModelNotRunnable):
        source.store_weights(chosen, model)

    assert arranged.server.ranges != []
    assert not arranged.folder_of(model).exists()
    assert not list((arranged.root / INCOMING_FOLDER).iterdir())
    with pytest.raises(UnknownIdentifierError):
        source.last_download(chosen)


@pytest.mark.parametrize(
    "content",
    [
        detector_bytes(input_size=64),
        detector_bytes(names=("bird", "person")),
        detector_bytes(names=("person", "animal")),
        detector_bytes(names=None),
    ],
    ids=["another input", "another category", "the categories in another order", "no names"],
)
def test_a_model_that_reads_another_input_or_other_categories_than_its_line_registers_nothing(
    arranged: Arranged, content: bytes
) -> None:
    source, chosen = _serving(arranged, content)
    model = _model()

    with pytest.raises(ModelNotRunnable):
        source.store_weights(chosen, model)

    assert not arranged.folder_of(model).exists()
    assert not list((arranged.root / INCOMING_FOLDER).iterdir())


@pytest.mark.parametrize(
    "content",
    [b"PK\x03\x04 the weights of a checkpoint", detector_bytes(input_size=64)],
    ids=["no model", "another input"],
)
def test_a_line_whose_downloaded_file_does_not_run_is_no_longer_runnable_and_names_no_category(
    arranged: Arranged, content: bytes
) -> None:
    source, chosen = _serving(arranged, content)
    with pytest.raises(ModelNotRunnable):
        source.store_weights(chosen, _model())

    assert not source.check_runnable(chosen)
    assert source.categories_of(chosen) == []


def test_a_line_whose_file_does_not_run_leaves_the_other_lines_of_the_table_runnable(
    arranged: Arranged,
) -> None:
    arranged.server.files["checkpoint.onnx"] = CHECKPOINT
    checkpoint = public_line(
        CHECKPOINT, arranged.server.address("checkpoint.onnx"), name="Checkpoint Detector"
    )
    download = Download(RequestsTransport(), (0.0,), _no_wait)
    source = ModelSource(arranged.root, table=(arranged.line, checkpoint), download=download)
    with pytest.raises(ModelNotRunnable):
        source.store_weights(public_choice(checkpoint), _model())

    assert source.check_runnable(arranged.choice)
    assert source.categories_of(arranged.choice) == list(CATEGORIES)


def test_a_download_that_fails_or_arrives_damaged_leaves_its_line_runnable(
    arranged: Arranged,
) -> None:
    arranged.server.files[NAME] = CONTENT[:-1] + b"\x00"
    with pytest.raises(ModelSourceError):
        arranged.source.store_weights(arranged.choice, _model())

    assert arranged.source.check_runnable(arranged.choice)
    assert arranged.source.categories_of(arranged.choice) == list(CATEGORIES)


def test_a_file_one_byte_shorter_than_the_table_says_never_fills_a_folder(
    arranged: Arranged,
) -> None:
    arranged.server.files[NAME] = CONTENT[:-1]
    model = _model()

    with pytest.raises(ModelSourceError):
        arranged.source.store_weights(arranged.choice, model)

    assert not arranged.folder_of(model).exists()


def test_a_download_that_nothing_failed_has_no_outcome_to_report(arranged: Arranged) -> None:
    with pytest.raises(UnknownIdentifierError, match="no failed download"):
        arranged.source.last_download(arranged.choice)


# A file that a person gives: never a public model (UC-28 main.1, D-920).


def test_a_file_that_opens_as_a_model_is_runnable_and_names_its_own_categories(
    tmp_path: Path,
) -> None:
    file = detector_file(tmp_path / "given.onnx", names=("animal", "person"))
    source = ModelSource(tmp_path / "models", table=())

    assert source.check_runnable(file_choice(file))
    assert source.categories_of(file_choice(file)) == ["animal", "person"]


def test_a_file_weighs_its_bytes_in_megabytes_of_a_million_bytes(tmp_path: Path) -> None:
    file = tmp_path / "given.onnx"
    source = ModelSource(tmp_path / "models", table=())

    sizes = {}
    for size in (999_999, 1_000_000, 1_000_001):
        file.write_bytes(bytes(size))
        sizes[size] = source.weights_size(file_choice(file))

    assert sizes == {999_999: 0.999999, 1_000_000: 1.0, 1_000_001: 1.000001}


def test_a_file_is_copied_into_the_model_s_folder_and_stays_where_it_was(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "given.onnx")
    source = ModelSource(tmp_path / "models", table=())
    model = _model()

    source.store_weights(file_choice(file), model)

    runnable = LocalModelFiles(tmp_path / "models").runnable(model)
    assert file.is_file()
    assert runnable.weights[0].read_bytes() == file.read_bytes()
    assert (runnable.settings.input_size, runnable.categories) == (TINY_INPUT, CATEGORIES)


def test_a_file_whose_name_does_not_end_in_onnx_takes_that_ending_in_the_folder(
    tmp_path: Path,
) -> None:
    file = detector_file(tmp_path / "given.bin")
    source = ModelSource(tmp_path / "models", table=())
    model = _model()

    source.store_weights(file_choice(file), model)

    assert LocalModelFiles(tmp_path / "models").runnable(model).weights[0].name == "given.bin.onnx"


@pytest.mark.parametrize(
    "content",
    [b"", b"PK\x03\x04 photos of a season", b"not a model"],
    ids=["empty", "compressed folder", "text"],
)
def test_a_file_that_is_no_model_is_not_runnable_and_is_not_stored(
    tmp_path: Path, content: bytes
) -> None:
    file = tmp_path / "fotos_de_una_temporada.zip"
    file.write_bytes(content)
    source = ModelSource(tmp_path / "models", table=())
    model = _model()

    assert not source.check_runnable(file_choice(file))
    assert source.categories_of(file_choice(file)) == []
    with pytest.raises(ModelNotRunnable):
        source.store_weights(file_choice(file), model)
    assert not (tmp_path / "models" / str(model)).exists()


def test_a_file_that_does_not_exist_is_not_runnable(tmp_path: Path) -> None:
    source = ModelSource(tmp_path / "models", table=())

    assert not source.check_runnable(file_choice(tmp_path / "absent.onnx"))


def test_a_file_has_no_download_to_report(tmp_path: Path) -> None:
    file = detector_file(tmp_path / "given.onnx")
    source = ModelSource(tmp_path / "models", table=())

    with pytest.raises(UnknownIdentifierError):
        source.last_download(file_choice(file))


# The choice names one public source or one file, never both and never neither.


@pytest.mark.parametrize(
    "change",
    [
        {"weights_file": "/somewhere/given.onnx"},
        {"public_source": None, "weights_file": None},
        {"public_source": " ", "weights_file": " "},
    ],
    ids=["both", "neither", "blanks"],
)
def test_a_choice_that_names_both_a_source_and_a_file_or_neither_is_no_choice(
    arranged: Arranged, change: dict[str, str | None]
) -> None:
    chosen = arranged.choice.model_copy(update=change)

    assert not arranged.source.check_runnable(chosen)
    assert arranged.source.categories_of(chosen) == []
    with pytest.raises(InvalidInputError):
        arranged.source.weights_size(chosen)
    with pytest.raises(InvalidInputError):
        arranged.source.store_weights(chosen, _model())
