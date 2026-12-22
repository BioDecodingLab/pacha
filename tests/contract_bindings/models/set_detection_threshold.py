"""The contract binding of set_detection_threshold: an expert lowers a detector's threshold."""

from typing import cast

from pacha.models.store import ModelStore
from pacha.models.worker_messages import LOWEST_KEPT_SCORE
from pacha.shared_kernel.enumerations import ModelKind
from pacha.shared_kernel.identifiers import DetectorId, ModelId
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.models import COLLEAGUE, EXPERT, OBSERVATION_TYPE, ModelsWorld
from tests.support.settings import threshold_of


def _detector(arguments: Arguments) -> DetectorId:
    return cast("DetectorId", arguments["detector"])


def _plain(world: ModelsWorld) -> Arguments:
    return {"expert": EXPERT, "detector": world.detector(), "detection_threshold": 0.35}


def _moved_meanwhile(world: ModelsWorld) -> Arguments:
    arguments = _plain(world)
    world.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
    world.service.set_detection_threshold(COLLEAGUE, _detector(arguments), 0.4)
    return arguments


def _is_detector(world: ModelsWorld, arguments: Arguments) -> bool:
    return ModelStore(world.own).model(ModelId(_detector(arguments))).kind is ModelKind.DETECTOR


open_world = opener(
    Binding(
        plain=_plain,
        arranged={"X1": _moved_meanwhile},
        meets={
            "P1": lambda world, args: world.holds_role(args["expert"], "Expert"),
            "P2": _is_detector,
            "P3": lambda _world, args: (
                LOWEST_KEPT_SCORE <= float(str(args["detection_threshold"])) <= 1
            ),
        },
        holds={
            "Q1": lambda world, args: (
                threshold_of(world, ModelId(_detector(args))) == args["detection_threshold"]
            ),
        },
    )
)
