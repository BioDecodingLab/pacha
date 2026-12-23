"""The scenario binding of UC-43, Manage observation fields.

The steps of the flows lie in four modules by what they do, each of which registers its steps in
the table of the world (tests/scenario_bindings/annotation/uc_43_world.py).
"""

# pylint: disable-next=unused-import  # Each module registers its steps.
from tests.scenario_bindings.annotation import (  # noqa: F401  # Each module registers its steps.
    uc_43_changes,
    uc_43_pages,
    uc_43_readers,
    uc_43_tables,
)
from tests.scenario_bindings.annotation.uc_43_world import open_world

__all__ = ["open_world"]
