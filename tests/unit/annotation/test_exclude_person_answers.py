"""The rules of a coordinator's exclusion of the answers that a person gave in a lost role.

Each test arranges answers that two people gave in two roles (seeded, since the tasks that write
them have their own tests), excludes one person's answers in one role, and asserts on the record
or the rows (UC-36 V12.3, D-914, D-943).
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from pacha.annotation.batch_acts import ActId, ActMark, BatchAct
from pacha.annotation.batch_records import EXCLUDE_PERSON_ANSWERS, ROLE_REMOVED_REASON
from pacha.desktop_shell.reactions import ExclusionBody
from pacha.shared_kernel.enumerations import NotCountedReason, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import BatchId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.consensus import VoteScene
from tests.support.exclusions import Exclusions


@pytest.fixture
def answers(tmp_path: Path) -> Iterator[Exclusions]:
    """Open a world with four counted answers, and close it after the test."""
    with PartitionWorld.open(tmp_path) as world:
        yield Exclusions.seeded(world)


def _exclude(given: Exclusions, role: Role = Role.EXPERT, *, land: bool = True) -> Record:
    given.world.service.exclude_person_answers(given.coordinator, given.person, role)
    (record,) = given.world.outbox.appended[-1]
    if land:
        given.world.arrive(record)
    return record


def _counted(given: Exclusions) -> dict[str, int]:
    return {
        str(row[0]): int(str(row[1])) for row in given.world.rows("SELECT id, counted FROM answer")
    }


def test_the_record_names_each_counted_answer_of_that_person_in_that_role(
    answers: Exclusions,
) -> None:
    """Q1 and Q2: one discard over her expert answers, and no one else's."""
    record = _exclude(answers)

    assert record.type == "Discard"
    assert record.author == answers.coordinator
    assert set(cast("list[str]", record.body["answers"])) == set(answers.hers)
    assert record.body["reason"] == ROLE_REMOVED_REASON == "role removed"


def test_the_record_carries_the_act_that_the_shell_reads(answers: Exclusions) -> None:
    """The Desktop shell tells this discard from the five others by the word of the act."""
    record = _exclude(answers)

    assert record.body["act"] == EXCLUDE_PERSON_ANSWERS
    assert ExclusionBody.model_validate_json(json.dumps(record.body)).act == EXCLUDE_PERSON_ANSWERS


def test_the_answers_stop_counting_and_stay_in_the_history(answers: Exclusions) -> None:
    """Q1 of the arrival: each answer keeps its row, marked as a coordinator discarded it."""
    _exclude(answers)

    counted = _counted(answers)
    assert [counted[each] for each in answers.hers] == [0, 0]
    assert counted[answers.as_annotator] == counted[answers.others] == 1
    reasons = {
        str(row[0])
        for row in answers.world.rows("SELECT not_counted_reason FROM answer WHERE counted = 0")
    }
    assert reasons == {NotCountedReason.DISCARDED_BY_A_COORDINATOR.value}
    assert len(answers.world.rows("SELECT answer FROM discard_discarded_answers")) == 2


def test_an_answer_that_a_discard_stopped_before_is_not_named_again(answers: Exclusions) -> None:
    """The contract's definition asks for answers that count (hers)."""
    with answers.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET counted = 0 WHERE id = ?", (answers.hers[0],))

    record = _exclude(answers, land=False)

    assert record.body["answers"] == [answers.hers[1]]


def test_a_deleted_answer_is_not_named(answers: Exclusions) -> None:
    """A removed answer is no answer of hers any more."""
    with answers.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES ('removal', ?, NULL)",
            (answers.hers[0],),
        )

    record = _exclude(answers, land=False)

    assert record.body["answers"] == [answers.hers[1]]


@pytest.mark.parametrize("role", [Role.ANNOTATOR, Role.COORDINATOR])
def test_a_role_other_than_expert_or_specialist_writes_nothing(
    answers: Exclusions, role: Role
) -> None:
    """P3 broken: only the loss of an expert or specialist role excludes answers (D-914)."""
    before = len(answers.world.outbox.appended)

    with pytest.raises(InvalidInputError, match="no answer is excluded"):
        answers.world.service.exclude_person_answers(answers.coordinator, answers.person, role)

    assert len(answers.world.outbox.appended) == before


def test_an_expert_who_gave_no_counted_answer_writes_nothing(answers: Exclusions) -> None:
    """P3 broken: she gave no counted answer in that role."""
    stranger = answers.scene.another_expert()

    with pytest.raises(InvalidInputError, match="no answer is excluded"):
        answers.world.service.exclude_person_answers(answers.coordinator, stranger, Role.EXPERT)

    assert not [r for batch in answers.world.outbox.appended for r in batch if r.type == "Discard"]


def test_a_discard_that_names_another_act_by_a_word_changes_no_row(answers: Exclusions) -> None:
    """Only the word of this act is read in place of a batch act's mark (UC-36 V12.3)."""
    record = _exclude(answers, land=False)

    answers.world.arrive(record.model_copy(update={"body": {**record.body, "act": "another act"}}))

    assert set(_counted(answers).values()) == {1}


def test_a_waiting_or_refused_exclusion_changes_no_row(answers: Exclusions) -> None:
    """The exclusion counts when its record arrives and counts (D-370)."""
    record = _exclude(answers, land=False)
    assert set(_counted(answers).values()) == {1}

    answers.world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert set(_counted(answers).values()) == {1}


def test_a_second_handing_of_the_exclusion_leaves_the_same_rows(answers: Exclusions) -> None:
    """The handler marks an answer once (C52 of D-1079)."""
    record = _exclude(answers)
    before = answers.world.rows("SELECT * FROM discard_discarded_answers ORDER BY answer")

    answers.world.arrive(record)

    assert answers.world.rows("SELECT * FROM discard_discarded_answers ORDER BY answer") == before


def test_a_discard_that_carries_the_mark_of_a_batch_act_that_lost_changes_no_row(
    answers: Exclusions,
) -> None:
    """Only the word of this act skips the judgement of a batch act (UC-06 V6.2, UC-36 V12.3)."""
    record = _exclude(answers, land=False)
    lost = ActMark(
        ActId(uuid.uuid4()), BatchAct.CANCEL_AND_DISCARD, (BatchId(uuid.uuid4()),), answers=()
    )

    answers.world.arrive(record.model_copy(update={"body": {**record.body, "act": lost.body()}}))

    assert set(_counted(answers).values()) == {1}


def test_the_fields_of_the_excluded_answers_leave_final_and_wait_for_the_answers_they_need(
    tmp_path: Path,
) -> None:
    """The discard's handler is judged with the rule, so a field that loses a vote reopens."""
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        for voter in (scene.first, scene.annotator(), scene.annotator()):
            scene.answer(voter)
        scene.arrive_written()
        assert scene.state()[0] == "Final"
        # The first voter held the expert role when she answered, so her answers are the ones to
        # exclude when the role is removed.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET author_role = ? WHERE classified_by = ?",
                (Role.EXPERT.value, str(scene.first.person)),
            )

        world.service.exclude_person_answers(
            PersonId(uuid.uuid4()), scene.first.person, Role.EXPERT
        )
        scene.arrive_written()

        assert scene.state()[0] != "Final"
        assert scene.state(count=True)[0] != "Final"
