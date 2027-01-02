"""What a plan of inference runs reads from Media, the shell and Synchronisation (D-1038)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from pacha.models.errors import ModelSpeedUnknownError
from pacha.models.rules import BYTES_PER_MEGABYTE
from pacha.models.run_ports import HeavyRun, PlanSettings, ScopeMedium
from pacha.models.stored_runs import run_of_task
from pacha.models.timing_store import TimingStore
from pacha.shared_kernel.enumerations import FileState, FolderKind, Hardware, LeftOutReason
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import MediaId, ModelId, PersonId, SequenceId
from pacha.shared_kernel.views import MediaView, OrganisationView, StorageAccountView, TaskView

_RESTRICTED_FOLDERS: Final = frozenset({FolderKind.COORDINATORS_FOLDER, FolderKind.THIRD_FOLDER})
"""The folders whose account PACHA gives no job kit (UC-33 E11, D-955)."""

_LEFT_OUT: Final = {
    FileState.UNVERIFIED: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.UNREADABLE: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.LOST: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.IN_THE_RECYCLE_BIN: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
    FileState.ERASED: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
    # UC-20 E6 leaves a retained file out as it does one in «Papelera», and the reasons that the
    # contract names have none of their own for it (D-956, D-1114).
    FileState.RETAINED: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
}
"""Why no run reads a medium whose file is in a state (row IQ4 of the design page, D-956)."""


def media_that_no_run_reads(
    media: MediaView, sequences: Sequence[SequenceId]
) -> frozenset[MediaId]:
    """Name the media of sequences that the plan lists as left out, so the line sends none of them.

    Args:
        media: Media's view.
        sequences: The sequences.

    Returns:
        Their media in «Papelera», erased, retained, lost, unverified or unreadable (D-956).
    """
    return frozenset(
        found.medium for found in media.media_of_sequences(sequences) if found.state in _LEFT_OUT
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class RunPlanViews:
    """Serves ``PlanViews`` over the read-only views and the timings of this computer.

    Attributes:
        own: Models' own file, which keeps the speeds and names the run of each task.
        organisation: The view of the organisation's settings.
        media: Media's view.
        tasks: The shell's list of background work.
        accounts: The folders that each person's storage account opens.
        time_for_plan: Starts the timing of a detector in a person's name, unless one waits or
            runs.
    """

    own: OwnFile
    organisation: OrganisationView
    media: MediaView
    tasks: TaskView
    accounts: StorageAccountView
    time_for_plan: Callable[[PersonId, ModelId], None]

    def settings(self) -> PlanSettings:
        """Give the hardware of this computer and the organisation's settings of runs.

        The worker runs ONNX Runtime on the processor alone (D-1045).

        Returns:
            The settings.
        """
        return PlanSettings(
            hardware=Hardware.PROCESSOR,
            time_limit=self.organisation.inference_time_limit(),
            frame_stride=self.organisation.inference_frame_stride(),
        )

    def media_of(self, sequences: Sequence[SequenceId]) -> list[ScopeMedium]:
        """List the media of sequences, the left-out ones included.

        Args:
            sequences: The sequences.

        Returns:
            Their media, each with its size in megabytes and, for a clip, its length.
        """
        return [
            ScopeMedium(
                found.medium,
                found.sequence,
                found.size_bytes / BYTES_PER_MEGABYTE,
                _LEFT_OUT.get(found.state),
                found.duration,
            )
            for found in self.media.media_of_sequences(sequences)
        ]

    def estimated_time(self, person: PersonId, detector: ModelId, media: int) -> timedelta:
        """Estimate a detector's time from the speed measured on this computer (D-836).

        Args:
            person: The person who asks, in whose name a missing timing starts.
            detector: The detector.
            media: The number of media.

        Returns:
            The estimate.

        Raises:
            ModelSpeedUnknownError: When this computer never timed the detector (UC-33 main.2).
        """
        speed = TimingStore(self.own).speed_of(detector)
        if speed is None:
            self.time_for_plan(person, detector)
            raise ModelSpeedUnknownError
        return timedelta(minutes=speed * media / 1000)

    def queue_tail(self) -> HeavyRun | None:
        """Give the run that a new run would wait behind.

        Returns:
            The run of the last long task in the shell's queue, or None when a new run would
            start at once (D-255).
        """
        task = self.tasks.last_long_run()
        return None if task is None else run_of_task(self.own.connection, task)

    def opens_restricted_folder(self, member: PersonId) -> bool:
        """Tell whether a person's storage account opens a restricted folder (D-955).

        Args:
            member: The person.

        Returns:
            True when the account opens the coordinators' folder or the third folder, so PACHA
            refuses the person a job kit (UC-33 E11).
        """
        return bool(self.accounts.folders_opened(member) & _RESTRICTED_FOLDERS)
