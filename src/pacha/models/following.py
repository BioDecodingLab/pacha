"""The filling model follows an animal from a placed box and fills a track between two boxes.

An annotator draws or moves a box, and PACHA follows the animal back and forward until it leaves
the frame; she asks PACHA to fill a stretch, and the filling model refills it between the stretch's
two ends (UC-02 V1.3, V14.2, V14.4). The subscriber of the module marks each box that a person
placed on this computer, and each stretch that fill_stretch emptied, as an order
(pacha.models.follow_records). ``TrackFilling.start_owed`` sends one job sheet for each order to
the models worker, which takes it ahead of any long run (S7 of D-1061). The worker answers on its
own thread, so ``receive`` only queues each result, and ``deliver`` writes the records on the
core's thread, because the outbox, the bus and the module's file serve only that thread (S10 of
D-1061). A run that ends without finishing writes nothing, since a cancelled job is discarded
whole (D-570).

The filled boxes return to Annotation as BoundingBox records of kind filled, signed with this
computer's key in the name of the annotator who placed the box or asked for the stretch, and carry
her answer and assignment, which judge them at their arrival as they judge her own boxes (D-370).
The boxes that an earlier fill left inside the new span end through removal records, so the track
never holds two filled boxes on one frame (UC-02 V1.5). Only her boxes take part: another
annotator's boxes on the same track bound nothing and are never replaced (UC-02 V14.2).
"""

import dataclasses
import datetime as dt
import logging
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.models.follow_records import OrderKind
from pacha.models.following_rules import (
    Course,
    FillPlan,
    MirroredBox,
    placement_plan,
    stretch_plan,
)
from pacha.models.inbox import Inbox
from pacha.models.owed_work import TakenMarks, WaitCause, WaitLog
from pacha.models.ports import FillingModelPort, Outbox, RunnableModel, WorkerPort
from pacha.models.worker_messages import (
    Filled,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    KnownBox,
    SheetFrame,
    is_clip,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    ComputerKeyId,
    MediaId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.paths import joined
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock

_LOG: Final = logging.getLogger(__name__)

FOLLOW_LOWEST_SCORE: Final = 0.3
"""The lowest score at which the filling model's box counts as the animal found again.

The design gives no figure, so the code takes 0.3 until the release measures the filling model.
Row W17 of the design page records the choice (UC-02 V1.3).
"""

RECORD_VERSION: Final = 1
"""The version of the records that this module writes for Annotation's types (D-1093)."""

_MICROSECOND: Final = dt.timedelta(microseconds=1)


@dataclasses.dataclass(frozen=True, slots=True)
class FollowingPorts:
    """The services that the filling model's line uses (C12 of D-1066).

    Attributes:
        outbox: The outbox of Synchronisation and membership, which hands records to the bus.
        clock: The trusted clock, which dates each record (D-371).
        key: Gives this computer's key in force, by its full fingerprint. The line outlives a
            change of the key, so it reads the key at each record (D-580).
        worker: The models worker (D-1058).
        filling: The filling model's files, which a release ships (D-469).
        media_store: The folder of Media's local store, which holds one folder per card (TC-11).
    """

    outbox: Outbox
    clock: TrustedClock
    key: Callable[[], ComputerKeyId]
    worker: WorkerPort
    filling: FillingModelPort
    media_store: Path


type _End = tuple[MediaId, int | None]
"""One end of a stretch: its medium and the microseconds into a clip, or None for a photo."""


@dataclasses.dataclass(frozen=True, slots=True)
class _Owed:
    """One row of ``fill_owed``: a placed box, or a stretch with its two ends.

    Attributes:
        id: The record that made the order: the placed box's, or the StretchRefill's.
        kind: Whether a box she placed or a stretch she marked made the order.
        sequence: The sequence of the track.
        track: The track.
        author: The annotator whose boxes the job reads and whose name it signs.
        box: The placed box, for a placement.
        ends: The two ends of the stretch, for a stretch.
    """

    id: RecordId
    kind: OrderKind
    sequence: SequenceId
    track: TrackId
    author: PersonId
    box: RecordId | None
    ends: tuple[_End, _End] | None

    @classmethod
    def read(cls, row: Sequence[object]) -> "_Owed":
        """Read a row of ``fill_owed``, selected in the order of its columns."""
        identifier, kind, sequence, track, author, box, *frames = row
        first_medium, first_instant, last_medium, last_instant = frames
        # A stretch's row holds both ends or none, since the handler writes them together.
        ends = None
        if first_medium is not None:
            ends = (
                (MediaId(uuid.UUID(str(first_medium))), _microseconds(first_instant)),
                (MediaId(uuid.UUID(str(last_medium))), _microseconds(last_instant)),
            )
        return cls(
            id=RecordId(uuid.UUID(str(identifier))),
            kind=OrderKind(str(kind)),
            sequence=SequenceId(uuid.UUID(str(sequence))),
            track=TrackId(uuid.UUID(str(track))),
            author=PersonId(uuid.UUID(str(author))),
            box=None if box is None else RecordId(uuid.UUID(str(box))),
            ends=ends,
        )


@dataclasses.dataclass(slots=True)
class _Order:
    """One job in flight: its plan, where each path leads and what the worker has sent."""

    owed: _Owed
    plan: FillPlan
    course: Course
    media: Mapping[Path, MediaId]
    replan: Callable[[], FillPlan | None]
    filled: list[Filled] = dataclasses.field(default_factory=list)


class TrackFilling:
    """Sends the filling model's jobs and turns its results into records (UC-02 V1, V14).

    Every method except ``receive`` runs on the core's thread. PACHA's start calls ``start_owed``
    once each operation of the local API returns, and ``deliver`` whenever results wait (S9 of
    D-1061). The worker's receiver must hand every result to the line of its subject: the lines
    of the module ignore the subjects of the others.
    """

    def __init__(self, own: OwnFile, ports: FollowingPorts) -> None:
        """Keep the module's file and the services.

        Args:
            own: The module's own file, open for writing.
            ports: The services that the jobs use.
        """
        self._own = own
        self._ports = ports
        self._inbox = Inbox()
        self._orders: dict[str, _Order] = {}
        self._taken = TakenMarks[RecordId](self._mark_taken)
        self._waits = WaitLog[WaitCause](_LOG)

    def receive(self, message: FromWorker) -> None:
        """Queue one result of the worker; safe to call from the worker's thread.

        Args:
            message: The result.
        """
        self._inbox.put(message)

    def start_owed(self) -> int:
        """Send one job for each placed box or stretch that this computer owes the model.

        Each order is taken once its sheet went out, and an order whose mark the file refuses sends
        no second job, which could draw again a box that she deleted since (UC-02 V14.4). With no
        filling model on this computer, or when the box no longer counts, the order is taken with
        no job (UC-02 V1.3). A model whose files cannot be read, or a worker whose program cannot
        start, leaves the orders owed, so a look after the repair starts them (FF8).

        Returns:
            The jobs sent.
        """
        self._taken.repeat_refused()
        owed = [
            _Owed.read(row)
            for row in self._own.connection.execute(
                "SELECT id, kind, sequence, track, author, box, first_medium, first_instant,"
                " last_medium, last_instant FROM fill_owed WHERE taken = 0 ORDER BY rowid"
            ).fetchall()
        ]
        if not owed:
            return 0
        try:
            model = self._ports.filling.filling_model()
        except (FileNotFoundError, ValueError) as error:
            # A damaged or half-copied folder of the filling model must not stop PACHA's start at
            # each call, so the line tells the log once and leaves the orders owed (FF8).
            self._waits.waits(
                WaitCause.MODEL_FILES,
                logging.WARNING,
                "The filling model's files cannot be read: %s",
                error,
            )
            return 0
        self._waits.ended(WaitCause.MODEL_FILES)
        sent = 0
        for each in owed:
            try:
                sent += model is not None and self._send(model, each)
            except OSError as problem:
                # A virus scanner may take the worker's program away while PACHA is open (UC-33 E3).
                self._waits.waits(
                    WaitCause.WORKER,
                    logging.WARNING,
                    "The boxes wait for the models worker: %s",
                    type(problem).__name__,
                )
                return sent
            self._taken.take([each.id])
        self._waits.ended(WaitCause.WORKER)
        return sent

    def _mark_taken(self, orders: Collection[RecordId]) -> None:
        with self._own.transaction() as connection:
            connection.executemany(
                "UPDATE fill_owed SET taken = 1 WHERE id = ?", [(str(order),) for order in orders]
            )

    def deliver(self) -> None:
        """Turn each queued result into a box, and each end of a finished job into records."""
        for message in self._inbox.drain():
            order = self._orders.get(message.subject)
            # Results of other subjects belong to the other lines of the module.
            if order is None:
                continue
            if isinstance(message, Filled):
                order.filled.append(message)
            elif message.message == "ended":
                del self._orders[message.subject]
                if message.outcome is JobOutcome.FINISHED:
                    self._write(order)

    def _send(self, model: RunnableModel, owed: _Owed) -> bool:
        course, paths = self._course(owed.sequence)
        plan = self._plan(course, owed)
        if plan is None:
            return False
        subject = str(uuid.uuid4())
        known = [
            KnownBox(
                SheetFrame(paths[each.medium], _instant(each.instant)), each.box, follow=follow
            )
            for each, follow in zip(plan.known, _follows(plan), strict=True)
        ]
        sheet = JobSheet.create(
            JobKind.FILL_TRACK,
            subject,
            list(model.weights),
            [paths[medium] for medium in course.media],
            dataclasses.replace(model.settings, lowest_score=FOLLOW_LOWEST_SCORE),
        ).with_known(known)
        # This thread also delivers the results, so none reaches the line before the order's entry.
        self._ports.worker.submit(sheet)
        self._orders[subject] = _Order(
            owed,
            plan,
            course,
            {path: medium for medium, path in paths.items()},
            lambda: self._plan(course, owed),
        )
        return True

    def _course(self, sequence: SequenceId) -> tuple[Course, dict[MediaId, Path]]:
        """Give the sequence's media that this computer holds, in the order of their paths."""
        rows = self._own.connection.execute(
            "SELECT id, store_path FROM imported_medium WHERE sequence = ? ORDER BY store_path",
            (str(sequence),),
        ).fetchall()
        paths = {
            MediaId(uuid.UUID(str(medium))): joined(self._ports.media_store, str(store_path))
            for medium, store_path in rows
        }
        # A cancelled import removes the copies it took back, so only the media whose copy stays
        # in the store are sent (UC-14 V15).
        held = {medium: path for medium, path in paths.items() if path.is_file()}
        return Course(tuple(held), frozenset(m for m, path in held.items() if is_clip(path))), held

    def _boxes(self, track: TrackId) -> list[MirroredBox]:
        """Give the boxes of a track, of every annotator, that no removal and no move hides.

        The rules of the plan keep the boxes of the annotator whose order it is (UC-02 V14.2).
        """
        rows = self._own.connection.execute(
            "SELECT record, medium, instant, x, y, width, height, kind, score, observation,"
            " assignment, author, recorded_at FROM track_box WHERE track = ?"
            " AND record NOT IN (SELECT box FROM removed_box)",
            (str(track),),
        ).fetchall()
        return [
            MirroredBox(
                record=RecordId(uuid.UUID(str(record))),
                medium=MediaId(uuid.UUID(str(medium))),
                instant=None if instant is None else int(instant),
                box=Box(
                    bbox_x=float(x),
                    bbox_y=float(y),
                    bbox_width=float(width),
                    bbox_height=float(height),
                ),
                kind=BoxKind(str(kind)),
                score=None if score is None else float(score),
                observation=ObservationId(uuid.UUID(str(observation))),
                assignment=AssignmentId(uuid.UUID(str(assignment))),
                author=PersonId(uuid.UUID(str(author))),
                recorded_at=dt.datetime.fromisoformat(str(recorded_at)),
            )
            for (
                record,
                medium,
                instant,
                x,
                y,
                width,
                height,
                kind,
                score,
                observation,
                assignment,
                author,
                recorded_at,
            ) in rows
        ]

    def _plan(self, course: Course, owed: _Owed) -> FillPlan | None:
        boxes = self._boxes(owed.track)
        if owed.kind is OrderKind.PLACEMENT:
            return None if owed.box is None else placement_plan(course, boxes, owed.box)
        return None if owed.ends is None else stretch_plan(course, boxes, owed.ends, owed.author)

    def _write(self, order: _Order) -> None:
        """Write the new filled boxes and the removals of the boxes that they replace.

        The track may have changed while the job ran: the box may have moved or gone, or a new
        known box may bound the span. A box that is gone leaves nothing to write. When the span
        differs from the job's, the job followed the old bounds and may have missed a side, so the
        order is owed again and the next start plans it against the track as it stands (UC-02
        V1.3, V14.1).
        """
        plan = order.replan()
        if plan is None:
            return
        if plan.span != order.plan.span:
            self._taken.owe_again(order.owed.id)
            with self._own.transaction() as connection:
                connection.execute(
                    "UPDATE fill_owed SET taken = 0 WHERE id = ?", (str(order.owed.id),)
                )
            return
        author = order.owed.author
        records = [
            self._record(
                "RemovalRecord", author, {"removed": str(each.record), "removes": "BoundingBox"}
            )
            for each in plan.replaced
        ]
        for found in order.filled:
            medium = order.media[found.medium]
            instant = None if found.instant is None else found.instant // _MICROSECOND
            records.append(
                self._record("BoundingBox", author, _body(order.owed, plan, found, medium, instant))
            )
        if records:
            self._ports.outbox.append(*records)

    def _record(self, record_type: str, author: PersonId, body: dict[str, JsonValue]) -> Record:
        return make_record(
            self._ports.clock,
            record_type=record_type,
            author=author,
            version=RECORD_VERSION,
            key=self._ports.key(),
            body=body,
        )


def _follows(plan: FillPlan) -> list[bool]:
    """Say, for each known box of a plan, whether the model follows the animal outward from it."""
    flags = [False] * len(plan.known)
    flags[0] = plan.follow_before
    # A plan of one known box has no bound on either side (FF3), so both flags are true and the
    # last assignment leaves the first one's value as it was.
    flags[-1] = plan.follow_after
    return flags


def _instant(microseconds: int | None) -> dt.timedelta | None:
    return None if microseconds is None else dt.timedelta(microseconds=microseconds)


def _microseconds(column: object) -> int | None:
    return None if column is None else int(str(column))


def _body(
    owed: _Owed, plan: FillPlan, found: Filled, medium: MediaId, instant: int | None
) -> dict[str, JsonValue]:
    """Write a filled box as the body of its record, with the keys of a placed box's body.

    The box takes the answer and the assignment of the box that bounds the job, and the author
    who gave the order, so the assignment judges it at its arrival as it judges hers (D-370).
    """
    box = found.box
    return {
        "sequence": str(owed.sequence),
        "track": str(owed.track),
        "observation": str(plan.anchor.observation),
        "author": str(owed.author),
        "assignment": str(plan.anchor.assignment),
        "medium": str(medium),
        "box": [box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height],
        "kind": BoxKind.FILLED.value,
        "score": found.score,
        "instant": instant,
        "moved_from": None,
    }
