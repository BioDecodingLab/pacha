"""The pure rules of a conversation: who reads, in which role one writes, and what an act refuses.

Each test states a rule of UC-45 for a field built in memory, and Hypothesis generates the roles
and the states where a rule must hold for every one of them (Robust Python, Ch. 23).
"""

import datetime as dt
import uuid
from dataclasses import replace
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    Answer,
    FieldHolders,
    FieldOfASequence,
    HeldField,
    Message,
)
from pacha.shared_kernel.dtos import MediaReference, MessageDraft
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldKind,
    FieldReaders,
    FieldState,
    NotReadableBecause,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import Interval, PersonReading

_PERSON: Final = PersonId(uuid.UUID(int=1))
_OTHER: Final = PersonId(uuid.UUID(int=2))
_SEQUENCE: Final = SequenceId(uuid.UUID(int=3))
_FIELD: Final = ObservationFieldId(uuid.UUID(int=4))
_ROW: Final = FieldOfASequenceId(uuid.UUID(int=5))
_MEDIUM: Final = MediaId(uuid.UUID(int=6))
_NOW: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)

_READING_ROLES = st.frozensets(st.sampled_from(list(Role)), min_size=1)
_STATES = st.sampled_from(list(FieldState))


def _holders(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each kind of holder that a rule reads.
    readers: FieldReaders = FieldReaders.EVERY_MEMBER,
    *,
    answerers: frozenset[PersonId] = frozenset(),
    flaggers: frozenset[PersonId] = frozenset(),
    final_flaggers: frozenset[PersonId] = frozenset(),
    escalated_to: frozenset[PersonId] = frozenset(),
    review_holders: frozenset[PersonId] = frozenset(),
) -> FieldHolders:
    holding = HeldField(
        RecordId(uuid.UUID(int=11)),
        BatchId(uuid.UUID(int=12)),
        _SEQUENCE,
        _FIELD,
        Interval(_NOW, None),
    )
    return FieldHolders(
        answerers=answerers,
        escalated_to=escalated_to,
        flaggers=flaggers,
        final_flaggers=final_flaggers,
        locked_by=frozenset(),
        closed_answerers=frozenset(),
        readers=readers,
        review_holds=tuple((each, holding) for each in sorted(review_holders)),
    )


def _field(
    state: FieldState = FieldState.OPEN,
    holders: FieldHolders | None = None,
    shown_by: frozenset[PersonId] = frozenset(),
) -> FieldOfASequence:
    return FieldOfASequence(
        id=_ROW,
        state=state,
        field=_FIELD,
        sequence=_SEQUENCE,
        track=None,
        kind=FieldKind.LIST_OF_VALUES,
        values=frozenset(),
        people_values=frozenset(),
        several_values=False,
        shown_by=shown_by,
        holders=holders if holders is not None else _holders(),
        answers_still_needed=1,
        lead=0.0,
        disputed_blank=False,
        needs_another_expert=False,
        final_kind=None,
        final_number=None,
        final_under_waiver=False,
        names_sensitive_species=False,
    )


def _reading(*roles: Role, status: PersonStatus = PersonStatus.ACTIVE) -> PersonReading:
    return PersonReading(status=status, roles_in_force=frozenset(roles))


def _draft(**named: object) -> MessageDraft:
    base: dict[str, object] = {
        "sequence": _SEQUENCE,
        "field": _FIELD,
        "text": "look at photo 2",
        "addressed_to": None,
        "reply_to": None,
        "reference": None,
    }
    return MessageDraft.model_validate({**base, **named})


def _answer(**named: object) -> Answer:
    base: dict[str, object] = {
        "id": ObservationId(uuid.UUID(int=8)),
        "sequence": _SEQUENCE,
        "field_of_a_sequence": _ROW,
        "field": _FIELD,
        "track": None,
        "classified_by": _PERSON,
        "assignment": AssignmentId(uuid.UUID(int=9)),
        "classification_timestamp": _NOW,
        "answer_kind": AnswerKind.UNKNOWN,
        "values": frozenset(),
        "number_value": None,
        "comment": None,
        "time_taken": None,
        "accepted_from": frozenset(),
        "holds_people": False,
    }
    return Answer(**{**base, **named})  # type: ignore[arg-type]  # The keywords are the answer's own.


# The reading barrier ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "reading",
    [
        _reading(Role.ANNOTATOR, status=PersonStatus.INACTIVE),
        _reading(Role.COORDINATOR, status=PersonStatus.INACTIVE),
        _reading(),
    ],
    ids=["inactive annotator", "inactive coordinator", "no role in force"],
)
def test_a_person_who_is_inactive_or_holds_no_role_reads_nothing(reading: PersonReading) -> None:
    barrier = _field(FieldState.FINAL).reading_barrier_for(_PERSON, reading)

    assert barrier is NotReadableBecause.INACTIVE_OR_ACCESS_ENDED


@given(roles=_READING_ROLES, state=_STATES)
def test_an_inactive_person_reads_nothing_whatever_her_roles_or_the_field_s_state(
    roles: frozenset[Role], state: FieldState
) -> None:
    reading = PersonReading(status=PersonStatus.INACTIVE, roles_in_force=roles)

    barrier = _field(state).reading_barrier_for(_PERSON, reading)

    assert barrier is NotReadableBecause.INACTIVE_OR_ACCESS_ENDED


@given(roles=st.frozensets(st.sampled_from([Role.COORDINATOR, Role.EXPERT]), min_size=1))
def test_a_coordinator_or_an_expert_reads_an_unrestricted_field_that_is_not_final(
    roles: frozenset[Role],
) -> None:
    reading = PersonReading(status=PersonStatus.ACTIVE, roles_in_force=roles)

    assert _field(FieldState.OPEN).reading_barrier_for(_PERSON, reading) is None


@pytest.mark.parametrize(
    ("readers", "roles", "reads"),
    [
        (FieldReaders.COORDINATORS_ONLY, {Role.COORDINATOR}, True),
        (FieldReaders.COORDINATORS_ONLY, {Role.EXPERT}, False),
        (FieldReaders.COORDINATORS_ONLY, {Role.SPECIALIST}, False),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.EXPERT}, True),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.ANNOTATOR}, False),
        (FieldReaders.EVERY_MEMBER, {Role.COORDINATOR}, True),
    ],
)
def test_a_restricted_field_is_read_only_by_the_roles_that_its_mark_admits(
    readers: FieldReaders, roles: set[Role], *, reads: bool
) -> None:
    holders = _holders(readers, escalated_to=frozenset({_PERSON}))
    reading = PersonReading(status=PersonStatus.ACTIVE, roles_in_force=frozenset(roles))

    barrier = _field(FieldState.OPEN, holders).reading_barrier_for(_PERSON, reading)

    assert (barrier is None) is reads
    if not reads:
        assert barrier is NotReadableBecause.RESTRICTED_FIELD_NOT_SEEN


def test_a_specialist_reads_a_field_escalated_to_her_and_no_other() -> None:
    reading = _reading(Role.SPECIALIST)
    escalated = _field(holders=_holders(escalated_to=frozenset({_PERSON})))

    assert escalated.reading_barrier_for(_PERSON, reading) is None
    assert escalated.reading_barrier_for(_OTHER, reading) is (
        NotReadableBecause.SPECIALIST_NOT_ESCALATED_OR_NAMED
    )


def test_a_specialist_reads_a_field_held_in_a_review_batch_that_names_her_and_no_other() -> None:
    reading = _reading(Role.SPECIALIST)
    in_review = _field(holders=_holders(review_holders=frozenset({_PERSON})))

    assert in_review.reading_barrier_for(_PERSON, reading) is None
    assert in_review.reading_barrier_for(_OTHER, reading) is (
        NotReadableBecause.SPECIALIST_NOT_ESCALATED_OR_NAMED
    )


def test_an_annotator_reads_once_every_row_she_flagged_is_final() -> None:
    reading = _reading(Role.ANNOTATOR)
    holders = _holders(flaggers=frozenset({_PERSON}), final_flaggers=frozenset({_PERSON}))

    for state in FieldState:
        assert _field(state, holders).reading_barrier_for(_PERSON, reading) is None


def test_an_annotator_reads_nothing_while_a_row_she_flagged_is_not_final() -> None:
    reading = _reading(Role.ANNOTATOR)
    holders = _holders(flaggers=frozenset({_PERSON}))

    for state in FieldState:
        assert _field(state, holders).reading_barrier_for(_PERSON, reading) is (
            NotReadableBecause.ANNOTATOR_READS_ONLY_FLAGGED_FINAL_FIELD
        )


def test_an_annotator_who_flagged_nothing_reads_nothing_of_a_final_field() -> None:
    reading = _reading(Role.ANNOTATOR)
    another = _holders(flaggers=frozenset({_OTHER}), final_flaggers=frozenset({_OTHER}))

    assert _field(FieldState.FINAL, another).reading_barrier_for(_PERSON, reading) is (
        NotReadableBecause.ANNOTATOR_READS_ONLY_FLAGGED_FINAL_FIELD
    )


@given(state=_STATES)
def test_an_ml_practitioner_never_reads_whatever_the_field_s_state(state: FieldState) -> None:
    holders = _holders(flaggers=frozenset({_PERSON}), escalated_to=frozenset({_PERSON}))

    barrier = _field(state, holders).reading_barrier_for(_PERSON, _reading(Role.ML_PRACTITIONER))

    assert barrier is NotReadableBecause.ML_PRACTITIONER_NEVER_READS


def test_the_highest_role_decides_for_a_person_who_holds_several() -> None:
    both = _reading(Role.ANNOTATOR, Role.EXPERT)

    assert _field().reading_barrier_for(_PERSON, both) is None


def test_a_field_read_without_its_holders_refuses_to_guess() -> None:
    unread = replace(_field(), holders=None)

    with pytest.raises(ValueError, match="without who answered"):
        unread.reading_barrier_for(_PERSON, _reading(Role.EXPERT))


# The role in which one writes ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("roles", "answered", "role"),
    [
        ({Role.COORDINATOR}, False, Role.COORDINATOR),
        ({Role.COORDINATOR, Role.EXPERT}, False, Role.COORDINATOR),
        ({Role.COORDINATOR, Role.EXPERT}, True, Role.EXPERT),
        ({Role.COORDINATOR, Role.SPECIALIST}, True, Role.SPECIALIST),
        ({Role.EXPERT, Role.SPECIALIST}, True, Role.EXPERT),
        ({Role.EXPERT, Role.SPECIALIST}, False, Role.EXPERT),
        ({Role.EXPERT}, False, Role.EXPERT),
        ({Role.SPECIALIST}, False, Role.SPECIALIST),
    ],
)
def test_a_person_who_answered_writes_as_an_expert_or_a_specialist_and_any_other_as_her_highest(
    roles: set[Role], role: Role, *, answered: bool
) -> None:
    holders = _holders(answerers=frozenset({_PERSON}) if answered else frozenset())
    reading = PersonReading(status=PersonStatus.ACTIVE, roles_in_force=frozenset(roles))

    assert _field(holders=holders).role_writing(_PERSON, reading) is role


def test_a_person_with_no_role_that_writes_in_a_conversation_is_refused() -> None:
    with pytest.raises(InvalidInputError, match="no role that writes"):
        _field().role_writing(_PERSON, _reading(Role.ANNOTATOR, Role.ML_PRACTITIONER))


def test_a_message_keeps_what_the_draft_names_and_the_field_it_concerns() -> None:
    reply, addressee = MessageId(uuid.UUID(int=10)), _OTHER
    cited = MediaReference(medium=_MEDIUM, instant=dt.timedelta(seconds=7))
    draft = _draft(addressed_to=addressee, reply_to=reply, reference=cited)

    written = _field().write(_PERSON, draft, _reading(Role.COORDINATOR), _NOW)

    assert (written.addressed_to, written.replies_to, written.points_to) == (
        addressee,
        reply,
        _MEDIUM,
    )
    assert written.instant == dt.timedelta(seconds=7)
    assert (written.field_of_a_sequence, written.sequence, written.erased) == (
        _ROW,
        _SEQUENCE,
        False,
    )


# The erasure of a text -------------------------------------------------------------------------


def _message(*, erased: bool = False) -> Message:
    return replace(_field().write(_PERSON, _draft(), _reading(Role.EXPERT), _NOW), erased=erased)


@pytest.mark.parametrize("reason", ["", " ", "\n\t "], ids=["empty", "space", "blanks"])
def test_an_erasure_without_a_word_of_reason_is_refused(reason: str) -> None:
    with pytest.raises(InvalidInputError, match="gives no reason"):
        _message().erase(_OTHER, reason, _NOW, counted=True)


def test_an_erasure_keeps_the_reason_the_coordinator_and_the_moment() -> None:
    message = _message()

    erasure = message.erase(_OTHER, "a landowner's phone number", _NOW, counted=True)

    assert (erasure.message, erasure.erased_by, erasure.erased_at) == (message.id, _OTHER, _NOW)
    assert erasure.reason == "a landowner's phone number"
    assert erasure.body()["reason"] == "a landowner's phone number"


def test_a_text_already_erased_is_not_erased_again() -> None:
    with pytest.raises(InvalidInputError, match="already erased"):
        _message(erased=True).erase(_OTHER, "again", _NOW, counted=True)


def test_an_erasure_record_carries_no_text() -> None:
    message = replace(_message(), text="the owner's phone is 555 0101")

    erasure = message.erase(_OTHER, "a phone number", _NOW, counted=True)

    assert set(erasure.body()) == {"message", "erased_by", "erased_at", "reason", "place"}
    without_text = {key: value for key, value in message.body().items() if key != "text"}
    assert erasure.place == {**without_text, "counted": True}
    assert "555 0101" not in str(erasure.body())


# The choice to read a field early --------------------------------------------------------------


@given(state=st.sampled_from([each for each in FieldState if each is not FieldState.FINAL]))
def test_a_coordinator_shows_a_field_that_is_not_final_once(state: FieldState) -> None:
    hidden = _field(state)

    hidden.refuse_unless_hidden_from(_PERSON)
    shown = hidden.open_for(_PERSON, _NOW)

    assert (shown.field_of_a_sequence, shown.person, shown.shown_at) == (_ROW, _PERSON, _NOW)
    with pytest.raises(InvalidInputError, match="already shown"):
        _field(state, shown_by=frozenset({_PERSON})).refuse_unless_hidden_from(_PERSON)


def test_a_field_that_is_final_needs_no_choice_and_is_not_shown() -> None:
    with pytest.raises(InvalidInputError, match="Final"):
        _field(FieldState.FINAL).refuse_unless_hidden_from(_PERSON)


def test_another_coordinator_may_show_a_field_that_one_coordinator_showed() -> None:
    shown_before = _field(shown_by=frozenset({_OTHER}))

    shown_before.refuse_unless_hidden_from(_PERSON)

    assert shown_before.open_for(_PERSON, _NOW).person == _PERSON


# The opening of a reply ------------------------------------------------------------------------


def test_the_opening_of_a_reply_keeps_the_answer_and_adds_the_moment() -> None:
    answer = _answer()

    opened = answer.open_reply(_NOW)

    assert opened.reply_opened_at == _NOW
    assert replace(opened, reply_opened_at=None) == answer
    assert opened.version_body()["reply_opened_at"] == _NOW.isoformat(timespec="microseconds")


def test_the_first_opening_of_a_reply_stands() -> None:
    first = _answer().open_reply(_NOW)

    assert first.open_reply(_NOW + dt.timedelta(hours=1)) is first


def test_an_answer_never_opened_writes_no_moment() -> None:
    assert "reply_opened_at" not in _answer().version_body()
