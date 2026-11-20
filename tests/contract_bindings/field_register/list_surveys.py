"""The contract binding of list_surveys: two live surveys of one deployment each, one deleted."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import SurveyListItem
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    member_exists,
    query_opener,
)
from tests.contract_bindings.field_register.surveys import WHOLE_2026, deleted, scene
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import ANNOTATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    scene(world)
    deleted(world)
    return {"member": ANNOTATOR}


def _lists_the_live_surveys(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, SurveyListItem)]
    shown = [(item.name, item.period, item.deployments_count) for item in items]
    return shown == [("Monitoring 2026", WHOLE_2026, 1), ("Wet season 2026", WHOLE_2026, 1)]


open_world = query_opener(
    QueryBinding(plain=_call, meets={"P1": member_exists}, result=_lists_the_live_surveys)
)
