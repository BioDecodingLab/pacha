"""What other modules hold about a person, as the screens of Manage people read it (D-1038).

A person's record shows what she imported, started and accepted, and the warnings before a
deletion or an anonymisation list the backups that still hold her person files (UC-36
main-retrieve.2, main-delete.2, main-update.1a). Media, the Field register and Models and datasets
own those facts, and another module reads them only through the owner's read-only views
(D-1057). The module therefore names its questions behind a protocol of its own, so that a test
plugs in a fake (C12 of D-1066).
"""

from typing import Protocol

from pacha.shared_kernel.dtos import BackupHeld
from pacha.shared_kernel.identifiers import PersonId


class PersonActivity(Protocol):
    """The views of other modules that count a person's work and find copies of her files."""

    def backups_holding_person_files(self, person: PersonId) -> list[BackupHeld]:
        """List the backups that may still hold her two person files (D-958).

        A backup drops the erased files at its next run. Every place that a run reached is
        therefore listed until her files are erased, and from then on each place whose last run
        came before the erasure.

        Steps that call it: get_person_removal 3 and get_anonymisation_warning 3.

        Args:
            person: The person.

        Returns:
            Each such backup, with its place, what it holds and its date.
        """

    def imported_by(self, person: PersonId) -> int:
        """Count the media and the Epicollect entries that she imported (A27, A193).

        Args:
            person: The person.

        Returns:
            The count; zero when she imported nothing.
        """

    def started_by(self, person: PersonId) -> int:
        """Count the training runs and the inference runs that she started (A26, A141).

        Args:
            person: The person.

        Returns:
            The count; zero when she started nothing.
        """

    def accepted_by(self, person: PersonId) -> int:
        """Count the models that she accepted (A250).

        Args:
            person: The person.

        Returns:
            The count; zero when she accepted nothing.
        """
