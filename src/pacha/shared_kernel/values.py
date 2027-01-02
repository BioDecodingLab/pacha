"""The values of the conceptual model, and the types the design names without fields.

A value of several parts with a rule of formation is one frozen data class, never changed in place
(Object-Oriented Analysis and Design for Information Systems, §8.2.5; C8 of D-1066). A type that the
class diagrams name without its fields is an empty frozen model until the task that first needs it
gives it its fields.

tools/skeletons writes this file from the conceptual model and the class diagrams.
"""

import datetime as dt
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, NewType
from uuid import UUID

from pacha.shared_kernel.dtos import HeightBand
from pacha.shared_kernel.enumerations import (
    CalibrationFrequency,
    FieldReaders,
    FileState,
    InterfaceLanguage,
    NotCountedReason,
    PersonStatus,
    Role,
    TaskState,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    CameraId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
    SurveyId,
    TaskId,
    TaxonomicGroupId,
)

HEIGHT_BAND_METRES: Final = 500
"""The width of the height band that every member sees of a station's altitude (D-874)."""


def alphabetical_key(name: str) -> str:
    """Give the key that sorts a name alphabetically, with case and accents ignored.

    The decomposed form splits «Á» into «A» and its accent, which the key drops, so «Ámbito norte»
    sorts as «ambito norte». Two names with the same key keep a fixed order only when the caller
    adds the name itself as a second key.

    Args:
        name: A name or a code that a person reads in a list.

    Returns:
        The name without accents and in lower case.
    """
    letters = unicodedata.normalize("NFKD", name)
    return "".join(letter for letter in letters if not unicodedata.combining(letter)).casefold()


def height_band_of_altitude(altitude_metres: float | None) -> HeightBand | None:
    """Give the 500 m band that holds a station's altitude, or None while the altitude is unknown.

    Every member sees the band, and only a coordinator sees the exact altitude (D-874). A new
    station has no altitude until a visit or a coordinator gives one, so its band stays empty too
    (Station.heightBand of the conceptual model). Example: 3,620 m lies in the band from 3,500 to
    4,000 m, and 3,500 m too, since a band holds its lower edge and leaves out its upper one.

    Args:
        altitude_metres: The station's altitude, or None.

    Returns:
        The band, or None.
    """
    if altitude_metres is None:
        return None
    lower = int(altitude_metres // HEIGHT_BAND_METRES) * HEIGHT_BAND_METRES
    return HeightBand(from_metres=lower, to_metres=lower + HEIGHT_BAND_METRES)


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

    def __post_init__(self) -> None:
        """Refuse a day or an hour outside its range, so no Clock waits for a day that never comes.

        Raises:
            ValueError: When the day falls outside 1 to 7 for every week or 1 to 28 for every
                month, or the hour outside 0 to 23 (C9 of D-1066).
        """
        # Day 28 is the last that every month holds, so a monthly Clock never skips a month.
        last_day = 7 if self.frequency is CalibrationFrequency.EVERY_WEEK else 28
        if not 1 <= self.day <= last_day:
            message = f"the day of {self.frequency} runs from 1 to {last_day}, not {self.day}"
            raise ValueError(message)
        if self.hour not in range(24):
            message = f"the hour runs from 0 to 23, not {self.hour}"
            raise ValueError(message)


class GroupingSurvey(FrozenModel):
    """One survey that groups a deployment, with the days that it counts (D-609).

    Attributes:
        survey: The survey.
        starts: The first day of the survey's period.
        ends: The last day of the period, or None while the period stays open.
        deleted: Whether a coordinator deleted the survey.
    """

    survey: SurveyId
    starts: dt.date
    ends: dt.date | None
    deleted: bool

    def holds(self, day: dt.date) -> bool:
        """Tell whether the survey's period holds a day, both of its days included (D-609).

        Args:
            day: The day, such as the day a camera fired.

        Returns:
            True when the day lies from the first day to the last, or after the first while the
            period stays open.
        """
        return self.starts <= day and (self.ends is None or day <= self.ends)


class DeploymentReading(FrozenModel):
    """Where a deployment stood, as a partition reads it through the Field register's view.

    A partition groups sequences by card or by station and names each batch by its survey's code
    (UC-06 main.2, D-348). The class diagrams name no type for these facts, so the task that serves
    the partition's reads added it (D-1114).

    Attributes:
        surveys: The surveys that group the deployment, a live one before a deleted one, then by
            their first day, then by identifier. A deployment that no survey groups has none.
        station: The station where the camera stood.
        station_code: The station's code, such as ``KUY03``.
        camera: The camera that stood there.
        utc_offset: The offset from UTC of the place, such as -5 hours, which gives a moment's
            local day.
    """

    surveys: tuple[GroupingSurvey, ...]
    station: StationId
    station_code: str
    camera: CameraId
    utc_offset: dt.timedelta

    def survey_at(self, moment: dt.datetime) -> SurveyId | None:
        """Give the survey that counts a moment of the deployment, which a batch's code names.

        A deployment may belong to several surveys, and each survey counts only the days inside
        its own period (A109, D-609). Example: S26 runs from 1 January to 30 June 2030 and S27
        from 1 July 2030; a sequence of 7 August 2030 belongs to S27. Among several surveys that
        hold the day, the first in the order of ``surveys`` wins, so every computer gives the
        same answer. When no period holds the day, the first survey stands in, a choice that no
        decision makes and that the planner may reopen (D-1114).

        Args:
            moment: The moment, such as the time a camera fired.

        Returns:
            The survey; None when no survey groups the deployment.
        """
        # The survey's days are the place's calendar days, as the Field register counts a
        # survey's nights, so the moment moves to the place's offset first (D-609).
        day = (moment.astimezone(dt.UTC) + self.utc_offset).date()
        holding = [grouping for grouping in self.surveys if grouping.holds(day)]
        chosen = holding or self.surveys
        return chosen[0].survey if chosen else None


class MediumReading(FrozenModel):
    """The state and the night mark of one medium, as a partition reads them through Media's view.

    Attributes:
        state: Where the medium's file stands, such as available or in the recycle bin.
        is_night: Whether the medium was taken at night. It is None for a medium whose time is
            marked «hora no recuperable», which counts as neither day nor night (D-981), for a
            station without a position, and for a medium imported before PACHA measured it.
    """

    state: FileState
    is_night: bool | None


class SequenceReading(FrozenModel):
    """What a partition reads of one sequence through Media's view.

    The class diagrams name no type for these facts, so the task that serves the partition's reads
    added it (D-1114).

    Attributes:
        sequence: The sequence.
        deployment: The deployment that holds its first medium.
        card: The card that its first medium came from.
        card_label: That card's label, such as ``KUY03_R1``.
        captured_at: When the camera fired, by the card's confirmed time.
        media: Its media, in the order of their times.
        withdrawn: Whether a coordinator withdrew it from annotation (UC-14 E13).
        confidence: The model's confidence in it, from 0 to 1, or None before the model has run on
            it (D-500).
    """

    sequence: SequenceId
    deployment: DeploymentId
    card: CardId
    card_label: str
    captured_at: dt.datetime
    media: tuple[MediumReading, ...]
    withdrawn: bool
    confidence: float | None


class MediumRow(FrozenModel):
    """One medium of a sequence as Consult sequences shows it.

    Attributes:
        medium: The medium.
        state: Where its file stands.
        is_night: Whether it was taken at night; None when its time is unrecoverable (D-981).
        erase_reason: The coordinator's reason, for a file that «Borrar el archivo» erased.
    """

    medium: MediaId
    state: FileState
    is_night: bool | None
    erase_reason: str | None


class SequenceRow(FrozenModel):
    """What Media says of one sequence for the list and the view of Consult sequences (UC-52).

    One row gives a coordinator everything that the list and the view show of a sequence outside
    Annotation's own file, so a listing reads Media's file once for all its sequences.

    Attributes:
        sequence: The sequence.
        code: Its code: the label of its card and its place in the card's camera order, such as
            ``KUY03_R1-0415``. Media keeps no number of its own for a sequence, so the place in the
            order of capture stands in for it.
        deployment: The deployment that holds its first medium.
        card: The card that its first medium came from.
        captured_at: When the camera fired.
        confidence: The model's confidence in it, or None before the model has run (D-500).
        media: Its media in the order of their times.
        imported_at: When its first medium was imported.
        imported_by: Who imported it.
    """

    sequence: SequenceId
    code: str
    deployment: DeploymentId
    card: CardId
    captured_at: dt.datetime
    confidence: float | None
    media: tuple[MediumRow, ...]
    imported_at: dt.datetime
    imported_by: PersonId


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


def most_carried(names: Iterable[str | None]) -> str | None:
    """Give the name that most files of a card carry, such as the camera's make (D-623).

    The import's preview and Media's view of a camera's last card both use this rule, so the two
    screens of UC-14 main.2 and UC-12 V6.1 propose the same name. A name counts as the file
    writes it, so BUSHNELL and Bushnell are two names. A tie goes to the name that sorts first,
    which makes the result the same on every computer, whatever the order of the files.
    Example: 3 photos name ACME, 3 name BUSHNELL and 2 name nothing, so the rule gives ACME.

    Args:
        names: The name that each file carries, or None for a file that names nothing.

    Returns:
        The name, or None when no file carries one.
    """
    counts = Counter(name for name in names if name is not None)
    return min(counts, key=lambda name: (-counts[name], name), default=None)


class CorrectionRow(FrozenModel):
    """The class diagrams name this type without its fields.

    The kernel holds it because a view or two modules use it. The task that first needs its fields
    gives them.
    """


class AnnotationBatchReading(FrozenModel):
    """An annotation batch as the choice of what an inference run covers reads it (UC-33 V2.1).

    The class diagrams name no type for these facts, so the task that lists the batches added it
    (D-1114).

    Attributes:
        batch: The batch.
        code: Its code, such as ``S26-1002-7f3a``.
        coordinators_only: Whether it asks a field kept to coordinators, so only they see it
            (D-1021).
        sequences: Every sequence that it ever held, since a complete batch holds none any more.
    """

    batch: BatchId
    code: BatchCode
    coordinators_only: bool
    sequences: frozenset[SequenceId]


class SequenceMediumReading(FrozenModel):
    """A medium of a sequence as a plan of inference runs reads it (UC-33 main.2).

    The class diagrams name no type for these facts, so the task that plans the runs added it
    (D-1114).

    Attributes:
        medium: The medium.
        sequence: The sequence that holds it.
        size_bytes: The size of its file.
        state: Whether its file is whole, erased or in «Papelera» (D-956).
    """

    medium: MediaId
    sequence: SequenceId
    size_bytes: int
    state: FileState


class FieldNameReading(FrozenModel):
    """The name of an observation field and who may read it, for the jobs that models serve.

    The class diagrams name no type for these facts, so the task that lists the jobs of the
    models added it (D-1114).

    Attributes:
        field: The field.
        name: Its name in the language that its author wrote.
        readers: Who may read its answers (D-360, D-955).
    """

    field: ObservationFieldId
    name: str
    readers: FieldReaders


class DatasetVersionReading(FrozenModel):
    """A dataset version as the warning before a restriction names it (UC-43 E8).

    The class diagrams name this type without its fields, so get_restriction_impact, which reads
    them first, gives them.

    Attributes:
        name: The version's name.
    """

    name: str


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
    """A published package as the warning before a restriction names it (UC-43 E8).

    The class diagrams name this type without its fields, so get_restriction_impact, which reads
    them first, gives them.

    Attributes:
        name: The package's title and version number, as in «Monitoreo 1.0».
    """

    name: str


class PersonReading(FrozenModel):
    """What a module reads of one person through the people view: her standing and her roles.

    The class diagrams name this type without its fields. take_batch is the first step that reads
    them, so it gives the two that its exceptions decide on (UC-01 E4); the next task that reads
    another attribute adds it here.

    Attributes:
        status: Whether she is active; setting a person inactive withdraws her work (D-769).
        roles_in_force: The roles of her grants in force at the trusted time, so a specialist's
            role no longer counts after her end date (D-270, D-278).
    """

    status: PersonStatus
    roles_in_force: frozenset[Role]


class ActivePerson(FrozenModel):
    """What the distribution of batches reads of one active person (UC-07 main.2).

    The class diagram's ``Person`` holds no identifier, and the screen needs to tell the people
    apart, so the view gives this value beside it (D-1038).

    Attributes:
        person: The person.
        roles_in_force: The roles of her grants in force at the trusted time.
        specialties: The taxonomic groups of her specialties (UC-36, D-539).
        access_end: The last day of her specialist grant in force, or None for another role or a
            grant with no end date.
        time_limit: The days that her specialist grant gives a review batch of hers, or None.
    """

    person: PersonId
    roles_in_force: frozenset[Role]
    specialties: frozenset[TaxonomicGroupId]
    access_end: dt.date | None
    time_limit: dt.timedelta | None


class RoleHolder(FrozenModel):
    """One role that an active person holds in force, with the name PACHA shows for her.

    A person who holds two roles gives two holders, one for each role, as the escalation screen
    lists a person once for each role she may take a field in (UC-19 E1).

    Attributes:
        person: The person.
        display_name: The name that PACHA shows beside her work; empty while her person file has
            not arrived (D-810).
        role: One role of her grants in force at the trusted time.
    """

    person: PersonId
    display_name: str
    role: Role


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


class ListedDownload(FrozenModel):
    """A download of the list of background work that has not finished, with what it works on.

    The Desktop shell's file keeps the state that the task's module reported last, so the state
    leaves out a cancel or a dismissal that the module has not taken up yet; the module learns of
    it through ``BackgroundWork.is_cancelled``.

    Attributes:
        task: The task in the list.
        works_on: What its module named when it started the task, such as the record of a take.
        state: Where the module left the task: Running, Failed, Interrupted or Cancelled.
    """

    task: TaskId
    works_on: UUID
    state: TaskState


class KeptActs(FrozenModel):
    """The acts of one author and one arrival stamp that do not count, but that may count later.

    They arrived after their author's access or role ended, so a coordinator may count them
    (UC-10 E9.1, CE-7). The Desktop shell tells the coordinators of each group in one notice.

    Attributes:
        acts: How many acts the group holds.
        cause: Why the first of them does not count, in the words that its record keeps (D-370).
    """

    acts: int
    cause: str


@dataclass(frozen=True, slots=True)
class ReopenedField:
    """A field of a sequence that one record took out of Final, with the people to tell (D-943).

    Annotation notes it when it judges the field, and the Desktop shell tells the authors.

    Attributes:
        field: The field.
        authors: The authors of the answers that count on the field after the record, who check
            them again.
    """

    field: FieldOfASequenceId
    authors: frozenset[PersonId]


@dataclass(frozen=True)
class StoppedIndividualAnswers:
    """The answers on one animal's individual that one record stopped (UC-48 E2, E9).

    Annotation notes them when it judges the field, and the Desktop shell tells the authors.

    Attributes:
        field: The individual field of the animal.
        species_open: True when the animal's species field became Open, so the answers wait;
            False when it became Final on another species than that of the individual they name.
        authors: The authors of the current answers that the record stopped.
    """

    field: FieldOfASequenceId
    species_open: bool
    authors: frozenset[PersonId]


@dataclass(frozen=True)
class ClosedAssignment:
    """An assignment that a record closed, with the people to tell (UC-16 E8, UC-19 E7, E10).

    Annotation keeps the closing, and the Desktop shell tells its people.

    Attributes:
        assignment: The closed assignment.
        holder: The person who held it.
        escalating_expert: The expert who escalated its fields, or None for a review batch.
        fields: The escalated fields that still waited for the holder, none for a review batch.
        successor: The assignment that replaced it, or None.
        successor_holder: The person whom that assignment names, or None.
        successor_fields: The escalated fields that the successor holds, none for a review batch.
    """

    assignment: AssignmentId
    holder: PersonId
    escalating_expert: PersonId | None = None
    fields: tuple[FieldOfASequenceId, ...] = ()
    successor: AssignmentId | None = None
    successor_holder: PersonId | None = None
    successor_fields: tuple[FieldOfASequenceId, ...] = ()


class UncountedAnswer(FrozenModel):
    """An answer that arrived and does not count, with what tells whether it may count later.

    Synchronisation and membership groups the acts that arrived too late, and Annotation alone
    knows the batch of an answer and why it does not count (CE-7, D-1038).

    Attributes:
        answer: The record of the answer.
        author: The person who gave it.
        sequence: The sequence that it answers.
        field: The observation field that it answers, or None while the record that makes the field
            of that sequence has not arrived.
        batch: The code of the batch in which she gave it, or None for an answer without one.
        reason: Why Annotation does not count it, or None when the arrival check refused its
            record, since the verdict carries no reason (D-370).
        replaced_by: The record of the reassignment with which a coordinator replaced her on the
            assignment under which she gave it, or None when nobody did (UC-07 V1). Annotation
            keeps no arrival of that record, and Synchronisation and membership does.
        arrived_at: The instant at which its record arrived (D-371).
    """

    answer: RecordId
    author: PersonId
    sequence: SequenceId
    field: ObservationFieldId | None
    batch: BatchCode | None
    reason: NotCountedReason | None
    replaced_by: RecordId | None
    arrived_at: dt.datetime


class SentFile(FrozenModel):
    """A record file that a computer wrote, by its place in the series and its fingerprint.

    The outbox remembers each file it writes, so a computer restored from a backup finds in the
    cloud store a file of its key that it does not remember (UC-10 E12, D-581). The fields are
    those of the file's first line that place it, and the fingerprint that the next file names.

    Attributes:
        key: The computer's key that signed the file, by its full fingerprint.
        folder: The folder of the file, by its name inside «PACHA · name».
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
