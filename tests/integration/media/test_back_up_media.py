"""back_up_media and its sibling commands over the real SQLite file, with fake places (UC-15).

Each test imports one invented card of three photos, the last with GPS, records a disk and
gives the coordinators' password, as tests/contract_bindings/media/backups.py arranges.
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.local_api.core import folder_rule_of
from pacha.media.domain import ProtectedPassword
from pacha.media.errors import BackupPlaceNameTaken, NoRoomOnDestination
from pacha.media.records import RowHandler
from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import (
    BackupPasswordRow,
    BackupPlaceRow,
    BackupRunRow,
    CardMediumRow,
    MediaRow,
)
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FileState, FolderKind, TaskKind, TaskState
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, MediaId
from pacha.shared_kernel.services import OUTBOX_FILE, RecordOutbox
from tests.contract_bindings.media.backups import CARD, PASSWORD, BackupScene, scene_in
from tests.support.media_world import MediaWorld, burst, jpeg, local

SECOND_CARD = "/cards/CAM03_R5"
SHARED = SharedFolder(folder="shared", shared_by="the organisation")
COORDINATORS = SharedFolder(folder="coordinators", shared_by="the organisation")


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[BackupScene]:
    with scene_in(tmp_path) as made:
        made.import_card()
        made.password()
        yield made


def _medium(scene: BackupScene, name: str) -> MediaId:
    return MediaId(uuid.UUID(scene.world.media_by_name()[name].id))


def _sizes(scene: BackupScene) -> int:
    """Give the bytes of the card's three invented photos, as the import recorded them."""
    return sum(int(row.size_bytes) for row in scene.world.media())


def _backed_up(scene: BackupScene) -> bool:
    return bool(scene.world.cards()[0].backed_up)


def _run(scene: BackupScene, place: BackupPlaceId, **changes: object) -> None:
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place, **changes))


def _backup_task(scene: BackupScene) -> BackgroundTask:
    """Give the one backup task of the list, in a test that runs one backup."""
    (task,) = [task for task in scene.world.tasks() if task.kind is TaskKind.BACKUP]
    return task


def _backup_states(scene: BackupScene) -> list[TaskState]:
    """Give the state of each backup task, sorted, since the list keeps no order of runs."""
    tasks = [task for task in scene.world.tasks() if task.kind is TaskKind.BACKUP]
    return sorted((task.state for task in tasks), key=lambda state: state.value)


def _failed_backup(scene: BackupScene) -> BackgroundTask:
    """Give the one failed backup task, in a test whose other runs finished."""
    (task,) = [
        task
        for task in scene.world.tasks()
        if task.kind is TaskKind.BACKUP and task.state is TaskState.FAILED
    ]
    return task


def _new_password(scene: BackupScene) -> None:
    """Give a new coordinators' password three days later, as after a role removed (UC-15 V8.1)."""
    scene.world.shell.clock.advance(dt.timedelta(days=3))
    newer = "another invented phrase"
    scene.world.service.set_backup_password(scene.world.coordinator, newer, newer)
    scene.world.shell.clock.advance(dt.timedelta(days=1))


def _second_card(scene: BackupScene) -> None:
    """Import a second card of three photos without GPS, which sorts after the first."""
    scene.world.source.add_card(SECOND_CARD, burst(local(2025, 10, 9, 8, 0), [2, 2]))
    scene.world.import_card(SECOND_CARD)


def _erase(scene: BackupScene, name: str) -> None:
    """Mark a file erased, as «Borrar el archivo», another task's command, would."""
    with scene.world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(file_state=FileState.ERASED.value).where(
            MediaRow.id == str(_medium(scene, name))
        ).execute()


def _copy_records(scene: BackupScene) -> int:
    return sum(record.type == "VerifiedCopy" for record in scene.world.outbox.waiting.made)


def _local_file(scene: BackupScene, name: str) -> PurePosixPath:
    row = next(r for r in scene.world.card_media() if r.file_name == name)
    return PurePosixPath(row.store_path)


def test_a_place_with_exactly_the_room_needed_takes_the_backup(scene: BackupScene) -> None:
    place = scene.place()
    # The photo with GPS leaves its original and its members' copy, bounded by twice its size.
    gps = int(scene.world.media_by_name()["IMG_0003.JPG"].size_bytes)
    scene.world.destination.free[place] = _sizes(scene) + gps

    _run(scene, place)

    assert _backed_up(scene)


def test_a_place_one_byte_short_refuses_the_backup_and_nothing_changes(
    scene: BackupScene,
) -> None:
    place = scene.place()
    gps = int(scene.world.media_by_name()["IMG_0003.JPG"].size_bytes)
    scene.world.destination.free[place] = _sizes(scene) + gps - 1
    before = scene.snapshot()

    with pytest.raises(NoRoomOnDestination):
        _run(scene, place)

    assert scene.snapshot() == before


def test_a_second_place_with_the_same_name_is_refused(scene: BackupScene) -> None:
    scene.place()

    with pytest.raises(BackupPlaceNameTaken):
        scene.place()


def test_a_photo_with_gps_fails_its_check_again_when_its_members_copy_was_altered(
    scene: BackupScene,
) -> None:
    place = scene.place()
    _run(scene, place)
    gps = _medium(scene, "IMG_0003.JPG")
    scene.world.destination.copies[place][gps] = b"altered on the place"

    _run(scene, place, verify_again=True)

    # The locked original still passes, and the copy counts only when both files pass (D-881).
    counting = {copy.media for copy in scene.copies() if copy.counts_as_verified}
    assert str(gps) not in counting
    assert len(counting) == 2
    assert "IMG_0003.JPG" in scene.world.failure_of(_failed_backup(scene))


def test_a_card_with_a_failed_file_counts_as_backed_up_only_after_a_retry(
    scene: BackupScene,
) -> None:
    place = scene.place()
    scene.world.destination.failing.add(_medium(scene, "IMG_0001.JPG"))

    _run(scene, place)
    first = _backed_up(scene)
    failed = _backup_task(scene)
    scene.world.destination.failing.clear()
    _run(scene, place)

    assert not first
    assert failed.state is TaskState.FAILED
    assert "IMG_0001.JPG" in scene.world.failure_of(failed)
    assert "IMG_0002.JPG" not in scene.world.failure_of(failed)
    states = {task.state for task in scene.world.tasks() if task.kind is TaskKind.BACKUP}
    assert states == {TaskState.FAILED, TaskState.FINISHED}
    assert _backed_up(scene)
    assert len(scene.copies()) == 3


def test_a_copy_that_fails_its_check_leaves_the_place_at_once(scene: BackupScene) -> None:
    place = scene.place()
    failing = _medium(scene, "IMG_0002.JPG")
    scene.world.destination.failing.add(failing)

    _run(scene, place)
    after_failure = set(scene.world.destination.copies[place])
    _erase(scene, "IMG_0002.JPG")
    _run(scene, place)

    assert failing not in after_failure
    assert failing not in scene.world.destination.copies[place]
    assert str(failing) not in {copy.media for copy in scene.copies()}


def test_an_erased_file_whose_check_again_failed_leaves_the_place(scene: BackupScene) -> None:
    place = scene.place()
    spoiled = _medium(scene, "IMG_0001.JPG")
    _run(scene, place)
    scene.world.destination.failing.add(spoiled)
    _run(scene, place, verify_again=True)
    scene.world.destination.failing.clear()
    _erase(scene, "IMG_0001.JPG")
    copies_before = _copy_records(scene)

    _run(scene, place, only_what_the_place_lacks=True)

    assert spoiled not in scene.world.destination.copies[place]
    assert spoiled in scene.world.destination.removed
    # The copy already stopped counting, so its earlier record says the same and none is added.
    assert _copy_records(scene) == copies_before


def test_an_erased_file_leaves_the_place_when_the_request_does_not_name_its_card(
    scene: BackupScene,
) -> None:
    place = scene.place()
    _run(scene, place)
    erased = _medium(scene, "IMG_0002.JPG")
    _erase(scene, "IMG_0002.JPG")

    # The card stays backed up, so a request for every card not backed up names none.
    _run(scene, place, cards=frozenset(), every_card_not_backed_up=True)

    assert erased not in scene.world.destination.copies[place]
    assert erased in scene.world.destination.removed


def test_a_request_for_every_card_not_backed_up_leaves_a_backed_up_card_alone(
    scene: BackupScene,
) -> None:
    place = scene.place()
    every = {"cards": frozenset(), "every_card_not_backed_up": True}

    _run(scene, place, **every)
    copied = _backed_up(scene)
    first = {copy.media: copy.verified_at for copy in scene.copies()}
    scene.world.shell.clock.advance(dt.timedelta(days=1))
    _run(scene, place, verify_again=True, **every)

    assert copied
    assert len(first) == 3
    assert {copy.media: copy.verified_at for copy in scene.copies()} == first


def test_a_medium_this_computer_lacks_comes_from_the_cloud_store(scene: BackupScene) -> None:
    place = scene.place()
    medium = _medium(scene, "IMG_0002.JPG")
    path = _local_file(scene, "IMG_0002.JPG")
    scene.world.cloud.files[medium] = scene.world.store.copies.pop(path)

    _run(scene, place)

    assert scene.world.cloud.fetched == [medium]
    assert scene.world.destination.copies[place][medium] == scene.world.cloud.files[medium]
    assert _backed_up(scene)
    assert _backup_task(scene).state is TaskState.FINISHED


def test_without_the_cloud_store_a_run_that_needs_it_copies_nothing(scene: BackupScene) -> None:
    place = scene.place()
    needed = _medium(scene, "IMG_0002.JPG")
    erased = _medium(scene, "IMG_0001.JPG")
    # The first run leaves IMG_0002 without a copy, so the second must copy it from the cloud.
    scene.world.destination.failing.add(needed)
    _run(scene, place)
    scene.world.destination.failing.clear()
    scene.world.cloud.files[needed] = scene.world.store.copies.pop(
        _local_file(scene, "IMG_0002.JPG")
    )
    scene.world.cloud.answers = False
    _erase(scene, "IMG_0001.JPG")
    held = dict(scene.world.destination.copies[place])
    copies_before = _copy_records(scene)

    with pytest.raises(ConnectionError):
        _run(scene, place)

    # The refused run drops nothing either, so the erased file's copy still lies on the place.
    assert erased in held
    assert scene.world.destination.copies[place] == held
    assert erased not in scene.world.destination.removed
    assert _copy_records(scene) == copies_before
    assert _backup_states(scene) == [TaskState.FAILED, TaskState.FAILED]


def test_a_check_again_reads_only_the_place(scene: BackupScene) -> None:
    place = scene.place()
    _run(scene, place)
    # This computer freed its local files («sin copia local», D-969) and is offline.
    scene.world.store.copies.clear()
    scene.world.cloud.answers = False

    _run(scene, place, verify_again=True)

    assert _backup_states(scene) == [TaskState.FINISHED, TaskState.FINISHED]
    assert scene.world.cloud.fetched == []
    assert _backed_up(scene)


def test_a_medium_that_no_store_holds_fails_the_run_and_names_the_file(
    scene: BackupScene,
) -> None:
    place = scene.place()
    del scene.world.store.copies[_local_file(scene, "IMG_0002.JPG")]

    _run(scene, place)

    task = _backup_task(scene)
    assert task.state is TaskState.FAILED
    assert "IMG_0002.JPG" in scene.world.failure_of(task)
    assert len(scene.copies()) == 2
    assert not _backed_up(scene)


def test_the_original_with_gps_lies_in_the_part_locked_with_the_password(
    scene: BackupScene,
) -> None:
    place = scene.place()

    _run(scene, place)

    gps = _medium(scene, "IMG_0003.JPG")
    original = scene.world.store.read(gps)
    members = scene.world.destination.copies[place][gps]
    row = next(r for r in scene.world.card_media() if r.id == str(gps))
    locked = scene.world.destination.locked_copies[place]
    assert locked[gps] == (original, scene.world.destination.locked[place][0])
    assert set(locked) == {gps}
    assert members == shared_copy_of(original)
    assert hashlib.sha256(members).hexdigest() == row.shared_copy_fingerprint
    assert members != original


def test_a_photo_with_gps_counts_only_when_its_members_copy_passes_too(
    scene: BackupScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    place = scene.place()
    gps = _medium(scene, "IMG_0003.JPG")
    plain = scene.world.destination.copy_and_check

    def spoil_members_copy(
        at: BackupPlaceId, medium: MediaId, content: bytes, locked: ProtectedPassword | None
    ) -> bool:
        return plain(at, medium, content, locked) and (medium != gps or locked is not None)

    with monkeypatch.context() as patch:
        patch.setattr(scene.world.destination, "copy_and_check", spoil_members_copy)
        _run(scene, place)

    assert str(gps) not in {copy.media for copy in scene.copies()}
    assert gps not in scene.world.destination.locked_copies[place]
    assert not _backed_up(scene)


def test_a_members_copy_unlike_the_one_written_at_import_fails_its_photo(
    scene: BackupScene,
) -> None:
    place = scene.place()
    gps = _medium(scene, "IMG_0003.JPG")
    with scene.world.own.transaction():
        # An import by another version could have written other bytes for the members' copy.
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        CardMediumRow.update(shared_copy_fingerprint="0" * 64).where(
            CardMediumRow.id == str(gps)
        ).execute()

    _run(scene, place)

    assert str(gps) not in {copy.media for copy in scene.copies()}
    assert "IMG_0003.JPG" in scene.world.failure_of(_backup_task(scene))


def test_a_run_locks_with_the_newest_password_and_records_its_day(scene: BackupScene) -> None:
    place = scene.place()
    scene.world.shell.clock.advance(dt.timedelta(days=3))
    newer = "another invented phrase"
    scene.world.service.set_backup_password(scene.world.coordinator, newer, newer)
    scene.world.shell.clock.advance(dt.timedelta(days=1))

    _run(scene, place)

    with scene.world.own.bound():
        given = sorted(row.given_on for row in BackupPasswordRow.select())
        runs = [row.given_on for row in BackupRunRow.select()]
    protected = scene.world.destination.keep_password(newer)
    gps = _medium(scene, "IMG_0003.JPG")
    assert runs == [given[-1]]
    assert given[0] != given[-1]
    assert scene.world.destination.locked[place] == [protected]
    assert scene.world.destination.locked_copies[place][gps][1] == protected


def test_a_card_whose_media_have_not_arrived_does_not_count_as_backed_up(
    scene: BackupScene, tmp_path: Path
) -> None:
    card = next(r for r in scene.world.outbox.waiting.made if r.type == "Card")

    with MediaWorld.open(tmp_path / "other") as other:
        with other.own.transaction():
            RowHandler(other.own).handle(card, None)
        backed_up = [row.backed_up for row in other.cards()]

    assert backed_up == [False]


def test_a_lost_place_stops_the_card_counting_until_another_place_holds_it(
    scene: BackupScene,
) -> None:
    first = scene.place("Disco A")
    _run(scene, first)
    scene.world.service.record_backup_place_lost(scene.world.coordinator, first)
    lost = _backed_up(scene)
    second = scene.place("Disco B")

    _run(scene, second)

    assert not lost
    assert _backed_up(scene)


def test_a_file_changed_in_the_local_store_is_not_copied(scene: BackupScene) -> None:
    place = scene.place()
    row = next(r for r in scene.world.card_media() if r.file_name == "IMG_0002.JPG")
    scene.world.store.copies[PurePosixPath(row.store_path)] = b"damaged"

    _run(scene, place)

    assert row.id not in {copy.media for copy in scene.copies()}
    assert not _backed_up(scene)


def test_a_copy_that_fails_its_check_again_stops_counting(scene: BackupScene) -> None:
    place = scene.place()
    _run(scene, place)
    scene.world.destination.failing.add(_medium(scene, "IMG_0001.JPG"))

    _run(scene, place, verify_again=True)

    counting = [row for row in scene.copies() if row.counts_as_verified]
    assert len(counting) == 2
    assert not _backed_up(scene)
    # A check again fails the run and names its files, as a failed copy does (UC-15 V1.3, E2).
    assert "IMG_0001.JPG" in scene.world.failure_of(_failed_backup(scene))
    assert "IMG_0002.JPG" not in scene.world.failure_of(_failed_backup(scene))
    assert _backup_states(scene) == [TaskState.FAILED, TaskState.FINISHED]


def test_a_cancelled_run_keeps_whole_cards_and_records_no_run(
    scene: BackupScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _second_card(scene)
    place = scene.place()
    world = scene.world
    first, second = [
        CardId(uuid.UUID(row.id)) for row in sorted(world.cards(), key=lambda row: str(row.label))
    ]
    first_media = {row.id for row in world.card_media() if row.card == str(first)}
    plain = world.destination.copy_and_check
    copied: list[MediaId] = []

    def cancel_at_the_first_cards_last_file(
        at: BackupPlaceId, medium: MediaId, content: bytes, locked: ProtectedPassword | None
    ) -> bool:
        checked = plain(at, medium, content, locked)
        # The third medium is the photo with GPS, which leaves two files; cancel at its first.
        if medium not in copied:
            copied.append(medium)
            if len(copied) == 3:
                running = next(t for t in world.tasks() if t.state is TaskState.RUNNING)
                world.shell.service.cancel_task(world.coordinator, running.task)
        return checked

    with monkeypatch.context() as patch:
        patch.setattr(world.destination, "copy_and_check", cancel_at_the_first_cards_last_file)
        _run(scene, place, cards=frozenset({first, second}))
    backed_up = {row.id: bool(row.backed_up) for row in world.cards()}
    held = {copy.media for copy in scene.copies()}
    with world.own.bound():
        runs = list(BackupRunRow.select())
        last_run_at = BackupPlaceRow.get_by_id(str(place)).last_run_at
    _run(scene, place, cards=frozenset({first, second}))

    # The run follows the cards' order, so the stop leaves the first card whole (UC-15 E3.2).
    assert backed_up == {str(first): True, str(second): False}
    assert held == first_media
    # A cancelled run records no run and leaves the place's last run unset (MB3).
    assert not runs
    assert last_run_at is None
    assert all(row.backed_up for row in world.cards())


def test_the_records_name_the_command_and_never_the_password(
    scene: BackupScene,
) -> None:
    place = scene.place()
    scene.world.service.record_backup_place_lost(scene.world.coordinator, place)

    made = scene.world.outbox.waiting.made
    places = [record.body for record in made if record.type == "BackupPlace"]
    passwords = [record for record in made if record.type == "BackupPassword"]

    assert [body["act"] for body in places] == ["create_backup_place", "record_backup_place_lost"]
    assert {body["backup_place"] for body in places} == {str(place)}
    assert len(passwords) == 1
    assert all(PASSWORD not in repr(record.body) for record in made)


def test_the_outbox_files_the_password_in_the_coordinators_folder_only(
    scene: BackupScene, tmp_path: Path
) -> None:
    scene.place()
    rule = folder_rule_of(
        {FolderKind.SHARED_FOLDER: SHARED, FolderKind.COORDINATORS_FOLDER: COORDINATORS}
    )
    filed = tmp_path / "filed"
    filed.mkdir()

    with RecordOutbox(filed / OUTBOX_FILE, rule) as outbox:
        outbox.append(*scene.world.outbox.waiting.made)
        coordinators = [record.type for record in outbox.records_for(COORDINATORS)]
        shared = {record.type for record in outbox.records_for(SHARED)}

    assert coordinators == ["BackupPassword"]
    assert "BackupPassword" not in shared
    assert {"Card", "CardMedium", "BackupPlace"} <= shared


def test_handing_every_record_again_leaves_the_same_rows(scene: BackupScene) -> None:
    place = scene.place()
    _run(scene, place)
    scene.world.service.record_backup_place_lost(scene.world.coordinator, place)
    before = scene.snapshot()
    handler = RowHandler(scene.world.own)

    with scene.world.own.transaction():
        for record in scene.world.outbox.waiting.made:
            handler.handle(record, None)

    assert scene.snapshot() == before


def test_a_new_medium_on_a_backed_up_card_stops_it_counting(scene: BackupScene) -> None:
    place = scene.place()
    _run(scene, place)
    backed_up = _backed_up(scene)
    # The card held a file that the first import missed; the import adds it (UC-14 V1).
    scene.world.source.change_file(
        CARD, "DCIM/100MEDIA/IMG_0004.JPG", jpeg(local(2025, 10, 5, 10, 5))
    )

    scene.world.import_card(CARD)

    assert backed_up
    assert len(scene.world.media()) == 4
    assert not _backed_up(scene)


def test_a_card_record_that_arrives_after_its_copies_keeps_the_card_backed_up(
    scene: BackupScene,
) -> None:
    place = scene.place()
    _run(scene, place)
    card = next(r for r in scene.world.outbox.waiting.made if r.type == "Card")

    with scene.world.own.transaction():
        RowHandler(scene.world.own).handle(card, None)

    # The import's Card record says not backed up; the card derives it again (MB5).
    assert not card.body["backed_up"]
    assert _backed_up(scene)


def test_a_place_record_without_its_act_keys_is_refused(scene: BackupScene) -> None:
    scene.place()
    record = next(r for r in scene.world.outbox.waiting.made if r.type == "BackupPlace")
    handler = RowHandler(scene.world.own)
    no_act = {**record.body, "act": 5}
    no_place = {key: value for key, value in record.body.items() if key != "backup_place"}

    with pytest.raises(ValueError, match="names no act"), scene.world.own.transaction():
        handler.handle(record.model_copy(update={"body": no_act}), None)
    with pytest.raises(ValueError, match="other keys"), scene.world.own.transaction():
        handler.handle(record.model_copy(update={"body": no_place}), None)
