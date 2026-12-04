"""The contract binding of get_sign_up_result: the founder, who holds her key on this computer.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import organisation_of
from tests.support.sign_up_queries import (
    account_is_confirmed,
    binding,
    founder_account,
    founder_holds_key,
    founder_result,
    key_not_rejected,
    login_holds_her_alone,
    organisation_is_joined,
)

open_world = binding(
    arguments=lambda world, _scene: {
        "storage_account": founder_account(),
        "organisation": organisation_of(world),
    },
    preconditions={
        "P1": account_is_confirmed,
        "P2": organisation_is_joined,
        "P3": founder_holds_key,
        "P4": login_holds_her_alone,
        "P5": key_not_rejected,
    },
    result=lambda world, _scene, found: found == founder_result(world),
)
