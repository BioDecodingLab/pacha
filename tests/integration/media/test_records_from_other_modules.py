"""Media keeps what other modules' records hand it, and erases a deleted person's copy.

The records travel through the bus of the shared kernel to Media's subscriber over a real SQLite
file (D-1056, D-1057). The Field register's reference distance sets a medium's distance once it
counts (D-1088, UC-13 V7). Annotation's reference photo names a brought photo, which the computer
that signed it keeps without metadata (UC-49 main-create.2). The computer of a person deleted or
set inactive erases the organisation's media once that record has arrived, and keeps none again
(D-769, UC-36 main-delete.2, main-update.2). Every card, person and photo is invented.
"""

import dataclasses
import errno
import io
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest
from PIL import Image
from pydantic import JsonValue

from pacha.media.adapters import LocalMediaStore
from pacha.media.local_copy import LocalCopy, brought_photo_path, stored_paths
from pacha.media.reactions import (
    REFERENCE_DISTANCE,
    REFERENCE_PHOTO,
    BroughtPhotoHandler,
    ReferenceDistanceHandler,
)
from pacha.media.records import RECORD_VERSION, latest_medium_records, medium_body
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import BroughtPhotoRow, CardMediumRow, MediaRow, RowRecordRow
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, make_record
from tests.support.bus import History, Waiting, arrival
from tests.support.media import FakeComputers
from tests.support.media_world import KEY, MediaWorld, burst, jpeg, local

CARD = "/cards/CAM07_R2"
COORDINATOR = PersonId(uuid.UUID(int=9101))
EXPERT = PersonId(uuid.UUID(int=9102))
HER_COMPUTER = ComputerKeyId("e" * 64)


@dataclasses.dataclass
class Scene:
    """Media's world with an imported card, and the history that the bus reads.

    Attributes:
        world: Media's world; its import signed every medium with its own key.
        history: The records that have arrived, in arrival order.
        made: The records handed to the bus, which arrive when the test lands them.
        minute: The minute of the next arrival's stamp.
    """

    world: MediaWorld
    history: History
    made: list[Record]
    minute: int = 0

    def subscribe(self) -> MediaSubscriber:
        """Start Media's subscriber over its file, as the core does at each start."""
        subscriber = MediaSubscriber(self.world.own)
        bus = RecordBus(self.history, Waiting(self.history, self.made))
        bus.subscribe(subscriber.subscriber)
        bus.catch_up()
        return subscriber

    def land(self, record: Record, verdict: Verdict = Verdict.COUNTS) -> None:
        """Make a record arrive with a verdict, then let a started subscriber catch up."""
        self.minute += 1
        self.history.land(arrival(record, self.minute, verdict))
        self.subscribe()

    def medium(self) -> MediaId:
        """Give the card's first medium."""
        return MediaId(uuid.UUID(self.world.card_media()[0].id))

    def distance_of(self, medium: MediaId) -> float | None:
        """Read the reference distance that Media's file keeps for a medium."""
        with self.world.own.bound():
            distance: float | None = CardMediumRow.get_by_id(str(medium)).reference_distance_metres
        return distance

    def record(
        self,
        record_type: str,
        body: dict[str, JsonValue],
        *,
        key: ComputerKeyId = HER_COMPUTER,
        author: PersonId = COORDINATOR,
        superseded_record: RecordId | None = None,
    ) -> Record:
        """Make another module's record, signed by a computer of the test's choice."""
        return make_record(
            self.world.shell.clock,
            record_type=record_type,
            version=1,
            author=author,
            key=key,
            body=body,
            superseded_record=superseded_record,
        )


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[Scene]:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(local(2025, 11, 2, 6, 0), [4, 4]))
        world.import_card(CARD)
        history = History()
        made = list(world.outbox.appended)
        result = Scene(world, history, made)
        for record in made:
            result.land(record)
        yield result


def _distance(scene: Scene, medium: MediaId, metres: float) -> Record:
    return scene.record(REFERENCE_DISTANCE, {"medium": str(medium), "distance_metres": metres})


def test_a_counted_distance_sets_the_medium_and_a_second_handing_changes_nothing(
    scene: Scene,
) -> None:
    medium = scene.medium()
    record = _distance(scene, medium, 3.5)

    scene.land(record)

    assert scene.distance_of(medium) == 3.5
    counted = record.model_copy(update={"verdict": Verdict.COUNTS})
    with scene.world.own.transaction():
        ReferenceDistanceHandler(scene.world.own).handle(counted, None)
    assert scene.distance_of(medium) == 3.5


@pytest.mark.parametrize("verdict", [None, Verdict.NOT_COUNTED])
def test_a_waiting_or_refused_distance_sets_nothing(scene: Scene, verdict: Verdict | None) -> None:
    medium = scene.medium()
    record = _distance(scene, medium, 2.0).model_copy(update={"verdict": verdict})

    with scene.world.own.transaction():
        ReferenceDistanceHandler(scene.world.own).handle(record, None)

    assert scene.distance_of(medium) is None


@pytest.mark.parametrize("value", [0, -1.5, "3", True, None])
def test_a_body_without_a_distance_above_zero_sets_nothing(scene: Scene, value: JsonValue) -> None:
    medium = scene.medium()

    scene.land(scene.record(REFERENCE_DISTANCE, {"medium": str(medium), "distance_metres": value}))

    assert scene.distance_of(medium) is None


def test_the_distance_that_arrives_last_replaces_the_first(scene: Scene) -> None:
    medium = scene.medium()
    first, second = _distance(scene, medium, 2.0), _distance(scene, medium, 4.0)

    scene.land(second)
    scene.land(first)

    assert scene.distance_of(medium) == 2.0


def test_a_medium_record_made_without_the_distance_keeps_the_distance(scene: Scene) -> None:
    medium = scene.medium()
    scene.land(_distance(scene, medium, 5.0))
    with scene.world.own.bound():
        body = medium_body(
            CardMediumRow.get_by_id(str(medium)), MediaRow.get_by_id(str(medium)), {}
        )
        superseded = latest_medium_records({medium})[medium]
    # A computer that had not received the distance writes the medium again without it.
    body["reference_distance_metres"] = None
    moved = make_record(
        scene.world.shell.clock,
        record_type="CardMedium",
        version=RECORD_VERSION,
        author=COORDINATOR,
        key=HER_COMPUTER,
        body=body,
        superseded_record=superseded,
    )

    scene.land(moved)

    assert scene.distance_of(medium) == 5.0


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint(scene: Scene) -> None:
    medium = scene.medium()
    scene.land(_distance(scene, medium, 1.5))
    before = scene.subscribe().checkpoint
    reads = scene.history.reads

    restarted = scene.subscribe()

    assert restarted.checkpoint == before == scene.history.last()
    assert scene.history.reads == reads + 1
    assert scene.distance_of(medium) == 1.5


def _photo_record(
    scene: Scene,
    file: Path | None,
    *,
    key: ComputerKeyId = KEY,
    superseded: Record | None = None,
    medium_number: int | None = None,
) -> Record:
    """Write an expert's reference photo; a medium number fixes the order in which runs read it."""
    photo = superseded.body["photo"] if superseded is not None else str(uuid.uuid4())
    if superseded is not None:
        medium = superseded.body["medium"]
    elif medium_number is not None:
        medium = str(uuid.UUID(int=medium_number))
    else:
        medium = str(uuid.uuid4())
    return scene.record(
        REFERENCE_PHOTO,
        {"photo": photo, "medium": medium, "file": None if file is None else str(file)},
        key=key,
        author=EXPERT,
        superseded_record=None if superseded is None else superseded.identifier,
    )


def _brought(scene: Scene) -> set[str]:
    with scene.world.own.bound():
        return {row.id for row in BroughtPhotoRow.select()}


def _kept_files(scene: Scene) -> int:
    with scene.world.own.bound():
        return RowRecordRow.select().where(RowRecordRow.record_type == REFERENCE_PHOTO).count()


def test_a_reference_photo_names_a_brought_photo_once_however_often_it_is_handed(
    scene: Scene, tmp_path: Path
) -> None:
    record = _photo_record(scene, tmp_path / "bear_left.jpg")

    scene.land(record)
    with scene.world.own.transaction():
        BroughtPhotoHandler(scene.world.own).handle(record, None)

    assert _brought(scene) == {record.body["medium"]}
    assert _kept_files(scene) == 1


def test_a_refused_first_version_leaves_no_brought_photo(scene: Scene, tmp_path: Path) -> None:
    record = _photo_record(scene, tmp_path / "bear_left.jpg")
    scene.world.outbox.bus.hand_on_waiting([record])

    scene.land(record, Verdict.NOT_COUNTED)

    assert _brought(scene) == set()
    assert _kept_files(scene) == 0


def test_a_later_version_of_a_photo_keeps_its_brought_photo(scene: Scene, tmp_path: Path) -> None:
    first = _photo_record(scene, tmp_path / "bear_left.jpg")
    scene.land(first)

    scene.land(_photo_record(scene, None, superseded=first), Verdict.NOT_COUNTED)

    assert _brought(scene) == {first.body["medium"]}


@pytest.fixture
def laptop(scene: Scene, tmp_path: Path) -> LocalCopy:
    store = LocalMediaStore(tmp_path / "laptop", stored_paths(scene.world.own))
    scene.world.ports = dataclasses.replace(scene.world.ports, store=store)
    return LocalCopy(scene.world.own, scene.world.ports)


def test_the_computer_that_signed_a_photo_keeps_it_without_metadata(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    given = tmp_path / "bear_left.jpg"
    original = jpeg(local(2024, 3, 9, 17, 5), gps=True)
    given.write_bytes(original)
    record = _photo_record(scene, given)
    scene.land(record)

    assert laptop.keep_brought_photos() == 1

    kept = tmp_path / "laptop" / brought_photo_path(MediaId(uuid.UUID(str(record.body["medium"]))))
    with Image.open(io.BytesIO(kept.read_bytes())) as photo, Image.open(given) as source:
        assert dict(source.getexif())
        assert not dict(photo.getexif())
        assert photo.size == source.size
    assert given.read_bytes() == original
    assert laptop.keep_brought_photos() == 0


def test_a_brought_file_that_is_no_image_stops_no_other_photo(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    broken, given = tmp_path / "bear_cut.jpg", tmp_path / "bear_left.jpg"
    broken.write_bytes(b"\xff\xd8\xff\xe0 cut short")
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 4)))
    # The broken photo sorts first, so a run that stopped at it would keep nothing.
    scene.land(_photo_record(scene, broken, medium_number=1))
    record = _photo_record(scene, given, medium_number=2)
    scene.land(record)

    assert laptop.keep_brought_photos() == 1

    assert scene.world.ports.store.holds(MediaId(uuid.UUID(str(record.body["medium"]))))


def test_the_store_finds_a_card_file_at_its_path_and_a_brought_photo_under_brought(
    scene: Scene, tmp_path: Path
) -> None:
    card_medium = scene.world.card_media()[0]
    record = _photo_record(scene, tmp_path / "bear_left.jpg")
    scene.land(record)
    brought = MediaId(uuid.UUID(str(record.body["medium"])))

    paths = stored_paths(scene.world.own)([scene.medium(), brought, MediaId(uuid.uuid4())])

    assert paths == {
        scene.medium(): PurePosixPath(card_medium.store_path),
        brought: brought_photo_path(brought),
    }


def test_the_store_finds_every_photo_past_the_500_that_one_statement_takes(scene: Scene) -> None:
    # A lookup that gave the first part alone would leave the later photos on the disk of a
    # person who lost her access (D-769).
    brought = [MediaId(uuid.UUID(int=number)) for number in range(1, 1_002)]
    with scene.world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        BroughtPhotoRow.insert_many([{"id": str(medium)} for medium in brought]).execute()

    paths = stored_paths(scene.world.own)(brought)

    assert paths == {medium: brought_photo_path(medium) for medium in brought}


def test_a_photo_signed_on_another_computer_is_not_kept_here(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    given = tmp_path / "bear_right.jpg"
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 6)))
    scene.land(_photo_record(scene, given, key=HER_COMPUTER))

    assert laptop.keep_brought_photos() == 0


def test_a_photo_whose_file_has_gone_waits_for_a_later_run(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    given = tmp_path / "bear_left.jpg"
    scene.land(_photo_record(scene, given))

    assert laptop.keep_brought_photos() == 0

    given.write_bytes(jpeg(local(2024, 3, 9, 17, 7)))
    assert laptop.keep_brought_photos() == 1


def test_a_photo_whose_file_has_gone_stops_no_other_photo(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    gone, given = tmp_path / "bear_moved.jpg", tmp_path / "bear_left.jpg"
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 10)))
    # The missing photo sorts first, so a run that stopped at it would keep nothing.
    scene.land(_photo_record(scene, gone, medium_number=1))
    record = _photo_record(scene, given, medium_number=2)
    scene.land(record)

    assert laptop.keep_brought_photos() == 1

    assert scene.world.ports.store.holds(MediaId(uuid.UUID(str(record.body["medium"]))))
    assert not scene.world.ports.store.holds(MediaId(uuid.UUID(int=1)))


def test_a_photo_that_would_leave_less_than_2_gb_free_waits(
    scene: Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = tmp_path / "bear_left.jpg"
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 9)))
    scene.land(_photo_record(scene, given))
    store = LocalMediaStore(tmp_path / "laptop", stored_paths(scene.world.own))
    # One byte above the 2 GB floor leaves no room for a photo of several hundred bytes (D-593).
    monkeypatch.setattr(store, "free_space", lambda: MINIMUM_FREE_BYTES + 1)
    copy = LocalCopy(scene.world.own, dataclasses.replace(scene.world.ports, store=store))

    assert copy.keep_brought_photos() == 0

    monkeypatch.setattr(store, "free_space", lambda: MINIMUM_FREE_BYTES + 10_000_000)
    assert copy.keep_brought_photos() == 1


@pytest.fixture(params=["deleted", "set-inactive", "refused"])
def gone(request: pytest.FixtureRequest) -> FakeComputers:
    """Give this computer as each of the three facts of lost access leaves Synchronisation."""
    if request.param == "deleted":
        return FakeComputers(people={KEY: EXPERT}, removed={EXPERT})
    if request.param == "refused":
        # The storage withdrew the shared folder before any record of the act arrived (D-769).
        return FakeComputers(people={KEY: EXPERT}, folder_refused=True)
    return FakeComputers(people={KEY: EXPERT}, statuses={EXPERT: PersonStatus.INACTIVE})


def _without_access(scene: Scene, computers: FakeComputers) -> LocalCopy:
    """Run this computer's copy once its person has lost her access."""
    scene.world.ports = dataclasses.replace(scene.world.ports, computers=computers)
    return LocalCopy(scene.world.own, scene.world.ports)


def _kept_photo(scene: Scene, laptop: LocalCopy, given: Path) -> MediaId:
    """Keep an expert's photo on this computer, as a run before she lost her access did."""
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 8)))
    record = _photo_record(scene, given)
    scene.land(record)
    assert laptop.keep_brought_photos() == 1
    return MediaId(uuid.UUID(str(record.body["medium"])))


def test_a_computer_whose_person_lost_access_erases_its_copy_while_the_cloud_store_refuses_it(
    scene: Scene, laptop: LocalCopy, tmp_path: Path, gone: FakeComputers
) -> None:
    medium = _kept_photo(scene, laptop, tmp_path / "bear_left.jpg")
    # The delete or the inactive status withdraws the shared folder from her storage account.
    scene.world.cloud.answers = False

    assert _without_access(scene, gone).erase_if_access_lost() == 1

    assert not scene.world.ports.store.holds(medium)


def test_a_computer_whose_person_lost_access_keeps_no_brought_photo_again_after_the_erasure(
    scene: Scene, laptop: LocalCopy, tmp_path: Path, gone: FakeComputers
) -> None:
    given = tmp_path / "bear_left.jpg"
    medium = _kept_photo(scene, laptop, given)
    erased = _without_access(scene, gone)
    erased.erase_if_access_lost()

    assert erased.keep_brought_photos() == 0

    assert not scene.world.ports.store.holds(medium)
    assert given.is_file()


def test_a_computer_whose_person_lost_access_erases_the_cards_it_imported_too(
    scene: Scene, gone: FakeComputers
) -> None:
    held = [MediaId(uuid.UUID(r.id)) for r in scene.world.card_media()]
    assert all(scene.world.ports.store.holds(medium) for medium in held)

    assert _without_access(scene, gone).erase_if_access_lost() == len(held)

    assert not any(scene.world.ports.store.holds(medium) for medium in held)


def test_an_erasure_leaves_a_file_that_another_program_holds_open_to_the_next_start(
    scene: Scene, gone: FakeComputers, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows refuses to remove an open file; the other files leave all the same (D-769).
    held = sorted((MediaId(uuid.UUID(r.id)) for r in scene.world.card_media()), key=str)
    store = scene.world.ports.store
    remove = store.remove_file

    def refuse_the_first(medium: MediaId) -> None:
        if medium == held[0]:
            raise PermissionError(errno.EACCES, "another program holds the file open")
        remove(medium)

    her_copy = _without_access(scene, gone)
    with monkeypatch.context() as patched:
        patched.setattr(store, "remove_file", refuse_the_first)
        erased = her_copy.erase_if_access_lost()
    left = store.held_among(held)

    assert (erased, left) == (len(held) - 1, frozenset(held[:1]))
    assert her_copy.erase_if_access_lost() == 1


def test_a_computer_whose_key_has_no_registration_yet_keeps_its_copy(scene: Scene) -> None:
    held = [MediaId(uuid.UUID(r.id)) for r in scene.world.card_media()]
    computers = FakeComputers(
        people={HER_COMPUTER: EXPERT},
        removed={EXPERT},
        statuses={EXPERT: PersonStatus.INACTIVE},
    )
    ports = dataclasses.replace(scene.world.ports, computers=computers)

    assert LocalCopy(scene.world.own, ports).erase_if_access_lost() == 0

    assert all(ports.store.holds(medium) for medium in held)


def test_an_active_person_who_is_not_deleted_keeps_her_copy(
    scene: Scene, laptop: LocalCopy, tmp_path: Path
) -> None:
    given = tmp_path / "bear_left.jpg"
    given.write_bytes(jpeg(local(2024, 3, 9, 17, 10)))
    record = _photo_record(scene, given)
    scene.land(record)
    laptop.keep_brought_photos()
    computers = FakeComputers(people={KEY: EXPERT}, statuses={EXPERT: PersonStatus.ACTIVE})
    ports = dataclasses.replace(scene.world.ports, computers=computers)

    assert LocalCopy(scene.world.own, ports).erase_if_access_lost() == 0

    assert ports.store.holds(MediaId(uuid.UUID(str(record.body["medium"]))))
