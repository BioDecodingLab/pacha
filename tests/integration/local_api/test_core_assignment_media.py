"""The running core brings the media of a take, removes them at its end and erases a lost copy.

Annotation's file holds a counted take of this computer's person, and Media's file the three
photos of her batch, which another computer imported. A drive that rclone reads holds the photos
where the upload of D-227 puts them. Each test opens the core as ``serve`` does, on its own
thread, with the local API over it. The exchange itself is a stand-in, which hands the test's
rows over at the moment when the bus would (UC-01 main.4, UC-10 main.4): the real exchange brings
a take's media in test_main_journey.py. The rules of the download's task are tested over Media's
file (tests/integration/media/test_media_downloads_apart.py).
"""

import hashlib
import json
import logging
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api import core_thread
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, PartsOf
from pacha.local_api.core_thread import CoreThread, ThreadsApart
from pacha.local_api.launch_key import LaunchKey
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.local_copy import brought_photo_path
from pacha.media.reactions import BROUGHT_BY, REFERENCE_PHOTO
from pacha.shared_kernel.enumerations import AssignmentState, FileState, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.work import ThreadApart
from pacha.synchronisation.adapters.network_drives import NETWORK_DRIVES_VARIABLE, store_path
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from tests.support.annotation import KEY
from tests.support.clock import START
from tests.support.media_samples import photo
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.signed_in_core import parts_over_a_drive
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-media-tests-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ANNOTATOR: Final = PersonId(uuid.UUID(int=4100))
BATCH: Final = uuid.UUID(int=4101)
SEQUENCE: Final = uuid.UUID(int=4102)
ASSIGNMENT: Final = uuid.UUID(int=4103)
CARD: Final = uuid.UUID(int=4104)
BROUGHT: Final = MediaId(uuid.UUID(int=4105))
OTHER_SEQUENCE: Final = uuid.UUID(int=4106)
"""A sequence of no batch."""
PHOTOS: Final = tuple(
    (uuid.UUID(int=4110 + number), f"CAM03_R1/DCIM/100MEDIA/IMG_{number:04}.JPG", number)
    for number in (1, 2, 3)
)
# Each wait ends at once when the core works, so a broken start fails the test instead of
# hanging the run (D-1119).
PATIENCE: Final = 60.0
WAIT_FOR_THE_CORE: Final = f"PRAGMA busy_timeout = {PATIENCE * 1000:.0f}"
"""Lets a statement of the test wait while the core writes the same file, in milliseconds."""


@pytest.fixture(scope="module")
def rclone(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


class _Exchanges:
    """Stands in for the clock's exchange, which hands over what the test arranged.

    Attributes:
        brings: What the records of the next exchange change, on the core's thread.
        due: Whether the next tick runs an exchange.
        reached: Whether the cloud store answered the last exchange.
    """

    urgent_owed = False

    def __init__(self) -> None:
        self.brings: Callable[[], None] = lambda: None
        self.due = True
        self.reached = True

    def tick(self) -> Callable[[], None] | None:
        """Give the exchange that is due."""
        return self.brings if self.due else None

    @staticmethod
    def last_completed() -> bool:
        """Answer no, so the check of the cloud store stays out of these tests."""
        return False

    def last_reached(self) -> bool:
        """Tell whether the store answered the last exchange."""
        return self.reached

    @staticmethod
    def closing() -> None:
        """Owe no closing exchange."""


@dataclass(frozen=True)
class _Open:
    """One launch of PACHA on her computer.

    Attributes:
        core: The composed core.
        thread: The core's thread.
        api: A client of the local API.
        exchanges: The exchanges of the clock.
    """

    core: Core
    thread: CoreThread
    api: TestClient
    exchanges: _Exchanges

    def call(self, operation: str, **body: object) -> object:
        """Call an operation of the Desktop shell through the local API."""
        answer = self.api.post(f"/desktop_shell/{operation}", json=body, headers=AUTHORIZED)
        assert answer.status_code == 200, answer.text
        return answer.json()


@dataclass
class _Laptop:
    """The annotator's computer: its module files, the shared folder and rclone."""

    files: ModuleFiles
    shared: Path
    rclone: RcloneControl
    patch: pytest.MonkeyPatch
    fetched: list[str] = field(default_factory=list)

    def parts(self) -> PartsOf:
        """Give the core's parts over the drive, with rclone signed in."""
        return parts_over_a_drive(self.rclone, store_path(self.shared.parent))

    @contextmanager
    def pacha(self, parts: PartsOf | None = None) -> Iterator[_Open]:
        """Open PACHA's core as ``serve`` does, and close it at the end of the block."""
        changes, exchanges = ChangeFeed(), _Exchanges()
        cores: list[Core] = []

        def open_core() -> Core:
            core = Core.compose(self.files.folder, changes, parts or self.parts())
            self.patch.setattr(core, "exchanges", exchanges)
            cores.append(core)
            return core

        with (
            CoreThread(open_core) as thread,
            TestClient(create_app(LaunchKey(LAUNCH_KEY), thread, changes)) as api,
        ):
            yield _Open(cores[0], thread, api, exchanges)

    def hold(self, name: str, until: Callable[[], bool]) -> threading.Event:
        """Make the cloud store hold one file back, and note each download.

        Args:
            name: The end of the file's path.
            until: Tells when the store lets the file go.

        Returns:
            The event that the download of the file sets as it begins.
        """
        asked = threading.Event()
        download = type(self.rclone).download

        def held(fs: str, path: str) -> bytes:
            self.fetched.append(path.rsplit("/", 1)[-1])
            if path.endswith(name):
                asked.set()
                _wait(until, "the store lets the file go")
            return download(self.rclone, fs, path)

        self.patch.setattr(self.rclone, "download", held)
        return asked

    def note_work_apart(self) -> list[str]:
        """Note from here on the name of each piece of work that asks for a thread of its own."""
        names: list[str] = []
        run_apart = ThreadsApart.run_apart

        def note_and_run(
            threads: ThreadsApart, name: str, work: Callable[[ThreadApart], None]
        ) -> bool:
            names.append(name)
            return run_apart(threads, name, work)

        self.patch.setattr(ThreadsApart, "run_apart", note_and_run)
        return names

    def stored(self) -> dict[str, bytes]:
        """Read every file of the local store, by its path there."""
        root = self.files.folder / MEDIA_STORE_FOLDER
        found = (path for path in root.rglob("*") if path.is_file())
        return {path.relative_to(root).as_posix(): path.read_bytes() for path in found}

    def downloads(self) -> list[tuple[str, ...]]:
        """Read the person, the kind and the state of each task of the background work."""
        return self.rows(Module.DESKTOP_SHELL, "SELECT person, kind, state FROM background_task")

    def rows(self, module: Module, query: str, *values: str) -> list[tuple[str, ...]]:
        """Read rows of a module's file, as text."""
        with closing(open_file(self.files.path(module))) as file:
            file.execute(WAIT_FOR_THE_CORE)
            return [tuple(map(str, row)) for row in file.execute(query, values).fetchall()]

    def bring_a_reference_photo(self, given: Path) -> None:
        """Give a photo of hers, as Media's subscriber notes the reference photo's record."""
        given.write_bytes(photo("JPEG"))
        body = json.dumps({"file": str(given), BROUGHT_BY: str(ANNOTATOR)})
        noted = {"record_type": REFERENCE_PHOTO, "row": BROUGHT, "computer": KEY, "body": body}
        self.files.arrange(Module.MEDIA, "row_record", {"record": uuid.uuid4(), **noted})
        self.files.arrange(Module.MEDIA, "brought_photo", {"id": BROUGHT})

    def recorded_photo(self) -> list[tuple[str, ...]]:
        """Read the fingerprint that the photo's own record gave Media's file, if any."""
        query = "SELECT fingerprint FROM media WHERE id = ?"
        return self.rows(Module.MEDIA, query, str(BROUGHT))

    def hold_a_photo_of_no_take(self, medium: uuid.UUID, path: str) -> None:
        """Keep a photo in the local store that belongs to no batch, as an import leaves it."""
        kept = self.files.folder / MEDIA_STORE_FOLDER / path
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(path.encode())
        _arrange_a_photo(self.files, medium, path, sequence=OTHER_SEQUENCE)

    def change_file(self, medium: uuid.UUID, state: FileState) -> None:
        """Give a photo's file a state, as Media's subscriber keeps an act that arrived."""
        with closing(open_file(self.files.path(Module.MEDIA))) as file:
            file.execute(WAIT_FOR_THE_CORE)
            changed = (state.value, str(medium))
            file.execute("UPDATE media SET file_state = ? WHERE id = ?", changed)
            file.commit()
        change = {
            "record": uuid.uuid4(),
            "media": medium,
            "file_state": state,
            "file_state_since": START,
            "changed_at": START,
            "computer": KEY,
            "counts": True,
        }
        self.files.arrange(Module.MEDIA, "file_state_change", change)

    def end_the_assignment(self) -> None:
        """Complete her assignment, as Annotation's subscriber does with an arrived record."""
        with closing(open_file(self.files.path(Module.ANNOTATION))) as file:
            file.execute(WAIT_FOR_THE_CORE)
            file.execute("UPDATE assignment SET state = ?", (AssignmentState.COMPLETE.value,))
            file.commit()


FINISHED: Final = [(str(ANNOTATOR), "Download", "Finished")]
WHOLE: Final = {path: f"an invented photo {number}".encode() for _, path, number in PHOTOS}


def _wait(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + PATIENCE
    while not condition():
        assert time.monotonic() < deadline, f"the wait ended before {what}"
        threading.Event().wait(0.02)


@pytest.fixture
def laptop(
    module_files: ModuleFiles,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rclone: RcloneControl,
) -> _Laptop:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    drive = tmp_path / "office drive"
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(drive))
    shared = drive / "Proyectos" / folder_name_of("Invented Ridge Group") / SHARED_FOLDER
    for path, content in WHOLE.items():
        target = shared / MEDIA_FOLDER / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    _arrange_the_person(module_files)
    _arrange_the_counted_take(module_files)
    _arrange_the_photos(module_files)
    return _Laptop(module_files, shared, rclone, monkeypatch)


def _arrange_the_person(files: ModuleFiles) -> None:
    module = Module.SYNCHRONISATION
    files.arrange(module, "person", {"id": ANNOTATOR, "status": PersonStatus.ACTIVE})
    files.arrange(module, "role_grant", grant_row(ANNOTATOR, Role.ANNOTATOR))
    files.arrange(module, "computer_key", {"computer_key": KEY, "person": ANNOTATOR})


def _arrange_the_counted_take(files: ModuleFiles) -> None:
    # The rows that Annotation and Media keep once her take arrived and counts (UC-01 main.4).
    annotation = Module.ANNOTATION
    member = {"batch": BATCH, "sequence": SEQUENCE, "held": True}
    files.arrange(annotation, "batch_membership", member)
    state = AssignmentState.BEING_WORKED
    files.arrange(annotation, "assignment", {"id": ASSIGNMENT, "holder": ANNOTATOR, "state": state})
    covered = json.dumps({"arrival": START.isoformat()})
    row = {"id": ASSIGNMENT, "batch": BATCH, "covered_sequences": covered}
    files.arrange(annotation, "batch_assignment", row)
    take = {"id": ASSIGNMENT, "batch": BATCH, "holder": ANNOTATOR, "computer": KEY}
    files.arrange(Module.MEDIA, "taken_batch", take)


def _arrange_the_photos(files: ModuleFiles) -> None:
    files.arrange(Module.MEDIA, "card", {"id": CARD, "label": "CAM03_R1"})
    for medium, path, _ in PHOTOS:
        _arrange_a_photo(files, medium, path, sequence=SEQUENCE)


def _arrange_a_photo(
    files: ModuleFiles, medium: uuid.UUID, path: str, *, sequence: uuid.UUID
) -> None:
    content = WHOLE.get(path, path.encode())
    facts = {
        "id": medium,
        "fingerprint": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content),
        "file_state": FileState.AVAILABLE,
    }
    files.arrange(Module.MEDIA, "media", facts)
    placed = {"id": medium, "card": CARD, "sequence": sequence, "store_path": path}
    files.arrange(Module.MEDIA, "card_medium", placed)


def test_the_exchange_after_a_take_brings_its_photos_under_one_listed_download(
    laptop: _Laptop,
) -> None:
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
        brought = laptop.stored()

        pacha.thread.tick()

    assert brought == WHOLE
    assert (laptop.stored(), laptop.downloads()) == (WHOLE, FINISHED)


def test_an_exchange_that_reached_no_store_starts_no_download(laptop: _Laptop) -> None:
    with laptop.pacha() as pacha:
        pacha.exchanges.reached = False
        pacha.thread.tick()

    # The core lists a download before it closes, so the closed core shows whether one started.
    assert (laptop.downloads(), laptop.stored()) == ([], {})


def test_an_erased_photo_leaves_a_computer_without_a_connection_and_the_store_later(
    laptop: _Laptop,
) -> None:
    medium, erased_path, _ = PHOTOS[0]
    in_the_store = laptop.shared / MEDIA_FOLDER / erased_path
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
    # The closing exchange brought the erasure, and no work of Media follows that exchange.
    laptop.change_file(medium, FileState.ERASED)
    left = {path: content for path, content in WHOLE.items() if path != erased_path}

    with laptop.pacha() as pacha:
        pacha.exchanges.reached = False
        pacha.thread.tick()
        # PACHA lists a removal from the store before it starts, and it deletes the local copy at
        # once (UC-10 V7.2, D-956).
        without_a_connection = (laptop.stored(), laptop.downloads(), in_the_store.exists())
        pacha.exchanges.reached = True
        pacha.thread.tick()
        _wait(lambda: not in_the_store.exists(), "the erased file leaves the store")

    assert without_a_connection == (left, FINISHED, True)


def test_after_a_silent_store_media_still_does_its_work_on_this_computer(
    laptop: _Laptop, tmp_path: Path
) -> None:
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
    # Each of these reached Media after its last work, as a closing exchange brings them.
    laptop.end_the_assignment()
    for number, state in ((4120, FileState.ERASED), (4121, FileState.RETAINED)):
        medium = uuid.UUID(int=number)
        laptop.hold_a_photo_of_no_take(medium, f"CAM04_R1/DCIM/100MEDIA/IMG_{number}.JPG")
        laptop.change_file(medium, state)
    laptop.bring_a_reference_photo(tmp_path / "bear_left.jpg")
    held_before = len(laptop.stored())
    started = laptop.note_work_apart()

    with laptop.pacha() as pacha:
        pacha.exchanges.reached = False
        pacha.thread.tick()

    # Only the photo that she brought stays here.
    assert held_before == len(PHOTOS) + 2
    assert set(laptop.stored()) == {brought_photo_path(BROUGHT).as_posix()}
    # Media asks the store only on threads apart, and PACHA makes no other attempt before the next
    # exchange (UC-10 V1). Such a thread would also hold PACHA's end for as long as rclone tries.
    assert started == []


def test_the_exchange_that_ends_her_assignment_removes_its_photos(laptop: _Laptop) -> None:
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
        before = laptop.stored()
        pacha.exchanges.brings = laptop.end_the_assignment

        pacha.thread.tick()

    assert (before, laptop.stored()) == (WHOLE, {})


@pytest.mark.parametrize("left_out", ["start_at_opening", "start_before_calls"])
def test_her_copy_goes_before_the_first_call_and_again_after_the_exchange_of_the_opening(
    laptop: _Laptop, monkeypatch: pytest.MonkeyPatch, left_out: str
) -> None:
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
    laptop.files.arrange(Module.SYNCHRONISATION, "person_removal", {"id": ANNOTATOR})
    before = laptop.stored()

    # Either start alone erases it. The opening's exchange may wait long for the store, and it may
    # also be the one that learns of her lost access (UC-36 main-delete.2, D-769).
    monkeypatch.setattr(Core, left_out, lambda _: None)
    with laptop.pacha() as pacha:
        pacha.exchanges.due = False
        pacha.thread.tick()
        erased = laptop.stored()

    assert (before, erased) == (WHOLE, {})


def test_a_start_after_her_removal_erases_the_copy_and_no_later_exchange_brings_it_back(
    laptop: _Laptop,
) -> None:
    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")
    laptop.files.arrange(Module.SYNCHRONISATION, "person_removal", {"id": ANNOTATOR})
    before = laptop.stored()

    with laptop.pacha() as pacha:
        # A tick with no exchange waits for the starts at the opening, which run before it.
        pacha.exchanges.due = False
        pacha.thread.tick()
        erased = laptop.stored()
        pacha.exchanges.due = True
        pacha.thread.tick()

    assert (before, erased) == (WHOLE, {})
    assert (laptop.stored(), laptop.downloads()) == ({}, FINISHED)


def test_the_local_api_answers_while_the_store_holds_a_photo_back(laptop: _Laptop) -> None:
    release = threading.Event()
    asked = laptop.hold("IMG_0002.JPG", release.is_set)
    with laptop.pacha() as pacha:
        try:
            pacha.thread.tick()
            assert asked.wait(PATIENCE)

            listed = pacha.call("list_background_tasks", member=str(ANNOTATOR))
        finally:
            release.set()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")

    assert isinstance(listed, list)
    assert [(task["kind"], task["state"]) for task in listed] == [("Download", "Running")]
    assert laptop.stored() == WHOLE


class _NoKey:
    """This computer's key before it founded or joined an organisation."""

    @staticmethod
    def key() -> ComputerKeyId | None:
        """Give no key."""
        return None


@pytest.mark.parametrize("has_key", [True, False], ids=["no-store", "no-key"])
def test_before_a_sign_in_a_start_and_an_exchange_fail_nothing_and_download_nothing(
    laptop: _Laptop, caplog: pytest.LogCaptureFixture, *, has_key: bool
) -> None:
    root = store_path(laptop.shared.parent)
    parts = parts_over_a_drive(None, root, None if has_key else _NoKey())

    with caplog.at_level(logging.WARNING), laptop.pacha(parts) as pacha:
        ran = pacha.thread.tick()

    assert ran
    faults = [r.getMessage() for r in caplog.records if r.name == core_thread.__name__]
    assert faults == []
    assert (laptop.stored(), laptop.downloads()) == ({}, [])


def test_a_download_that_the_closing_cut_goes_on_at_the_next_start(laptop: _Laptop) -> None:
    # PACHA closes while the second photo travels. The next start goes on under the same task
    # and leaves the first photo as it is (QA-9; UC-50 V3).
    cores: list[Core] = []
    asked = laptop.hold("IMG_0002.JPG", lambda: any(core.apart.stopping for core in cores))
    with laptop.pacha() as pacha:
        cores.append(pacha.core)
        pacha.thread.tick()
        assert asked.wait(PATIENCE)
    after_the_closing = (sorted(laptop.stored()), laptop.downloads())

    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: laptop.downloads() == FINISHED, "the download finishes")

    first = PHOTOS[0][1]
    assert after_the_closing == ([first], [(str(ANNOTATOR), "Download", "Running")])
    assert laptop.stored() == WHOLE
    names = ["IMG_0001.JPG", "IMG_0002.JPG", "IMG_0002.JPG", "IMG_0003.JPG"]
    assert laptop.fetched == names


def test_a_reference_photo_goes_up_even_when_the_start_of_the_downloads_fails(
    laptop: _Laptop, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Each start of a moment fails alone, so a fault that stays in one never holds the others.
    def refuse(*_: object) -> bool:
        message = "the local store refused the removal"
        raise OSError(message)

    laptop.patch.setattr(AssignmentMedia, "start", refuse)
    laptop.bring_a_reference_photo(tmp_path / "bear_left.jpg")

    with caplog.at_level(logging.WARNING), laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: bool(laptop.recorded_photo()), "the photo's record")

    faults = [r.getMessage() for r in caplog.records if r.name == core_thread.__name__]
    assert faults == ["a start of the moment ARRIVAL stopped: OSError"]


def test_the_exchange_after_a_reference_photo_keeps_sends_and_records_it(
    laptop: _Laptop, tmp_path: Path
) -> None:
    laptop.bring_a_reference_photo(tmp_path / "bear_left.jpg")

    with laptop.pacha() as pacha:
        pacha.thread.tick()
        _wait(lambda: bool(laptop.recorded_photo()), "the photo's record")

    kept = laptop.stored()[brought_photo_path(BROUGHT).as_posix()]
    assert (laptop.shared / MEDIA_FOLDER / str(BROUGHT)).read_bytes() == kept
    assert laptop.recorded_photo() == [(hashlib.sha256(kept).hexdigest(),)]
