"""The running core's folders follow the folder that this computer keeps (D-354, D-1057).

Before a founding or a sign-up no record has a folder and the exchange reaches none. Once the
folder is kept, a record of a type that only coordinators read goes to the coordinators' folder,
any other to the shared folder. ``KeptFolders`` then gives the shared folder alone, while the
running core exchanges every folder that the person's roles open (``role_folders.RoleFolders``).
The exchange names each folder alike on every computer, and it reads the room and the accesses at
the kept path, from the root of the drive that holds it, as the store reads its files.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Mapping
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Final

import pytest
import requests

from pacha.local_api.core import FOLDER_TABLE
from pacha.local_api.no_record_file_read import OrganisationFolderUnknownError
from pacha.local_api.running import KeptFolderRule, running_parts
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, StorageKind
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, StorageAccountId
from pacha.synchronisation.adapters.clock import TimeSources
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.asked_ahead import AskedAhead
from pacha.synchronisation.domain import COORDINATORS_FOLDER, ORGANISATION_FOLDER
from pacha.synchronisation.exchange_sources import KeptFolders, ThisComputersKey
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreUnreachableError, ListingOccasion, ServerTime
from pacha.synchronisation.records import Audience
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START
from tests.support.network_drive import FakeNetworkDrives
from tests.support.outside import NO_OUTSIDE
from tests.support.rclones import listening_at
from tests.support.records import sample_record
from tests.support.synchronisation import (
    FakeFieldReaders,
    FakeOrganisationFolders,
    InMemoryKeyring,
)

_ROOT: Final = "mnt/office/Proyectos/PACHA · Invented Cloud Forest Group"
_SHARED: Final = SharedFolder(folder="shared", shared_by="")
_COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="")
_NO_FIELDS: Final = FakeFieldReaders()


def test_no_record_has_a_folder_before_this_computer_founds_or_joins() -> None:
    rule = KeptFolderRule(FakeOrganisationFolders(), _NO_FIELDS)

    with pytest.raises(OrganisationFolderUnknownError, match="no folder"):
        rule.folder_of(sample_record())


def test_a_record_for_coordinators_goes_to_their_folder_and_any_other_to_the_shared() -> None:
    rule = KeptFolderRule(FakeOrganisationFolders(WholeFolder(_ROOT)), _NO_FIELDS)
    for_coordinators = min(FOLDER_TABLE)

    assert rule.folder_of(sample_record(record_type=for_coordinators)) == _COORDINATORS
    assert rule.folder_of(sample_record(record_type="Person")) == _SHARED


def test_an_answer_to_a_field_kept_to_coordinators_goes_to_their_folder() -> None:
    field = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"))
    rule = KeptFolderRule(
        FakeOrganisationFolders(WholeFolder(_ROOT)),
        FakeFieldReaders({field: FieldReaders.COORDINATORS_ONLY}),
    )
    answer = sample_record().model_copy(update={"body": {"field": str(field)}})

    assert rule.folder_of(answer) == _COORDINATORS


@pytest.mark.parametrize("record_type", ["MisplacedCopyRemoval", "FolderAccessRemoval"])
def test_a_removal_from_the_store_goes_to_the_coordinators_folder(record_type: str) -> None:
    # A removed copy names a file of the coordinators' folder, and a removed access names who
    # could open it; only coordinators read that folder (D-877, D-970).
    rule = KeptFolderRule(FakeOrganisationFolders(WholeFolder(_ROOT)), _NO_FIELDS)

    removal = sample_record(record_type=record_type)

    assert rule.folder_of(removal) == _COORDINATORS


def test_the_rule_reads_the_folder_that_a_founding_kept_while_the_core_ran() -> None:
    kept = FakeOrganisationFolders()
    rule = KeptFolderRule(kept, _NO_FIELDS)

    kept.keep(WholeFolder(_ROOT), StorageKind.GOOGLE_DRIVE)

    assert rule.folder_of(sample_record()) == _SHARED


def test_the_exchange_reaches_no_folder_before_a_founding_and_the_shared_one_after() -> None:
    kept = FakeOrganisationFolders()
    folders = KeptFolders(kept)
    before = (tuple(folders.written()), tuple(folders.readable()))

    kept.keep(WholeFolder(_ROOT), StorageKind.GOOGLE_DRIVE)

    assert before == ((), ())
    assert tuple(folders.written()) == (_SHARED,)
    assert tuple(folders.readable()) == (_SHARED,)


def test_a_computer_of_no_organisation_holds_no_key(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        key = ThisComputersKey(own, KeyringSecretStore(InMemoryKeyring())).key()

    assert key is None


def test_the_exchange_checks_uploaded_media_with_the_store_s_hashes_in_the_kept_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    with open_own_file(tmp_path) as own:
        exchange = running_parts(NO_OUTSIDE, None, tmp_path)(own).exchange

    # The one store answers both for the files and for their hashes, and the media go into the
    # organisation's folder that the founding or the joining kept (D-584, D-227).
    assert id(exchange.hashes) == id(exchange.cloud)
    assert isinstance(exchange.kept, KeptOrganisationFolder)


class _CountingServer(ServerTime):
    """A source of the time that notes each question.

    Attributes:
        questions: How many times PACHA asked the source.
    """

    def __init__(self) -> None:
        self.questions = 0

    def server_time(self) -> dt.datetime:
        self.questions += 1
        return START


def test_an_exchange_takes_the_time_that_was_read_before_it_and_asks_no_source_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    sources = (_CountingServer(), _CountingServer(), _CountingServer())
    outside = dataclasses.replace(NO_OUTSIDE, time=TimeSources(sources))
    with open_own_file(tmp_path) as own:
        exchange = running_parts(outside, None, tmp_path)(own).exchange
        assert exchange.clock_error is not None

        with exchange.at_hand.handing(AskedAhead(None, exchange.time.read())):
            exchange.time.check()
            measured = exchange.clock_error.measure()

    # A silent source would otherwise hold the window at each exchange, on the core's thread
    # (D-371, QA-6).
    assert measured is not None
    assert [source.questions for source in sources] == [1, 1, 1]


class _RoomControl(RcloneControl):
    """A control that answers each reading of a store's room and notes rclone's name of its folder.

    Attributes:
        asked: Each command with rclone's name of the folder that it read, in order.
    """

    def __init__(self) -> None:
        super().__init__(listening_at("http://127.0.0.1:9/"))
        self.asked: list[tuple[str, str]] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.asked.append((command, str(params["fs"])))
        replies: dict[str, dict[str, object]] = {
            "operations/about": {"free": 2_000, "total": 9_000},
            "operations/size": {"count": 12},
        }
        return replies[command]


@pytest.mark.parametrize(
    ("drive", "folder", "named"),
    [
        (
            PureWindowsPath("Z:\\"),
            "Z:/Proyectos/PACHA · Invented Cloud Forest Group",
            "Z:/Proyectos/PACHA · Invented Cloud Forest Group",
        ),
        (PurePosixPath("/mnt/office"), _ROOT, f"/{_ROOT}"),
    ],
    ids=["drive Z: of Windows", "a mount of Linux"],
)
def test_the_exchange_reads_the_room_of_the_folder_from_the_root_of_its_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drive: PurePath, folder: str, named: str
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    control = _RoomControl()
    outside = dataclasses.replace(NO_OUTSIDE, drives=FakeNetworkDrives([drive]))
    with open_own_file(tmp_path) as own:
        KeptOrganisationFolder(own).keep(WholeFolder(folder), StorageKind.NETWORK_DRIVE)
        room = running_parts(outside, control, tmp_path)(own).exchange.room

    # Windows reads «/» as the root of the current drive only, so rclone must read the room of
    # drive Z: from «Z:/», or the reserve never holds an answer back there (D-891).
    assert room is not None
    read = (room.room(ORGANISATION_FOLDER).free, room.items(ORGANISATION_FOLDER))
    assert read == (2_000, 12)
    assert control.asked == [("operations/about", named), ("operations/size", named)]


def test_the_exchange_reads_who_can_open_a_folder_from_the_drive_s_own_permissions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    folder = tmp_path / "drive" / "coordinators"
    folder.mkdir(parents=True)
    folder.chmod(0o775)
    outside = dataclasses.replace(
        NO_OUTSIDE, drives=FakeNetworkDrives([PurePath(tmp_path / "drive")])
    )
    with open_own_file(tmp_path) as own:
        kept = store_path(tmp_path / "drive")
        KeptOrganisationFolder(own).keep(WholeFolder(kept), StorageKind.NETWORK_DRIVE)
        sharing = running_parts(outside, None, tmp_path)(own).exchange.sharing

    # The access check of every exchange reads the storage that the core hands it, so a folder
    # open to everyone else on the office's drive reaches the check (UC-10 E10, D-812).
    assert sharing is not None
    found = sharing.accesses_of(COORDINATORS_FOLDER)
    assert [access.audience for access in found] == [Audience.ANYONE]


def test_the_exchange_asks_a_web_storage_who_can_open_a_folder_and_waits_ten_seconds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, float | None]] = []

    def silent(_session: requests.Session, method: str, url: str, **kwargs: float) -> None:
        asked.append((f"{method} {url}", kwargs["timeout"]))
        raise requests.ConnectionError

    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    monkeypatch.setattr(requests.Session, "request", silent)
    with open_own_file(tmp_path) as own:
        KeptOrganisationFolder(own).keep(
            WholeFolder("pacha-drive-0123456789abcdef/1AbC"), StorageKind.GOOGLE_DRIVE
        )
        control = _SignedInControls(asked)
        sharing = running_parts(NO_OUTSIDE, control, tmp_path)(own).exchange.sharing
        assert sharing is not None

        with pytest.raises(CloudStoreUnreachableError):
            sharing.accesses_of(COORDINATORS_FOLDER)

    # rclone gives the folder's identifier and the account's token, and Drive the accesses. The
    # window waits for each of the three (D-379).
    assert asked == [
        ("operations/stat", 10),
        ("config/get", 10),
        ("GET https://www.googleapis.com/drive/v3/files/1XyZ/permissions", 10),
    ]


class _DownloadControl(RcloneControl):
    """A control whose storage holds one bundle of 2 MB, after rclone moved 1 MB in 10 seconds."""

    def __init__(self) -> None:
        super().__init__(listening_at("http://127.0.0.1:9/"))

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        if command == "core/stats":
            return {"bytes": 1_000_000, "transferTime": 10.0}
        assert command == "operations/list"
        folder = str(params["remote"])
        if folder != "shared/bundles":
            return {"list": []}
        return {"list": [{"Path": f"{folder}/2030-01-07-{'a' * 16}.zip", "Size": 2_000_000}]}


def test_the_plan_of_a_first_exchange_takes_the_speed_that_the_running_rclone_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    with open_own_file(tmp_path) as own:
        kept = WholeFolder("pacha-drive-0123456789abcdef/1AbC")
        KeptOrganisationFolder(own).keep(kept, StorageKind.GOOGLE_DRIVE)
        storage = running_parts(NO_OUTSIDE, _DownloadControl(), tmp_path)(own).storage

    # The control gives no file, so a plan without the measured speed would fail here instead of
    # reading and timing one (UC-10 V2.1).
    assert storage.time_to_receive(PersonId(uuid.uuid4())) == dt.timedelta(seconds=20)


class _TwoControls(RcloneControl):
    """A control that answers nothing and notes each command with its limit in seconds, if any."""

    def __init__(self, asked: list[tuple[str, float | None]], seconds: float | None = None) -> None:
        super().__init__(listening_at("http://127.0.0.1:9/"))
        self._asked = asked
        self._seconds = seconds

    def giving_up_after(self, seconds: float) -> RcloneControl:
        return _TwoControls(self._asked, seconds)

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        del params  # The test reads who asks, and no command answers.
        self._asked.append((command, self._seconds))
        message = f"rclone gave no answer to {command}"
        raise CloudStoreUnreachableError(message)


class _SignedInControls(_TwoControls):
    """Controls of an rclone that knows each folder and keeps a token, as after a sign-in."""

    def giving_up_after(self, seconds: float) -> RcloneControl:
        return _SignedInControls(self._asked, seconds)

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        del params  # Every folder has one identifier, and the one account one token.
        self._asked.append((command, self._seconds))
        folder = {"Path": "coordinators", "Size": -1, "ModTime": "t", "IsDir": True, "ID": "1XyZ"}
        answers: dict[str, dict[str, object]] = {
            "operations/stat": {"item": folder},
            "config/get": {"type": "drive", "token": json.dumps({"access_token": "invented"})},
        }
        return answers[command]


def test_the_look_for_shared_folders_waits_ten_seconds_and_an_exchange_as_long_as_it_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("keyring.get_keyring", InMemoryKeyring)
    asked: list[tuple[str, float | None]] = []
    lia = StorageAccountId("lia@example.org")
    with open_own_file(tmp_path) as own:
        kept = WholeFolder("pacha-drive-0123456789abcdef/1AbC")
        KeptOrganisationFolder(own).keep(kept, StorageKind.GOOGLE_DRIVE)
        parts = running_parts(NO_OUTSIDE, _TwoControls(asked), tmp_path)(own)

        # A sign-in first asks for the accounts, and a start first asks the store for the folder
        # that this computer keeps, so the two looks reach both parts of the search.
        for occasion in (ListingOccasion.SIGN_IN, ListingOccasion.START):
            with pytest.raises(CloudStoreUnreachableError):
                parts.storage.folders_shared_with(lia, occasion)
        with pytest.raises(CloudStoreUnreachableError):
            parts.exchange.cloud.list_files("shared")

    # A person waits before her screen during the two looks alone (UC-44 E4, V6).
    assert asked == [
        ("config/listremotes", 10),
        ("operations/stat", 10),
        ("operations/list", None),
    ]
