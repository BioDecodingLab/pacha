"""Integration tests of the five operations that the real model source completes (UC-28).

Each test gives the service of Models and datasets the real adapter, an invented public source
and a file that a person gives, in place of the fake. The service reads the categories without a
download, lists what fails the validation, reports how a download ended, and stops a failed
import before it registers anything (UC-28 main.1, E1.1, E5.1, E7.1).
"""

import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.downloads import Download, RequestsTransport
from pacha.models.errors import ModelNotRunnable
from pacha.models.model_source import ModelSource
from pacha.models.ports import ModelSourceError
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DownloadOutcome,
    ModelImportDeclaration,
    ModelToImport,
    ValidationFailure,
)
from pacha.shared_kernel.enumerations import DownloadFault, ValidationFailureReason
from tests.support.model_files import (
    ModelServer,
    detector_bytes,
    detector_file,
    file_choice,
    model_server,
    public_choice,
    public_line,
)
from tests.support.models import (
    ANIMAL,
    OBSERVATION_TYPE,
    PERSON,
    PRACTITIONER,
    ModelsWorld,
    declaration,
)

CONTENT: Final = detector_bytes(153_600)
PATH: Final = "tiny.onnx"
ANIMAL_LINE: Final = CategoryMapping(model_category="animal", mapped_value=ANIMAL)
PERSON_LINE: Final = CategoryMapping(model_category="person", mapped_value=PERSON)


@dataclasses.dataclass
class Scene:
    """A service over the real source, an invented public source and a model of its table."""

    world: ModelsWorld
    server: ModelServer
    public: ModelToImport


def _no_wait(seconds: float) -> None:
    del seconds  # A retry in a test costs no time.


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[Scene]:
    with model_server() as server:
        server.files[PATH] = CONTENT
        line = public_line(CONTENT, server.address(PATH))
        download = Download(RequestsTransport(), (), _no_wait)
        source = ModelSource(tmp_path / "models", table=(line,), download=download)
        with ModelsWorld.open(tmp_path / "world", source=source) as world:
            yield Scene(world, server, public_choice(line))


def _declared(chosen: ModelToImport, *lines: CategoryMapping) -> ModelImportDeclaration:
    return declaration(
        chosen.model_name,
        version=chosen.model_version,
        size=chosen.model_size,
        mapping=frozenset(lines),
        public_source=chosen.public_source,
        weights_file=chosen.weights_file,
    )


def test_the_proposed_mapping_pairs_each_category_of_a_public_model_with_the_value_of_its_name(
    scene: Scene,
) -> None:
    proposed = scene.world.service.list_proposed_category_mappings(
        PRACTITIONER, scene.public, OBSERVATION_TYPE
    )

    assert proposed == [ANIMAL_LINE, PERSON_LINE]
    assert scene.server.ranges == []


def test_the_unmatched_categories_of_a_file_are_those_whose_name_no_value_has(
    scene: Scene, tmp_path: Path
) -> None:
    file = detector_file(tmp_path / "andes.onnx", names=("animal", "pudu"))

    unmatched = scene.world.service.list_unmatched_categories(
        PRACTITIONER, file_choice(file), OBSERVATION_TYPE
    )

    assert unmatched == ["pudu"]


def test_a_file_that_is_no_model_fails_the_validation_with_that_one_failure(
    scene: Scene, tmp_path: Path
) -> None:
    file = tmp_path / "fotos_de_una_temporada.zip"
    file.write_bytes(b"PK\x03\x04 photos of a season")

    failures = scene.world.service.list_validation_failures(
        PRACTITIONER, _declared(file_choice(file), ANIMAL_LINE, PERSON_LINE)
    )

    assert failures == [
        ValidationFailure(reason=ValidationFailureReason.NOT_RUNNABLE_MODEL, model_category=None)
    ]


def test_a_public_model_whose_bytes_formed_no_model_fails_the_validation_and_downloads_no_more(
    tmp_path: Path,
) -> None:
    checkpoint = b"PK\x03\x04 the weights of a checkpoint"
    with model_server() as server:
        server.files[PATH] = checkpoint
        line = public_line(checkpoint, server.address(PATH))
        download = Download(RequestsTransport(), (), _no_wait)
        source = ModelSource(tmp_path / "models", table=(line,), download=download)
        with ModelsWorld.open(tmp_path / "world", source=source) as world:
            declared = _declared(public_choice(line), ANIMAL_LINE, PERSON_LINE)
            before = world.service.list_validation_failures(PRACTITIONER, declared)
            with pytest.raises(ModelNotRunnable):
                world.service.import_external_model(PRACTITIONER, declared, warning_confirmed=False)
            server.ranges.clear()

            after = world.service.list_validation_failures(PRACTITIONER, declared)
            with pytest.raises(ModelNotRunnable):
                world.service.import_external_model(PRACTITIONER, declared, warning_confirmed=False)

            assert before == []
            assert after == [
                ValidationFailure(
                    reason=ValidationFailureReason.NOT_RUNNABLE_MODEL, model_category=None
                )
            ]
            assert not server.ranges


def test_a_model_with_a_category_no_line_maps_fails_the_validation_for_that_category(
    scene: Scene,
) -> None:
    failures = scene.world.service.list_validation_failures(
        PRACTITIONER, _declared(scene.public, ANIMAL_LINE)
    )

    assert failures == [
        ValidationFailure(reason=ValidationFailureReason.CATEGORY_UNMAPPED, model_category="person")
    ]


def test_a_model_that_runs_and_maps_every_category_passes_the_validation(scene: Scene) -> None:
    failures = scene.world.service.list_validation_failures(
        PRACTITIONER, _declared(scene.public, ANIMAL_LINE, PERSON_LINE)
    )

    assert failures == []


def test_an_import_whose_download_fails_registers_no_model_and_the_outcome_says_how_it_ended(
    scene: Scene,
) -> None:
    scene.server.cuts, scene.server.cut_after = 10, 100_000
    declared = _declared(scene.public, ANIMAL_LINE, PERSON_LINE)

    with pytest.raises(ModelSourceError):
        scene.world.service.import_external_model(PRACTITIONER, declared, warning_confirmed=False)
    outcome = scene.world.service.get_download_outcome(PRACTITIONER, scene.public)

    assert outcome == DownloadOutcome(
        download_fault=DownloadFault.DOWNLOAD_FAILED,
        received=65_536.0,
        expected=float(len(CONTENT)),
    )
    assert scene.world.rows("SELECT model FROM model_record") == []


def test_an_import_that_registers_stores_the_weights_under_the_identifier_of_its_record(
    scene: Scene, tmp_path: Path
) -> None:
    declared = _declared(scene.public, ANIMAL_LINE, PERSON_LINE)

    scene.world.service.import_external_model(PRACTITIONER, declared, warning_confirmed=False)
    scene.world.arrive()

    (model,) = (row[0] for row in scene.world.rows("SELECT model FROM model_record"))
    weights = tmp_path / "models" / str(model) / "tiny-detector.onnx"
    assert weights.read_bytes() == CONTENT
