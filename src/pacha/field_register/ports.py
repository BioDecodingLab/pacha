"""The ports of the Field register: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from dataclasses import dataclass
from typing import Protocol

from pacha.field_register.domain import Entry
from pacha.field_register.reads import EditedObject
from pacha.field_register.rules import FAR_FROM_OTHER_DEPLOYMENTS_KM
from pacha.shared_kernel.dtos import (
    FormQuestion,
    ImportRequest,
    OpenBatchHold,
    Period,
    Position,
    SequenceStateCount,
)
from pacha.shared_kernel.enumerations import ConnectionFailure, Role, VisitAction
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    EpicollectEntryId,
    OrganisationId,
    PersonId,
    RecordId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import CameraNames, Interval


class EpicollectAccessError(Exception):
    """Epicollect5 refuses the client ID and secret, or cannot be reached (UC-13 E9, D-363).

    The Epicollect adapter raises it, and a command that meets it writes nothing, since the
    contracts list it as a boundary failure of the anticorruption layer (B1).
    """


class SecureStoreError(Exception):
    """This computer's secure store refuses to keep, give or forget the client app (D-677).

    The secure store's adapter raises it, as on a computer whose keyring has no backend. The
    local API answers it as a secure store that cannot serve for now, which the window shows.
    """


class RegisterFileUnreadableError(Exception):
    """A register file is no export of the Epicollect project that the import can read (D-676).

    The Epicollect adapter raises it when it reads a file, and the import then reads nothing;
    get_register_file_problem says why (UC-13 E10).
    """


@dataclass(frozen=True)
class EpicollectReadState:
    """What the adapter knows of its reads of the project, which no table of the register keeps.

    A read is a query, so the register's file cannot note it, and the adapter that reads keeps
    it (UC-13 E9.1; the planner may reopen the point under D-1114).

    Attributes:
        last_read_at: When PACHA last read entries from the project; None before the first read.
        failure: Why the latest attempt failed, when it came after the last read; None when the
            latest attempt read the project.
    """

    last_read_at: dt.datetime | None
    failure: ConnectionFailure | None


class SecretStore(Protocol):
    """Hides the secret store behind a protocol, so a test plugs in a fake.

    Design source: D-354, D-677: the client secret lives in the computer's secure store.
    """

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: connect_epicollect_project 5.

        Raises:
            SecureStoreError: The computer's secure store refuses the act.
        """

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: replace_epicollect_client_app 6.

        Raises:
            SecureStoreError: The computer's secure store refuses the act.
        """

    def remove_secret(self) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: disconnect_epicollect_project 5.

        Raises:
            SecureStoreError: The computer's secure store refuses the act.
        """


class EpicollectPort(Protocol):
    """Hides the epicollect behind a protocol, so a test plugs in a fake.

    Design source: D-363: Epicollect5 through its read-only interface; anticorruption layer of the
    context map.
    """

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: connect_epicollect_project 3 and replace_epicollect_client_app 4.

        Raises:
            EpicollectAccessError: Epicollect refuses the credentials or cannot be reached.
        """

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_existing_registration 4.
        """

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_import_preview 3 and list_visit_answer_changes 3. The request's
        register file, when given, takes the place of the project (UC-13 V6).

        Raises:
            EpicollectAccessError: Epicollect refuses the credentials or cannot be reached.
            RegisterFileUnreadableError: The request's file is no readable export of the project.
        """

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_changed_questions 3 and list_form_questions 2. A register file,
        when given, gives its columns in the place of the form's questions (UC-13 E8).

        Raises:
            EpicollectAccessError: Epicollect refuses the credentials or cannot be reached.
            RegisterFileUnreadableError: The file is no readable export of the project.
        """

    def read_state(self) -> EpicollectReadState:
        """Give when the adapter last read the project, and why its latest attempt failed.

        Steps that call it: get_epicollect_connection 2 (UC-13 E9.1, V13.2).
        """

    def has_entry(self, identifier: str) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_visits_deleted_in_epicollect 3.
        """

    def read_entries_of_station(
        self,
        station: StationId,
        first_photo_time: dt.datetime | None,
        period: Interval[dt.datetime] | None,
    ) -> list[Entry]:
        """Basic query: returns stored data and changes nothing.

        The service picks the result itself, so the adapter must not narrow the read further
        than this contract allows. With a first photo, it returns every entry of the station,
        since the card's deployment may begin months before the photo and end months after it
        (D-653, D-683). With a period, it returns at least every entry whose visit falls inside
        the period, read by the typed time or, without one, by the time the phone created the
        entry; the service keeps each entry whose local day falls inside (D-654). Order does not
        matter, since the service orders the visits (rule 1 of D-652).

        Steps that call it: list_card_entries 3 and list_unregistered_entries 3.

        Args:
            station: The station whose entries the adapter reads.
            first_photo_time: The card's first photo, for list_card_entries; None otherwise.
            period: From the midnight that starts the period's first local day to the one that
                ends its last, for list_unregistered_entries; None otherwise.

        Returns:
            The station's entries, in any order.
        """

    def read_chosen_entries(self, entries: set[EpicollectEntryId]) -> list[Entry]:
        """Read the entries that a coordinator chose, each named by PACHA's identifier.

        Steps that call it: register_deployment_from_entries 5. The command builds its deployment
        from the entries themselves, since the design keeps them nowhere else (D-652, UC-14 V11.2).

        Args:
            entries: The entries, by Epicollect's identifiers.

        Returns:
            One entry for each identifier, in any order.
        """


class CoordinatorsFolder(Protocol):
    """Hides the coordinators folder behind a protocol, so a test plugs in a fake.

    Design source: D-354, D-650, D-874: exact coordinates and typed names live in the coordinators'
    folder.
    """

    def keep_private_values(
        self,
        gps_reading: Position | None,
        station_name_and_altitude: tuple[str, float | None],
        team_names: list[str],
        answers_kept_as_written: list[str],
    ) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: confirm_import 27 and register_deployment_from_entries 17.
        """

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: connect_epicollect_project 6.
        """

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: replace_epicollect_client_app 7.
        """

    def remove_secret(self) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: disconnect_epicollect_project 6.
        """


class Outbox(Protocol):
    """The outbox of Synchronisation and membership, where each act's records wait to be sent.

    A command ends by appending its records here, and the module's rows change only when the bus
    hands the records to the module's subscriber (D-1056, D-1050). The kernel's RecordOutbox
    serves the protocol; PACHA's start wraps it so that each append also hands the records to the
    bus, as pacha.shared_kernel.bus asks of the outbox's owner.
    """

    def append(self, *records: Record) -> None:
        """Keep the records of one act, in the order they were made.

        Args:
            *records: The records.
        """


class Organisations(Protocol):
    """The organisation of the data folder, which OrganisationView reads from its owner (D-1038)."""

    def current(self) -> OrganisationId:
        """Give the one organisation of the folder.

        Returns:
            Its identifier.
        """

    def recycle_bin_days(self) -> int:
        """Give the days that the organisation's «Papelera» holds a file before PACHA erases it.

        Returns:
            The setting, which starts at 30 (D-968).
        """


class ImportedCards(Protocol):
    """The cards that Media has imported, which a visit may name (UC-13 V11.2)."""

    def is_imported(self, card: CardId) -> bool:
        """Tell whether Media has imported a card.

        Args:
            card: The card.

        Returns:
            True when Media holds the card; a visit links only an imported card.
        """


class ConfirmedTimes(Protocol):
    """What Media knows of the times of a deployment's media (D-664, D-981)."""

    def last_confirmed_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time of the deployment's last medium with a confirmed time.

        Args:
            deployment: The deployment.

        Returns:
            That time, or None while no medium of the deployment has one.
        """

    def unrecoverable_spans(
        self, deployment: DeploymentId, period: Interval[dt.datetime] | None
    ) -> list[Period]:
        """Give the days of each stretch whose times the import could not rebuild (D-981).

        Args:
            deployment: The deployment.
            period: The period that cuts the stretches, or None for the whole deployment.

        Returns:
            The first and last day of each stretch at the deployment's place, in the order of
            time; each holds at least one night.
        """


class DeploymentMedia(Protocol):
    """What Media holds of a deployment's media, which MediaView gives (D-1038, D-664)."""

    def media_count(self, deployment: DeploymentId) -> int:
        """Count the photos and videos that the deployment holds (UC-13 E3).

        Args:
            deployment: The deployment.

        Returns:
            The number of its media, zero before any import.
        """

    def first_medium_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Give the time of the deployment's first medium with a confirmed time (UC-13 E6).

        Args:
            deployment: The deployment.

        Returns:
            That time, or None while no medium of the deployment has one (D-664).
        """

    def media_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the photos and videos of a deployment whose time falls inside a period.

        Args:
            deployment: The deployment.
            period: The period, which runs up to its end and leaves the end out.

        Returns:
            The number of media, zero when none falls inside (UC-13 E12, D-667).
        """

    def photo_count(self, deployment: DeploymentId) -> int:
        """Count the photos that the deployment holds, whatever the state of their files.

        Args:
            deployment: The deployment.

        Returns:
            The number of photos, zero before any import (UC-13 E3.1).
        """

    def video_count(self, deployment: DeploymentId) -> int:
        """Count the videos that the deployment holds, whatever the state of their files.

        Args:
            deployment: The deployment.

        Returns:
            The number of videos, zero before any import (UC-13 E3.1).
        """

    def photo_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the photos of a deployment whose time falls inside a period.

        Args:
            deployment: The deployment.
            period: The period, which runs up to its end and leaves the end out.

        Returns:
            The number of photos, zero when none falls inside (UC-13 E12.1, D-667).
        """

    def video_count_in(self, deployment: DeploymentId, period: Interval[dt.datetime]) -> int:
        """Count the videos of a deployment whose time falls inside a period.

        Args:
            deployment: The deployment.
            period: The period, which runs up to its end and leaves the end out.

        Returns:
            The number of videos, zero when none falls inside (UC-13 E12.1, D-667).
        """


class PhotoCameraNames(Protocol):
    """The camera names that the photos of a camera's last card carry, which MediaView gives.

    Media reads the photos, so the register compares them with a camera's record only through
    this view and never opens a photo (D-1038, D-1057).
    """

    def camera_names_of_last_card(self, camera: CameraId) -> CameraNames | None:
        """Give the make, model and serial number that the camera's last imported card names.

        Args:
            camera: The camera.

        Returns:
            The names, or None when no card of the camera is imported or its photos name nothing
            (UC-12 V6).
        """


class People(Protocol):
    """The roles and names of the organisation's members, which PeopleView reads (D-1038).

    Synchronisation and membership owns the people, so the register reads them only through this
    view and never keeps a copy.
    """

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that a person holds now.

        Args:
            person: The member.

        Returns:
            The roles; empty for a person who holds none.
        """

    def display_name_of(self, person: PersonId) -> str:
        """Give the name that the organisation shows for a member (D-928).

        Args:
            person: The member.

        Returns:
            The member's display name, empty for a member who has none.
        """


class FinalSpecies(Protocol):
    """The species of a survey's fields at Final, which Annotation's file names (D-1057)."""

    def species_at_final(self, survey: SurveyId) -> list[str]:
        """Give the species that a field at Final names in the survey's sequences, to date (D-607).

        Args:
            survey: The survey.

        Returns:
            Each species' scientific name; a field still Open never adds one (UC-35
            main-retrieve.2).
        """


class DeploymentWork(Protocol):
    """What Annotation holds of the work on a deployment's sequences, which its views give.

    The register only reads these counts; Annotation derives them from its own file (D-1057).
    """

    def sequence_counts(self, deployment: DeploymentId) -> list[SequenceStateCount]:
        """Count the deployment's sequences by annotation state (UC-13 Retrieve, step 1).

        Args:
            deployment: The deployment.

        Returns:
            One count for each state that holds a sequence.
        """

    def answer_count(self, deployment: DeploymentId) -> int:
        """Count the answers in force on the deployment's sequences (UC-13 E3.1).

        Args:
            deployment: The deployment.

        Returns:
            The number of answers that count now, zero before any is given.
        """

    def open_batch_holds(self, deployment: DeploymentId) -> list[OpenBatchHold]:
        """Count, for each open batch, the deployment's sequences that it holds (UC-13 E3.1).

        Args:
            deployment: The deployment.

        Returns:
            One item for each open batch that holds a sequence of the deployment.
        """


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One field per outside service it uses.
class RegisterPorts:
    """What the Field register's service needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record and each check (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        organisations: The organisation of the data folder.
        cards: The cards that Media has imported.
        confirmed_times: The confirmed times of each deployment's media.
        media: The count and the first time of each deployment's media, and the count inside a
            period without work (D-667).
        work: The sequences, answers and open batches of each deployment, which Annotation holds.
        people: The roles and display names of the members, which shape what a survey shows.
        answers: The species of each survey's fields at Final.
        photo_names: The make, model and serial number that each camera's last card names.
        epicollect: The organisation's Epicollect project, read only (D-363).
        secrets: This computer's secure store, which keeps the client secret (D-677).
        coordinators_folder: The coordinators' folder, which keeps the client secret and the
            values of an import that only coordinators read (D-354, D-874).
        reads: The record of each object that each person last read or changed, which the
            refusals of UC-12 E5, UC-13 E7 and UC-35 E5 compare with the object's current one.
        far_from_others_km: The distance past which a new station's coordinates need the
            coordinator's confirmation (UC-13 E4).
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    organisations: Organisations
    cards: ImportedCards
    confirmed_times: ConfirmedTimes
    media: DeploymentMedia
    work: DeploymentWork
    people: People
    answers: FinalSpecies
    photo_names: PhotoCameraNames
    epicollect: EpicollectPort
    secrets: SecretStore
    coordinators_folder: CoordinatorsFolder
    reads: SeenVersions[EditedObject, RecordId | None]
    far_from_others_km: float = FAR_FROM_OTHER_DEPLOYMENTS_KM
