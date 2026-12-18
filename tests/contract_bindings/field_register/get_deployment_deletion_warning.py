"""The contract binding of get_deployment_deletion_warning: media held (UC-13 E3)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.shared_kernel.dtos import DeploymentDeletionWarning, OpenBatchHold
from pacha.shared_kernel.identifiers import BatchCode
from tests.contract_bindings.field_register.deployment_queries import live_deployment
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_HOLDS = (OpenBatchHold(batch=BatchCode("B26-0903-4f2a"), sequence_count=21),)


def _call(world: RegisterWorld) -> Arguments:
    deployment = placed(world).deployment
    world.media.photos[deployment], world.media.videos[deployment] = 1000, 230
    world.work.answers[deployment] = 2460
    world.work.holds[deployment] = list(_HOLDS)
    return {"coordinator": COORDINATOR, "deployment": deployment}


def _what_stops_counting(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected warning.
    return result == DeploymentDeletionWarning(
        photo_count=1000, video_count=230, answer_count=2460, open_batch_holds=_HOLDS
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_deployment},
        result=_what_stops_counting,
    )
)
