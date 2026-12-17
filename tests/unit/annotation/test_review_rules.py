"""The pure rules of an expert's review: who may answer, who may receive, and how a holding ends.

Hypothesis generates the people, the roles and the instants, and each test states a rule that holds
for every one of them (UC-16 E7, UC-19 E1 and E6, Robust Python, Ch. 23).
"""

import datetime as dt
import uuid
from dataclasses import replace
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import Escalation, FieldHolders, FieldOfASequence, HeldField
from pacha.shared_kernel.dtos import Answer
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    FieldKind,
    FieldReaders,
    FieldState,
    PersonStatus,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import Interval, PersonReading

_PERSON: Final = PersonId(uuid.UUID(int=1))
_SEQUENCE: Final = SequenceId(uuid.UUID(int=2))
_FIELD: Final = ObservationFieldId(uuid.UUID(int=3))
_ROW: Final = FieldOfASequenceId(uuid.UUID(int=4))
_START: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_ROW_ESCALATION: Final = AssignmentId(uuid.UUID(int=7))

roles = st.frozensets(st.sampled_from(list(Role)))
statuses = st.sampled_from(list(PersonStatus))
states = st.sampled_from(list(FieldState))
readings = st.builds(PersonReading, status=statuses, roles_in_force=roles)
# Hypothesis takes naive bounds and gives each instant the zone that `timezones` names.
_EARLIEST: Final = dt.datetime(2026, 1, 1)  # noqa: DTZ001  # The bound is naive, as Hypothesis asks.
_LATEST: Final = dt.datetime(2040, 1, 1)  # noqa: DTZ001  # The bound is naive, as Hypothesis asks.
instants = st.datetimes(min_value=_EARLIEST, max_value=_LATEST, timezones=st.just(dt.UTC))


def _holders(
    readers: FieldReaders = FieldReaders.EVERY_MEMBER,
    *,
    answerers: frozenset[PersonId] = frozenset(),
    flaggers: frozenset[PersonId] = frozenset(),
    review_holds: tuple[tuple[PersonId, HeldField], ...] = (),
    escalated_to: frozenset[PersonId] = frozenset(),
) -> FieldHolders:
    return FieldHolders(
        readers=readers,
        answerers=answerers,
        flaggers=flaggers,
        final_flaggers=frozenset(),
        locked_by=frozenset(),
        review_holds=review_holds,
        escalated_to=escalated_to,
    )


def _field(
    state: FieldState = FieldState.OPEN, holders: FieldHolders | None = None
) -> FieldOfASequence:
    return FieldOfASequence(
        id=_ROW,
        sequence=_SEQUENCE,
        field=_FIELD,
        track=None,
        kind=FieldKind.LIST_OF_VALUES,
        several_values=False,
        state=state,
        lead=0.0,
        answers_still_needed=1,
        final_kind=None,
        final_number=None,
        disputed_blank=False,
        needs_another_expert=False,
        final_under_waiver=False,
        names_sensitive_species=False,
        shown_by=frozenset(),
        values=frozenset(),
        people_values=frozenset(),
        holders=holders,
    )


@given(reading=readings, state=states)
def test_only_an_active_person_with_a_fitting_role_answers_a_field(
    reading: PersonReading, state: FieldState
) -> None:
    roles_held = reading.roles_in_force
    answers = _field(state).can_be_answered_by(reading)

    if reading.status is not PersonStatus.ACTIVE:
        assert not answers
    elif Role.EXPERT in roles_held:
        assert answers
    elif Role.SPECIALIST in roles_held:
        assert answers == (state is not FieldState.FINAL)
    else:
        assert not answers


@given(reading=readings, answered=st.booleans(), flagged=st.booleans())
def test_the_first_applicable_reason_refuses_a_person_who_cannot_receive_a_field(
    reading: PersonReading,
    *,
    answered: bool,
    flagged: bool,
) -> None:
    a_field = _field(
        holders=_holders(
            FieldReaders.COORDINATORS_ONLY,
            answerers=frozenset({_PERSON}) if answered else frozenset(),
            flaggers=frozenset({_PERSON}) if flagged else frozenset(),
        )
    )
    held = reading.roles_in_force
    expected = next(
        (
            reason
            for applies, reason in (
                (reading.status is not PersonStatus.ACTIVE, RefusalReason.PERSON_INACTIVE),
                (
                    Role.EXPERT not in held and Role.SPECIALIST not in held,
                    RefusalReason.ROLE_MISSING,
                ),
                (Role.COORDINATOR not in held, RefusalReason.FIELD_NOT_VISIBLE),
                (flagged, RefusalReason.ALREADY_FLAGGED),
                (answered, RefusalReason.ALREADY_ANSWERED),
            )
            if applies
        ),
        None,
    )

    assert a_field.refusal_for(_PERSON, reading) is expected


def test_a_person_who_may_read_and_has_not_answered_receives_the_field() -> None:
    reading = PersonReading(status=PersonStatus.ACTIVE, roles_in_force=frozenset({Role.EXPERT}))

    assert _field(holders=_holders()).refusal_for(_PERSON, reading) is None


@given(
    start=instants,
    ended_at=instants,
)
def test_the_end_of_a_holding_never_comes_before_its_start(
    start: dt.datetime, ended_at: dt.datetime
) -> None:
    first = HeldField(
        RecordId(uuid.UUID(int=5)),
        BatchId(uuid.UUID(int=6)),
        _SEQUENCE,
        _FIELD,
        Interval(start, None),
    )

    ended = first.ended(ended_at)

    assert ended.period.start == start
    assert ended.period.end is not None
    assert ended.period.end >= ended.period.start
    assert ended.period.end == max(start, ended_at)
    assert (ended.held, first.held) == (False, True)
    assert ended.supersedes == first.id
    assert ended.id != first.id
    assert (ended.review_batch, ended.sequence, ended.field) == (
        first.review_batch,
        first.sequence,
        first.field,
    )


@given(
    identifiers=st.sets(st.integers(min_value=1, max_value=10**9), min_size=1, max_size=8),
    days=st.one_of(st.none(), st.integers(min_value=1, max_value=365)),
)
def test_an_escalation_writes_each_field_it_holds_once_and_in_order(
    identifiers: set[int], days: int | None
) -> None:
    rows = {FieldOfASequenceId(uuid.UUID(int=number)) for number in identifiers}
    fields = {replace(_field(), id=row) for row in rows}
    limit = None if days is None else dt.timedelta(days=days)

    escalation = Escalation.create(_PERSON, _PERSON, _START, fields, limit)

    written = escalation.body()["escalated_fields"]
    assert written == sorted(str(row) for row in rows)
    assert escalation.state is AssignmentState.ISSUED
    assert escalation.body()["time_limit"] == (None if days is None else days * 86_400 * 10**6)
    assert escalation.change_body()["assignment"] == str(escalation.id)


def _holding(number: int) -> HeldField:
    return HeldField(
        RecordId(uuid.UUID(int=number)),
        BatchId(uuid.UUID(int=number)),
        _SEQUENCE,
        _FIELD,
        Interval(_START, None),
    )


def test_the_holding_that_ends_is_the_one_of_her_review_batch() -> None:
    other = PersonId(uuid.UUID(int=90))
    a_field = _field(
        holders=_holders(review_holds=((other, _holding(10)), (_PERSON, _holding(11))))
    )

    ended = a_field.end_hold(_PERSON, _START + dt.timedelta(hours=1))

    assert ended.supersedes == RecordId(uuid.UUID(int=11))


def test_a_field_is_held_by_the_people_of_its_review_batches_and_escalations_only() -> None:
    other, third = PersonId(uuid.UUID(int=90)), PersonId(uuid.UUID(int=91))
    a_field = _field(
        holders=_holders(review_holds=((other, _holding(10)),), escalated_to=frozenset({_PERSON}))
    )

    assert a_field.held_by(other)
    assert a_field.held_by(_PERSON)
    assert not a_field.held_by(third)


def test_a_person_who_holds_no_field_in_a_review_batch_ends_no_holding() -> None:
    other = PersonId(uuid.UUID(int=90))
    a_field = _field(
        holders=_holders(review_holds=((other, _holding(10)),), escalated_to=frozenset({_PERSON}))
    )

    with pytest.raises(LookupError):
        a_field.end_hold(_PERSON, _START)


def test_an_answer_that_comes_through_no_assignment_is_refused() -> None:
    answer = Answer(
        kind=AnswerKind.NOT_VISIBLE, value=None, rank=None, count=None, comment=None, tracks=()
    )

    with pytest.raises(InvalidInputError):
        _field().save_answer(_PERSON, answer, None, made_at=_START)


def test_a_field_that_nobody_read_the_holders_of_refuses_to_say_who_holds_it() -> None:
    unread = _field()
    reading = PersonReading(status=PersonStatus.ACTIVE, roles_in_force=frozenset({Role.EXPERT}))

    with pytest.raises(ValueError, match="without who answered or holds it"):
        unread.held_by(_PERSON)
    with pytest.raises(ValueError, match="without who answered or holds it"):
        unread.refusal_for(_PERSON, reading)
    with pytest.raises(ValueError, match="without who answered or holds it"):
        unread.has_locked_answer_by(_PERSON)
    with pytest.raises(ValueError, match="without who answered or holds it"):
        unread.end_hold(_PERSON, _START)


def test_an_escalation_holds_the_fields_that_its_holder_did_not_hand_on() -> None:
    kept, gone = FieldOfASequenceId(uuid.UUID(int=21)), FieldOfASequenceId(uuid.UUID(int=22))
    escalation = Escalation(
        _ROW_ESCALATION,
        _PERSON,
        _PERSON,
        _START,
        escalated_fields=frozenset({kept, gone}),
        handed_on=frozenset({gone}),
    )

    assert escalation.holds(kept)
    assert not escalation.holds(gone)
    assert not escalation.holds(FieldOfASequenceId(uuid.UUID(int=23)))


def test_an_escalation_refuses_to_hand_on_a_field_that_it_never_held() -> None:
    held = FieldOfASequenceId(uuid.UUID(int=21))

    with pytest.raises(ValueError, match="never held"):
        Escalation(
            _ROW_ESCALATION,
            _PERSON,
            _PERSON,
            _START,
            escalated_fields=frozenset({held}),
            handed_on=frozenset({FieldOfASequenceId(uuid.UUID(int=22))}),
        )
