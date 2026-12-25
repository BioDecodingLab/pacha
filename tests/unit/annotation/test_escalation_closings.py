"""The closings of an escalation: her time limit, a cancellation and a replacement.

Each test arranges an escalation of two doubtful fields, which wait in the review queue, to a
specialist. It closes the escalation through the service and lands the records as the cloud store
hands them back (UC-19 E5.1, E10.1; UC-07 V1, V2). The world's folder goes with the test.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.domain import Answer, Escalation, RemovalRecord, Track
from pacha.annotation.doubt_reads import DoubtKey, DoubtRows, RowInReview
from pacha.annotation.escalation_reads import EscalationReads
from pacha.annotation.escalation_records import held_fields
from pacha.annotation.review_reads import ReviewReads
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldReaders,
    FieldState,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, make_record
from tests.support.annotation import KEY, PartitionWorld
from tests.support.clock import START
from tests.support.give_backs import LIMIT, GiveBackScene
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

REASON = "la especialista está de viaje"
MINUTE = dt.timedelta(minutes=1)
SECOND = dt.timedelta(seconds=1)


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    """Open a world whose review batch holds two doubtful fields, and close it after."""
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world, doubts=2)


@pytest.fixture
def given(queue: ReviewQueue) -> GiveBackScene:
    """Escalate both doubtful fields to a specialist."""
    scene = queue.scene
    specialist = scene.another_expert(Role.SPECIALIST)
    escalation = scene.escalate_to(specialist, *scene.fields, time_limit=LIMIT)
    return GiveBackScene(scene, specialist, escalation, scene.fields)


def _land(world: PartitionWorld, *records: Record) -> None:
    # The records arrive after the trusted time, so that a time limit reads their stamps as the
    # notaries would set them (D-371).
    world.minutes = max(world.minutes, (world.clock.now() - START) // MINUTE)
    world.arrive(*records)


def _state(given: GiveBackScene, assignment: AssignmentId) -> str:
    ((state,),) = given.world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
    return str(state)


def _sender(given: GiveBackScene) -> PersonId:
    ((sender,),) = given.world.rows(
        "SELECT assigned_by FROM assignment WHERE id = ?", str(given.escalation)
    )
    return PersonId(uuid.UUID(str(sender)))


def _answer(given: GiveBackScene, person: PersonId, field: FieldOfASequenceId) -> None:
    given.world.service.record_answer(person, field, given.scene.value_answer())
    _land(given.world, *given.world.outbox.appended[-1])


def _person(given: GiveBackScene, role: Role = Role.SPECIALIST) -> PersonId:
    return given.scene.another_expert(role)


def _end_the_doubt_of_the_first_field(queue: ReviewQueue) -> None:
    # A coordinator discards the flag that made the first field doubtful (UC-19 E7).
    votes = ReviewVotes(queue)
    flag = votes.flag(queue.flagger, "the ears are hidden")
    coordinator = queue.scene.another_expert(Role.COORDINATOR)
    queue.world.arrive(votes.discard(coordinator, flag))


def _remove_the_animal_of_the_first_field(queue: ReviewQueue) -> None:
    # An annotator removes the animal that they drew and flagged, so no answer is left on the
    # first field (UC-02 V6.1). The two records are those that clear_proposals writes.
    flag = ReviewVotes(queue).flag(queue.flagger, "the ears are hidden")
    assignment = AssignmentId(uuid.uuid4())
    with queue.world.own.transaction() as connection:
        # A removal counts only while the assignment of the removed work is open (D-370).
        connection.execute(
            "INSERT INTO assignment (id, issued_at, kind, state, holder, assigned_by)"
            " VALUES (?, ?, 'annotation', 'Issued', ?, ?)",
            (str(assignment), to_column(START), str(queue.flagger), str(queue.flagger)),
        )
        connection.execute("UPDATE answer SET assignment = ? WHERE id = ?", (str(assignment), flag))
    removals = (
        RemovalRecord(RecordId(uuid.UUID(flag)), removes=Answer.record_type),
        RemovalRecord(
            RecordId(queue.scene.track), removes=Track.record_type, assignment=assignment
        ),
    )
    queue.world.arrive(
        *(
            make_record(
                queue.world.clock,
                record_type=RemovalRecord.record_type,
                version=1,
                author=queue.flagger,
                key=KEY,
                body=removal.body(),
            )
            for removal in removals
        )
    )


def _handed_on_to(record: Record) -> object:
    # The fields of the new escalation that a reassignment's record holds.
    escalation = record.body["escalation"]
    assert isinstance(escalation, dict)
    return escalation["escalated_fields"]


def _pass_the_limit(given: GiveBackScene, offset: dt.timedelta = SECOND) -> list[Record]:
    # The computer of a coordinator reads the limit and hands the assignment back.
    world = given.world
    world.people.keys[KEY] = _person(given, Role.COORDINATOR)
    ((issued,),) = world.rows(
        "SELECT issued_at FROM assignment WHERE id = ?", str(given.escalation)
    )
    moment = dt.datetime.fromisoformat(str(issued)) + LIMIT + offset
    world.clock.advance(moment - world.clock.now())
    with world.outbox.held() as written:
        world.service.hand_back_overdue_assignments(moment)
    return list(written)


def _cancel(
    given: GiveBackScene,
    discarded: set[ObservationFieldId] | None = None,
    *,
    coordinator: PersonId | None = None,
) -> list[Record]:
    given.world.clock.advance(MINUTE)
    with given.world.outbox.held() as written:
        given.world.service.cancel_assignment(
            coordinator or _person(given, Role.COORDINATOR),
            given.escalation,
            REASON,
            discarded or set(),
        )
    return list(written)


def _replace(
    given: GiveBackScene,
    new_holder: PersonId,
    discarded: set[ObservationFieldId] | None = None,
    *,
    coordinator: PersonId | None = None,
) -> list[Record]:
    given.world.clock.advance(MINUTE)
    with given.world.outbox.held() as written:
        given.world.service.reassign_assignment(
            coordinator or _person(given, Role.COORDINATOR),
            given.escalation,
            new_holder,
            REASON,
            discarded or set(),
        )
    return list(written)


_CLOSINGS: dict[str, tuple[str, Callable[[GiveBackScene], list[Record]]]] = {
    "time limit": ("Handed back", _pass_the_limit),
    "cancellation": ("Cancelled", _cancel),
    "replacement": ("Reassigned", lambda given: _replace(given, _person(given))),
}


def _close_by(
    given: GiveBackScene, act: str, discarded: set[ObservationFieldId] | None = None
) -> None:
    """Close the escalation by the coordinator's act, a cancellation or a replacement."""
    if act == "cancel":
        _cancel(given, discarded)
    else:
        _replace(given, _person(given), discarded)


@pytest.mark.parametrize(("state", "close"), list(_CLOSINGS.values()), ids=list(_CLOSINGS))
def test_a_closing_frees_the_unanswered_field_and_keeps_her_answer(
    given: GiveBackScene, state: str, close: Callable[[GiveBackScene], list[Record]]
) -> None:
    """Only the field that she has not answered leaves her (UC-19 E5.1, E10.1)."""
    answered, left = given.fields
    _answer(given, given.specialist, answered)

    _land(given.world, *close(given))

    assert _state(given, given.escalation) == state
    assert given.world.rows("SELECT counted FROM answer") == [(1,)]
    with pytest.raises(errors.AssignmentNoLongerOpen):
        given.world.service.record_answer(given.specialist, left, given.scene.value_answer())


@pytest.mark.parametrize(("state", "close"), list(_CLOSINGS.values()), ids=list(_CLOSINGS))
def test_an_answer_that_arrives_after_a_closing_stays_in_the_history_uncounted(
    given: GiveBackScene, state: str, close: Callable[[GiveBackScene], list[Record]]
) -> None:
    """She saved it before she heard of the closing, and it arrives after it (UC-19 E5.1)."""
    _, left = given.fields
    with given.world.outbox.held() as written:
        given.world.service.record_answer(given.specialist, left, given.scene.value_answer())

    _land(given.world, *close(given))
    _land(given.world, *written)

    assert _state(given, given.escalation) == state
    assert given.world.rows("SELECT counted FROM answer") == [(0,)]


@pytest.mark.parametrize(
    ("offset", "handed_back"), [(-SECOND, False), (dt.timedelta(0), False), (SECOND, True)]
)
def test_an_escalation_is_handed_back_only_after_its_last_instant(
    given: GiveBackScene, offset: dt.timedelta, *, handed_back: bool
) -> None:
    """The limit passes strictly after its last instant (D-511, UC-19 E5.1)."""
    written = _pass_the_limit(given, offset)

    assert [each.type for each in written] == (["HandBack"] if handed_back else [])


@pytest.mark.parametrize("cancel_first", [True, False], ids=["cancel first", "replace first"])
def test_the_first_closing_to_arrive_wins(given: GiveBackScene, *, cancel_first: bool) -> None:
    """A later closing changes nothing, and a replacement that lost issues nothing (D-370)."""
    cancelled, replaced = _cancel(given), _replace(given, _person(given))
    first, second = (cancelled, replaced) if cancel_first else (replaced, cancelled)

    _land(given.world, *first, *second)

    assert _state(given, given.escalation) == ("Cancelled" if cancel_first else "Reassigned")
    assert given.world.rows("SELECT COUNT(*) FROM assignment_closing") == [(1,)]
    escalations = given.world.rows("SELECT COUNT(*) FROM escalation")
    assert escalations == [(1,) if cancel_first else (2,)]


@pytest.mark.parametrize("act", ["cancel", "replace"])
def test_a_coordinators_closing_keeps_who_made_it_when_and_why(
    given: GiveBackScene, act: str
) -> None:
    """The record is the coordinator's, and the closing keeps the time and reason (Q3, Q4)."""
    coordinator = _person(given, Role.COORDINATOR)
    if act == "cancel":
        (record,) = _cancel(given, coordinator=coordinator)
    else:
        (record,) = _replace(given, _person(given), coordinator=coordinator)
    closed_at = given.world.clock.now()

    _land(given.world, record)

    assert record.author == coordinator
    assert given.world.rows(
        "SELECT c.closed_at, COALESCE(x.reason, r.reason) FROM assignment_closing c"
        " LEFT JOIN cancellation x ON x.id = c.id LEFT JOIN reassignment r ON r.id = c.id"
    ) == [(to_column(closed_at), REASON)]


def test_a_replacement_issues_an_escalation_of_the_fields_left_to_the_person_named(
    given: GiveBackScene,
) -> None:
    """The coordinator issues it, and the time limit of the person named starts (Q8, D-544)."""
    answered, left = given.fields
    _answer(given, given.specialist, answered)
    named = _person(given)
    given.world.time_limits.days[named] = 3
    coordinator = _person(given, Role.COORDINATOR)

    (record,) = _replace(given, named, coordinator=coordinator)
    _land(given.world, record)

    assert given.world.rows(
        "SELECT holder, assigned_by, state, time_limit, issued_at FROM assignment WHERE id = ?",
        str(record.identifier),
    ) == [
        (
            str(named),
            str(coordinator),
            "Issued",
            dt.timedelta(days=3) // dt.timedelta(microseconds=1),
            to_column(record.time),
        )
    ]
    assert given.world.rows(
        "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
        str(record.identifier),
    ) == [(str(left),)]
    _answer(given, named, left)
    assert _state(given, AssignmentId(record.identifier)) == "Complete"


@pytest.mark.parametrize("flagged", [False, True], ids=["answered", "flagged"])
def test_a_field_that_the_person_named_dealt_with_stays_out_of_her_escalation(
    queue: ReviewQueue, given: GiveBackScene, *, flagged: bool
) -> None:
    """She receives no field that she answered or flagged (UC-19 E6)."""
    dealt_with, left = given.fields
    named = _person(given)
    votes = ReviewVotes(queue)
    if flagged:
        votes.flag(named, "the tail is hidden", row=dealt_with)
    else:
        votes.cast(named, given.scene.values[0], role=Role.ANNOTATOR, row=dealt_with)

    (record,) = _replace(given, named)

    assert _handed_on_to(record) == [str(left)]


def test_a_field_that_the_holder_gave_back_stays_out_of_the_new_escalation(
    given: GiveBackScene,
) -> None:
    """A given-back field waits in the review queue, so nobody else receives it (UC-19 E8.2)."""
    _, left = given.fields
    given.give_back()

    (record,) = _replace(given, _person(given))

    assert _handed_on_to(record) == [str(left)]


def test_a_replacement_hands_on_the_fields_of_the_named_escalation_alone(
    queue: ReviewQueue,
) -> None:
    """The specialist keeps the field of their other escalation (UC-19 E10.1)."""
    scene = queue.scene
    specialist = scene.another_expert(Role.SPECIALIST)
    first, second = scene.fields
    escalation = scene.escalate_to(specialist, first, time_limit=LIMIT)
    scene.escalate_to(specialist, second, time_limit=LIMIT)
    given = GiveBackScene(scene, specialist, escalation, (first,))

    (record,) = _replace(given, _person(given))

    assert _handed_on_to(record) == [str(first)]


def test_an_answer_that_has_not_arrived_takes_no_field_from_the_new_escalation(
    given: GiveBackScene,
) -> None:
    """Every computer reads the fields left from the records that arrived (C52 of D-1079)."""
    _, left = given.fields
    # The answer waits in the outbox of this computer, which holds its rows already.
    given.world.service.record_answer(given.specialist, left, given.scene.value_answer())

    (record,) = _replace(given, _person(given))

    assert _handed_on_to(record) == sorted(str(each) for each in given.fields)


def test_a_field_whose_doubt_ended_stays_out_of_the_new_escalation(
    queue: ReviewQueue, given: GiveBackScene
) -> None:
    """Only the field that still waits is handed on (UC-19 E7, E10.1)."""
    _, left = given.fields
    # The second field holds an answer, so only its entry of the review queue keeps it open.
    ReviewVotes(queue).cast(queue.flagger, given.scene.values[0], role=Role.ANNOTATOR, row=left)
    _end_the_doubt_of_the_first_field(queue)

    (record,) = _replace(given, _person(given))

    assert _handed_on_to(record) == [str(left)]


@pytest.mark.parametrize(
    "end_the_doubt",
    [_end_the_doubt_of_the_first_field, _remove_the_animal_of_the_first_field],
    ids=["flag discarded", "answers removed"],
)
def test_a_person_who_answered_every_field_that_still_waits_cannot_take_over(
    queue: ReviewQueue, given: GiveBackScene, end_the_doubt: Callable[[ReviewQueue], None]
) -> None:
    """The field whose doubt ended is no work for them, so X3 refuses the replacement."""
    _, left = given.fields
    named = _person(given)
    ReviewVotes(queue).cast(named, given.scene.values[0], role=Role.ANNOTATOR, row=left)
    end_the_doubt(queue)

    with pytest.raises(errors.PersonHasNothingLeftInBatch):
        _replace(given, named)


def test_a_replaced_escalation_completes_once_the_doubt_of_its_field_ends(
    queue: ReviewQueue, given: GiveBackScene
) -> None:
    """The new escalation arrived with its reassignment, so a later record completes it (E7.1)."""
    _answer(given, given.specialist, given.fields[1])
    (record,) = _replace(given, _person(given))
    _land(given.world, record)

    _end_the_doubt_of_the_first_field(queue)

    assert _state(given, AssignmentId(record.identifier)) == "Complete"


@pytest.mark.parametrize(
    ("person", "refusal"),
    [
        ("inactive", errors.PersonMayNotHoldBatch),
        ("annotator", errors.PersonMayNotHoldBatch),
        ("answered", errors.PersonHasNothingLeftInBatch),
    ],
)
def test_a_replacement_is_refused_for_a_person_who_cannot_receive_the_fields(
    queue: ReviewQueue, given: GiveBackScene, person: str, refusal: type[Exception]
) -> None:
    """X1 and X3 of reassign_assignment read the escalation's fields (UC-19 E6)."""
    named = _person(given, Role.ANNOTATOR if person == "annotator" else Role.SPECIALIST)
    if person == "inactive":
        given.world.people.give(named, Role.SPECIALIST, status=PersonStatus.INACTIVE)
    if person == "answered":
        for each in given.fields:
            ReviewVotes(queue).cast(named, given.scene.values[0], role=Role.ANNOTATOR, row=each)

    with pytest.raises(refusal):
        _replace(given, named)


@pytest.mark.parametrize("act", ["cancel", "replace"])
def test_a_discard_of_fields_is_refused_for_an_escalation(given: GiveBackScene, act: str) -> None:
    """An escalation has no batch, so it asks no field whose answers could be discarded."""
    discarded = {given.scene.observation_field}

    with pytest.raises(InvalidInputError):
        _close_by(given, act, discarded)

    assert _state(given, given.escalation) == "Issued"


def test_a_replacement_takes_no_field_from_the_coordinator_who_made_it(
    given: GiveBackScene,
) -> None:
    """A coordinator who also holds a field as an expert keeps it (UC-19 E10.1)."""
    _, left = given.fields
    coordinator = _person(given, Role.EXPERT)
    given.world.clock.advance(MINUTE)
    hers = given.scene.escalation_record(coordinator, left)
    _land(given.world, hers)

    _land(given.world, *_replace(given, _person(given), coordinator=coordinator))

    holders = {
        holder for _, _, holder, _ in held_fields(given.world.own.connection, field=str(left))
    }
    assert str(coordinator) in holders

    # Her answer then completes her escalation at its arrival, not at the replacement.
    _answer(given, coordinator, left)

    ((state, completed_at),) = given.world.rows(
        "SELECT state, completed_at FROM assignment WHERE id = ?", str(hers.identifier)
    )
    ((arrived_at,),) = given.world.rows(
        "SELECT arrived_at FROM observation WHERE field_of_a_sequence = ?", str(left)
    )
    assert (state, completed_at) == ("Complete", arrived_at)


def test_no_read_counts_a_replacement_as_an_escalation_of_the_coordinator(
    given: GiveBackScene,
) -> None:
    """The coordinator passed no field on, whichever read asks (UC-16 V6.1, UC-19 E4, V4)."""
    _, left = given.fields
    coordinator = given.scene.expert
    _land(given.world, *_replace(given, _person(given), coordinator=coordinator))
    with given.world.own.transaction() as connection:
        connection.execute("UPDATE field_of_a_sequence SET needs_another_expert = 1")
    connection = given.world.own.connection
    ((sequence, observation_field),) = given.world.rows(
        "SELECT sequence, field FROM field_of_a_sequence WHERE id = ?", str(left)
    )
    doubt = DoubtKey(
        SequenceId(uuid.UUID(str(sequence))),
        ObservationFieldId(uuid.UUID(str(observation_field))),
    )
    row = RowInReview(
        left, doubt, FieldState.OPEN, 1, needs_another_expert=True, waits_in_queue=True
    )

    reads = ReviewReads(connection)
    assert reads.latest_escalation(coordinator, given.fields) is None
    assert reads.progress_of(given.scene.assignment, coordinator) == (0, 0)
    assert not EscalationReads(connection).holding_end(coordinator, left).escalated_by_her
    passed_on = DoubtRows(connection).work_on([row])[doubt].escalations
    assert {person for _, person in passed_on} == {_sender(given)}


def test_the_expert_who_escalated_follows_the_field_through_each_replacement(
    given: GiveBackScene,
) -> None:
    """The outcome names who holds the field now, not who was replaced (UC-19 main.2, E10.1)."""
    sender = _sender(given)
    _land(given.world, *_replace(given, _person(given)))
    ((second,),) = given.world.rows("SELECT replacement FROM reassignment")
    given.escalation = AssignmentId(uuid.UUID(str(second)))
    named = _person(given)

    (record,) = _replace(given, named)
    _land(given.world, record)

    latest = ReviewReads(given.world.own.connection).latest_escalation(sender, given.fields)
    assert latest == (AssignmentId(record.identifier), named)


def test_the_read_ends_when_a_forged_replacement_names_the_escalation_that_it_closes(
    given: GiveBackScene,
) -> None:
    """The walk through the replacements ends even on a record that makes a loop (RF-5)."""
    (record,) = _replace(given, _person(given))
    looped = {**record.body, "replacement": str(given.escalation)}
    _land(given.world, record.model_copy(update={"body": looped}))
    connection = given.world.own.connection
    # A walk that never ends stops here with an error, so the run does not hang.
    connection.set_progress_handler(lambda: 1, 100_000)

    latest = ReviewReads(connection).latest_escalation(_sender(given), given.fields)

    assert latest == (given.escalation, given.specialist)


def test_a_person_who_may_not_see_a_field_left_cannot_take_over(given: GiveBackScene) -> None:
    """X1 of reassign_assignment reads the readers of each field left (UC-19 E6)."""
    named = _person(given)
    with given.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ?", (FieldReaders.COORDINATORS_ONLY,)
        )

    with pytest.raises(errors.PersonMayNotHoldBatch):
        _replace(given, named)


@pytest.mark.parametrize("act", ["cancel", "replace"])
def test_a_closed_escalation_is_neither_cancelled_nor_replaced(
    given: GiveBackScene, act: str
) -> None:
    """An act on a closed assignment breaks P4 or P5 and writes nothing."""
    _land(given.world, *_cancel(given))
    written = len(given.world.outbox.appended)

    with pytest.raises(ValueError, match="only an open one"):
        _close_by(given, act)

    assert len(given.world.outbox.appended) == written


@pytest.mark.parametrize("fields", [None, []])
def test_a_reassignment_that_holds_no_escalation_closes_the_old_one_alone(
    given: GiveBackScene, fields: list[str] | None
) -> None:
    """A body without an escalation or a field issues nothing and holds back no record (D-370)."""
    (record,) = _replace(given, _person(given))
    body = {key: value for key, value in record.body.items() if key != "escalation"}
    if fields is not None:
        escalation = record.body["escalation"]
        assert isinstance(escalation, dict)
        body["escalation"] = {**escalation, "escalated_fields": [*fields]}

    _land(given.world, record.model_copy(update={"body": body}))

    assert _state(given, given.escalation) == "Reassigned"
    assert given.world.rows("SELECT COUNT(*) FROM escalation") == [(1,)]


def test_a_closed_escalation_refuses_to_be_reassigned(given: GiveBackScene) -> None:
    """The escalation guards its own state, apart from the check of the command (C9 of D-1066)."""
    field = FieldOfASequenceId(uuid.uuid4())
    escalation = Escalation(
        AssignmentId(uuid.uuid4()),
        _person(given),
        _sender(given),
        START,
        escalated_fields=frozenset({field}),
    )
    escalation.state = AssignmentState.CANCELLED

    with pytest.raises(ValueError, match="only an open one"):
        escalation.reassign(
            _person(given),
            _person(given, Role.COORDINATOR),
            "travels",
            fields={field},
            time_limit=None,
            reassigned_at=START,
        )
