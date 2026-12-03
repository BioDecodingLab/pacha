"""The contract binding of list_organisations_offered.

The founder may still join the organisation that the store shares with her.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.sign_up_queries import (
    binding,
    founder,
    organisation_found,
    person_exists,
)

open_world = binding(
    arguments=lambda world, _scene: {"person": founder(world)},
    preconditions={"P1": person_exists},
    result=lambda _world, scene, found: found == [organisation_found(scene)],
)
