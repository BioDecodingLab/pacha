"""Tests of the usual result of a model, read from the rows of one run with fixed identifiers.

The query credits the detector that the worker runs: the current or named detector with the lowest
identifier (UR4 of docs/design/models-and-datasets.md, D-835). A model that must hold no result
only proves its clause when its identifier sorts first, and the models that a test imports get
random identifiers, so each test here writes the rows of a run itself and names both identifiers.
"""

import json
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Final

import pytest

from pacha.models.store import ModelStore
from pacha.shared_kernel.enumerations import ModelUseRole
from pacha.shared_kernel.identifiers import ModelId, SequenceId
from tests.support.models import ModelsWorld

_RUN: Final = "run-1"
_COVERED: Final = SequenceId(uuid.UUID(int=900))
_LOWEST: Final = ModelId(uuid.UUID(int=1))
_HIGHEST: Final = ModelId(uuid.UUID(int=2))


def _write_run(
    world: ModelsWorld,
    uses: Iterable[tuple[ModelId, ModelUseRole]],
    detectors: Iterable[ModelId],
    *,
    state: str = "Finished",
    usual_settings: bool = True,
) -> None:
    """Write one run that covered a sequence, the models it used and the detectors among them."""
    for model in detectors:
        world.write("detector", id=str(model))
    world.write(
        "inference_run",
        id=_RUN,
        state=state,
        uses_usual_settings=int(usual_settings),
        covered_sequences=json.dumps([str(_COVERED)]),
    )
    for number, (model, role) in enumerate(uses):
        world.write(
            "model_use", id=f"use-{number}", role=role.value, inference_run=_RUN, model=str(model)
        )


@pytest.mark.parametrize("species", [_LOWEST, _HIGHEST], ids=["lowest", "highest"])
def test_a_species_model_of_the_run_holds_no_usual_result_whatever_its_identifier(
    tmp_path: Path, species: ModelId
) -> None:
    detector = _HIGHEST if species == _LOWEST else _LOWEST
    with ModelsWorld.open(tmp_path) as world:
        _write_run(
            world,
            [(detector, ModelUseRole.CURRENT), (species, ModelUseRole.CURRENT)],
            detectors=[detector],
        )

        store = ModelStore(world.own)

        assert store.usual_results(detector) == frozenset({_COVERED})
        assert store.usual_results(species) == frozenset()


@pytest.mark.parametrize("comparison", [_LOWEST, _HIGHEST], ids=["lowest", "highest"])
def test_a_comparison_detector_of_the_run_holds_no_usual_result_whatever_its_identifier(
    tmp_path: Path, comparison: ModelId
) -> None:
    detector = _HIGHEST if comparison == _LOWEST else _LOWEST
    with ModelsWorld.open(tmp_path) as world:
        _write_run(
            world,
            [(detector, ModelUseRole.CURRENT), (comparison, ModelUseRole.COMPARISON)],
            detectors=[detector, comparison],
        )

        store = ModelStore(world.own)

        assert store.usual_results(detector) == frozenset({_COVERED})
        assert store.usual_results(comparison) == frozenset()


@pytest.mark.parametrize(
    "roles",
    [
        (ModelUseRole.CURRENT, ModelUseRole.CURRENT),
        (ModelUseRole.CURRENT, ModelUseRole.NAMED),
        (ModelUseRole.NAMED, ModelUseRole.CURRENT),
    ],
    ids=["both-current", "current-below-named", "named-below-current"],
)
def test_of_two_detectors_that_could_run_only_the_lowest_identifier_holds_the_usual_result(
    tmp_path: Path, roles: tuple[ModelUseRole, ModelUseRole]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _write_run(
            world,
            [(_LOWEST, roles[0]), (_HIGHEST, roles[1])],
            detectors=[_LOWEST, _HIGHEST],
        )

        store = ModelStore(world.own)

        assert store.usual_results(_LOWEST) == frozenset({_COVERED})
        assert store.usual_results(_HIGHEST) == frozenset()


@pytest.mark.parametrize(
    ("state", "settings"),
    [("Failed", 1), ("Queued", 1), ("Running", 1), ("Finished", 0)],
    ids=["failed", "queued", "running", "recompute"],
)
def test_a_run_that_did_not_finish_with_the_usual_settings_gives_no_usual_result(
    tmp_path: Path, state: str, settings: int
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _write_run(
            world,
            [(_LOWEST, ModelUseRole.CURRENT)],
            detectors=[_LOWEST],
            state=state,
            usual_settings=bool(settings),
        )

        assert ModelStore(world.own).usual_results(_LOWEST) == frozenset()
