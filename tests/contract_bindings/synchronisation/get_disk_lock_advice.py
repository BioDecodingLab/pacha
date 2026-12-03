"""The contract binding of get_disk_lock_advice.

A disk that is not locked, on a system that offers BitLocker.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import key_of
from tests.support.sign_up_queries import (
    OFFERED_LOCK,
    binding,
    founder,
    key_is_registered,
)

open_world = binding(
    arguments=lambda world, _scene: {"this_computer": key_of(world, founder(world)).computer_key},
    preconditions={"P1": key_is_registered},
    result=lambda _world, _scene, found: found is OFFERED_LOCK,
)
