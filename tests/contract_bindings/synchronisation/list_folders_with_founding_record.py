"""The contract binding of list_folders_with_founding_record.

All three shared folders hold a founding record.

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
    arguments=lambda _world, _scene: {"storage_account": IRIS_ACCOUNT},
    preconditions={"P1": account_is_confirmed},
    result=lambda _world, scene, found: (
        found == [shown(each) for each in (scene.valid, scene.forged, scene.look_alike)]
    ),
)
