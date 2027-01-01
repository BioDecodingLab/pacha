"""The rules of a take, on the domain classes alone: the room check, the roles and the assignment.

Each test builds the objects it needs, makes one call and asserts one rule (C18 of D-1066). The
rules come from UC-01 and from D-593 for the room, D-955 for the roles that may answer a field,
D-521 for an answer that a coordinator discarded and D-235 for the derived kind and state.
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    ROOM_FLOOR_BYTES,
    Batch,
    BatchAssignment,
    DiskReading,
    OpenField,
    room_check,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchDifficulty,
    BatchKind,
    BatchState,
    FieldReaders,
    Role,
)
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey

_NADIA = PersonId(uuid.UUID(int=1))
_KURT = PersonId(uuid.UUID(int=2))
_NOW = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_SEQUENCE = SequenceId(uuid.UUID(int=10))
_FIELD = ObservationFieldId(uuid.UUID(int=11))
_BATCH = BatchId(uuid.UUID(int=12))
_GIB = 1024**3


def _batch(kind: BatchKind = BatchKind.ANNOTATION) -> Batch:
    return Batch(_BATCH, BatchCode("S26-0102-0012"), None, BatchDifficulty.EASY, kind=kind)


def _open(
    *,
    readers: FieldReaders = FieldReaders.EVERY_MEMBER,
    answered_by: frozenset[PersonId] = frozenset(),
) -> OpenField:
    return OpenField(_SEQUENCE, _FIELD, readers, answered_by)


def _disk(free: int) -> DiskReading:
    # The room rules read only the free bytes; the name and size pass through to the result.
    return DiskReading(name="/", size=10**13, free=free)


@pytest.mark.parametrize(
    ("free", "media", "fits"),
    [
        # 3.0 GB free leave 1.0 GB above the floor (UC-01 E5, second example).
        (ROOM_FLOOR_BYTES + _GIB, _GIB - 1, True),
        (ROOM_FLOOR_BYTES + _GIB, _GIB, True),
        (ROOM_FLOOR_BYTES + _GIB, _GIB + 1, False),
        # At the floor nothing is free, so only a batch with no media fits.
        (ROOM_FLOOR_BYTES, 0, True),
        (ROOM_FLOOR_BYTES, 1, False),
        # Below the floor the room is zero, never negative (UC-01 E5, first example).
        (ROOM_FLOOR_BYTES - 1, 1, False),
        (_GIB, 1, False),
    ],
)
def test_the_room_check_counts_only_what_lies_above_the_two_gigabyte_floor(
    *, free: int, media: int, fits: bool
) -> None:
    checked = room_check(media, _disk(free))

    assert (checked.media_size <= checked.free_above_floor) is fits
    assert checked.media_size == media


@given(
    media=st.integers(min_value=0, max_value=10**12),
    free=st.integers(min_value=0, max_value=10**12),
)
def test_the_room_above_the_floor_is_the_free_space_less_the_floor_and_never_negative(
    media: int, free: int
) -> None:
    checked = room_check(media, _disk(free))

    assert checked.free_above_floor == max(0, free - ROOM_FLOOR_BYTES)
    assert checked.free_above_floor >= 0
    assert (checked.disk_name, checked.disk_size, checked.free_room) == ("/", 10**13, free)


@pytest.mark.parametrize(
    ("readers", "roles", "may"),
    [
        (FieldReaders.EVERY_MEMBER, {Role.ANNOTATOR}, True),
        (FieldReaders.COORDINATORS_ONLY, {Role.ANNOTATOR}, False),
        (FieldReaders.COORDINATORS_ONLY, {Role.ANNOTATOR, Role.EXPERT}, False),
        (FieldReaders.COORDINATORS_ONLY, {Role.ANNOTATOR, Role.COORDINATOR}, True),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.ANNOTATOR}, False),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.EXPERT}, True),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.SPECIALIST}, True),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.COORDINATOR}, True),
    ],
)
def test_a_restricted_field_is_answered_only_by_the_roles_the_coordinators_allowed(
    *, readers: FieldReaders, roles: set[Role], may: bool
) -> None:
    assert may_answer(readers, roles) is may


def test_a_field_waits_for_a_person_who_has_not_answered_it_and_may_answer_it() -> None:
    waiting = _open(answered_by=frozenset({_KURT}))

    assert waiting.waits_for(_NADIA, {Role.ANNOTATOR})
    assert not waiting.waits_for(_KURT, {Role.ANNOTATOR})
    assert not _open(readers=FieldReaders.COORDINATORS_ONLY).waits_for(_NADIA, {Role.ANNOTATOR})


def test_a_batch_can_be_taken_while_a_field_waits_for_the_person() -> None:
    batch = _batch()
    batch.open_fields = (_open(),)

    assert batch.can_be_taken_by(_NADIA, {Role.ANNOTATOR})


@pytest.mark.parametrize(
    "change",
    ["off the offer", "cancelled", "complete", "no field", "answered by her", "restricted"],
)
def test_a_batch_cannot_be_taken_when_nothing_is_left_that_she_may_answer(change: str) -> None:
    batch = _batch()
    batch.open_fields = (_open(),)
    if change == "off the offer":
        batch.on_offer = False
    elif change == "cancelled":
        batch.state = BatchState.CANCELLED
    elif change == "complete":
        batch.state = BatchState.COMPLETE
    elif change == "no field":
        batch.open_fields = ()
    elif change == "answered by her":
        batch.open_fields = (_open(answered_by=frozenset({_NADIA})),)
    else:
        batch.open_fields = (_open(readers=FieldReaders.COORDINATORS_ONLY),)

    assert not batch.can_be_taken_by(_NADIA, {Role.ANNOTATOR})


def test_one_open_field_is_enough_when_another_was_answered_by_her() -> None:
    batch = _batch()
    batch.open_fields = (_open(answered_by=frozenset({_NADIA})), _open())

    assert batch.can_be_taken_by(_NADIA, {Role.ANNOTATOR})


@pytest.mark.parametrize(
    ("kind", "role", "assignment"),
    [
        (BatchKind.ANNOTATION, Role.ANNOTATOR, AssignmentKind.ANNOTATION),
        (BatchKind.REVIEW, Role.EXPERT, AssignmentKind.REVIEW),
    ],
)
def test_each_kind_of_batch_needs_its_own_role_and_makes_its_own_kind_of_assignment(
    kind: BatchKind, role: Role, assignment: AssignmentKind
) -> None:
    batch = _batch(kind)

    assert (batch.needed_role(), batch.assignment_kind()) == (role, assignment)


def test_a_take_names_the_person_as_holder_and_issuer_and_covers_the_batch_sequences() -> None:
    batch = _batch()
    batch.held_sequences = frozenset({_SEQUENCE})
    identifier = AssignmentId(uuid.UUID(int=20))

    taken = batch.take(_NADIA, identifier=identifier, issued_at=_NOW)

    assert (taken.id, taken.holder, taken.assigned_by, taken.issued_at) == (
        identifier,
        _NADIA,
        _NADIA,
        _NOW,
    )
    assert (taken.batch, taken.covered_sequences) == (_BATCH, {_SEQUENCE})
    assert (taken.kind, taken.state, taken.opened_at, taken.completed_at) == (
        AssignmentKind.ANNOTATION,
        AssignmentState.ISSUED,
        None,
        None,
    )


def test_a_batch_that_holds_no_sequence_makes_no_assignment() -> None:
    with pytest.raises(ValueError, match="covers no sequence"):
        _batch().take(_NADIA, identifier=AssignmentId(uuid.UUID(int=20)), issued_at=_NOW)


def test_a_batch_links_the_assignment_that_names_it_and_refuses_another() -> None:
    batch = _batch()
    batch.held_sequences = frozenset({_SEQUENCE})
    taken = batch.take(_NADIA, identifier=AssignmentId(uuid.UUID(int=20)), issued_at=_NOW)

    batch.add_assignment(taken)

    assert batch.assignments == {taken.id}
    other = Batch(
        BatchId(uuid.UUID(int=99)),
        BatchCode("S26-0102-0099"),
        None,
        BatchDifficulty.EASY,
        kind=BatchKind.ANNOTATION,
    )
    with pytest.raises(ValueError, match="not"):
        other.add_assignment(taken)


@pytest.mark.parametrize("limit", [dt.timedelta(0), dt.timedelta(seconds=-1)])
def test_an_assignment_refuses_a_time_limit_that_is_not_positive(limit: dt.timedelta) -> None:
    with pytest.raises(ValueError, match="positive"):
        BatchAssignment(
            AssignmentId(uuid.UUID(int=20)),
            _NADIA,
            _KURT,
            _NOW,
            kind=AssignmentKind.ANNOTATION,
            batch=_BATCH,
            covered_sequences=frozenset({_SEQUENCE}),
            time_limit=limit,
        )


def test_the_body_of_a_take_holds_what_the_design_sets_and_leaves_out_what_it_derives() -> None:
    taken = BatchAssignment.create(
        _NADIA,
        _NADIA,
        _NOW,
        batch=_BATCH,
        identifier=AssignmentId(uuid.UUID(int=20)),
        kind=AssignmentKind.ANNOTATION,
        covered_sequences=frozenset({_SEQUENCE}),
    )

    assert taken.body() == {
        "batch": str(_BATCH),
        "holder": str(_NADIA),
        "assigned_by": str(_NADIA),
        "issued_at": "2030-01-07T09:30:00.000000+00:00",
        "time_limit": None,
        "covered_sequences": [str(_SEQUENCE)],
    }


@given(
    sequences=st.frozensets(st.uuids().map(SequenceId), min_size=1, max_size=8),
    arrives=st.booleans(),
    minute=st.integers(min_value=0, max_value=10_000),
    record=st.uuids().map(RecordId),
)
def test_the_column_of_a_take_reads_back_its_sequences_and_its_arrival(
    *, sequences: frozenset[SequenceId], arrives: bool, minute: int, record: RecordId
) -> None:
    arrival = ArrivalKey(_NOW + dt.timedelta(minutes=minute), record) if arrives else None
    taken = BatchAssignment(
        AssignmentId(uuid.UUID(int=20)),
        _NADIA,
        _NADIA,
        _NOW,
        kind=AssignmentKind.ANNOTATION,
        batch=_BATCH,
        covered_sequences=sequences,
        arrival=arrival,
    )

    assert BatchAssignment.read_column(taken.column()) == (sequences, arrival)
