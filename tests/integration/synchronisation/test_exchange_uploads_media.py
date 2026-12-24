"""The founder's exchange uploads a finished card's files after its records, apart (D-574).

The founder's computer wires the module's parts as the core does (``founded_uploader``), over a
fake store that notes the order of its writes and can hold a card's files while a test looks.
The upload runs on a thread of its own and hands its writes back; the test's thread stands in
for the core's thread and runs those steps. Once the card's files are all up, the outbox holds
the card's ``CardUpload`` record for the next exchange (UC-10 V3.2). Every card, photo and
folder is invented.
"""

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pacha.local_api.core_thread import ThreadsApart
from pacha.shared_kernel.enumerations import (
    SynchronisationScope,
    SynchronisationTrigger,
    TaskKind,
)
from pacha.shared_kernel.identifiers import CardId
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.media_upload import UPLOAD_WORK, UploadedMedia
from pacha.synchronisation.records import CardUploadBody, read_body
from tests.support.founded_upload import founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart, medium_file
from tests.support.store_room import RESERVE_LEFT, FakeRoom
from tests.support.synchronisation import FakeCloudStore

REQUEST: Final = SynchronisationTrigger.REQUEST
CARD_FOLDER: Final = "shared/media/CAM03_R1"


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


def _finished_card(media: FakeMediaFiles, count: int) -> CardId:
    card = CardId(uuid.uuid4())
    for number in range(1, count + 1):
        content = f"invented photo {number}".encode()
        media.add(medium_file(card, f"CAM03_R1/DCIM/0515{number:04}.JPG", content), content)
    return card


def test_an_exchange_of_records_and_media_uploads_a_finished_card_after_its_records(
    tmp_path: Path,
) -> None:
    media = FakeMediaFiles()
    _finished_card(media, 2)
    with founded_uploader(tmp_path, media, InlineApart(), _NotingStore()) as founder:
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


def test_the_card_s_record_waits_in_the_outbox_once_its_files_are_up(tmp_path: Path) -> None:
    media = FakeMediaFiles()
    card = _finished_card(media, 2)
    with founded_uploader(tmp_path, media, InlineApart(), _NotingStore()) as founder:
        person = founder.person()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        card_uploads = founder.card_uploads()

    assert [(record.author, read_body(CardUploadBody, record).card) for record in card_uploads] == [
        (person, card)
    ]


def test_an_exchange_of_records_only_leaves_the_card_waiting(tmp_path: Path) -> None:
    media, apart = FakeMediaFiles(), InlineApart()
    _finished_card(media, 2)
    with founded_uploader(tmp_path, media, apart, _NotingStore()) as founder:
        person = founder.person()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_ONLY)

        written = list(founder.store.written)
        uploaded = UploadedMedia(founder.own).uploaded()
        card_uploads = founder.card_uploads()

    assert written
    assert not [path for path in written if path.startswith(CARD_FOLDER)]
    assert uploaded == set()
    assert not card_uploads
    assert apart.started == 0


def test_a_computer_whose_kept_folder_an_update_cleared_uploads_no_card_file(
    tmp_path: Path,
) -> None:
    media, apart = FakeMediaFiles(), InlineApart()
    _finished_card(media, 2)
    with founded_uploader(tmp_path, media, apart, _NotingStore()) as founder:
        person = founder.person()
        # The names of the folders lead nowhere without the path (S2 of D-1061), so an upload
        # would only list a failed task at each exchange.
        founder.kept.forget()

        founder.service.synchronise(person, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        uploaded = UploadedMedia(founder.own).uploaded()

    assert uploaded == set()
    assert apart.started == 0


def test_an_exchange_with_only_the_reserve_left_uploads_no_card_file(tmp_path: Path) -> None:
    # A store that counts as full takes only the acts of the reserve, so no medium goes into the
    # reserve and the card waits for room (D-891).
    media, apart = FakeMediaFiles(), InlineApart()
    _finished_card(media, 2)
    with founded_uploader(
        tmp_path, media, apart, _NotingStore(), room=FakeRoom(RESERVE_LEFT)
    ) as founder:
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
    with founded_uploader(tmp_path, media, apart, _NotingStore()) as founder:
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
