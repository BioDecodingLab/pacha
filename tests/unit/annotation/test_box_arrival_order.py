"""Tests that the rows of a box act do not depend on the order in which its records arrive.

Every record of one act shares one time, so their identifiers sort at random inside their file,
and the bus hands them in that order (D-1091). Each test makes the act on a computer that holds
it back, as another computer writes it, and lands its records in an order that Hypothesis draws
or as one file with one stamp. The rows must then be those of the act, on every computer and
after a rebuild (C52 of D-1079).
"""

import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import BoxDeletion
from pacha.shared_kernel.enumerations import DeletionReach
from pacha.shared_kernel.identifiers import TrackId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.boxes import BoxScene

# Each drawn order arranges a world of its own, so a few dozen orders keep the run short; an
# act of four records has 24 orders, and the nightly profile draws more.
_ORDERS = settings(max_examples=24)

type Act = Callable[[BoxScene], object]
type Land = Callable[[PartitionWorld, list[Record]], None]


@contextmanager
def _scene() -> Iterator[BoxScene]:
    # Hypothesis runs the test body once per order, and pytest's tmp_path serves one call only.
    with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
        scene = BoxScene.boxed(world)
        # The take and her first boxes arrive before the act, as their files left first, so
        # no record of theirs still waits when the act lands.
        world.arrive(*(record for act in world.outbox.appended for record in act))
        yield scene


def _held(scene: BoxScene, act: Act) -> list[Record]:
    with scene.world.outbox.held() as records:
        act(scene)
    return list(records)


def _drawn(order: st.DataObject) -> Land:
    def land(world: PartitionWorld, records: list[Record]) -> None:
        world.arrive(*order.draw(st.permutations(records)))

    return land


def _one_file(world: PartitionWorld, records: list[Record]) -> None:
    world.arrive_in_one_file(*records)


def _new_track(records: list[Record]) -> TrackId:
    (track,) = [r.identifier for r in records if r.type == "Track"]
    return TrackId(track)


def _answer_of(records: list[Record]) -> str:
    (answer,) = [str(r.identifier) for r in records if r.type == "Answer"]
    return answer


def _new_animal_keeps_its_box(land: Land) -> None:
    with _scene() as scene:
        medium = scene.media[1]
        records = _held(scene, lambda s: s.place(None, medium))

        land(scene.world, records)

        track = _new_track(records)
        answer = _answer_of(records)
        assert scene.boxes_of(track) == [(str(medium), answer)]
        assert scene.type_answers_on(track) == [answer]


def _stretch_reaches_the_new_animal(land: Land) -> None:
    with _scene() as scene:
        answers = scene.answers
        stretch = scene.stretch(1, 2)
        records = _held(
            scene,
            lambda s: s.world.service.give_stretch(answers.holder, answers.sequence, stretch, None),
        )

        land(scene.world, records)

        track = _new_track(records)
        answer = _answer_of(records)
        assert scene.boxes_of(track) == sorted((str(m), answer) for m in scene.media[1:])
        assert [m for m, _ in scene.boxes_of(answers.track)] == [str(scene.media[0])]


def _joined_boxes_reach_the_first_track(land: Land) -> None:
    with _scene() as scene:
        answers = scene.answers
        first = scene.detected_track()
        records = _held(
            scene,
            lambda s: s.world.service.join_tracks(
                answers.holder, answers.sequence, first, answers.track
            ),
        )

        land(scene.world, records)

        answer = _answer_of(records)
        assert scene.boxes_of(first) == sorted((str(m), answer) for m in scene.media)
        assert not scene.boxes_of(answers.track)


def _whole_animal_leaves_nothing(land: Land) -> None:
    with _scene() as scene:
        answers = scene.answers
        (answer,) = scene.type_answers_on(answers.track)
        span = scene.give_span(answers.track)
        world = scene.world
        before = {str(row[0]) for row in world.rows("SELECT id FROM removal_record")}
        deletion = BoxDeletion(
            reach=DeletionReach.WHOLE_ANIMAL, track=answers.track, from_frame=None, stretch=None
        )
        records = _held(
            scene,
            lambda s: s.world.service.delete_boxes(answers.holder, answers.sequence, deletion),
        )

        land(world, records)

        assert not world.rows("SELECT 1 FROM bounding_box WHERE observation = ?", answer)
        assert not world.rows("SELECT 1 FROM answer WHERE id = ?", answer)
        assert not world.rows("SELECT 1 FROM behaviour_span WHERE id = ?", span)
        kept = {str(row[0]) for row in world.rows("SELECT id FROM removal_record")}
        assert kept == before | {str(record.identifier) for record in records}


@_ORDERS
@given(order=st.data())
def test_a_new_animal_keeps_its_box_in_any_order_of_the_act(order: st.DataObject) -> None:
    _new_animal_keeps_its_box(_drawn(order))


@_ORDERS
@given(order=st.data())
def test_a_stretch_given_to_a_new_animal_stays_there_in_any_order(order: st.DataObject) -> None:
    _stretch_reaches_the_new_animal(_drawn(order))


@_ORDERS
@given(order=st.data())
def test_joined_boxes_stay_on_the_first_track_in_any_order(order: st.DataObject) -> None:
    _joined_boxes_reach_the_first_track(_drawn(order))


@_ORDERS
@given(order=st.data())
def test_deleting_the_whole_animal_leaves_no_row_in_any_order(order: st.DataObject) -> None:
    _whole_animal_leaves_nothing(_drawn(order))


def test_a_new_animal_keeps_its_box_when_the_act_lands_as_one_file() -> None:
    _new_animal_keeps_its_box(_one_file)


def test_a_stretch_given_to_a_new_animal_stays_there_when_the_act_lands_as_one_file() -> None:
    _stretch_reaches_the_new_animal(_one_file)


def test_joined_boxes_stay_on_the_first_track_when_the_act_lands_as_one_file() -> None:
    _joined_boxes_reach_the_first_track(_one_file)


def test_deleting_the_whole_animal_leaves_no_row_when_the_act_lands_as_one_file() -> None:
    _whole_animal_leaves_nothing(_one_file)
