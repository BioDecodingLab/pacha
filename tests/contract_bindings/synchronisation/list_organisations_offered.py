"""The contract binding of list_organisations_offered.

The founder may still join both organisations whose valid folders the store shares with her:
the organisation and its look-alike, each a folder of its own (UC-44 V6.1).

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.sign_up_queries import (
    binding,
    founder,
    look_alike_found,
    organisation_found,
    person_exists,
)

open_world = binding(
    arguments=lambda world, _scene: {"person": founder(world)},
    preconditions={"P1": person_exists},
    result=lambda _world, scene, found: (
        found == [organisation_found(scene), look_alike_found(scene)]
    ),
)
