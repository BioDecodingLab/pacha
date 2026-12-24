"""The adapter of the work that waits for a person, which several modules hold (UC-51 main.2).

``get_pending_work`` asks ``PendingWorkView`` for the items of one role, and each kind of item
belongs to the module whose file holds its rows. No module may import another, so the local API,
which lies above them all, asks each owner's reads over that owner's file, opened read-only
(D-1038, D-1057). An owner adds its items with one function and one line in ``WORK_OF_OWNERS``
(C13 of D-1066).
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.annotation.pending_reads import PendingReads, Reader
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import OwnerFile, PendingWorkView, PeopleView, SequenceView


@dataclass(frozen=True, slots=True)
class WaitingIn:
    """The question that the adapter puts to each owner, with what its answer needs.

    Attributes:
        member: The person whose work the home shows.
        role: The one of her roles whose work is asked.
        folder: PACHA's data folder, which holds one file per module.
        people: The view of the people's names and roles in force.
        clock: The time that PACHA trusts, from which the days of a wait count (D-371).
    """

    member: PersonId
    role: Role
    folder: Path
    people: PeopleView
    clock: TrustedClock


class _NamesOfOtherModules:
    """Names a sequence through Media's view and a person through the people view."""

    def __init__(self, asked: WaitingIn) -> None:
        """Open the views.

        Args:
            asked: The question, which holds the data folder and the people view.
        """
        self._sequences = SequenceView(OwnerFile.of(asked.folder, Module.MEDIA))
        self._people = asked.people

    def code_of(self, sequence: SequenceId) -> str | None:
        """Give a sequence's code, or None while its record has not reached this computer."""
        # Annotation's records may arrive before Media's, and one item without a name must not
        # take the whole home away from her.
        try:
            return self._sequences.rows_of({sequence})[sequence].code
        except UnknownIdentifierError:
            return None

    def name_of(self, person: PersonId) -> str | None:
        """Give a person's display name, or None while her record has not reached this computer."""
        try:
            return self._people.display_name_of(person)
        except UnknownIdentifierError:
            return None


def annotation_work(asked: WaitingIn) -> list[PendingItem]:
    """Read what Annotation's file holds of the work that waits.

    Args:
        asked: The person, her role and the files.

    Returns:
        The items of Annotation's kinds.
    """
    reader = Reader(asked.member, frozenset(asked.people.roles_in_force(asked.member)))
    with OwnerFile.of(asked.folder, Module.ANNOTATION).reading() as connection:
        reads = PendingReads(connection, reader, _NamesOfOtherModules(asked), asked.clock.now())
        return reads.waiting_in(asked.role)


WORK_OF_OWNERS: Final[tuple[Callable[[WaitingIn], list[PendingItem]], ...]] = (annotation_work,)
"""The reads of every owner that serves its items, in the order in which the home lists them.

The kinds of Models and datasets, of Synchronisation and membership and of the Field register
wait for the tasks that write their reads, and until then the home shows none of them."""


class PendingWorkOfOwners(PendingWorkView):
    """Joins the items that every owner's file holds for one role of a person."""

    def __init__(self, folder: Path, people: PeopleView, clock: TrustedClock) -> None:
        """Keep the data folder, the people view and the clock.

        Args:
            folder: PACHA's data folder. The view names it as its file, since no single module
                owns the waiting work.
            people: The view of the people's names and roles in force.
            clock: The time that PACHA trusts (D-371).
        """
        super().__init__(OwnerFile(folder))
        self._folder = folder
        self._people = people
        self._clock = clock

    def pending_of(self, member: PersonId, role: Role) -> list[PendingItem]:
        """List what waits for a person in one of her roles.

        Steps that call it: get_pending_work 3.

        Args:
            member: The person.
            role: One of her roles in force.

        Returns:
            The items of every owner. The shell ranks them, so their order carries no rank.
        """
        asked = WaitingIn(member, role, self._folder, self._people, self._clock)
        return [item for work_of in WORK_OF_OWNERS for item in work_of(asked)]
