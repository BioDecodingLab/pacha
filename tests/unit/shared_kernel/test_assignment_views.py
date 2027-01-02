"""Unit tests of the views that tell Media when an assignment's media arrive and leave.

Each test arranges Annotation's rows in its own data folder, as Annotation's subscriber writes
them, and reads them through the kernel's read-only views and Media's adapter over them (D-1038,
D-1057). A take brings its media only once it has arrived and while its assignment is Issued or
Being worked (UC-01 main.4, E9.1). The files leave once the assignment ends, and every sequence
that the batch held counts, a freed one included (UC-06 V5).
"""

import datetime as dt
import uuid

import pytest

from pacha.annotation.domain import BatchAssignment
from pacha.media.adapters import AnnotationAssignments
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState, MembershipEnd
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, PersonId, RecordId, SequenceId
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import AssignmentView, BatchView
from tests.support.module_files import ModuleFiles

ISSUED_AT = dt.datetime(2030, 3, 4, 9, 0, tzinfo=dt.UTC)
ARRIVED_AT = dt.datetime(2030, 3, 4, 9, 5, tzinfo=dt.UTC)
_ENDED = (
    AssignmentState.COMPLETE,
    AssignmentState.HANDED_BACK,
    AssignmentState.REASSIGNED,
    AssignmentState.CANCELLED,
)


def _take(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A seeded take has these parts.
    files: ModuleFiles,
    holder: PersonId,
    batch: BatchId,
    state: AssignmentState,
    *,
    arrived: bool = True,
    covers: SequenceId | None = None,
) -> None:
    # Annotation keeps the take's arrival in the column of its covered sequences, which stays
    # without one while the take's file waits for its stamp (BatchAssignment.column).
    take = AssignmentId(uuid.uuid4())
    arrival = ArrivalKey(ARRIVED_AT, RecordId(uuid.UUID(str(take)))) if arrived else None
    column = BatchAssignment(
        take,
        holder,
        holder,
        ISSUED_AT,
        kind=AssignmentKind.ANNOTATION,
        batch=batch,
        covered_sequences=frozenset({covers or SequenceId(uuid.uuid4())}),
        arrival=arrival,
    ).column()
    row = {"id": take, "holder": holder, "assigned_by": holder, "state": state}
    files.arrange(Module.ANNOTATION, "assignment", row)
    covered = {"id": take, "batch": batch, "covered_sequences": column}
    files.arrange(Module.ANNOTATION, "batch_assignment", covered)


def _is_open(files: ModuleFiles, holder: PersonId, batch: BatchId) -> bool:
    view = AssignmentView(files.owner_file(Module.ANNOTATION))
    return view.is_open(holder, batch)


def _assignments(files: ModuleFiles) -> AnnotationAssignments:
    annotation = files.owner_file(Module.ANNOTATION)
    return AnnotationAssignments(AssignmentView(annotation), BatchView(annotation))


def _new() -> tuple[PersonId, BatchId]:
    return PersonId(uuid.uuid4()), BatchId(uuid.uuid4())


def test_a_person_without_a_take_of_the_batch_holds_no_open_assignment(
    module_files: ModuleFiles,
) -> None:
    holder, batch = _new()
    other, _ = _new()
    _take(module_files, other, batch, AssignmentState.ISSUED)

    assert not _is_open(module_files, holder, batch)


def test_a_take_that_waits_for_its_arrival_opens_no_assignment(module_files: ModuleFiles) -> None:
    holder, batch = _new()
    _take(module_files, holder, batch, AssignmentState.ISSUED, arrived=False)

    assert not _is_open(module_files, holder, batch)


@pytest.mark.parametrize("state", [AssignmentState.ISSUED, AssignmentState.BEING_WORKED])
def test_an_arrived_take_issued_or_being_worked_stays_open(
    module_files: ModuleFiles, state: AssignmentState
) -> None:
    holder, batch = _new()
    _take(module_files, holder, batch, state)

    assert _is_open(module_files, holder, batch)
    assert _assignments(module_files).is_open(holder, batch)


@pytest.mark.parametrize("state", _ENDED)
def test_an_arrived_take_whose_assignment_ended_is_no_longer_open(
    module_files: ModuleFiles, state: AssignmentState
) -> None:
    holder, batch = _new()
    _take(module_files, holder, batch, state)

    assert not _is_open(module_files, holder, batch)
    assert not _assignments(module_files).is_open(holder, batch)


def test_an_open_take_of_another_batch_leaves_this_batch_closed(module_files: ModuleFiles) -> None:
    holder, batch = _new()
    _take(module_files, holder, BatchId(uuid.uuid4()), AssignmentState.BEING_WORKED)

    assert not _is_open(module_files, holder, batch)


@pytest.mark.parametrize("arrived", [True, False], ids=["arrived", "waiting"])
def test_a_completed_sequence_counts_as_covered_once_the_take_arrived(
    module_files: ModuleFiles, *, arrived: bool
) -> None:
    (holder, batch), completed = _new(), SequenceId(uuid.uuid4())
    _take(module_files, holder, batch, AssignmentState.ISSUED, arrived=arrived, covers=completed)
    stay = {"batch": batch, "sequence": completed, "held": False}
    module_files.arrange(
        Module.ANNOTATION,
        "batch_membership",
        {**stay, "freed_because": MembershipEnd.COMPLETE},
    )

    covered = _assignments(module_files).completed_sequences_covered(holder, batch)

    assert covered == ({completed} if arrived else set())


def test_a_batch_has_held_its_freed_sequences_and_its_released_doubtful_fields(
    module_files: ModuleFiles,
) -> None:
    batch, review = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())
    kept, freed, doubted, released = (SequenceId(uuid.uuid4()) for _ in range(4))
    for sequence, held in ((kept, True), (freed, False)):
        row = {"batch": batch, "sequence": sequence, "held": held}
        module_files.arrange(Module.ANNOTATION, "batch_membership", row)
    for sequence, held in ((doubted, True), (released, False)):
        [field] = module_files.arrange(
            Module.ANNOTATION, "field_of_a_sequence", {"sequence": sequence}
        )
        row = {"review_batch": review, "field_of_a_sequence": field, "held": held}
        module_files.arrange(Module.ANNOTATION, "held_field", row)
    assignments = _assignments(module_files)

    assert assignments.sequences_of(batch) == {kept}
    assert assignments.sequences_ever_in(batch) == {kept, freed}
    assert assignments.sequences_of(review) == {doubted}
    assert assignments.sequences_ever_in(review) == {doubted, released}
    assert assignments.sequences_ever_in(BatchId(uuid.uuid4())) == set()
