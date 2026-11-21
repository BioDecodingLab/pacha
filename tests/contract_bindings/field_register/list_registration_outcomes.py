"""The contract binding of list_registration_outcomes: a table of four rows (UC-12 V3)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import CameraRow, RegistrationOutcome
from pacha.shared_kernel.enumerations import RegistrationOutcomeKind
from tests.contract_bindings.field_register.cameras import deleted
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_ROWS = [
    CameraRow(identifier=label, camera_make=None, camera_model=None, owner=None)
    for label in ("CAM 214", "CAM 207", "CAM 211")
]
_ASKED = ["CAM 214", "CAM 207", "CAM 211", "CAM 299"]


def _call(world: RegisterWorld) -> Arguments:
    world.camera()
    deleted(world, "CAM 211")
    world.service.create_cameras(COORDINATOR, _ROWS)
    return {"coordinator": COORDINATOR, "identifiers": _ASKED}


def _the_rows_she_gave(world: RegisterWorld, args: Arguments) -> bool:
    del world  # The call alone decides: it asks for rows of the table and one row left out.
    return args["identifiers"] == _ASKED


def _says_what_happened(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected outcomes.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, RegistrationOutcome)]
    kind = RegistrationOutcomeKind
    holders = [None if item.holder is None else item.holder.deleted for item in items]
    return [(item.identifier, item.outcome) for item in items] == [
        ("CAM 214", kind.REGISTERED),
        ("CAM 207", kind.REFUSED),
        ("CAM 211", kind.RESTORE_PROPOSED),
        ("CAM 299", kind.LEFT_OUT),
    ] and holders == [False, False, True, None]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": _the_rows_she_gave,
        },
        result=_says_what_happened,
    )
)
