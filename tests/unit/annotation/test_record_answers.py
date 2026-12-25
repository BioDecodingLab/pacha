"""The rules of an annotator's answers to a sequence, her set-aside work and her end of a batch.

Each test arranges a taken batch (tests/support/answers.py), acts once, and asserts on the rows
or the refusal; the world's folder goes with the test (UC-02).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import ANSWER_FLOOR_BYTES, READY_DOUBT, BatchAssignment
from pacha.annotation.errors import NoRoomForAnswers
from pacha.shared_kernel.dtos import (
    BehaviourSpanView,
    BoxDeletion,
    FrameRef,
    IndividualAnswer,
    SequenceAnswer,
    TrackAnswer,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    DeletionReach,
    FieldReaders,
    IndividualAnswerKind,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.answers import START, AnswerScene, given_value, unseen
from tests.support.boxes import BoxScene
from tests.support.records import sample_record

_NOT_IDENTIFIABLE: Final = IndividualAnswer(
    kind=IndividualAnswerKind.NOT_IDENTIFIABLE, individual=None, views=frozenset()
)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AnswerScene]:
    """Open a world with a batch that an annotator took, and close it after the test."""
    with PartitionWorld.open(tmp_path) as world:
        yield AnswerScene.take(world)


def _answers(scene: AnswerScene) -> list[tuple[object, ...]]:
    return scene.world.rows(
        "SELECT a.counted, a.not_counted_reason, o.arrived_at, a.id FROM answer a"
        " JOIN observation o ON o.id = a.id ORDER BY a.id"
    )


def _written(scene: AnswerScene) -> list[Record]:
    return [record for batch in scene.world.outbox.appended for record in batch]


@pytest.mark.parametrize(
    ("free", "refused"), [(ANSWER_FLOOR_BYTES - 1, True), (ANSWER_FLOOR_BYTES, False)]
)
def test_answers_need_500_mb_free(scene: AnswerScene, free: int, *, refused: bool) -> None:
    """Below 500 MB free the answer is refused and nothing is written (UC-10 E7, D-593)."""
    scene.world.store.free = free
    before = len(_written(scene))
    if refused:
        with pytest.raises(NoRoomForAnswers):
            scene.record()
        assert len(_written(scene)) == before
    else:
        scene.record()
        assert len(_answers(scene)) == 2


def test_a_flag_without_words_takes_the_ready_doubt(scene: AnswerScene) -> None:
    """A flag whose annotator writes nothing carries the ready text (UC-02 V2.1)."""
    scene.record(scene.answer(scene.flag(None)))
    assert scene.world.rows("SELECT text FROM message") == [(READY_DOUBT,)]


def test_the_doubt_of_a_first_answer_names_the_field_whose_readers_may_read_it(
    scene: AnswerScene,
) -> None:
    # The outbox files the doubt before any file holds the conversation that it starts (D-955).
    scene.record(scene.answer(scene.flag("una sombra")))

    written = [record for act in scene.world.outbox.appended for record in act]
    (doubt,) = [record for record in written if record.type == "Message"]
    conversation = doubt.body["field_of_a_sequence"]
    fields = [
        record.body["field"]
        for record in written
        if record.type == "Answer" and record.body["field_of_a_sequence"] == conversation
    ]
    assert [doubt.body["field"]] == fields == [str(scene.listed)]


@pytest.mark.parametrize(
    "broken",
    ["two values on a field of one", "a doubt on a value", "another sequence", "a value missing"],
)
def test_an_answer_the_screen_never_offers_is_refused(scene: AnswerScene, broken: str) -> None:
    """An answer that breaks P4 is refused as an input error, and nothing is written."""
    chosen = scene.chose(scene.values[0])
    answer = {
        "two values on a field of one": scene.answer(chosen, scene.chose(scene.values[1])),
        "a doubt on a value": scene.answer(chosen.model_copy(update={"doubt": "quizá"})),
        "another sequence": scene.answer().model_copy(
            update={"sequence": SequenceId(uuid.uuid4())}
        ),
        "a value missing": scene.answer(chosen.model_copy(update={"value": None})),
    }[broken]
    if broken == "two values on a field of one":
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET several_values = 0")
    before = len(_written(scene))
    with pytest.raises(InvalidInputError):
        scene.record(answer)
    assert len(_written(scene)) == before


def test_a_value_of_no_list_is_refused(scene: AnswerScene) -> None:
    """A value that the field does not list breaks P4 (UC-02 main.3)."""
    with pytest.raises(UnknownIdentifierError):
        scene.record(scene.answer(scene.chose(FieldValueId(uuid.uuid4()))))


def test_a_span_needs_the_answer_that_names_its_behaviour(scene: AnswerScene) -> None:
    """A behaviour span belongs to the answer that names its behaviour (UC-02 V13.1)."""
    marked = BehaviourSpanView(
        behaviour=str(scene.values[1]), start=dt.timedelta(0), end=dt.timedelta(seconds=1)
    )
    with pytest.raises(InvalidInputError):
        scene.record(scene.answer(spans=(marked,)))


@pytest.mark.parametrize(("term", "marked"), [("human", True), ("vehicle", True), (None, False)])
def test_a_person_or_a_vehicle_marks_the_media_of_its_track(
    scene: AnswerScene, term: str | None, *, marked: bool
) -> None:
    """A value whose Camtrap DP term is a person or a vehicle marks the media not public (D-966).

    Q22 of the contract writes one mark per medium on which the track has a box (UC-02 V8.3).
    """
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_value SET camtrap_term = ? WHERE id = ?", (term, str(scene.person))
        )
    scene.record(scene.answer(scene.chose(scene.person)))
    marks = {r.body["medium"] for r in _written(scene) if r.type == "NotPublicMark"}
    assert marks == ({str(medium) for medium in scene.media} if marked else set())


@pytest.mark.parametrize("act", ["give_stretch", "delete_boxes"])
def test_a_photo_whose_box_left_her_track_stays_public(tmp_path: Path, act: str) -> None:
    """A waiting move or removal hides her box, so its photo gets no not-public mark (D-966).

    She boxes her animal on three photos, then gives the third photo's box to a new animal or
    deletes it. That act still waits for its arrival when she saves her animal as a person, so
    Q22 and Q23 mark only the two photos that still show the person (UC-02 V8.3).
    """
    with PartitionWorld.open(tmp_path) as world:
        boxed = BoxScene.boxed(world)
        answers = boxed.answers
        if act == "give_stretch":
            world.service.give_stretch(answers.holder, answers.sequence, boxed.stretch(2, 2), None)
        else:
            deletion = BoxDeletion(
                reach=DeletionReach.ONE_FRAME,
                track=answers.track,
                from_frame=FrameRef(medium=boxed.media[2], instant=None),
                stretch=None,
            )
            world.service.delete_boxes(answers.holder, answers.sequence, deletion)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_value SET camtrap_term = 'human' WHERE id = ?", (str(answers.person),)
            )
        before = len(_written(answers))

        answers.record(answers.answer(answers.chose(answers.person)))

        saved = _written(answers)[before:]
        marks = {r.body["medium"] for r in saved if r.type == "NotPublicMark"}
        assert marks == {str(boxed.media[0]), str(boxed.media[1])}


def test_a_field_kept_from_her_roles_needs_no_answer_from_her(scene: AnswerScene) -> None:
    """She saves a sequence without the field that a coordinator restricted (UC-02 E15.1).

    A field kept to the coordinators leaves her screen, so X5 does not demand it (UC-43 V5).
    """
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?",
            (FieldReaders.COORDINATORS_ONLY.value, str(scene.listed)),
        )
    given = scene.answer()
    track = given.track_answers[0]
    number_alone = track.model_copy(update={"field_answers": track.field_answers[-1:]})
    scene.record(given.model_copy(update={"track_answers": (number_alone,)}))
    assert scene.world.rows(
        "SELECT f.field FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    ) == [(str(scene.number),)]


def test_a_blank_waits_for_its_task(scene: AnswerScene) -> None:
    """A blank answer comes with the task of tracks and boxes, so it is refused, not lost."""
    with pytest.raises(NotImplementedError):
        scene.record(scene.answer().model_copy(update={"blank": True}))


def test_an_answer_on_an_individual_waits_for_its_task_and_nothing_is_written(
    scene: AnswerScene,
) -> None:
    """A track that names an individual is refused, so her answer is never lost (UC-02 V15.2).

    The answer leaves the number field blank too, as a screen would that sends the individual
    apart from the fields. The refusal says what waits, and X5 does not blame the blank field.
    """
    (track,) = scene.answer(number=None).track_answers
    named = track.model_copy(update={"individual": _NOT_IDENTIFIABLE})
    before = _written(scene)

    with pytest.raises(NotImplementedError, match="individual"):
        scene.record(scene.answer().model_copy(update={"track_answers": (named,)}))

    assert _written(scene) == before


@pytest.mark.parametrize("named", [0, 1], ids=["the first track", "the last track"])
def test_an_individual_on_one_track_of_two_is_refused_and_nothing_is_written(
    scene: AnswerScene, named: int
) -> None:
    """One track that names an individual refuses the whole save, wherever it stands (UC-02 V15.2).

    Her answers on the other track are complete, so a save that wrote them would lose the
    individual alone, and nothing on her screen would tell her.
    """
    chosen = (scene.chose(scene.values[0]), given_value(scene.number, "1"))
    answer = scene.answer_tracks({scene.track: chosen, scene.add_track(): chosen})
    tracks = list(answer.track_answers)
    tracks[named] = tracks[named].model_copy(update={"individual": _NOT_IDENTIFIABLE})
    before = _written(scene)

    with pytest.raises(NotImplementedError, match="individual"):
        scene.record(answer.model_copy(update={"track_answers": tuple(tracks)}))

    assert _written(scene) == before


def test_the_assignment_opens_once(scene: AnswerScene) -> None:
    """Only her first work on the assignment writes its opening (Q25, its guard)."""
    scene.record()
    scene.record()
    changes = [r for r in _written(scene) if r.superseded_record is not None]
    assert len(changes) == 1


def test_an_answer_counts_when_it_arrives_while_the_assignment_is_open(scene: AnswerScene) -> None:
    """An answer waits, not counted, until it arrives while her assignment is open (UC-02 E4.1)."""
    scene.record()
    assert {row[0] for row in _answers(scene)} == {0}
    scene.world.arrive(*_written(scene))
    assert {(row[0], row[1]) for row in _answers(scene)} == {(1, None)}


@pytest.mark.parametrize(
    "closing",
    [
        "UPDATE assignment SET state = 'Handed back'",
        "UPDATE batch SET state = 'Cancelled'",
    ],
    ids=["hand-back", "batch cancelled"],
)
def test_an_answer_arriving_after_a_closing_does_not_count(
    scene: AnswerScene, closing: str
) -> None:
    """An answer that reaches the cloud after a hand-back or a cancellation stays, not counted.

    The hand-back closes her assignment (D-903, UC-02 E13.1), and the cancellation closes its
    batch (UC-02 E9.1). Her take arrives first, so the closing alone refuses the answers.
    """
    taken = _written(scene)
    scene.world.arrive(*taken)
    scene.record()
    with scene.world.own.transaction() as connection:
        connection.execute(closing)
    scene.world.arrive(*_written(scene)[len(taken) :])
    assert {(row[0], row[1]) for row in _answers(scene)} == {(0, "assignment closed")}


def test_a_later_closing_keeps_an_arrived_verdict(scene: AnswerScene) -> None:
    """Each arrival is judged once, so a second handing after a closing keeps it counted."""
    scene.record()
    scene.world.arrive(*_written(scene))
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE assignment SET state = 'Handed back'")
    scene.world.arrive(*[r for r in _written(scene) if r.type == "Answer"])
    assert {row[0] for row in _answers(scene)} == {1}


def test_a_refused_answer_stays_in_the_history(scene: AnswerScene) -> None:
    """An answer that the arrival check refuses stays, not counted (D-370)."""
    scene.record()
    scene.world.arrive(*_written(scene), verdict=Verdict.NOT_COUNTED)
    rows = _answers(scene)
    assert len(rows) == 2
    assert all(row[0] == 0 and row[2] is not None for row in rows)


# The rows of every table that the answer's handlers write, in one fixed statement.
_ANSWER_ROWS = (
    "SELECT (SELECT COUNT(*) FROM observation) + (SELECT COUNT(*) FROM answer)"
    " + (SELECT COUNT(*) FROM observation_values) + (SELECT COUNT(*) FROM message)"
    " + (SELECT COUNT(*) FROM behaviour_span) + (SELECT COUNT(*) FROM not_public_mark)"
)


@pytest.mark.parametrize(
    "record_type", ["Answer", "Message", "BehaviourSpan", "NotPublicMark", "BatchAssignment"]
)
def test_a_body_without_its_keys_changes_no_row_and_holds_back_no_record(
    scene: AnswerScene, record_type: str
) -> None:
    """A body that its handler cannot read changes nothing, and the next records still count.

    The arrival check reads a record's signature and its author's right, not its body (D-370).
    """
    # A change of an assignment supersedes its take; a take goes to the take's own handler.
    superseded = sample_record().identifier if record_type == "BatchAssignment" else None
    unreadable = sample_record(record_type=record_type).model_copy(
        update={"superseded_record": superseded}
    )
    assignment = "SELECT state, opened_at, completed_at FROM assignment"
    before = scene.world.rows(assignment)

    scene.world.arrive(unreadable)

    assert scene.world.rows(_ANSWER_ROWS) == [(0,)]
    assert scene.world.rows(assignment) == before
    scene.record()
    scene.world.arrive(*_written(scene))
    assert {(row[0], row[1]) for row in _answers(scene)} == {(1, None)}


def test_a_doubt_that_arrives_first_still_flags_its_answer(tmp_path: Path) -> None:
    """The flag follows the doubt whichever record a computer receives first (D-1091)."""
    with PartitionWorld.open(tmp_path / "author") as author:
        scene = AnswerScene.take(author)
        scene.record(scene.answer(scene.flag("quizá")))
        records = _written(scene)
    with PartitionWorld.open(tmp_path / "other") as other:
        again = AnswerScene.take(other)
        doubt = next(r for r in records if r.type == "Message")
        answer = next(
            r for r in records if r.type == "Answer" and r.body["answer_kind"] == "unknown"
        )
        other.arrive(doubt, answer)
        assert other.rows("SELECT flagged FROM answer WHERE id = ?", str(answer.identifier)) == [
            (1,)
        ]
        assert again.holder != scene.holder


def test_set_aside_keeps_her_work_and_opens_the_assignment(scene: AnswerScene) -> None:
    """Her partial work stays on the computer, and nothing of it is an answer (UC-02 V11.2)."""
    partial = scene.answer(number=None)
    scene.world.service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)
    assert scene.world.work.kept == [(scene.holder, scene.sequence, partial)]
    assert _answers(scene) == []
    assert scene.world.rows("SELECT state FROM assignment") == [("Being worked",)]


def test_a_refused_opening_takes_back_its_moment(scene: AnswerScene) -> None:
    """An opening that the arrival check refuses leaves the assignment Issued (D-370, D-235)."""
    scene.record()
    opening = next(r for r in _written(scene) if r.superseded_record is not None)
    scene.world.arrive(opening, verdict=Verdict.NOT_COUNTED)
    assert scene.world.rows("SELECT state, opened_at FROM assignment") == [("Issued", None)]


def test_a_refused_end_takes_back_its_moment(scene: AnswerScene) -> None:
    """A completion that the arrival check refuses leaves the assignment Being worked."""
    scene.record()
    scene.world.service.end_batch(scene.holder, scene.assignment)
    assert scene.world.rows("SELECT state FROM assignment") == [("Complete",)]
    completion = _written(scene)[-1]
    scene.world.arrive(*_written(scene)[:-1])
    scene.world.arrive(completion, verdict=Verdict.NOT_COUNTED)
    assert scene.world.rows("SELECT state, completed_at FROM assignment") == [
        ("Being worked", None)
    ]


_FIELDS = [ObservationFieldId(uuid.UUID(int=n)) for n in range(1, 5)]
_TRACKS = [TrackId(uuid.UUID(int=10 + n)) for n in range(3)]


def _assignment(asked: frozenset[ObservationFieldId]) -> BatchAssignment:
    taken = BatchAssignment(
        AssignmentId(uuid.UUID(int=99)),
        PersonId(uuid.UUID(int=1)),
        PersonId(uuid.UUID(int=1)),
        START,
        kind=AssignmentKind.ANNOTATION,
        batch=BatchId(uuid.UUID(int=98)),
        covered_sequences=frozenset({SequenceId(uuid.UUID(int=97))}),
    )
    taken.asked_fields = dict.fromkeys(asked, FieldReaders.EVERY_MEMBER)
    return taken


def _given(answered: dict[TrackId, frozenset[ObservationFieldId]]) -> SequenceAnswer:
    return SequenceAnswer(
        sequence=SequenceId(uuid.UUID(int=97)),
        track_answers=tuple(
            TrackAnswer(
                track=track,
                field_answers=tuple(unseen(f) for f in sorted(fields, key=str)),
                behaviour_spans=(),
            )
            for track, fields in answered.items()
        ),
        blank=False,
        marked_camera_setup=False,
        raised_counts=(),
        comment=None,
        time_on_screen=dt.timedelta(seconds=1),
        second_look_confirmed=False,
    )


_SUBSETS = st.frozensets(st.sampled_from(_FIELDS))


@given(asked=_SUBSETS, answered=st.dictionaries(st.sampled_from(_TRACKS), _SUBSETS, max_size=3))
def test_the_asked_field_rules_hold_for_any_answer(
    asked: frozenset[ObservationFieldId], answered: dict[TrackId, frozenset[ObservationFieldId]]
) -> None:
    """X3 fires when a field is not asked, and X5 when a track misses an asked field (UC-02)."""
    taken = _assignment(asked)
    answer = _given(answered)
    assert taken.asks_every_field_of(answer, frozenset({Role.ANNOTATOR})) == all(
        fields <= asked for fields in answered.values()
    )
    assert taken.leaves_asked_field_blank(answer, frozenset({Role.ANNOTATOR})) == any(
        not asked <= fields for fields in answered.values()
    )


@pytest.mark.parametrize(("role", "asked"), [(Role.ANNOTATOR, False), (Role.COORDINATOR, True)])
def test_a_field_kept_to_coordinators_is_asked_of_them_alone(role: Role, *, asked: bool) -> None:
    """X3 and X5 read the field's readers alike, so the field is asked of a role or not at all.

    An annotator may neither answer the field nor owe it an answer; a coordinator may and must
    (UC-02 E15, UC-43 V5).
    """
    taken = _assignment(frozenset({_FIELDS[0]}))
    taken.asked_fields = {_FIELDS[0]: FieldReaders.COORDINATORS_ONLY}
    given = _given({_TRACKS[0]: frozenset({_FIELDS[0]})})
    left_out = _given({_TRACKS[0]: frozenset()})
    assert taken.asks_every_field_of(given, frozenset({role})) is asked
    assert taken.leaves_asked_field_blank(left_out, frozenset({role})) is asked
