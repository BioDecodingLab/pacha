"""Media's reactions to Annotation's records: the holds on sequences, and the takes of batches.

A sequence that carries an answer, or that an open batch holds, is never split: a move takes it
whole, and neither a regrouping nor a clock correction cuts it again (D-681, UC-14 V12, E12).
Annotation owns answers and batches, so Media reads them from Annotation's records and notes
each hold in its own file, one row per record (D-1056, D-1057). The following records hold a
sequence:

- An answer, which records the sequence it answers (record_answer, record_sequence_answers).
- A batch membership, which puts a sequence into an annotation batch (accept_partition).
- A held field, which puts a field of a sequence into a review batch (accept_partition).

A batch stays open until it is complete, cancelled or deleted (D-494). The contracts of
cancel_batch, delete_batch and free_unanswered_sequences write a Batch record, and escalate_fields
a HeldField record, but none of these operations is built yet and no contract gives Media a row
for them. Until the tasks that build them add their reaction here, a hold ends only when its
record fails the arrival check.

A take issues an assignment, whose media arrive on the holder's computer and leave it when the
assignment ends (UC-01 main.4). Media notes each take with the computer that signed it.

Two records of other modules hand Media a value to keep in its own file, which only Media writes
(D-1057). The Field register's reference distance sets the distance of a medium once the record
counts (D-1088, UC-13 V7). Annotation's first version of a reference photo names the brought
photo that Media keeps, the file that the expert gave on her computer and, as the record's
author, the expert herself (UC-49 main-create.2).
"""

import json
import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Protocol

import peewee
from pydantic import JsonValue

from pacha.media.domain import SequenceHold
from pacha.media.tables import (
    BroughtPhotoRow,
    CardMediumRow,
    HeldSequenceRow,
    RowRecordRow,
    SetupSequenceRow,
    TakenBatchRow,
)
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

type _HoldOf = Callable[[Mapping[str, JsonValue]], tuple[SequenceHold, JsonValue]]

ANSWER: Final = "Answer"
"""Annotation's record of a person's answer, which changes the answers of its own sequence alone."""

# What each of Annotation's record types holds, and the key of its body that names the batch.
# A new kind of hold is one line here: subscriber.HANDLERS gives every key of this table its
# handler, so nothing else changes (C13 of D-1066).
HOLDS: Final[Mapping[str, _HoldOf]] = MappingProxyType(
    {
        ANSWER: lambda _: (SequenceHold.ANSWERED, None),
        "BatchMembership": lambda body: (SequenceHold.IN_OPEN_BATCH, body.get("batch")),
        "HeldField": lambda body: (SequenceHold.IN_OPEN_BATCH, body.get("review_batch")),
    }
)


def _identifier(value: JsonValue) -> str | None:
    """Read an identifier of a body in its canonical form, or None when it holds none."""
    try:
        return str(uuid.UUID(str(value))) if isinstance(value, str) else None
    except ValueError:
        return None


class SequenceHoldHandler:
    """Notes the hold that one of Annotation's records puts on a sequence.

    Each record gives one row with the record's identifier, so a second handing writes nothing
    (C52 of D-1079). A body that names no sequence gives no row: the arrival check of
    Synchronisation and membership judges the record, and a handler that raised on it would hold
    back every later record of the subscriber.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the hold, or forget it when its record does not count.

        Args:
            record: Annotation's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # A hold counts from its record's first handing, wherever it arrives.
        if record.verdict is Verdict.NOT_COUNTED:
            peewee.ModelDelete(HeldSequenceRow).where(
                HeldSequenceRow.id == str(record.identifier)
            ).execute()
            return
        sequence = _identifier(record.body.get("sequence"))
        if sequence is None:
            return
        hold, batch = HOLDS[record.type](record.body)
        HeldSequenceRow.insert(
            id=str(record.identifier),
            sequence=sequence,
            hold=hold.value,
            batch=_identifier(batch),
        ).on_conflict_ignore().execute()


TAKE: Final = "BatchAssignment"
"""Annotation's record of a take, which issues an assignment of a batch (UC-01 main.3)."""


class TakeHandler:
    """Notes each take with the computer that signed it, so the holder's computer prepares media.

    Annotation decides whether a take counts and when its assignment ends, but its file keeps no
    computer (UC-01 main.4). Media therefore keeps the take's batch, its holder and the key that
    signed it, and asks Annotation at each preparation whether the assignment is still open. A
    second handing writes nothing (C52 of D-1079), and a take that the arrival check marks not
    counted leaves its row.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the take, or forget it when its record does not count.

        Args:
            record: Annotation's record of the take; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # Annotation judges the take's place in the batch; Media only notes it.
        if record.verdict is Verdict.NOT_COUNTED:
            peewee.ModelDelete(TakenBatchRow).where(
                TakenBatchRow.id == str(record.identifier)
            ).execute()
            return
        batch = _identifier(record.body.get("batch"))
        holder = _identifier(record.body.get("holder"))
        if batch is None or holder is None:
            # The arrival check judges a malformed body; a handler that raised on it would hold
            # back every later record of the subscriber.
            return
        TakenBatchRow.insert(
            id=str(record.identifier), batch=batch, holder=holder, computer=str(record.key)
        ).on_conflict_ignore().execute()


REFERENCE_DISTANCE: Final = "ReferenceDistance"
"""The Field register's record of the distance at which a photo was taken (UC-13 V7, D-1088)."""


class ReferenceDistanceHandler:
    """Sets a medium's reference distance once the Field register's record of it counts.

    The Field register serves record_reference_distance and writes the record, and Media writes
    the distance into its own file (D-1088, D-1057). A record that waits for its stamp, or that
    the arrival check refuses, sets nothing. The subscriber hands records in arrival order, so a
    second distance of one photo replaces the first on every computer, and a second handing of a
    record writes the same value (C52 of D-1079, D-1091).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Set the medium's distance when the record counts.

        Args:
            record: The Field register's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The subscriber hands records in arrival order, so the last one wins.
        if record.verdict is not Verdict.COUNTS:
            return
        medium = _identifier(record.body.get("medium"))
        distance = record.body.get("distance_metres")
        if medium is None or not _is_distance(distance):
            # The arrival check judges a malformed body; a handler that raised on it would hold
            # back every later record of the subscriber.
            return
        CardMediumRow.update(reference_distance_metres=distance).where(
            CardMediumRow.id == medium
        ).execute()


def _is_distance(value: JsonValue) -> bool:
    """Tell whether a body's value is a distance in metres above zero (UC-13 V7)."""
    # The record's envelope refuses NaN and infinity in a body (pacha.shared_kernel.records),
    # so a number here is finite.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value > 0


CHANGES_OF_ANSWERS: Final = (ANSWER, "Discard", "LateActsDecision", "RemovalRecord", TAKE)
"""Annotation's records that may change which answers are in force: an answer, its discard, a
coordinator's decision to count late answers, the removal of a track with its answers, and a take
that arrives after its answers and shows that they may not count (UC-10 E23)."""


class CameraSetupReads(Protocol):
    """What Media reads of Annotation's answers on camera setups."""

    def sequences_of_camera_setup(self) -> frozenset[SequenceId]:
        """Name the sequences that an answer in force marks as the setup of a camera."""
        ...

    def is_camera_setup(self, sequence: SequenceId) -> bool:
        """Tell whether an answer in force marks a sequence as the setup of a camera."""
        ...


class CameraSetupHandler:
    """Keeps the sequences that an answer in force marks as the setup of their camera (D-421).

    Annotation judges which answers count, so the handler reads the marks through Annotation's view
    and writes them into Media's own file (D-1056, D-1057). The start subscribes Annotation before
    Media, so the view already holds the record's effect, and a second handing of a record writes
    the same rows (C52 of D-1079).

    A replay hands on a season's answers again, so an answer reads the mark of its own sequence
    alone. Every other record writes the whole list, since it may move several marks: a discard may
    bring back an older answer, whose sequence it does not name.
    """

    def __init__(
        self, own: OwnRows, answers: CameraSetupReads, inner: RecordHandler | None = None
    ) -> None:
        """Keep the module's own file, the view and the handler that reads the record first.

        Args:
            own: The module's own file, inside whose transaction the subscriber calls handle.
            answers: Annotation's view of the answers.
            inner: Media's other handler of the same record type, or None.
        """
        self._own = own
        self._answers = answers
        self._inner = inner

    @property
    def reaction(self) -> str:
        """The name of the rows that the handler derives, with the handler that runs first.

        A change of the first handler thus replays the records, as it does where it runs alone
        (C13 of D-1066).
        """
        name = f"{CameraSetupHandler.__module__}.{CameraSetupHandler.__qualname__}"
        return name if self._inner is None else f"{name}, after {reaction_name(self._inner)}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Hand the record on, then write the marks that it may move once it has arrived.

        Args:
            record: Annotation's record.
            arrival: The record's arrival key, or None while it waits, when it changes no answer
                in force.
        """
        if self._inner is not None:
            self._inner.handle(record, arrival)
        if arrival is None:
            return
        reached = SetupSequenceRow.select()
        if record.type == ANSWER:
            answered = _identifier(record.body.get("sequence"))
            if answered is None:
                # The arrival check judges a malformed body; a handler that raised on it would hold
                # back every later record of the subscriber.
                return
            is_marked = self._answers.is_camera_setup(SequenceId(uuid.UUID(answered)))
            marked = {answered} if is_marked else set()
            reached = reached.where(SetupSequenceRow.sequence == answered)
        else:
            marked = {str(sequence) for sequence in self._answers.sequences_of_camera_setup()}
        kept = {row.sequence for row in reached}
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        SetupSequenceRow.delete().where(SetupSequenceRow.sequence.in_(kept - marked)).execute()
        for sequence in marked - kept:
            SetupSequenceRow.create(sequence=sequence)


REFERENCE_PHOTO: Final = "ReferencePhoto"
"""Annotation's record of a reference photo, whose medium is a brought photo (UC-49, A76)."""

BROUGHT_BY: Final = "brought_by"
"""The key of a kept reference photo's ``row_record`` body that names the expert who gave it."""


class BroughtPhotoHandler:
    """Notes the brought photo that a reference photo names, with the file the expert gave.

    Annotation derives the photo's medium from the photo's own identifier, so every computer
    names the same brought photo (A76). Only the first version of a photo carries the file,
    which Media reads on the computer that signed the record (UC-49 main-create.2). The handler
    keeps that file, the record's author and its key in ``row_record``, so ``LocalCopy.start``
    finds the file and names the expert as the medium's importer (A27). A second handing writes
    nothing (C52 of D-1079), and a first version that the arrival check refuses removes both
    rows.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the brought photo, or forget it when its first record does not count.

        Args:
            record: Annotation's record of the photo; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The photo exists from its first record, wherever that record arrives.
        medium = _identifier(record.body.get("medium"))
        if medium is None or record.superseded_record is not None:
            # A later version of the photo only marks it best or moves it, and keeps its medium.
            return
        if record.verdict is Verdict.NOT_COUNTED:
            peewee.ModelDelete(BroughtPhotoRow).where(BroughtPhotoRow.id == medium).execute()
            peewee.ModelDelete(RowRecordRow).where(
                RowRecordRow.record == str(record.identifier)
            ).execute()
            return
        BroughtPhotoRow.insert(id=medium).on_conflict_ignore().execute()
        file = record.body.get("file")
        if not isinstance(file, str):
            return
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        RowRecordRow.insert(
            record=str(record.identifier),
            record_type=REFERENCE_PHOTO,
            row=medium,
            discarded=False,
            keeps_row=True,
            sequence=None,
            recorded_at=to_column(record.time),
            body=json.dumps({"file": file, BROUGHT_BY: str(record.author)}),
            computer=str(record.key),
        ).on_conflict_ignore().execute()
