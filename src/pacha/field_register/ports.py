"""The ports of the Field register: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from typing import Protocol

from pacha.field_register.domain import Entry
from pacha.shared_kernel.dtos import FormQuestion, ImportRequest, Position
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.identifiers import CameraId, EpicollectEntryId, StationId
from pacha.shared_kernel.values import Interval


class SecretStore(Protocol):
    """Hides the secret store behind a protocol, so a test plugs in a fake.

    Design source: D-354, D-677: the client secret lives in the computer's secure store.
    """

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: connect_epicollect_project 5.
        """

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: replace_epicollect_client_app 6.
        """

    def remove_secret(self) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: disconnect_epicollect_project 5.
        """


class EpicollectPort(Protocol):
    """Hides the epicollect behind a protocol, so a test plugs in a fake.

    Design source: D-363: Epicollect5 through its read-only interface; anticorruption layer of the
    context map.
    """

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: connect_epicollect_project 3 and replace_epicollect_client_app 4.
        """

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_existing_registration 4.
        """

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_import_preview 3 and list_visit_answer_changes 3.
        """

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_changed_questions 3 and list_form_questions 2.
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

        Steps that call it: list_card_entries 3 and list_unregistered_entries 3.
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
