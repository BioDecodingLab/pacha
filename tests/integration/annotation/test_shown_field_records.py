"""Integration tests of the records that show the answers of a field on purpose (UC-52, D-1018).

Each test runs the real subscriber over Annotation's SQLite file, with the records that the
service wrote to the outbox on disk and the records that another computer wrote. The tests read
the rows in any order of arrival, because every computer must derive the same rows from the same
records (C52 of D-1079, D-1091).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.box_records import FieldOfASequenceHandler, handle_track_removal
from pacha.annotation.domain import FieldOfASequence, RemovalRecord
from pacha.annotation.shown_records import ShownFieldHandler, set_locks
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import KEY, PartitionWorld
from tests.support.bus import arrival
from tests.support.shown_fields import ShownScene
from tests.support.take import Scene

_MINUTE = dt.timedelta(minutes=1)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ShownScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield ShownScene.found(world)


@pytest.fixture
def answering(tmp_path: Path) -> Iterator[ShownScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield ShownScene.found(world, answering=True)


def _handle_shown(scene: ShownScene, record: Record) -> None:
    with scene.world.own.transaction():
        ShownFieldHandler(scene.world.own).handle(record, None)


def _handle_field(scene: ShownScene, record: Record) -> None:
    with scene.world.own.transaction():
        FieldOfASequenceHandler(scene.world.own).handle(record, None)


def _field_record(
    scene: ShownScene, field: FieldOfASequenceId, track: TrackId | None = None
) -> Record:
    return Record(
        identifier=RecordId(field),
        type=FieldOfASequence.record_type,
        version=1,
        author=scene.coordinator,
        key=KEY,
        time=scene.world.clock.now(),
        superseded_record=None,
        body={
            "sequence": str(scene.sequence),
            "field": str(scene.listed),
            "track": None if track is None else str(track),
        },
    )


def _her_marks(scene: ShownScene) -> dict[str, tuple[object, ...]]:
    # Her answer on each field of the sequence: its locked mark and its not-blind mark.
    rows = scene.world.rows(
        "SELECT o.field_of_a_sequence, a.locked, a.not_blind FROM answer a"
        " JOIN observation o ON o.id = a.id WHERE a.classified_by = ?",
        str(scene.coordinator),
    )
    return {str(row[0]): (row[1], row[2]) for row in rows}


def test_a_waiting_shown_field_shows_at_once_and_keeps_its_rows_when_its_record_counts(
    scene: ShownScene,
) -> None:
    scene.world.service.open_field_answers(scene.coordinator, {scene.listed_field})
    waiting = scene.shown_by(scene.listed_field)
    records = [record for batch in scene.world.outbox.appended for record in batch][-1:]

    scene.world.arrive(*records)

    assert waiting == {str(scene.coordinator)}
    assert scene.shown_by(scene.listed_field) == waiting
    assert len(scene.shown_rows(scene.listed_field)) == 1


def test_a_shown_field_whose_record_does_not_count_leaves_no_row_and_no_person(
    scene: ShownScene,
) -> None:
    scene.world.service.open_field_answers(scene.coordinator, {scene.listed_field})
    records = [record for batch in scene.world.outbox.appended for record in batch][-1:]

    scene.world.arrive(*records, verdict=Verdict.NOT_COUNTED)

    assert scene.shown_rows(scene.listed_field) == []
    assert scene.shown_by(scene.listed_field) == set()


def test_a_second_handing_of_a_shown_field_changes_nothing(scene: ShownScene) -> None:
    record = scene.shown_record(scene.listed_field, scene.world.clock.now())
    _handle_shown(scene, record)
    once = database_digest(scene.world.own.connection)

    _handle_shown(scene, record)

    assert database_digest(scene.world.own.connection) == once
    assert len(scene.shown_rows(scene.listed_field)) == 1


def test_a_body_without_its_keys_changes_no_row(scene: ShownScene) -> None:
    record = scene.shown_record(scene.listed_field, scene.world.clock.now())
    broken = record.model_copy(update={"body": {"shown_at": record.body["shown_at"]}})
    before = database_digest(scene.world.own.connection)

    _handle_shown(scene, broken)

    assert database_digest(scene.world.own.connection) == before


def test_the_person_of_a_shown_field_is_the_author_of_its_record(scene: ShownScene) -> None:
    stranger = PersonId(uuid.uuid4())
    record = scene.shown_record(scene.listed_field, scene.world.clock.now(), author=stranger)

    _handle_shown(scene, record)

    assert scene.shown_by(scene.listed_field) == {str(stranger)}


def test_a_shown_field_that_arrives_before_its_field_leaves_its_person_on_the_field_when_it_comes(
    scene: ShownScene,
) -> None:
    later = FieldOfASequenceId(new_record_id(scene.world.clock.now()))
    _handle_shown(scene, scene.shown_record(later, scene.world.clock.now()))

    _handle_field(scene, _field_record(scene, later))

    (row,) = scene.world.rows("SELECT shown_by FROM field_of_a_sequence WHERE id = ?", str(later))
    assert row[0] == f'["{scene.coordinator}"]'


@pytest.mark.parametrize("order", ["her answer first", "the shown field first"])
def test_her_answer_after_she_showed_the_sequence_is_closed_and_not_blind_in_either_order(
    answering: ShownScene, order: str
) -> None:
    shown_at = answering.world.clock.now() + _MINUTE
    shown = answering.shown_record(answering.listed_field, shown_at, closes_answers=True)
    answering.world.clock.advance(2 * _MINUTE)
    if order == "the shown field first":
        answering.world.arrive(shown)

    answering.answer_as_herself(answering.votes.answers.values[0])
    if order == "her answer first":
        answering.world.arrive(shown)

    assert _her_marks(answering) == {
        str(answering.listed_field): (1, 1),
        str(answering.count_field): (1, 0),
    }


def test_her_answer_before_she_showed_the_field_stays_blind_whenever_the_record_arrives(
    answering: ShownScene,
) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])
    shown_at = answering.world.clock.now() + _MINUTE

    answering.world.arrive(answering.shown_record(answering.listed_field, shown_at))

    assert set(_her_marks(answering).values()) == {(0, 0)}


def test_showing_a_sequence_leaves_her_answers_on_another_sequence_open(
    answering: ShownScene,
) -> None:
    elsewhere = SequenceId(uuid.uuid4())
    answering.world.give_field_of_a_sequence(elsewhere, answering.listed)
    kept = Scene(answering.world).seed_answer(answering.coordinator, elsewhere, answering.listed)

    answering.world.arrive(
        answering.shown_record(
            answering.listed_field, answering.world.clock.now(), closes_answers=True
        )
    )

    (row,) = answering.world.rows("SELECT locked FROM answer WHERE id = ?", kept)
    assert row[0] == 0


def test_the_shown_fields_come_back_after_a_replay_of_the_records(scene: ShownScene) -> None:
    other = scene.world.people.give(PersonId(uuid.uuid4()))
    now = scene.world.clock.now()
    records = [
        scene.shown_record(scene.listed_field, now),
        scene.shown_record(scene.listed_field, now, author=other),
        scene.shown_record(scene.count_field, now),
    ]

    # The record with the earliest stamp lands last, so the subscriber clears the rows that the
    # handlers derive and replays every record that arrived (D-1091).
    scene.world.receive(records, [2, 1, 0])

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator), str(other)}
    assert scene.shown_by(scene.count_field) == {str(scene.coordinator)}
    assert len(scene.shown_rows(scene.listed_field)) == 2


@pytest.mark.parametrize("order", ["her answer first", "the shown field first"])
def test_her_answer_at_the_very_moment_of_the_shown_field_stays_blind_in_either_order(
    answering: ShownScene, order: str
) -> None:
    shown = answering.shown_record(answering.listed_field, answering.world.clock.now())
    if order == "the shown field first":
        answering.world.arrive(shown)

    answering.answer_as_herself(answering.votes.answers.values[0])
    if order == "her answer first":
        answering.world.arrive(shown)

    assert set(_her_marks(answering).values()) == {(0, 0)}


def test_two_records_of_one_coordinator_on_one_field_give_two_rows_and_her_name_once(
    scene: ShownScene,
) -> None:
    now = scene.world.clock.now()
    scene.world.arrive(
        scene.shown_record(scene.listed_field, now),
        scene.shown_record(scene.listed_field, now + _MINUTE),
    )

    (row,) = scene.world.rows(
        "SELECT shown_by FROM field_of_a_sequence WHERE id = ?", str(scene.listed_field)
    )
    assert len(scene.shown_rows(scene.listed_field)) == 2
    assert row[0] == f'["{scene.coordinator}"]'


def test_the_people_of_a_field_are_kept_in_sorted_order_whichever_record_comes_first(
    scene: ShownScene,
) -> None:
    people = sorted(scene.world.people.give(PersonId(uuid.uuid4())) for _ in range(3))
    now = scene.world.clock.now()
    records = [
        scene.shown_record(scene.listed_field, now, author=each) for each in reversed(people)
    ]

    scene.world.arrive(*records)

    (row,) = scene.world.rows(
        "SELECT shown_by FROM field_of_a_sequence WHERE id = ?", str(scene.listed_field)
    )
    assert row[0] == "[" + ",".join(f'"{each}"' for each in sorted(map(str, people))) + "]"


def test_a_replay_clears_a_shown_field_that_no_record_gives(scene: ShownScene) -> None:
    now = scene.world.clock.now()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO shown_field (id, shown_at, field_of_a_sequence, person, sequence,"
            " closes_answers) VALUES (?, ?, ?, ?, ?, 0)",
            (
                str(uuid.uuid4()),
                "2030-01-07T09:30:00.000000+00:00",
                str(scene.listed_field),
                str(uuid.uuid4()),
                str(scene.sequence),
            ),
        )
    records = [
        scene.shown_record(scene.count_field, now),
        scene.shown_record(scene.count_field, now),
    ]

    scene.world.receive(records, [1, 0])

    assert scene.shown_rows(scene.listed_field) == []
    assert len(scene.shown_rows(scene.count_field)) == 2


def test_a_refused_shown_sequence_opens_her_answers_again(answering: ShownScene) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])
    answering.world.service.open_sequence_answers(answering.coordinator, answering.sequence)
    waiting = answering.answer_flags(answering.her)

    answering.votes.arrive(answering.written_shown(), Verdict.NOT_COUNTED)

    # A computer that receives the refused record never marks her answers, and this one agrees.
    assert (waiting, answering.answer_flags(answering.her)) == (
        [(1, 0), (1, 0)],
        [(0, 0), (0, 0)],
    )


def test_a_refused_shown_field_makes_her_later_answer_blind_again(
    answering: ShownScene,
) -> None:
    answering.world.service.open_sequence_answers(answering.coordinator, answering.sequence)
    shown = answering.written_shown()
    answering.world.clock.advance(_MINUTE)
    answering.votes.answer(answering.her, answering.votes.answers.values[0])
    waiting = _her_marks(answering)

    answering.votes.arrive(shown, Verdict.NOT_COUNTED)
    answering.votes.arrive_written()

    assert set(waiting.values()) == {(1, 1)}
    assert set(_her_marks(answering).values()) == {(0, 0)}


def test_a_refused_shown_sequence_leaves_the_lock_that_an_opened_reply_gave(
    answering: ShownScene,
) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])
    with answering.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET reply_opened_at = '2030-01-07T09:30:00.000000+00:00', locked = 1"
            " WHERE classified_by = ?",
            (str(answering.coordinator),),
        )
    answering.world.service.open_sequence_answers(answering.coordinator, answering.sequence)

    answering.votes.arrive(answering.written_shown(), Verdict.NOT_COUNTED)

    assert answering.answer_flags(answering.her) == [(1, 0), (1, 0)]


def test_a_shown_field_of_another_coordinator_leaves_her_later_answer_open_and_blind(
    answering: ShownScene,
) -> None:
    other = answering.world.people.give(PersonId(uuid.uuid4()))
    shown_at = answering.world.clock.now()
    answering.world.arrive(
        answering.shown_record(answering.listed_field, shown_at, author=other, closes_answers=True)
    )
    answering.world.clock.advance(2 * _MINUTE)

    answering.answer_as_herself(answering.votes.answers.values[0])

    assert set(_her_marks(answering).values()) == {(0, 0)}


def test_a_shown_sequence_of_hers_leaves_her_later_answer_on_another_sequence_open(
    answering: ShownScene,
) -> None:
    elsewhere = SequenceId(uuid.uuid4())
    shown_at = answering.world.clock.now()
    answering.world.arrive(
        answering.shown_record(
            FieldOfASequenceId(uuid.uuid4()), shown_at, closes_answers=True, sequence=elsewhere
        )
    )
    answering.world.clock.advance(2 * _MINUTE)

    answering.answer_as_herself(answering.votes.answers.values[0])

    assert set(_her_marks(answering).values()) == {(0, 0)}


@pytest.mark.parametrize("order", ["his answer first", "the shown sequence first"])
def test_a_shown_sequence_of_hers_neither_closes_nor_blinds_the_answer_of_another_person(
    scene: ShownScene, order: str
) -> None:
    shown = scene.shown_record(scene.listed_field, scene.world.clock.now(), closes_answers=True)
    scene.world.clock.advance(2 * _MINUTE)
    late = scene.votes.annotator()
    if order == "the shown sequence first":
        scene.world.arrive(shown)

    scene.votes.answer(late, scene.votes.answers.values[0])
    scene.votes.arrive_written()
    if order == "his answer first":
        scene.world.arrive(shown)

    assert scene.answer_flags(late) == [(0, 0), (0, 0)]


@pytest.mark.parametrize("order", ["the list first", "the count first"])
def test_she_showed_the_sequence_once_she_showed_each_of_its_fields_in_either_order(
    answering: ShownScene, order: str
) -> None:
    # A field of another sequence that she did not show must not hold her answers open.
    elsewhere = SequenceId(uuid.uuid4())
    answering.world.give_field_of_a_sequence(elsewhere, answering.listed)
    answering.answer_as_herself(answering.votes.answers.values[0])
    now = answering.world.clock.now()
    fields = [answering.listed_field, answering.count_field]
    if order == "the count first":
        fields.reverse()

    answering.world.arrive(answering.shown_record(fields[0], now))
    half = answering.answer_flags(answering.her)
    answering.world.arrive(answering.shown_record(fields[1], now))

    assert (half, answering.answer_flags(answering.her)) == ([(0, 0), (0, 0)], [(1, 0), (1, 0)])


@pytest.mark.parametrize("order", ["hers first", "the other's first"])
def test_the_fields_of_two_coordinators_do_not_add_up_to_a_shown_sequence(
    answering: ShownScene, order: str
) -> None:
    other = answering.world.people.give(PersonId(uuid.uuid4()))
    answering.answer_as_herself(answering.votes.answers.values[0])
    now = answering.world.clock.now()
    hers = answering.shown_record(answering.listed_field, now)
    theirs = answering.shown_record(answering.count_field, now, author=other)

    answering.world.arrive(*((hers, theirs) if order == "hers first" else (theirs, hers)))

    assert answering.answer_flags(answering.her) == [(0, 0), (0, 0)]


@pytest.mark.parametrize("order", ["the new field first", "the shown fields first"])
def test_a_field_that_arrives_after_she_showed_every_field_opens_her_answers_again(
    answering: ShownScene, order: str
) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])
    now = answering.world.clock.now()
    later = FieldOfASequenceId(new_record_id(now))
    shown = [
        answering.shown_record(answering.listed_field, now),
        answering.shown_record(answering.count_field, now),
    ]

    if order == "the new field first":
        _handle_field(answering, _field_record(answering, later))
    answering.world.arrive(*shown)
    covered = answering.answer_flags(answering.her)
    if order == "the shown fields first":
        _handle_field(answering, _field_record(answering, later))

    assert covered == ([(0, 0), (0, 0)] if order == "the new field first" else [(1, 0), (1, 0)])
    assert answering.answer_flags(answering.her) == [(0, 0), (0, 0)]


def _removal_of_a_drawn_track_with_a_field(answering: ShownScene) -> Record:
    # A third field of the sequence belongs to a drawn track, which she answers none of and
    # shows none of. The returned removal ends that track.
    drawn = TrackId(uuid.uuid4())
    with answering.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 2, 'animal', 'drawn', ?, NULL)",
            (str(drawn), str(answering.sequence)),
        )
    now = answering.world.clock.now()
    _handle_field(
        answering, _field_record(answering, FieldOfASequenceId(new_record_id(now)), track=drawn)
    )
    answering.answer_as_herself(answering.votes.answers.values[0])
    return Record(
        identifier=RecordId(new_record_id(now)),
        type=RemovalRecord.record_type,
        version=1,
        author=answering.coordinator,
        key=KEY,
        time=now,
        superseded_record=None,
        body={
            "removed": str(drawn),
            "removes": "Track",
            "assignment": str(answering.her.assignment),
        },
    )


def _handle_removal(answering: ShownScene, removal: Record, verdict: Verdict | None) -> None:
    # None hands the removal while it waits in the outbox; a verdict hands it as it arrives.
    arrived = None if verdict is None else arrival(removal, 99, verdict)
    with answering.world.own.transaction():
        handle_track_removal(
            answering.world.own,
            removal if arrived is None else arrived.record,
            None if arrived is None else arrived.key,
        )


def _show_both_fields(answering: ShownScene) -> None:
    now = answering.world.clock.now()
    answering.world.arrive(
        answering.shown_record(answering.listed_field, now),
        answering.shown_record(answering.count_field, now),
    )


@pytest.mark.parametrize("order", ["the removal first", "the shown fields first"])
def test_the_field_of_a_track_that_a_removal_ended_needs_no_showing(
    answering: ShownScene, order: str
) -> None:
    removal = _removal_of_a_drawn_track_with_a_field(answering)

    if order == "the removal first":
        _handle_removal(answering, removal, None)
    _show_both_fields(answering)
    if order == "the shown fields first":
        _handle_removal(answering, removal, None)

    assert answering.answer_flags(answering.her) == [(1, 0), (1, 0)]


@pytest.mark.parametrize(
    ("verdicts", "locked"),
    [
        pytest.param([Verdict.COUNTS], (1, 0), id="arrives counted"),
        pytest.param([None, Verdict.NOT_COUNTED], (0, 0), id="waits, then arrives refused"),
    ],
)
def test_a_track_removal_that_arrives_sets_her_locks_again_by_its_verdict(
    answering: ShownScene, verdicts: list[Verdict | None], locked: tuple[int, int]
) -> None:
    # The removal arrives after her shown fields. A removal that counts ends the drawn track's
    # field, so she showed every field left, and one that does not count leaves it unshown.
    removal = _removal_of_a_drawn_track_with_a_field(answering)
    _show_both_fields(answering)

    for verdict in verdicts:
        _handle_removal(answering, removal, verdict)

    assert answering.answer_flags(answering.her) == [locked, locked]


def test_a_track_removal_sets_the_locks_of_everyone_who_showed_the_sequence(
    answering: ShownScene,
) -> None:
    removal = _removal_of_a_drawn_track_with_a_field(answering)
    now = answering.world.clock.now()
    for author in (answering.coordinator, answering.first.person):
        answering.world.arrive(
            answering.shown_record(answering.listed_field, now, author=author),
            answering.shown_record(answering.count_field, now, author=author),
        )

    _handle_removal(answering, removal, Verdict.COUNTS)

    assert (answering.answer_flags(answering.her), answering.answer_flags(answering.first)) == (
        [(1, 0), (1, 0)],
        [(1, 0), (1, 0)],
    )


def test_a_sequence_whose_every_field_a_removal_ended_is_never_shown(
    answering: ShownScene,
) -> None:
    # Another sequence keeps a field, so only the sequence's own fields decide.
    answering.world.give_field_of_a_sequence(SequenceId(uuid.uuid4()), answering.listed)
    answering.answer_as_herself(answering.votes.answers.values[0])
    with answering.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, NULL)",
            (str(uuid.uuid4()), str(answering.votes.answers.track)),
        )
    now = answering.world.clock.now()

    answering.world.arrive(
        answering.shown_record(answering.listed_field, now),
        answering.shown_record(answering.count_field, now),
    )

    assert answering.answer_flags(answering.her) == [(0, 0), (0, 0)]


def test_a_refused_shown_field_leaves_her_answer_blind_though_she_showed_another_field_before(
    answering: ShownScene,
) -> None:
    now = answering.world.clock.now()
    refused = answering.shown_record(answering.listed_field, now)
    answering.world.arrive(answering.shown_record(answering.count_field, now))
    answering.world.clock.advance(2 * _MINUTE)
    answering.answer_as_herself(answering.votes.answers.values[0])
    _handle_shown(answering, refused)

    answering.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

    assert _her_marks(answering) == {
        str(answering.listed_field): (0, 0),
        str(answering.count_field): (0, 1),
    }


def test_a_field_that_arrives_leaves_the_lock_of_someone_who_showed_nothing_on_its_sequence(
    scene: ShownScene,
) -> None:
    # The first annotator showed a field of another sequence, and her answers here are locked for
    # a cause that this module does not derive, such as the reply she opened (D-717).
    elsewhere = SequenceId(uuid.uuid4())
    scene.world.arrive(
        scene.shown_record(
            FieldOfASequenceId(uuid.uuid4()),
            scene.world.clock.now(),
            author=scene.first.person,
            sequence=elsewhere,
        )
    )
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET locked = 1 WHERE classified_by = ?", (str(scene.first.person),)
        )

    _handle_field(
        scene, _field_record(scene, FieldOfASequenceId(new_record_id(scene.world.clock.now())))
    )

    assert scene.answer_flags(scene.first) == [(1, 0), (1, 0)]


def test_setting_the_locks_again_keeps_an_experts_saved_answer_locked(scene: ShownScene) -> None:
    # A coordinator who is also an expert shows a field, and her review answer must not open
    # again when the shown fields close none of her answers (D-737, D-1018).
    expert = scene.votes.annotator(AssignmentKind.REVIEW)
    scene.votes.answer(expert)
    scene.votes.arrive_written()

    with scene.world.own.transaction() as connection:
        set_locks(connection, expert.person, scene.sequence)
        set_locks(connection, scene.first.person, scene.sequence)

    locks = {
        voter.person: {
            each[0]
            for each in scene.world.rows(
                "SELECT locked FROM answer WHERE classified_by = ?", str(voter.person)
            )
        }
        for voter in (expert, scene.first)
    }
    assert locks == {expert.person: {1}, scene.first.person: {0}}
