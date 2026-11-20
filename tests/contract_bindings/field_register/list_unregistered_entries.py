"""The contract binding of list_unregistered_entries: May to July 2026 at ST22, one registered."""

# pylint: disable=duplicate-code  # The queries share their preconditions and readings.

import datetime as dt

from pacha.field_register.tables import StationRow
from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.enumerations import VisitAction
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.card_entries import entry_id, put_entries
from tests.support.field_register import COORDINATOR, RegisterWorld, entry, typed_time


def _call(world: RegisterWorld) -> Arguments:
    station = put_entries(world)
    # Another camera's deployment registered at ST22 in June makes one entry of the period
    # registered, which the list leaves out (D-654).
    june = [
        entry(6, VisitAction.PLACEMENT, typed_time(2026, 6, 1, 9, 0), camera_label="CAM 305"),
        entry(7, VisitAction.RETRIEVAL, typed_time(2026, 6, 20, 9, 0), camera_label="CAM 305"),
    ]
    chosen = world.epicollect.add(*june, station=station)
    world.service.register_deployment_from_entries(COORDINATOR, station, chosen)
    period = Period(start=dt.date(2026, 5, 7), end=dt.date(2026, 7, 2))
    return {"coordinator": COORDINATOR, "station": station, "period": period}


def _station_exists(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2: a station with this identifier exists."""
    return len(world.rows(StationRow, StationRow.id == str(arguments["station"]))) == 1


def _not_yet_registered(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the revision of 7 May and the retrieval of 2 July, both unregistered."""
    del world, arguments  # The scene fixes the entries.
    if not isinstance(result, list):
        return False
    offers = [(o.entry, o.action, o.registered) for o in result]
    return offers == [
        (entry_id(3), VisitAction.REVISION, False),
        (entry_id(4), VisitAction.RETRIEVAL, False),
    ]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _station_exists},
        result=_not_yet_registered,
    )
)
