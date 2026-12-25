"""The adapter of the work that waits for a person, which several modules hold (UC-51 main.2).

``get_pending_work`` asks ``PendingWorkView`` for the items of one role, and each kind of item
belongs to the module whose file holds its rows. No module may import another, so the local API,
which lies above them all, asks each owner's reads over that owner's file, opened read-only
(D-1038, D-1057). An owner adds its items with one function and one line in ``WORK_OF_OWNERS``
(C13 of D-1066).
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from pacha.annotation.defaults import FIRST_RULE_NUMBER
from pacha.annotation.pending_reads import PendingReads, Reader
from pacha.annotation.reviewing import is_only_expert_among
from pacha.field_register.pending_reads import yearly_notes_line
from pacha.field_register.records import NOTES_ANSWER
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.services import OUTBOX_FILE, TrustedClock
from pacha.shared_kernel.values import UncountedAnswer
from pacha.shared_kernel.views import (
    AnswerView,
    CameraView,
    CardView,
    ConsensusRuleView,
    EpicollectEntryView,
    FieldView,
    OwnerFile,
    PendingWorkView,
    PeopleView,
    SequenceView,
)
from pacha.synchronisation.guide import ChecklistStep
from pacha.synchronisation.pending_reads import MembershipFiles
from pacha.synchronisation.pending_reads import PendingReads as MembershipPendingReads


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
    experts = {each.person for each in asked.people.active_holders(frozenset({Role.EXPERT}))}
    reader = Reader(
        person=asked.member,
        roles=frozenset(asked.people.roles_in_force(asked.member)),
        is_only_expert=is_only_expert_among(asked.member, experts),
    )
    with OwnerFile.of(asked.folder, Module.ANNOTATION).reading() as connection:
        reads = PendingReads(connection, reader, _NamesOfOtherModules(asked), asked.clock.now())
        return reads.waiting_in(asked.role)


def _rule_reviewed(folder: Path) -> bool:
    """Tell whether a coordinator signed a version of the rule after the one of the founding."""
    rule = ConsensusRuleView(OwnerFile.of(folder, Module.ANNOTATION))
    try:
        return rule.version() > FIRST_RULE_NUMBER
    except UnknownIdentifierError:
        # The founding record has not reached Annotation yet, so nobody can have reviewed the rule.
        return False


_STEPS_OF_OWNERS: Final[Mapping[ChecklistStep, Callable[[Path], bool]]] = MappingProxyType(
    {
        ChecklistStep.GIVE_SPECIES_TABLE: lambda folder: FieldView(
            OwnerFile.of(folder, Module.ANNOTATION)
        ).any_species(),
        ChecklistStep.IMPORT_CAMERA_REGISTER: lambda folder: CameraView(
            OwnerFile.of(folder, Module.FIELD_REGISTER)
        ).any_registered(),
        ChecklistStep.CONNECT_EPICOLLECT: lambda folder: EpicollectEntryView(
            OwnerFile.of(folder, Module.FIELD_REGISTER)
        ).any_connection(),
        ChecklistStep.IMPORT_CARD_ARCHIVE: lambda folder: CardView(
            OwnerFile.of(folder, Module.MEDIA)
        ).any_imported(),
        ChecklistStep.REVIEW_CONSENSUS_RULE: _rule_reviewed,
    }
)
"""Whether each step of the founding checklist is done, by the file that holds its trace.

Synchronisation and membership marks the other two steps from its own file (UC-46 main.4)."""


@dataclass(frozen=True, slots=True)
class _FilesOfOtherModules:
    """Reads for the membership's items what the files of other modules hold.

    Attributes:
        folder: PACHA's data folder.
    """

    folder: Path

    def uncounted_answers(self) -> list[UncountedAnswer]:
        """Give every answer that Annotation keeps as not counted."""
        return AnswerView(OwnerFile.of(self.folder, Module.ANNOTATION)).uncounted_answers()

    def steps_done(self) -> frozenset[ChecklistStep]:
        """Give the steps of the founding checklist that left a trace."""
        return frozenset(step for step, is_done in _STEPS_OF_OWNERS.items() if is_done(self.folder))


@contextmanager
def _membership_files(folder: Path) -> Iterator[MembershipFiles]:
    own, outbox = OwnerFile.of(folder, Module.SYNCHRONISATION), OwnerFile(folder / OUTBOX_FILE)
    with own.reading() as rows, outbox.reading() as waiting:
        yield MembershipFiles(rows, waiting)


def membership_work(asked: WaitingIn) -> list[PendingItem]:
    """Read what the files of Synchronisation and membership hold of the work that waits.

    Args:
        asked: The person, her role and the files.

    Returns:
        The items of that module's kinds.
    """
    others = _FilesOfOtherModules(asked.folder)
    with _membership_files(asked.folder) as files:
        reads = MembershipPendingReads(files, asked.member, others, asked.clock.now())
        return reads.waiting_in(asked.role)


def register_work(asked: WaitingIn) -> list[PendingItem]:
    """Read the yearly line on the register's notes, which only coordinators answer (UC-51 V6).

    The Field register writes the record of the answer and keeps no date of it, so the date comes
    from the records, which Synchronisation and membership keeps.

    Args:
        asked: The person, her role and the files.

    Returns:
        The yearly line while it is due.
    """
    if asked.role is not Role.COORDINATOR:
        return []
    with _membership_files(asked.folder) as files:
        answered_at = files.last_made(NOTES_ANSWER)
    with OwnerFile.of(asked.folder, Module.FIELD_REGISTER).reading() as connection:
        return yearly_notes_line(connection, answered_at, asked.clock.now())


WORK_OF_OWNERS: Final[tuple[Callable[[WaitingIn], list[PendingItem]], ...]] = (
    annotation_work,
    membership_work,
    register_work,
)
"""The reads of every owner that serves its items, in the order in which the home lists them.

The kinds of Models and datasets wait for the task that writes their reads, and until then the
home shows none of them."""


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
