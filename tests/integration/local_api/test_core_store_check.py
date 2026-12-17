"""The composed core starts the check of the cloud store after an exchange (UC-10 E20.1).

Media's file holds three invented photos of one card, each covered by a CardUpload, and a drive
that rclone reads holds the photos where the upload of D-227 puts them. Someone replaces the
second photo. The core starts the check on a thread apart, and the test runs the steps that the
thread hands back, as ``CoreThread`` does on the core's thread. The coordinator's computer marks
the replaced photo unverified and lists one notice for her in the shell's file, a member's computer
checks nothing and lists none, and a computer that reaches no store changes nothing (UC-10 E20.1,
E20.2, E24.1; QA-9). A tick of the core's thread after a completed exchange runs the same start,
and the first start after a founding reads the key that the founding made.
"""

import dataclasses
import hashlib
import shutil
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import keyring
import pytest

from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import (
    NO_STORE_SIGNED_IN,
    Core,
    KernelPorts,
    PartsOf,
    SignedInParts,
)
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.key_in_force import FixedKey, KeyInForce
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.media.store_check import STORE_CHECK_WORK
from pacha.media.tables import MediaRow, StoreFindingRow, open_own_file
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FileState, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
    store_path,
)
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.annotation import KEY
from tests.support.annotation import SHARED_FOLDER as FILED_IN
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

_NAME: Final = "Invented Ridge Group"
_CARD: Final = uuid.UUID(int=3100)
_LABEL: Final = "CAM03_R1"
_DEPLOYMENT: Final = uuid.UUID(int=3200)
_PHOTOS: Final = tuple(
    (uuid.UUID(int=3101 + number), f"{_LABEL}/DCIM/100MEDIA/IMG_{number:04}.JPG", f"photo {number}")
    for number in (1, 2, 3)
)
# The wait for the thread apart ends at once when it works, so a broken start fails the test
# instead of hanging the run (D-1119).
_PATIENCE: Final = 60.0


@pytest.fixture(scope="module")
def rclone(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


@dataclass(frozen=True)
class _Store:
    """The drive, the organisation's shared folder on it and the data folder of the computer."""

    files: ModuleFiles
    shared: SharedFolder
    media: Path

    def altered(self) -> Path:
        """Give the file of the second photo, where the upload put it."""
        return self.media / _PHOTOS[1][1]


@pytest.fixture
def store(module_files: ModuleFiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Store:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    drive = tmp_path / "office drive"
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(drive))
    root = drive / "Proyectos" / folder_name_of(_NAME)
    shared = root / SHARED_FOLDER
    media = shared / "media"
    for _, path, text in _PHOTOS:
        (media / path).parent.mkdir(parents=True, exist_ok=True)
        (media / path).write_bytes(text.encode())
    files = module_files
    files.arrange(Module.MEDIA, "card", {"id": _CARD, "label": _LABEL})
    for medium, path, text in _PHOTOS:
        fingerprint = hashlib.sha256(text.encode()).hexdigest()
        files.arrange(
            Module.MEDIA,
            "media",
            {"id": medium, "fingerprint": fingerprint, "file_state": FileState.AVAILABLE},
        )
        files.arrange(
            Module.MEDIA,
            "card_medium",
            {
                "id": medium,
                "card": _CARD,
                "store_path": path,
                "file_name": path.rsplit("/", 1)[-1],
                "deployment": _DEPLOYMENT,
            },
        )
        files.arrange(Module.MEDIA, "covered_medium", {"id": medium, "card": _CARD})
    return _Store(files, SharedFolder(folder=store_path(shared), shared_by=""), media)


def _state(medium: str, second: str) -> str:
    """Give the state that the check leaves a photo in, the replaced one being unverified."""
    return FileState.UNVERIFIED.value if medium == second else FileState.AVAILABLE.value


def _unchecked() -> list[tuple[str, str]]:
    """Give the three photos as available and no finding, as before any check."""
    return [(str(medium), FileState.AVAILABLE.value) for medium, _, _ in _PHOTOS]


class _KeyAfterFounding:
    """This computer's key as the core reads it: none before a founding, then the founder's."""

    founded = False

    def key(self) -> ComputerKeyId | None:
        return KEY if self.founded else None


def _parts_of(
    control: RcloneControl | None, shared: SharedFolder, keys: KeyInForce | None = None
) -> PartsOf:
    """Give a core's parts over the drive, as ``running_parts`` does, with a fixed key."""

    def parts_of(_own: object) -> SignedInParts:
        history = NoRecordFileRead()
        ports = KernelPorts(history, history, OneFolder(FILED_IN), FakeClock(START), KEY)
        drives = SystemNetworkDrives()
        cloud = SignedInStore(control, drives)
        exchange = dataclasses.replace(
            NO_STORE_SIGNED_IN, cloud=cloud, folders=FolderList((shared,))
        )
        storage = RcloneStorageProvider(cloud, (), drives=SYNCHRONISATION_ADAPTERS.network_drives())
        secrets = SYNCHRONISATION_ADAPTERS.secret_store()
        names = None if control is None else cloud
        key = FixedKey(KEY) if keys is None else keys
        return SignedInParts(ports, exchange, key, storage, secrets, rclone=names)

    return parts_of


def _person(files: ModuleFiles, role: Role) -> PersonId:
    """Give this computer's key a person who holds one role, and name her."""
    person = PersonId(uuid.uuid4())
    files.arrange(Module.SYNCHRONISATION, "person", {"id": person, "status": PersonStatus.ACTIVE})
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role))
    files.arrange(Module.SYNCHRONISATION, "computer_key", {"computer_key": KEY, "person": person})
    return person


@dataclass(frozen=True)
class _Outcome:
    """What one start after an exchange did.

    Attributes:
        started: Whether the start began a check on a thread apart.
        kept: Each medium's state, then each finding's problem, as Media's file holds them.
        listed: The person and the kind of each notice in the shell's file.
    """

    started: bool
    kept: list[tuple[str, str]]
    listed: list[tuple[str, str]]


def _kept(store: _Store) -> list[tuple[str, str]]:
    """Read each medium's state, then each finding's problem, as Media's file holds them."""
    with open_own_file(store.files.folder) as media, media.bound():
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        marked = [(row.id, row.file_state) for row in MediaRow.select().order_by(MediaRow.id)]
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found = [(r.id, r.problem) for r in StoreFindingRow.select().order_by(StoreFindingRow.id)]
    return [*marked, *found]


def _listed(store: _Store) -> list[tuple[str, str]]:
    """Read the person and the kind of each notice in the shell's file."""
    with closing(sqlite3.connect(store.files.path(Module.DESKTOP_SHELL))) as shell:
        rows = shell.execute("SELECT person, kind FROM notice ORDER BY kind, person").fetchall()
    return [(str(person), str(kind)) for person, kind in rows]


def _after_an_exchange(
    store: _Store, control: RcloneControl | None, meanwhile: Callable[[], None] = lambda: None
) -> _Outcome:
    """Open the core, start what follows an exchange, and read what the check kept.

    The thread apart lists the store, and the test runs each step that it hands back on this
    thread, which stands for the core's thread (D-1059).

    Args:
        store: The computer's folders.
        control: The control of rclone, or None for a computer that reaches no store.
        meanwhile: What happens after the start and before the core's thread takes the listing.
    """
    parts = _parts_of(control, store.shared)
    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_exchange()
        started = core.apart.runs(STORE_CHECK_WORK)
        meanwhile()
        _run_the_handed_back_steps(core)
    return _Outcome(started, _kept(store), _listed(store))


def _run_the_handed_back_steps(core: Core) -> None:
    """Run each step that the thread apart hands back, until its check ends."""
    deadline = time.monotonic() + _PATIENCE
    while core.apart.runs(STORE_CHECK_WORK):
        core.apart.run_waiting()
        assert time.monotonic() < deadline, "the check did not end"
        threading.Event().wait(0.01)


def test_after_an_exchange_a_coordinators_computer_marks_the_replaced_photo(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")

    outcome = _after_an_exchange(store, rclone)

    second = str(_PHOTOS[1][0])
    assert outcome.started
    assert outcome.kept == [
        *[(str(medium), _state(str(medium), second)) for medium, _, _ in _PHOTOS],
        (second, "Altered"),
    ]


def test_an_altered_file_lists_one_notice_for_the_coordinator(
    store: _Store, rclone: RcloneControl
) -> None:
    coordinator = _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")

    outcome = _after_an_exchange(store, rclone)

    assert outcome.listed == [(str(coordinator), "MediumMissingOrAltered")]


def test_after_an_exchange_a_members_computer_checks_nothing(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.ANNOTATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")

    outcome = _after_an_exchange(store, rclone)

    assert (outcome.started, outcome.kept, outcome.listed) == (False, _unchecked(), [])


def test_a_person_who_loses_her_role_while_the_store_is_listed_leaves_the_media_as_they_were(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")

    def lose_the_role() -> None:
        with closing(sqlite3.connect(store.files.path(Module.SYNCHRONISATION))) as file:
            file.execute("DELETE FROM role_grant")
            file.commit()

    outcome = _after_an_exchange(store, rclone, lose_the_role)

    assert (outcome.started, outcome.kept) == (True, _unchecked())


def test_a_computer_that_reaches_no_store_checks_nothing(store: _Store) -> None:
    _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")

    outcome = _after_an_exchange(store, None)

    assert (outcome.started, outcome.kept) == (False, _unchecked())


class _CompletedExchanges:
    """Stands in for the clock's exchange: the timer fires and the exchange ends Completed.

    The exchange itself belongs to Synchronisation's tests (UC-10 E1); this test joins the
    thread's tick to the start that the composed core runs after it.
    """

    @staticmethod
    def tick() -> bool:
        return True

    @staticmethod
    def last_completed() -> bool:
        return True

    @staticmethod
    def closing() -> bool:
        return False


def test_a_tick_after_a_completed_exchange_starts_the_check_of_the_composed_core(
    store: _Store, rclone: RcloneControl, monkeypatch: pytest.MonkeyPatch
) -> None:
    _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")
    parts = _parts_of(rclone, store.shared)
    second = str(_PHOTOS[1][0])
    expected = [
        *[(str(medium), _state(str(medium), second)) for medium, _, _ in _PHOTOS],
        (second, "Altered"),
    ]

    def open_core() -> Core:
        core = Core.compose(store.files.folder, ChangeFeed(), parts)
        monkeypatch.setattr(core, "exchanges", _CompletedExchanges())
        return core

    with CoreThread(open_core) as thread:
        assert thread.tick()
        # The thread hands the check's judgement back to itself, so the file changes without
        # another call; a start that never ran leaves it as it was and fails after the wait.
        deadline = time.monotonic() + _PATIENCE
        while _kept(store) != expected and time.monotonic() < deadline:
            threading.Event().wait(0.05)

    assert _kept(store) == expected


def test_the_first_start_after_a_founding_runs_with_the_key_that_the_founding_made(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    keys = _KeyAfterFounding()
    parts = _parts_of(rclone, store.shared, keys)
    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_exchange()
        before = core.apart.runs(STORE_CHECK_WORK)

        keys.founded = True
        core.start_after_exchange()
        after = core.apart.runs(STORE_CHECK_WORK)
        _run_the_handed_back_steps(core)

    # The composition made before the founding names no key, so its computer is no coordinator's.
    assert (before, after) == (False, True)
