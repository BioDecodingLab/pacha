"""Tests of the two commands that order one annotator's answers on a field (UC-02 E12).

She answers the species on her laptop offline, and then again on the desktop an hour later. The
laptop's record arrives last, so the later answer must stay Current, and the earlier one stays in
the history, Superseded, with its time marked as estimated. A version of an answer marks its time or
names the later answer, and the arrival check may refuse it, so each rule of the version handler
has its own test.
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.annotation.answer_records import AnswerHandler
from pacha.annotation.domain import Answer
from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, PersonId, TrackId
from pacha.shared_kernel.records import RANDOM_VALUE, Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene, accepted_value, given_value, written_at
from tests.support.ordering_contract import answer_ids_of

_AN_HOUR = dt.timedelta(hours=1)
_NOON = dt.datetime(2030, 1, 8, 12, 0, tzinfo=dt.UTC)
_MODEL = ModelId(uuid.UUID(int=201))


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        taken = AnswerScene.take(world)
        # The founding record gives the organisation its rule, which derives each state.
        world.arrive(founding_record(world.clock))
        yield taken


def _without_random_value(record: Record) -> dict[str, JsonValue]:
    """Give a record's body without its random value, which no two records share (D-987)."""
    return {key: value for key, value in record.body.items() if key != RANDOM_VALUE}


def _answer_twice(scene: AnswerScene) -> tuple[str, str]:
    """She answers the species on the laptop, then on the desktop; the desktop's arrives first."""
    scene.record(scene.answer(scene.chose(scene.values[0])))
    scene.world.clock.advance(_AN_HOUR)
    scene.record(scene.answer(scene.chose(scene.values[1])))
    laptop, desktop = scene.world.outbox.appended[-2:]
    scene.world.arrive(*desktop)
    scene.world.arrive(*laptop)
    return (
        _species_answer(scene, answer_ids_of(scene.world, -2)),
        _species_answer(scene, answer_ids_of(scene.world, -1)),
    )


def _species_answer(scene: AnswerScene, candidates: tuple[str, ...]) -> str:
    rows = scene.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ? AND a.id IN (SELECT value FROM json_each(?))",
        scene.row_of(scene.listed),
        json.dumps(list(candidates)),
    )
    return str(rows[0][0])


def _state_and_mark(scene: AnswerScene, answer: str) -> tuple[object, ...]:
    (row,) = scene.world.rows("SELECT state, time_estimated FROM answer WHERE id = ?", answer)
    return row


def _versions(record_list: list[tuple[Record, ...]]) -> list[Record]:
    return [
        r
        for act in record_list
        for r in act
        if r.type == Answer.record_type and r.superseded_record is not None
    ]


def test_each_version_of_an_answer_carries_a_random_value_of_its_own(scene: AnswerScene) -> None:
    _answer_twice(scene)

    seals = [
        str(record.body[RANDOM_VALUE])
        for act in scene.world.outbox.appended
        for record in act
        if record.type == Answer.record_type
    ]

    assert len(seals) > 1
    assert len(set(seals)) == len(seals)


def test_the_later_answer_stays_current_when_the_older_one_arrives_last(scene: AnswerScene) -> None:
    laptop, desktop = _answer_twice(scene)

    assert _state_and_mark(scene, laptop) == ("Superseded", 0)
    assert _state_and_mark(scene, desktop) == ("Current", 0)


def test_marking_a_time_estimated_writes_a_version_that_supersedes_the_first_record(
    scene: AnswerScene,
) -> None:
    scene.record()
    (first,) = [r for r in scene.world.outbox.appended[-1] if r.type == Answer.record_type][:1]
    answer = answer_ids_of(scene.world, -1)[0]

    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    (version,) = _versions(scene.world.outbox.appended)
    assert version.type == Answer.record_type
    assert str(version.superseded_record) == answer
    assert version.body["time_estimated"] is True
    # The version holds the whole answer, so the history reads it without the first record.
    assert version.body["sequence"] == str(scene.sequence)
    assert version.body["classified_by"] == str(scene.holder)
    # The first record keeps the false mark that it was written with.
    assert first.body["time_estimated"] is False


def test_the_mark_reaches_the_row_of_the_answer_and_marks_no_other_answer(
    scene: AnswerScene,
) -> None:
    scene.record()
    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    rows = scene.world.rows(
        "SELECT f.field, a.time_estimated FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence ORDER BY f.field"
    )
    assert {(str(field), mark) for field, mark in rows} == {
        (str(scene.listed), 1),
        (str(scene.number), 0),
    }


def test_marking_twice_writes_one_version(scene: AnswerScene) -> None:
    scene.record()
    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)
    written = len(scene.world.outbox.appended)

    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_an_answer_whose_record_arrived_cannot_be_marked(scene: AnswerScene) -> None:
    scene.record()
    scene.world.arrive(*scene.world.outbox.appended[-1])
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_a_person_with_no_answer_cannot_mark_one(scene: AnswerScene) -> None:
    scene.record()

    with pytest.raises(InvalidInputError):
        scene.world.service.mark_time_estimated(
            PersonId(uuid.uuid4()), scene.sequence, scene.listed
        )


def test_superseding_names_the_later_answer_in_a_version_of_the_earlier_one(
    scene: AnswerScene,
) -> None:
    laptop, desktop = _answer_twice(scene)

    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    (version,) = _versions(scene.world.outbox.appended)
    assert str(version.superseded_record) == laptop
    assert version.body["superseded_by"] == desktop
    assert _state_and_mark(scene, laptop) == ("Superseded", 0)
    assert _state_and_mark(scene, desktop) == ("Current", 0)


def test_the_earlier_answer_is_found_by_the_time_it_was_written_not_by_its_arrival(
    scene: AnswerScene,
) -> None:
    laptop, _ = _answer_twice(scene)

    arrived_first = scene.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ? ORDER BY o.arrived_at",
        scene.row_of(scene.listed),
    )[0]
    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert str(arrived_first[0]) != laptop
    (version,) = _versions(scene.world.outbox.appended)
    assert str(version.superseded_record) == laptop


@pytest.mark.parametrize("answered", [1, 3], ids=["one answer", "three answers"])
def test_a_field_that_she_did_not_answer_twice_is_refused_and_writes_nothing(
    scene: AnswerScene, answered: int
) -> None:
    for number in range(answered):
        scene.record(scene.answer(scene.chose(scene.values[number % 2])))
        scene.world.clock.advance(_AN_HOUR)
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_two_answers_on_two_animals_are_no_question_answered_twice(scene: AnswerScene) -> None:
    other: TrackId = scene.add_track()
    scene.record(
        scene.answer_tracks(
            {
                scene.track: (scene.chose(scene.values[0]), given_value(scene.number, "1")),
                other: (scene.chose(scene.values[1]), given_value(scene.number, "1")),
            }
        )
    )
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_an_answer_is_superseded_only_by_one_written_after_it() -> None:
    earlier = written_at(_NOON, number=10)
    later = written_at(_NOON + _AN_HOUR, number=11)

    assert earlier.supersede(later).superseded_by == later.id
    with pytest.raises(InvalidInputError):
        later.supersede(earlier)
    with pytest.raises(InvalidInputError):
        earlier.supersede(earlier)


# --- a version holds the answer as she wrote it, models included


def _saved_with_an_accepted_value(scene: AnswerScene) -> None:
    """She accepts one value on her screen and chooses another, then saves: no proposal is named."""
    scene.record(
        scene.answer(
            accepted_value(scene.listed, str(scene.values[0]), _MODEL),
            scene.chose(scene.values[1]),
        )
    )


def _accepted_through_its_proposal(scene: AnswerScene) -> None:
    scene.propose(scene.values[0], 0.9, _MODEL)
    scene.world.service.accept_proposals(
        scene.holder,
        scene.sequence,
        ProposalAcceptance(
            scope=AcceptanceScope.AGREED_VALUES, track=None, field=None, value=None, model=None
        ),
    )


_ANSWERED_WITH_A_MODEL = pytest.mark.parametrize(
    "answer_it",
    [_saved_with_an_accepted_value, _accepted_through_its_proposal],
    ids=["saved with an accepted value", "accepted through its proposal"],
)


def _record_of_her_answer(world: PartitionWorld, observation_field: ObservationFieldId) -> Record:
    """Give the record that the last act wrote for her answer on the field."""
    (first,) = [
        record
        for record in world.outbox.appended[-1]
        if record.type == Answer.record_type and record.body["field"] == str(observation_field)
    ]
    return first


@_ANSWERED_WITH_A_MODEL
def test_the_version_that_marks_the_time_changes_nothing_else_of_the_answer(
    scene: AnswerScene, answer_it: Callable[[AnswerScene], None]
) -> None:
    """UC-02 V5.4 and E12.2: the mark changes the time, and the answer keeps its models (D-265)."""
    answer_it(scene)
    first = _record_of_her_answer(scene.world, scene.listed)

    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    (version,) = _versions(scene.world.outbox.appended)
    assert first.body["accepted_from"] == [str(_MODEL)]
    assert _without_random_value(version) == {
        **_without_random_value(first),
        "time_estimated": True,
        "superseded_by": None,
    }


@_ANSWERED_WITH_A_MODEL
def test_the_version_that_names_the_later_answer_changes_nothing_else_of_the_earlier_one(
    scene: AnswerScene, answer_it: Callable[[AnswerScene], None]
) -> None:
    """UC-02 V5.4 and E12.1: the supersession names the later answer and keeps the models."""
    answer_it(scene)
    first = _record_of_her_answer(scene.world, scene.listed)
    scene.world.clock.advance(_AN_HOUR)
    scene.record(scene.answer(scene.chose(scene.values[1])))
    later = _record_of_her_answer(scene.world, scene.listed)

    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    (version,) = _versions(scene.world.outbox.appended)
    assert first.body["accepted_from"] == [str(_MODEL)]
    assert _without_random_value(version) == {
        **_without_random_value(first),
        "superseded_by": str(later.identifier),
    }


def test_a_version_that_copies_a_mark_and_names_the_later_answer_changes_nothing_else(
    scene: AnswerScene,
) -> None:
    """The supersession of a marked answer copies the mark and keeps the models (D-265)."""
    _saved_with_an_accepted_value(scene)
    first = _record_of_her_answer(scene.world, scene.listed)
    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)
    scene.world.clock.advance(_AN_HOUR)
    scene.record(scene.answer(scene.chose(scene.values[1])))
    later = _record_of_her_answer(scene.world, scene.listed)

    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    *_, supersession = _versions(scene.world.outbox.appended)
    assert _without_random_value(supersession) == {
        **_without_random_value(first),
        "time_estimated": True,
        "superseded_by": str(later.identifier),
    }


# --- the version handler: which versions hold a mark, and who may write one


@dataclass(frozen=True)
class _Acts:
    """The records of one evening, in the order of its acts.

    Attributes:
        answered: The laptop's answer, written offline.
        marked: The version that marks the laptop answer's time as estimated.
        again: The desktop's answer, written an hour later.
        superseding: The version that names the desktop's answer as the later one.
    """

    answered: tuple[Record, ...]
    marked: tuple[Record, ...]
    again: tuple[Record, ...]
    superseding: tuple[Record, ...]

    @property
    def answer(self) -> str:
        """The identifier of the laptop's answer, which the two versions supersede."""
        return str(self.marked[0].superseded_record)


def _marked_then_superseded(scene: AnswerScene) -> _Acts:
    scene.record()
    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)
    scene.world.clock.advance(_AN_HOUR)
    scene.record(scene.answer(scene.chose(scene.values[1])))
    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)
    answered, marked, again, superseding = scene.world.outbox.appended[-4:]
    return _Acts(answered, marked, again, superseding)


def _answered_and_marked(scene: AnswerScene) -> _Acts:
    """She answers offline and marks the time; no other version of the answer exists."""
    scene.record()
    scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)
    answered, marked = scene.world.outbox.appended[-2:]
    return _Acts(answered, marked, (), ())


def _mark_of(world: PartitionWorld, answer: str) -> int:
    (row,) = world.rows("SELECT time_estimated FROM answer WHERE id = ?", answer)
    return int(str(row[0]))


_EITHER_ORDER = pytest.mark.parametrize(
    "mark_first", [True, False], ids=["the mark arrives first", "the refused version arrives first"]
)


@_EITHER_ORDER
def test_a_refused_version_keeps_the_mark_that_a_counted_version_set(
    scene: AnswerScene, *, mark_first: bool
) -> None:
    """UC-02 E12.2: the supersession copies the mark, and its refusal takes back none (D-1091)."""
    acts = _marked_then_superseded(scene)
    assert acts.superseding[0].body["time_estimated"] is True
    scene.world.arrive(*acts.answered, *acts.again)

    if mark_first:
        scene.world.arrive(*acts.marked)
        scene.world.arrive(*acts.superseding, verdict=Verdict.NOT_COUNTED)
    else:
        scene.world.arrive(*acts.superseding, verdict=Verdict.NOT_COUNTED)
        scene.world.arrive(*acts.marked)

    assert _mark_of(scene.world, acts.answer) == 1


@_EITHER_ORDER
def test_a_refused_version_takes_back_the_mark_that_no_other_version_holds(
    scene: AnswerScene, *, mark_first: bool
) -> None:
    acts = _answered_and_marked(scene)
    assert _mark_of(scene.world, acts.answer) == 1

    if mark_first:
        scene.world.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)
        scene.world.arrive(*acts.answered)
    else:
        scene.world.arrive(*acts.answered)
        scene.world.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)

    assert _mark_of(scene.world, acts.answer) == 0


def test_a_mark_that_a_waiting_version_holds_stays_when_the_counted_one_is_refused(
    scene: AnswerScene,
) -> None:
    acts = _marked_then_superseded(scene)
    scene.world.arrive(*acts.answered, *acts.again)

    scene.world.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)

    # The version that names the later answer still waits, and it copied the mark.
    assert _mark_of(scene.world, acts.answer) == 1


def test_a_refusal_of_a_version_stays_when_the_copy_that_waited_is_handed_again(
    scene: AnswerScene,
) -> None:
    acts = _answered_and_marked(scene)
    scene.world.arrive(*acts.answered)
    scene.world.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)

    with scene.world.own.transaction():
        AnswerHandler(scene.world.own).handle(acts.marked[0], None)

    assert _mark_of(scene.world, acts.answer) == 0


def _rows_of(world: PartitionWorld, answer: str) -> tuple[object, ...]:
    """Read what the rows of one answer hold: its author, its mark and its values."""
    (row,) = world.rows("SELECT classified_by, time_estimated FROM answer WHERE id = ?", answer)
    values = world.rows("SELECT field_value FROM observation_values WHERE observation = ?", answer)
    return (str(row[0]), row[1], sorted(str(value[0]) for value in values))


def _values_of(record: Record) -> list[str]:
    values = record.body["values"]
    return sorted(str(value) for value in values) if isinstance(values, list) else []


def _first_record(acts: _Acts) -> Record:
    (first,) = [r for r in acts.answered if str(r.identifier) == acts.answer]
    return first


def _stranger_version(scene: AnswerScene, acts: _Acts, *, names_her: bool) -> Record:
    """A version of her answer that another person writes, naming another value of the field."""
    first = _first_record(acts)
    other = next(value for value in scene.values if str(value) not in _values_of(first))
    stranger = PersonId(uuid.uuid4())
    body = {**acts.marked[0].body, "values": [str(other)]}
    if not names_her:
        body["classified_by"] = str(stranger)
    return acts.marked[0].model_copy(
        update={
            "identifier": new_record_id(scene.world.clock.now()),
            "author": stranger,
            "body": body,
        }
    )


@pytest.fixture
def another(tmp_path: Path) -> Iterator[PartitionWorld]:
    """A second computer, where the records of her first one arrive in an order of the test."""
    with PartitionWorld.open(tmp_path / "another computer") as world:
        yield world


@pytest.mark.parametrize(
    "before_hers", [True, False], ids=["before her record", "after her record"]
)
@pytest.mark.parametrize(
    "names_her", [True, False], ids=["its body names her", "its body names the stranger"]
)
def test_a_version_that_another_person_wrote_changes_none_of_her_answer(
    scene: AnswerScene, another: PartitionWorld, *, names_her: bool, before_hers: bool
) -> None:
    """The answer's author is the author of its first record, whatever a later version names."""
    acts = _answered_and_marked(scene)
    first = _first_record(acts)
    forged = _stranger_version(scene, acts, names_her=names_her)

    if before_hers:
        another.arrive(forged)
        # No row yet: a version that arrives first does not decide who wrote the answer.
        assert another.rows("SELECT id FROM answer WHERE id = ?", acts.answer) == []
        another.arrive(*acts.answered)
    else:
        another.arrive(*acts.answered)
        another.arrive(forged)

    assert _rows_of(another, acts.answer) == (str(scene.holder), 0, _values_of(first))


@pytest.mark.parametrize(
    "stranger_first",
    [True, False],
    ids=["the stranger's version arrives first", "her refused version arrives first"],
)
def test_a_version_of_another_person_does_not_hold_the_mark_that_her_refusal_took_back(
    scene: AnswerScene, another: PartitionWorld, *, stranger_first: bool
) -> None:
    acts = _answered_and_marked(scene)
    # The stranger's body names the stranger, so the version is consistent and reaches the marks.
    forged = _stranger_version(scene, acts, names_her=False)
    another.arrive(*acts.answered)

    if stranger_first:
        another.arrive(forged)
        another.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)
    else:
        another.arrive(*acts.marked, verdict=Verdict.NOT_COUNTED)
        another.arrive(forged)

    assert _mark_of(another, acts.answer) == 0


@pytest.mark.parametrize(
    "before_hers", [True, False], ids=["before her record", "after her record"]
)
def test_the_mark_of_a_first_record_stands_while_no_version_of_its_author_marks_it(
    scene: AnswerScene, another: PartitionWorld, *, before_hers: bool
) -> None:
    acts = _answered_and_marked(scene)
    first = _first_record(acts)
    marked_at_first = first.model_copy(update={"body": {**first.body, "time_estimated": True}})
    forged = _stranger_version(scene, acts, names_her=False)

    if before_hers:
        another.arrive(forged)
        another.arrive(marked_at_first)
    else:
        another.arrive(marked_at_first)
        another.arrive(forged)

    assert _mark_of(another, acts.answer) == 1


def test_a_mark_that_arrives_before_its_answer_waits_for_the_answer_record(
    scene: AnswerScene, another: PartitionWorld
) -> None:
    acts = _answered_and_marked(scene)

    another.arrive(*acts.marked)
    assert another.rows("SELECT id FROM answer WHERE id = ?", acts.answer) == []
    another.arrive(*acts.answered)

    assert _mark_of(another, acts.answer) == 1


def test_a_version_that_names_another_person_than_its_author_marks_nothing(
    scene: AnswerScene, another: PartitionWorld
) -> None:
    acts = _answered_and_marked(scene)
    contradicting = acts.marked[0].model_copy(
        update={"body": {**acts.marked[0].body, "classified_by": str(PersonId(uuid.uuid4()))}}
    )

    another.arrive(*acts.answered)
    another.arrive(contradicting)

    assert _mark_of(another, acts.answer) == 0


@pytest.mark.parametrize(
    "case", ["written by another person", "refused at arrival", "counted, by her"]
)
def test_a_version_makes_no_answer_where_its_first_record_has_not_arrived(
    scene: AnswerScene, another: PartitionWorld, *, case: str
) -> None:
    acts = _answered_and_marked(scene)
    version = acts.marked[0]
    if case == "written by another person":
        version = version.model_copy(update={"author": PersonId(uuid.uuid4())})
    verdict = Verdict.NOT_COUNTED if case == "refused at arrival" else Verdict.COUNTS

    another.arrive(version, verdict=verdict)

    assert another.rows("SELECT id FROM answer") == []


# --- the answers that count on a field


def _end(scene: AnswerScene, record: str) -> None:
    """Seed the removal record that ends one record of hers, which a clearing writes."""
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), record)
        )


def test_an_answer_that_a_removal_ended_cannot_be_marked(scene: AnswerScene) -> None:
    scene.record()
    _end(scene, _species_answer(scene, answer_ids_of(scene.world, -1)))
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_an_answer_that_a_removal_ended_is_none_of_the_two_answers_of_the_field(
    scene: AnswerScene,
) -> None:
    _, desktop = _answer_twice(scene)
    _end(scene, desktop)
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


def test_an_answer_that_the_rule_already_superseded_cannot_be_marked(scene: AnswerScene) -> None:
    scene.record()
    answer = _species_answer(scene, answer_ids_of(scene.world, -1))
    # A later answer's arrival derives this state (D-241); the answer's own record still waits.
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET state = 'Superseded' WHERE id = ?", (answer,))
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written


# --- a field answered twice on each of several animals


def _answer_animals(scene: AnswerScene, values: dict[TrackId, int]) -> None:
    """She answers the species of each animal with the plain value at its position."""
    scene.record(
        scene.answer_tracks(
            {
                track: (scene.chose(scene.values[position]), given_value(scene.number, "1"))
                for track, position in values.items()
            }
        )
    )
    scene.world.clock.advance(_AN_HOUR)


def _species_answers_by_animal(scene: AnswerScene) -> dict[str, list[str]]:
    rows = scene.world.rows(
        "SELECT f.track, a.id FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?"
        " ORDER BY o.classification_timestamp, a.id",
        str(scene.listed),
    )
    answers: dict[str, list[str]] = {}
    for track, answer in rows:
        answers.setdefault(str(track), []).append(str(answer))
    return answers


def test_each_animal_that_she_answered_twice_gets_the_version_of_its_earlier_answer(
    scene: AnswerScene,
) -> None:
    other = scene.add_track()
    _answer_animals(scene, {scene.track: 0, other: 1})
    _answer_animals(scene, {scene.track: 1, other: 0})
    written = len(scene.world.outbox.appended)

    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written + 1
    named = {
        str(version.superseded_record): version.body["superseded_by"]
        for version in _versions(scene.world.outbox.appended[written:])
    }
    expected = dict(_species_answers_by_animal(scene).values())
    assert len(expected) == 2
    assert named == expected


def test_an_animal_answered_once_has_nothing_to_supersede_beside_one_answered_twice(
    scene: AnswerScene,
) -> None:
    other = scene.add_track()
    _answer_animals(scene, {scene.track: 0, other: 1})
    _answer_animals(scene, {scene.track: 1})
    written = len(scene.world.outbox.appended)

    scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    (version,) = _versions(scene.world.outbox.appended[written:])
    earlier, later = _species_answers_by_animal(scene)[str(scene.track)]
    assert (str(version.superseded_record), version.body["superseded_by"]) == (earlier, later)


def test_a_field_with_three_answers_on_one_animal_is_refused_and_writes_nothing_for_the_others(
    scene: AnswerScene,
) -> None:
    other = scene.add_track()
    _answer_animals(scene, {scene.track: 0, other: 1})
    _answer_animals(scene, {scene.track: 1, other: 0})
    _answer_animals(scene, {other: 1})
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)

    assert len(scene.world.outbox.appended) == written
