"""The contract binding of get_computer_key_state.

The founder's first key, which the founding record carries.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.people import key_of
from tests.support.sign_up_queries import (
    KEY_STATE_OF_FOUNDER,
    binding,
    founder,
    key_is_registered,
)

open_world = binding(
    arguments=lambda world, _scene: {"this_computer": key_of(world, founder(world)).computer_key},
    preconditions={"P1": key_is_registered},
    result=lambda _world, _scene, found: found is KEY_STATE_OF_FOUNDER,
)
