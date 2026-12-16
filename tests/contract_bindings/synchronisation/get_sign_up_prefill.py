"""The contract binding of get_sign_up_prefill: the invited person whom the coordinator recorded.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import IRIS_ACCOUNT, organisation_of
from tests.support.sign_up_queries import (
    account_is_confirmed,
    binding,
    iris_prefill,
    organisation_is_joined,
)

open_world = binding(
    arguments=lambda world, _scene: {
        "storage_account": IRIS_ACCOUNT,
        "organisation": organisation_of(world),
    },
    preconditions={
        "P1": account_is_confirmed,
        "P2": organisation_is_joined,
        "P3": organisation_is_joined,
    },
    result=lambda _world, _scene, found: found == iris_prefill(),
)
