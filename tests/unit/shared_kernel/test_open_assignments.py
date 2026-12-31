"""Unit tests of the view that lists a person's assignments: those open, and all of them (UC-36).

Each test arranges Annotation's rows in its own data folder, as Annotation's subscriber writes
them, and reads them through the kernel's read-only view (D-1038, D-1057). An assignment is open
from its issue until its end, so the arrival of its record changes nothing here. ``is_open``, which
Media reads, waits for that arrival, and test_assignment_views.py tests it.
"""

import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.dtos import AssignmentSummary
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey, Interval
from pacha.shared_kernel.views import AssignmentView
from tests.support.module_files import ModuleFiles

_ISSUED_AT: Final = dt.datetime(2030, 3, 4, 9, 0, tzinfo=dt.UTC)
_ARRIVAL: Final = ArrivalKey(_ISSUED_AT + dt.timedelta(minutes=5), RecordId(uuid.UUID(int=1)))
_HOLDER: Final = PersonId(uuid.UUID(int=2))
_COORDINATOR: Final = PersonId(uuid.UUID(int=3))
_CODE: Final = BatchCode("L-0007")
_LOWER_CODE: Final = BatchCode("L-0001")
_HIGHER_CODE: Final = BatchCode("L-0009")


def _day(number: int) -> dt.datetime:
    """Give the instant that lies a number of days after the issue, or before it when negative."""
    return _ISSUED_AT + dt.timedelta(days=number)


def _batch(files: ModuleFiles, code: BatchCode = _CODE) -> BatchId:
    [batch] = files.arrange(Module.ANNOTATION, "batch", {"code": code})
    return BatchId(uuid.UUID(batch))


def _assign(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword each.
    files: ModuleFiles,
    *,
    holder: PersonId = _HOLDER,
    state: AssignmentState = AssignmentState.ISSUED,
    issued_at: dt.datetime = _ISSUED_AT,
    arrival: ArrivalKey | None = _ARRIVAL,
    number: int = 1,
) -> BatchAssignment:
    """Assign a new batch of three sequences, and give the assignment as Annotation holds it.

    The number gives the assignment's identifier, so a test sets the order of the identifiers.
    """
    assignment = BatchAssignment(
        AssignmentId(uuid.UUID(int=number)),
        holder,
        _COORDINATOR,
        issued_at,
        kind=AssignmentKind.ANNOTATION,
        batch=_batch(files),
        covered_sequences=frozenset(SequenceId(uuid.uuid4()) for _ in range(3)),
        arrival=arrival,
    )
    row = {
        "id": assignment.id,
        "holder": holder,
        "assigned_by": _COORDINATOR,
        "issued_at": issued_at,
        "kind": assignment.kind,
        "state": state,
    }
    files.arrange(Module.ANNOTATION, "assignment", row)
    covered = {
        "id": assignment.id,
        "batch": assignment.batch,
        "covered_sequences": assignment.column(),
    }
    files.arrange(Module.ANNOTATION, "batch_assignment", covered)
    return assignment


def _hold(files: ModuleFiles, batch: BatchId, field: str, period: Interval[dt.datetime]) -> None:
    """Give a review batch a doubtful field, which leaves the batch when the period ends."""
    row = {
        "review_batch": batch,
        "field_of_a_sequence": field,
        "period": period,
        "held": period.end is None,
    }
    files.arrange(Module.ANNOTATION, "held_field", row)


def _escalate(
    files: ModuleFiles,
    *fields: str,
    state: AssignmentState = AssignmentState.ISSUED,
    issued_at: dt.datetime = _ISSUED_AT,
    arrived: bool = True,
) -> AssignmentId:
    row = {
        "holder": _HOLDER,
        "assigned_by": _COORDINATOR,
        "issued_at": issued_at,
        "kind": AssignmentKind.ESCALATION,
        "state": state,
    }
    [escalation] = files.arrange(Module.ANNOTATION, "assignment", row)
    files.arrange(Module.ANNOTATION, "escalation", {"id": escalation, "arrived": arrived})
    escalated = [{"escalation": escalation, "field_of_a_sequence": field} for field in fields]
    files.arrange(Module.ANNOTATION, "escalation_escalated_fields", *escalated)
    return AssignmentId(uuid.UUID(escalation))


def _open_of(files: ModuleFiles) -> list[AssignmentSummary]:
    return AssignmentView(files.owner_file(Module.ANNOTATION)).open_of(_HOLDER)


def test_a_person_without_an_assignment_holds_none_open(module_files: ModuleFiles) -> None:
    _assign(module_files, holder=_COORDINATOR)

    assert _open_of(module_files) == []


@pytest.mark.parametrize("state", [AssignmentState.ISSUED, AssignmentState.BEING_WORKED])
def test_an_open_assignment_is_listed_with_its_batch_its_state_and_its_sequences(
    module_files: ModuleFiles, state: AssignmentState
) -> None:
    assignment = _assign(module_files, state=state)

    assert _open_of(module_files) == [
        AssignmentSummary(
            assignment=assignment.id,
            batch=assignment.batch,
            code=_CODE,
            kind=AssignmentKind.ANNOTATION,
            state=state,
            sequences_left=None,
            media_size=None,
            holder=_HOLDER,
            sequence_count=3,
        )
    ]


@pytest.mark.parametrize(
    "state",
    [
        AssignmentState.COMPLETE,
        AssignmentState.HANDED_BACK,
        AssignmentState.REASSIGNED,
        AssignmentState.CANCELLED,
    ],
)
def test_an_ended_assignment_is_not_listed(
    module_files: ModuleFiles, state: AssignmentState
) -> None:
    _assign(module_files, state=state)

    assert _open_of(module_files) == []


def test_an_assignment_whose_record_has_not_arrived_is_open(module_files: ModuleFiles) -> None:
    waiting = _assign(module_files, arrival=None)

    assert [summary.assignment for summary in _open_of(module_files)] == [waiting.id]


def test_the_oldest_issue_comes_first(module_files: ModuleFiles) -> None:
    # The identifiers run against the issues, so an order by identifier alone fails.
    late = _assign(module_files, issued_at=_day(2), number=1)
    first = _assign(module_files, issued_at=_ISSUED_AT, number=3)
    middle = _assign(module_files, issued_at=_day(1), number=2)

    assert [summary.assignment for summary in _open_of(module_files)] == [
        first.id,
        middle.id,
        late.id,
    ]


def test_assignments_of_one_instant_come_in_the_order_of_their_identifiers(
    module_files: ModuleFiles,
) -> None:
    """One act of a coordinator may give a person several batches (UC-07)."""
    second = _assign(module_files, number=2)
    first = _assign(module_files, number=1)

    assert [summary.assignment for summary in _open_of(module_files)] == [first.id, second.id]


def test_an_escalation_is_listed_with_the_review_batch_that_its_field_left(
    module_files: ModuleFiles,
) -> None:
    """The batch held the field through the row of another animal (UC-16 V4)."""
    # The field left the first batch and another batch still holds it, whose code comes first.
    left, holding = _batch(module_files), _batch(module_files, _LOWER_CODE)
    asked = {"sequence": uuid.uuid4(), "field": uuid.uuid4()}
    [held, escalated] = module_files.arrange(
        Module.ANNOTATION, "field_of_a_sequence", asked, {**asked, "track": uuid.uuid4()}
    )
    _hold(module_files, holding, held, Interval(_day(-9), None))
    _hold(module_files, left, held, Interval(_day(-9), _ISSUED_AT))

    escalation = _escalate(module_files, escalated)

    assert _open_of(module_files) == [
        AssignmentSummary(
            assignment=escalation,
            batch=left,
            code=_CODE,
            kind=AssignmentKind.ESCALATION,
            state=AssignmentState.ISSUED,
            sequences_left=None,
            media_size=None,
            holder=_HOLDER,
            sequence_count=None,
        )
    ]


def test_an_escalation_names_the_last_review_batch_that_its_field_left(
    module_files: ModuleFiles,
) -> None:
    """A specialist gave the field back, and the next review batch took it (UC-19 E8)."""
    first, last = _batch(module_files, _LOWER_CODE), _batch(module_files)
    [field] = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {})
    _hold(module_files, first, field, Interval(_day(-9), _day(-5)))
    _escalate(module_files, field, state=AssignmentState.HANDED_BACK, issued_at=_day(-5))
    _hold(module_files, last, field, Interval(_day(-2), _ISSUED_AT))

    _escalate(module_files, field)

    assert [summary.batch for summary in _open_of(module_files)] == [last]


def test_an_escalation_of_one_animal_names_the_batch_that_this_animal_left(
    module_files: ModuleFiles,
) -> None:
    """A coordinator replaced the holder after a later batch lost another animal (UC-19 E10)."""
    left, later = _batch(module_files), _batch(module_files, _HIGHER_CODE)
    of_one_field = {"sequence": uuid.uuid4(), "field": uuid.uuid4()}
    [animal, other_animal] = module_files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {**of_one_field, "track": uuid.uuid4()},
        {**of_one_field, "track": uuid.uuid4()},
    )
    # Both batches keep the row of the other animal, since a holding names one row for them all.
    _hold(module_files, left, other_animal, Interval(_day(-9), _day(-5)))
    _escalate(module_files, animal, state=AssignmentState.REASSIGNED, issued_at=_day(-5))
    _hold(module_files, later, other_animal, Interval(_day(-4), _day(-2)))
    _escalate(module_files, other_animal, state=AssignmentState.COMPLETE, issued_at=_day(-2))

    _escalate(module_files, animal)

    assert [summary.batch for summary in _open_of(module_files)] == [left]


@pytest.mark.parametrize("other_left_at", [_day(-1), _day(1)])
def test_an_escalation_names_the_batch_that_its_field_left_when_another_held_it_from_one_instant(
    module_files: ModuleFiles, other_left_at: dt.datetime
) -> None:
    """Both batches belong to one experts' check, which starts them together (UC-47 V6)."""
    left, other = _batch(module_files), _batch(module_files, _LOWER_CODE)
    [field] = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {})
    _hold(module_files, left, field, Interval(_day(-9), _ISSUED_AT))
    _hold(module_files, other, field, Interval(_day(-9), other_left_at))
    _escalate(module_files, field, state=AssignmentState.COMPLETE, issued_at=other_left_at)

    _escalate(module_files, field)

    assert [summary.batch for summary in _open_of(module_files)] == [left]


# The fields left the batch at the issue when its expert escalated them, and earlier when the
# holder of an escalation passed them on or was replaced (UC-19 main.2, E10).
@pytest.mark.parametrize("left_at", [_day(-1), _ISSUED_AT])
def test_a_review_batch_that_took_a_field_after_the_escalation_does_not_name_it(
    module_files: ModuleFiles, left_at: dt.datetime
) -> None:
    """The holder gave one field back and keeps the other, so the escalation is open (UC-19 E8)."""
    left, later = _batch(module_files), _batch(module_files, _HIGHER_CODE)
    [kept, given_back] = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {}, {})
    for field in (kept, given_back):
        _hold(module_files, left, field, Interval(_day(-9), left_at))
    _hold(module_files, later, given_back, Interval(_day(3), _day(4)))

    _escalate(module_files, kept, given_back)

    assert [summary.batch for summary in _open_of(module_files)] == [left]


def test_each_escalation_names_the_review_batch_of_its_own_field(
    module_files: ModuleFiles,
) -> None:
    """One of the two escalations waits for its record to arrive, and it is open too."""
    # The batch with the lower code held the count here and the species in another sequence, so
    # it names the escalation of the species as soon as the read mixes fields or sequences.
    of_species, of_count = _batch(module_files), _batch(module_files, _LOWER_CODE)
    sequence, species = uuid.uuid4(), uuid.uuid4()
    [species_here, count_here, species_elsewhere] = module_files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {"sequence": sequence, "field": species},
        {"sequence": sequence, "field": uuid.uuid4()},
        {"sequence": uuid.uuid4(), "field": species},
    )
    held = Interval(_day(-9), _ISSUED_AT)
    _hold(module_files, of_species, species_here, held)
    _hold(module_files, of_count, count_here, held)
    _hold(module_files, of_count, species_elsewhere, held)

    arrived = _escalate(module_files, species_here)
    waiting = _escalate(module_files, count_here, arrived=False)

    assert {summary.assignment: summary.batch for summary in _open_of(module_files)} == {
        arrived: of_species,
        waiting: of_count,
    }


def test_an_escalation_of_fields_from_two_review_batches_names_the_lower_code(
    module_files: ModuleFiles,
) -> None:
    higher, lower = _batch(module_files), _batch(module_files, _LOWER_CODE)
    fields = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {}, {})
    for batch, field in zip((higher, lower), fields, strict=True):
        _hold(module_files, batch, field, Interval(_day(-9), _ISSUED_AT))

    _escalate(module_files, *fields)

    assert [summary.batch for summary in _open_of(module_files)] == [lower]


def test_an_escalation_stays_listed_when_its_field_left_the_review_batch_after_the_issue(
    module_files: ModuleFiles,
) -> None:
    """A holding never ends before its start, also when the trusted time went back (D-371)."""
    batch = _batch(module_files)
    [field] = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {})
    _hold(module_files, batch, field, Interval(_day(1), _day(1)))

    _escalate(module_files, field)

    assert [summary.batch for summary in _open_of(module_files)] == [batch]


def test_an_escalation_whose_field_no_review_batch_held_is_left_out(
    module_files: ModuleFiles,
) -> None:
    """An expert escalates only a field that she holds, so no such escalation exists (UC-19)."""
    [never_held] = module_files.arrange(Module.ANNOTATION, "field_of_a_sequence", {})
    _escalate(module_files, never_held)

    assert _open_of(module_files) == []


def test_every_assignment_of_a_person_is_listed_with_its_state_newest_issue_first(
    module_files: ModuleFiles,
) -> None:
    states = tuple(AssignmentState)
    held = [
        _assign(module_files, state=state, issued_at=_day(number), number=number)
        for number, state in enumerate(states, start=1)
    ]
    _assign(module_files, holder=_COORDINATOR, number=len(states) + 1)

    listed = AssignmentView(module_files.owner_file(Module.ANNOTATION)).held_by(_HOLDER)

    assert [(summary.assignment, summary.batch, summary.state) for summary in listed] == [
        (assignment.id, assignment.batch, state)
        for assignment, state in reversed(list(zip(held, states, strict=True)))
    ]


def test_of_two_assignments_issued_at_one_instant_the_later_identifier_comes_first(
    module_files: ModuleFiles,
) -> None:
    # Two reads of one record must give one order, so the identifier breaks the tie.
    first, second = (_assign(module_files, number=number) for number in (1, 2))

    listed = AssignmentView(module_files.owner_file(Module.ANNOTATION)).held_by(_HOLDER)

    assert [summary.assignment for summary in listed] == [second.id, first.id]
