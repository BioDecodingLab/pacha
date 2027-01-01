"""The storage's refusal of the shared folder ends an exchange and takes her access (D-769, D-929).

The tests run the exchange that the core composes, ``FoundedExchange``, over real SQLite files and
a fake cloud store, and read the rule through the kernel's view as Media and the file of unsent
answers do. Once a coordinator withdraws the folder, the drive denies its reading (UC-36
main-update.2, V11). A deleted folder and a store without network say nothing about her access.
One test runs the watch over the real rclone, whose own answer hides the denial.
"""

import datetime as dt
import json
import shutil
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    StoreWrites,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import ComputerView, OwnerFile
from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
    CloudStoreUnreachableError,
    StoredFileMissingError,
)
from pacha.synchronisation.shared_folder_watch import (
    FolderAnswer,
    FolderListed,
    FolderRefused,
    NoAnswer,
    NoWordOnAccess,
    SharedFolderWatch,
    WatchedFolder,
    ask_for_folder,
    watched_folder,
)
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.unsent_acts import ActSends
from tests.support.clock import FakeClock
from tests.support.exchange_world import SHARED
from tests.support.founded_upload import FoundedUploader, founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart
from tests.support.network_drive import FakeNetworkDrives
from tests.support.rclones import listening_at
from tests.support.records import sample_record
from tests.support.store_acts import send_held
from tests.support.store_room import ROOMY, FakeRoom, answers_of, keep_silence, writes_of
from tests.support.synchronisation import FakeCloudStore, FakeOrganisationFolders
from tests.support.web_server import serve_http


@dataclass
class _FailingStore(FakeCloudStore):
    """A store whose listing of a folder fails while ``failures`` names the folder."""

    failures: dict[str, CloudStoreError] = field(default_factory=dict)

    def list_folders(self, folder: str) -> list[str]:
        """List the folders inside a folder, or fail as the test set."""
        if folder in self.failures:
            raise self.failures[folder]
        return super().list_folders(folder)


type _Computer = FoundedUploader[_FailingStore]


@pytest.fixture
def computer(tmp_path: Path) -> Iterator[_Computer]:
    """Open a computer whose founding records wait and whose store still shares the folder."""
    with founded_uploader(
        tmp_path, FakeMediaFiles(), InlineApart(), _FailingStore(), room=FakeRoom(ROOMY)
    ) as opened:
        # The founding makes its folders in the scripted storage, so the exchange's own store gets
        # the shared folder here, as a store that shares it holds it.
        opened.store.folders.add(SHARED.folder)
        yield opened


def _exchange(
    computer: _Computer, trigger: SynchronisationTrigger = SynchronisationTrigger.REQUEST
) -> ExchangeOutcome:
    computer.service.synchronise(computer.person(), trigger, SynchronisationScope.RECORDS_ONLY)
    (outcome,) = computer.own.connection.execute(
        "SELECT outcome FROM exchange_log ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    return ExchangeOutcome(outcome)


def _key_of(computer: _Computer) -> ComputerKeyId:
    (key,) = computer.own.connection.execute(
        'SELECT "computer_key" FROM "founding_record"'
    ).fetchone()
    return ComputerKeyId(key)


def _has_lost_access(computer: _Computer, folder: Path) -> bool:
    return _view(folder).has_lost_access(_key_of(computer))


def _view(folder: Path) -> ComputerView:
    return ComputerView(OwnerFile.of(folder, Module.SYNCHRONISATION))


def _withdraw(computer: _Computer) -> None:
    computer.store.failures[SHARED.folder] = CloudStoreRefusedError("the drive denies the folder")


def test_a_refused_folder_ends_the_exchange_before_it_sends_and_takes_her_access(
    computer: _Computer, tmp_path: Path
) -> None:
    waiting = computer.outbox.every_line()
    folders = set(computer.store.folders)
    keep_silence(tmp_path, _key_of(computer))
    _withdraw(computer)

    outcome = _exchange(computer)

    assert outcome is ExchangeOutcome.REFUSED
    assert writes_of(tmp_path) is StoreWrites.REFUSED
    # A refusal is an answer, so it ends the silence that the exchange before it met (CE-4).
    assert answers_of(tmp_path, _key_of(computer))
    assert _has_lost_access(computer, tmp_path)
    # The failed task shows her the reason that the log keeps (UC-10 E3.1).
    (reason,) = computer.own.connection.execute("SELECT reason FROM exchange_log").fetchone()
    assert reason == (
        "the storage refuses this computer the shared folder: the drive denies the folder"
    )
    # A send would have emptied the outbox.
    assert waiting
    assert computer.outbox.every_line() == waiting
    assert computer.store.files == {}
    assert computer.store.folders == folders


@dataclass
class _Acts:
    """The founder's acts that need the store, as the core marks and sends them."""

    computer: _Computer
    told: list[NeverReached | None] = field(default_factory=list)

    def send(self, operation: str) -> Record:
        """Save an act of one record, run the send that it waits for, and give the record."""
        record = sample_record(number=len(self.told))
        urgent = SynchronisationTrigger.URGENT_ACT
        sends = ActSends(self.computer.outbox)
        self.computer.bus.listen_to_sends(sends)
        with sends.act_of(operation, {}):
            self.computer.outbox.append(record)
        send_held(sends, lambda: _exchange(self.computer, urgent), self.told.append)
        return record


@pytest.mark.parametrize(
    ("operation", "why"),
    [("take_batch", NeverReached(StoreWrites.REFUSED)), ("revoke_computer_key", None)],
)
def test_a_refused_folder_gives_an_act_back_unless_it_uses_the_reserve(
    computer: _Computer, operation: str, why: NeverReached | None
) -> None:
    acts = _Acts(computer)
    _withdraw(computer)

    record = acts.send(operation)

    # Every other act saves nothing while the store refuses her (UC-10 E3.1, D-891).
    assert acts.told == [why]
    assert (record in computer.outbox.records_for(SHARED)) is (why is None)


def test_a_refused_folder_lets_an_act_of_the_reserve_wait_after_a_power_cut(
    computer: _Computer,
) -> None:
    with computer.outbox.act_needing_store(uses_reserve=True):
        computer.outbox.append(sample_record(number=1))
    _withdraw(computer)

    # PACHA stopped before the send, so a later exchange meets the refusal.
    _exchange(computer)

    assert computer.outbox.undecided_acts() == []


def test_an_act_whose_file_may_lie_in_a_refused_folder_stays_until_the_folder_opens_again(
    computer: _Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    _exchange(computer)
    write = computer.store.write_file

    def write_then_lose_the_answer(path: str, content: bytes) -> None:
        write(path, content)
        raise CloudStoreUnreachableError(path)

    acts = _Acts(computer)
    with monkeypatch.context() as patched:
        patched.setattr(computer.store, "write_file", write_then_lose_the_answer)
        record = acts.send("take_batch")
    _withdraw(computer)
    _exchange(computer)
    while_refused = computer.outbox.records_for(SHARED)
    sent = dict(computer.store.files)
    computer.store.failures.clear()
    _exchange(computer)

    # rclone lists a denied folder as empty, so its listing would show the file as missing.
    assert acts.told == [None]
    assert record in while_refused
    assert record not in computer.outbox.records_for(SHARED)
    assert sent.items() <= computer.store.files.items()


def test_a_deleted_folder_takes_no_access_and_the_next_exchange_uploads_its_files_again(
    computer: _Computer, tmp_path: Path
) -> None:
    # One member's mistake must not make every computer delete the files that the restore needs
    # (UC-10 E14, UC-15 V5.4, D-267).
    _exchange(computer)
    held = sorted(computer.store.files.values())
    computer.store.remove_folder(SHARED.folder)

    outcome = _exchange(computer)

    assert outcome is ExchangeOutcome.COMPLETED
    assert not _has_lost_access(computer, tmp_path)
    assert held
    assert sorted(computer.store.files.values()) == held


def test_a_later_exchange_that_reaches_the_folder_gives_her_access_back(
    computer: _Computer, tmp_path: Path
) -> None:
    _withdraw(computer)
    _exchange(computer)
    computer.store.failures.clear()

    outcome = _exchange(computer)

    assert outcome is ExchangeOutcome.COMPLETED
    assert not _has_lost_access(computer, tmp_path)
    assert computer.store.files


def test_a_second_refusal_keeps_the_time_of_the_first(computer: _Computer) -> None:
    refused_at = "SELECT refused_at FROM folder_refusal"
    _withdraw(computer)
    _exchange(computer)
    first = computer.own.connection.execute(refused_at).fetchall()
    computer.clock.advance(dt.timedelta(hours=1))

    outcome = _exchange(computer)

    assert outcome is ExchangeOutcome.REFUSED
    assert len(first) == 1
    assert computer.own.connection.execute(refused_at).fetchall() == first


def test_a_computer_of_no_organisation_has_no_folder_to_be_refused(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        watch = SharedFolderWatch(
            own, cloud=FakeCloudStore(), folders=FolderList(()), clock=FakeClock()
        )

        assert watch.read_answer() == NoWordOnAccess()

    assert not _view(tmp_path).has_lost_access(ComputerKeyId("1" * 64))


def test_a_second_folder_that_the_drive_denies_takes_no_access(tmp_path: Path) -> None:
    # A person who loses the coordinator role loses the coordinators' folder and keeps the shared
    # one (UC-36 main-update).
    coordinators = SharedFolder(folder="coordinators", shared_by="the founder")
    store = _FailingStore(failures={coordinators.folder: CloudStoreRefusedError("denied")})
    store.folders.add(SHARED.folder)
    with open_own_file(tmp_path) as own:
        watch = SharedFolderWatch(
            own, cloud=store, folders=FolderList((SHARED, coordinators)), clock=FakeClock()
        )

        assert watch.read_answer() == FolderListed()

    assert not _view(tmp_path).has_lost_access(ComputerKeyId("1" * 64))


@pytest.mark.parametrize("refused_before", [False, True])
@pytest.mark.parametrize(
    "failure",
    [
        CloudStoreUnreachableError("the drive does not answer"),
        StoredFileMissingError("directory not found"),
        # A full store refuses writes, and its error is a kind of CloudStoreRefusedError.
        CloudStoreFullError("disk quota exceeded"),
        CloudStoreTokenRefusedError("the storage no longer takes the sign-in"),
    ],
    ids=["unreachable", "missing", "full", "signed-out"],
)
def test_an_answer_that_denies_nothing_changes_nothing_about_her_access(
    computer: _Computer, tmp_path: Path, failure: CloudStoreError, *, refused_before: bool
) -> None:
    if refused_before:
        _withdraw(computer)
        _exchange(computer)
    computer.store.failures[SHARED.folder] = failure

    _exchange(computer)

    assert _has_lost_access(computer, tmp_path) is refused_before


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows ignores a folder's mode bits, so chmod(0) leaves the folder readable",
)
def test_a_folder_withdrawn_in_the_drives_own_permissions_takes_her_access_until_it_opens_again(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    shared = tmp_path / "office" / "PACHA · Invented Group" / "shared"
    shared.mkdir(parents=True)
    store = SignedInStore(rclone_control, FakeNetworkDrives([tmp_path / "office"]))
    folders = FolderList((SharedFolder(folder=store_path(shared), shared_by=""),))
    key = ComputerKeyId("1" * 64)
    with open_own_file(tmp_path) as own:
        watch = SharedFolderWatch(own, cloud=store, folders=folders, clock=FakeClock())
        shared.chmod(0)
        try:
            denied = watch.read_answer()
            lost = _view(tmp_path).has_lost_access(key)
        finally:
            shared.chmod(0o755)

        opened = watch.read_answer()

    assert isinstance(denied, FolderRefused)
    assert lost
    assert opened == FolderListed()
    assert not _view(tmp_path).has_lost_access(key)


def test_an_answer_that_was_asked_ahead_counts_and_the_watch_asks_nobody_again(
    tmp_path: Path,
) -> None:
    store = _FailingStore(unreachable=True)
    folders = FolderList((SHARED,))
    folder = watched_folder(folders, None)
    assert folder is not None
    handed = FolderAnswer(folder, FolderRefused("the drive denies the folder"))
    with open_own_file(tmp_path) as own:
        watch = SharedFolderWatch(
            own, cloud=store, folders=folders, clock=FakeClock(), handed=handed
        )

        assert watch.read_answer() == handed.reply

    assert _view(tmp_path).has_lost_access(ComputerKeyId("1" * 64))


def test_an_answer_about_another_organisations_folder_counts_as_none(tmp_path: Path) -> None:
    # Both organisations name their folder «shared», and only its kept path tells them apart.
    store, folders = _FailingStore(), FolderList((SHARED,))
    store.folders.add(SHARED.folder)
    left, joined = (
        FakeOrganisationFolders(WholeFolder(f"Shared drive/PACHA · {name}"))
        for name in ("Ridge Trust", "Valley Trust")
    )
    earlier = watched_folder(folders, left)
    assert earlier is not None
    handed = FolderAnswer(earlier, FolderRefused("the drive denies the folder"))
    with open_own_file(tmp_path) as own:
        watch = SharedFolderWatch(
            own, cloud=store, folders=folders, clock=FakeClock(), kept=joined, handed=handed
        )

        assert watch.read_answer() == FolderListed()

    assert not _view(tmp_path).has_lost_access(ComputerKeyId("1" * 64))


@dataclass(frozen=True)
class _Office:
    """A network drive that the real rclone reads, with the organisation's shared folder on it."""

    drive: Path
    drives: FakeNetworkDrives

    @property
    def group(self) -> Path:
        """The organisation's own folder."""
        return self.drive / "PACHA · Invented Group"

    def unmount(self) -> None:
        """Take the drive out of the system's list and leave its empty folder."""
        shutil.rmtree(self.group)
        self.drives.named.clear()

    def close(self) -> None:
        """Keep the drive in the list while its own folder no longer opens."""
        shutil.rmtree(self.drive)

    def lose_group(self) -> None:
        """Delete the organisation's folder from a drive that opens."""
        shutil.rmtree(self.group)


@pytest.mark.parametrize(
    ("happens", "answers"),
    [(_Office.unmount, False), (_Office.close, False), (_Office.lose_group, True)],
    ids=["not mounted", "does not open", "without the folder"],
)
def test_only_a_drive_that_opens_answers_that_it_holds_no_such_folder(
    rclone_control: RcloneControl,
    tmp_path: Path,
    happens: Callable[[_Office], None],
    *,
    answers: bool,
) -> None:
    drive = tmp_path / "office"
    office = _Office(drive, FakeNetworkDrives([drive]))
    (office.group / "shared").mkdir(parents=True)
    store = SignedInStore(rclone_control, office.drives)
    folder = WatchedFolder(store_path(office.group / "shared"), None)
    before = ask_for_folder(store, folder).reply
    happens(office)

    reply = ask_for_folder(store, folder).reply

    # An exchange without an answer ends there as «unreachable», and the other one goes on (UC-10
    # E1, E14).
    assert before == FolderListed()
    assert isinstance(reply, NoWordOnAccess if answers else NoAnswer)


def test_an_rclone_that_cannot_reach_google_drive_gives_no_answer() -> None:
    # rclone answers 500 with its own text when the connection itself failed, recorded here from
    # a computer whose network refused it.
    error = (
        "couldn't find root directory ID: Get \"https://www.googleapis.com/drive/v3/files/root"
        '?alt=json&fields=id&prettyPrint=false&supportsAllDrives=true": dial tcp 127.0.0.1:443:'
        " connect: connection refused"
    )
    failure = json.dumps({"error": error, "status": 500, "path": "operations/list"}).encode()
    with serve_http("POST", lambda _: (500, failure)) as address:
        control = RcloneControl(listening_at(address))
        store = SignedInStore(control, FakeNetworkDrives())

        answer = ask_for_folder(store, WatchedFolder("pacha-drive-0123456789abcdef/1AbC", None))

    assert isinstance(answer.reply, NoAnswer)
    assert "connection refused" in answer.reply.reason
