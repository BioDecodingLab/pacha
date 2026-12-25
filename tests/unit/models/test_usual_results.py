"""Tests of the usual result of a model, read from the rows of one run with fixed identifiers.

The query credits the detector that the worker runs: the current or named detector with the lowest
identifier, and each classifier that the worker ran on its boxes (UR4 of
docs/design/models-and-datasets.md, D-835). A model that must hold no result
only proves its clause when its identifier sorts first, and the models that a test imports get
random identifiers, so each test here writes the rows of a run itself and names both identifiers.
"""

import dataclasses
import json
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Final

import pytest

from pacha.models.line_runs import line_classifiers
from pacha.models.store import ModelStore
from pacha.shared_kernel.enumerations import ModelUseRole
from pacha.shared_kernel.identifiers import ModelId, SequenceId
from tests.support.inference import current_detector
from tests.support.models import OBSERVATION_TYPE, ModelsWorld

_RUN: Final = "run-1"
_COVERED: Final = SequenceId(uuid.UUID(int=900))
_LOWEST: Final = ModelId(uuid.UUID(int=1))
_HIGHEST: Final = ModelId(uuid.UUID(int=2))
_OTHER: Final = ModelId(uuid.UUID(int=3))
_UNREAD: Final = SequenceId(uuid.UUID(int=901))


def _write_run(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test sets any part.
    world: ModelsWorld,
    uses: Iterable[tuple[ModelId, ModelUseRole]],
    detectors: Iterable[ModelId],
    *,
    state: str = "Finished",
    usual_settings: bool = True,
    ran: tuple[ModelId, ...] = (),
) -> None:
    """Write one run that covered one of its two sequences, its models and the detectors."""
    for model in detectors:
        world.write("detector", id=str(model))
    world.write(
        "inference_run",
        id=_RUN,
        state=state,
        uses_usual_settings=int(usual_settings),
        covered_sequences=json.dumps([str(_COVERED)]),
    )
    for sequence in (_COVERED, _UNREAD):
        world.write("run_sequence", inference_run=_RUN, sequence=str(sequence))
    for number, (model, role) in enumerate(uses):
        world.write(
            "model_use",
            id=f"use-{number}",
            role=role.value,
            inference_run=_RUN,
            model=str(model),
            names_boxes=int(model in ran),
        )


def _usual(store: ModelStore, model: ModelId, detector: ModelId | None) -> frozenset[SequenceId]:
    """Give a model's usual results, which the query over some sequences has to match."""
    every = store.usual_results(model, detector)
    assert store.usual_results_among(model, detector, [_COVERED, _UNREAD]) == every
    return every


@pytest.mark.parametrize("species", [_LOWEST, _HIGHEST], ids=["lowest", "highest"])
def test_a_species_model_that_the_worker_did_not_run_holds_no_usual_result(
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

        assert _usual(store, detector, detector) == frozenset({_COVERED})
        assert _usual(store, species, detector) == frozenset()


def test_a_species_model_that_the_worker_ran_holds_the_usual_result_of_the_run(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        uses = [(_HIGHEST, ModelUseRole.CURRENT), (_LOWEST, ModelUseRole.CURRENT)]
        _write_run(world, uses, detectors=[_HIGHEST], ran=(_LOWEST,))

        store = ModelStore(world.own)

        assert _usual(store, _LOWEST, _HIGHEST) == frozenset({_COVERED})
        # Its guesses name the boxes of that detector, so under another one it holds nothing.
        assert _usual(store, _LOWEST, _OTHER) == frozenset()
        assert _usual(store, _LOWEST, None) == frozenset()


@pytest.mark.parametrize("comparison", [_LOWEST, _HIGHEST], ids=["lowest", "highest"])
def test_a_comparison_detector_of_the_run_holds_no_usual_result_whatever_its_identifier(
    tmp_path: Path, comparison: ModelId
) -> None:
    detector = _HIGHEST if comparison == _LOWEST else _LOWEST
    with ModelsWorld.open(tmp_path) as world:
        _write_run(
            world,
            [
                (detector, ModelUseRole.CURRENT),
                (comparison, ModelUseRole.COMPARISON),
                (_OTHER, ModelUseRole.CURRENT),
            ],
            detectors=[detector, comparison],
            ran=(_OTHER,),
        )

        store = ModelStore(world.own)

        assert _usual(store, detector, detector) == frozenset({_COVERED})
        assert _usual(store, comparison, detector) == frozenset()
        # The classifier named the boxes of the detector that ran, never of the comparison one.
        assert _usual(store, _OTHER, detector) == frozenset({_COVERED})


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
            [(_LOWEST, roles[0]), (_HIGHEST, roles[1]), (_OTHER, ModelUseRole.CURRENT)],
            detectors=[_LOWEST, _HIGHEST],
            ran=(_OTHER,),
        )

        store = ModelStore(world.own)

        assert _usual(store, _LOWEST, _LOWEST) == frozenset({_COVERED})
        assert _usual(store, _HIGHEST, _LOWEST) == frozenset()
        assert _usual(store, _OTHER, _LOWEST) == frozenset({_COVERED})
        assert _usual(store, _OTHER, _HIGHEST) == frozenset()


def test_a_sequence_that_a_run_was_sent_and_did_not_cover_is_not_among_the_held_ones(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _write_run(world, [(_LOWEST, ModelUseRole.CURRENT)], detectors=[_LOWEST])

        store = ModelStore(world.own)

        assert store.usual_results_among(_LOWEST, _LOWEST, [_UNREAD]) == frozenset()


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

        assert _usual(ModelStore(world.own), _LOWEST, _LOWEST) == frozenset()


def test_a_classifier_of_two_fields_stops_the_run_that_would_rank_them_together(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        species = world.classifier(current_detector(world), "PACHA-Andes")
        facts = ModelStore(world.own).facts(species)
        several = dataclasses.replace(facts, jobs=facts.jobs | {OBSERVATION_TYPE})

        with pytest.raises(ValueError, match="serves 2 fields"):
            line_classifiers([several])
