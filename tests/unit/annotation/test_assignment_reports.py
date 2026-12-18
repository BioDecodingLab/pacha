"""The rules that shape what a person and a coordinator read of assignments (UC-05, UC-42)."""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.annotation.assignment_reports import (
    AnswerRow,
    AssignmentLine,
    in_report_order,
    is_past_notice,
    offered_reasons,
    reached_at_of,
    sequences_answered,
    time_left,
    waits_in_the_outbox,
)
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState, HandBackReason
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PersonId,
    SequenceId,
)

NOW = dt.datetime(2030, 3, 1, 12, 0, tzinfo=dt.UTC)
ISSUED = NOW - dt.timedelta(days=40)


def _seq(number: int) -> SequenceId:
    return SequenceId(uuid.UUID(int=number))


def _field(number: int) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(int=number))


def _person(number: int) -> PersonId:
    return PersonId(uuid.UUID(int=number))


def a_line(
    state: AssignmentState = AssignmentState.BEING_WORKED,
    *,
    last_answer: dt.datetime | None = None,
    limit: dt.timedelta | None = None,
) -> AssignmentLine:
    """Describe an assignment that was issued forty days before the report."""
    return AssignmentLine(
        assignment=AssignmentId(uuid.UUID(int=1)),
        kind=AssignmentKind.ANNOTATION,
        state=state,
        holder=_person(1),
        issued_by=_person(1),
        issued_at=ISSUED,
        reached_at=ISSUED,
        last_answer_at=last_answer,
        time_limit=limit,
        batch=None,
    )


def test_an_annotator_is_never_offered_the_reason_that_only_a_time_limit_gives() -> None:
    """Only PACHA hands a specialist's assignment back for her time (UC-05 V4, D-511)."""
    plain = offered_reasons(None)
    limited = offered_reasons(dt.timedelta(days=30))
    assert HandBackReason.HER_TIME_RAN_OUT not in plain
    assert HandBackReason.HER_TIME_RAN_OUT in limited
    assert set(limited) - set(plain) == {HandBackReason.HER_TIME_RAN_OUT}
    assert plain[0] is HandBackReason.NO_TIME


def test_an_answer_counts_once_for_its_sequence_or_for_its_field() -> None:
    """Two fields of one sequence make one answered sequence and two answered fields."""
    rows = [
        AnswerRow(_seq(1), _field(1), counted=True, arrived=True),
        AnswerRow(_seq(1), _field(2), counted=True, arrived=True),
        AnswerRow(_seq(2), _field(3), counted=False, arrived=True),
    ]
    assert sequences_answered(rows, review=False) == 1
    assert sequences_answered(rows, review=True) == 2


def test_the_outbox_warns_while_one_answer_has_no_arrival() -> None:
    """One answer still on its way is enough to warn her (UC-05 main.2, D-483)."""
    sent = AnswerRow(_seq(1), _field(1), counted=True, arrived=True)
    waiting = AnswerRow(_seq(2), _field(1), counted=True, arrived=False)
    assert waits_in_the_outbox([sent, waiting])
    assert not waits_in_the_outbox([sent])
    assert not waits_in_the_outbox([])


@pytest.mark.parametrize(
    ("days", "hours", "marked"), [(13, 23, False), (14, 0, True), (30, 0, True)]
)
def test_the_notice_marks_an_assignment_from_the_day_it_is_reached(
    days: int, hours: int, *, marked: bool
) -> None:
    """The report marks an assignment silent for the notice's days, the 14th day included."""
    line = a_line(last_answer=NOW - dt.timedelta(days=days, hours=hours))
    assert is_past_notice(line, NOW) is marked


def test_an_assignment_with_no_answer_counts_its_days_from_its_issue() -> None:
    """Hugo's silence starts when the assignment was issued, as the notice of UC-07 V6 does."""
    assert is_past_notice(a_line(), NOW)
    assert not is_past_notice(a_line(), NOW, idle_days=41)


@pytest.mark.parametrize(
    "state",
    [
        AssignmentState.COMPLETE,
        AssignmentState.HANDED_BACK,
        AssignmentState.REASSIGNED,
        AssignmentState.CANCELLED,
    ],
)
def test_a_closed_assignment_is_never_marked_and_keeps_no_time(state: AssignmentState) -> None:
    """Only a working assignment waits for an answer or runs against a limit."""
    line = a_line(state, limit=dt.timedelta(days=60))
    assert not is_past_notice(line, NOW)
    assert time_left(line, NOW) is None


def test_a_time_limit_leaves_what_has_not_run_and_never_less_than_zero() -> None:
    """A limit of 44 days issued 40 days ago leaves 4 days; a lapsed one leaves none."""
    assert time_left(a_line(limit=dt.timedelta(days=44)), NOW) == dt.timedelta(days=4)
    assert time_left(a_line(limit=dt.timedelta(days=10)), NOW) == dt.timedelta(0)
    assert time_left(a_line(), NOW) is None


def test_an_assignment_reached_its_state_at_the_moment_that_the_state_names() -> None:
    """A period filter reads the opening of a working assignment and the closing of a closed one."""
    opened, done, closed = (ISSUED + dt.timedelta(days=n) for n in (1, 2, 3))
    states = AssignmentState
    assert reached_at_of(states.ISSUED, ISSUED, opened, done, closed) == ISSUED
    assert reached_at_of(states.BEING_WORKED, ISSUED, opened, done, closed) == opened
    assert reached_at_of(states.COMPLETE, ISSUED, opened, done, closed) == done
    assert reached_at_of(states.HANDED_BACK, ISSUED, opened, done, closed) == closed
    assert reached_at_of(states.BEING_WORKED, ISSUED, None, None, None) == ISSUED


def test_the_report_orders_by_the_holder_when_read_by_person_and_by_the_code_by_batch() -> None:
    """Two holders on two batches come in opposite orders when read the one way or the other."""
    lines = [
        (dataclasses.replace(a_line(), holder=holder), code)
        for holder, code in ((_person(1), "Z"), (_person(2), "Y"))
    ]
    assert [line.holder for line, _ in in_report_order(lines, by_person=True)] == [
        _person(1),
        _person(2),
    ]
    assert [line.holder for line, _ in in_report_order(lines, by_person=False)] == [
        _person(2),
        _person(1),
    ]
    # Two holders of one batch follow the holder, and then the issue.
    shared = [
        (dataclasses.replace(a_line(), holder=holder), "Y") for holder in (_person(2), _person(1))
    ]
    assert [line.holder for line, _ in in_report_order(shared, by_person=False)] == [
        _person(1),
        _person(2),
    ]
