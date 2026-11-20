"""The contract binding of list_card_entries: the deployment of CAM 301 around 1 March 2026."""

# pylint: disable=duplicate-code  # The queries share their preconditions and readings.

from pacha.field_register.tables import StationRow
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.card_entries import FIRST_PHOTO, entry_id, put_entries
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    station = put_entries(world)
    return {"coordinator": COORDINATOR, "station": station, "first_photo_time": FIRST_PHOTO}


def _station_exists(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2: a station with this identifier exists."""
    return len(world.rows(StationRow, StationRow.id == str(arguments["station"]))) == 1


def _whole_deployment(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the placement, two revisions and the retrieval, none registered."""
    del world, arguments  # The scene fixes the entries.
    if not isinstance(result, list):
        return False
    offers = [(o.entry, o.camera_label, o.station_label, o.registered) for o in result]
    return offers == [(entry_id(n), "CAM 301", "Upper lookout", False) for n in (1, 2, 3, 4)]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _station_exists},
        result=_whole_deployment,
    )
)
