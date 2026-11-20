"""The contract binding of get_card_visit: the revision of 8 September 2026 took ST22_R5 out."""

# pylint: disable=duplicate-code  # The queries share their preconditions and readings.

from pacha.field_register.tables import VisitRow
from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.records import card_named
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.card_entries import CARD, REVISED_AT, revision_holding_card
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    revision_holding_card(world)
    return {"coordinator": COORDINATOR, "card_folder": f"/cards/{CARD}"}


def _card_held(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2: a registered visit holds the card that the folder names."""
    del arguments  # The scene's folder names ST22_R5.
    return len(world.rows(VisitRow, VisitRow.card_taken_out == str(card_named(CARD)))) == 1


def _the_revision(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    del arguments  # The scene fixes the card.
    (row,) = world.rows(VisitRow, VisitRow.card_taken_out == str(card_named(CARD)))
    expected = CardVisit.model_validate(
        {
            "visit": row.id,
            "action": VisitAction.REVISION,
            "moment": REVISED_AT,
            "camera": world.camera_id("CAM 207"),
            "deployment": row.deployment,
            "deployment_state": DeploymentState.ACTIVE,
            "station": "ST22",
        },
        strict=False,
    )
    return result == expected


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _card_held},
        result=_the_revision,
    )
)
