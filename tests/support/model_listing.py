"""The scene that the tests of the list of models share (UC-27 main.1, UC-28 V1.1 and V4.1).

The scene arranges one model in each state through ModelsWorld and gives the rows that the
contract's definition asks for, written out from what the scene holds and never read back
through the code under test.
"""

import dataclasses
import uuid
from typing import Final

from pacha.shared_kernel.dtos import RegisteredModelRow
from pacha.shared_kernel.enumerations import ModelKind, ModelState
from pacha.shared_kernel.identifiers import DatasetVersionId, ModelId, TrainingRunId
from tests.support.models import OBSERVATION_TYPE, SPECIES, ModelsWorld, declaration

PUBLIC_SOURCE: Final = "https://models.example.org"
"""The source that the world's fake public models come from."""
COMPACT: Final = "MDV6-mit-yolov9-c"
LARGE: Final = "MDV6-mit-yolov9-e"
DATASET_NAME: Final = "Season one"
"""The name of the dataset version that trained the scene's own model."""


@dataclasses.dataclass(frozen=True)
class ListingScene:
    """Five models, one in each state, and the rows that their list gives.

    Attributes:
        current: The public detector in use, still marked untested.
        accepted: The public classifier that an expert accepted after its tests.
        trained: The detector that a training run of the organisation made, under a licence that
            keeps it on the organisation's computers.
        superseded: The large size of the public detector, whose weights were retired.
        rejected: The public classifier that an expert rejected.
        expected: The rows in the order of the list: Current, Accepted, Registered, Superseded
            and Rejected.
    """

    current: ModelId
    accepted: ModelId
    trained: ModelId
    superseded: ModelId
    rejected: ModelId
    expected: list[RegisteredModelRow]


def listing_scene(world: ModelsWorld) -> ListingScene:
    """Arrange a model in each state.

    The scene holds two public detectors, two classifiers and a detector trained here.

    Args:
        world: The world whose Models file receives the five models.

    Returns:
        The identifier of each model and the rows that the list must give.
    """
    current = world.detector("MegaDetector", size=COMPACT)
    world.choose_current(current)
    accepted = world.classifier(current, "SpeciesNet")
    world.set_state(accepted, ModelState.ACCEPTED)
    _tested(world, accepted)
    trained = world.import_model(
        declaration(
            "Own detector", public_source=None, weights_file="own.onnx", licence="CC-BY-NC-4.0"
        )
    )
    version = DatasetVersionId(uuid.uuid4())
    world.write("dataset_version", id=str(version), name=DATASET_NAME)
    # The run fine-tunes the current detector (A153) and makes the new one (A20), as UC-29 does.
    # Only the run that made a model makes it «trained here», so the current detector's row keeps
    # trained_here false.
    world.write(
        "training_run",
        id=str(TrainingRunId(uuid.uuid4())),
        model=str(trained),
        base_model=str(current),
        dataset_version=str(version),
        state="Finished",
    )
    superseded = world.detector("MegaDetector", size=LARGE)
    world.set_state(superseded, ModelState.SUPERSEDED)
    world.retire_weights(superseded)
    rejected = world.classifier(current, "Old classifier")
    world.set_state(rejected, ModelState.REJECTED)
    expected = [
        _row(current, "MegaDetector", COMPACT, ModelState.CURRENT),
        _row(
            accepted,
            "SpeciesNet",
            COMPACT,
            ModelState.ACCEPTED,
            kind=ModelKind.CLASSIFIER,
            untested=False,
        ),
        _row(
            trained,
            "Own detector",
            COMPACT,
            ModelState.REGISTERED,
            public_source=None,
            dataset_version_name=DATASET_NAME,
            local_use_only=True,
        ),
        _row(superseded, "MegaDetector", LARGE, ModelState.SUPERSEDED, weights_retired=True),
        _row(rejected, "Old classifier", COMPACT, ModelState.REJECTED, kind=ModelKind.CLASSIFIER),
    ]
    return ListingScene(current, accepted, trained, superseded, rejected, expected)


def _tested(world: ModelsWorld, model: ModelId) -> None:
    """Clear a model's «sin probar» mark, as a finished evaluation does (D-851)."""
    with world.own.transaction() as connection:
        connection.execute("UPDATE model SET untested = 0 WHERE id = ?", (str(model),))


def _row(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A row names each field it changes.
    model: ModelId,
    name: str,
    size: str,
    state: ModelState,
    *,
    kind: ModelKind = ModelKind.DETECTOR,
    public_source: str | None = PUBLIC_SOURCE,
    dataset_version_name: str | None = None,
    weights_retired: bool = False,
    untested: bool = True,
    local_use_only: bool = False,
) -> RegisteredModelRow:
    """Give the row of a model that the scene imported as version v6, a detector by default."""
    return RegisteredModelRow(
        model=model,
        model_name=name,
        model_version="v6",
        model_size=size,
        model_kind=kind,
        jobs=frozenset({OBSERVATION_TYPE if kind is ModelKind.DETECTOR else SPECIES}),
        state=state,
        public_source=public_source,
        trained_here=dataset_version_name is not None,
        dataset_version_name=dataset_version_name,
        weights_retired=weights_retired,
        untested=untested,
        local_use_only=local_use_only,
    )
