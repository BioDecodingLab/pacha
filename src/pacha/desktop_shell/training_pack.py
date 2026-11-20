"""The download of PyTorch's training pack, run as background work of the shell (D-1096).

A computer that trains needs the pack, which arrives signed and only to computers that train
(S5 of D-1061). The run reaction lists the download as soon as a run needs it, and PACHA's start
calls ``TrainingPackDownload.download`` outside the subscriber, on the thread that opened the
shell's file, since a download takes minutes and a handler must not wait (pacha.shared_kernel.bus).
Models and datasets reads the download's state: its run starts once the download is Finished,
and it ends Failed with the stop reason TrainingPackNotDownloaded once the download is Failed.
"""

from enum import StrEnum
from typing import Final

from pacha.desktop_shell import store
from pacha.desktop_shell.errors import TrainingPackUnavailableError
from pacha.desktop_shell.ports import TrainingPackSource
from pacha.desktop_shell.runs import PACK_DOWNLOAD
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.work import BackgroundWork

# A download listed Running has not ended; one that shows Stopping still owes its stop.
_TO_DO: Final = frozenset({TaskState.RUNNING, TaskState.STOPPING})


class PackFailure(StrEnum):
    """Why the pack's download failed, as its task's failure names it for the window."""

    NOT_DOWNLOADED = "NotDownloaded"
    SIGNATURE_INVALID = "SignatureInvalid"


class TrainingPackDownload:
    """Downloads the listed training pack, checks its signature and installs it.

    The shell installs only a pack whose signature checks, so a pack altered on the way never
    reaches the models worker (S5 of D-1061; C50 of D-1075).
    """

    def __init__(self, own: OwnFile, work: BackgroundWork, source: TrainingPackSource) -> None:
        """Download through the source, and report through the shell's own work.

        Args:
            own: The shell's own file, where the run reaction listed the download.
            work: The shell's side of the kernel's background work, which resumes the task.
            source: Where the pack comes from.
        """
        self._own = own
        self._work = work
        self._source = source

    def download(self) -> TaskState | None:
        """Download the pack if the list holds a download that has not ended.

        Returns:
            The state the download ended in, or None when no download waited.
        """
        listed = store.find_task(self._own.connection, PACK_DOWNLOAD)
        if listed is None or listed.state not in _TO_DO:
            return None
        progress = self._work.resume(PACK_DOWNLOAD)
        try:
            pack = self._source.fetch(progress)
        except TrainingPackUnavailableError:
            progress.fail(PackFailure.NOT_DOWNLOADED.value)
            return TaskState.FAILED
        if pack is None:
            progress.stopped()
            return TaskState.CANCELLED
        if not self._source.signature_holds(pack):
            progress.fail(PackFailure.SIGNATURE_INVALID.value)
            return TaskState.FAILED
        self._source.install(pack)
        progress.finish()
        return TaskState.FINISHED
