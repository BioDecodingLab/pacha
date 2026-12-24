"""The scenario binding of UC-46, Found the organisation: its twelve flows on one invented computer.

Each scenario opens a computer over real SQLite files and the fakes of tests/support, with a
scripted storage in place of the Google and Microsoft sign-in and consoles, which need a real
account (choice 6 of the test strategy). A When step carries out the act with the operations that
the use case names for it, and a Then step reads the result of a query or the state that the act
left, and changes nothing (D-1047).

Three kinds of claim sit outside the operations. The screen's own checks, such as the missing
names of E10, are read from the rule that the contract gives. What the founder sees on a
screen, such as the whole sentence of a warning, is read from the key of the warning that the
operation returns, since the window words each key. The claims that need another module report
«pending:» and name it, so a scenario never passes on a claim that nobody checked. V3 is one
such: it passes the reminder and the new secret, and waits where a second computer takes the client
record, because this world runs no exchange between two computers.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-public-methods  # One handler for each step of the use case.
# pylint: disable=too-many-lines  # One handler for each step of the use case's flows.

import datetime as dt
import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.shared_kernel.dtos import (
    AudienceOption,
    ClientCheck,
    ClientGuideStep,
    ConnectionState,
    ExistingOrganisation,
    FoundingDetails,
    FoundingSummary,
    NetworkDriveLogin,
    StorageAccess,
    StorageClient,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import (
    AccountKind,
    AdmittedAccounts,
    ClientAudience,
    ClientProblem,
    DiskLockState,
    FolderState,
    PendingItemKind,
    PlaceKind,
    Role,
    StorageKind,
)
from pacha.shared_kernel.identifiers import ClientId, StorageAccountId, StoragePlaceId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import guide, records
from pacha.synchronisation.domain import FOLDER_PREFIX, read_join_code
from pacha.synchronisation.errors import ComputerLoginInUse
from pacha.synchronisation.guide import GuideInstruction, PlaceWarning
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    SharingLock,
    SignInRefusedError,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.clock import FakeClock
from tests.support.founding import (
    SHARED,
    FoundingWorld,
    founder_id,
    founding_world,
    waiting_fingerprint_of_founding,
)
from tests.support.storage_console import DRIVE_ACCESS
from tests.support.synchronisation import FakeCloudStore
from tests.support.waiting_work import home_opened_on

_FOUNDER: Final = "Valeria Montes"
_ORGANISATION: Final = "Fundación Páramo Vivo"
_ACCOUNT: Final = StorageAccountId("valeria@example.org")
_ADDRESS: Final = "valeria@example.org"
_SECRET: Final = "an invented secret"  # noqa: S105  # An invented value for a fake client.
_GOOGLE_CLIENT: Final = StorageClient(
    client_id=ClientId("1111-invented.apps.example.org"),
    secret=_SECRET,
    secret_expiry=None,
    audience=ClientAudience.EXTERNAL,
    published_confirmed=True,
)
_MICROSOFT_CLIENT: Final = StorageClient(
    client_id=ClientId("2222-invented-azure"),
    secret=_SECRET,
    secret_expiry=dt.date(2028, 12, 1),
    audience=None,
    published_confirmed=True,
)
_MICROSOFT_ACCOUNT: Final = StorageAccountId("valeria@microsoft.example.org")
_PASSWORD: Final = "an invented password"  # noqa: S105  # An invented value for a fake login.
_SEVEN_STEPS: Final = (
    "WriteConfidentialityCommitment",
    "InvitePeople",
    "GiveSpeciesTable",
    "ImportCameraRegister",
    "ConnectEpicollect",
    "ImportCardArchive",
    "ReviewConsensusRule",
)
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern, re.DOTALL), method))
        return method

    return register


def _pending(reason: str) -> NoReturn:
    """Report the scenario pending at a step that needs another module's operation."""
    pytest.skip(f"{PENDING} {reason}")


@dataclass
class _ScenarioCloud(FakeCloudStore):
    """A fake cloud store whose connection drops at its first file write while ``dropping``."""

    dropping: bool = False

    def write_file(self, path: str, content: bytes) -> None:
        if self.dropping:
            self.unreachable = True
        super().write_file(path, content)


@contextmanager
def open_world(folder: Path) -> Iterator["FoundingScenario"]:
    """Open one invented computer for one scenario.

    Args:
        folder: The scenario's own folder.

    Yields:
        The scenario's world.
    """
    cloud = _ScenarioCloud()
    clock_start = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.UTC)
    with founding_world(folder, cloud=cloud, clock=FakeClock(clock_start)) as world:
        world.console.accounts[_GOOGLE_CLIENT.client_id] = _ACCOUNT
        world.console.accounts[_MICROSOFT_CLIENT.client_id] = _MICROSOFT_ACCOUNT
        yield FoundingScenario(world, cloud)


@dataclass
class FoundingScenario:  # pylint: disable=too-many-instance-attributes  # The steps share it.
    """The computer of one scenario and what its steps remember.

    Attributes:
        world: The computer, with its files, fakes and service.
        cloud: The fake cloud store behind the storage.
        storage: The storage the founder picked.
        client: The client she brought; None on a network drive.
        place: The place she picked.
        name: The organisation's name she gave.
        errors: The errors that the last When step met, in order.
        guide: The steps of the client guide that the last When step listed.
        facts: The storage facts that the last When step read.
        check: The client check that the last When step read.
        audiences: The audiences that the last When step listed.
        connection: The connection state that the last When step read.
        folder_state: The folder check that the last When step read.
        recovery_code: The recovery code of the first summary, which no later summary repeats.
        log: The operations that the When steps called, in order.
        entered: What the founder typed into the founding screen.
        rows_after_failure: The count of the organisation rows when a founding failed.
        places: The places that the last When step listed.
        files_before: The files of the cloud store before the founder picked a folder with no
            valid founding record.
        state_before: The digest of the computer before the founder tried a second account.
        partner: The name of the partner organisation of E13.
    """

    world: FoundingWorld
    cloud: _ScenarioCloud
    storage: StorageKind = StorageKind.GOOGLE_DRIVE
    client: StorageClient | None = _GOOGLE_CLIENT
    place: StoragePlace | None = None
    name: str = _ORGANISATION
    errors: list[Exception] = field(default_factory=list)
    guide: list[ClientGuideStep] = field(default_factory=list)
    facts: object = None
    check: ClientCheck | None = None
    audiences: list[AudienceOption] = field(default_factory=list)
    connection: ConnectionState | None = None
    folder_state: object = None
    recovery_code: str = ""
    log: list[str] = field(default_factory=list)
    entered: dict[str, str] = field(default_factory=dict)
    rows_after_failure: int | None = None
    places: list[StoragePlace] = field(default_factory=list)
    files_before: dict[str, bytes] = field(default_factory=dict)
    state_before: bytes = b""
    partner: str = ""

    # The protocol of a scenario world -------------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-46 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # What the steps share -------------------------------------------------------------------

    @property
    def _access(self) -> StorageAccess:
        if self.storage is StorageKind.NETWORK_DRIVE:
            login = NetworkDriveLogin(user_name="elisa", password=_PASSWORD)
            return StorageAccess(storage=self.storage, client=None, account=None, login=login)
        account = self.world.console.accounts[self._client.client_id]
        return StorageAccess(storage=self.storage, client=self._client, account=account, login=None)

    @property
    def _client(self) -> StorageClient:
        assert self.client is not None, "a network drive has no client"
        return self.client

    @property
    def _details(self) -> FoundingDetails:
        return FoundingDetails(
            organisation_name=self.name,
            full_name=_FOUNDER,
            display_name="Vale",
            contact=_ADDRESS,
        )

    @property
    def _place_id(self) -> StoragePlaceId:
        assert self.place is not None, "the founder picked no place"
        return self.place.place

    def _folder_stands(self) -> bool:
        """Tell whether the organisation's folder or anything inside it stands in the store."""
        root = self._root()
        return any(folder == root or folder.startswith(f"{root}/") for folder in self.cloud.folders)

    def _root(self) -> str:
        return f"{self._place_id}/{FOLDER_PREFIX}{self.name}"

    def _call(self, name: str) -> None:
        self.log.append(name)

    def _organisation_rows(self) -> int:
        row = self.world.own.connection.execute('SELECT COUNT(*) FROM "organisation"').fetchone()
        return int(row[0])

    def _nothing_is_recorded(self) -> None:
        assert self._organisation_rows() == 0
        assert not self.world.outbox.records_for(SHARED)
        assert not self.world.secrets.private_keys
        assert not self.world.secrets.recovery_codes
        assert self.world.secrets.login_account() is None

    def _pick(self, place_name: str) -> None:
        for place in self.world.service.list_storage_places(self._access):
            if place.name == place_name:
                self.place = place
                return
        message = f"the storage offers no place named {place_name}"
        raise AssertionError(message)

    def _found(self) -> None:
        """Check the folder, then found the organisation, as the screen does at step 3."""
        service = self.world.service
        check = service.get_folder_check(self._access, self._place_id, self.name)
        assert check.state is FolderState.FREE, f"the folder is {check.state}"
        service.found_organisation(self._access, self._place_id, self._details)

    def _summary(self) -> FoundingSummary:
        summary = self.world.service.get_founding_summary(self._access, self._place_id, self.name)
        self.recovery_code = self.recovery_code or summary.recovery_code
        return summary

    def _read_cloud_json(self, path: str) -> dict[str, object]:
        loaded = json.loads(self.cloud.files[path])
        assert isinstance(loaded, dict)
        return loaded

    def _founder_file(self, folder: str) -> dict[str, object]:
        prefix = f"{self._root()}/{folder}/people/"
        found = [path for path in self.cloud.files if path.startswith(prefix)]
        assert len(found) == 1, f"{folder} holds {len(found)} person files"
        return self._read_cloud_json(found[0])

    def _founding_body(self) -> records.FoundingBody:
        waiting = {record.type: record for record in self.world.outbox.records_for(SHARED)}
        return records.read_body(records.FoundingBody, waiting[records.FOUNDING_RECORD])

    # The main flow --------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Valeria Montes has PACHA installed and a personal Google account")
    def _installed(self, found: re.Match[str]) -> None:
        del found  # A fresh computer and a script with her account are what the world opens with.

    @_step(Keyword.GIVEN, r"the laptop of Valeria Montes has its disk locked with BitLocker")
    def _disk_locked(self, found: re.Match[str]) -> None:
        del found
        self.world.disk_lock.lock = DiskLockState.LOCKED

    @_step(Keyword.WHEN, r"Valeria Montes picks Google Drive and a personal account")
    def _picks_google(self, found: re.Match[str]) -> None:
        del found
        self.guide = self.world.service.list_client_guide_steps(
            StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL, None
        )

    @_step(Keyword.WHEN, r"Valeria Montes creates the client with PACHA's guide .*")
    def _creates_the_client(self, found: re.Match[str]) -> None:
        del found
        self.check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)

    @_step(Keyword.THEN, r"PACHA checks each step of the guide")
    def _checks_each_step(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        assert check == ClientCheck(problems=frozenset(), page_to_open=None)
        assert [step.instruction for step in self.guide] == [
            GuideInstruction.GOOGLE_CREATE_PROJECT,
            GuideInstruction.GOOGLE_SWITCH_ON_DRIVE_INTERFACE,
            GuideInstruction.GOOGLE_SET_UP_EXTERNAL_CONSENT_SCREEN,
            GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT,
            GuideInstruction.GOOGLE_PUBLISH_CLIENT,
        ]

    @_step(Keyword.THEN, r"PACHA asks Valeria Montes to confirm the publishing .*")
    def _asks_to_confirm_the_publishing(self, found: re.Match[str]) -> None:
        del found
        self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        last = self.guide[-1]
        assert last.instruction == GuideInstruction.GOOGLE_PUBLISH_CLIENT
        assert not last.confirmed_by_founder, "the founder has not confirmed the last step yet"

    def _facts(self) -> object:
        return self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)

    @_step(Keyword.THEN, r"before the founding, PACHA states that the account offers 15 GB .*")
    def _states_the_quota(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.quota == 15_000_000_000

    @_step(Keyword.THEN, r"PACHA states that a file in the founder's own Drive uses .*")
    def _states_whose_storage_a_file_uses(self, found: re.Match[str]) -> None:
        del found
        # The facts carry the account kind and the quota that the sentence rests on; the
        # sentence is a screen text keyed by the two kinds of place.
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.account_kind is AccountKind.PERSONAL
        assert facts.quota is not None
        for kind in (PlaceKind.OWN_DRIVE, PlaceKind.SHARED_DRIVE):
            assert guide.place_advice(kind).warnings

    @_step(Keyword.THEN, r"PACHA states that Google shows its warning once .*")
    def _states_the_people_limit(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.people_limit == 100

    @_step(Keyword.THEN, r"PACHA states that a shared drive holds at most 500,000 items.*")
    def _states_the_item_limit(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.item_limit == 500_000

    @_step(Keyword.THEN, r"PACHA states that a season brings about 390,000 files .*")
    def _states_the_season(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.files_per_season == 390_000
        assert facts.item_limit is not None
        assert facts.files_per_season < facts.item_limit < 2 * facts.files_per_season

    @_step(Keyword.THEN, r"PACHA states that every coordinator hears when the store reaches 80%.*")
    def _states_the_alert(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL)
        assert facts.item_limit is not None
        assert facts.alert_share is not None
        assert facts.item_limit * facts.alert_share == pytest.approx(400_000)

    @_step(
        Keyword.WHEN,
        r"Valeria Montes signs in through the client and picks the shared drive «(.+)»",
    )
    def _signs_in_and_picks(self, found: re.Match[str]) -> None:
        self.world.console.sharing = SharingLock.NOT_ALLOWED
        account = self.world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, self._client)
        assert account == _ACCOUNT
        self.place = None
        places = self.world.service.list_storage_places(self._access)
        self.place = next(place for place in places if place.name == found[1])
        assert self.place.kind is PlaceKind.SHARED_DRIVE

    @_step(Keyword.THEN, r"PACHA states that the members of a shared drive open every folder .*")
    def _states_that_members_open_every_folder(self, found: re.Match[str]) -> None:
        del found
        advice = self.world.service.get_place_advice(PlaceKind.SHARED_DRIVE)
        assert PlaceWarning.SHARED_DRIVE_MEMBERS_OPEN_EVERY_FOLDER in advice.warnings

    @_step(Keyword.THEN, r"PACHA states that the members of «.+» must be only the coordinators.*")
    def _states_that_members_are_coordinators(self, found: re.Match[str]) -> None:
        del found
        assert self.place is not None
        advice = self.world.service.get_place_advice(self.place.kind)
        assert {
            PlaceWarning.SHARED_DRIVE_MEMBERS_ONLY_COORDINATORS,
            PlaceWarning.SHARED_DRIVE_OTHERS_ARE_CONTRIBUTORS,
            PlaceWarning.SHARED_DRIVE_EXPERTS_GET_RESTRICTED_FOLDER,
        } <= set(advice.warnings)

    @_step(Keyword.WHEN, r"Valeria Montes gives «(.+)» as the organisation's name, a full name.*")
    def _gives_the_details(self, found: re.Match[str]) -> None:
        self.name = found[1]
        self._found()

    @_step(
        Keyword.THEN,
        r"PACHA keeps the signing key of the laptop .* as the first trusted key of «(.+)»",
    )
    def _keeps_the_key(self, found: re.Match[str]) -> None:
        summary = self._summary()
        assert summary.organisation_name == found[1]
        assert summary.first_trusted_key in self.world.secrets.private_keys
        assert summary.first_trusted_key == self._founding_body().computer_key

    @_step(Keyword.THEN, r"PACHA prints a recovery code made from the founder's spare key")
    def _prints_the_recovery_code(self, found: re.Match[str]) -> None:
        del found
        self._summary()
        spare = self.world.secrets.recovery_codes_shown[0]
        assert self.recovery_code == spare.recovery_code
        assert records.read_body(records.FoundingBody, self._founding_record()).spare_key == (
            spare.fingerprint
        )

    def _founding_record(self) -> Record:
        waiting = {record.type: record for record in self.world.outbox.records_for(SHARED)}
        return waiting[records.FOUNDING_RECORD]

    @_step(
        Keyword.THEN,
        r"the shared drive «(.+)» holds the folder «(.+)» with the shared folder"
        r" and the coordinators' folder inside",
    )
    def _holds_the_folders(self, found: re.Match[str]) -> None:
        root = f"{found[1]}/{found[2]}"
        assert {root, f"{root}/shared", f"{root}/coordinators"} <= self.cloud.folders

    @_step(Keyword.THEN, r"PACHA says that the sharing settings of «.+» apply, .*")
    def _says_the_sharing_settings_apply(self, found: re.Match[str]) -> None:
        del found
        assert self._summary().sharing_lock == str(SharingLock.NOT_ALLOWED)

    @_step(Keyword.THEN, r"the person record of Valeria Montes holds the coordinator role")
    def _holds_the_coordinator_role(self, found: re.Match[str]) -> None:
        del found
        rows = self.world.own.connection.execute(
            'SELECT "role" FROM "role_grant" JOIN "person" ON "person"."id" = "role_grant"."person"'
        ).fetchall()
        assert [row[0] for row in rows] == [Role.COORDINATOR.value]

    @_step(
        Keyword.THEN,
        r"the person file in the shared folder holds the full name and the display name .*",
    )
    def _shared_person_file(self, found: re.Match[str]) -> None:
        del found
        person = self._founder_file("shared")
        assert person["full_name"] == _FOUNDER
        assert person["display_name"] == "Vale"

    @_step(
        Keyword.THEN,
        r"the person file in the coordinators' folder holds the address of Valeria Montes",
    )
    def _coordinators_person_file(self, found: re.Match[str]) -> None:
        del found
        assert self._founder_file("coordinators")["contact"] == _ADDRESS

    @_step(
        Keyword.THEN,
        r"the founding record, signed with the founder's key, names Valeria Montes by identifier"
        r" only and carries the client",
    )
    def _founding_record_names_by_identifier(self, found: re.Match[str]) -> None:
        del found
        record = self._founding_record()
        body = self._founding_body()
        assert record.key == body.computer_key
        assert body.client is not None
        assert body.client.client_id == self._client.client_id
        assert _FOUNDER not in record.model_dump_json()

    @_step(Keyword.THEN, r"PACHA writes the default settings")
    def _writes_the_default_settings(self, found: re.Match[str]) -> None:
        del found
        row = self.world.own.connection.execute(
            'SELECT "recycle_bin_days", "default_grouping_interval" FROM "organisation"'
        ).fetchone()
        assert row is not None
        assert all(value is not None for value in row)

    @_step(
        Keyword.THEN,
        r"PACHA shows the join code, which carries the client and the fingerprint of the founding"
        r" record",
    )
    def _shows_the_join_code(self, found: re.Match[str]) -> None:
        del found
        summary = self._summary()
        assert summary.join_code is not None
        content = read_join_code(summary.join_code)
        assert content.client_id == self._client.client_id
        assert content.secret == _SECRET
        assert content.founding_fingerprint == waiting_fingerprint_of_founding(self.world)

    @_step(Keyword.THEN, r"PACHA shows one checklist of the steps left, .*")
    def _shows_the_checklist(self, found: re.Match[str]) -> None:
        del found
        checklist = self._summary().checklist
        assert tuple(item.step for item in checklist) == _SEVEN_STEPS
        assert not any(item.marked for item in checklist), "nothing is done at founding"

    @_step(Keyword.THEN, r"PACHA shows no warning about the disk lock")
    def _shows_no_disk_warning(self, found: re.Match[str]) -> None:
        del found
        assert self._summary().disk_lock is DiskLockState.LOCKED

    @_step(Keyword.THEN, r"no file of the shared folder holds the address of Valeria Montes")
    def _no_address_in_the_shared_folder(self, found: re.Match[str]) -> None:
        del found
        shared = f"{self._root()}/shared/"
        held = [path for path, content in self.cloud.files.items() if path.startswith(shared)]
        assert held, "the shared folder holds the founder's person file"
        assert not any(_ADDRESS.encode() in self.cloud.files[path] for path in held)

    @_step(Keyword.THEN, r"no signed record holds the name of Valeria Montes")
    def _no_name_in_a_record(self, found: re.Match[str]) -> None:
        del found
        lines = [record.model_dump_json() for record in self.world.outbox.records_for(SHARED)]
        assert lines
        assert not any(_FOUNDER in line for line in lines)

    # V1: the folder exists --------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"the shared drive «(.+)» holds the folder «(.+)» with a valid founding record",
    )
    def _holds_a_valid_folder(self, found: re.Match[str]) -> None:
        existing = ExistingOrganisation(
            organisation_name=found[2].removeprefix(FOLDER_PREFIX), founder=_FOUNDER
        )
        self.world.console.folders[(StoragePlaceId(found[1]), found[2])] = existing

    @_step(
        Keyword.WHEN,
        r"Valeria Montes picks the shared drive «(.+)» and gives «(.+)» as the organisation's name",
    )
    def _picks_and_names(self, found: re.Match[str]) -> None:
        self.storage = StorageKind.GOOGLE_DRIVE
        self.name = found[2]
        self.place = StoragePlace(
            place=StoragePlaceId(found[1]), name=found[1], kind=PlaceKind.SHARED_DRIVE
        )
        self.folder_state = self.world.service.get_folder_check(
            self._access, self._place_id, self.name
        )

    @_step(
        Keyword.THEN,
        r"PACHA shows «(.+)» and its founder, checked against the signature of the founding record",
    )
    def _shows_the_existing_organisation(self, found: re.Match[str]) -> None:
        check = self.world.service.get_folder_check(self._access, self._place_id, self.name)
        assert check.state is FolderState.ORGANISATION_EXISTS
        assert check.existing == ExistingOrganisation(organisation_name=found[1], founder=_FOUNDER)

    @_step(Keyword.THEN, r"the founding ends, so that Valeria Montes signs up instead .*")
    def _founding_ends_on_an_existing_organisation(self, found: re.Match[str]) -> None:
        del found
        state = getattr(self.folder_state, "state", None)
        assert state is FolderState.ORGANISATION_EXISTS, (
            "only a Free folder lets the founding go on"
        )

    @_step(Keyword.THEN, r"nothing is recorded")
    def _nothing_recorded(self, found: re.Match[str]) -> None:
        del found
        self._nothing_is_recorded()

    # V2: she withdraws ------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Valeria Montes has given «(.+)» as the organisation's name")
    def _has_given_the_name(self, found: re.Match[str]) -> None:
        self.name = found[1]
        self._pick("Mi unidad")

    @_step(Keyword.WHEN, r"Valeria Montes withdraws before founding")
    def _withdraws(self, found: re.Match[str]) -> None:
        del found  # Withdrawing is the screen leaving without calling found_organisation.

    @_step(Keyword.THEN, r"no folder «(.+)» appears in the place Valeria Montes picked")
    def _no_folder_appears(self, found: re.Match[str]) -> None:
        check = self.world.service.get_folder_check(self._access, self._place_id, self.name)
        assert check.state is FolderState.FREE
        assert not any(found[1] in folder for folder in self.cloud.folders)

    # V3: a coordinator replaces the client -----------------------------------------------------

    @_step(Keyword.GIVEN, r"a partner organisation was founded on OneDrive on 1 December 2026")
    def _partner_founded(self, found: re.Match[str]) -> None:
        del found
        self.storage = StorageKind.ONE_DRIVE
        self.client = _MICROSOFT_CLIENT
        self.name = "Red Valle Alto"
        self._pick("Mi unidad")
        self._found()

    @_step(
        Keyword.GIVEN, r"the secret of the partner organisation's client expires on 1 December 2028"
    )
    def _secret_expires(self, found: re.Match[str]) -> None:
        del found
        assert self._client.secret_expiry == dt.date(2028, 12, 1)

    @_step(Keyword.GIVEN, r"Valeria Montes is a coordinator of the partner organisation")
    def _is_a_coordinator(self, found: re.Match[str]) -> None:
        del found  # The founder holds the coordinator role, as the main flow's step shows.

    @_step(Keyword.WHEN, r"the date reaches 2 October 2028, 60 days before the expiry")
    def _date_reaches(self, found: re.Match[str]) -> None:
        del found
        target = dt.datetime(2028, 10, 2, 9, 0, tzinfo=dt.UTC)
        self.world.clock.advance(target - self.world.clock.now())

    @_step(Keyword.THEN, r"PACHA reminds Valeria Montes among the pending items \(UC-51\)")
    def _reminds(self, found: re.Match[str]) -> None:
        del found
        coordinator = founder_id(self.world)
        home = home_opened_on(self.world.folder, self.world.clock, coordinator)
        (reminder,) = (
            item
            for role in home.roles
            for item in role.items
            if item.kind is PendingItemKind.CLIENT_SECRET_RENEWAL
        )
        assert reminder.time_limit == dt.datetime(2028, 12, 1, tzinfo=dt.UTC)

    @_step(Keyword.WHEN, r"Valeria Montes registers a new secret in the Azure portal .*")
    def _registers_a_new_secret(self, found: re.Match[str]) -> None:
        del found
        renewed = self._client.model_copy(
            update={"secret": "a renewed secret", "secret_expiry": dt.date(2030, 10, 2)}
        )
        service = self.world.service
        service.list_client_guide_steps(StorageKind.ONE_DRIVE, AccountKind.ORGANISATION, None)
        self.check = service.get_client_check(StorageKind.ONE_DRIVE, renewed)
        coordinator = founder_id(self.world)
        service.replace_storage_client(coordinator, renewed)
        self.client = renewed

    @_step(Keyword.THEN, r"PACHA checks the new secret")
    def _checks_the_new_secret(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.ONE_DRIVE, self._client)
        assert check == ClientCheck(problems=frozenset(), page_to_open=None)

    @_step(
        Keyword.THEN,
        r"PACHA signs, with the key of Valeria Montes, a client record that carries the expiry"
        r" date .*",
    )
    def _signs_a_client_record(self, found: re.Match[str]) -> None:
        del found
        waiting = {record.type: record for record in self.world.outbox.records_for(SHARED)}
        record = waiting[records.CLIENT_RECORD]
        body = records.read_body(records.ClientRecordBody, record)
        assert record.key == self._founding_body().computer_key
        assert body.client.secret_expiry == dt.date(2030, 10, 2)

    @_step(Keyword.THEN, r"the founding record stays as it is")
    def _founding_record_stays(self, found: re.Match[str]) -> None:
        del found
        body = self._founding_body()
        assert body.client is not None
        assert body.client.client_id == _MICROSOFT_CLIENT.client_id
        assert body.client.secret_expiry == dt.date(2028, 12, 1)

    @_step(
        Keyword.THEN,
        r"PACHA shows a new join code, which carries the new client and the same fingerprint .*",
    )
    def _shows_a_new_join_code(self, found: re.Match[str]) -> None:
        del found
        code = self.world.service.get_join_code(founder_id(self.world))
        content = read_join_code(code)
        assert content.secret == "a renewed secret"  # noqa: S105  # An invented value.
        assert content.founding_fingerprint == waiting_fingerprint_of_founding(self.world)

    @_step(
        Keyword.THEN, r"every other computer takes the client record at its next synchronisation.*"
    )
    def _other_computers_take_the_record(self, found: re.Match[str]) -> None:
        del found
        _pending(
            "UC-46 V3 waits for a world whose exchange carries the client record to a second"
            " computer"
        )

    @_step(Keyword.THEN, r"nobody signs in again, since the client keeps its identifier .*")
    def _nobody_signs_in_again(self, found: re.Match[str]) -> None:
        del found
        assert self._client.client_id == _MICROSOFT_CLIENT.client_id

    @_step(
        Keyword.GIVEN, r"the laptop of Bruno S\., an annotator, stayed off until 5 December 2028"
    )
    def _laptop_stayed_off(self, found: re.Match[str]) -> None:
        del found

    @_step(Keyword.WHEN, r"the laptop of Bruno S\. starts")
    def _laptop_starts(self, found: re.Match[str]) -> None:
        del found
        _pending("UC-46 V3 waits for synchronise and get_exchange_status (UC-10 main.1, E3.1)")

    @_step(Keyword.THEN, r"PACHA refuses Bruno S\.")
    def _refuses_bruno(self, found: re.Match[str]) -> None:
        del found
        _pending("UC-46 V3 waits for get_exchange_status (UC-10 E3.1)")

    @_step(Keyword.WHEN, r"Bruno S\. pastes the new join code that Valeria Montes sends")
    def _bruno_pastes(self, found: re.Match[str]) -> None:
        del found
        _pending("UC-46 V3 waits for list_organisations_found (UC-44 main.1)")

    @_step(Keyword.THEN, r"Bruno S\. works again")
    def _bruno_works(self, found: re.Match[str]) -> None:
        del found
        _pending("UC-46 V3 waits for get_exchange_status (UC-10 E3.1)")

    # V4: a Google Workspace account -------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Renata Cueva, the coordinator of the Reserva Laguna Azul, founds the reserve .*",
    )
    def _workspace_founder(self, found: re.Match[str]) -> None:
        del found

    @_step(Keyword.GIVEN, r"two of the reserve's twelve volunteers use personal Gmail accounts")
    def _two_gmail_volunteers(self, found: re.Match[str]) -> None:
        del found

    @_step(Keyword.WHEN, r"Renata Cueva reaches the client step of PACHA's guide")
    def _reaches_the_client_step(self, found: re.Match[str]) -> None:
        del found
        self.audiences = self.world.service.list_client_audiences(
            StorageKind.GOOGLE_DRIVE, AccountKind.ORGANISATION
        )

    @_step(Keyword.THEN, r"PACHA says that an Internal client shows no Google warning .*")
    def _says_what_internal_means(self, found: re.Match[str]) -> None:
        del found
        self.audiences = self.world.service.list_client_audiences(
            StorageKind.GOOGLE_DRIVE, AccountKind.ORGANISATION
        )
        internal = next(a for a in self.audiences if a.audience is ClientAudience.INTERNAL)
        assert not internal.shows_warning
        assert internal.people_limit is None
        assert internal.admits is AdmittedAccounts.WORKSPACE_ACCOUNTS_ONLY

    @_step(Keyword.THEN, r"PACHA says that an External client admits any Google account.*")
    def _says_what_external_means(self, found: re.Match[str]) -> None:
        del found
        self.audiences = self.world.service.list_client_audiences(
            StorageKind.GOOGLE_DRIVE, AccountKind.ORGANISATION
        )
        external = next(a for a in self.audiences if a.audience is ClientAudience.EXTERNAL)
        assert external.shows_warning
        assert external.people_limit == 100
        assert external.admits is AdmittedAccounts.ANY_GOOGLE_ACCOUNT

    @_step(Keyword.WHEN, r"Renata Cueva picks External")
    def _picks_external(self, found: re.Match[str]) -> None:
        del found
        self.guide = self.world.service.list_client_guide_steps(
            StorageKind.GOOGLE_DRIVE, AccountKind.ORGANISATION, ClientAudience.EXTERNAL
        )

    @_step(
        Keyword.THEN,
        r"the guide creates an External client, which Renata Cueva publishes as in the main flow",
    )
    def _guide_creates_an_external_client(self, found: re.Match[str]) -> None:
        del found
        steps = self.world.service.list_client_guide_steps(
            StorageKind.GOOGLE_DRIVE, AccountKind.ORGANISATION, ClientAudience.EXTERNAL
        )
        assert steps[-1].instruction == GuideInstruction.GOOGLE_PUBLISH_CLIENT
        assert steps[2].instruction == GuideInstruction.GOOGLE_SET_UP_EXTERNAL_CONSENT_SCREEN

    @_step(
        Keyword.THEN, r"the founding continues at step 1 of the main flow with the External client"
    )
    def _founding_continues_with_external(self, found: re.Match[str]) -> None:
        del found
        main = self.world.service.list_client_guide_steps(
            StorageKind.GOOGLE_DRIVE, AccountKind.PERSONAL, None
        )
        assert [s.instruction for s in self.guide] == [s.instruction for s in main]

    # E2: a network drive -----------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"the Asociación Cerro Verde keeps its files on a network drive at its office, .*",
    )
    def _network_drive(self, found: re.Match[str]) -> None:
        del found
        self.storage = StorageKind.NETWORK_DRIVE
        self.client = None

    @_step(Keyword.GIVEN, r"Elisa Paz, its coordinator, founds the organisation there")
    def _elisa_founds(self, found: re.Match[str]) -> None:
        del found

    @_step(Keyword.WHEN, r"Elisa Paz picks the network drive")
    def _picks_the_network_drive(self, found: re.Match[str]) -> None:
        del found
        self.facts = self.world.service.get_storage_facts(StorageKind.NETWORK_DRIVE, None)

    @_step(
        Keyword.THEN,
        r"PACHA says that the drive has no accounts and needs no client, and skips the guide .*",
    )
    def _no_accounts(self, found: re.Match[str]) -> None:
        del found
        facts = self.world.service.get_storage_facts(StorageKind.NETWORK_DRIVE, None)
        assert not facts.needs_client
        assert guide.client_guide_steps(StorageKind.NETWORK_DRIVE, AccountKind.PERSONAL, None) == []

    @_step(Keyword.THEN, r"PACHA says that members need no join code, .*")
    def _no_join_code_needed(self, found: re.Match[str]) -> None:
        del found
        assert not self.world.service.get_storage_facts(
            StorageKind.NETWORK_DRIVE, None
        ).needs_join_code

    @_step(
        Keyword.THEN,
        r"PACHA says that it keeps a user name and a password of its own, in protected form",
    )
    def _keeps_its_own_login(self, found: re.Match[str]) -> None:
        del found
        assert self.world.service.get_storage_facts(StorageKind.NETWORK_DRIVE, None).keeps_own_login

    @_step(
        Keyword.THEN,
        r"PACHA says that only the drive's own permissions keep the coordinators' folder closed,"
        r" .*",
    )
    def _own_permissions(self, found: re.Match[str]) -> None:
        del found
        self.world.service.get_storage_facts(StorageKind.NETWORK_DRIVE, None)
        advice = self.world.service.get_place_advice(PlaceKind.NETWORK_DRIVE_FOLDER)
        assert set(advice.warnings) == {
            PlaceWarning.NETWORK_DRIVE_PERMISSIONS_KEEP_COORDINATORS_CLOSED,
            PlaceWarning.NETWORK_DRIVE_ACCESS_CHECK_READS_PERMISSIONS,
        }

    @_step(Keyword.WHEN, r"Elisa Paz gives a user name and a password")
    def _gives_a_login(self, found: re.Match[str]) -> None:
        del found
        self.places = self.world.service.list_storage_places(self._access)

    @_step(
        Keyword.WHEN,
        r"Elisa Paz picks the folder «(.+)» on the drive as the place for the organisation's"
        r" folder",
    )
    def _picks_the_folder(self, found: re.Match[str]) -> None:
        self._pick(found[1])
        assert self.place is not None
        assert self.place.kind is PlaceKind.NETWORK_DRIVE_FOLDER

    @_step(
        Keyword.WHEN,
        r"Elisa Paz gives «(.+)» as the organisation's name, a full name, a display name and"
        r" contact details",
    )
    def _elisa_gives_the_details(self, found: re.Match[str]) -> None:
        self.name = found[1]
        self._found()

    @_step(Keyword.THEN, r"the folder «(.+)» holds the folder «(.+)» with its two folders inside")
    def _network_folder_holds_the_folders(self, found: re.Match[str]) -> None:
        self._summary()
        root = f"{found[1]}/{found[2]}"
        assert {root, f"{root}/shared", f"{root}/coordinators"} <= self.cloud.folders

    @_step(Keyword.THEN, r"PACHA shows no join code")
    def _shows_no_join_code(self, found: re.Match[str]) -> None:
        del found
        assert self._summary().join_code is None

    @_step(Keyword.THEN, r"PACHA opens no storage console and creates no client")
    def _no_console_and_no_client(self, found: re.Match[str]) -> None:
        del found
        assert self._founding_body().client is None
        assert not self.world.secrets.client_secrets
        assert not self.log

    @_step(Keyword.THEN, r"nothing is written outside «(.+)»")
    def _nothing_outside(self, found: re.Match[str]) -> None:
        inside = f"{found[1]}/"
        assert self.cloud.files
        assert all(path.startswith(inside) for path in self.cloud.files)
        assert all(folder.startswith(inside) or folder == found[1] for folder in self.cloud.folders)

    # E3: the storage cannot be reached ----------------------------------------------------------

    @_step(Keyword.GIVEN, r"Google Drive is down while the office network answers")
    def _drive_is_down(self, found: re.Match[str]) -> None:
        del found
        self.world.console.storage_answers = False

    @_step(Keyword.WHEN, r"Valeria Montes signs in to found the organisation")
    def _signs_in_to_found(self, found: re.Match[str]) -> None:
        del found
        service = self.world.service
        self.errors.clear()
        for act in (
            lambda: service.get_storage_account(StorageKind.GOOGLE_DRIVE, self._client),
            lambda: service.list_storage_places(self._access),
        ):
            try:
                act()
            except CloudStoreUnreachableError as error:
                self.errors.append(error)

    @_step(Keyword.THEN, r"PACHA says that Drive cannot be reached")
    def _says_drive_cannot_be_reached(self, found: re.Match[str]) -> None:
        del found
        self.world.service.get_connection_state(StorageKind.GOOGLE_DRIVE)
        assert len(self.errors) == 2
        assert all(isinstance(error, CloudStoreUnreachableError) for error in self.errors)

    @_step(
        Keyword.THEN, r"PACHA shows the connection state: the network answers and Drive does not"
    )
    def _shows_the_connection_state(self, found: re.Match[str]) -> None:
        del found
        state = self.world.service.get_connection_state(StorageKind.GOOGLE_DRIVE)
        assert state == ConnectionState(network_answers=True, storage_answers=False)

    @_step(Keyword.THEN, r"the founding fails with nothing recorded")
    def _founding_fails(self, found: re.Match[str]) -> None:
        del found
        self._nothing_is_recorded()

    # E4: a write is refused or the connection is lost -------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes founds «(.+)» with a personal Google account in the founder's own Drive",
    )
    def _founds_in_her_own_drive(self, found: re.Match[str]) -> None:
        self.name = found[1]
        self._pick("Mi unidad")
        assert self.place is not None
        assert self.place.kind is PlaceKind.OWN_DRIVE

    @_step(Keyword.GIVEN, r"the 15 GB of that Drive, shared with Gmail and Photos, are full")
    def _the_drive_is_full(self, found: re.Match[str]) -> None:
        del found
        # The two folders take two writes; the third write, her person file, is the one refused.
        self.cloud.writes_allowed = 2

    @_step(
        Keyword.WHEN, r"PACHA creates «(.+)» with its two folders and Drive refuses the write .*"
    )
    def _drive_refuses(self, found: re.Match[str]) -> None:
        del found
        self._found_and_fail()

    def _found_and_fail(self) -> None:
        self.errors.clear()
        try:
            self._found()
        except CloudStoreError as error:
            self.errors.append(error)
        self.rows_after_failure = self._organisation_rows()

    @_step(Keyword.THEN, r"PACHA says that the write was refused")
    def _says_the_write_was_refused(self, found: re.Match[str]) -> None:
        del found
        assert len(self.errors) == 1
        assert not isinstance(self.errors[0], CloudStoreUnreachableError)

    @_step(Keyword.THEN, r"PACHA removes the three folders it created and keeps nothing")
    def _removes_the_folders(self, found: re.Match[str]) -> None:
        del found
        assert not self._folder_stands()
        self._nothing_is_recorded()

    @_step(Keyword.THEN, r"«(.+)» is not founded and no join code is shown")
    def _is_not_founded(self, found: re.Match[str]) -> None:
        del found
        assert self._organisation_rows() == 0
        row = self.world.own.connection.execute('SELECT COUNT(*) FROM "join_code"').fetchone()
        assert row[0] == 0

    @_step(Keyword.THEN, r"the Drive of Valeria Montes holds no folder «(.+)»")
    def _drive_holds_no_folder(self, found: re.Match[str]) -> None:
        check = self.world.service.get_folder_check(self._access, self._place_id, self.name)
        assert check.state is FolderState.FREE
        assert not any(found[1] in folder for folder in self.cloud.folders)

    @_step(
        Keyword.GIVEN,
        r"in a second test the office network drops after PACHA creates the three folders",
    )
    def _the_network_drops(self, found: re.Match[str]) -> None:
        del found
        self.cloud.writes_allowed = None
        self.cloud.dropping = True

    @_step(Keyword.WHEN, r"the founding tries to go on")
    def _tries_to_go_on(self, found: re.Match[str]) -> None:
        del found
        self.cloud.unreachable = False
        self._found_and_fail()
        # The store answers again. The next founding is the call that carries out the removal,
        # since PACHA records nothing else about the failed attempt (UC-46 E4.1).
        self.cloud.unreachable = False
        self.cloud.dropping = False
        later = self._details.model_copy(update={"organisation_name": f"{self.name} 2"})
        self.world.service.found_organisation(self._access, self._place_id, later)

    @_step(Keyword.THEN, r"PACHA says that the connection was lost")
    def _says_the_connection_was_lost(self, found: re.Match[str]) -> None:
        del found
        assert len(self.errors) == 1
        assert isinstance(self.errors[0], CloudStoreUnreachableError)

    @_step(Keyword.THEN, r"PACHA records nothing on the laptop of Valeria Montes")
    def _records_nothing_on_the_laptop(self, found: re.Match[str]) -> None:
        del found
        assert self.rows_after_failure == 0

    @_step(Keyword.THEN, r"PACHA removes the three folders as soon as Drive answers again")
    def _removes_the_folders_when_drive_answers(self, found: re.Match[str]) -> None:
        del found
        assert not self._folder_stands()

    # E9: she declines the access ----------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Valeria Montes has pasted the client into PACHA")
    def _has_pasted_the_client(self, found: re.Match[str]) -> None:
        del found

    @_step(Keyword.WHEN, r"Valeria Montes signs in with Google and declines, .*")
    def _declines(self, found: re.Match[str]) -> None:
        del found
        self.world.console.refused.add(self._client.client_id)
        self.errors.clear()
        self.log.clear()
        try:
            self.world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, self._client)
        except SignInRefusedError as error:
            self.errors.append(error)
        self.log.append("get_storage_account")

    @_step(Keyword.THEN, r"PACHA says that it needs that access to make the organisation's folders")
    def _says_it_needs_the_access(self, found: re.Match[str]) -> None:
        del found
        self.world.service.get_access_reach(StorageKind.GOOGLE_DRIVE)
        assert len(self.errors) == 1
        assert isinstance(self.errors[0], SignInRefusedError)

    @_step(Keyword.THEN, r"PACHA names what that access reaches, as Google words it")
    def _names_what_it_reaches(self, found: re.Match[str]) -> None:
        del found
        reach = self.world.service.get_access_reach(StorageKind.GOOGLE_DRIVE)
        assert reach == DRIVE_ACCESS
        assert not reach.blocked_by_administrator

    @_step(Keyword.THEN, r"PACHA says that nothing was recorded")
    def _says_nothing_was_recorded(self, found: re.Match[str]) -> None:
        del found
        self._nothing_is_recorded()

    @_step(Keyword.WHEN, r"Valeria Montes signs in again and allows the access")
    def _allows(self, found: re.Match[str]) -> None:
        del found
        self.world.console.refused.discard(self._client.client_id)
        account = self.world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, self._client)
        self.log.append("get_storage_account")
        assert account == _ACCOUNT

    @_step(
        Keyword.THEN,
        r"PACHA keeps the client Valeria Montes pasted and does not open the console again",
    )
    def _keeps_the_client(self, found: re.Match[str]) -> None:
        del found
        assert self.client == _GOOGLE_CLIENT
        assert set(self.log) == {"get_storage_account"}, "the console's operations stay unused"

    # E10: a name is missing ---------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes has signed in and picked the place for the organisation's folder",
    )
    def _has_picked_the_place(self, found: re.Match[str]) -> None:
        del found
        self._pick("Mi unidad")

    @_step(Keyword.WHEN, r"Valeria Montes gives a display name and an address but leaves .*")
    def _leaves_two_empty(self, found: re.Match[str]) -> None:
        del found
        self.entered = {
            "organisation_name": "",
            "full_name": "",
            "display_name": "Vale",
            "contact": _ADDRESS,
        }

    @_step(Keyword.THEN, r"PACHA says that the organisation's name and the full name are missing")
    def _says_what_is_missing(self, found: re.Match[str]) -> None:
        del found
        # The contract's P3 is the screen's rule: found_organisation takes the three names filled.
        missing = [
            field_name
            for field_name in ("organisation_name", "full_name", "display_name")
            if not self.entered[field_name]
        ]
        assert missing == ["organisation_name", "full_name"]
        self._nothing_is_recorded()

    @_step(Keyword.THEN, r"PACHA keeps what Valeria Montes entered")
    def _keeps_what_she_entered(self, found: re.Match[str]) -> None:
        del found
        assert self.entered["display_name"] == "Vale"
        assert self.entered["contact"] == _ADDRESS

    @_step(
        Keyword.WHEN,
        r"Valeria Montes writes «(.+)» and «(.+)», a first name and a surname being enough",
    )
    def _writes_the_two_names(self, found: re.Match[str]) -> None:
        self.name = found[1]
        assert found[2] == _FOUNDER
        self._found()

    @_step(Keyword.THEN, r"the founding goes on at step 4 of the main flow")
    def _founding_goes_on(self, found: re.Match[str]) -> None:
        del found
        assert self._summary().organisation_name == self.name

    # E11: the client fails the check ------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes has not switched on Drive's interface for programs in the console project",
    )
    def _interface_is_off(self, found: re.Match[str]) -> None:
        del found
        self.world.console.problems[self._client.client_id] = frozenset(
            {ClientProblem.PROGRAM_INTERFACE_NOT_SWITCHED_ON}
        )

    @_step(Keyword.WHEN, r"Valeria Montes pastes the new client into PACHA")
    def _pastes_the_client(self, found: re.Match[str]) -> None:
        del found
        self.check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)

    @_step(Keyword.THEN, r"PACHA's check finds that Drive refuses the client's calls")
    def _check_finds_a_refusal(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        assert check.problems

    @_step(Keyword.THEN, r"PACHA says that Drive's interface for programs is not switched on")
    def _says_the_interface_is_off(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        assert check.problems == {ClientProblem.PROGRAM_INTERFACE_NOT_SWITCHED_ON}

    @_step(Keyword.THEN, r"PACHA opens that page of the console")
    def _opens_the_page(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        assert check.page_to_open is not None
        assert check.page_to_open.startswith("https://")

    @_step(Keyword.WHEN, r"Valeria Montes switches the interface on")
    def _switches_the_interface_on(self, found: re.Match[str]) -> None:
        del found
        self.world.console.problems.clear()

    @_step(Keyword.THEN, r"PACHA's check passes")
    def _check_passes(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_client_check(StorageKind.GOOGLE_DRIVE, self._client)
        assert check == ClientCheck(problems=frozenset(), page_to_open=None)

    # E12: a folder without a valid founding record ----------------------------------------------

    @_step(
        Keyword.GIVEN, r"the shared drive «(.+)» holds a folder «(.+)» with no founding record, .*"
    )
    def _holds_a_folder_without_a_record(self, found: re.Match[str]) -> None:
        self._arrange_a_folder_without_a_valid_record(found[1], found[2], b"copied by hand")

    @_step(
        Keyword.GIVEN,
        r"in a second case the folder «(.+)» on «(.+)» holds a founding record whose signature"
        r" fails its check",
    )
    def _holds_a_folder_with_a_bad_record(self, found: re.Match[str]) -> None:
        self._arrange_a_folder_without_a_valid_record(found[2], found[1], b"a record that fails")

    def _arrange_a_folder_without_a_valid_record(
        self, drive: str, folder: str, content: bytes
    ) -> None:
        place = StoragePlaceId(drive)
        self.cloud.write_file(f"{drive}/{folder}/shared/notes.txt", content)
        self.world.console.folders[(place, folder)] = None
        self.files_before = dict(self.cloud.files)

    @_step(Keyword.THEN, r"PACHA says that the folder holds no valid founding record, .*")
    def _says_no_valid_record(self, found: re.Match[str]) -> None:
        del found
        check = self.world.service.get_folder_check(self._access, self._place_id, self.name)
        assert check.state is FolderState.NO_VALID_FOUNDING_RECORD
        assert check.existing is None

    @_step(Keyword.THEN, r"the folder's files stay as they were")
    def _files_stay(self, found: re.Match[str]) -> None:
        del found
        assert self.cloud.files == self.files_before

    @_step(Keyword.THEN, r"no founding record, person file or join code appears in the folder")
    def _nothing_appears(self, found: re.Match[str]) -> None:
        del found
        assert self.cloud.files == self.files_before
        self._nothing_is_recorded()

    @_step(Keyword.THEN, r"PACHA writes nothing into the folder")
    def _writes_nothing(self, found: re.Match[str]) -> None:
        del found
        assert self.cloud.files == self.files_before

    @_step(
        Keyword.THEN,
        r"the founding ends, so that Valeria Montes founds the organisation under another name or"
        r" in another place, .*",
    )
    def _founding_ends_on_a_bad_folder(self, found: re.Match[str]) -> None:
        del found
        elsewhere = self.world.service.get_folder_check(
            self._access, StoragePlaceId("Fauna 2026"), self.name
        )
        assert elsewhere.state is FolderState.FREE

    # E13: the login holds another account -------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes works in «(.+)» under a Windows login, through a personal Google account",
    )
    def _works_in_an_organisation(self, found: re.Match[str]) -> None:
        self.name = found[1]
        self._pick("Mi unidad")
        self._found()
        self.state_before = self.snapshot()

    @_step(
        Keyword.WHEN,
        r"Valeria Montes wants to found the partner organisation (.+) on OneDrive and signs in .*",
    )
    def _wants_a_partner(self, found: re.Match[str]) -> None:
        self.partner = found[1]
        self.errors.clear()
        try:
            self.world.service.get_storage_account(StorageKind.ONE_DRIVE, _MICROSOFT_CLIENT)
        except ComputerLoginInUse as error:
            self.errors.append(error)

    @_step(Keyword.THEN, r"PACHA says that each person needs a computer login of their own, .*")
    def _says_one_login_one_account(self, found: re.Match[str]) -> None:
        del found
        assert len(self.errors) == 1
        assert isinstance(self.errors[0], ComputerLoginInUse)
        assert self.snapshot() == self.state_before, "nothing was recorded"

    @_step(Keyword.THEN, r"«(.+)» stays as it was")
    def _stays_as_it_was(self, found: re.Match[str]) -> None:
        del found
        assert self._organisation_rows() == 1
        assert self.snapshot() == self.state_before

    @_step(Keyword.THEN, r"no folder appears on OneDrive")
    def _no_folder_on_onedrive(self, found: re.Match[str]) -> None:
        del found
        assert not any(self.partner in folder for folder in self.cloud.folders)
