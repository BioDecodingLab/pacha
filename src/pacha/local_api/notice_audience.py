"""Tells the Desktop shell who each notice goes to, from the views of the modules that know.

The shell's reactions ask ``NoticeAudience`` while they handle a record. Annotation knows whose
escalation closed and which fields left Final, Media knows the sequence in repair and what a lost
place left without a copy, and Synchronisation and membership knows the coordinators. The adapter
asks each of them through a read-only view of its own file (D-1038, D-1057, C12 of D-1066).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    MediaId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import (
    ArrivalKey,
    ClosedAssignment,
    ReopenedField,
    StoppedIndividualAnswers,
)
from pacha.shared_kernel.views import (
    AssignmentView,
    BackupView,
    DeploymentView,
    FieldView,
    OrganisationView,
    OwnerFile,
    PeopleView,
    SequenceView,
)

if TYPE_CHECKING:
    from pacha.desktop_shell.audience import NoticeAudience


class AudienceFromViews:
    """Serves the shell's ``NoticeAudience`` from the views of three modules.

    An owner notes its answer beside the record that caused it, so a record handled again gets the
    same answer (C52 of D-1079, D-1091). A question about a record or a row that the owner's file
    lacks finds nobody, as ``NobodyKnown`` does, and stops no record behind it (D-370).
    """

    def __init__(self, folder: Path, people: PeopleView, annotation: OwnerFile) -> None:
        """Read the owners' files in the data folder.

        Args:
            folder: PACHA's data folder, which holds one file per module.
            people: The view of Synchronisation and membership's people.
            annotation: Annotation's file. The shell asks it for every answer, so ``open_audience``
                holds it open.
        """
        media = OwnerFile.of(folder, Module.MEDIA)
        self._people = people
        self._organisations = OrganisationView(OwnerFile.of(folder, Module.SYNCHRONISATION))
        self._assignments = AssignmentView(annotation)
        self._fields = FieldView(annotation)
        self._sequences = SequenceView(media)
        self._backups = BackupView(
            media, people, DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER))
        )

    def coordinators(self, as_of: ArrivalKey) -> frozenset[PersonId]:
        """Name every person who held the coordinator role when a record arrived.

        Args:
            as_of: The arrival key of the record that causes the notice.

        Returns:
            The coordinators; none before this computer founded or joined an organisation.
        """
        try:
            organisation = self._organisations.current()
        except UnknownIdentifierError:
            return frozenset()
        return self._people.with_role_on_arrival(organisation, Role.COORDINATOR, as_of)

    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Name the expert who escalated the fields of an escalation.

        Args:
            escalation: The assignment that holds the escalated fields.

        Returns:
            The expert, or None when Annotation holds no such escalation.
        """
        return self._assignments.escalating_expert(escalation)

    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Give the assignment that a cancellation, a reassignment or a hand-back closed.

        Args:
            record: The closing's record.

        Returns:
            The assignment and its people, or None when the record closed none.
        """
        return self._assignments.closed_by(record)

    def settled_escalations(self, as_of: ArrivalKey) -> tuple[ClosedAssignment, ...]:
        """List the escalations that a record left with nothing for their holder to answer.

        Args:
            as_of: The arrival key of the record.

        Returns:
            Each escalation that became Complete through it (UC-19 E7.1).
        """
        return self._assignments.settled_by(as_of.record)

    def reopened_fields(self, as_of: ArrivalKey) -> tuple[ReopenedField, ...]:
        """List the fields that a record took out of Final, with the authors to tell.

        Args:
            as_of: The arrival key of the record.

        Returns:
            Each field that left Final through it (D-943).
        """
        return self._fields.reopened_by(as_of.record)

    def stopped_individual_answers(self, as_of: ArrivalKey) -> tuple[StoppedIndividualAnswers, ...]:
        """List the answers on an individual that a record stopped, with the authors to tell.

        Args:
            as_of: The arrival key of the record.

        Returns:
            Each individual field whose animal's species the record changed (UC-48 E2, E9).
        """
        return self._fields.individuals_stopped_by(as_of.record)

    def medium_name(self, media: MediaId, as_of: ArrivalKey) -> str | None:
        """Give the code of the sequence of a medium when a record sent the medium to repair.

        Args:
            media: The medium.
            as_of: The arrival key of the record that sent it to repair.

        Returns:
            The code, such as «ST07_R2-0133», or None when Media holds no such repair.
        """
        return self._sequences.code_in_repair(as_of.record, media)

    def deployments_without_verified_copy(self, place: BackupPlaceId, as_of: ArrivalKey) -> int:
        """Count the deployments whose verified copy lived only on a backup place.

        Args:
            place: The backup place, recorded lost.
            as_of: The arrival key of the record that recorded the loss.

        Returns:
            The number of deployments that need a new backup at that arrival (UC-15 V6.2).
        """
        return self._backups.deployments_left_by(as_of.record, place)


@contextmanager
def open_audience(folder: Path, people: PeopleView) -> Iterator["NoticeAudience"]:
    """Serve the audience while Annotation's file stays open for its reads.

    The shell asks Annotation twice for each answer, and a replay hands it every answer again, so
    opening the file for each question would add minutes to the replay of a season.

    Args:
        folder: PACHA's data folder, whose modules' files exist.
        people: The view of Synchronisation and membership's people.

    Yields:
        The audience, for the thread that opened it.
    """
    with OwnerFile.of(folder, Module.ANNOTATION).held_open() as annotation:
        yield AudienceFromViews(folder, people, annotation)
