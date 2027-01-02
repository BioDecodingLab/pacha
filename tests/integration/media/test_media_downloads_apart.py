"""The downloads that the running core starts go on under one task each until their photos are here.

The core starts the preparation of a take's media after every exchange, about every five minutes,
so a start must read what the earlier ones left in the list of background work (UC-50 V3; D-572).
The threads themselves are tested with the composed core
(tests/integration/local_api/test_core_assignment_media.py), and the downloads that she starts
again in test_media_download_restarts.py.
"""

import dataclasses
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media.adapters import LocalMediaStore
from pacha.media.assignment_media import DOWNLOAD_WORK
from pacha.media.local_copy import LocalCopy, stored_paths
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.enumerations import PersonStatus, TaskState
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from tests.support.media_downloads import (
    ANNOTATOR,
    BATCH,
    COORDINATOR,
    HER_COMPUTER,
    OFFICE_COMPUTER,
    PHOTOS,
    SECOND_BATCH,
    THIRD_BATCH,
    HerLaptop,
    her_laptop,
)


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[HerLaptop]:
    with her_laptop(tmp_path / "pacha") as opened:
        yield opened


def test_a_download_that_lost_the_store_goes_on_under_its_own_task(
    laptop: HerLaptop,
) -> None:
    # The connection drops after the first photo and stays away for two exchanges. The list
    # shows one download through it all, which counts every photo once (UC-50 V3, D-572).
    laptop.take()

    laptop.cloud.meanwhile[1] = laptop.drop_the_store
    laptop.start()
    laptop.start()
    during = laptop.states()
    laptop.cloud.answers = True

    laptop.start()

    assert during == [TaskState.FAILED]
    assert laptop.progress() == (TaskState.FINISHED, PHOTOS, PHOTOS)
    assert laptop.held() == PHOTOS
    assert len(laptop.cloud.fetched) == PHOTOS


def test_a_download_that_found_the_disk_full_goes_on_once_there_is_room(
    laptop: HerLaptop,
) -> None:
    laptop.take()
    room = laptop.store.free_bytes

    def fill() -> None:
        laptop.store.free_bytes = MINIMUM_FREE_BYTES

    laptop.cloud.meanwhile[0] = fill
    laptop.start()
    (full,) = laptop.tasks()
    failure = laptop.world.failure_of(full)
    held = laptop.held()
    laptop.store.free_bytes = room

    laptop.start()

    assert (full.state, held) == (TaskState.FAILED, 1)
    assert failure == "2 files did not arrive, because the computer keeps 2 GB free"
    assert (laptop.states(), laptop.held()) == ([TaskState.FINISHED], PHOTOS)


def test_a_full_disk_leaves_the_next_batch_unlisted_until_there_is_room(
    laptop: HerLaptop,
) -> None:
    # Her second batch would meet the same full disk, so the list shows one failure, not two.
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    laptop.store.free_bytes = MINIMUM_FREE_BYTES

    laptop.start()

    assert laptop.states() == [TaskState.FAILED]


def test_a_download_that_lacks_a_photo_counts_the_photos_kept_and_goes_on_with_that_one(
    laptop: HerLaptop,
) -> None:
    # The list says what a failed download kept, so a photo that the store lacks counts only
    # once it arrived (UC-50 E1.1).
    laptop.take()
    absent = max(laptop.cloud.files, key=str)
    file = laptop.cloud.files.pop(absent)
    laptop.start()
    failed = laptop.progress()
    laptop.cloud.files[absent] = file

    laptop.start()

    assert failed == (TaskState.FAILED, 2, PHOTOS)
    assert laptop.progress() == (TaskState.FINISHED, PHOTOS, PHOTOS)


def test_a_photo_that_the_disk_refuses_fails_its_download_and_stops_no_other_photo(
    laptop: HerLaptop, caplog: pytest.LogCaptureFixture
) -> None:
    # The refused photo comes first, so a run that stopped at it would bring nothing (UC-50 E1).
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    laptop.store.refused = frozenset({min(laptop.photos_of(BATCH), key=str)})
    laptop.start()
    refused, states = laptop.failed(), laptop.states()
    failure = laptop.world.failure_of(refused)
    laptop.store.refused = frozenset()

    laptop.start()

    assert failure == "1 file could not be written on this computer"
    assert caplog.messages == ["the local store kept no file: PermissionError"]
    assert (sorted(states), refused.progress.units_done) == (
        [TaskState.FAILED, TaskState.FINISHED],
        2,
    )
    assert laptop.states() == [TaskState.FINISHED, TaskState.FINISHED]
    assert laptop.held() == PHOTOS + 2


def test_a_download_that_lacks_photos_for_two_reasons_names_both(laptop: HerLaptop) -> None:
    laptop.take()
    unwritten, altered, _ = sorted(laptop.cloud.files, key=str)
    laptop.store.refused = frozenset({unwritten})
    laptop.cloud.files[altered] = b"another photo"

    laptop.start()

    assert laptop.world.failure_of(laptop.tasks()[0]) == (
        "1 file did not arrive whole from the cloud store; "
        "1 file could not be written on this computer"
    )


def test_a_fault_that_no_rule_names_fails_one_download_and_the_next_batch_still_arrives(
    laptop: HerLaptop, caplog: pytest.LogCaptureFixture
) -> None:
    # The disk fails once, at the first batch. A download that nobody ended would show Running
    # for good, so the list says why the download stopped and the log keeps the fault (QA-9).
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    # The report on media that do not fit asks the disk first, and the download after it.
    laptop.store.faults = 2
    laptop.start()
    states = laptop.states()
    failure = laptop.world.failure_of(laptop.failed())

    laptop.start()

    assert sorted(states) == [TaskState.FAILED, TaskState.FINISHED]
    assert failure == "a fault on this computer stopped the download, which goes on later"
    assert caplog.messages == ["a download of media stopped: OSError"]
    assert laptop.states() == [TaskState.FINISHED, TaskState.FINISHED]


def test_a_download_cancelled_as_the_store_falls_silent_ends_cancelled(
    laptop: HerLaptop,
) -> None:
    laptop.take()

    def cancel_and_drop() -> None:
        laptop.cancel()
        laptop.drop_the_store()

    laptop.cloud.meanwhile[1] = cancel_and_drop

    laptop.start()

    assert laptop.states() == [TaskState.CANCELLED]


@pytest.mark.parametrize(
    "first",
    [(ANNOTATOR, HER_COMPUTER), (COORDINATOR, OFFICE_COMPUTER)],
    ids=["taken-before", "assigned-before"],
)
def test_a_new_take_of_the_same_batch_downloads_whatever_she_cancelled_before(
    laptop: HerLaptop, first: tuple[PersonId, ComputerKeyId]
) -> None:
    laptop.take(signed_by=first)
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()
    laptop.assignments.open.clear()
    laptop.start()
    after_the_end = laptop.held()

    laptop.take()
    laptop.start()

    assert after_the_end == 0
    assert laptop.states() == [TaskState.CANCELLED, TaskState.FINISHED]
    assert laptop.held() == PHOTOS


def test_a_cancelled_take_leaves_a_shared_photo_to_the_other_take_that_needs_it(
    laptop: HerLaptop,
) -> None:
    # Two of her batches hold the same sequence, and she cancels the first batch's download.
    laptop.take()
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()
    laptop.assignments.batches[SECOND_BATCH] = laptop.assignments.batches[BATCH]
    laptop.take(SECOND_BATCH)

    laptop.start()

    assert laptop.states() == [TaskState.CANCELLED, TaskState.FINISHED]
    assert laptop.held() == PHOTOS


def test_a_batch_that_gained_a_sequence_counts_its_photos_in_the_same_download(
    laptop: HerLaptop,
) -> None:
    laptop.add_batch()
    laptop.take()
    laptop.cloud.meanwhile[1] = laptop.drop_the_store
    laptop.start()
    laptop.cloud.answers = True
    laptop.assignments.batches[BATCH] |= laptop.assignments.batches[SECOND_BATCH]

    laptop.start()

    (task,) = laptop.tasks()
    assert (task.progress.units_done, task.progress.units_total) == (5, 5)
    assert (task.state, laptop.held()) == (TaskState.FINISHED, 5)


def test_a_cancel_stops_one_batch_and_the_next_batch_still_arrives(
    laptop: HerLaptop,
) -> None:
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    laptop.cloud.meanwhile[0] = laptop.cancel

    laptop.start()

    assert sorted(laptop.states()) == [TaskState.CANCELLED, TaskState.FINISHED]


def test_a_failed_download_ends_once_its_assignment_ended(laptop: HerLaptop) -> None:
    # Nothing is left to bring, so the list does not keep a failure that no run can mend.
    laptop.take()
    laptop.cloud.meanwhile[1] = laptop.drop_the_store
    laptop.start()
    failed = laptop.states()
    laptop.assignments.open.clear()

    started = laptop.start()

    assert failed == [TaskState.FAILED]
    assert (started, laptop.states(), laptop.held()) == (False, [TaskState.FINISHED], 0)


def test_a_photo_that_travels_while_its_assignment_ends_is_not_kept(
    laptop: HerLaptop,
) -> None:
    # The exchange of the same minute hands her batch back and removes its files, so the photo
    # that arrives after it would stay on her computer for nobody (UC-01 main.4).
    laptop.take()

    during: list[TaskState] = []

    def end() -> None:
        laptop.assignments.open.clear()
        laptop.apart.busy.add(DOWNLOAD_WORK)
        laptop.start()
        during.extend(laptop.states())

    laptop.cloud.meanwhile[1] = end

    laptop.start()

    # The running download ends its own task, once its photo arrived.
    assert during == [TaskState.RUNNING]
    assert (laptop.states(), laptop.held()) == ([TaskState.FINISHED], 0)
    assert len(laptop.cloud.fetched) == 2


def test_a_photo_that_travels_while_pacha_closes_arrives_at_the_next_start(
    laptop: HerLaptop, caplog: pytest.LogCaptureFixture
) -> None:
    # Closing PACHA is no fault, so the log names none.
    laptop.take()
    laptop.cloud.meanwhile[1] = lambda: setattr(laptop.apart, "closing", True)
    laptop.start()
    cut = (laptop.states(), laptop.held())
    laptop.apart.closing = False

    laptop.start()

    assert (cut, caplog.messages) == (([TaskState.RUNNING], 1), [])
    assert (laptop.states(), laptop.held()) == ([TaskState.FINISHED], PHOTOS)


@pytest.mark.parametrize("loses_access", [True, False], ids=["access-lost", "assignment-ended"])
def test_a_batch_that_waited_its_turn_lists_no_download_once_it_is_no_longer_hers(
    laptop: HerLaptop, *, loses_access: bool
) -> None:
    # Her two batches download one after the other, and the second one goes while the first
    # one's photos travel.
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)

    def lose() -> None:
        if loses_access:
            laptop.computers.removed.add(ANNOTATOR)
        else:
            laptop.assignments.open.discard((ANNOTATOR, SECOND_BATCH))

    laptop.cloud.meanwhile[0] = lose

    laptop.start()

    assert len(laptop.tasks()) == 1


def test_a_batch_that_ended_before_its_turn_does_not_hold_the_batch_behind_it(
    laptop: HerLaptop,
) -> None:
    # The second of three batches ends while the first one's photos travel.
    laptop.add_batch()
    laptop.add_batch(THIRD_BATCH)
    for batch in (BATCH, SECOND_BATCH, THIRD_BATCH):
        laptop.take(batch)
    laptop.cloud.meanwhile[0] = lambda: laptop.assignments.open.discard((ANNOTATOR, SECOND_BATCH))

    laptop.start()

    assert laptop.states() == [TaskState.FINISHED, TaskState.FINISHED]
    assert set(laptop.cloud.fetched) == laptop.photos_of(BATCH) | laptop.photos_of(THIRD_BATCH)


def test_a_file_that_the_disk_refuses_to_remove_leaves_at_a_later_start(
    laptop: HerLaptop, caplog: pytest.LogCaptureFixture
) -> None:
    # Her batch ended, and another program still shows its first photo.
    laptop.take()
    laptop.start()
    laptop.assignments.open.clear()
    laptop.store.refused = frozenset({min(laptop.cloud.files, key=str)})
    laptop.start()
    held = laptop.held()
    laptop.store.refused = frozenset()

    laptop.start()

    assert (held, laptop.held()) == (1, 0)
    assert caplog.messages == ["a file of the local store stays: PermissionError"]


def test_a_photo_whose_path_leaves_the_store_holds_back_no_other_photo(
    laptop: HerLaptop, tmp_path: Path
) -> None:
    # The folder of a Mac's card may name another drive on Windows. That photo comes first, so
    # a run that stopped at it would bring nothing, and an erasure would leave the others.
    world = laptop.world
    first = min(laptop.cloud.files, key=str)
    with world.own.transaction():
        moved = CardMediumRow.update(store_path="../outside.jpg")
        moved.where(CardMediumRow.id == str(first)).execute()
    hers = LocalMediaStore(tmp_path / "hers", stored_paths(world.own))
    world.ports = dataclasses.replace(world.ports, store=hers)
    laptop.take()

    laptop.start()
    held = hers.held_among(laptop.cloud.files)
    failure = world.failure_of(laptop.failed())
    laptop.lose_access()
    erased = LocalCopy(world.own, world.ports).erase_if_access_lost()

    assert held == set(laptop.cloud.files) - {first}
    assert failure == "1 file could not be written on this computer"
    assert (erased, hers.held_among(laptop.cloud.files)) == (PHOTOS - 1, frozenset())
    assert not (tmp_path / "outside.jpg").exists()


def test_a_start_puts_no_more_questions_to_medias_file_for_many_photos_than_for_few(
    laptop: HerLaptop, tmp_path: Path
) -> None:
    # Each start reads every photo that she ever took, on the core's thread, so a question for
    # each photo would hold the window back a little longer after every batch (QA-6).
    world = laptop.world
    laptop.add_batch(photos=40)
    hers = LocalMediaStore(tmp_path / "hers", stored_paths(world.own))
    world.ports = dataclasses.replace(world.ports, store=hers)
    laptop.take()
    laptop.start()
    for_few = laptop.questions_of_a_start()
    laptop.assignments.batches[BATCH] |= laptop.assignments.batches[SECOND_BATCH]
    laptop.start()

    for_many = laptop.questions_of_a_start()

    assert len(hers.held_among(laptop.cloud.files)) == PHOTOS + 40
    assert for_many == for_few


@pytest.mark.parametrize("removed", [True, False], ids=["removed", "set-inactive"])
def test_a_photo_that_travels_while_she_loses_her_access_is_not_kept(
    laptop: HerLaptop, *, removed: bool
) -> None:
    laptop.take()

    def lose() -> None:
        if removed:
            laptop.computers.removed.add(ANNOTATOR)
        else:
            laptop.lose_access()

    laptop.cloud.meanwhile[1] = lose

    laptop.start()
    held = laptop.held()

    assert held == 1
    assert laptop.start() is False
    assert laptop.states() == [TaskState.FAILED]


def test_the_download_goes_on_once_a_role_granted_again_gives_her_access_back(
    laptop: HerLaptop,
) -> None:
    laptop.take()
    laptop.cloud.meanwhile[1] = laptop.lose_access
    laptop.start()
    laptop.computers.statuses[ANNOTATOR] = PersonStatus.ACTIVE

    laptop.start()

    assert (laptop.states(), laptop.held()) == ([TaskState.FINISHED], PHOTOS)


def test_a_download_after_an_erasure_counts_each_photo_of_its_batch_once(
    laptop: HerLaptop,
) -> None:
    # The erasure takes the photo that arrived before she lost her access, so that photo
    # arrives a second time (UC-36 V3, D-769).
    laptop.take()
    laptop.cloud.meanwhile[1] = laptop.lose_access
    laptop.start()
    erased = LocalCopy(laptop.world.own, laptop.world.ports).erase_if_access_lost()
    laptop.computers.statuses[ANNOTATOR] = PersonStatus.ACTIVE

    laptop.start()

    assert erased == 1
    assert (laptop.progress(), laptop.held()) == ((TaskState.FINISHED, PHOTOS, PHOTOS), PHOTOS)


def test_a_batch_that_lost_the_photos_of_a_failed_download_still_finishes_it(
    laptop: HerLaptop,
) -> None:
    # Two photos of three arrived. Their sequence then left the batch, which now holds another
    # sequence of one photo. The list refuses a count that falls, so it keeps showing 2.
    laptop.add_batch(photos=1)
    laptop.take()
    laptop.cloud.meanwhile[2] = laptop.drop_the_store
    laptop.start()
    failed = laptop.progress()
    laptop.cloud.answers = True
    laptop.assignments.batches[BATCH] = laptop.assignments.batches[SECOND_BATCH]

    laptop.start()

    assert failed == (TaskState.FAILED, 2, PHOTOS)
    assert laptop.progress() == (TaskState.FINISHED, 2, 2)


def test_a_download_leaves_the_photos_that_another_batch_brought_out_of_its_count(
    laptop: HerLaptop,
) -> None:
    # Her second batch brought two photos that her first batch needs too.
    laptop.add_batch()
    laptop.take(SECOND_BATCH)
    laptop.start()
    laptop.assignments.batches[BATCH] |= laptop.assignments.batches[SECOND_BATCH]
    laptop.take()
    laptop.cloud.meanwhile[3] = laptop.drop_the_store
    laptop.start()
    laptop.cloud.answers = True

    laptop.start()

    counts = [(task.progress.units_done, task.progress.units_total) for task in laptop.tasks()]
    assert (counts, laptop.held()) == ([(2, 2), (PHOTOS, PHOTOS)], PHOTOS + 2)


def test_a_start_while_a_download_runs_removes_files_and_begins_no_second_one(
    laptop: HerLaptop,
) -> None:
    # Her first batch ended, so its three photos leave at once. Her second batch lacks its
    # photos, and the first start after the running download brings them.
    laptop.add_batch()
    laptop.take()
    laptop.start()
    laptop.assignments.open.clear()
    laptop.take(SECOND_BATCH)
    laptop.apart.busy.add(DOWNLOAD_WORK)

    started = laptop.start()
    held = laptop.held()
    laptop.apart.busy.clear()
    laptop.start()

    assert (started, held) == (False, 0)
    assert laptop.states() == [TaskState.FINISHED, TaskState.FINISHED]
    assert laptop.held() == 2


def test_before_a_sign_in_a_start_lists_nothing_and_the_next_one_downloads(
    laptop: HerLaptop,
) -> None:
    laptop.take()
    laptop.reach.signed_in = False
    before = (laptop.start(), laptop.states())
    laptop.reach.signed_in = True

    started = laptop.start()

    assert before == (False, [])
    assert started
    assert laptop.held() == PHOTOS
    # The store learns the path of these media alone, which only the core's thread may read.
    assert laptop.reach.asked == [set(laptop.cloud.files)]


def test_a_failed_download_still_shows_its_failure_while_no_store_is_signed_in(
    laptop: HerLaptop,
) -> None:
    laptop.take()
    laptop.drop_the_store()
    laptop.start()
    laptop.reach.signed_in = False

    started = laptop.start()

    assert (started, laptop.states()) == (False, [TaskState.FAILED])
