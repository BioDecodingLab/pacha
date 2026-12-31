"""The rows of other modules that a person's record and her removal read, for UC-36.

Synchronisation and membership shows a person's assignments, what she imported, started and
accepted, and the backups that may hold her files. It asks them through the readers that the core
gives it, over the owners' files (D-1038, D-1057). The scenarios of UC-36 write rows into those
files here, and the same readers count them, so no scenario passes on a number that it set itself.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pacha.local_api.person_assignments import PersonAssignments
from pacha.local_api.synchronisation_parts import person_activity
from pacha.shared_kernel.enumerations import AssignmentState, FileState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.activity_views import PersonActivityViews
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.waiting_work import Held, WaitingWork

_SEQUENCES_OF_A_BATCH: Final = 25


@dataclass(frozen=True, slots=True)
class WorkReaders:
    """The readers that the composed core gives to Synchronisation and membership.

    Attributes:
        assignments: The reader of a person's assignments.
        activity: The reader of her counts and of the backups.
    """

    assignments: PersonAssignments
    activity: PersonActivityViews

    @classmethod
    def over(cls, others: Path, people_in: Path, clock: FakeClock) -> "WorkReaders":
        """Make the readers before their files exist, as the core does at its start.

        Args:
            others: The folder with the files of Annotation, Media, the Field register and
                Models and datasets.
            people_in: The folder with the file of Synchronisation and membership.
            clock: The computer's trusted clock.

        Returns:
            The readers.
        """
        people = PeopleView(OwnerFile.of(people_in, Module.SYNCHRONISATION), clock)
        return cls(
            PersonAssignments(OwnerFile.of(others, Module.ANNOTATION), people),
            person_activity(others, people),
        )


@dataclass
class PeopleWork:
    """Writes the rows of the other modules that the scenarios of UC-36 state.

    Attributes:
        files: The files of the other modules.
        rows: The writer of the rows of assignments and answers.
        disks: The identifier of each backup disk, by name.
    """

    files: ModuleFiles
    rows: WaitingWork
    disks: dict[str, str] = field(default_factory=dict)

    @classmethod
    def in_folder(cls, folder: Path, clock: FakeClock) -> "PeopleWork":
        """Create the files of the other modules, which a core that runs always has.

        Args:
            folder: The folder of the files, which exists.
            clock: The computer's trusted clock.

        Returns:
            The writer.
        """
        files = ModuleFiles(folder)
        files.create(Module.MODELS)
        return cls(files, WaitingWork(files, clock))

    def hold(self, holder: PersonId, code: str, held: Held) -> None:
        """Give a person an annotation batch of which no scenario reads the progress.

        Args:
            holder: The person.
            code: The batch's code.
            held: The facts of her assignment.
        """
        self.rows.annotation_batch(code, holder, [], [], held)

    def work_on(self, holder: PersonId, code: str, percent: int) -> None:
        """Give a person a batch of 25 sequences, of which she answered a share.

        Args:
            holder: The person.
            code: The batch's code.
            percent: The share that she answered, a multiple of 4, such as 12 for 3 sequences.
        """
        species = self.rows.observation_field()
        covered = [SequenceId(uuid.uuid4()) for _ in range(_SEQUENCES_OF_A_BATCH)]
        for sequence in covered[: percent * _SEQUENCES_OF_A_BATCH // 100]:
            self.rows.answer(holder, sequence, self.rows.row_of(sequence, species))
        held = Held(state=AssignmentState.BEING_WORKED, covered=frozenset(covered))
        self.rows.annotation_batch(code, holder, covered, [species], held)

    def import_card(self, person: PersonId, label: str) -> None:
        """Keep one photo of a card that a person imported.

        Args:
            person: The person.
            label: The card's label.
        """
        card = self.files.arrange(Module.MEDIA, "card", {"label": label})[0]
        photo = {"imported_by": person, "file_state": FileState.AVAILABLE}
        medium = self.files.arrange(Module.MEDIA, "media", photo)[0]
        self.files.arrange(Module.MEDIA, "card_medium", {"id": medium, "card": card})

    def start_training_runs(self, person: PersonId, runs: int) -> None:
        """Keep training runs that a person started.

        Args:
            person: The person.
            runs: How many.
        """
        self.files.arrange(Module.MODELS, "training_run", *[{"started_by": person}] * runs)

    def run_backup(self, disk: str, ended_at: dt.datetime) -> None:
        """Keep a backup disk with the end of its last run, as the run leaves it.

        Args:
            disk: The disk's name.
            ended_at: When the run ended.
        """
        if disk in self.disks:
            self.files.remove(Module.MEDIA, "backup_place", self.disks[disk])
        row = {"name": disk, "last_run_at": ended_at}
        self.disks[disk] = self.files.arrange(Module.MEDIA, "backup_place", row)[0]
