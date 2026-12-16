"""The columns and tables that each module's code keeps beyond its class diagrams.

The class diagrams give an entity its attributes, and rules.py turns them into columns. A
module's code sometimes needs a column that no diagram names, such as the time that orders a
change against a record (D-371), and the design leaves its form to the code (D-1114). Each
addition names its table, its columns with a note each, and the decision or the planner's
ruling behind it, so that a reader of the file's schema learns why the column exists.

Each module keeps its additions in a file of its own, such as annotation.py, and shared.py holds
what those files share. A new addition is one entry in its module's file (C13 of D-1066).
Entries follow the sorted order of their tables' names, and two additions of one table keep
their order, since the second's columns follow the first's. Two changes of one module that add to
different tables therefore edit different lines, as the arbiter ruled on 16 December 2026 under
D-1114. The next run of the
command changes the module's statements, and the version of its tables follows them, so the
update replaces the module's file (S2 of D-1061).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.files import Module
from tools.module_tables.additions import (
    annotation,
    desktop_shell,
    field_register,
    media,
    models,
    synchronisation,
)
from tools.module_tables.additions.shared import Addition, KeptForCoordinators

__all__ = ["ADDITIONS", "KEPT_FOR_COORDINATORS", "Addition", "KeptForCoordinators"]

ADDITIONS: Final[Mapping[Module, tuple[Addition, ...]]] = MappingProxyType(
    {
        Module.ANNOTATION: annotation.ADDITIONS,
        Module.SYNCHRONISATION: synchronisation.ADDITIONS,
        Module.MODELS: models.ADDITIONS,
        Module.FIELD_REGISTER: field_register.ADDITIONS,
        Module.MEDIA: media.ADDITIONS,
        Module.DESKTOP_SHELL: desktop_shell.ADDITIONS,
    }
)
"""The additions of each module whose code keeps more than its class diagrams give."""

KEPT_FOR_COORDINATORS: Final[Mapping[Module, tuple[KeptForCoordinators, ...]]] = MappingProxyType(
    {Module.FIELD_REGISTER: field_register.KEPT_FOR_COORDINATORS}
)
"""The mandatory columns of each module that only coordinators read, which admit NULL."""
