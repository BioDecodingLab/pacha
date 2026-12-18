"""Tests of the box commands of UC-02 V7 and V14 and of how their records arrive (D-370)."""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import BoxDeletion, FrameRef, TrackStretch
from pacha.shared_kernel.enumerations import DeletionReach
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import MediaId, PersonId, RecordId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.boxes import BoxScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[BoxScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield BoxScene.boxed(world)


def _last_act(scene: BoxScene) -> tuple[Record, ...]:
    return scene.world.outbox.appended[-1]


def _every_record(scene: BoxScene) -> list[Record]:
    return [record for act in scene.world.outbox.appended for record in act]


def _filled_stretch(scene: BoxScene) -> tuple[Record, MediaId]:
    """Box a clip of the sequence at 1 s and 3 s, fill between, and make the model's box at 2 s."""
    answers = scene.answers
    clip = MediaId(uuid.uuid4())
    scene.world.media.orders[answers.sequence] = (*scene.media, clip)
    first, last = (FrameRef(medium=clip, instant=dt.timedelta(seconds=s)) for s in (1, 3))
    for end in (first, last):
        scene.place(answers.track, clip, end.instant)
    stretch = TrackStretch(track=answers.track, first=first, last=last)
    scene.world.service.fill_stretch(answers.holder, answers.sequence, stretch)
    middle = FrameRef(medium=clip, instant=dt.timedelta(seconds=2))
    return scene.filled_box(answers.track, middle, score=0.91), clip


# Two closings of the contracts' arrival rule: she hands her assignment back (UC-02 E13.1), or
# the coordinator cancels its batch (UC-02 E9.1).
_CLOSINGS = {
    "hand-back": "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
    "batch cancelled": "UPDATE batch SET state = 'Cancelled'"
    " WHERE id = (SELECT batch FROM batch_assignment WHERE id = ?)",
}

closed_by = pytest.mark.parametrize("closing", list(_CLOSINGS))


def _close_assignment(scene: BoxScene, closing: str) -> None:
    """Close her assignment once her take has arrived, so the closing alone judges what follows.

    A cancelled batch also refuses a take that arrives after it, and that refusal would close
    the assignment in place of the cancellation; each test therefore lands the take first.
    """
    with scene.world.own.transaction() as connection:
        connection.execute(_CLOSINGS[closing], (str(scene.answers.assignment),))


def test_a_box_on_her_own_animal_joins_the_answer_that_her_first_box_opened(
    scene: BoxScene,
) -> None:
    track = scene.answers.track

    scene.place(track, scene.media[0])

    assert [record.type for record in _last_act(scene)] == ["BoundingBox"]
    assert len(scene.type_answers_on(track)) == 1
    assert len(scene.boxes_of(track)) == len(scene.media) + 1


def test_a_box_off_the_sequence_writes_nothing(scene: BoxScene) -> None:
    acts = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.place(None, MediaId(uuid.uuid4()))

    assert len(scene.world.outbox.appended) == acts


def test_a_track_never_receives_its_own_stretch(scene: BoxScene) -> None:
    answers = scene.answers

    with pytest.raises(InvalidInputError):
        scene.world.service.give_stretch(
            answers.holder, answers.sequence, scene.stretch(0, 1), answers.track
        )


@closed_by
def test_a_box_that_arrives_after_her_assignment_closed_leaves_the_file(
    scene: BoxScene, closing: str
) -> None:
    scene.world.arrive(*_every_record(scene))
    scene.place(None, scene.media[1])
    act = _last_act(scene)
    _close_assignment(scene, closing)

    scene.world.arrive(*act)

    assert not scene.world.rows("SELECT 1 FROM bounding_box WHERE id = ?", str(act[-1].identifier))


def test_a_box_under_a_take_that_lost_on_arrival_leaves_the_file(scene: BoxScene) -> None:
    """A take that the arrival check refuses keeps no assignment, so no box under it counts.

    The refused take loses its rows (UC-01 E4). The box of a new animal, written under that
    take on another computer, arrives afterwards and finds no assignment open (D-370).
    """
    earlier = _every_record(scene)
    take = str(scene.answers.assignment)
    with scene.world.outbox.held() as held:
        scene.place(None, scene.media[1])
    scene.world.arrive(
        *(r for r in earlier if str(r.identifier) == take), verdict=Verdict.NOT_COUNTED
    )
    scene.world.arrive(*(r for r in earlier if str(r.identifier) != take))

    scene.world.arrive(*held)

    (track,) = [r.identifier for r in held if r.type == "Track"]
    assert not scene.world.rows("SELECT 1 FROM bounding_box WHERE track = ?", str(track))


def test_a_move_that_does_not_count_puts_the_boxes_back(scene: BoxScene) -> None:
    """The act gives her every box, so it also ends her answer on the animal (D-440).

    The removal of that answer shares the moves' verdict, as the records of one act do.
    """
    answers = scene.answers
    before = scene.boxes_of(answers.track)
    scene.world.service.give_stretch(answers.holder, answers.sequence, scene.stretch(0, 2), None)
    records = [record for act in scene.world.outbox.appended for record in act]
    moves = [
        record
        for record in records
        if record.superseded_record is not None or record.type == "RemovalRecord"
    ]

    scene.world.arrive(*[r for r in records if r not in moves])
    scene.world.arrive(*moves, verdict=Verdict.NOT_COUNTED)

    assert scene.boxes_of(answers.track) == before


def _give_her_new_box_away(scene: BoxScene) -> tuple[tuple[Record, ...], tuple[Record, ...]]:
    """Box her animal on a clip at 1 s, then give that one-frame stretch to a new animal."""
    answers = scene.answers
    clip = MediaId(uuid.uuid4())
    scene.world.media.orders[answers.sequence] = (*scene.media, clip)
    scene.place(answers.track, clip, dt.timedelta(seconds=1))
    placed = _last_act(scene)
    frame = FrameRef(medium=clip, instant=dt.timedelta(seconds=1))
    stretch = TrackStretch(track=answers.track, first=frame, last=frame)
    scene.world.service.give_stretch(answers.holder, answers.sequence, stretch, None)
    return placed, _last_act(scene)


def _join_a_new_animal_to_hers(scene: BoxScene) -> tuple[tuple[Record, ...], tuple[Record, ...]]:
    """Box a new animal on a clip at 1 s, then join it to her animal.

    Her animal holds her boxes on the three photos, and an animal has one box on a frame, so
    the new animal's box lies on a frame that her animal does not box (D-440).
    """
    answers = scene.answers
    clip = MediaId(uuid.uuid4())
    scene.world.media.orders[answers.sequence] = (*scene.media, clip)
    scene.place(None, clip, dt.timedelta(seconds=1))
    placed = _last_act(scene)
    (new,) = [record.identifier for record in placed if record.type == "Track"]
    scene.world.service.join_tracks(answers.holder, answers.sequence, answers.track, TrackId(new))
    return placed, _last_act(scene)


_LATE_MOVES = {"give_stretch": _give_her_new_box_away, "join_tracks": _join_a_new_animal_to_hers}


@closed_by
@pytest.mark.parametrize("move", list(_LATE_MOVES))
def test_a_move_that_does_not_count_brings_back_no_box_that_never_counted(
    scene: BoxScene, closing: str, move: str
) -> None:
    """A box placed and then moved while she was offline leaves no row once both acts arrive late.

    On her computer the waiting move has already replaced the box when the box's own record
    arrives, and the bus hands the move again after it (D-1091).
    """
    answers = scene.answers
    scene.world.arrive(*_every_record(scene))
    before = scene.boxes_of(answers.track)
    placed, moved = _LATE_MOVES[move](scene)
    _close_assignment(scene, closing)

    scene.world.arrive(*placed)
    scene.world.arrive(*moved)

    boxes = {str(record.identifier) for record in (*placed, *moved) if record.type == "BoundingBox"}
    assert scene.boxes_of(answers.track) == before
    assert not boxes & {str(row[0]) for row in scene.world.rows("SELECT id FROM bounding_box")}


def test_a_move_that_counts_leaves_her_file_as_a_rebuild_does(
    scene: BoxScene, tmp_path: Path
) -> None:
    answers = scene.answers
    world = scene.world
    world.service.give_stretch(answers.holder, answers.sequence, scene.stretch(0, 2), None)
    moves = [record for record in _every_record(scene) if record.superseded_record is not None]

    world.arrive(*_every_record(scene))

    replaced = {str(record.superseded_record) for record in moves}
    assert not replaced & {str(row[0]) for row in world.rows("SELECT id FROM bounding_box")}
    arrived = [item.record for _, item in sorted(world.history.arrivals.items())]
    assert replayed_digest(tmp_path / "rebuilt", arrived, live=world) == database_digest(
        world.own.connection
    )


def test_a_removal_hides_her_box_at_once_and_its_arrival_deletes_the_row(
    scene: BoxScene,
) -> None:
    answers = scene.answers
    deletion = BoxDeletion(
        reach=DeletionReach.ONE_FRAME,
        track=answers.track,
        from_frame=FrameRef(medium=scene.media[0], instant=None),
        stretch=None,
    )
    scene.world.service.delete_boxes(answers.holder, answers.sequence, deletion)
    hidden = len(scene.boxes_of(answers.track))
    records = [record for act in scene.world.outbox.appended for record in act]

    scene.world.arrive(*records)

    rows = scene.world.rows("SELECT COUNT(*) FROM bounding_box WHERE kind = 'placed'")
    assert hidden == len(scene.media) - 1
    assert rows == [(len(scene.media) - 1,)]


def test_a_removal_of_another_persons_box_leaves_no_trace(scene: BoxScene) -> None:
    answers = scene.answers
    deletion = BoxDeletion(
        reach=DeletionReach.WHOLE_ANIMAL, track=answers.track, from_frame=None, stretch=None
    )
    scene.world.service.delete_boxes(answers.holder, answers.sequence, deletion)
    forged = _last_act(scene)[0].model_copy(
        update={"author": PersonId(uuid.uuid4()), "identifier": RecordId(uuid.uuid4())}
    )

    scene.world.arrive(forged)

    assert not scene.world.rows("SELECT 1 FROM removal_record WHERE id = ?", str(forged.identifier))


def test_a_stretch_with_none_of_her_boxes_inside_writes_only_the_refill_that_names_its_ends(
    scene: BoxScene,
) -> None:
    """Models and datasets starts the fill from this record, since no removal reaches it (V7.4)."""
    _, clip = _filled_stretch(scene)

    (refill,) = _last_act(scene)

    assert refill.type == "StretchRefill"
    assert refill.body == {
        "sequence": str(scene.answers.sequence),
        "track": str(scene.answers.track),
        "first": {"medium": str(clip), "instant": 1_000_000},
        "last": {"medium": str(clip), "instant": 3_000_000},
    }
    assert refill.author == scene.answers.holder


def test_a_stretch_with_her_boxes_inside_writes_their_removals_and_then_the_refill(
    scene: BoxScene,
) -> None:
    answers = scene.answers
    scene.place(answers.track, scene.media[1])

    scene.world.service.fill_stretch(answers.holder, answers.sequence, scene.stretch(0, 2))

    types = [record.type for record in _last_act(scene)]
    assert types[-1] == "StretchRefill"
    assert types[:-1] == ["RemovalRecord"] * (len(types) - 1)
    assert len(types) > 1


def test_a_filled_box_joins_her_answer_and_track_between_the_two_ends(
    scene: BoxScene, tmp_path: Path
) -> None:
    filled, clip = _filled_stretch(scene)
    world = scene.world

    world.arrive(*_every_record(scene), filled)

    (answer,) = scene.type_answers_on(scene.answers.track)
    rows = world.rows(
        "SELECT kind, score, instant, medium, observation, track FROM bounding_box WHERE id = ?",
        str(filled.identifier),
    )
    assert rows == [("filled", 0.91, 2_000_000, str(clip), answer, str(scene.answers.track))]
    arrived = [item.record for _, item in sorted(world.history.arrivals.items())]
    rebuilt = replayed_digest(tmp_path / "rebuilt", arrived, live=world)
    assert rebuilt == database_digest(world.own.connection)


@closed_by
def test_a_filled_box_that_arrives_after_her_assignment_closed_leaves_the_file(
    scene: BoxScene, closing: str
) -> None:
    filled, _ = _filled_stretch(scene)
    scene.world.arrive(*_every_record(scene))
    _close_assignment(scene, closing)

    scene.world.arrive(filled)

    assert not scene.world.rows("SELECT 1 FROM bounding_box WHERE id = ?", str(filled.identifier))


@closed_by
def test_a_removal_that_arrives_after_her_assignment_closed_shows_the_box_again(
    scene: BoxScene, closing: str
) -> None:
    answers = scene.answers
    medium = str(scene.media[0])
    deletion = BoxDeletion(
        reach=DeletionReach.ONE_FRAME,
        track=answers.track,
        from_frame=FrameRef(medium=scene.media[0], instant=None),
        stretch=None,
    )
    scene.world.service.delete_boxes(answers.holder, answers.sequence, deletion)
    (removal,) = _last_act(scene)
    hidden = [m for m, _ in scene.boxes_of(answers.track)]
    scene.world.arrive(*(record for record in _every_record(scene) if record != removal))
    _close_assignment(scene, closing)

    scene.world.arrive(removal)

    assert medium not in hidden
    assert medium in [m for m, _ in scene.boxes_of(answers.track)]
    assert scene.world.rows("SELECT 1 FROM bounding_box WHERE id = ?", str(removal.body["removed"]))
