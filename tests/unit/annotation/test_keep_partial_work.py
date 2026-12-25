"""The rules of an expert's unsaved work on a field: what keeps it and what ends it (UC-16 E3).

Each test takes a review batch of doubtful fields, the first the least certain
(tests/support/review_queries.py), so the first field comes first unless her kept work moves
another one. The world's fake keeps the work, and
tests/integration/annotation/test_unsaved_work_over_sqlite.py keeps it in the real file.
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import SequenceUnderReview, UnsavedWork
from pacha.shared_kernel.enumerations import Direction, IndividualAnswerKind, ReviewReason
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.identification_queries import IdentifyingScene
from tests.support.review_queries import ReviewQueue

_A_MINUTE = dt.timedelta(minutes=1)


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world, doubts=2)


def _work(chosen: str) -> UnsavedWork:
    return UnsavedWork(tracks=(), track_answers=(), chosen_value=chosen)


def _keep(queue: ReviewQueue, field: FieldOfASequenceId, chosen: str = "tigrillo") -> UnsavedWork:
    """Keep work with one chosen value on a field, a minute after the last act, and give it."""
    work = _work(chosen)
    queue.world.clock.advance(_A_MINUTE)
    queue.world.service.keep_partial_work(queue.scene.expert, field, work)
    return work


def _next(queue: ReviewQueue) -> SequenceUnderReview:
    shown = queue.world.service.get_next_doubtful_field(
        queue.scene.expert, None, local_media_only=False
    )
    assert shown is not None
    return shown


def test_keeping_work_writes_no_record_and_leaves_the_assignment_unopened(
    queue: ReviewQueue,
) -> None:
    # Setting the field aside records the opening of her assignment, and keeping work does not
    # (UC-16 V5.1, D-1050).
    written = list(queue.world.outbox.appended)

    work = _keep(queue, queue.scene.field)

    assert queue.world.work.open_work(queue.scene.assignment).fields == {queue.scene.field: work}
    assert queue.world.outbox.appended == written
    assert queue.world.rows("SELECT state, opened_at FROM assignment") == [("Issued", None)]


def test_the_next_session_opens_the_field_she_changed_last_with_her_work(
    queue: ReviewQueue,
) -> None:
    first, second = queue.scene.fields
    untouched = _next(queue)
    _keep(queue, first)

    work = _keep(queue, second, "oncilla")
    shown = _next(queue)

    assert (untouched.fields[0].field, untouched.kept_work, untouched.recovered) == (
        first,
        None,
        False,
    )
    assert (shown.fields[0].field, shown.kept_work, shown.recovered) == (second, work, True)


def test_setting_the_field_aside_moves_it_from_the_front_to_the_end_with_her_work(
    queue: ReviewQueue,
) -> None:
    scene, service = queue.scene, queue.world.service
    first, second = scene.fields
    work = _keep(queue, second)
    before = _next(queue).fields[0].field

    service.set_aside_field(scene.expert, second, work)
    after = _next(queue).fields[0].field
    service.record_answer(scene.expert, first, scene.value_answer())
    shown = _next(queue)

    # The field no longer counts as recovered, yet her work comes back with it (UC-16 V5.2).
    assert (before, after) == (second, first)
    assert (shown.fields[0].field, shown.kept_work, shown.recovered) == (second, work, False)


def test_the_field_that_comes_next_leads_the_fields_of_its_sequence(queue: ReviewQueue) -> None:
    # The screen opens the first field of the list, and her kept work belongs to that field.
    scene = queue.scene
    beside = scene.add_animal()
    queue.queue(beside, ReviewReason.ANSWERS_DISAGREE)
    alone = [each.field for each in _next(queue).fields]
    last = alone[-1]

    work = _keep(queue, last)
    shown = _next(queue)

    assert sorted(alone) == sorted([scene.field, beside])
    assert [each.field for each in shown.fields] == [last, alone[0]]
    assert shown.kept_work == work


def test_a_field_that_she_moves_to_shows_the_work_she_left_on_it(queue: ReviewQueue) -> None:
    scene = queue.scene
    first, second = scene.fields
    work = _keep(queue, second)

    shown = queue.world.service.get_adjacent_doubtful_field(scene.expert, first, Direction.NEXT)

    assert (shown.fields[0].field, shown.kept_work, shown.recovered) == (second, work, True)


def test_saving_her_answer_ends_the_work_on_that_field_alone(queue: ReviewQueue) -> None:
    scene = queue.scene
    first, second = scene.fields
    _keep(queue, first)
    left = _keep(queue, second)

    queue.world.service.record_answer(scene.expert, first, scene.value_answer())

    assert queue.world.work.open_work(scene.assignment).fields == {second: left}


def test_a_save_that_never_reaches_the_disk_leaves_her_unsaved_work(
    queue: ReviewQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene = queue.scene
    work = _keep(queue, scene.field)

    def lose_the_power(*records: Record) -> None:
        message = f"the power went off before {len(records)} records reached the disk"
        raise OSError(message)

    monkeypatch.setattr(queue.world.outbox, "append", lose_the_power)

    with pytest.raises(OSError, match="the power went off"):
        queue.world.service.record_answer(scene.expert, scene.field, scene.value_answer())

    assert queue.world.work.open_work(scene.assignment).fields == {scene.field: work}


def test_the_hand_back_preview_names_the_fields_left_open_before_those_set_aside(
    tmp_path: Path,
) -> None:
    # Handing the batch back loses the work on each of the three (UC-05 main.1, D-483).
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world, doubts=3)
        scene = queue.scene
        aside, earlier, latest = scene.fields
        world.service.set_aside_field(scene.expert, aside, _work("ocelote"))
        _keep(queue, earlier)
        _keep(queue, latest)

        preview = world.service.get_hand_back_preview(scene.expert, scene.assignment)

    assert (preview.open_field, preview.set_aside_fields) == (latest, (earlier, aside))


def test_the_animal_she_left_open_comes_first_until_she_answers_it(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        service, expert = world.service, scene.scene.expert
        rows = {scene.scene.review.field, scene.wait_for_the_second_animal()}
        before = service.get_next_animal_to_identify(expert)
        assert before is not None
        (other,) = rows - {before.field}
        service.keep_partial_work(expert, other, _work("Bear 1"))

        shown = service.get_next_animal_to_identify(expert)
        assert shown is not None
        answer = scene.scene.name(IndividualAnswerKind.NOT_IDENTIFIABLE)
        service.record_individual_answer(expert, shown.animal, answer)

        assert shown.field == other
        assert world.work.open_work(scene.scene.review.assignment).fields == {}


def test_an_individual_that_never_reaches_the_disk_leaves_the_work_on_its_animal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_to_save(*records: Record) -> None:
        message = f"the power went off before {len(records)} records reached the disk"
        raise OSError(message)

    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        field, work = scene.scene.review.field, _work("Bear 1")
        world.service.keep_partial_work(scene.scene.expert, field, work)
        answer = scene.scene.name(IndividualAnswerKind.NOT_IDENTIFIABLE)
        monkeypatch.setattr(world.outbox, "append", fail_to_save)

        with pytest.raises(OSError, match="the power went off"):
            world.service.record_individual_answer(scene.scene.expert, scene.scene.track, answer)

        assert world.work.open_work(scene.scene.review.assignment).fields == {field: work}
