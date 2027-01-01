"""The composed core starts the check of the cloud store after an exchange (UC-10 E20.1).

Media's file holds three invented photos of one card, each covered by a CardUpload, and a drive
that rclone reads holds the photos where the upload of D-227 puts them. Someone replaces the
second photo. The core starts the check on a thread apart, and the test runs the steps that the
thread hands back, as ``CoreThread`` does on the core's thread. The coordinator's computer marks
the replaced photo unverified and lists one notice for her in the shell's file, a member's computer
checks nothing and lists none, and a computer that reaches no store changes nothing (UC-10 E20.1,
E20.2, E24.1; QA-9). A tick of the core's thread after a completed exchange runs the same start,
and the first start after a founding reads the key that the founding made.

The core also removes the files of an erased photo after an exchange handed over what arrived, and
empties «Papelera» after one that completed (UC-10 V7.1, V7.2; D-956, D-968).
"""

import datetime as dt
import hashlib
import shutil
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
from pacha.local_api.core import Core
from pacha.local_api.core_thread import CoreThread
from pacha.media.erased_files import REMOVAL_WORK
from pacha.media.retained_files import RETENTION_WORK
from pacha.media.store_check import STORE_CHECK_WORK
from pacha.shared_kernel.enumerations import FileState, PersonStatus, Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.synchronisation.adapters.network_drives import NETWORK_DRIVES_VARIABLE, store_path
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER, folder_name_of
from tests.support.annotation import KEY
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.signed_in_core import parts_over_a_drive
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
    """The computer's files, the organisation's folder on the drive and the media inside it."""

    files: ModuleFiles
    root: str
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
    media = root / SHARED_FOLDER / "media"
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
    return _Store(files, store_path(root), media)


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
    """Read each medium's state, then each finding's problem, as Media's file holds them.

    The core's thread may write the file meanwhile. Peewee binds its row models for the whole
    process, so a read through them here could take the binding from that thread; a connection of
    its own only reads (D-1059).
    """
    with closing(open_file(store.files.path(Module.MEDIA), read_only=True)) as media:
        marked = media.execute("SELECT id, file_state FROM media ORDER BY id").fetchall()
        found = media.execute("SELECT id, problem FROM store_finding ORDER BY id").fetchall()
    return [(str(row), str(kept)) for row, kept in (*marked, *found)]


def _listed(store: _Store) -> list[tuple[str, str]]:
    """Read the person and the kind of each notice in the shell's file."""
    with closing(open_file(store.files.path(Module.DESKTOP_SHELL))) as shell:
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
    parts = parts_over_a_drive(control, store.root)
    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_exchange()
        started = core.apart.runs(STORE_CHECK_WORK)
        meanwhile()
        _run_the_handed_back_steps(core)
    return _Outcome(started, _kept(store), _listed(store))


def _run_the_handed_back_steps(core: Core, work: str = STORE_CHECK_WORK) -> None:
    """Run each step that the thread apart hands back, until its work ends."""
    deadline = time.monotonic() + _PATIENCE
    while core.apart.runs(work):
        core.apart.run_waiting()
        assert time.monotonic() < deadline, f"{work} did not end"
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
        with closing(open_file(store.files.path(Module.SYNCHRONISATION))) as file:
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
    def tick() -> Callable[[], None]:
        return lambda: None

    @staticmethod
    def last_completed() -> bool:
        return True

    @staticmethod
    def last_reached() -> bool:
        return True

    @staticmethod
    def closing() -> None:
        """Owe no closing exchange."""


def test_a_tick_after_a_completed_exchange_starts_the_check_of_the_composed_core(
    store: _Store, rclone: RcloneControl, monkeypatch: pytest.MonkeyPatch
) -> None:
    _person(store.files, Role.COORDINATOR)
    store.altered().write_bytes(b"a photo of a puma from elsewhere")
    parts = parts_over_a_drive(rclone, store.root)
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
    parts = parts_over_a_drive(rclone, store.root, keys)
    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_exchange()
        before = core.apart.runs(STORE_CHECK_WORK)

        keys.founded = True
        core.start_after_exchange()
        after = core.apart.runs(STORE_CHECK_WORK)
        _run_the_handed_back_steps(core)

    # The composition made before the founding names no key, so its computer is no coordinator's.
    assert (before, after) == (False, True)


def _put_the_second_photo(store: _Store, state: FileState, since: dt.datetime) -> str:
    """Give the second photo a state that a coordinator signed on this computer."""
    medium = str(_PHOTOS[1][0])
    with closing(open_file(store.files.path(Module.MEDIA))) as media:
        media.execute(
            "UPDATE media SET file_state = ?, file_state_since = ? WHERE id = ?",
            (state.value, to_column(since), medium),
        )
        media.commit()
    store.files.arrange(
        Module.MEDIA,
        "file_state_change",
        {
            "record": uuid.UUID(int=3300),
            "media": medium,
            "file_state": state,
            "file_state_since": since,
            "changed_at": since,
            "computer": KEY,
            "counts": True,
        },
    )
    return medium


def test_after_what_arrived_the_core_removes_the_files_of_an_erased_photo(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    _put_the_second_photo(store, FileState.ERASED, START)
    parts = parts_over_a_drive(rclone, store.root)

    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_arrival()
        _run_the_handed_back_steps(core, REMOVAL_WORK)

    assert not store.altered().exists()
    assert (store.media / _PHOTOS[0][1]).exists()


def test_after_what_arrived_the_core_moves_a_retained_photo_to_the_coordinators_folder(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    _put_the_second_photo(store, FileState.RETAINED, START)
    parts = parts_over_a_drive(rclone, store.root, coordinators_folder=True)
    original = store.altered().read_bytes()
    # A founder's computer makes the folder at the founding, and only coordinators reach it.
    (store.media.parent.parent / COORDINATORS_FOLDER).mkdir()

    with closing(Core.compose(store.files.folder, ChangeFeed(), parts)) as core:
        core.start_after_arrival()
        _run_the_handed_back_steps(core, RETENTION_WORK)

    kept = store.media.parent.parent / COORDINATORS_FOLDER / "media" / _PHOTOS[1][1]
    assert not store.altered().exists()
    assert kept.read_bytes() == original


def test_after_a_completed_exchange_the_core_erases_the_photos_whose_days_have_passed(
    store: _Store, rclone: RcloneControl
) -> None:
    _person(store.files, Role.COORDINATOR)
    store.files.arrange(Module.SYNCHRONISATION, "organisation", {"recycle_bin_days": 30})
    medium = _put_the_second_photo(
        store, FileState.IN_THE_RECYCLE_BIN, START - dt.timedelta(days=30)
    )

    _after_an_exchange(store, rclone)

    with closing(open_file(store.files.path(Module.MEDIA), read_only=True)) as media:
        signed = media.execute(
            "SELECT media FROM file_state_change WHERE file_state = ?", (FileState.ERASED.value,)
        ).fetchall()
    assert signed == [(medium,)]
