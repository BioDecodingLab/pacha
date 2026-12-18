"""The detector checks each new reference photo of an individual for a person (UC-49 main-create.2).

An expert gives a reference photo from outside PACHA when she creates an individual or updates one.
Media keeps the photo without its metadata, and this module runs the current detector on the file
that she gave, on the computer that holds it. A photo that shows a person gets the mark not public,
so no package meant for publication carries it, and only a coordinator's signed lift removes the
mark (D-966). The module's subscriber marks each such photo as owed
(pacha.models.follow_records); ``ReferencePhotoChecks.start_owed`` sends one job sheet for each to
the models worker, which takes it ahead of any long run (S7 of D-1061), and ``deliver`` writes the
mark on the core's thread, since only that thread may use the outbox (S10 of D-1061).

The contract names a person alone, so a vehicle in a reference photo marks nothing. The mark's
record names no answer, since the detector's check of a photo brought from outside sets it and no
answer did (A61, UC-49 main-create.2).
"""

import dataclasses
import logging
import uuid
from pathlib import Path
from typing import Final

from pacha.models.inbox import Inbox
from pacha.models.ports import ModelFilesPort, Outbox, WorkerPort
from pacha.models.runs import lowest_score_for
from pacha.models.store import ModelStore
from pacha.models.worker_messages import (
    Detected,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.services import TrustedClock

_LOG: Final = logging.getLogger(__name__)

PERSON: Final = "person"
"""The category of a detector that names a person, as MegaDetector names it."""

RECORD_VERSION: Final = 1
"""The version of the NotPublicMark record that this module writes for Annotation (D-1093)."""


@dataclasses.dataclass(frozen=True, slots=True)
class PhotoPorts:
    """The services that the check of a reference photo uses (C12 of D-1066).

    Attributes:
        outbox: The outbox of Synchronisation and membership, which hands records to the bus.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint (D-580).
        worker: The models worker (D-1058).
        model_files: The weights, settings and categories of each stored model.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    worker: WorkerPort
    model_files: ModelFilesPort


@dataclasses.dataclass(slots=True)
class _Check:
    """One photo in flight: whose it is, which medium Media keeps, and what the detector found."""

    author: PersonId
    medium: MediaId
    categories: tuple[str, ...]
    threshold: float
    person: bool = False


class ReferencePhotoChecks:
    """Sends the detector's jobs for reference photos and marks the photos that show a person.

    Every method except ``receive`` runs on the core's thread. PACHA's start calls ``start_owed``
    once each operation of the local API returns, and ``deliver`` whenever results wait (S9 of
    D-1061).
    """

    def __init__(self, own: OwnFile, ports: PhotoPorts) -> None:
        """Keep the module's file and the services.

        Args:
            own: The module's own file, open for writing.
            ports: The services that the jobs use.
        """
        self._own = own
        self._store = ModelStore(own)
        self._ports = ports
        self._inbox = Inbox()
        self._checks: dict[str, _Check] = {}
        self._weights_missing = False

    def receive(self, message: FromWorker) -> None:
        """Queue one result of the worker; safe to call from the worker's thread.

        Args:
            message: The result.
        """
        self._inbox.put(message)

    def start_owed(self) -> int:
        """Send one job for each reference photo that this computer's expert gave and no job took.

        Each photo is taken before its sheet goes out, so a cut between the two checks it never
        twice. With no current detector, the photos are taken with no job, as the run after an
        import takes its sequences, so a later choice of model checks none of them (UC-14 main.4).
        While the detector's weights have not reached this computer, the photos stay owed, so a
        photo that shows a person still gets its mark once they arrive (D-966).

        Returns:
            The jobs sent.
        """
        rows = self._own.connection.execute(
            "SELECT record, author, medium, file FROM photo_owed WHERE taken = 0 ORDER BY rowid"
        ).fetchall()
        if not rows:
            return 0
        facts = self._store.current_detector()
        try:
            detector = (
                None if facts is None else (facts, self._ports.model_files.runnable(facts.id))
            )
        except FileNotFoundError:
            # The cloud store's copy of the weights may not have arrived yet, which the port names
            # as a normal case, so the line waits and tells the log once (D-966).
            if not self._weights_missing:
                _LOG.info("The current detector's weights are not on this computer yet.")
            self._weights_missing = True
            return 0
        self._weights_missing = False
        with self._own.transaction() as connection:
            connection.executemany(
                "UPDATE photo_owed SET taken = 1 WHERE record = ?", [(str(row[0]),) for row in rows]
            )
        if detector is None:
            return 0
        facts, model = detector
        # The expert's detection threshold decides what counts as a person; the worker returns the
        # boxes down to the lower of the threshold and the model's own floor (D-965, D-130).
        floor = lowest_score_for(model.settings.lowest_score, facts.detection_threshold)
        threshold = floor if facts.detection_threshold is None else facts.detection_threshold
        for _, author, medium, file in rows:
            subject = str(uuid.uuid4())
            self._checks[subject] = _Check(
                PersonId(uuid.UUID(str(author))),
                MediaId(uuid.UUID(str(medium))),
                model.categories,
                threshold,
            )
            self._ports.worker.submit(
                JobSheet.create(
                    JobKind.CHECK_PHOTO,
                    subject,
                    list(model.weights),
                    [Path(str(file))],
                    dataclasses.replace(model.settings, lowest_score=floor),
                )
            )
        return len(rows)

    def deliver(self) -> None:
        """Turn each queued result into a finding, and the end of a finished job into a mark."""
        for message in self._inbox.drain():
            check = self._checks.get(message.subject)
            # Results of other subjects belong to the other lines of the module.
            if check is None:
                continue
            if isinstance(message, Detected):
                # A sheet holds one photo, so its one result decides (UC-49 main-create.2).
                check.person = any(
                    check.categories[each.category] == PERSON and each.score >= check.threshold
                    for each in message.boxes
                )
            elif message.message == "ended":
                del self._checks[message.subject]
                if message.outcome is JobOutcome.FINISHED and check.person:
                    self._mark(check)

    def _mark(self, check: _Check) -> None:
        """Write the mark not public on the brought photo, signed in the expert's name.

        No answer set the mark, so its record names none (A61, UC-49 main-create.2).
        """
        self._ports.outbox.append(
            make_record(
                self._ports.clock,
                record_type="NotPublicMark",
                version=RECORD_VERSION,
                author=check.author,
                key=self._ports.key,
                body={"medium": str(check.medium), "set_by": None},
            )
        )
