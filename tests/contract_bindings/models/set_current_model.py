"""The contract binding of set_current_model: an expert chooses a detector or a species model."""

from typing import cast

from pacha.models.store import ModelStore
from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.contract_bindings.models.table import (
    Arguments,
    Binding,
    as_model,
    model_exists,
    opener,
)
from tests.support.models import COLLEAGUE, EXPERT, OBSERVATION_TYPE, SPECIES, ModelsWorld
from tests.support.settings import (
    accepted_species_model,
    comparison_of,
    current_of,
    species_in_use,
    thresholded,
)


def _call(world: ModelsWorld, job: object, model: object) -> Arguments:
    del world  # The call names only what the test arranged.
    return {"expert": EXPERT, "job": job, "model": model, "warning_confirmed": False}


def _plain(world: ModelsWorld) -> Arguments:
    return _call(world, OBSERVATION_TYPE, world.detector())


def _rejected(world: ModelsWorld) -> Arguments:
    detector = world.detector()
    world.set_state(detector, ModelState.REJECTED)
    return _call(world, OBSERVATION_TYPE, detector)


def _moved_meanwhile(world: ModelsWorld) -> Arguments:
    detector = world.detector()
    large = thresholded(world, world.detector("MegaDetector large", size="MDV6-mit-yolov9-e"))
    world.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
    world.service.set_current_model(COLLEAGUE, OBSERVATION_TYPE, large, warning_confirmed=False)
    return _call(world, OBSERVATION_TYPE, detector)


def _never_evaluated(world: ModelsWorld) -> Arguments:
    detector, _ = species_in_use(world)
    world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
    large = world.detector("MegaDetector large", size="MDV6-mit-yolov9-e")
    return _call(world, OBSERVATION_TYPE, large)


def _compared_model(world: ModelsWorld) -> Arguments:
    detector, _ = species_in_use(world)
    compared = accepted_species_model(world, detector, "SpeciesNet compared")
    world.service.set_comparison_model(EXPERT, compared)
    return _call(world, SPECIES, compared)


def _job_of(arguments: Arguments) -> ObservationFieldId:
    return cast("ObservationFieldId", arguments["job"])


open_world = opener(
    Binding(
        plain=_plain,
        arranged={
            "X1": _rejected,
            "X2": _moved_meanwhile,
            "X3": _never_evaluated,
            "Q2": _compared_model,
        },
        meets={
            "P1": lambda world, args: world.holds_role(args["expert"], "Expert"),
            "P2": lambda world, args: world.fields.has_job(_job_of(args)),
            "P3": model_exists,
            "P4": lambda world, args: (
                _job_of(args) in ModelStore(world.own).facts(as_model(args)).jobs
            ),
            # The fake organisation retires no value, so no warning is due (UC-26 E3).
            "P5": lambda _world, _args: True,
        },
        holds={
            "Q1": lambda world, args: current_of(world, _job_of(args)) == as_model(args),
            "Q2": lambda world, _args: comparison_of(world) is None,
        },
    )
)
