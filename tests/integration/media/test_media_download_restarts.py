"""A download that she cancels waits until she starts it again, and no earlier restart undoes that.

The core starts the preparation of a take's media after every exchange, so each start must obey
the last act of the person, whatever the order in which the records of her restarts arrive (UC-50
V1, V4 and V5; D-575, D-936).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media.download_tasks import PHOTO_TRANSFER
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.records import Verdict, make_record
from tests.support.media_downloads import (
    ANNOTATOR,
    OFFICE_COMPUTER,
    PHOTOS,
    SECOND_BATCH,
    HerLaptop,
    her_laptop,
)


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[HerLaptop]:
    with her_laptop(tmp_path / "pacha") as opened:
        yield opened


def test_a_cancelled_download_waits_until_she_starts_it_again(laptop: HerLaptop) -> None:
    # She cancels while the second photo travels, so that photo is the last one kept. Two later
    # exchanges bring nothing, and her restart brings the third photo alone, under the same task
    # (UC-50 V1, V5.2).
    laptop.take()
    laptop.cloud.meanwhile[1] = laptop.cancel
    laptop.start()
    laptop.start()
    waiting = (laptop.start(), laptop.progress())

    laptop.start_again()
    laptop.start()

    assert waiting == (False, (TaskState.CANCELLED, 2, PHOTOS))
    assert laptop.progress() == (TaskState.FINISHED, PHOTOS, PHOTOS)
    assert (laptop.held(), len(laptop.cloud.fetched)) == (PHOTOS, PHOTOS)


def test_a_cancelled_download_leaves_the_list_seven_days_after_its_cancel(
    laptop: HerLaptop,
) -> None:
    # The list counts the seven days from the task's last change, so a run that ended the
    # cancelled task again would keep it listed for good (UC-50 V5).
    laptop.take()
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()
    listed_until = laptop.tasks()[0].listed_until()

    laptop.start()
    laptop.start()

    assert laptop.tasks()[0].listed_until() == listed_until


def test_one_restart_starts_a_download_once_so_a_second_cancel_holds_too(
    laptop: HerLaptop,
) -> None:
    # A replay hands her restart over again, and only a new restart ends the second cancel.
    laptop.take()
    laptop.cloud.meanwhile = {0: laptop.cancel, 1: laptop.cancel}
    laptop.start()
    laptop.start_again()
    laptop.start()

    started = laptop.start()
    laptop.replay()
    started_after_a_replay = laptop.start()
    stopped = laptop.progress()
    laptop.start_again()
    laptop.start()

    assert (started, started_after_a_replay) == (False, False)
    assert stopped == (TaskState.CANCELLED, 2, PHOTOS)
    assert laptop.progress() == (TaskState.FINISHED, PHOTOS, PHOTOS)


@pytest.mark.parametrize(
    "arrives_before_her_cancel", [True, False], ids=["before-her-cancel", "after-her-cancel"]
)
def test_a_restart_that_she_pressed_twice_never_undoes_her_later_cancel(
    laptop: HerLaptop, *, arrives_before_her_cancel: bool
) -> None:
    # Her list shows the download cancelled until a run goes on with it, so she presses twice.
    # The first record lets a run go on, and the second one arrives while its photo travels or
    # after her second cancel (UC-50 V1.2).
    laptop.take()
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()
    first, second = laptop.press_start_again(), laptop.press_start_again()
    laptop.arrive(first, 1)

    def cancel_again() -> None:
        if arrives_before_her_cancel:
            laptop.arrive(second, 2)
        laptop.cancel()

    laptop.cloud.meanwhile[1] = cancel_again
    laptop.start()
    if not arrives_before_her_cancel:
        laptop.arrive(second, 2)

    started = laptop.start()

    assert (started, laptop.progress()) == (False, (TaskState.CANCELLED, 2, PHOTOS))


def test_a_restart_that_she_pressed_twice_never_undoes_a_later_dismissal(
    laptop: HerLaptop,
) -> None:
    # The run that her first record started fails, and she dismisses the failure (UC-50 V4.2).
    laptop.take()
    laptop.cloud.meanwhile = {0: laptop.cancel, 1: laptop.drop_the_store}
    laptop.start()
    first, second = laptop.press_start_again(), laptop.press_start_again()
    laptop.arrive(first, 1)
    laptop.start()
    failed = laptop.failed()
    laptop.arrive(second, 2)
    laptop.world.shell.service.dismiss_task(ANNOTATOR, failed.task)
    laptop.cloud.answers = True

    laptop.start()
    started = laptop.start()

    assert (started, laptop.states(), laptop.held()) == (False, [TaskState.CANCELLED], 1)


def test_a_restart_waits_for_its_own_download_while_another_one_goes_on(
    laptop: HerLaptop,
) -> None:
    # She starts two downloads again, and the store falls silent at the first one.
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    laptop.cloud.meanwhile = {0: laptop.cancel, 1: laptop.cancel, 2: laptop.drop_the_store}
    laptop.start()
    laptop.start_again()
    laptop.start()
    during = laptop.states()
    laptop.cloud.answers = True

    laptop.start()

    assert sorted(during) == [TaskState.CANCELLED, TaskState.FAILED]
    assert laptop.states() == [TaskState.FINISHED, TaskState.FINISHED]
    assert laptop.held() == PHOTOS + 2


@pytest.mark.parametrize("verdict", [None, Verdict.NOT_COUNTED], ids=["waiting", "not-counted"])
def test_a_restart_that_does_not_count_starts_nothing(
    laptop: HerLaptop, verdict: Verdict | None
) -> None:
    # Her restart counts once its record arrived, as the restart of an upload does (D-370).
    laptop.take()
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()
    laptop.start_again(verdict)

    started = laptop.start()

    assert (started, laptop.progress()) == (False, (TaskState.CANCELLED, 1, PHOTOS))


def test_a_restart_that_arrived_goes_on_alone_while_another_one_still_waits(
    laptop: HerLaptop,
) -> None:
    # She starts two cancelled downloads again, and the exchange brings one of the two records.
    laptop.add_batch()
    laptop.take()
    laptop.take(SECOND_BATCH)
    laptop.cloud.meanwhile = {0: laptop.cancel, 1: laptop.cancel}
    laptop.start()
    laptop.start_again(None)
    laptop.arrive(laptop.world.outbox.appended[-1], 1)

    laptop.start()

    assert sorted(laptop.states()) == [TaskState.CANCELLED, TaskState.FINISHED]


def test_a_refused_restart_that_names_no_task_holds_back_no_later_record(
    laptop: HerLaptop,
) -> None:
    # The arrival check refuses a record that another program wrote, and nothing says what its
    # body holds, so Media reads none of it (D-370).
    broken = make_record(
        laptop.world.shell.clock,
        record_type=PHOTO_TRANSFER,
        version=1,
        author=ANNOTATOR,
        key=OFFICE_COMPUTER,
        body={},
    )
    laptop.take()
    laptop.cloud.meanwhile[0] = laptop.cancel
    laptop.start()

    laptop.arrive(broken, 1, Verdict.NOT_COUNTED)
    laptop.start_again()
    laptop.start()

    assert laptop.states() == [TaskState.FINISHED]


def test_a_download_cancelled_at_its_last_photo_finishes_once_she_starts_it_again(
    laptop: HerLaptop,
) -> None:
    laptop.take()
    laptop.cloud.meanwhile[2] = laptop.cancel
    laptop.start()
    cancelled = laptop.progress()
    laptop.start_again()

    started = laptop.start()

    assert cancelled == (TaskState.CANCELLED, PHOTOS, PHOTOS)
    assert (started, laptop.progress()) == (False, (TaskState.FINISHED, PHOTOS, PHOTOS))


def test_a_failed_download_that_she_dismissed_brings_nothing_more(laptop: HerLaptop) -> None:
    # A dismissed download counts as cancelled, and the list shows it so once the next start
    # read it, so she may start it again (UC-50 V4, V5; D-936).
    laptop.take()
    laptop.cloud.answers = False
    laptop.start()
    laptop.world.shell.service.dismiss_task(ANNOTATOR, laptop.tasks()[-1].task)
    laptop.cloud.answers = True

    started = laptop.start()
    held = laptop.held()
    # The act that starts it again reads the state that Media itself reported (UC-50 V5.1).
    reported = [task.state for task in laptop.world.ports.card_work.unfinished_downloads()]
    laptop.start_again()
    laptop.start()

    assert (started, held, reported) == (False, 0, [TaskState.CANCELLED])
    assert laptop.states() == [TaskState.FINISHED]
    assert laptop.held() == PHOTOS
