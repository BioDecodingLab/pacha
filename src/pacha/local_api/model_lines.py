"""The one models worker of the running core, and the three lines that send it jobs.

Models and datasets sends work to the worker from three places, each called a line: the runs over
imported cards (``CardClassifications``), the boxes that the filling model follows
(``TrackFilling``) and the check of an individual's reference photos (``ReferencePhotoChecks``).
The core composes its services again whenever this computer's key changes, while the queue of runs
lives in memory. The worker and the lines are therefore made once and outlive each composition, as
the parts of a release do (D-1114).

``ModelLines`` holds the four parts, hands each result of the worker to the three lines and starts
the work that they owe. ``model_lines`` makes them over the core's files.
"""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Final, Protocol

from pacha.local_api.core_thread import ThreadsApart, log_failure
from pacha.local_api.key_in_force import NO_COMPUTER_KEY, KeyRead, clock_of_others
from pacha.local_api.media_views import media_view
from pacha.local_api.run_plan_views import media_that_no_run_reads
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.models.adapters import Receiver, WorkerProcess
from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.following import FollowingPorts, TrackFilling
from pacha.models.local_models import MODELS_FOLDER, LocalFillingModel, LocalModelFiles
from pacha.models.ports import Outbox, WorkerPort
from pacha.models.reference_photos import PhotoPorts, ReferencePhotoChecks
from pacha.models.run_fields import AnnotationRunFields
from pacha.models.run_ports import InferenceLine, LineProgress
from pacha.models.worker_messages import FromWorker
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import MarkedTime, TrustedClock
from pacha.shared_kernel.views import ComputerView, OrganisationView, OwnerFile
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.ports import SecretStoreError, TimeSourceError

RUN_JOURNALS_FOLDER: Final = "run-journals"
"""The folder of the data folder that holds the journal of each run at work (QA-4, D-577)."""


class WorkerLine(Protocol):
    """One line of Models and datasets that sends the worker jobs and takes back its results."""

    def receive(self, message: FromWorker) -> None:
        """Queue one result, on the worker's thread."""

    def start_owed(self) -> object:
        """Send the jobs that the line owes, on the core's thread."""

    def deliver(self) -> None:
        """Turn the queued results of the line's own jobs into records, on the core's thread."""


class RunLine(WorkerLine, InferenceLine, LineProgress, Protocol):
    """The line of the inference runs, which the operations of UC-33 and the reports reach too."""


class LastingWorker(WorkerPort, Protocol):
    """The models worker as the core keeps it until it closes."""

    def close(self) -> None:
        """Stop the worker for good, and end whatever waits for one of its results."""


@dataclass(frozen=True, slots=True)
class Lines:
    """The three lines that share the worker.

    Attributes:
        runs: The inference runs of this computer (D-833, UC-33).
        filling: The boxes that the filling model follows (UC-02 V1, V14).
        photos: The check of each new reference photo for a person (UC-49 main-create.2).
    """

    runs: RunLine
    filling: WorkerLine
    photos: WorkerLine

    @property
    def all(self) -> tuple[WorkerLine, ...]:
        """The three lines, the runs first."""
        return (self.runs, self.filling, self.photos)


class SigningInForce:
    """The key and the trusted time for the next record of a line, which follow the composition.

    A module's service receives its key and its clock when the core composes it. The lines
    outlive the compositions, so they ask this object at each record (D-580, D-371).
    """

    def __init__(self, clock: TrustedClock) -> None:
        """Begin with no key, as a computer of no organisation holds none.

        Args:
            clock: The running core's trusted clock.
        """
        self._trusted = clock
        self._read: KeyRead = None

    def follow(self, key: KeyRead) -> None:
        """Take over the key that the core read for its newest composition.

        Args:
            key: The key, None on a computer without one, or why it is unread.
        """
        self._read = key

    def key(self) -> ComputerKeyId:
        """Give this computer's key.

        Returns:
            The key in force, or ``NO_COMPUTER_KEY``, which no record takes.
        """
        return self._read if isinstance(self._read, str) else NO_COMPUTER_KEY

    def now(self) -> dt.datetime:
        """Give the trusted time, which the clock refuses while the core holds no key.

        Returns:
            The time.
        """
        return clock_of_others(self._read, self._trusted).now()

    def marked_now(self) -> MarkedTime:
        """Give the trusted time with the mark of its source, under the rule of ``now``.

        Returns:
            The time and its mark.
        """
        return clock_of_others(self._read, self._trusted).marked_now()

    def can_sign(self) -> bool:
        """Tell whether a line could sign and date a record now.

        Returns:
            False before this computer holds a key, while its secure store is silent, and while
            no source has stated the time.
        """
        try:
            self.now()
        except (SecretStoreError, TimeSourceError):
            return False
        return True


class ModelLines:
    """Holds the worker and its three lines for the core's whole life (D-1114).

    Only the core turns results into records, on its own thread, so ``receive`` queues what the
    worker sends and asks that thread for ``deliver`` (S10 of D-1061). The core calls
    ``start_owed`` when PACHA opens, after each exchange and after each call of the window.
    """

    def __init__(
        self,
        lines: Callable[[WorkerPort, SigningInForce], Lines],
        apart: ThreadsApart,
        clock: TrustedClock,
        worker: Callable[[Receiver], LastingWorker] = WorkerProcess,
    ) -> None:
        """Make the worker, whose process starts with the first job, and the lines over it.

        Args:
            lines: Makes the lines over the worker and what their records take.
            apart: Brings each step of the worker's thread to the core's thread (D-1059).
            clock: The running core's trusted clock.
            worker: Makes the worker over the receiver of its results.
        """
        self.signing: Final = SigningInForce(clock)
        """The key and the clock of the lines, which the core moves on at each composition."""
        self._apart = apart
        self._worker = worker(self.receive)
        self._lines = lines(self._worker, self.signing)

    @property
    def runs(self) -> RunLine:
        """The line of the inference runs, which the service of Models and datasets uses."""
        return self._lines.runs

    @property
    def worker(self) -> WorkerPort:
        """The core's one models worker."""
        return self._worker

    def receive(self, message: FromWorker) -> None:
        """Hand one result to every line, then ask the core's thread to deliver it.

        Each line keeps the results of its own jobs and ignores the others, so no table says
        whose job a result belongs to. The worker's thread calls this method.

        Args:
            message: The result.
        """
        for line in self._lines.all:
            line.receive(message)
        self._apart.hand_back(self.deliver)

    def deliver(self) -> None:
        """Let each line turn its waiting results into records.

        One failed line must not keep the others from their results, so each failure becomes one
        line of the log (C15 of D-1066).
        """
        for line in self._lines.all:
            log_failure(f"the results of {type(line).__name__}", line.deliver)

    def start_owed(self) -> None:
        """Let each line start the work that it owes, whatever happens to the other lines.

        A computer that can sign no record starts nothing. A look follows every call of the
        window, so a refusal in the log each time would push the refused acts out of it (QA-5).
        """
        if not self.signing.can_sign():
            return
        for line in self._lines.all:
            log_failure(f"the owed work of {type(line).__name__}", line.start_owed)

    def close(self) -> None:
        """Stop the worker, whose job in hand ends unrecorded.

        The core closes the lines before the threads apart, so a timing that waits for the worker
        ends at once and holds no thread. The results of the close are dropped with the other
        steps of ``ThreadsApart``, and the next opening finds the run at work Running (UC-33
        E10).
        """
        self._worker.close()


@dataclass(frozen=True, slots=True)
class LineParts:
    """What the lines take from the core's start.

    Attributes:
        own: The file of Models and datasets, open for writing (D-1057).
        outbox: The outbox, which hands each record to the bus (D-577, D-1056).
        work: The list of background work, where each run shows as a task (D-1059).
        folder: PACHA's data folder, which holds the models, the media and the run journals.
        clock: The running core's trusted clock (D-371).
        apart: Brings each step of the worker's thread to the core's thread.
    """

    own: OwnFile
    outbox: Outbox
    work: BackgroundWork
    folder: Path
    clock: TrustedClock
    apart: ThreadsApart


def model_lines(parts: LineParts) -> ModelLines:
    """Make the worker and the three lines over the core's files.

    Args:
        parts: What the lines take from the core's start.

    Returns:
        The worker and the lines, which the core shares among its compositions.
    """
    models = parts.folder / MODELS_FOLDER
    media = parts.folder / MEDIA_STORE_FOLDER
    # Synchronisation registers each computer's key with its person, so the runs that a restart
    # takes up are signed by the person whom its view gives (D-1057; UC-33 E10).
    synchronisation = OwnerFile.of(parts.folder, Module.SYNCHRONISATION)
    computers = ComputerView(synchronisation)
    organisation = OrganisationView(synchronisation)

    def lines(worker: WorkerPort, signing: SigningInForce) -> Lines:
        files = LocalModelFiles(models)
        runs = ClassificationPorts(
            outbox=parts.outbox,
            clock=signing,
            key=signing.key,
            person_of=computers.person_of,
            work=parts.work,
            worker=worker,
            model_files=files,
            media_store=media,
            left_out=partial(media_that_no_run_reads, media_view(parts.folder)),
            journals=parts.folder / RUN_JOURNALS_FOLDER,
            fields=AnnotationRunFields.in_folder(parts.folder),
            frame_stride=organisation.inference_frame_stride,
        )
        filling = FollowingPorts(
            outbox=parts.outbox,
            clock=signing,
            key=signing.key,
            worker=worker,
            filling=LocalFillingModel(models),
            media_store=media,
        )
        photos = PhotoPorts(
            outbox=parts.outbox, clock=signing, key=signing.key, worker=worker, model_files=files
        )
        return Lines(
            CardClassifications(parts.own, runs),
            TrackFilling(parts.own, filling),
            ReferencePhotoChecks(parts.own, photos),
        )

    return ModelLines(lines, parts.apart, parts.clock)
