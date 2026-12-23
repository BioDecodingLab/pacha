"""The subscriber judges each field again as answers, flags and rule versions arrive (D-694).

The tests answer through the real service and land the records through the real bus, so each
state is the one that every computer derives from the same records (D-235). Under the default
rule an annotator adds 1.386294 points, and three who agree make a field Final (D-691).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import (
    FieldStates,
    answered_field,
    flagged_field,
    recorded_field,
    ruled_fields,
)
from pacha.annotation.errors import BatchNothingLeftForHolder
from pacha.annotation.subscriber import FOUNDING_RECORD
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.identifiers import FieldOfASequenceId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import created_field, field_record
from tests.support.answers import AnswerScene
from tests.support.clock import START
from tests.support.consensus import FoundedBatch, Voter, VoteScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A founded organisation whose batch of one sequence its first annotator took."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield VoteScene.found(world)


def _three_agree(scene: VoteScene) -> None:
    for voter in (scene.first, scene.annotator(), scene.annotator()):
        scene.answer(voter)
    scene.arrive_written()


def test_the_founding_rule_judges_a_field_that_no_answer_reached(scene: VoteScene) -> None:
    assert scene.state() == ("Unannotated", 0.0, 3, None)


def test_a_field_that_its_record_creates_reads_unannotated_with_three_still_needed(
    scene: VoteScene,
) -> None:
    # A new track brings its fields through records, after the founding's rule (D-235).
    answers = scene.answers
    made = field_record(scene.world, answers.sequence, answers.listed, TrackId(uuid.uuid4()))
    field = created_field(made)

    scene.world.arrive(made)

    assert recorded_field(scene.world.own.connection, made, None) == [field]
    assert scene.world.rows(
        "SELECT state, lead, answers_still_needed FROM field_of_a_sequence WHERE id = ?",
        str(field),
    ) == [("Unannotated", 0.0, 3)]


def test_a_record_whose_body_names_no_track_key_creates_no_field(scene: VoteScene) -> None:
    # A field of the whole sequence says so with an empty track, so a body without the key is
    # malformed, and guessing would put the field on the whole sequence.
    made = field_record(scene.world, scene.answers.sequence, scene.answers.listed)
    body = {key: value for key, value in made.body.items() if key != "track"}
    before = scene.world.rows("SELECT id FROM field_of_a_sequence")

    scene.world.arrive(made.model_copy(update={"body": body}))

    assert scene.world.rows("SELECT id FROM field_of_a_sequence") == before


def test_a_waiting_answer_leaves_the_field_unannotated(scene: VoteScene) -> None:
    scene.answer(scene.first)

    assert scene.state() == ("Unannotated", 0.0, 3, None)


def test_an_arrived_answer_opens_the_field_and_keeps_the_annotators_role(
    scene: VoteScene,
) -> None:
    scene.answer(scene.first)
    scene.arrive_written()

    assert scene.state() == ("Open", 1.386294, 2, None)
    assert scene.answer_states(scene.first) == [("Current", "annotator")]


def test_three_agreeing_annotators_make_both_fields_final(scene: VoteScene) -> None:
    _three_agree(scene)

    assert scene.state() == ("Final", 4.158882, 0, None)
    assert scene.state(count=True) == ("Final", 4.158882, 0, 2.0)
    assert scene.field_row()["final_kind"] == "value"


def test_a_sequence_whose_asked_fields_are_final_is_complete(scene: VoteScene) -> None:
    # A complete sequence leaves nothing in the batch for a fourth annotator (D-269).
    _three_agree(scene)

    with pytest.raises(BatchNothingLeftForHolder):
        scene.annotator()


def test_counts_that_differ_keep_only_the_count_open(scene: VoteScene) -> None:
    for voter, count in ((scene.first, "2"), (scene.annotator(), "2"), (scene.annotator(), "3")):
        scene.answer(voter, count=count)
    scene.arrive_written()

    assert scene.state() == ("Final", 4.158882, 0, None)
    assert scene.state(count=True) == ("Open", 1.386294, 2, None)


def test_her_newer_answer_supersedes_her_earlier_one(scene: VoteScene) -> None:
    second, third = scene.annotator(), scene.annotator()
    scene.answer(scene.first, scene.answers.values[1])
    scene.arrive_written()
    scene.answer(scene.first)
    for voter in (second, third):
        scene.answer(voter)
    scene.arrive_written()

    assert scene.answer_states(scene.first) == [
        ("Superseded", "annotator"),
        ("Current", "annotator"),
    ]
    assert scene.state() == ("Final", 4.158882, 0, None)


def test_her_newer_counted_answer_supersedes_her_earlier_answer_that_did_not_count(
    scene: VoteScene,
) -> None:
    scene.answer(scene.first, scene.answers.values[1])
    scene.arrive_written(verdict=Verdict.NOT_COUNTED)
    scene.answer(scene.first)
    scene.arrive_written()

    assert scene.answer_states(scene.first) == [
        ("Superseded", "annotator"),
        ("Current", "annotator"),
    ]
    assert scene.state() == ("Open", 1.386294, 2, None)


def test_her_later_written_answer_stays_current_when_the_older_one_arrives_last(
    scene: VoteScene,
) -> None:
    # UC-02 E12: she wrote her first answer offline, wrote her second ten hours later, and the
    # first reached the cloud store last, so only the write time tells which answer is newer.
    second, third = scene.annotator(), scene.annotator()
    scene.answer(scene.first, scene.answers.values[1])
    offline = scene.unarrived()
    scene.world.clock.advance(dt.timedelta(hours=10))
    scene.answer(scene.first)
    for voter in (second, third):
        scene.answer(voter)
    scene.arrive(scene.unarrived()[len(offline) :])

    scene.arrive(offline)

    assert scene.answer_states(scene.first) == [
        ("Current", "annotator"),
        ("Superseded", "annotator"),
    ]
    assert scene.state() == ("Final", 4.158882, 0, None)


def test_her_later_written_counted_answer_supersedes_an_older_one_that_arrives_last_not_counted(
    scene: VoteScene,
) -> None:
    scene.answer(scene.first, scene.answers.values[1])
    offline = scene.unarrived()
    scene.world.clock.advance(dt.timedelta(hours=10))
    scene.answer(scene.first)
    scene.arrive(scene.unarrived()[len(offline) :])

    scene.arrive(offline, verdict=Verdict.NOT_COUNTED)

    assert scene.answer_states(scene.first) == [
        ("Current", "annotator"),
        ("Superseded", "annotator"),
    ]
    assert scene.state() == ("Open", 1.386294, 2, None)


def test_an_answer_that_does_not_count_gives_no_vote(scene: VoteScene) -> None:
    second, third = scene.annotator(), scene.annotator()
    scene.answer(scene.first)
    scene.answer(second)
    scene.arrive_written()
    scene.answer(third)

    scene.arrive_written(verdict=Verdict.NOT_COUNTED)

    assert scene.state() == ("Open", 2.772588, 1, None)


def test_a_review_assignment_gives_her_answer_an_experts_weight(scene: VoteScene) -> None:
    expert = scene.annotator(AssignmentKind.REVIEW)
    scene.answer(scene.first)
    scene.answer(expert)
    scene.arrive_written()

    assert scene.answer_states(expert) == [("Current", "expert")]
    assert scene.state() == ("Final", 4.862393, 0, None)


def _locks(scene: VoteScene, voter: Voter) -> set[object]:
    # Each answer of the sequence, the list field's and the count's, takes the lock of its author.
    rows = scene.world.rows("SELECT locked FROM answer WHERE classified_by = ?", str(voter.person))
    return {each[0] for each in rows}


@pytest.mark.parametrize("kind", [AssignmentKind.REVIEW, AssignmentKind.ESCALATION])
def test_an_answer_of_review_work_locks_when_it_is_saved_and_an_annotators_stays_open(
    scene: VoteScene, kind: AssignmentKind
) -> None:
    # She sees the earlier answers as soon as she saves, and her record may wait a day in the
    # outbox, so nothing here has arrived (D-737, UC-16 main.4, QA-2).
    expert = scene.annotator(kind)
    scene.answer(scene.first)
    scene.answer(expert)

    assert (_locks(scene, scene.first), _locks(scene, expert)) == ({0}, {1})


def test_an_answer_of_review_work_stays_locked_when_its_record_arrives(scene: VoteScene) -> None:
    expert = scene.annotator(AssignmentKind.REVIEW)
    scene.answer(scene.first)
    scene.answer(expert)

    scene.arrive_written()

    assert (_locks(scene, scene.first), _locks(scene, expert)) == ({0}, {1})


def test_an_answer_that_arrives_without_a_first_handing_locks_when_it_arrives(
    scene: VoteScene,
) -> None:
    # Another computer receives the record at its arrival and never saw it waiting (D-1091).
    expert = scene.annotator(AssignmentKind.REVIEW)
    scene.answer(expert)
    written = scene.unarrived()
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET locked = 0")

    scene.arrive(written)

    assert _locks(scene, expert) == {1}


def test_a_flag_holds_the_field_open_until_an_expert_answers(scene: VoteScene) -> None:
    second, third, flagger = scene.annotator(), scene.annotator(), scene.annotator()
    expert = scene.annotator(AssignmentKind.REVIEW)
    for voter in (scene.first, second, third):
        scene.answer(voter)
    scene.flag(flagger)
    scene.arrive_written()
    held = scene.state()

    scene.answer(expert)
    scene.arrive_written()

    # The lead meets the target already, so the held field waits only for the expert's answer.
    assert held == ("Open", 4.158882, 1, None)
    assert scene.state() == ("Final", 7.634981, 0, None)


def test_an_experts_correction_reopens_the_field_until_the_rule_is_met_again(
    scene: VoteScene,
) -> None:
    voters = [scene.annotator() for _ in range(4)]
    expert = scene.annotator(AssignmentKind.REVIEW)
    for voter in (scene.first, *voters[:2]):
        scene.answer(voter)
    scene.arrive_written()
    final = scene.state()

    scene.answer(expert, scene.answers.values[1])
    scene.arrive_written()
    reopened = scene.state()
    for voter in voters[2:]:
        scene.answer(voter)
    scene.arrive_written()

    assert [final[0], reopened, scene.state()] == [
        "Final",
        ("Open", 0.682783, 2, None),
        ("Final", 3.455371, 0, None),
    ]


def test_a_doubt_that_arrives_before_its_answer_still_holds_the_field(scene: VoteScene) -> None:
    second, third, flagger = scene.annotator(), scene.annotator(), scene.annotator()
    for voter in (scene.first, second, third):
        scene.answer(voter)
    scene.arrive_written()
    scene.flag(flagger)
    written = [record for batch in scene.world.outbox.appended for record in batch]
    landed = {record.identifier for record in scene.arrived}
    new = [record for record in written if record.identifier not in landed]

    scene.world.arrive(*sorted(new, key=lambda record: record.type != "Message"))

    assert scene.state()[0] == "Open"


def test_a_doubt_names_the_field_of_the_answer_it_flags(scene: VoteScene) -> None:
    # Another computer may receive the doubt after the answer, so the doubt names the field
    # that its handler must judge again (D-246).
    scene.flag(scene.first)
    written = [record for batch in scene.world.outbox.appended for record in batch]
    (doubt,) = [record for record in written if record.type == "Message"]
    connection = scene.world.own.connection

    named = flagged_field(connection, doubt, None)
    unflagged = flagged_field(connection, _without(doubt, "flagged_answer"), None)
    unknown = flagged_field(connection, _with(doubt, flagged_answer=str(uuid.uuid4())), None)

    assert (named, unflagged, unknown) == ([_row_id(scene)], [], [])


def test_an_answer_names_its_field_only_once_it_arrives_and_writes_no_role(
    scene: VoteScene,
) -> None:
    scene.answer(scene.first)
    field = _row_id(scene)
    written = [record for batch in scene.world.outbox.appended for record in batch]
    answer = next(r for r in written if r.body.get("field_of_a_sequence") == str(field))
    connection = scene.world.own.connection
    key = ArrivalKey(START, answer.identifier)

    waiting = answered_field(connection, answer, None)
    arrived = answered_field(connection, answer, key)
    unknown = answered_field(connection, _with(answer, identifier=uuid.uuid4()), key)

    assert (waiting, arrived, unknown) == ([], [field], [])
    assert scene.answer_states(scene.first) == [("Current", None)]


def test_an_answer_keeps_the_role_of_its_arrival_when_handed_again(scene: VoteScene) -> None:
    # A later change of her work gives an arrived answer no new weight (D-914).
    scene.answer(scene.first)
    scene.arrive_written()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET kind = ? WHERE id = ?",
            (AssignmentKind.REVIEW.value, str(scene.first.assignment)),
        )

    scene.world.arrive(*scene.arrived)

    assert scene.answer_states(scene.first) == [("Current", "annotator")]
    assert scene.state() == ("Open", 1.386294, 2, None)


def test_a_rule_names_every_field_of_its_organisation(scene: VoteScene) -> None:
    (founding,) = [record for record in scene.arrived if record.type == FOUNDING_RECORD]
    connection = scene.world.own.connection

    every = ruled_fields(connection, founding, None)
    nameless = ruled_fields(connection, _without(founding, "organisation"), None)

    assert sorted(every) == sorted(_row_id(scene, count=count) for count in (False, True))
    assert nameless == []


def test_an_escalated_answer_keeps_no_role_and_gives_no_vote(scene: VoteScene) -> None:
    escalated = scene.annotator(AssignmentKind.ESCALATION)
    scene.answer(scene.first)
    scene.answer(escalated)
    scene.arrive_written()

    assert scene.answer_states(escalated) == [("Current", None)]
    assert scene.state() == ("Open", 1.386294, 2, None)


def test_a_field_with_several_values_becomes_final_when_each_value_meets_the_rule(
    tmp_path: Path,
) -> None:
    # As a whole set, three «Camina, Olfatea» lead the two single answers by only 2.77 points.
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        voters = [batch.take() for _ in range(5)]
        batch.arrive_waiting()
        both = ("Camina", "Olfatea")
        chosen = [both, ("Camina",), ("Olfatea",), both, both]
        for voter, behaviours in zip(voters, chosen, strict=True):
            batch.answer(voter, "Animal", *behaviours)
        batch.arrive_waiting()

        assert batch.states() == [("Final", 6.931470), ("Final", 4.158882)]


def _row_id(scene: VoteScene, *, count: bool = False) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(scene.field_row(count=count)["id"])))


def _without(record: Record, key: str) -> Record:
    return record.model_copy(update={"body": {k: v for k, v in record.body.items() if k != key}})


def _with(record: Record, **changes: object) -> Record:
    body = {**record.body, **{k: v for k, v in changes.items() if k != "identifier"}}
    update: dict[str, object] = {"body": body}
    if "identifier" in changes:
        update["identifier"] = changes["identifier"]
    return record.model_copy(update=update)


def test_a_second_handing_of_every_record_changes_no_state(scene: VoteScene) -> None:
    _three_agree(scene)
    before = scene.world.rows("SELECT * FROM field_of_a_sequence ORDER BY id")

    scene.world.arrive(*scene.arrived)

    assert scene.world.rows("SELECT * FROM field_of_a_sequence ORDER BY id") == before


def test_answers_that_arrive_before_the_rule_wait_for_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        answers = AnswerScene.take(world)
        answers.record()
        world.arrive(*[record for batch in world.outbox.appended for record in batch])
        field = answers.row_of(answers.listed)

        assert (
            FieldStates(world.own.connection).derive(FieldOfASequenceId(uuid.UUID(field))) is None
        )
        assert world.rows("SELECT state, lead FROM field_of_a_sequence WHERE id = ?", field) == [
            ("Open", 0.0)
        ]


def test_a_field_that_the_file_does_not_hold_is_not_judged(scene: VoteScene) -> None:
    missing = FieldOfASequenceId(uuid.uuid4())

    assert FieldStates(scene.world.own.connection).derive(missing) is None
