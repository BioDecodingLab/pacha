"""The contract binding of get_organisation_in_folder.

A network drive's folder whose founding record checks.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from tests.support.sign_up_queries import (
    binding,
    organisation_found,
)

open_world = binding(
    arguments=lambda _world, scene: {"drive_folder": scene.valid.folder.removesuffix("/shared")},
    preconditions={"P1": lambda _world, arguments: arguments["drive_folder"] != ""},
    result=lambda _world, scene, found: (
        found == organisation_found(scene).model_copy(update={"shared_by": ""})
    ),
)
