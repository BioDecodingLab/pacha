"""Unit tests of what Annotation's views give of the work on some sequences (UC-13 Retrieve, E3).

The Field register shows a deployment's sequences by state, and it warns before a deletion how
many answers stop counting and which open batches hold the sequences. Each test arranges the rows
of Annotation's file as its commands and its subscriber write them, and reads them back through
the kernel's views (D-1038, D-1057).
"""

import uuid
from typing import Final

import pytest

from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import (
    AnswerState,
    BatchState,
    FieldState,
    MembershipEnd,
    SequenceState,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchCode, ObservationFieldId, SequenceId
from pacha.shared_kernel.views import AnswerView, BatchView, FieldOfASequenceView
from tests.support.clock import START
from tests.support.module_files import ModuleFiles

SPECIES: Final = ObservationFieldId(uuid.UUID(int=1))
SEX: Final = ObservationFieldId(uuid.UUID(int=2))
ANNOTATION: Final = Module.ANNOTATION


def _sequences(count: int) -> list[SequenceId]:
    return [SequenceId(uuid.uuid4()) for _ in range(count)]


def _field(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names what it needs.
    files: ModuleFiles,
    sequence: SequenceId,
    state: FieldState,
    *,
    field: ObservationFieldId = SPECIES,
    track: uuid.UUID | None = None,
    waits: bool = False,
) -> str:
    """Write the row of one field of a sequence, which arrived unless it waits."""
    row = {
        "sequence": sequence,
        "field": field,
        "state": state,
        "track": track,
        "arrived_at": None if waits else START,
    }
    [identifier] = files.arrange(ANNOTATION, "field_of_a_sequence", row)
    return identifier


def _end_track(files: ModuleFiles, track: uuid.UUID, *, waits: bool = False) -> None:
    """Remove a track, as its annotator does; a removal that waits counts nowhere yet."""
    row = {"removed": track, "arrived_at": None if waits else START}
    files.arrange(ANNOTATION, "removal_record", row)


def _batch(files: ModuleFiles, code: str, state: BatchState = BatchState.OPEN) -> str:
    [batch] = files.arrange(ANNOTATION, "batch", {"code": code, "state": state})
    return batch


def _batch_asking(
    files: ModuleFiles,
    *fields: ObservationFieldId,
    state: BatchState = BatchState.OPEN,
    waits: bool = False,
) -> str:
    """Write an annotation batch that asks the fields."""
    batch = _batch(files, "B26-0903-4f2a", state)
    files.arrange(ANNOTATION, "annotation_batch", {"id": batch, "arrived": not waits})
    asked = ({"annotation_batch": batch, "observation_field": field} for field in fields)
    files.arrange(ANNOTATION, "annotation_batch_asked_fields", *asked)
    return batch


def _hold(
    files: ModuleFiles,
    batch: str,
    *sequences: SequenceId,
    freed_because: MembershipEnd | None = None,
    waits: bool = False,
) -> None:
    """Put sequences in an annotation batch, which holds them until it frees them."""
    stay = {
        "batch": batch,
        "held": freed_because is None,
        "freed_because": freed_because,
        "arrived": not waits,
    }
    stays = ({**stay, "sequence": sequence} for sequence in sequences)
    files.arrange(ANNOTATION, "batch_membership", *stays)


def _doubt(files: ModuleFiles, batch: str, field: str, *, held: bool = True) -> None:
    """Put a doubtful field of a sequence in a review batch."""
    row = {"review_batch": batch, "field_of_a_sequence": field, "held": held}
    files.arrange(ANNOTATION, "held_field", row)


def _answer(
    files: ModuleFiles,
    field: str,
    *,
    state: AnswerState = AnswerState.CURRENT,
    counted: bool = True,
    waits: bool = False,
) -> None:
    """Write one person's answer to one field of a sequence."""
    observation = {"field_of_a_sequence": field, "arrived_at": None if waits else START}
    [identifier] = files.arrange(ANNOTATION, "observation", observation)
    files.arrange(ANNOTATION, "answer", {"id": identifier, "state": state, "counted": counted})


def _counts(files: ModuleFiles, *sequences: SequenceId) -> dict[SequenceState, int]:
    view = FieldOfASequenceView(files.owner_file(ANNOTATION))
    return {each.state: each.count for each in view.state_counts(sequences)}


def test_the_sequences_asked_for_are_counted_by_state_in_the_order_of_the_states(
    module_files: ModuleFiles,
) -> None:
    fresh, half, first, second, elsewhere = _sequences(5)
    batch = _batch_asking(module_files, SPECIES, SEX)
    _hold(module_files, batch, fresh, half, first, second, elsewhere)
    _field(module_files, half, FieldState.FINAL)
    for complete in (first, second, elsewhere):
        _field(module_files, complete, FieldState.FINAL)
        _field(module_files, complete, FieldState.FINAL, field=SEX)
    view = FieldOfASequenceView(module_files.owner_file(ANNOTATION))

    counts = view.state_counts([first, fresh, second, half])

    assert counts == [
        SequenceStateCount(state=SequenceState.UNANNOTATED, count=1),
        SequenceStateCount(state=SequenceState.OPEN, count=1),
        SequenceStateCount(state=SequenceState.COMPLETE, count=2),
    ]


def test_each_sequence_is_judged_by_the_fields_that_its_own_batch_asks(
    module_files: ModuleFiles,
) -> None:
    asked_the_species, asked_the_sex_too = _sequences(2)
    for sequence in (asked_the_species, asked_the_sex_too):
        _field(module_files, sequence, FieldState.FINAL)
    _hold(module_files, _batch_asking(module_files, SPECIES), asked_the_species)
    _hold(module_files, _batch_asking(module_files, SPECIES, SEX), asked_the_sex_too)

    counts = _counts(module_files, asked_the_species, asked_the_sex_too)

    assert counts == {SequenceState.OPEN: 1, SequenceState.COMPLETE: 1}


def test_a_sequence_whose_sex_is_final_stays_open_while_its_batch_asks_the_species_too(
    module_files: ModuleFiles,
) -> None:
    [sequence] = _sequences(1)
    _field(module_files, sequence, FieldState.FINAL, field=SEX)
    _hold(module_files, _batch_asking(module_files, SPECIES, SEX), sequence)

    assert _counts(module_files, sequence) == {SequenceState.OPEN: 1}


@pytest.mark.parametrize(
    "states",
    [(FieldState.OPEN, FieldState.FINAL), (FieldState.FINAL, FieldState.OPEN)],
    ids=["first animal open", "second animal open"],
)
def test_a_sequence_stays_open_while_the_species_of_one_of_its_animals_is_open(
    module_files: ModuleFiles, states: tuple[FieldState, FieldState]
) -> None:
    [sequence] = _sequences(1)
    for state in states:
        _field(module_files, sequence, state, track=uuid.uuid4())
    _hold(module_files, _batch_asking(module_files, SPECIES), sequence)

    assert _counts(module_files, sequence) == {SequenceState.OPEN: 1}


def test_a_state_that_no_sequence_holds_has_no_count(module_files: ModuleFiles) -> None:
    module_files.create(ANNOTATION)

    assert _counts(module_files, *_sequences(2)) == {SequenceState.UNANNOTATED: 2}
    assert not _counts(module_files)


# The species of each sequence below is Final, and only its batch asks the sex, which nobody
# answered. The sequence is therefore open while that batch asks something of it.


@pytest.mark.parametrize(
    ("batch_state", "freed_because", "state"),
    [
        (BatchState.OPEN, None, SequenceState.OPEN),
        (BatchState.OPEN, MembershipEnd.COMPLETE, SequenceState.OPEN),
        (BatchState.COMPLETE, MembershipEnd.COMPLETE, SequenceState.OPEN),
        (BatchState.CANCELLED, None, SequenceState.COMPLETE),
        (BatchState.DELETED, None, SequenceState.COMPLETE),
        (BatchState.OPEN, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR, SequenceState.COMPLETE),
        (BatchState.OPEN, MembershipEnd.WITHDRAWN_FROM_ANNOTATION, SequenceState.COMPLETE),
    ],
)
def test_a_batch_asks_its_fields_until_it_ends_or_the_sequence_leaves_it_unfinished(
    module_files: ModuleFiles,
    batch_state: BatchState,
    freed_because: MembershipEnd | None,
    state: SequenceState,
) -> None:
    [sequence] = _sequences(1)
    _field(module_files, sequence, FieldState.FINAL)
    batch = _batch_asking(module_files, SPECIES, SEX, state=batch_state)
    _hold(module_files, batch, sequence, freed_because=freed_because)

    assert _counts(module_files, sequence) == {state: 1}


@pytest.mark.parametrize(
    ("batch_waits", "stay_waits"), [(True, False), (False, True)], ids=["batch", "stay"]
)
def test_a_batch_asks_nothing_while_its_record_or_the_record_of_the_stay_waits(
    module_files: ModuleFiles, *, batch_waits: bool, stay_waits: bool
) -> None:
    [sequence] = _sequences(1)
    _field(module_files, sequence, FieldState.FINAL)
    batch = _batch_asking(module_files, SPECIES, SEX, waits=batch_waits)
    _hold(module_files, batch, sequence, waits=stay_waits)

    assert _counts(module_files, sequence) == {SequenceState.COMPLETE: 1}


def test_a_sequence_that_two_batches_ask_is_complete_only_once_both_have_their_fields(
    module_files: ModuleFiles,
) -> None:
    [sequence] = _sequences(1)
    _field(module_files, sequence, FieldState.FINAL)
    finished = _batch_asking(module_files, SPECIES)
    _hold(module_files, finished, sequence, freed_because=MembershipEnd.COMPLETE)
    before = _counts(module_files, sequence)

    _hold(module_files, _batch_asking(module_files, SEX), sequence)

    assert before == {SequenceState.COMPLETE: 1}
    assert _counts(module_files, sequence) == {SequenceState.OPEN: 1}


@pytest.mark.parametrize(
    ("removal_waits", "state"), [(False, SequenceState.COMPLETE), (True, SequenceState.OPEN)]
)
def test_the_fields_of_a_track_leave_the_state_once_its_removal_arrives(
    module_files: ModuleFiles, state: SequenceState, *, removal_waits: bool
) -> None:
    [sequence] = _sequences(1)
    ended = uuid.uuid4()
    _field(module_files, sequence, FieldState.FINAL, track=uuid.uuid4())
    _field(module_files, sequence, FieldState.OPEN, track=ended)
    _end_track(module_files, ended, waits=removal_waits)

    assert _counts(module_files, sequence) == {state: 1}


def test_a_field_whose_record_waits_leaves_the_sequence_complete(module_files: ModuleFiles) -> None:
    [sequence] = _sequences(1)
    _field(module_files, sequence, FieldState.FINAL, track=uuid.uuid4())
    _field(module_files, sequence, FieldState.UNANNOTATED, track=uuid.uuid4(), waits=True)

    assert _counts(module_files, sequence) == {SequenceState.COMPLETE: 1}


def test_every_person_s_answer_to_every_field_of_the_sequences_counts(
    module_files: ModuleFiles,
) -> None:
    first, second, elsewhere = _sequences(3)
    fields = [
        _field(module_files, first, FieldState.OPEN),
        _field(module_files, first, FieldState.OPEN, field=SEX),
        _field(module_files, second, FieldState.FINAL, track=uuid.uuid4()),
        _field(module_files, elsewhere, FieldState.OPEN),
    ]
    for field in fields:
        _answer(module_files, field)
        _answer(module_files, field)
    answers = AnswerView(module_files.owner_file(ANNOTATION))

    assert answers.answer_count({first, second}) == 6


def test_an_answer_that_counts_nowhere_is_not_among_those_that_stop_counting(
    module_files: ModuleFiles,
) -> None:
    [sequence] = _sequences(1)
    field = _field(module_files, sequence, FieldState.OPEN)
    ended = uuid.uuid4()
    on_ended_track = _field(module_files, sequence, FieldState.OPEN, track=ended)
    _end_track(module_files, ended)
    _answer(module_files, field)
    _answer(module_files, field, state=AnswerState.SUPERSEDED)
    _answer(module_files, field, counted=False)
    _answer(module_files, field, waits=True)
    _answer(module_files, on_ended_track)
    answers = AnswerView(module_files.owner_file(ANNOTATION))

    assert answers.answer_count({sequence}) == 1


def test_an_answer_counts_until_the_removal_of_its_track_arrives(module_files: ModuleFiles) -> None:
    [sequence] = _sequences(1)
    track = uuid.uuid4()
    _answer(module_files, _field(module_files, sequence, FieldState.OPEN, track=track))
    _end_track(module_files, track, waits=True)
    answers = AnswerView(module_files.owner_file(ANNOTATION))

    assert answers.answer_count({sequence}) == 1


def test_each_open_batch_of_either_kind_counts_the_sequences_that_it_holds(
    module_files: ModuleFiles,
) -> None:
    first, second, elsewhere = _sequences(3)
    annotating = _batch(module_files, "B26-0903-4f2a")
    _hold(module_files, annotating, first, second, elsewhere)
    reviewing = _batch(module_files, "B26-0914-b81e")
    # The review batch holds two doubtful fields of the first sequence, which it holds once.
    _doubt(module_files, reviewing, _field(module_files, first, FieldState.OPEN))
    _doubt(module_files, reviewing, _field(module_files, first, FieldState.OPEN, field=SEX))
    _doubt(module_files, reviewing, _field(module_files, elsewhere, FieldState.OPEN))
    batches = BatchView(module_files.owner_file(ANNOTATION))

    holds = batches.open_batch_holds({first, second})

    assert holds == [
        OpenBatchHold(batch=BatchCode("B26-0903-4f2a"), sequence_count=2),
        OpenBatchHold(batch=BatchCode("B26-0914-b81e"), sequence_count=1),
    ]


def test_a_review_batch_that_ended_holds_nothing_although_it_keeps_its_doubtful_fields(
    module_files: ModuleFiles,
) -> None:
    [sequence] = _sequences(1)
    doubtful = _field(module_files, sequence, FieldState.OPEN)
    for ended in (BatchState.COMPLETE, BatchState.CANCELLED, BatchState.DELETED):
        _doubt(module_files, _batch(module_files, f"B26-{ended.value}", ended), doubtful)
    batches = BatchView(module_files.owner_file(ANNOTATION))

    assert batches.open_batch_holds({sequence}) == []


def test_a_batch_that_ended_or_that_a_sequence_left_holds_nothing(
    module_files: ModuleFiles,
) -> None:
    [sequence] = _sequences(1)
    for ended in (BatchState.COMPLETE, BatchState.CANCELLED, BatchState.DELETED):
        _hold(module_files, _batch(module_files, f"B26-{ended.value}", ended), sequence)
    freed = MembershipEnd.MOVED_OUT_BY_A_COORDINATOR
    _hold(module_files, _batch(module_files, "B26-1001-c3d4"), sequence, freed_because=freed)
    final_field = _field(module_files, sequence, FieldState.FINAL)
    _doubt(module_files, _batch(module_files, "B26-1002-e5f6"), final_field, held=False)
    batches = BatchView(module_files.owner_file(ANNOTATION))

    assert batches.open_batch_holds({sequence}) == []
