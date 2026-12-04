"""Tests of the three rules of UC-02 V7.4 that give_stretch and join_tracks apply (D-440, D-442).

Her animal in the scene holds her boxes on three photos. Each test adds a second animal that she
boxes on chosen frames, then gives a stretch or joins the two, and reads the rows and records.
"""

import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.errors import FrameAlreadyBoxed
from pacha.shared_kernel.dtos import BehaviourSpanView, FrameRef, TrackStretch
from pacha.shared_kernel.enumerations import FieldProgress, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, MediaId, ModelId, PersonId, TrackId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.answers import accepted_value, given_value
from tests.support.boxes import BoxScene
from tests.support.take import Scene

# Each drawn case arranges a world of its own, so a few dozen cases keep the run short.
_CASES = settings(max_examples=20, deadline=None)
# One second into a clip, as the instant column keeps it in microseconds.
_SECOND = 1_000_000


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[BoxScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield BoxScene.boxed(world)


def _clip(scene: BoxScene) -> MediaId:
    """Add a clip after the three photos, so a frame can lie where her animal has no box."""
    clip = MediaId(uuid.uuid4())
    scene.world.media.orders[scene.answers.sequence] = (*scene.media, clip)
    return clip


def _at(clip: MediaId, seconds: int) -> FrameRef:
    return FrameRef(medium=clip, instant=dt.timedelta(seconds=seconds))


def _clip_frames(clip: MediaId) -> list[FrameRef]:
    return [_at(clip, seconds) for seconds in (1, 2, 3)]


def _photo(scene: BoxScene, position: int) -> FrameRef:
    return FrameRef(medium=scene.media[position], instant=None)


def _new_animal(scene: BoxScene, *frames: FrameRef) -> TrackId:
    """Box a new animal on the first frame, then box it on each other frame."""
    first, *others = frames
    scene.place(None, first.medium, first.instant)
    (track,) = [r.identifier for r in scene.world.outbox.appended[-1] if r.type == "Track"]
    for frame in others:
        scene.place(TrackId(track), frame.medium, frame.instant)
    return TrackId(track)


def _detector_box(scene: BoxScene, track: TrackId, frame: FrameRef) -> None:
    """Seed the detector's box on a frame of a track, which belongs to no answer of hers."""
    instant = None if frame.instant is None else frame.instant // dt.timedelta(microseconds=1)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.8, ?, ?, ?, ?)",
            (str(uuid.uuid4()), instant, str(frame.medium), str(uuid.uuid4()), str(track)),
        )


def _label_beside_hers(scene: BoxScene, track: TrackId) -> None:
    """Label her animal with the first plain value and a second animal with the other one."""
    answers = scene.answers
    for asked in (answers.listed, answers.number):
        answers.give_row(asked, track, answers.sequence)
    answers.record(
        answers.answer_tracks(
            {
                answers.track: (answers.chose(answers.values[0]), given_value(answers.number, "2")),
                track: (answers.chose(answers.values[1]), given_value(answers.number, "1")),
            }
        )
    )


def _labelled_detector_track(scene: BoxScene) -> TrackId:
    """Seed a detector's animal boxed on the first photo, which she labels without boxing it.

    Her answer needs no box of hers (UC-02 main.3), so she answers both animals of the sequence.
    """
    detected = scene.detected_track()
    _detector_box(scene, detected, _photo(scene, 0))
    _label_beside_hers(scene, detected)
    return detected


def _choose_type(scene: BoxScene, track: TrackId) -> str:
    """Give her type answer on a track the first observation type, and return that value.

    The batch of the scene does not ask «Tipo de observación», so record_sequence_answers
    refuses a value there; the test seeds the value that her answer keeps.
    """
    (value,) = scene.world.rows(
        "SELECT id FROM field_value WHERE field = ? ORDER BY position LIMIT 1",
        str(scene.type_field),
    )
    (her_answer,) = scene.type_answers_on(track)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
            (her_answer, str(value[0])),
        )
    return str(value[0])


def _last_act(scene: BoxScene) -> tuple[Record, ...]:
    return scene.world.outbox.appended[-1]


def _removed(scene: BoxScene) -> set[tuple[object, object]]:
    """Read what each removal of the last act removes: the record type and the identifier."""
    return {(r.body["removes"], r.body["removed"]) for r in _last_act(scene) if "removes" in r.body}


def _every_record(scene: BoxScene) -> list[Record]:
    return [record for act in scene.world.outbox.appended for record in act]


def _her_frames(scene: BoxScene, track: TrackId) -> list[tuple[str, object]]:
    """Read the frame of each of her boxes on a track that she still sees, in a fixed order."""
    rows = scene.world.rows(
        "SELECT b.medium, b.instant FROM bounding_box b JOIN answer a ON a.id = b.observation"
        " WHERE b.track = ? AND a.classified_by = ?"
        " AND b.id NOT IN (SELECT removed FROM removal_record) ORDER BY b.medium, b.instant",
        str(track),
        str(scene.answers.holder),
    )
    return [(str(medium), instant) for medium, instant in rows]


def _her_answers(scene: BoxScene, track: TrackId) -> list[tuple[str, str, str]]:
    """Read the field, kind and values of each of her answers on a track that she still sees."""
    rows = scene.world.rows(
        "SELECT f.field, a.answer_kind, (SELECT group_concat(field_value) FROM"
        " observation_values WHERE observation = a.id) FROM answer a"
        " JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
        " WHERE f.track = ? AND a.classified_by = ?"
        " AND a.id NOT IN (SELECT removed FROM removal_record) ORDER BY f.field",
        str(track),
        str(scene.answers.holder),
    )
    return [(str(field), str(kind), str(values)) for field, kind, values in rows]


def _give(scene: BoxScene, stretch: TrackStretch, receiving: TrackId | None) -> None:
    answers = scene.answers
    scene.world.service.give_stretch(answers.holder, answers.sequence, stretch, receiving)


def _join(scene: BoxScene, first: TrackId, second: TrackId) -> None:
    answers = scene.answers
    scene.world.service.join_tracks(answers.holder, answers.sequence, first, second)


def test_a_stretch_of_one_image_onto_a_frame_the_receiving_animal_boxes_is_refused(
    scene: BoxScene,
) -> None:
    other = _new_animal(scene, _photo(scene, 1))
    acts = len(scene.world.outbox.appended)
    before = database_digest(scene.world.own.connection)

    with pytest.raises(FrameAlreadyBoxed) as refused:
        _give(scene, scene.stretch(1, 1), other)

    assert refused.value.frames == (_photo(scene, 1),)
    assert len(scene.world.outbox.appended) == acts
    assert database_digest(scene.world.own.connection) == before


@pytest.mark.parametrize(
    ("boxed", "first", "last"),
    [(2, 0, 1), (0, 1, 2)],
    ids=["ends just before her box", "starts just after her box"],
)
def test_a_stretch_beside_the_receiving_animal_s_box_moves(
    scene: BoxScene, boxed: int, first: int, last: int
) -> None:
    other = _new_animal(scene, _photo(scene, boxed))

    _give(scene, scene.stretch(first, last), other)

    assert len(_her_frames(scene, other)) == len(scene.media)
    assert len(set(_her_frames(scene, other))) == len(scene.media)


def test_a_join_of_animals_on_disjoint_frames_moves_every_box(scene: BoxScene) -> None:
    other = _new_animal(scene, _at(_clip(scene), 1))

    _join(scene, other, scene.answers.track)

    assert len(_her_frames(scene, other)) == len(scene.media) + 1
    assert not _her_frames(scene, scene.answers.track)


def test_a_join_of_animals_that_share_one_frame_is_refused_and_names_it(scene: BoxScene) -> None:
    other = _new_animal(scene, _at(_clip(scene), 1), _photo(scene, 0))
    acts = len(scene.world.outbox.appended)
    before = database_digest(scene.world.own.connection)

    with pytest.raises(FrameAlreadyBoxed) as refused:
        _join(scene, other, scene.answers.track)

    assert refused.value.frames == (_photo(scene, 0),)
    assert len(scene.world.outbox.appended) == acts
    assert database_digest(scene.world.own.connection) == before


def test_a_proposal_s_box_on_the_frame_never_refuses_the_act(scene: BoxScene) -> None:
    """The detector's box on the clip belongs to no answer of hers, as a proposal's box does."""
    clip = _clip(scene)
    detected = scene.detected_track()
    _detector_box(scene, detected, _at(clip, 1))
    other = _new_animal(scene, _at(clip, 1))

    _join(scene, detected, other)

    assert _her_frames(scene, detected) == [(str(clip), _SECOND)]


def test_giving_every_box_of_a_drawn_track_ends_her_answer_and_the_track(scene: BoxScene) -> None:
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1), _at(clip, 2))
    (her_answer,) = scene.type_answers_on(drawn)

    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 2)), None)

    assert _removed(scene) == {("Answer", her_answer), ("Track", str(drawn))}
    assert not scene.type_answers_on(drawn)
    with pytest.raises(UnknownIdentifierError):
        _give(scene, scene.stretch(0, 0), drawn)


def test_an_ended_track_keeps_its_number_so_the_next_animal_takes_a_new_one(
    scene: BoxScene,
) -> None:
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1))
    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)
    scene.world.arrive(*_every_record(scene))

    _new_animal(scene, _at(clip, 2))

    numbers = [int(str(row[0])) for row in scene.world.rows("SELECT number FROM track")]
    assert sorted(numbers) == [1, 2, 3, 4]
    assert scene.world.rows("SELECT 1 FROM removal_record WHERE removed = ?", str(drawn)), (
        "the counted removal keeps hiding the track"
    )


def test_two_gives_that_empty_a_drawn_animal_before_either_arrives_end_it(
    scene: BoxScene,
) -> None:
    """The first move waits, so its box's earlier version stays in the file, hidden (D-370)."""
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1), _at(clip, 2))
    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)
    first_act = _removed(scene)

    _give(scene, TrackStretch(track=drawn, first=_at(clip, 2), last=_at(clip, 2)), None)

    assert not first_act
    assert ("Track", str(drawn)) in _removed(scene)


def test_no_box_lands_on_a_drawn_animal_that_a_give_ended(scene: BoxScene) -> None:
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1))
    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)
    acts = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        scene.place(drawn, clip, dt.timedelta(seconds=2))

    assert len(scene.world.outbox.appended) == acts


def test_no_stretch_leaves_a_drawn_animal_that_a_give_ended(scene: BoxScene) -> None:
    """An ended track is no animal of the sequence, so its stretch breaks P4 of give_stretch."""
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1))
    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)
    acts = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)

    assert len(scene.world.outbox.appended) == acts


def test_no_join_takes_a_drawn_animal_that_a_give_ended(scene: BoxScene) -> None:
    """A second click on the ended animal, before her screen refreshes, writes no second removal."""
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1))
    _give(scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), None)
    acts = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        _join(scene, scene.answers.track, drawn)

    assert len(scene.world.outbox.appended) == acts


def test_giving_every_box_of_a_detector_s_track_keeps_the_track(scene: BoxScene) -> None:
    clip = _clip(scene)
    detected = scene.detected_track()
    scene.place(detected, clip, dt.timedelta(seconds=1))
    (her_answer,) = scene.type_answers_on(detected)

    _give(scene, TrackStretch(track=detected, first=_at(clip, 1), last=_at(clip, 1)), None)

    removed = [r.body["removed"] for r in _last_act(scene) if "removes" in r.body]
    assert removed == [her_answer]
    assert not scene.world.rows("SELECT 1 FROM removal_record WHERE removed = ?", str(detected))


def test_giving_every_box_of_hers_from_a_drawn_track_that_keeps_another_box_keeps_the_track(
    scene: BoxScene,
) -> None:
    """The answers' scene seeds two boxes of no answer of hers on her drawn animal."""
    answers = scene.answers
    (her_answer,) = scene.type_answers_on(answers.track)

    _give(scene, scene.stretch(0, 2), None)

    assert _removed(scene) == {("Answer", her_answer)}
    (new_track,) = [r.identifier for r in _last_act(scene) if r.type == "Track"]
    _give(scene, scene.stretch(0, 0, TrackId(new_track)), answers.track)
    assert len(scene.boxes_of(answers.track)) == 1


def test_a_stretch_that_leaves_one_box_keeps_her_answer(scene: BoxScene) -> None:
    _give(scene, scene.stretch(1, 2), None)

    assert not [r for r in _last_act(scene) if r.type == "RemovalRecord"]
    assert scene.type_answers_on(scene.answers.track)


@pytest.mark.parametrize("receiver", ["a new animal", "her animal"])
def test_a_stretch_that_holds_none_of_her_boxes_keeps_her_label(
    scene: BoxScene, receiver: str
) -> None:
    detected = _labelled_detector_track(scene)
    label = _her_answers(scene, detected)
    photo = _photo(scene, 0)

    _give(
        scene,
        TrackStretch(track=detected, first=photo, last=photo),
        scene.answers.track if receiver == "her animal" else None,
    )

    assert not [r for r in _last_act(scene) if r.type == "RemovalRecord"]
    assert len(label) == 2
    assert _her_answers(scene, detected) == label


def test_a_join_passes_her_label_to_a_first_animal_that_she_left_unlabelled(
    scene: BoxScene,
) -> None:
    answers = scene.answers
    behaviour = answers.values[1]
    span = BehaviourSpanView(
        behaviour=str(behaviour), start=dt.timedelta(0), end=dt.timedelta(seconds=1)
    )
    answers.record(answers.answer(answers.chose(behaviour), spans=(span,)))
    label = [row for row in _her_answers(scene, answers.track) if row[0] != str(scene.type_field)]
    other = _new_animal(scene, _at(_clip(scene), 1))

    _join(scene, other, answers.track)

    passed = [row for row in _her_answers(scene, other) if row[0] != str(scene.type_field)]
    assert passed == label
    assert not _her_answers(scene, answers.track)
    spans = scene.world.rows(
        "SELECT s.value FROM behaviour_span s JOIN observation o ON o.id = s.observation"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.track = ?"
        " AND s.id NOT IN (SELECT removed FROM removal_record)",
        str(other),
    )
    assert spans == [(str(behaviour),)]
    fields = [str(r.body["field"]) for r in _last_act(scene) if r.type == "FieldOfASequence"]
    assert sorted(fields) == sorted((str(answers.listed), str(answers.number)))


def test_a_join_passes_her_flag_with_her_doubt(scene: BoxScene) -> None:
    answers = scene.answers
    answers.record(answers.answer(answers.flag("the tail hides the marks")))
    other = _new_animal(scene, _at(_clip(scene), 1))

    _join(scene, other, answers.track)

    flagged = scene.world.rows(
        "SELECT a.answer_kind, a.flagged, m.text FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
        " JOIN message m ON m.flagged_answer = a.id WHERE f.track = ? AND f.field = ?",
        str(other),
        str(answers.listed),
    )
    assert flagged == [("unknown", 1, "the tail hides the marks")]


def test_a_join_passes_the_model_of_a_value_that_she_accepted(scene: BoxScene) -> None:
    """UC-02 V5.4: the answer that passes to the joined animal still names its value's model."""
    answers = scene.answers
    model = ModelId(uuid.UUID(int=301))
    answers.record(answers.answer(accepted_value(answers.listed, str(answers.values[1]), model)))
    other = _new_animal(scene, _at(_clip(scene), 1))

    _join(scene, other, answers.track)

    (passed,) = [
        record
        for record in _last_act(scene)
        if record.type == "Answer" and record.body["field"] == str(answers.listed)
    ]
    assert passed.body["accepted_from"] == [str(model)]


def test_a_join_moves_the_boxes_to_her_passed_type_answer_on_an_animal_she_never_answered(
    scene: BoxScene,
) -> None:
    answers = scene.answers
    value = _choose_type(scene, answers.track)
    detected = scene.detected_track()

    _join(scene, detected, answers.track)

    (passed,) = scene.type_answers_on(detected)
    assert {answer for _, answer in scene.boxes_of(detected)} == {passed}
    assert len(scene.boxes_of(detected)) == len(scene.media)
    assert _her_answers(scene, detected) == [(str(scene.type_field), "value", value)]


def test_a_join_of_two_labelled_animals_keeps_the_first_animal_s_label(scene: BoxScene) -> None:
    answers = scene.answers
    other = _new_animal(scene, _at(_clip(scene), 1))
    _label_beside_hers(scene, other)
    label = _her_answers(scene, answers.track)

    _join(scene, answers.track, other)

    assert not [r for r in _last_act(scene) if r.type in {"Answer", "FieldOfASequence"}]
    assert _her_answers(scene, answers.track) == label
    assert str(answers.values[0]) in {values for _, _, values in label}
    assert not _her_answers(scene, other)


def test_a_join_passes_her_latest_answer_on_each_field(scene: BoxScene) -> None:
    """She answers again while her assignment is open, and the newer answer stands (D-419)."""
    answers = scene.answers
    answers.record(answers.answer(answers.chose(answers.values[0])))
    scene.world.clock.advance(dt.timedelta(seconds=5))
    answers.record(answers.answer(answers.chose(answers.values[1])))
    other = _new_animal(scene, _at(_clip(scene), 1))

    _join(scene, other, answers.track)

    passed = [r for r in _last_act(scene) if r.type == "Answer"]
    listed = [
        values for field, _, values in _her_answers(scene, other) if field == str(answers.listed)
    ]
    assert listed == [str(answers.values[1])]
    assert len(passed) == len(listed) + 1, "one answer on the list field and one on the number"


def test_a_join_of_two_unlabelled_animals_passes_nothing(scene: BoxScene) -> None:
    answers = scene.answers
    other = _new_animal(scene, _at(_clip(scene), 1))
    (her_answer,) = scene.type_answers_on(other)

    _join(scene, other, answers.track)

    assert not [r for r in _last_act(scene) if r.type in {"Answer", "FieldOfASequence"}]
    assert scene.type_answers_on(other) == [her_answer]
    assert {answer for _, answer in scene.boxes_of(other)} == {her_answer}


def _end_a_drawn_animal(scene: BoxScene, *, rows: bool = False) -> TrackId:
    """Box a new animal on the clip, give its only box to her animal and land every record.

    Args:
        scene: The scene.
        rows: Whether the new animal holds an open row of the list field, which nobody answers.

    Returns:
        The ended track.
    """
    clip = _clip(scene)
    drawn = _new_animal(scene, _at(clip, 1))
    if rows:
        scene.answers.give_row(scene.answers.listed, drawn, scene.answers.sequence)
    _give(
        scene, TrackStretch(track=drawn, first=_at(clip, 1), last=_at(clip, 1)), scene.answers.track
    )
    scene.world.arrive(*_every_record(scene))
    return drawn


def _second_annotator(scene: BoxScene) -> tuple[PersonId, AssignmentId]:
    """Let a second annotator take the batch; her screen shows the sequence she has not answered."""
    world = scene.world
    second = Scene(world).person("second annotator", Role.ANNOTATOR)
    world.service.take_batch(second, scene.answers.offer.batch)
    (taken,) = [r.identifier for r in world.outbox.appended[-1] if r.type == "BatchAssignment"]
    return second, AssignmentId(taken)


def test_the_screen_leaves_out_a_drawn_animal_that_a_give_ended(scene: BoxScene) -> None:
    drawn = _end_a_drawn_animal(scene)
    second, assignment = _second_annotator(scene)

    shown = scene.world.service.get_next_sequence(second, assignment)

    assert shown is not None
    assert [view.track for view in shown.tracks] == [scene.answers.track]
    assert scene.world.rows("SELECT 1 FROM track WHERE id = ?", str(drawn)), (
        "its row keeps the number"
    )


def test_the_rows_of_an_ended_animal_count_neither_in_the_field_s_progress_nor_in_her_standings(
    scene: BoxScene,
) -> None:
    """The list field is Final on her animal, and the ended animal's open row waits for nobody."""
    answers = scene.answers
    coordinator = Scene(scene.world)
    coordinator.finalise(answers.sequence, answers.listed)
    _end_a_drawn_animal(scene, rows=True)
    second, assignment = _second_annotator(scene)

    shown = scene.world.service.get_next_sequence(second, assignment)
    coordinator.finalise(answers.sequence, answers.number)

    assert shown is not None
    progress = {status.field: status.progress for status in shown.fields}
    assert progress == {answers.listed: FieldProgress.DONE, answers.number: FieldProgress.MISSING}
    assert scene.world.service.count_sequences_left(second, assignment) == 0


def test_a_row_that_names_no_track_keeps_its_field_open_and_the_sequence_in_her_standings(
    scene: BoxScene,
) -> None:
    """A field asked once per sequence names no track (A83), so no removal of a track hides it.

    The list field is Final on her animal and open on the ended animal, and its row that names
    no track still waits for an answer.
    """
    answers = scene.answers
    coordinator = Scene(scene.world)
    coordinator.finalise(answers.sequence, answers.listed)
    _end_a_drawn_animal(scene, rows=True)
    answers.give_row(answers.listed, None, answers.sequence)
    second, assignment = _second_annotator(scene)

    shown = scene.world.service.get_next_sequence(second, assignment)
    coordinator.finalise(answers.sequence, answers.number)

    assert shown is not None
    progress = {status.field: status.progress for status in shown.fields}
    assert progress == {
        answers.listed: FieldProgress.MISSING,
        answers.number: FieldProgress.MISSING,
    }
    assert scene.world.service.count_sequences_left(second, assignment) == 1


_ACTS = ("join hers into the other", "join the other into hers", "give hers", "give the other")


@_CASES
@given(
    boxed=st.sets(st.integers(min_value=0, max_value=5), min_size=1),
    act=st.sampled_from(_ACTS),
    ends=st.tuples(st.integers(min_value=0, max_value=5), st.integers(min_value=0, max_value=5)),
)
def test_an_accepted_act_leaves_one_box_of_hers_per_frame_and_a_refused_one_writes_nothing(
    boxed: set[int], act: str, ends: tuple[int, int]
) -> None:
    with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
        scene = BoxScene.boxed(world)
        frames = [*(_photo(scene, n) for n in range(3)), *_clip_frames(_clip(scene))]
        hers = scene.answers.track
        other = _new_animal(scene, *(frames[n] for n in sorted(boxed)))
        giver = hers if act in {"join hers into the other", "give hers"} else other
        taker = other if giver == hers else hers
        acts = len(world.outbox.appended)
        before = database_digest(world.own.connection)

        try:
            if act.startswith("join"):
                _join(scene, taker, giver)
            else:
                _give(
                    scene,
                    TrackStretch(track=giver, first=frames[ends[0]], last=frames[ends[1]]),
                    taker,
                )
        except FrameAlreadyBoxed:
            assert len(world.outbox.appended) == acts
            assert database_digest(world.own.connection) == before
            return

        for track in (hers, other):
            assert len(_her_frames(scene, track)) == len(set(_her_frames(scene, track)))
