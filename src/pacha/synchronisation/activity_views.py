"""The adapter that serves what other modules hold about a person, through their views.

Media owns the media and the backups, the Field register the entries of Epicollect5, and Models
and datasets the runs and the acceptances. Each module's file is private to it, so Synchronisation
and membership reads their data only through the kernel's read-only views (D-1038, D-1057).
"""

from dataclasses import dataclass

from pacha.shared_kernel.dtos import BackupHeld
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import BackupView, EpicollectEntryView, MediaView, ModelsView


@dataclass(frozen=True, slots=True)
class PersonActivityViews:
    """Serves ``PersonActivity``: each count goes to the view of the module that owns the rows.

    Attributes:
        backups: Media's view of the backup places.
        media: Media's view of the media.
        entries: The Field register's view of the entries of Epicollect5.
        models: The view of Models and datasets' runs and acceptances.
    """

    backups: BackupView
    media: MediaView
    entries: EpicollectEntryView
    models: ModelsView

    def backups_holding_person_files(self, person: PersonId) -> list[BackupHeld]:
        """List the backups that may still hold her two person files, from Media's file.

        Args:
            person: The person.

        Returns:
            Each such backup, with its place, what it holds and its date.
        """
        return self.backups.holding_person_files(person)

    def imported_by(self, person: PersonId) -> int:
        """Add the media and the Epicollect entries that she imported.

        Args:
            person: The person.

        Returns:
            The sum of the two counts, since her record shows one number (A27, A193).
        """
        return self.media.imported_by(person) + self.entries.imported_by(person)

    def started_by(self, person: PersonId) -> int:
        """Count the runs that she started, from the file of Models and datasets.

        Args:
            person: The person.

        Returns:
            Her training runs and inference runs.
        """
        return self.models.started_by(person)

    def accepted_by(self, person: PersonId) -> int:
        """Count the models that she accepted, from the file of Models and datasets.

        Args:
            person: The person.

        Returns:
            Her acceptances.
        """
        return self.models.accepted_by(person)
