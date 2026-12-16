"""The contract binding of list_organisations_found.

The organisation's join code opens only its own valid folder.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import IRIS_ACCOUNT
from tests.support.sign_up_queries import (
    account_is_confirmed,
    binding,
    codes_read,
    organisation_found,
    storage_has_accounts,
)

open_world = binding(
    arguments=lambda _world, scene: {
        "storage_account": IRIS_ACCOUNT,
        "join_codes": {scene.code, scene.forged_code},
    },
    preconditions={"P1": account_is_confirmed, "P2": storage_has_accounts, "P3": codes_read},
    result=lambda _world, scene, found: found == [organisation_found(scene)],
)
