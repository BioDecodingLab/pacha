"""The founder's exchange uploads a finished card's files after its records, apart (D-574).

The founder's computer wires the module's parts as the core does, over a fake store that notes
the order of its writes and can hold a card's files while a test looks. The upload runs on a
thread of its own and hands its writes back; the test's thread stands in for the core's thread
and runs those steps. Every card, photo and folder is invented.
"""

# pylint: disable=duplicate-code  # The founder is wired as in test_founding_join_code_exchange.py.

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pacha.local_api.core_thread import ThreadsApart
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import (
    SynchronisationScope,
    SynchronisationTrigger,
    TaskKind,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.work import WorkApart
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoExtraKeys,
    ThisComputersWaiting,
)
from pacha.synchronisation.exchange_store import ArrivalHistory, ExchangeOutcome
from pacha.synchronisation.media_upload import UPLOAD_WORK, UploadedMedia, UploadParts
from pacha.synchronisation.room_ports import StoreRoom
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.exchange_world import SHARED, FakeStampChecker, RecordingWork, world_in
from tests.support.founding import DETAILS, PLACE, FakeOpenAssignments, access
from tests.support.media_upload import (
    FakeMediaFiles,
    InlineApart,
    StoreHashes,
    medium_file,
    note_cards,
)
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import RESERVE_LEFT, FakeRoom
from tests.support.synchronisation import (
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeOrganisationFolders,
)

REQUEST: Final = SynchronisationTrigger.REQUEST
ROOT: Final = "Shared drive/PACHA · Ridge Trust"
CARD_FOLDER: Final = f"{ROOT}/shared/media/CAM03_R1"


@dataclass
class _NotingStore(FakeCloudStore):
    """Notes each written path in order, and holds every media write while ``held`` is clear."""

    written: list[str] = field(default_factory=list)
    held: threading.Event = field(default_factory=threading.Event)
    waiting: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self.held.set()

    def write_file(self, path: str, content: bytes) -> None:
        """Write a file; a media file first waits until the test lets it through."""
        if path.startswith(CARD_FOLDER):
            self.waiting.set()
            assert self.held.wait(timeout=30), "the test never let the media write through"
        super().write_file(path, content)
        self.written.append(path)


@dataclass(frozen=True)
class _Founder:
    own: OwnFile
    service: Synchronisation
    store: _NotingStore
    work: RecordingWork

    def person(self) -> PersonId:
        (row,) = self.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        return PersonId(uuid.UUID(row[0]))

    def exchanges(self) -> int:
        (row,) = self.own.connection.execute("SELECT COUNT(*) FROM exchange_log").fetchall()
        return int(row[0])


@contextmanager
def _founder(
    folder: Path, media: FakeMediaFiles, apart: WorkApart, room: StoreRoom | None = None
) -> Iterator[_Founder]:
    store = _NotingStore()
    secrets = FakeComputerKeyStore()
    folders = FolderList((SHARED,))
    work = RecordingWork()
    with (
        world_in(folder / "world", store) as world,
        open_own_file(folder) as own,
        RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        bus = RecordBus(ArrivalHistory(own), ThisComputersWaiting(own, outbox, folders, secrets))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        # Media's records of the card's files would note the card, as in the composed core.
        note_cards(own, media)
        services = ExchangeServices(
            cloud=store,
            folders=folders,
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            extra_keys=NoExtraKeys(),
            time=world.clock,
            hashes=StoreHashes(store),
            kept=FakeOrganisationFolders(ROOT),
            room=room,
        )
        parts = ExchangeParts(
            own,
            outbox,
            bus,
            work,
            world.clock,
            secrets,
            services,
            folder / "outgoing",
            UploadParts(media=media, shared_copy_of=lambda _content: None, apart=apart),
        )
        service = Synchronisation(
            own,
            Collaborators(
                storage=ScriptedStorage(FakeCloudStore(), ConsoleScript()),
                secrets=secrets,
                clock=world.clock,
                settings=LocalSettings(FakeInterfaceLocale("en_US")),
                outbox=outbox,
                bus=bus,
                assignments=FakeOpenAssignments(),
                disk_lock=FakeDiskLock(),
                exchange=FoundedExchange(parts),
            ),
        )
        service.found_organisation(access(), PLACE, DETAILS)
        yield _Founder(own, service, store, work)


def _finished_card(media: FakeMediaFiles, count: int) -> None:
    card = CardId(uuid.uuid4())
    for number in range(1, count + 1):
        content = f"invented photo {number}".encode()
        media.add(medium_file(card, f"CAM03_R1/DCIM/0515{number:04}.JPG", content), content)


def test_an_exchange_of_records_and_media_uploads_a_finished_card_after_its_records(
    tmp_path: Path,
) -> None:
    media = FakeMediaFiles()
    _finished_card(media, 2)
    with _founder(tmp_path, media, InlineApart()) as founder:
        person = founder.person()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        written = list(founder.store.written)
        uploaded = UploadedMedia(founder.own).uploaded()

    media_writes = [path for path in written if path.startswith(CARD_FOLDER)]
    assert media_writes == [
        f"{CARD_FOLDER}/DCIM/05150001.JPG",
        f"{CARD_FOLDER}/DCIM/05150002.JPG",
    ]
    assert written.index(media_writes[0]) > 0, "the founding's record file goes up first"
    assert uploaded == {medium.medium for medium in media.files}


def test_an_exchange_of_records_only_leaves_the_card_waiting(tmp_path: Path) -> None:
    media, apart = FakeMediaFiles(), InlineApart()
    _finished_card(media, 2)
    with _founder(tmp_path, media, apart) as founder:
        person = founder.person()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_ONLY)

        written = list(founder.store.written)
        uploaded = UploadedMedia(founder.own).uploaded()

    assert written
    assert not [path for path in written if path.startswith(CARD_FOLDER)]
    assert uploaded == set()
    assert apart.started == 0


def test_an_exchange_with_only_the_reserve_left_uploads_no_card_file(tmp_path: Path) -> None:
    # A store that counts as full takes only the acts of the reserve, so no medium goes into the
    # reserve and the card waits for room (D-891).
    media, apart = FakeMediaFiles(), InlineApart()
    _finished_card(media, 2)
    with _founder(tmp_path, media, apart, FakeRoom(RESERVE_LEFT)) as founder:
        person = founder.person()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        written = list(founder.store.written)
        uploaded = UploadedMedia(founder.own).uploaded()
        (outcome,) = founder.own.connection.execute(
            "SELECT outcome FROM exchange_log ORDER BY rowid DESC LIMIT 1"
        ).fetchone()

    assert outcome == ExchangeOutcome.FULL.value
    assert not [path for path in written if path.startswith(CARD_FOLDER)]
    assert uploaded == set()
    assert apart.started == 0


def test_a_record_exchange_runs_while_an_upload_waits_on_the_store(tmp_path: Path) -> None:
    media, apart = FakeMediaFiles(), ThreadsApart()
    _finished_card(media, 2)
    with _founder(tmp_path, media, apart) as founder:
        person = founder.person()
        founder.store.held.clear()
        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)
        assert founder.store.waiting.wait(timeout=30)
        before = founder.exchanges()

        # The upload's thread waits on the store, and this thread, the core's, exchanges again.
        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        during = founder.exchanges()
        uploaded_during = UploadedMedia(founder.own).uploaded()
        founder.store.held.set()
        _join_upload_thread()
        apart.run_waiting()
        uploaded = UploadedMedia(founder.own).uploaded()
        tasks = [task.kind for task in founder.work.tasks if task.kind is TaskKind.UPLOAD]
        apart.close()

    assert during == before + 1
    assert uploaded_during == set()
    assert uploaded == {medium.medium for medium in media.files}
    assert tasks == [TaskKind.UPLOAD]


def _join_upload_thread() -> None:
    for thread in threading.enumerate():
        if thread.name == f"pacha-{UPLOAD_WORK}":
            thread.join(timeout=30)
