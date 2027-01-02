"""A Field register in a folder of its own, with fakes for everything outside its file.

The world wires the real service, the real subscriber and the kernel's bus over the module's real
SQLite file. Its outbox fake keeps each record and hands it to the bus at once, as PACHA's start
wires the real outbox, so a command's rows appear only when the subscriber applies its records
(D-1050, D-1056). The contract bindings and the tests of the module arrange their states here.
"""

import contextlib
import dataclasses
import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import peewee

from pacha.field_register.domain import Entry, KeptAnswer, KeptAnswerId
from pacha.field_register.ports import (
    EpicollectAccessError,
    EpicollectReadState,
    RegisterFileUnreadableError,
    RegisterPorts,
)
from pacha.field_register.records import RecordWriter
from pacha.field_register.service import FieldRegister
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import (
    CameraRow,
    DeploymentRow,
    StationRow,
    SurveyRow,
    open_own_file,
)
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import (
    CameraDetails,
    CameraSettings,
    FormQuestion,
    ImportRequest,
    NewDeployment,
    NewStation,
    NewVisit,
    OpenBatchHold,
    Period,
    Position,
    SequenceStateCount,
    SurveyData,
)
from pacha.shared_kernel.enumerations import (
    ConnectionFailure,
    FileState,
    Role,
    SamplingDesign,
    VisitAction,
)
from pacha.shared_kernel.files import Module, OwnRows, own_file_path
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    EpicollectEntryId,
    MediaId,
    OrganisationId,
    PersonId,
    StationId,
    SurveyId,
    VisitId,
)
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import (
    Record,
    card_named,
    decode_record,
    encode_record,
    make_record,
)
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.values import CameraNames, Fingerprint, Interval
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import FakeClock
from tests.support.records import signer_for_test

KEY: Final = ComputerKeyId("a" * 64)
COORDINATOR: Final = PersonId(uuid.UUID(int=1))
ANNOTATOR: Final = PersonId(uuid.UUID(int=2))
ORGANISATION: Final = OrganisationId(uuid.UUID(int=7))
NOW: Final = dt.datetime(2026, 10, 19, 15, 0, tzinfo=dt.UTC)
UTC_MINUS_5: Final = dt.timedelta(hours=-5)
PLACED: Final = dt.datetime(2026, 5, 15, 14, 30, tzinfo=dt.UTC)
HERE: Final = Position(latitude=-0.61, longitude=-78.29)
NEAR: Final = Position(latitude=-0.65, longitude=-78.31)
SETTINGS: Final = CameraSettings(camera_delay=dt.timedelta(seconds=30), capture_setting="3 photos")


@dataclasses.dataclass
class FakeOutbox:
    """Keeps each act's records and hands them to the bus, as PACHA's start wires the outbox.

    Attributes:
        waiting: The records made on this computer, which the bus reads as waiting.
        bus: The bus that hands the records to the subscriber.
    """

    waiting: Waiting
    bus: RecordBus

    def append(self, *records: Record) -> None:
        """Keep the records and hand them to the subscriber.

        Args:
            *records: The records of one act.
        """
        self.waiting.made.extend(records)
        self.bus.hand_on_waiting(records)


@dataclasses.dataclass(frozen=True)
class FakeOrganisations:
    """The one organisation of the folder, with its setting of the bin's days."""

    organisation: OrganisationId = ORGANISATION
    bin_days: int = 30

    def current(self) -> OrganisationId:
        """Give the organisation.

        Returns:
            Its identifier.
        """
        return self.organisation

    def recycle_bin_days(self) -> int:
        """Give the days that the organisation's «Papelera» holds a file.

        Returns:
            The setting that the test chose, 30 unless it chose another.
        """
        return self.bin_days


@dataclasses.dataclass
class FakeCards:
    """The cards that Media imported, as a test sets them."""

    imported: set[CardId] = dataclasses.field(default_factory=set)

    def is_imported(self, card: CardId) -> bool:
        """Tell whether the test marked the card imported.

        Args:
            card: The card.

        Returns:
            Whether the card is in the set.
        """
        return card in self.imported


@dataclasses.dataclass
class FakeConfirmedTimes:
    """The last confirmed media time and the unrecoverable stretches, as a test sets them."""

    times: dict[DeploymentId, dt.datetime] = dataclasses.field(default_factory=dict)
    spans: dict[DeploymentId, list[Period]] = dataclasses.field(default_factory=dict)

    def last_confirmed_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time the test set, or None.

        Args:
            deployment: The deployment.

        Returns:
            The time.
        """
        return self.times.get(deployment)

    def unrecoverable_spans(
        self, deployment: DeploymentId, period: Interval[dt.datetime] | None
    ) -> list[Period]:
        """Give the stretches the test set; a period cuts none, since the view does that.

        Args:
            deployment: The deployment.
            period: Ignored.

        Returns:
            The stretches.
        """
        del period
        return self.spans.get(deployment, [])


@dataclasses.dataclass
class FakeDeploymentMedia:
    """The media that Media holds of each deployment, as a test sets them.

    Attributes:
        counts: The media count of each deployment.
        photos: The photo count of each deployment.
        videos: The video count of each deployment.
        first_times: The time of each deployment's first medium.
        known: The media that Media holds, by identifier.
        times: The time of each photo of each deployment, which a period without work counts.
        clips: The time of each video of each deployment, which a period without work counts.
    """

    counts: dict[DeploymentId, int] = dataclasses.field(default_factory=dict)
    photos: dict[DeploymentId, int] = dataclasses.field(default_factory=dict)
    videos: dict[DeploymentId, int] = dataclasses.field(default_factory=dict)
    first_times: dict[DeploymentId, dt.datetime] = dataclasses.field(default_factory=dict)
    known: set[MediaId] = dataclasses.field(default_factory=set)
    times: dict[DeploymentId, list[dt.datetime]] = dataclasses.field(default_factory=dict)
    clips: dict[DeploymentId, list[dt.datetime]] = dataclasses.field(default_factory=dict)

    def media_count(self, deployment: DeploymentId) -> int:
        """Give the count the test set, or zero."""
        return self.counts.get(deployment, 0)

    def photo_count(self, deployment: DeploymentId) -> int:
        """Give the photo count the test set, or zero."""
        return self.photos.get(deployment, 0)

    def video_count(self, deployment: DeploymentId) -> int:
        """Give the video count the test set, or zero."""
        return self.videos.get(deployment, 0)

    def first_medium_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time the test set, or None."""
        return self.first_times.get(deployment)

    def add(self, deployment: DeploymentId, *moments: dt.datetime) -> None:
        """Give a deployment photos at these times.

        Args:
            deployment: The deployment.
            *moments: The time of each photo.
        """
        self.times.setdefault(deployment, []).extend(moments)

    def add_videos(self, deployment: DeploymentId, *moments: dt.datetime) -> None:
        """Give a deployment videos at these times.

        Args:
            deployment: The deployment.
            *moments: The time of each video.
        """
        self.clips.setdefault(deployment, []).extend(moments)

    def media_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the media that the test gave the deployment inside the period, up to its end.

        Args:
            deployment: The deployment.
            period: The period.

        Returns:
            The number of photos and videos.
        """
        return self.photo_count_in(deployment, period) + self.video_count_in(deployment, period)

    def photo_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the photos that the test gave the deployment inside the period."""
        return _inside(self.times.get(deployment, []), period)

    def video_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the videos that the test gave the deployment inside the period."""
        return _inside(self.clips.get(deployment, []), period)


def _inside(moments: list[dt.datetime], period: Interval[dt.datetime]) -> int:
    """Count the moments inside a period, which runs up to its end and leaves the end out."""
    return sum(1 for m in moments if period.start <= m and (period.end is None or m < period.end))


@dataclasses.dataclass
class FakeWork:
    """The work on each deployment's sequences, as Annotation's views would give it.

    Attributes:
        sequences: The sequences of each deployment by annotation state.
        answers: The answers on each deployment's sequences.
        holds: The sequences of each deployment that each open batch holds.
    """

    sequences: dict[DeploymentId, list[SequenceStateCount]] = dataclasses.field(
        default_factory=dict
    )
    answers: dict[DeploymentId, int] = dataclasses.field(default_factory=dict)
    holds: dict[DeploymentId, list[OpenBatchHold]] = dataclasses.field(default_factory=dict)

    def sequence_counts(self, deployment: DeploymentId) -> list[SequenceStateCount]:
        """Give the counts the test set, or none."""
        return list(self.sequences.get(deployment, []))

    def answer_count(self, deployment: DeploymentId) -> int:
        """Give the count the test set, or zero."""
        return self.answers.get(deployment, 0)

    def open_batch_holds(self, deployment: DeploymentId) -> list[OpenBatchHold]:
        """Give the holds the test set, or none."""
        return list(self.holds.get(deployment, []))


@dataclasses.dataclass
class FakePeople:
    """The roles and display names of the members, as Synchronisation and membership gives them.

    Attributes:
        roles: The roles of each person; the world's people, which a test changes in place.
        names: The display name of each member; a member without one shows as «Member».
    """

    roles: dict[PersonId, frozenset[Role]]
    names: dict[PersonId, str] = dataclasses.field(default_factory=dict)

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that the test gave the person."""
        return set(self.roles.get(person, frozenset()))

    def display_name_of(self, person: PersonId) -> str:
        """Give the name that the test gave the member."""
        return self.names.get(person, "Member")


@dataclasses.dataclass
class FakeAnswers:
    """The species of each survey's fields at Final, as Annotation's view gives them.

    Attributes:
        species: The species of each survey, in the order the view returns them.
    """

    species: dict[SurveyId, list[str]] = dataclasses.field(default_factory=dict)

    def species_at_final(self, survey: SurveyId) -> list[str]:
        """Give the species that the test set for the survey."""
        return list(self.species.get(survey, []))


@dataclasses.dataclass
class FakeSecrets:
    """A secure store or a coordinators' folder: the client app it keeps, and the private values.

    Attributes:
        secret: The client ID and secret kept; None when none is kept.
        private_values: Each call of keep_private_values, as its arguments.
    """

    secret: tuple[str, str] | None = None
    private_values: list[tuple[object, ...]] = dataclasses.field(default_factory=list)

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Keep the client app's ID and secret."""
        self.secret = (client_id, client_secret)

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Replace the kept ID and secret."""
        self.secret = (client_id, client_secret)

    def remove_secret(self) -> None:
        """Forget the kept ID and secret."""
        self.secret = None

    def keep_private_values(
        self,
        gps_reading: Position | None,
        station_name_and_altitude: tuple[str, float | None],
        team_names: list[str],
        answers_kept_as_written: list[str],
    ) -> None:
        """Keep the values of one visit that only coordinators read."""
        self.private_values.append(
            (gps_reading, station_name_and_altitude, team_names, answers_kept_as_written)
        )


NEVER_READ: Final = EpicollectReadState(last_read_at=None, failure=None)
"""The read state of a project that PACHA has not read yet."""


@dataclasses.dataclass
class FakePhotoNames:
    """Stands in for MediaView's reading of the camera names on each camera's last card.

    Attributes:
        names: The names of each camera's last card; a camera missing here has none.
    """

    names: dict[CameraId, CameraNames] = dataclasses.field(default_factory=dict)

    def camera_names_of_last_card(self, camera: CameraId) -> CameraNames | None:
        """Give the names of the camera's last card, or None when the test set none."""
        return self.names.get(camera)


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One attribute per answer the fake gives.
class FakeEpicollect:
    """The organisation's Epicollect project, holding the entries that a test puts in it.

    A read that no test needs yet fails loudly, so a test that needs it adds it here first.

    Attributes:
        entries: The project's entries, by identifier, in the order put in.
        stations: The station of each entry that a test placed at one.
        asked: The station, first photo and period of each read of a station's entries.
        refusing: Whether the project refuses every client app, as after its removal (UC-13 E9).
        checked: The client IDs whose access the project checked.
        questions: The form's questions, by position.
        files: The entries and the columns of each exported file, by its path.
        found: The entry that holds each visit, by camera, station, day and action.
        read_at: The time that a successful read of the project notes.
        state: When the project was last read, and why the latest attempt failed.
    """

    entries: dict[EpicollectEntryId, Entry] = dataclasses.field(default_factory=dict)
    stations: dict[EpicollectEntryId, StationId] = dataclasses.field(default_factory=dict)
    asked: list[tuple[StationId, dt.datetime | None, Interval[dt.datetime] | None]] = (
        dataclasses.field(default_factory=list)
    )
    refusing: bool = False
    checked: list[str] = dataclasses.field(default_factory=list)
    questions: list[FormQuestion] = dataclasses.field(default_factory=list)
    files: dict[str, tuple[list[Entry], list[FormQuestion]]] = dataclasses.field(
        default_factory=dict
    )
    found: dict[tuple[CameraId, StationId, dt.date, VisitAction], EpicollectEntryId] = (
        dataclasses.field(default_factory=dict)
    )
    read_at: dt.datetime = NOW
    state: EpicollectReadState = NEVER_READ

    def add(self, *entries: Entry, station: StationId | None = None) -> set[EpicollectEntryId]:
        """Put entries in the project, at a station when given, and give their identifiers."""
        for entry in entries:
            self.entries[entry.id] = entry
            if station is not None:
                self.stations[entry.id] = station
        return {entry.id for entry in entries}

    def read_chosen_entries(self, entries: set[EpicollectEntryId]) -> list[Entry]:
        """Give the entries named, in the order they were put in."""
        return [entry for key, entry in self.entries.items() if key in entries]

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Note the check, and refuse the client app while the project refuses every one.

        Raises:
            EpicollectAccessError: The project refuses client apps.
        """
        del client_secret  # The fake opens the project with any secret.
        if self.refusing:
            message = f"Epicollect refuses the client app {client_id}"
            raise EpicollectAccessError(message)
        self.checked.append(client_id)

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Give the entry that a test placed for the visit, or None."""
        return self.found.get((camera, station, day, action))

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Give a file's entries, or every entry of the project whose creation falls in the period.

        Raises:
            EpicollectAccessError: The project refuses client apps; the failure is noted.
            RegisterFileUnreadableError: No test put the request's file here.
        """
        if request.register_file is not None:
            return list(self._file(request.register_file)[0])
        self._read()
        period = request.period
        return [
            found
            for found in self.entries.values()
            if period is None or period.start <= found.created_at.date() <= period.end
        ]

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Give a file's columns, or the form's questions while the project lets PACHA in.

        Raises:
            EpicollectAccessError: The project refuses client apps; the failure is noted.
            RegisterFileUnreadableError: No test put the file here.
        """
        if register_file is not None:
            return list(self._file(register_file)[1])
        self._read()
        return list(self.questions)

    def read_state(self) -> EpicollectReadState:
        """Give when the project was last read, and why the latest attempt failed."""
        return self.state

    def _file(self, register_file: str) -> tuple[list[Entry], list[FormQuestion]]:
        """Give the entries and columns that a test put for a file."""
        if register_file not in self.files:
            message = f"{register_file} is no export of the project"
            raise RegisterFileUnreadableError(message)
        return self.files[register_file]

    def _read(self) -> None:
        """Note a read of the project, or its refusal while the project refuses client apps."""
        if self.refusing:
            self.state = dataclasses.replace(self.state, failure=ConnectionFailure.ACCESS_REFUSED)
            message = "Epicollect refuses the client app"
            raise EpicollectAccessError(message)
        self.state = EpicollectReadState(last_read_at=self.read_at, failure=None)

    def has_entry(self, identifier: str) -> bool:
        """Tell whether the project holds an entry with Epicollect's identifier."""
        return any(entry.identifier == identifier for entry in self.entries.values())

    def read_entries_of_station(
        self,
        station: StationId,
        first_photo_time: dt.datetime | None,
        period: Interval[dt.datetime] | None,
    ) -> list[Entry]:
        """Give every entry placed at the station, whatever its time, in the order they were put.

        The port requires every entry of the station for a first photo and at least the period's
        entries for a period, so the fake meets both by giving every entry of the station.
        """
        self.asked.append((station, first_photo_time, period))
        return [entry for key, entry in self.entries.items() if self.stations.get(key) == station]


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per fake that a test arranges.
class RegisterWorld:
    """The Field register of one test: its file, its service and its fakes.

    Attributes:
        folder: The data folder of the test.
        own: The module's own file.
        service: The service under test.
        outbox: The outbox fake, which holds every record made.
        cards: The imported cards.
        times: The confirmed media times.
        media: The media of each deployment, as Media would give them.
        work: The sequences, answers and open batches of each deployment, as Annotation would.
        clock: The trusted clock.
        epicollect: The organisation's Epicollect project.
        secrets: This computer's secure store.
        folder_secrets: The coordinators' folder, with the private values of each import.
        people: The roles of each person, as Synchronisation and membership would give them.
        members: The view of the roles and display names, which reads «people».
        answers: The species at Final of each survey.
        photo_names: The camera names on each camera's last card, as Media would give them.
    """

    folder: Path
    own: OwnRows
    service: FieldRegister
    outbox: FakeOutbox
    cards: FakeCards
    times: FakeConfirmedTimes
    media: FakeDeploymentMedia
    work: FakeWork
    clock: FakeClock
    epicollect: FakeEpicollect
    secrets: FakeSecrets
    folder_secrets: FakeSecrets
    people: dict[PersonId, frozenset[Role]]
    members: FakePeople
    answers: FakeAnswers
    photo_names: FakePhotoNames

    @classmethod
    @contextlib.contextmanager
    # pylint: disable-next=too-many-locals  # One local per fake that the world wires and keeps.
    def open(cls, folder: Path, *, start: dt.datetime = NOW) -> Iterator["RegisterWorld"]:
        """Open a fresh world in a folder, and close its file at the end.

        Args:
            folder: A folder of the test's own.
            start: The first instant of the world's clock.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with open_own_file(folder) as own:
            waiting = Waiting(History())
            bus = RecordBus(waiting.history, waiting)
            bus.subscribe(FieldRegisterSubscriber(own).subscriber)
            outbox = FakeOutbox(waiting, bus)
            cards, times, clock = FakeCards(), FakeConfirmedTimes(), FakeClock(start)
            media, epicollect, work = FakeDeploymentMedia(), FakeEpicollect(), FakeWork()
            secrets, folder_secrets = FakeSecrets(), FakeSecrets()
            people = {
                COORDINATOR: frozenset({Role.COORDINATOR}),
                ANNOTATOR: frozenset({Role.ANNOTATOR}),
            }
            members, answers, photo_names = FakePeople(people), FakeAnswers(), FakePhotoNames()
            service = FieldRegister(
                own,
                RegisterPorts(
                    outbox=outbox,
                    clock=clock,
                    key=KEY,
                    organisations=FakeOrganisations(),
                    cards=cards,
                    confirmed_times=times,
                    media=media,
                    work=work,
                    people=members,
                    answers=answers,
                    photo_names=photo_names,
                    epicollect=epicollect,
                    secrets=secrets,
                    coordinators_folder=folder_secrets,
                    reads=SeenVersions.following(bus),
                ),
            )
            yield cls(
                folder=folder,
                own=own,
                service=service,
                outbox=outbox,
                cards=cards,
                times=times,
                media=media,
                work=work,
                clock=clock,
                epicollect=epicollect,
                people=people,
                members=members,
                answers=answers,
                secrets=secrets,
                folder_secrets=folder_secrets,
                photo_names=photo_names,
            )

    def is_coordinator(self, person: PersonId) -> bool:
        """Tell whether a person exists and holds the coordinator role (P1 of each command)."""
        return Role.COORDINATOR in self.people.get(person, frozenset())

    def snapshot(self) -> bytes:
        """Give a digest of the module's file and of every record the outbox holds."""
        digest = OwnerFile(own_file_path(self.folder, Module.FIELD_REGISTER)).digest()
        lines = b"\n".join(encode_record(record) for record in self.outbox.waiting.made)
        return bytes.fromhex(digest) + hashlib.sha256(lines).digest()

    def rows[M: peewee.Model](self, model: type[M], *where: peewee.Expression) -> list[M]:
        """Read the rows of a table that meet every condition given.

        Args:
            model: The table's row model.
            *where: Peewee conditions; none reads every row.

        Returns:
            The rows.
        """
        with self.own.bound():
            query = model.select()
            for condition in where:
                query = query.where(condition)
            return list(query)

    def survey(self, name: str = "Monitoring 2026", period: Period | None = None) -> SurveyId:
        """Create a survey through the service and give its identifier."""
        whole_year = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
        data = SurveyData(
            name=name,
            period=period or whole_year,
            design=SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=(),
        )
        self.service.create_survey(COORDINATOR, data)
        (row,) = self.rows(SurveyRow, SurveyRow.name == name, SurveyRow.deleted_at.is_null())
        return SurveyId(uuid.UUID(row.id))

    def camera(self, identifier: str = "CAM 207") -> CameraId:
        """Register a camera through the service and give its identifier."""
        self.service.create_camera(COORDINATOR, camera_details(identifier))
        (row,) = self.rows(CameraRow, CameraRow.identifier == identifier)
        return CameraId(uuid.UUID(row.id))

    def camera_id(self, identifier: str) -> CameraId:
        """Give the identifier of a registered camera by its label, such as «CAM 207»."""
        (row,) = self.rows(CameraRow, CameraRow.identifier == identifier)
        return CameraId(uuid.UUID(row.id))

    def place(self, request: NewDeployment) -> DeploymentId:
        """Create a deployment through the service and give its identifier."""
        before = {row.id for row in self.rows(DeploymentRow)}
        self.service.create_deployment(COORDINATOR, request)
        (new,) = [row.id for row in self.rows(DeploymentRow) if row.id not in before]
        return DeploymentId(uuid.UUID(new))

    def deployment(
        self, camera: CameraId, surveys: frozenset[SurveyId], start: dt.datetime = PLACED
    ) -> DeploymentId:
        """Place a camera at a new station «ST22» and give the deployment's identifier."""
        return self.place(new_deployment(camera, surveys, start=start))

    # pylint: disable-next=too-many-arguments  # Each attribute that a test arranges is a keyword.
    def kept_answer(  # noqa: PLR0913  # Each attribute that a test arranges is a keyword.
        self,
        visit: VisitId,
        text: str,
        state: FileState = FileState.AVAILABLE,
        *,
        since: dt.datetime | None = None,
        recording: Fingerprint | None = None,
        question: str = "Observaciones",
    ) -> KeptAnswerId:
        """Record an answer that the field form keeps as written, as an import of the register does.

        Args:
            visit: The visit that the answer belongs to.
            text: The typed note.
            state: The state of the answer's file.
            since: When the answer's file took that state, or None for a file never moved.
            recording: The fingerprint of the recorded audio, or None for a typed note alone.
            question: The form's question that the answer belongs to.

        Returns:
            The kept answer's identifier.
        """
        kept = KeptAnswer(
            id=KeptAnswerId(uuid.uuid4()),
            question=question,
            text=text,
            recording=recording,
            file_state=state,
            file_state_since=since,
            visit=visit,
        )
        RecordWriter(self.outbox, self.clock, KEY, self.own).append(COORDINATOR, kept)
        return kept.id

    def station_of(self, deployment: DeploymentId) -> StationId:
        """Give the station of a deployment."""
        (row,) = self.rows(DeploymentRow, DeploymentRow.id == str(deployment))
        (station,) = self.rows(StationRow, StationRow.id == row.station)
        return StationId(uuid.UUID(station.id))


def camera_details(identifier: str = "CAM 207") -> CameraDetails:
    """Give the details of a camera with only its label, such as «CAM 207», and nothing else."""
    return CameraDetails(
        identifier=identifier,
        camera_make=None,
        camera_model=None,
        owner=None,
        serial_number=None,
        comment=None,
    )


def new_deployment(
    camera: CameraId,
    surveys: frozenset[SurveyId],
    *,
    start: dt.datetime = PLACED,
    station: StationId | None = None,
    place: NewStation | None = None,
) -> NewDeployment:
    """Give a deployment request at a listed station, or at a new station «ST22» by default."""
    if station is None and place is None:
        place = NewStation(code="ST22", location_name="Upper lookout", coordinates=HERE)
    return NewDeployment(
        camera=camera,
        station=station,
        new_station=place,
        start=start,
        utc_offset=UTC_MINUS_5,
        surveys=surveys,
        set_up_by=frozenset(),
        camera_settings=SETTINGS,
        detection_geometry=None,
        acknowledged_warnings=frozenset(),
    )


def new_visit(action: VisitAction, moment: dt.datetime, **changes: object) -> NewVisit:
    """Give a visit typed by hand with the camera on, no card and no other camera or station."""
    visit = NewVisit(
        action=action,
        moment=moment,
        camera_on=True,
        clock_found_wrong=None,
        camera_time_before_correction=None,
        card_out=None,
        card_in=None,
        camera_brought=None,
        station=None,
        new_station=None,
    )
    return visit.model_copy(update=changes)


def through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read its lines back.

    Args:
        records: The records that a computer sends, in their order.

    Returns:
        The records as another computer reads them from the file.
    """
    signer = signer_for_test()
    head = FirstLine(
        key=signer.key,
        number=1,
        previous=None,
        format=1,
        organisation=ORGANISATION,
        folder="shared",
    )
    lines = write_record_file(head, [encode_record(r) for r in records], signer).content
    return [decode_record(line) for line in lines.split(b"\n")[1 : 1 + len(records)]]


@contextlib.contextmanager
def second_computer(
    author: RegisterWorld, folder: Path
) -> Iterator[tuple[RegisterWorld, list[Record]]]:
    """Open a second computer that reads the author's records back from a signed record file.

    Both computers land the records a minute apart and let their subscribers catch up, the
    author with the records it made and the second computer with those it read from the file.

    Args:
        author: The computer that made the records.
        folder: An empty folder for the second computer.

    Yields:
        The second computer and the records as it read them.
    """
    made = list(author.outbox.waiting.made)
    read_back = through_a_record_file(made)
    _land(author, made)
    with RegisterWorld.open(folder) as reader:
        _land(reader, read_back)
        yield reader, read_back


def _land(world: RegisterWorld, records: list[Record]) -> None:
    """Land the records a minute apart and let the subscriber catch up."""
    world.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(records)])
    world.outbox.bus.catch_up()


def entry(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per answer a test sets.
    number: int,
    action: VisitAction,
    typed: dt.datetime | None,
    *,
    camera_on: bool | None = True,
    camera_label: str = "CAM 207",
    created_at: dt.datetime | None = None,
) -> Entry:
    """Give an invented Epicollect entry at station «ST22», typed on the place's clock.

    The phone creates the entry five minutes after the typed time, read at UTC minus five, or on
    NOW when the team typed no time; the entry reaches Epicollect an hour later.
    """
    if created_at is None:
        created_at = (
            NOW
            if typed is None
            else typed.replace(tzinfo=dt.UTC) + dt.timedelta(hours=5, minutes=5)
        )
    return Entry(
        identifier=f"5f1c2e9a-0000-4000-8000-{number:012d}",
        created_at=created_at,
        uploaded_at=created_at + dt.timedelta(hours=1),
        station_name="Upper lookout",
        camera_label=camera_label,
        action=action,
        typed_moment=typed,
        camera_on=camera_on,
        gps_reading=HERE,
        altitude_metres=2140.0,
    )


def typed_time(year: int, month: int, day: int, hour: int, minute: int) -> dt.datetime:
    """Give a date and time as the field team types it on the place's clock, without an offset."""
    # The deployment's offset places a typed time, which has none of its own (rule 2 of D-652).
    return dt.datetime(year, month, day, hour, minute)  # noqa: DTZ001  # The offset comes later.


def card_record(
    world: RegisterWorld, label: str, visit: VisitId | None, *, card: CardId | None = None
) -> Record:
    """Make Media's record of a card taken out at a visit, with the columns of its row.

    Args:
        world: The world whose clock dates the record.
        label: The card folder's name, such as CAM03_R6, which gives the card's identifier.
        visit: The visit that took the card out, or None for a card that names none.
        card: The card's identifier, when a test fixes one other than the label's.

    Returns:
        The record, as Media's import writes it.
    """
    return make_record(
        world.clock,
        record_type="Card",
        version=1,
        author=COORDINATOR,
        key=KEY,
        body={
            "id": str(card or card_named(label)),
            "label": label,
            "grouping_interval": 30_000_000,
            "imported_at": None,
            "period": '{"start": null, "end": null}',
            "times_confirmed": 1,
            "awaits_answer": 0,
            "backed_up": 0,
            "deployment": str(uuid.UUID(int=99)),
            "taken_out_at": None if visit is None else str(visit),
            "memory_card": None,
            "imported_by": None,
        },
    )
