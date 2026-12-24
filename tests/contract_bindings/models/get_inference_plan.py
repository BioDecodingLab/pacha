"""The contract binding of get_inference_plan: one sequence lacks the detector's usual result.

A finished run covered two of the card's three sequences, so the plan counts the third. For the
refusal, a second finished run covers the third too.
"""

import dataclasses
import datetime as dt

from pacha.shared_kernel.dtos import InferencePlan, PlannedModel, PlannedRun
from pacha.shared_kernel.enumerations import Hardware, ModelUseRole
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, QueryWorld
from tests.contract_bindings.models.run_queries import (
    is_member,
    request_exists,
    request_of,
    run_scene,
    scene_opener,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.run_views import record_run, use_of


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    planned = PlannedRun(
        models=(PlannedModel(model=scene.detector, role=ModelUseRole.CURRENT),),
        sequences_chosen=3,
        sequences_to_classify=1,
        media_to_classify=1,
        left_out_media=(),
        frame_stride=5,
        estimated_time=dt.timedelta(seconds=1),
        queued_behind=None,
    )
    plan = InferencePlan(
        runs=(planned,),
        hardware=Hardware.PROCESSOR,
        total_estimated_time=dt.timedelta(seconds=1),
        time_limit=dt.timedelta(hours=8),
        over_time_limit=False,
        can_make_kit=True,
    )
    return Arrangement({"member": PRACTITIONER, "request": request_of(scene)}, plan)


@dataclasses.dataclass(frozen=True)
class _PlanWorld(QueryWorld):
    """A query world that also arranges the refusal of a plan."""

    def arrange(self, clause: Clause) -> Call:
        """Build the plain state, or one where no sequence lacks the detector's result."""
        if clause.identifier != "X1":
            return super().arrange(clause)
        scene = run_scene(self.world)
        record_run(
            self.world,
            covered_sequences=tuple(scene.imported.sequences[2:]),
            model_uses=(use_of(scene.detector),),
        )
        return Call(self.world.service, {"member": PRACTITIONER, "request": request_of(scene)})


open_world = scene_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": is_member,
            "P2": request_exists,
            "P3": lambda _world, _arguments: True,
        },
    ),
    _PlanWorld,
)
