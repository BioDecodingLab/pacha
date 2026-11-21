"""The values of the conceptual model, and the types the design names without fields.

A value of several parts with a rule of formation is one frozen data class, never changed in place
(Object-Oriented Analysis and Design for Information Systems, §8.2.5; C8 of D-1066). A type that the
class diagrams name without its fields is an empty frozen model until the task that first needs it
gives it its fields.

tools/skeletons writes this file from the conceptual model and the class diagrams.
"""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NewType

from pacha.shared_kernel.enumerations import (
    CalibrationFrequency,
    InterfaceLanguage,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, RecordId


@dataclass(frozen=True, slots=True)
class Interval[T]:
    """A span from its start to its end, which stays open while the end is unknown.

    The conceptual model types its periods as intervals of instants, and the class diagrams add
    intervals of days and of numbers (Object-Oriented Analysis and Design for Information Systems,
    §8.2.5).

    Attributes:
        start: The first instant, day or number of the span.
        end: The last one, or None while the span stays open.
    """

    start: T
    end: T | None


@dataclass(frozen=True, slots=True, order=True)
class ArrivalKey:
    """The arrival position of a record, which orders the records alike on every computer.

    The key holds the later notary stamp of the record's file, then the record's identifier,
    which orders two records with the same stamp (D-1091, D-694). Each module that reacts to
    records keeps the key of the last record it handled as its checkpoint (C52 of D-1079).
    Keys compare field by field, stamp first, so sorting keys sorts records by arrival.

    Attributes:
        stamp: The later of the two notary stamps of the record's file, in UTC (D-371).
        record: The record's identifier.
    """

    stamp: dt.datetime
    record: RecordId

    def __post_init__(self) -> None:
        """Refuse a stamp without its time zone.

        Raises:
            ValueError: When the stamp carries no time zone. Such a stamp could be any instant,
                and Python cannot order it beside a stamp that carries one.
        """
        if self.stamp.utcoffset() is None:
            message = f"an arrival stamp needs its time zone, not {self.stamp!r}"
            raise ValueError(message)


Fingerprint = NewType("Fingerprint", str)
"""The SHA-256 hash of the bytes it identifies, as 64 hexadecimal characters (D-584)."""


@dataclass(frozen=True, slots=True)
class MultilingualText:
    """A name or a text with its translations, which change together.

    The name and its translations form one value (Object-Oriented Analysis and Design for
    Information Systems, §8.2.5). The original is never empty, and a missing translation shows the
    original as written (D-806, D-807).

    Attributes:
        original: The text as its author wrote it.
        original_language: The language of the original.
        translations: At most one translation for each language that PACHA offers.
    """

    original: str
    original_language: InterfaceLanguage
    translations: Mapping[InterfaceLanguage, str]


@dataclass(frozen=True, slots=True)
class Extent:
    """The smallest rectangle that holds a set of positions, in WGS84 decimal degrees.

    The rule of the conceptual model: south is at most north, and west at most east.

    Attributes:
        south: The southern bound.
        west: The western bound.
        north: The northern bound.
        east: The eastern bound.
    """

    south: float
    west: float
    north: float
    east: float


@dataclass(frozen=True, slots=True)
class Estimate:
    """A figure with its 95% range, counted in independent units such as tracks (D-838).

    The rule of the conceptual model: low is at most value, and value at most high. The range
    travels with its figure as one value (Object-Oriented Analysis and Design for Information
    Systems, §8.2.5 and §11.11).

    Attributes:
        value: The figure.
        low: The lower end of its 95% range.
        high: The upper end of its 95% range.
    """

    value: float
    low: float
    high: float


@dataclass(frozen=True, slots=True)
class Schedule:
    """When a calibration runs again: a frequency, a day and an hour, given together.

    The rule of the conceptual model: the day runs from 1 to 7 for every week and from 1 to 28 for
    every month, and the hour from 0 to 23 (Object-Oriented Analysis and Design for Information
    Systems, §8.2.5 and §11.2).

    Attributes:
        frequency: Every week or every month.
        day: The day of the week or of the month.
        hour: The hour of the day.
    """

    frequency: CalibrationFrequency
    day: int
    hour: int


class CameraNames(FrozenModel):
    """The make, model and serial number that the photos of a camera's last card name (D-623).

    Media reads them from the photos; the Field register compares them with the camera's record
    (UC-12 V6, E7). Example: the card ST11_R2 names the make BUSHNELL and the model 119938C.

    Attributes:
        camera_make: The make that most photos name; None when no photo names one.
        camera_model: The model that most photos name; None when no photo names one.
        serial_number: The serial number that most photos carry; None when the camera writes
            none (D-351).
        card: The label of the card whose photos name them.
    """

    camera_make: str | None
    camera_model: str | None
    serial_number: str | None
    card: str


class CorrectionRow(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class DatasetVersionReading(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class DeploymentScope(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class FreeingProgress(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class HardwareFigures(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class PackageReading(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class PersonReading(FrozenModel):
    """What a module reads of one person through the people view: her standing and her roles.

    The class diagrams name this type without its fields. take_batch is the first step that reads
    them, so it gives the two that its exceptions decide on (UC-01 E4); the next task that reads
    another attribute adds it here.

    Attributes:
        status: Whether she is active; setting a person inactive withdraws her work (D-769).
        roles_in_force: The roles of her grants in the state Granted. A grant past its end date,
            such as a specialist's (D-270), still counts until a task marks it Expired.
    """

    status: PersonStatus
    roles_in_force: frozenset[Role]


class PersonView(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class QueuedTask(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class SentFile(FrozenModel):
    """A record file that a computer wrote, by its place in the series and its fingerprint.

    The outbox remembers each file it writes, so a computer restored from a backup finds in the
    cloud store a file of its key that it does not remember (UC-10 E12, D-581). The fields are
    those of the file's first line that place it, and the fingerprint that the next file names.

    Attributes:
        key: The computer's key that signed the file, by its full fingerprint.
        folder: The folder of the file, by the text that the storage gives it.
        number: The file's place in that key's series in the folder, from 1.
        fingerprint: The file's fingerprint (D-1092).
    """

    key: ComputerKeyId
    folder: str
    number: int
    fingerprint: Fingerprint


class SequenceFacts(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class TaskInfo(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """
