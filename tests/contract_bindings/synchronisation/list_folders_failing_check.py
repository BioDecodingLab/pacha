"""The contract binding of list_folders_failing_check.

The forger's code matches a folder whose signature fails.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import IRIS_ACCOUNT
from tests.support.sign_up_queries import (
    account_is_confirmed,
    binding,
    shown,
)

open_world = binding(
    arguments=lambda _world, scene: {
        "storage_account": IRIS_ACCOUNT,
        "join_codes": {scene.code, scene.forged_code},
    },
    preconditions={"P1": account_is_confirmed},
    result=lambda _world, scene, found: found == [shown(scene.forged)],
)
