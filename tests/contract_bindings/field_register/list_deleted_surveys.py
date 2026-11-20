"""The contract binding of list_deleted_surveys: «Pilot 2023», then «Pilot 2024», deleted.

A live survey took the name «Pilot 2024» after its deletion, so restoring it needs a fix (UC-35
V2.1).
"""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import DeletedSurveyItem
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.surveys import deleted, new_survey
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    deleted(world, "Pilot 2023")
    world.clock.advance(dt.timedelta(days=1))
    deleted(world, "Pilot 2024")
    new_survey(world, "Pilot 2024")
    return {"coordinator": COORDINATOR}


def _lists_the_newest_first(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, DeletedSurveyItem)]
    return [(item.name, item.needs_fix) for item in items] == [
        ("Pilot 2024", True),
        ("Pilot 2023", False),
    ]


open_world = query_opener(
    QueryBinding(plain=_call, meets={"P1": coordinator_holds_role}, result=_lists_the_newest_first)
)
