"""The contract binding of get_display_name_conflict: a member whose display name nobody else uses.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.sign_up_queries import (
    binding,
    founder,
    person_exists,
)

open_world = binding(
    arguments=lambda world, _scene: {"person": founder(world)},
    preconditions={"P1": person_exists},
    result=lambda _world, _scene, found: found is None,
)
