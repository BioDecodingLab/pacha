"""The contract binding of import_external_model: MegaDetector v6, a public detector under MIT."""

import json
import uuid
from typing import Final

from pacha.models.rules import licence_restrictions
from pacha.shared_kernel import enumerations
from pacha.shared_kernel.dtos import CategoryMapping, DeclaredTraining, ModelImportDeclaration
from pacha.shared_kernel.enumerations import ModelKind, TrainingAnswer
from pacha.shared_kernel.identifiers import DatasetVersionId, DetectorId, ModelId, StationId
from tests.contract_bindings.models.table import Arguments, Binding, Reading, opener
from tests.support.models import (
    ANIMAL,
    NO_SPECIES,
    OBSERVATION_TYPE,
    ORGANISATION,
    PERSON,
    PRACTITIONER,
    SPECIES,
    VEHICLE,
    ModelsWorld,
    declaration,
)

NAME: Final = "MegaDetector"
VERSION: Final = DatasetVersionId(uuid.UUID(int=61))
STATION: Final = StationId(uuid.UUID(int=71))
LEARNED: Final = DeclaredTraining(
    training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
    dataset_version=VERSION,
    stations=frozenset({STATION}),
)
# The values, jobs, versions and stations that the other modules hold in this world (P2).
VALUES: Final = frozenset({ANIMAL, PERSON, VEHICLE, NO_SPECIES})
JOBS: Final = frozenset({OBSERVATION_TYPE, SPECIES})


def _call(chosen: ModelImportDeclaration, *, confirmed: bool = False) -> Arguments:
    return {"ml_practitioner": PRACTITIONER, "declaration": chosen, "warning_confirmed": confirmed}


def _declared(arguments: Arguments) -> ModelImportDeclaration:
    chosen = arguments["declaration"]
    assert isinstance(chosen, ModelImportDeclaration)  # Every arrangement passes one.
    return chosen


def _new(world: ModelsWorld, arguments: Arguments) -> ModelId:
    name = _declared(arguments).model_to_import.model_name
    (row,) = world.rows("SELECT id FROM model WHERE name = ?", name)
    return ModelId(uuid.UUID(str(row[0])))


def _is(name: str, expected: object) -> Reading:
    return lambda world, args: world.column(_new(world, args), name) == expected


def _broken(world: ModelsWorld) -> Arguments:
    world.source.broken.add(NAME)
    return _call(declaration(NAME))


def _unmapped(world: ModelsWorld) -> Arguments:
    world.source.categories[NAME] = ("animal", "person", "vehicle", "bird")
    return _call(declaration(NAME))


def _twice(world: ModelsWorld) -> Arguments:
    world.detector(NAME)
    return _call(declaration(NAME))


def _no_room(world: ModelsWorld) -> Arguments:
    world.room.free = 100.0
    return _call(declaration(NAME))


def _classifier(world: ModelsWorld) -> Arguments:
    detector = world.detector("MegaDetector large", size="MDV6-mit-yolov9-e")
    world.source.categories["SpeciesNet"] = ("animal",)
    chosen = declaration(
        "SpeciesNet",
        kind=ModelKind.CLASSIFIER,
        detector=DetectorId(detector),
        job=SPECIES,
        mapping=frozenset({CategoryMapping(model_category="animal", mapped_value=NO_SPECIES)}),
    )
    return _call(chosen)


def _restricted(_world: ModelsWorld) -> Arguments:
    chosen = declaration(NAME, licence="CC-BY-NC-4.0").model_copy(
        update={"accepted_warnings": frozenset({enumerations.ImportWarning.LICENCE_RESTRICTED})}
    )
    return _call(chosen, confirmed=True)


def _learned(_world: ModelsWorld) -> Arguments:
    return _call(declaration(NAME, training=LEARNED))


def _detector_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    detector = _declared(arguments).detector
    return detector is None or bool(
        world.rows("SELECT 1 FROM detector WHERE id = ?", str(detector))
    )


def _licence_confirmed(_world: ModelsWorld, arguments: Arguments) -> bool:
    chosen = _declared(arguments)
    restricted = bool(licence_restrictions(chosen.licence))
    confirmed = arguments["warning_confirmed"] is True
    return not restricted or (
        confirmed and enumerations.ImportWarning.LICENCE_RESTRICTED in chosen.accepted_warnings
    )


def _reads_detector(world: ModelsWorld, arguments: Arguments) -> bool:
    found = world.rows(
        "SELECT reads_detector FROM classifier WHERE id = ?", str(_new(world, arguments))
    )
    return found == [(str(_declared(arguments).detector),)]


def _mapping(world: ModelsWorld, arguments: Arguments) -> bool:
    stored: object = json.loads(str(world.column(_new(world, arguments), "mapped_value")))
    lines = _declared(arguments).mapping
    return stored == {line.model_category: str(line.mapped_value) for line in lines}


open_world = opener(
    Binding(
        plain=lambda _world: _call(declaration(NAME)),
        arranged={
            "X1": _broken,
            "X2": _unmapped,
            "X3": _twice,
            "X4": _no_room,
            "Q2": _classifier,
            "Q9": _restricted,
            "Q10": _learned,
            "Q11": _learned,
            "Q13": _classifier,
            "Q14": _learned,
        },
        meets={
            "P1": lambda world, args: world.holds_role(args["ml_practitioner"], "MLPractitioner"),
            "P2": lambda world, args: (
                _declared(args).job in JOBS
                and _detector_exists(world, args)
                and all(line.mapped_value in VALUES for line in _declared(args).mapping)
                and _declared(args).declared_training.dataset_version in {None, VERSION}
                and _declared(args).declared_training.stations <= {STATION}
            ),
            "P3": lambda _world, args: (
                (_declared(args).model_kind is ModelKind.CLASSIFIER)
                == (_declared(args).detector is not None)
            ),
            "P4": _licence_confirmed,
            # No model of this world needs hardware that the computer lacks, so P5 holds.
            "P5": lambda _world, args: (
                enumerations.ImportWarning.HARDWARE_LACKING not in _declared(args).accepted_warnings
            ),
        },
        holds={
            "Q1": lambda world, args: bool(
                world.rows("SELECT 1 FROM detector WHERE id = ?", str(_new(world, args)))
            ),
            "Q2": lambda world, args: bool(
                world.rows("SELECT 1 FROM classifier WHERE id = ?", str(_new(world, args)))
            ),
            "Q3": lambda world, args: (
                world.column(_new(world, args), "name")
                == _declared(args).model_to_import.model_name
            ),
            "Q4": _is("version", "v6"),
            "Q5": lambda world, args: (
                world.column(_new(world, args), "model_size")
                == _declared(args).model_to_import.model_size
            ),
            "Q6": lambda world, args: (
                world.column(_new(world, args), "provenance") == _declared(args).provenance
            ),
            "Q7": _is("public_source", "https://models.example.org"),
            "Q8": lambda world, args: (
                world.column(_new(world, args), "licence") == _declared(args).licence
            ),
            "Q9": _is("local_use_only", 1),
            "Q10": _is("learned_from_own_photos", 1),
            "Q11": _is("declared_part", "training stations"),
            "Q12": _is("organisation", str(ORGANISATION)),
            "Q13": _reads_detector,
            "Q14": _is("declared_version", str(VERSION)),
            "Q15": _mapping,
        },
    )
)
