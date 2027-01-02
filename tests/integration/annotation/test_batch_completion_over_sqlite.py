"""How an open batch frees each complete sequence, and when it is Complete (UC-06 V10.2, D-494)."""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation import errors
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import BatchState, FieldState, MembershipEnd
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, RuleVersionNumber, SequenceId
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import answer_on, blank_answer, given_value
from tests.support.batch_places import coordinator, three_people
from tests.support.consensus import FoundedBatch, Voter, take_batch
from tests.support.media_facts import MediaFacts
from tests.support.rule_contract import bare_parameters
from tests.support.take import Scene

_SEES: Final = ("Animal", "Camina")
"""The type and the behaviour that every annotator names, except where a test says otherwise."""


@pytest.fixture
def batch(tmp_path: Path) -> Iterator[FoundedBatch]:
    """A batch of two sequences, whose first one has an animal."""
    with PartitionWorld.open(tmp_path) as world:
        yield FoundedBatch.found(world, sequences=2)


def _complete(batch: FoundedBatch, voters: list[Voter]) -> None:
    """Let the annotators agree on the batch's first sequence, which makes its fields Final."""
    for voter in voters:
        batch.answer(voter, *_SEES)
    batch.arrive_waiting()


def _state(world: PartitionWorld, batch: BatchId) -> list[tuple[object, ...]]:
    return world.rows("SELECT state, completed_at FROM batch WHERE id = ?", str(batch))


def _stays(world: PartitionWorld, batch: BatchId) -> dict[SequenceId, tuple[object, ...]]:
    rows = world.rows(
        "SELECT sequence, held, freed_because, period FROM batch_membership WHERE batch = ?",
        str(batch),
    )
    return {SequenceId(uuid.UUID(str(sequence))): tuple(stay) for sequence, *stay in rows}


def _ends(world: PartitionWorld, batch: BatchId) -> dict[SequenceId, object]:
    return {sequence: stay[1] for sequence, stay in _stays(world, batch).items()}


def _she_corrects_her_answer(batch: FoundedBatch, voter: Voter) -> None:
    batch.answer(voter, "Persona", "Camina")


def _a_coordinator_discards_her_answers(batch: FoundedBatch, voter: Voter) -> None:
    batch.world.service.end_batch(voter.person, voter.assignment)
    batch.arrive_waiting()
    batch.world.service.discard_assignment_answers(
        coordinator(batch.world),
        voter.assignment,
        "the wrong photos",
        {batch.kinds[0], batch.behaviours[0]},
    )


def _a_version_asks_a_fourth_person(batch: FoundedBatch, _voter: Voter) -> None:
    batch.world.service.update_consensus_rule(
        coordinator(batch.world),
        RuleVersionNumber(1),
        bare_parameters(minimum_agreeing_people=4),
    )


@pytest.mark.parametrize(
    "reopen",
    [
        _she_corrects_her_answer,
        _a_coordinator_discards_her_answers,
        _a_version_asks_a_fourth_person,
    ],
    ids=lambda act: act.__name__.strip("_"),
)
def test_a_freed_sequence_whose_field_opens_waits_for_a_new_partition(
    tmp_path: Path, reopen: Callable[[FoundedBatch, Voter], None]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        founding = founding_record(world.clock, organisation=world.people.organisation)
        batch = FoundedBatch.found(world, founding)
        voters = three_people(batch)
        _complete(batch, voters)
        finished = _state(world, batch.offer.batch), _stays(world, batch.offer.batch)

        reopen(batch, voters[0])
        batch.arrive_waiting()

        states = {state for (state,) in world.rows("SELECT state FROM field_of_a_sequence")}
        assert states != {FieldState.FINAL.value}
        assert finished[0][0][0] == BatchState.COMPLETE.value
        assert (_state(world, batch.offer.batch), _stays(world, batch.offer.batch)) == finished

        # The first batch keeps its end while the second one holds the sequence.
        again = Scene(world).annotation_batch(
            sequences=1, founded=batch.offer.fields, held=(batch.sequence,)
        )
        batch.arrive_waiting()
        assert _ends(world, again.batch) == {batch.sequence: None}
        assert (_state(world, batch.offer.batch), _stays(world, batch.offer.batch)) == finished


def test_an_open_assignment_keeps_the_freed_sequence_that_it_covers(
    batch: FoundedBatch, tmp_path: Path
) -> None:
    world = batch.world
    holder, *others = three_people(batch)
    _complete(batch, [holder, *others])
    freed, held = batch.offer.sequences
    late = batch.take()
    batch.arrive_waiting()
    reads = AssignmentView(OwnerFile.of(tmp_path, Module.ANNOTATION))

    covered = [
        reads.completed_sequences_covered(voter.person, batch.offer.batch)
        for voter in (holder, late)
    ]
    world.service.end_batch(others[0].person, others[0].assignment)
    batch.arrive_waiting()
    covered_after_the_end = reads.completed_sequences_covered(others[0].person, batch.offer.batch)
    batch.answer(holder, "Persona", "Camina")
    unsaved = blank_answer(freed)
    LocalWorkTables(world.own).keep_open_answers(
        holder.person, holder.assignment, unsaved, world.clock.now()
    )
    with open_own_file(world.folder) as own:
        after_a_restart = LocalWorkTables(own).open_work(holder.assignment)

    # The person who took the batch later never covered the freed sequence, so she gets neither
    # its photos nor its questions.
    with pytest.raises(errors.SequenceNoLongerInBatch):
        batch.answer(late, *_SEES)
    assert after_a_restart.answers == {freed: unsaved}
    assert (covered, covered_after_the_end) == ([{freed}, set()], set())
    assert _ends(world, batch.offer.batch) == {freed: MembershipEnd.COMPLETE.value, held: None}


def test_the_check_of_an_answer_asks_the_fields_of_the_batch_that_its_author_holds(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        batch = FoundedBatch.found(world)
        holder, *others = three_people(batch)
        _complete(batch, [holder, *others])
        # A correction opens the type again, and a second batch asks the type alone.
        batch.answer(others[0], "Persona", "Camina")
        batch.arrive_waiting()
        kind, values = batch.kinds
        later = Scene(world).annotation_batch(sequences=1, founded=(kind,), held=(batch.sequence,))
        batch.arrive_waiting()
        newcomer = take_batch(world, later)
        batch.arrive_waiting()
        type_alone = answer_on(
            batch.sequence, batch.track, given_value(kind, str(values["Persona"]))
        )

        missing = [
            len(world.service.list_rule_violations(person, batch.sequence, type_alone))
            for person in (holder.person, newcomer.person)
        ]

        assert missing == [1, 0]


def test_a_partition_whose_first_sequence_is_complete_already_leaves_its_batch_open(
    batch: FoundedBatch,
) -> None:
    world = batch.world
    _complete(batch, three_people(batch))

    # The stays of the new partition arrive one by one. The first one ends at once, since its
    # sequence is complete, and the batch then holds nothing until the second one comes.
    later = Scene(world).annotation_batch(
        sequences=2, founded=batch.offer.fields, held=(batch.sequence,)
    )
    batch.arrive_waiting()

    complete, waiting = later.sequences
    assert _ends(world, later.batch) == {complete: MembershipEnd.COMPLETE.value, waiting: None}
    assert _state(world, later.batch) == [(BatchState.OPEN.value, None)]


def test_freeing_the_unanswered_rest_completes_a_batch_that_finished_a_sequence(
    batch: FoundedBatch,
) -> None:
    world = batch.world
    _complete(batch, three_people(batch))

    world.service.free_unanswered_sequences(
        coordinator(world), batch.offer.batch, "de viaje", warning_confirmed=True
    )
    batch.arrive_waiting()

    finished, moved_out = batch.offer.sequences
    ((state, completed_at),) = _state(world, batch.offer.batch)
    assert state == BatchState.COMPLETE.value
    assert completed_at is not None
    assert _ends(world, batch.offer.batch) == {
        finished: MembershipEnd.COMPLETE.value,
        moved_out: MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value,
    }


@pytest.mark.parametrize(
    ("answered", "state"),
    [(True, BatchState.COMPLETE), (False, BatchState.OPEN)],
    ids=["one sequence was completed", "no sequence was completed"],
)
def test_a_withdrawal_completes_only_a_batch_that_finished_a_sequence(
    batch: FoundedBatch, *, answered: bool, state: BatchState
) -> None:
    world = batch.world
    voters = three_people(batch)
    leaving = list(batch.offer.sequences)
    if answered:
        _complete(batch, voters)
        leaving.remove(batch.sequence)

    for sequence in leaving:
        world.arrive(MediaFacts(world).sequence(sequence, withdrawn=True))

    ((found, completed_at),) = _state(world, batch.offer.batch)
    assert (found, completed_at is not None) == (state.value, answered)
