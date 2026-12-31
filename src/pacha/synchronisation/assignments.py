"""Annotation's assignments, as Synchronisation and membership reads them (D-1038).

Annotation owns the assignments, and another module reads them only through the owner's
read-only view (D-1038, D-1057). The module therefore names its two questions behind a protocol
of its own, so that a test plugs in a fake (C12 of D-1066): which assignments a person holds
open, and which she holds or held. The kernel's ``AssignmentView`` answers both, and the core's
adapter, ``PersonAssignments``, adds how much is left of each.
"""

from typing import Protocol

from pacha.shared_kernel.dtos import AssignmentSummary
from pacha.shared_kernel.identifiers import PersonId


class AssignmentsOfAPerson(Protocol):
    """Annotation's assignments of one person: those still open, and all of them."""

    def open_of(self, person: PersonId) -> list[AssignmentSummary]:
        """Read the assignments of a person that are Issued or Being worked.

        Steps that call it: update_person 3 and step 3.1 of the queries that give a person's open
        load.

        Args:
            person: The person asked about.

        Returns:
            Her open assignments, none when she holds none.
        """

    def held_by(self, person: PersonId) -> list[AssignmentSummary]:
        """Read every assignment that a person holds or held, with its state.

        Steps that call it: get_person 3.2.

        Args:
            person: The person asked about.

        Returns:
            Her assignments, newest issue first; none when she never held one.
        """
