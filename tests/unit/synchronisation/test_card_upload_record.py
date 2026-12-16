"""Unit tests of the record that a card's imported media all lie in the cloud store (UC-10 V3.2).

The computer that imported a card writes a ``CardUpload`` record once the last medium that it
imported of the card reached the store with its fingerprint (D-584). A medium that waits, or
that fails its check, holds the record back, and a later import that adds media writes a record
of its own. A cancel that takes effect at the card's last file still writes the record. Each
test arranges Media's view, a fake store and Synchronisation's own file in the test's folder,
then runs the upload. Every card, file and folder is invented.
"""

import tempfile
import uuid
from collections.abc import Sequence
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import CardId, ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.synchronisation.domain import CardUpload
from pacha.synchronisation.media_upload import OutboxCardUploads, UploadedMedia, UploadTasks
from pacha.synchronisation.records import (
    CARD_UPLOAD,
    VERSION,
    CardUploadBody,
    RecordMaker,
    read_body,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import FakeClock
from tests.support.exchange_world import SHARED, world_in
from tests.support.media_upload import (
    CardRecords,
    DeferredApart,
    FakeMediaFiles,
    StoreHashes,
    UploadWork,
    cloud_path,
    medium_file,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore

PERSON = PersonId(uuid.UUID(int=7))
SHARED_KIND = FolderKind.SHARED_FOLDER
# Any 64 lower-case hexadecimal digits name a key, since no test here checks a signature.
KEY = ComputerKeyId("0" * 64)


@pytest.fixture
def own_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


def _card(media: FakeMediaFiles, label: str, count: int, *, first: int = 1) -> CardId:
    card = next((medium.card for medium in media.files if label in medium.store_path), None)
    card = CardId(uuid.uuid4()) if card is None else card
    for number in range(first, first + count):
        content = f"{label} photo {number}".encode()
        media.add(medium_file(card, f"{label}/DCIM/0515{number:04}.JPG", content), content)
    return card


def test_the_record_follows_the_last_medium_of_a_card(own_folder: Path) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    card = _card(media, "CAM03_R1", 3)
    with open_own_file(own_folder) as own:
        records = CardRecords(own)

        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)

    assert records.written == [(card, PERSON)]
    assert records.noted == [{medium.medium for medium in media.files}]


def test_each_card_gets_its_own_record(own_folder: Path) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    first = _card(media, "CAM03_R1", 2)
    second = _card(media, "CAM09_R2", 1)
    with open_own_file(own_folder) as own:
        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)

    assert records.written == [(first, PERSON), (second, PERSON)]


def test_a_medium_that_this_computer_lacks_holds_the_record_back(own_folder: Path) -> None:
    media, cloud, records, work = FakeMediaFiles(), FakeCloudStore(), CardRecords(), UploadWork()
    _card(media, "CAM03_R1", 3)
    del media.contents[media.files[2].medium]
    with open_own_file(own_folder) as own:
        upload_over(own, media, cloud, StoreHashes(cloud), work, records=records).upload_waiting(
            PERSON
        )
        uploaded = UploadedMedia(own).uploaded()

    assert uploaded == {medium.medium for medium in media.files[:2]}
    assert [task.state for task in work.tasks] == ["finished"]
    assert not records.written


def test_a_medium_that_fails_its_check_three_times_holds_the_record_back_until_it_goes_up(
    own_folder: Path,
) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    card = _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED_KIND, media.files[1])})
    with open_own_file(own_folder) as own:
        works = [UploadWork() for _ in range(3)]
        for work in works:
            upload_over(own, media, cloud, hashes, work, records=records).upload_waiting(PERSON)
        after_three_tries = list(records.written)
        hashes.wrong.clear()

        upload_over(own, media, cloud, hashes, UploadWork(), records=records).upload_waiting(PERSON)

    assert [work.tasks[0].state for work in works] == ["failed"] * 3
    assert not after_three_tries
    assert records.written == [(card, PERSON)]


def test_a_failed_card_whose_failing_file_this_computer_then_lacks_writes_no_record(
    own_folder: Path,
) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    _card(media, "CAM03_R1", 2)
    failing = media.files[1]
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED_KIND, failing)})
    with open_own_file(own_folder) as own:
        upload_over(own, media, cloud, hashes, UploadWork(), records=records).upload_waiting(PERSON)
        del media.contents[failing.medium]

        upload_over(own, media, cloud, hashes, UploadWork(), records=records).upload_waiting(PERSON)

    assert not records.written


def test_a_card_cancelled_halfway_writes_no_record(own_folder: Path) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    _card(media, "CAM03_R1", 3)
    with open_own_file(own_folder) as own:
        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(cancel_at=1), records=records
        ).upload_waiting(PERSON)

    assert not records.written


def test_a_cancel_at_a_card_s_last_file_writes_the_record_and_keeps_the_task_cancelled(
    own_folder: Path,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=2)
    card = _card(media, "CAM03_R1", 2)
    with open_own_file(own_folder) as own:
        records = CardRecords(own)
        upload = upload_over(own, media, cloud, StoreHashes(cloud), work, records=records)

        upload.upload_waiting(PERSON)
        # A later run reads no held card, so the record goes out once.
        upload.upload_waiting(PERSON)
        held = UploadTasks(own).cancelled()

    # UC-10 V3.2 records the card once its last photo is in the store, while UC-50 V1.2 keeps
    # the cancelled task until her restart.
    assert records.written == [(card, PERSON)]
    assert records.noted == [{medium.medium for medium in media.files}]
    assert [task.state for task in work.tasks] == ["stopped"]
    assert held == {card}


def test_a_cancel_that_the_card_s_last_files_outran_still_writes_the_record(
    own_folder: Path,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=1)
    card = _card(media, "CAM03_R1", 3)
    apart = DeferredApart()
    with open_own_file(own_folder) as own:
        records = CardRecords(own)
        upload_over(
            own, media, cloud, StoreHashes(cloud), work, apart=apart, records=records
        ).upload_waiting(PERSON)

        # The upload's thread sent all three files before the core's thread met the cancel.
        apart.run_waiting()
        held = UploadTasks(own).cancelled()

    assert records.written == [(card, PERSON)]
    assert [task.state for task in work.tasks] == ["stopped"]
    assert held == {card}


def test_a_card_held_after_its_run_lost_its_end_writes_the_record_before_the_hold(
    own_folder: Path,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    card = _card(media, "CAM03_R1", 2)
    apart = DeferredApart()
    with open_own_file(own_folder) as own:
        records = CardRecords(own)
        upload_over(
            own, media, cloud, StoreHashes(cloud), work, apart=apart, records=records
        ).upload_waiting(PERSON)
        # PACHA closes after the last file's note, then the person dismisses the interrupted
        # task, which the list shows cancelled (UC-50 V4.2).
        apart.steps.pop()
        apart.run_waiting()
        work.tasks[0].dismissed = True

        for _run in range(2):
            upload_over(
                own, media, cloud, StoreHashes(cloud), work, records=records
            ).upload_waiting(PERSON)
        held = UploadTasks(own).cancelled()

    assert records.written == [(card, PERSON)]
    # The hold comes after the record, so a stop between the two repeats the record (D-577).
    assert records.held == [False]
    assert [task.state for task in work.tasks] == ["stopped"]
    assert held == {card}


def test_a_card_held_while_a_medium_still_waits_writes_no_record(own_folder: Path) -> None:
    media, cloud, records, work = FakeMediaFiles(), FakeCloudStore(), CardRecords(), UploadWork()
    card = _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED_KIND, media.files[1])})
    with open_own_file(own_folder) as own:
        upload_over(own, media, cloud, hashes, work, records=records).upload_waiting(PERSON)
        # The person dismisses the failed task, which the list shows cancelled (UC-50 V4.2).
        work.tasks[0].dismissed = True

        upload_over(own, media, cloud, hashes, work, records=records).upload_waiting(PERSON)
        held = UploadTasks(own).cancelled()
        uploaded = UploadedMedia(own).uploaded()

    # The second photo never reached the store, so UC-10 V3.2 holds the record back while the
    # run holds the card.
    assert held == {card}
    assert uploaded == {media.files[0].medium}
    assert not records.written


def test_the_record_goes_out_while_the_card_s_task_is_still_kept(own_folder: Path) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    card = _card(media, "CAM03_R1", 2)
    with open_own_file(own_folder) as own:
        records = CardRecords(own)

        upload_over(own, media, cloud, StoreHashes(cloud), work, records=records).upload_waiting(
            PERSON
        )
        kept = UploadTasks(own).task_of(card)

    # The task ends after the record, so a stop between the two repeats the record at the next
    # run instead of losing it (D-577).
    assert records.kept == [True]
    assert kept is None
    assert [task.state for task in work.tasks] == ["finished"]


def test_a_later_import_that_adds_media_writes_a_second_record(own_folder: Path) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    card = _card(media, "CAM03_R1", 2)
    with open_own_file(own_folder) as own:
        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)
        _card(media, "CAM03_R1", 1, first=3)

        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)

    assert records.written == [(card, PERSON), (card, PERSON)]


def test_a_card_named_again_with_every_medium_up_writes_no_second_record(
    own_folder: Path,
) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    card = _card(media, "CAM03_R1", 2)
    with open_own_file(own_folder) as own:
        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)

        # A replay of Media's records names every card again (C52 of D-1079).
        upload_over(
            own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
        ).upload_waiting(PERSON)

    assert records.written == [(card, PERSON)]


def test_a_run_whose_last_step_was_dropped_writes_the_record_at_the_next_run(
    own_folder: Path,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    card = _card(media, "CAM03_R1", 2)
    apart = DeferredApart()
    with open_own_file(own_folder) as own:
        records = CardRecords(own)
        upload_over(
            own, media, cloud, StoreHashes(cloud), work, apart=apart, records=records
        ).upload_waiting(PERSON)
        # PACHA closes after the last file's note: the run's end never reaches the core's thread.
        apart.steps.pop()
        apart.run_waiting()
        before = list(records.written)

        upload_over(own, media, cloud, StoreHashes(cloud), work, records=records).upload_waiting(
            PERSON
        )
        kept = UploadTasks(own).task_of(card)

    assert not before
    assert records.written == [(card, PERSON)]
    # The task ends after the record, so a stop between the two repeats the record (D-577).
    assert records.kept == [True]
    assert [task.state for task in work.tasks] == ["finished"]
    assert kept is None


@given(
    st.integers(min_value=1, max_value=4).flatmap(
        lambda count: st.tuples(
            st.just(count),
            st.sets(st.integers(min_value=0, max_value=count - 1)),
            st.sets(st.integers(min_value=0, max_value=count - 1)),
        )
    )
)
def test_a_card_has_its_record_exactly_when_every_medium_went_up(
    arranged: tuple[int, set[int], set[int]],
) -> None:
    count, lacking, failing = arranged
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    card = _card(media, "CAM03_R1", count)
    for index in lacking:
        del media.contents[media.files[index].medium]
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED_KIND, media.files[i]) for i in failing})
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        upload_over(own, media, cloud, hashes, UploadWork(), records=records).upload_waiting(PERSON)
        every_medium_up = UploadedMedia(own).all_uploaded([m.medium for m in media.files])

    assert every_medium_up == (not lacking and not failing)
    assert records.written == ([(card, PERSON)] if every_medium_up else [])


class _OutboxReader:
    """Notes, at each act the bus hears of, whether the outbox already holds its records."""

    def __init__(self, outbox: RecordOutbox) -> None:
        self._outbox = outbox
        self.heard: list[tuple[Record, bool]] = []

    def saved(self, records: Sequence[Record]) -> None:
        held = {record.identifier for record in self._outbox.records_for(SHARED)}
        self.heard.extend((record, record.identifier in held) for record in records)


def _written(folder: Path, card: CardId) -> tuple[list[Record], list[tuple[Record, bool]], str]:
    """Write one card's record on a computer whose bus has a listener; give what each saw."""
    with world_in(folder) as world:
        computer = world.computer("lena")
        reader = _OutboxReader(computer.outbox)
        computer.bus.listen(reader)
        records = OutboxCardUploads(
            RecordMaker(world.clock, computer.key), computer.outbox, computer.bus
        )

        records.write(card, PERSON)

        return computer.outbox.records_for(SHARED), reader.heard, computer.key


def test_the_written_record_names_the_card_its_author_and_this_computer_s_key(
    tmp_path: Path,
) -> None:
    card = CardId(uuid.uuid4())

    held, _heard, key = _written(tmp_path / "world", card)

    assert [
        (record.type, record.version, record.author, record.key, read_body(CardUploadBody, record))
        for record in held
    ] == [(CARD_UPLOAD, VERSION, PERSON, key, CardUploadBody(card=card))]


def test_the_written_record_reaches_the_bus_once_the_outbox_holds_it(tmp_path: Path) -> None:
    held, heard, _key = _written(tmp_path / "world", CardId(uuid.uuid4()))

    assert [(record.identifier, was_held) for record, was_held in heard] == [
        (record.identifier, True) for record in held
    ]


@given(st.uuids())
def test_a_card_upload_body_reads_back_as_written(card_id: uuid.UUID) -> None:
    card = CardId(card_id)
    with tempfile.TemporaryDirectory() as folder:
        record = CardUpload(card).record_of(RecordMaker(FakeClock(), KEY), PERSON)
        with RecordOutbox(Path(folder) / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
            outbox.append(record)
            kept = outbox.records_for(SHARED)

    assert [read_body(CardUploadBody, record) for record in kept] == [CardUploadBody(card=card)]
