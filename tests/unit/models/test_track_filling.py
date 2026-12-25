"""The line of the filling model: which job it sends and which records it writes (UC-02 V1, V14).

The worker is a fake that keeps each sheet, so a test reads what the line asked and answers with
the results that the real worker would send (C12 of D-1066).
"""

import dataclasses
import datetime as dt
import logging
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.models.following import TrackFilling
from pacha.models.worker_messages import Ended, Filled, JobKind, JobOutcome, JobSheet
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.records import Record
from tests.support.file_lock import locked
from tests.support.following import (
    ANNOTATOR,
    ANSWER,
    ASSIGNMENT,
    TRACK,
    FakeFilling,
    box_record,
    land,
    line,
    refill_record,
    removal_record,
)
from tests.support.models import ModelsWorld

_FOUND = Box(bbox_x=0.4, bbox_y=0.5, bbox_width=0.2, bbox_height=0.1)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as opened:
        yield opened


class _Sequence:
    """The photos of one sequence, three unless a test asks for more, in the order of the paths."""

    def __init__(self, world: ModelsWorld, photos: int = 3) -> None:
        card = world.import_card([photos])
        self.world = world
        self.sequence = card.sequences[0]
        self.media = card.media[self.sequence]

    def place(self, frame: int, *, kind: BoxKind = BoxKind.PLACED) -> Record:
        record = box_record(self.world, self.sequence, self.media[frame], kind=kind)
        self.world.outbox.append(record)
        return record

    def arrive_from_another_annotator(self, frame: int, *, kind: BoxKind) -> Record:
        """Land a box that the other annotator made on another computer."""
        record = box_record(
            self.world, self.sequence, self.media[frame], kind=kind, other_annotator=True
        )
        land(self.world, record)
        return record

    def refill(self, first: int, last: int) -> Record:
        """Write the StretchRefill record of her stretch between two frames."""
        ends = ((self.media[first], None), (self.media[last], None))
        record = refill_record(self.world, self.sequence, ends)
        self.world.outbox.append(record)
        return record


def _answer(
    sheet: JobSheet, frames: list[int], *, outcome: JobOutcome = JobOutcome.FINISHED
) -> list[Filled | Ended]:
    """Give what the worker sends for the frames of a sheet, then its end."""
    found = [
        Filled(
            subject=sheet.subject,
            medium=sheet.media_paths[each],
            instant=None,
            box=_FOUND,
            score=0.8,
        )
        for each in frames
    ]
    end = Ended(
        subject=sheet.subject,
        outcome=outcome,
        reason=None if outcome in {JobOutcome.FINISHED, JobOutcome.STOPPED} else "failed",
    )
    return [*found, end]


def _deliver(filling: TrackFilling, messages: list[Filled | Ended]) -> None:
    for message in messages:
        filling.receive(message)
    filling.deliver()


def _written(world: ModelsWorld, since: int) -> list[Record]:
    return list(world.outbox.waiting.made[since:])


def test_a_box_alone_sends_a_job_that_follows_the_animal_both_ways(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    placed = sequence.place(1)

    sent = filling.start_owed()

    (sheet,) = world.worker.submitted
    assert sent == 1
    assert sheet.kind is JobKind.FILL_TRACK
    assert [path.name for path in sheet.media_paths] == sorted(
        path.name for path in sheet.media_paths
    )
    assert len(sheet.media_paths) == 3
    assert [(each.frame.medium, each.follow) for each in sheet.known] == [
        (sheet.media_paths[1], True)
    ]
    # W17 of the design page: the model's box counts as the animal found again from 0.3.
    assert sheet.settings.lowest_score == 0.3
    assert sheet.settings.input_size == 32
    assert world.rows("SELECT taken FROM fill_owed WHERE id = ?", str(placed.identifier)) == [(1,)]


def test_the_orders_stay_owed_while_the_workers_program_cannot_start(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    # A virus scanner may take the program away while PACHA is open (UC-33 E3).
    first, second = _Sequence(world), _Sequence(world)
    filling = line(world)
    first.place(1)
    second.place(1)
    world.worker.refusal = FileNotFoundError()

    assert filling.start_owed() == 0
    assert filling.start_owed() == 0
    assert world.rows("SELECT DISTINCT taken FROM fill_owed") == [(0,)]
    assert len(caplog.records) == 1

    world.worker.refusal = None
    assert filling.start_owed() == 2
    # A later loss of the program is a new wait, so the log hears of it too.
    first.place(2)
    world.worker.refusal = PermissionError()
    assert filling.start_owed() == 0
    assert len(caplog.records) == 2


def test_a_missing_program_is_told_after_the_repair_of_the_filling_models_files(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    _Sequence(world).place(1)
    files = FakeFilling(error=FileNotFoundError("no weights file"))
    filling = line(world, filling=files)
    filling.start_owed()

    files.error = None
    world.worker.refusal = FileNotFoundError()
    filling.start_owed()

    assert caplog.messages == [
        "The filling model's files cannot be read: no weights file",
        "The boxes wait for the models worker: FileNotFoundError",
    ]


def test_an_order_that_a_job_took_sends_no_second_job(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()

    assert filling.start_owed() == 0
    assert len(world.worker.submitted) == 1


def test_an_order_whose_mark_the_file_refuses_sends_one_job(world: ModelsWorld) -> None:
    # A second job would write each box twice, and could draw again a box that she deleted since
    # (UC-02 V14.4). The mark reaches the file once the lock ends, so no later launch sends one.
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    with locked(world.own):
        for _ in range(3):
            with pytest.raises(sqlcipher.OperationalError):
                filling.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)
    _deliver(filling, _answer(sheet, [0, 2]))

    assert filling.start_owed() == 0

    assert len(world.worker.submitted) == 1
    assert [each.type for each in _written(world, before)] == ["BoundingBox", "BoundingBox"]
    assert world.rows("SELECT taken FROM fill_owed") == [(1,)]


def test_an_order_that_is_owed_again_runs_although_its_first_mark_was_refused(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    first = sequence.place(1)
    with locked(world.own), pytest.raises(sqlcipher.OperationalError):
        filling.start_owed()
    second = sequence.place(2)
    _deliver(filling, _answer(world.worker.submitted[0], [0, 2]))

    assert filling.start_owed() == 2

    owed = world.rows("SELECT id FROM fill_owed WHERE taken = 1")
    assert {str(order) for (order,) in owed} == {str(first.identifier), str(second.identifier)}


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint_and_sends_no_second_job(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    world.arrive()
    before = world.snapshot()

    world.outbox.bus.catch_up()

    assert world.snapshot() == before
    assert filling.start_owed() == 0
    assert len(world.worker.submitted) == 1


def test_a_box_between_two_known_boxes_ends_the_job_on_both_and_follows_nowhere(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(0)
    sequence.place(2)
    filling.start_owed()
    sequence.place(1)

    filling.start_owed()

    sheet = world.worker.submitted[-1]
    assert [(each.frame.medium, each.follow) for each in sheet.known] == [
        (sheet.media_paths[0], False),
        (sheet.media_paths[1], False),
        (sheet.media_paths[2], False),
    ]


def test_a_box_after_a_known_box_follows_the_animal_on_its_far_side_only(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(0)
    filling.start_owed()
    sequence.place(1)

    filling.start_owed()

    sheet = world.worker.submitted[-1]
    assert [each.follow for each in sheet.known] == [False, True]


def test_a_box_before_a_known_box_follows_the_animal_on_its_near_side_only(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(2)
    filling.start_owed()
    sequence.place(1)

    filling.start_owed()

    sheet = world.worker.submitted[-1]
    assert [each.follow for each in sheet.known] == [True, False]


def test_no_filling_model_takes_the_order_and_sends_no_job(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    sequence.place(1)

    assert line(world, filling=FakeFilling(present=False)).start_owed() == 0

    assert world.worker.submitted == []
    assert line(world).start_owed() == 0


def test_a_box_that_a_removal_hid_before_the_job_starts_sends_no_job(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    placed = sequence.place(1)
    world.outbox.append(removal_record(world, placed))

    assert line(world).start_owed() == 0


def test_a_box_whose_medium_this_computer_lacks_sends_no_job(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    sequence.place(1)
    for path in world.store.rglob("*.JPG"):
        path.unlink()

    assert line(world).start_owed() == 0


def test_a_finished_job_writes_one_filled_box_for_each_frame_in_the_answer_of_the_placed_box(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(sheet, [0, 2]))

    first, second = _written(world, before)
    assert [first.type, second.type] == ["BoundingBox", "BoundingBox"]
    assert first.author == ANNOTATOR
    assert first.body == {
        "sequence": str(sequence.sequence),
        "track": world.rows("SELECT track FROM track_box LIMIT 1")[0][0],
        "observation": str(ANSWER),
        "author": str(ANNOTATOR),
        "assignment": str(ASSIGNMENT),
        "medium": str(sequence.media[0]),
        "box": [0.4, 0.5, 0.2, 0.1],
        "kind": "filled",
        "score": 0.8,
        "instant": None,
        "moved_from": None,
    }
    assert second.body["medium"] == str(sequence.media[2])
    assert world.rows(
        "SELECT medium FROM track_box WHERE kind = 'filled' ORDER BY medium"
    ) == sorted([(str(sequence.media[0]),), (str(sequence.media[2]),)])


def test_a_filled_box_never_starts_a_job_of_its_own(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    _deliver(filling, _answer(sheet, [0, 2]))

    assert filling.start_owed() == 0


def test_a_new_fill_removes_the_boxes_that_an_earlier_fill_left_inside_its_span(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(0)
    filling.start_owed()
    _deliver(filling, _answer(world.worker.submitted[0], [1, 2]))
    old = world.rows("SELECT record FROM track_box WHERE kind = 'filled' ORDER BY medium")
    sequence.place(1)
    filling.start_owed()
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(world.worker.submitted[-1], [2]))

    written = _written(world, before)
    removals = [each for each in written if each.type == "RemovalRecord"]
    boxes = [each for each in written if each.type == "BoundingBox"]
    assert sorted(str(each.body["removed"]) for each in removals) == sorted(
        str(row[0]) for row in old
    )
    assert {each.body["removes"] for each in removals} == {"BoundingBox"}
    assert [each.body["medium"] for each in boxes] == [str(sequence.media[2])]


@pytest.mark.parametrize("outcome", [JobOutcome.FAILED, JobOutcome.STOPPED, JobOutcome.REFUSED])
def test_a_job_that_did_not_finish_writes_nothing(world: ModelsWorld, outcome: JobOutcome) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(sheet, [0, 2], outcome=outcome))

    assert not _written(world, before)


def test_a_result_of_another_subject_changes_nothing(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    before = len(world.outbox.waiting.made)
    other = dataclasses.replace(world.worker.submitted[0], subject="another")

    _deliver(filling, _answer(other, [0]))

    assert not _written(world, before)


def test_a_result_of_another_subject_leaves_the_results_behind_it_to_their_own_job(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)
    other = dataclasses.replace(sheet, subject="another")

    _deliver(filling, [*_answer(other, [0])[:-1], *_answer(sheet, [0, 2])])

    assert len(_written(world, before)) == 2


def test_a_box_that_a_person_placed_while_the_job_ran_keeps_its_frame(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(0)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    # She moves on the animal's last frame before the worker answers; the new box owes its own job.
    sequence.place(2)
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(sheet, [1, 2]))

    # The new box bounds the span, so the job's result is stale and nothing is written.
    assert not _written(world, before)


def test_a_job_whose_span_changed_while_it_ran_is_owed_again_and_follows_back_from_its_box(
    world: ModelsWorld,
) -> None:
    """UC-02 V1.3: she places a second box before the first job ends; both sides stay followed."""
    sequence = _Sequence(world)
    filling = line(world)
    first = sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    sequence.place(2)
    filling.start_owed()
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(sheet, [0, 2]))

    assert not _written(world, before)
    assert world.rows("SELECT taken FROM fill_owed WHERE id = ?", str(first.identifier)) == [(0,)]
    assert filling.start_owed() == 1
    again = world.worker.submitted[-1]
    assert [(each.frame.medium, each.follow) for each in again.known] == [
        (again.media_paths[1], True),
        (again.media_paths[2], False),
    ]


def test_a_job_that_ran_on_the_track_as_it_stands_leaves_its_order_taken(
    world: ModelsWorld,
) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    first = sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted

    _deliver(filling, _answer(sheet, [0, 2]))

    assert world.rows("SELECT taken FROM fill_owed WHERE id = ?", str(first.identifier)) == [(1,)]
    assert filling.start_owed() == 0


def test_a_box_hidden_while_the_job_ran_leaves_the_result_unwritten(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    placed = sequence.place(0)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    world.outbox.append(removal_record(world, placed))
    before = len(world.outbox.waiting.made)

    _deliver(filling, _answer(sheet, [1, 2]))

    assert not _written(world, before)


def test_a_stretch_between_two_filled_boxes_is_filled_and_replaces_what_lies_between(
    world: ModelsWorld,
) -> None:
    """UC-02 V14.3, V14.4: she marks a stretch between two frames where the box is right."""
    sequence = _Sequence(world, photos=5)
    filling = line(world)
    sequence.place(0)
    filling.start_owed()
    old = [sequence.place(frame, kind=BoxKind.FILLED) for frame in (1, 2, 3)]
    sequence.refill(1, 3)

    assert filling.start_owed() == 1

    sheet = world.worker.submitted[-1]
    assert [(each.frame.medium, each.follow) for each in sheet.known] == [
        (sheet.media_paths[1], False),
        (sheet.media_paths[3], False),
    ]
    before = len(world.outbox.waiting.made)
    _deliver(filling, _answer(sheet, [2]))
    removal, box = _written(world, before)
    assert removal.body["removed"] == str(old[1].identifier)
    assert box.body["medium"] == str(sequence.media[2])
    assert (box.body["observation"], box.body["assignment"]) == (str(ANSWER), str(ASSIGNMENT))


def test_a_placed_box_between_the_boxes_of_another_annotator_leaves_them_alone(
    world: ModelsWorld,
) -> None:
    """Her box lies inside a stretch that another annotator filled on the same track."""
    sequence = _Sequence(world, photos=5)
    filling = line(world)
    for frame, kind in ((0, BoxKind.PLACED), (4, BoxKind.PLACED), (1, BoxKind.FILLED)):
        sequence.arrive_from_another_annotator(frame, kind=kind)
    sequence.place(2)

    assert filling.start_owed() == 1

    (sheet,) = world.worker.submitted
    assert [(each.frame.medium, each.follow) for each in sheet.known] == [
        (sheet.media_paths[2], True)
    ]
    before = len(world.outbox.waiting.made)
    _deliver(filling, _answer(sheet, [1, 3]))
    written = _written(world, before)
    assert [each.type for each in written] == ["BoundingBox", "BoundingBox"]
    assert {each.author for each in written} == {ANNOTATOR}
    assert {each.body["author"] for each in written} == {str(ANNOTATOR)}


def test_a_stretch_whose_end_also_holds_a_later_box_of_another_annotator_takes_her_answer(
    world: ModelsWorld,
) -> None:
    """The filled boxes join her answer and carry her name."""
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(0)
    sequence.place(2)
    filling.start_owed()
    sequence.arrive_from_another_annotator(0, kind=BoxKind.PLACED)
    sequence.refill(0, 2)

    assert filling.start_owed() == 1

    sheet = world.worker.submitted[-1]
    before = len(world.outbox.waiting.made)
    _deliver(filling, _answer(sheet, [1]))
    (written,) = _written(world, before)
    assert written.author == ANNOTATOR
    assert written.body["author"] == str(ANNOTATOR)
    assert written.body["observation"] == str(ANSWER)


@pytest.mark.parametrize("kind", ["placement", "stretch"])
def test_an_order_that_names_neither_its_box_nor_its_ends_is_taken_with_no_job(
    world: ModelsWorld, kind: str
) -> None:
    """A row that lacks what its kind needs, such as a damaged file, must not stop the line."""
    sequence = _Sequence(world)
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO fill_owed (id, kind, sequence, track, author, taken)"
            " VALUES (?, ?, ?, ?, ?, 0)",
            (str(uuid.uuid4()), kind, str(sequence.sequence), str(TRACK), str(ANNOTATOR)),
        )

    assert line(world).start_owed() == 0

    assert world.rows("SELECT taken FROM fill_owed") == [(1,)]
    assert world.worker.submitted == []


def test_a_stretch_between_two_boxes_of_the_detector_is_signed_in_her_name(
    world: ModelsWorld,
) -> None:
    """FF10: a box of the detector belongs to no annotator, and she signs what she asked for."""
    sequence = _Sequence(world)
    filling = line(world)
    for frame in (0, 2):
        sequence.arrive_from_another_annotator(frame, kind=BoxKind.DETECTED)
    sequence.refill(0, 2)

    assert filling.start_owed() == 1

    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)
    _deliver(filling, _answer(sheet, [1]))
    (written,) = _written(world, before)
    assert (written.author, written.body["author"]) == (ANNOTATOR, str(ANNOTATOR))


def test_a_filling_model_whose_files_cannot_be_read_leaves_the_orders_owed_and_tells_the_log_once(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    sequence = _Sequence(world)
    sequence.place(1)
    damaged = line(world, filling=FakeFilling(error=ValueError("the description is damaged")))

    with caplog.at_level(logging.WARNING, logger="pacha.models.following"):
        assert [damaged.start_owed(), damaged.start_owed()] == [0, 0]

    assert world.rows("SELECT taken FROM fill_owed") == [(0,)]
    assert len(caplog.records) == 1
    assert line(world).start_owed() == 1


def test_a_filling_model_that_fails_again_after_a_repair_is_told_again(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    sequence = _Sequence(world)
    sequence.place(1)
    files = FakeFilling(error=FileNotFoundError("no weights file"))
    filling = line(world, filling=files)

    with caplog.at_level(logging.WARNING, logger="pacha.models.following"):
        filling.start_owed()
        files.error = None
        assert filling.start_owed() == 1
        sequence.place(2)
        files.error = FileNotFoundError("no weights file")
        filling.start_owed()

    assert len(caplog.records) == 2


def test_the_instant_of_a_filled_box_is_written_in_microseconds(world: ModelsWorld) -> None:
    sequence = _Sequence(world)
    filling = line(world)
    sequence.place(1)
    filling.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)
    answer = Filled(
        subject=sheet.subject,
        medium=sheet.media_paths[0],
        instant=dt.timedelta(seconds=1, milliseconds=500),
        box=_FOUND,
        score=0.8,
    )

    _deliver(filling, [answer, *_answer(sheet, [])])

    (written,) = _written(world, before)
    assert written.body["instant"] == 1_500_000
