"""The rule that a specialist's answer to the last field of her escalation closes it (UC-19 E8.2).

Each test arranges an escalation of two doubtful fields to a specialist
(tests/support/give_backs.py), lets her give one back or answer, and asserts on the state of the
escalation; the world's folder goes with the test. A closed escalation stays closed, at its stamp,
when her answers end later (D-167, D-521), and the state of an escalation derives from the records
that arrived, so her computer ends where every other one ends while her own escalation of a field
still waits (C52 of D-1079).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.box_records import handle_work_removal
from pacha.annotation.escalation_records import EscalationHandler
from pacha.shared_kernel.enumerations import NotCountedReason, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.give_backs import REASON, GiveBackScene
from tests.support.review_answers import ReviewScene


@pytest.fixture
def given(tmp_path: Path) -> Iterator[GiveBackScene]:
    """Open a world with an escalation of two fields to a specialist, and close it after."""
    with PartitionWorld.open(tmp_path) as world:
        yield GiveBackScene.issued(world)


def _write(given: GiveBackScene, field: FieldOfASequenceId) -> list[Record]:
    # The specialist answers the field, and the records of her act wait for the cloud store.
    given.world.service.record_answer(given.specialist, field, given.scene.value_answer())
    return list(given.world.outbox.appended[-1])


def _answer(
    given: GiveBackScene, field: FieldOfASequenceId, verdict: Verdict = Verdict.COUNTS
) -> str:
    written = _write(given, field)
    given.world.arrive(*written, verdict=verdict)
    (answer,) = [each.identifier for each in written if each.type == "Answer"]
    return str(answer)


def _removal_of(written: list[Record]) -> Record:
    # The removal that its author writes for the answer, a record of its own (D-228).
    (answer,) = [each for each in written if each.type == "Answer"]
    return answer.model_copy(
        update={
            "identifier": RecordId(uuid.uuid4()),
            "type": "RemovalRecord",
            "body": {"removed": str(answer.identifier), "removes": "Answer"},
        }
    )


def _exclude_her_answers(given: GiveBackScene) -> None:
    # A coordinator excludes the answers that she gave as a specialist (UC-36 V12). The answer
    # handler leaves the role of an answer through an escalation empty, since ROLE_OF_WORK names
    # only annotation and review (D-914), so the arrangement writes the role that a task still to
    # come gives, and the coordinator's exclusion finds her answers.
    with given.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET author_role = ? WHERE classified_by = ?",
            (Role.SPECIALIST.value, str(given.specialist)),
        )
    coordinator = given.scene.another_expert(Role.COORDINATOR)
    given.world.service.exclude_person_answers(coordinator, given.specialist, Role.SPECIALIST)
    given.world.arrive(*given.world.outbox.appended[-1])


def _arrived_at(given: GiveBackScene, answer: str) -> str:
    return str(given.world.rows("SELECT arrived_at FROM observation WHERE id = ?", answer)[0][0])


def test_the_answer_to_the_last_field_closes_the_escalation_as_complete(
    given: GiveBackScene,
) -> None:
    """The second scenario of E8: she gives the first field back and answers the second."""
    given.give_back(given.fields[0])
    assert given.row() == ("Issued", None)

    answer = _answer(given, given.fields[1])

    assert given.row() == ("Complete", _arrived_at(given, answer))


def test_a_give_back_after_the_answer_to_the_other_field_closes_it_as_complete_too(
    given: GiveBackScene,
) -> None:
    """The records may arrive in either order, and the escalation ends in the same state."""
    answer = _answer(given, given.fields[1])
    assert given.row() == ("Being worked", None)

    given.give_back(given.fields[0])

    state, completed_at = given.row()
    assert state == "Complete"
    given_back_at = str(given.world.rows("SELECT given_back_at FROM give_back")[0][0])
    assert completed_at == max(_arrived_at(given, answer), given_back_at)


def test_an_answer_to_every_field_closes_the_escalation_as_complete(given: GiveBackScene) -> None:
    """She gave back no field, so the closing is Complete, at the arrival of the last answer."""
    _answer(given, given.fields[0])
    assert given.row() == ("Being worked", None)

    last = _answer(given, given.fields[1])

    assert given.row() == ("Complete", _arrived_at(given, last))


def test_an_answer_to_one_field_leaves_the_escalation_open_for_the_other(
    given: GiveBackScene,
) -> None:
    """The field she did not answer is still left, so the escalation does not close."""
    _answer(given, given.fields[0])

    assert given.row() == ("Being worked", None)


def test_an_answer_that_does_not_count_leaves_its_field_left(given: GiveBackScene) -> None:
    """A refused answer is no answer of hers to the field, so the escalation stays open."""
    _answer(given, given.fields[1], Verdict.NOT_COUNTED)

    given.give_back(given.fields[0])

    assert given.row() == ("Issued", None)


@pytest.mark.parametrize("removal_waits", [False, True])
def test_a_removal_that_waits_leaves_the_state_that_every_computer_derives(
    given: GiveBackScene, *, removal_waits: bool
) -> None:
    """A removal waits on her computer only, so the others close the escalation (C52 of D-1079)."""
    given.give_back(given.fields[0])
    written = _write(given, given.fields[1])
    if removal_waits:
        with given.world.own.transaction():
            handle_work_removal(given.world.own, _removal_of(written), None)

    given.world.arrive(*written)

    (answer,) = [each.identifier for each in written if each.type == "Answer"]
    assert given.row() == ("Complete", _arrived_at(given, str(answer)))


def test_a_removal_that_arrives_after_the_closing_deletes_the_answer_and_keeps_it_closed(
    given: GiveBackScene,
) -> None:
    """The answer closed the escalation when it arrived, and its removal ends no closing."""
    given.give_back(given.fields[0])
    written = _write(given, given.fields[1])
    given.world.arrive(*written)
    closed = given.row()

    given.world.arrive(_removal_of(written))

    assert given.world.rows("SELECT id FROM answer") == []
    assert given.row() == closed


def test_a_later_answer_after_the_removal_of_the_closing_one_leaves_it_closed(
    given: GiveBackScene,
) -> None:
    """The removal left the field with no answer, and the escalation does not reopen for it."""
    given.give_back(given.fields[0])
    written = _write(given, given.fields[1])
    given.world.arrive(*written)
    given.world.arrive(_removal_of(written))
    closed = given.row()

    _answer(given, given.fields[1])

    assert given.row() == closed


def test_an_answer_after_a_discard_of_her_answers_leaves_the_escalation_closed(
    given: GiveBackScene,
) -> None:
    """A coordinator excludes both answers, and her new answer to a field reopens nothing."""
    _answer(given, given.fields[0])
    _answer(given, given.fields[1])
    closed = given.row()
    _exclude_her_answers(given)
    assert given.world.rows("SELECT counted FROM answer") == [(0,), (0,)]

    _answer(given, given.fields[0])

    assert given.row() == closed


def _escalation_on(
    given: GiveBackScene, field: FieldOfASequenceId, *, waits: bool = True
) -> Record:
    # Her own escalation of the field to another expert (UC-19 E3). Her computer hands it on while
    # the record waits for the cloud store, and no other computer has it before it arrives.
    # She escalates it after every record that arrived so far, each a minute after the one before.
    given.world.clock.advance(dt.timedelta(minutes=given.world.minutes + 1))
    record = given.scene.escalation_record(
        given.scene.another_expert(), field, sender=given.specialist
    )
    if waits:
        with given.world.own.transaction():
            EscalationHandler(given.world.own).handle(record, None)
    return record


def _discard(given: GiveBackScene, answer: str) -> None:
    # The state that a coordinator's discard leaves in the row of the answer (D-521).
    with given.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ? WHERE id = ?",
            (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, answer),
        )


@pytest.mark.parametrize("answer_first", [True, False])
def test_an_answer_that_arrives_before_the_opening_closes_the_escalation_from_issued(
    given: GiveBackScene, *, answer_first: bool
) -> None:
    """A computer that did not write the answer may land it before the opening (D-1091)."""
    given.give_back(given.fields[0])
    with given.world.outbox.held() as held:
        given.world.service.record_answer(
            given.specialist, given.fields[1], given.scene.value_answer()
        )
    (answer,) = [each for each in held if each.type == "Answer"]
    (opening,) = [each for each in held if each.type == "EscalationChange"]

    given.world.arrive(*((answer, opening) if answer_first else (opening, answer)))

    assert given.row() == ("Complete", _arrived_at(given, str(answer.identifier)))


@pytest.mark.parametrize("ended", ["a removal", "a discard"])
@pytest.mark.parametrize("counts", [True, False])
@pytest.mark.parametrize("waits", [False, True])
def test_her_escalation_of_a_field_whose_answer_ended_leaves_the_closing_stamp_as_it_is(
    given: GiveBackScene, *, ended: str, counts: bool, waits: bool
) -> None:
    """The stamp stays when her answer ends, and her computer ends where the others end."""
    _answer(given, given.fields[0])
    written = _write(given, given.fields[1])
    given.world.arrive(*written)
    if ended == "a removal":
        given.world.arrive(_removal_of(written))
    else:
        _discard(given, str(written[0].identifier))
    closed = given.row()
    on = _escalation_on(given, given.fields[1], waits=waits)
    assert closed[0] == "Complete"
    assert str(closed[1]) < str(to_column(on.time))

    given.world.arrive(on, verdict=Verdict.COUNTS if counts else Verdict.NOT_COUNTED)

    assert given.row() == closed


@pytest.mark.parametrize("waits", [False, True])
def test_a_refused_escalation_of_a_field_whose_answer_a_removal_deleted_reopens_nothing(
    given: GiveBackScene, *, waits: bool
) -> None:
    """She answers the field, escalates it on while the record waits, and removes the answer."""
    answered = _write(given, given.fields[1])
    given.world.arrive(*answered)
    on = _escalation_on(given, given.fields[1], waits=waits)
    _answer(given, given.fields[0])
    given.world.arrive(_removal_of(answered))
    closed = given.row()
    assert closed[0] == "Complete"

    given.world.arrive(on, verdict=Verdict.NOT_COUNTED)

    assert given.row() == closed


@pytest.mark.parametrize("order", ["no waiting copy", "answer then copy", "copy then answer"])
def test_a_discard_that_lands_before_her_escalation_on_arrives_leaves_the_escalation_open(
    given: GiveBackScene, order: str
) -> None:
    """Discarded answers count for nothing in an open escalation (D-547), on any computer."""
    on = _escalation_on(given, given.fields[1], waits=order == "copy then answer")
    answered = _write(given, given.fields[0])
    given.world.arrive(*answered)
    if order == "answer then copy":
        with given.world.own.transaction():
            EscalationHandler(given.world.own).handle(on, None)
    assert given.row() == ("Being worked", None)
    _discard(given, str(answered[0].identifier))

    given.world.arrive(on)

    assert given.row() == ("Being worked", None)


@pytest.mark.parametrize("waits", [False, True])
def test_a_give_back_counts_while_her_escalation_of_the_field_waits(
    given: GiveBackScene, *, waits: bool
) -> None:
    """Her computer counts the give-back as every other one does, since her escalation waits."""
    written = given.give_back(given.fields[0], land=False)
    on = _escalation_on(given, given.fields[0], waits=waits)

    given.world.arrive(*written)

    assert len(given.given_back()) == 1
    assert given.row() == ("Issued", None)
    given.world.arrive(on)
    assert given.row() == ("Issued", None)


@pytest.mark.parametrize("foreign", ["another person", "another assignment"])
def test_an_answer_that_is_not_hers_under_this_escalation_leaves_its_field_left(
    given: GiveBackScene, *, foreign: str
) -> None:
    """Only her own answer under her escalation deals with a field of it."""
    sequence = given.scene.offer.sequences[1]
    if foreign == "another assignment":
        # Another expert escalates the same field to her again, in an escalation of its own.
        author, assignment = (
            given.specialist,
            given.scene.escalate_to(given.specialist, given.fields[1]),
        )
    else:
        author, assignment = PersonId(uuid.uuid4()), given.escalation
    given.scene.scene.seed_answer(
        author, sequence, given.scene.observation_field, assignment=assignment
    )

    given.give_back(given.fields[0])

    assert given.row() == ("Issued", None)


@pytest.mark.parametrize("waits", [False, True])
def test_her_escalation_that_waits_is_no_evidence_of_when_a_field_left(
    given: GiveBackScene, *, waits: bool
) -> None:
    """The closing stamp comes from records that arrived, so her computer derives the same one."""
    late = _write(given, given.fields[1])
    _escalation_on(given, given.fields[1], waits=waits)
    given.world.minutes += 30
    _answer(given, given.fields[0])

    given.world.arrive(*late)

    (answer,) = [each.identifier for each in late if each.type == "Answer"]
    assert given.row() == ("Complete", _arrived_at(given, str(answer)))


def test_a_give_back_of_another_escalation_moves_no_closing_stamp(tmp_path: Path) -> None:
    """The stamp is the last of this escalation's own fields to leave, and no other's."""
    with PartitionWorld.open(tmp_path) as world:
        given = GiveBackScene.issued(world, fields=2, doubts=3)
        other = given.scene.another_expert(Role.SPECIALIST)
        outside = given.scene.fields[2]
        given.scene.escalate_to(other, outside)
        answer = _answer(given, given.fields[1])
        mine = given.give_back(given.fields[0], land=False)
        world.clock.advance(dt.timedelta(minutes=10))
        world.service.give_back_field(other, outside, REASON)
        world.arrive(*world.outbox.appended[-1])

        world.arrive(*mine)

        own = str(
            world.rows(
                "SELECT given_back_at FROM give_back WHERE escalation = ?", str(given.escalation)
            )[0][0]
        )
        elsewhere = world.rows(
            "SELECT given_back_at FROM give_back WHERE escalation <> ?", str(given.escalation)
        )
        expected = max(own, _arrived_at(given, answer))
        assert str(elsewhere[0][0]) > expected
        assert given.row() == ("Complete", expected)


def test_an_answer_under_a_batch_assignment_closes_no_batch_assignment(tmp_path: Path) -> None:
    """A batch's assignment holds no escalated field, so it never closes as an escalation."""
    with PartitionWorld.open(tmp_path) as world:
        scene = ReviewScene.take(world)
        world.service.record_answer(scene.expert, scene.field, scene.value_answer())
        world.arrive(*world.outbox.appended[-1])

        rows = world.rows("SELECT state FROM assignment WHERE id = ?", str(scene.assignment))

    assert rows == [("Being worked",)]


def test_an_answer_to_a_field_outside_her_escalation_moves_no_closing_stamp(
    tmp_path: Path,
) -> None:
    """The closing stamp is the last of the escalation's own fields to leave, and no other."""
    with PartitionWorld.open(tmp_path) as world:
        given = GiveBackScene.issued(world, fields=2, doubts=3)
        outside = given.scene.offer.sequences[2]
        stranger = given.scene.scene.seed_answer(
            given.specialist, outside, given.scene.observation_field, assignment=given.escalation
        )
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = '2031-01-01T00:00:00+00:00' WHERE id = ?",
                (stranger,),
            )
        given.give_back(given.fields[0])

        last = _answer(given, given.fields[1])

        assert given.row() == ("Complete", _arrived_at(given, last))
