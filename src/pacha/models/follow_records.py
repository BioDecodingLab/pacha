"""The handlers of the records that start the filling model and the check of a reference photo.

Models and datasets never reads Annotation's file (D-1057), so it keeps its own mirror of what the
filling model needs from Annotation's records (D-1056):

- ``BoxMirrored`` keeps each BoundingBox record as a row of ``track_box``. A box that a person
  placed on this computer, while its record still waits, owes a following of the animal from it
  (UC-02 V1.3, V14.2). A box that another computer made, or that a give or a join moved to
  another animal, owes nothing, since PACHA fills no gap by itself (UC-02 V7.4, V14.4).
- ``BoxRemovalMirrored`` hides the boxes that a removal ends.
- ``StretchRefilled`` owes a refill of the stretch that a StretchRefill record names, which only
  fill_stretch writes, so delete_boxes fills no gap (UC-02 V14.4). A stretch with none of her
  boxes inside writes no removal and still writes this record (UC-02 V14.4).
- ``ReferencePhotoGiven`` keeps the file that an expert gave on this computer as owed the check
  for a person (UC-49 main-create.2, D-966).

A record that the arrival check refused leaves no row of its own. Each handler leaves the same
rows after a second handing, and the owed rows keep their ``taken`` mark, so a restart that hands
the waiting records again starts no second job (C52 of D-1079).
"""

import contextlib
import json
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    IndividualId,
    MediaId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey


class OrderKind(StrEnum):
    """What an order of the filling model asks for, as ``fill_owed.kind`` keeps it (UC-02 V14)."""

    PLACEMENT = "placement"
    """A box that a person placed: the model follows the animal from it."""

    STRETCH = "stretch"
    """A stretch that fill_stretch emptied: the model refills it between its two ends."""


class _Reading(BaseModel):
    """The keys of another record's body that a handler needs; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _BoxReading(_Reading):
    sequence: SequenceId
    track: TrackId
    observation: ObservationId
    assignment: AssignmentId
    author: PersonId
    medium: MediaId
    instant: int | None
    kind: BoxKind
    box: tuple[float, float, float, float]
    score: float | None


class _FrameReading(_Reading):
    medium: MediaId
    instant: int | None


class _RefillReading(_Reading):
    sequence: SequenceId
    track: TrackId
    first: _FrameReading
    last: _FrameReading


class _RemovalReading(_Reading):
    removed: str
    removes: str


class _PhotoReading(_Reading):
    individual: IndividualId
    medium: MediaId
    file: str | None = None


def _read[B: BaseModel](reading: type[B], record: Record) -> B | None:
    """Read the keys that a handler needs from a record's body, or None when it lacks them."""
    with contextlib.suppress(ValidationError):
        return reading.model_validate_json(json.dumps(record.body))
    return None


class BoxMirrored:
    """Keeps a box record as a row of ``track_box``, and owes a following for a placed box."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the box's row, hide the version a move replaces, and owe the placed box's job.

        Args:
            record: A BoundingBox record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        connection = self._own.connection
        version = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            # The refused box leaves with its order, and a version that it moved shows again
            # (D-370).
            for statement in (
                "DELETE FROM track_box WHERE record = ?",
                "DELETE FROM removed_box WHERE record = ?",
                "DELETE FROM fill_owed WHERE id = ?",
            ):
                connection.execute(statement, (version,))
            return
        body = _read(_BoxReading, record)
        if body is None:
            return
        x, y, width, height = body.box
        connection.execute(
            "INSERT OR REPLACE INTO track_box (record, sequence, track, observation, assignment,"
            " author, medium, instant, x, y, width, height, kind, score, recorded_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                version,
                to_column(body.sequence),
                to_column(body.track),
                to_column(body.observation),
                to_column(body.assignment),
                to_column(body.author),
                to_column(body.medium),
                body.instant,
                x,
                y,
                width,
                height,
                body.kind.value,
                body.score,
                to_column(record.time),
            ),
        )
        if record.superseded_record is not None:
            # A move to another animal replaces a version, which stays hidden while the move
            # waits or counts, as Annotation hides it (UC-02 V7.4).
            connection.execute(
                "INSERT OR IGNORE INTO removed_box (record, box) VALUES (?, ?)",
                (version, str(record.superseded_record)),
            )
        elif arrival is None and body.kind is BoxKind.PLACED:
            connection.execute(
                "INSERT OR IGNORE INTO fill_owed (id, kind, sequence, track, author, box, taken)"
                " VALUES (?, ?, ?, ?, ?, ?, 0)",
                (
                    version,
                    OrderKind.PLACEMENT.value,
                    to_column(body.sequence),
                    to_column(body.track),
                    to_column(body.author),
                    version,
                ),
            )


class BoxRemovalMirrored:
    """Hides the boxes that a removal ends, while the removal waits or counts."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Hide the removed box; a refused removal shows it again.

        Args:
            record: A RemovalRecord of any kind; only a removal of a box changes a row here.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The removal hides the box whether it waits or has arrived.
        connection = self._own.connection
        if record.verdict is Verdict.NOT_COUNTED:
            connection.execute(
                "DELETE FROM removed_box WHERE record = ?", (str(record.identifier),)
            )
            return
        body = _read(_RemovalReading, record)
        if body is None or body.removes != "BoundingBox":
            return
        connection.execute(
            "INSERT OR IGNORE INTO removed_box (record, box) VALUES (?, ?)",
            (str(record.identifier), body.removed),
        )


class StretchRefilled:
    """Owes the filling model the stretch that fill_stretch asked it to refill."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the stretch as owed when its record waits here; a refused record drops it.

        Only the computer that made the record follows it, so a record that arrived owes nothing.

        Args:
            record: A StretchRefill record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        connection = self._own.connection
        if record.verdict is Verdict.NOT_COUNTED:
            connection.execute("DELETE FROM fill_owed WHERE id = ?", (str(record.identifier),))
            return
        body = _read(_RefillReading, record)
        if body is None or arrival is not None:
            return
        connection.execute(
            "INSERT OR IGNORE INTO fill_owed (id, kind, sequence, track, author, first_medium,"
            " first_instant, last_medium, last_instant, taken)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (
                str(record.identifier),
                OrderKind.STRETCH.value,
                to_column(body.sequence),
                to_column(body.track),
                to_column(record.author),
                to_column(body.first.medium),
                body.first.instant,
                to_column(body.last.medium),
                body.last.instant,
            ),
        )


class ReferencePhotoGiven:
    """Owes the check for a person to the file that an expert gave on this computer."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the photo as owed when its first record waits here; a refused record drops it.

        Only the first version of a photo names the file she gave, and only the computer that
        holds the file can read it, so a record that arrived, a later version and a photo of
        another computer owe nothing (UC-49 main-create.2, main-update.2).

        Args:
            record: A ReferencePhoto record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        connection = self._own.connection
        if record.verdict is Verdict.NOT_COUNTED:
            connection.execute("DELETE FROM photo_owed WHERE record = ?", (str(record.identifier),))
            return
        body = _read(_PhotoReading, record)
        if body is None or body.file is None or arrival is not None:
            return
        connection.execute(
            "INSERT INTO photo_owed (record, individual, author, medium, file, taken)"
            " VALUES (?, ?, ?, ?, ?, 0) ON CONFLICT (record) DO NOTHING",
            (
                str(record.identifier),
                to_column(body.individual),
                to_column(record.author),
                to_column(body.medium),
                body.file,
            ),
        )
