"""Annotation's assignments, as Synchronisation and membership reads them (D-1038).

Annotation owns the assignments, and another module reads them only through the owner's
read-only view (D-1038, D-1057). The module therefore names the one question it asks, whether a
person holds an assignment that is still open, behind a protocol of its own, so that a test plugs
in a fake (C12 of D-1066). The kernel's ``AssignmentView`` has this method, and the core hands
the module that view.
"""

from typing import Protocol

from pacha.shared_kernel.dtos import AssignmentSummary
from pacha.shared_kernel.identifiers import PersonId


class OpenAssignments(Protocol):
    """Annotation's view of the assignments that a person still holds open."""

    def open_of(self, person: PersonId) -> list[AssignmentSummary]:
        """Read the assignments of a person that are Issued or Being worked.

        Steps that call it: update_person 3.

        Args:
            person: The person asked about.

        Returns:
            Her open assignments, none when she holds none.
        """
