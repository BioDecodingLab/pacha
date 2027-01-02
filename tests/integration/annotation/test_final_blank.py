"""What each read of a batch says of a sequence that is Final as blank (UC-02 V6, D-277).

The batch asks the type and the behaviour, and nobody describes the behaviour of an empty
sequence. The sequence is complete all the same, so no read may count it as work. Each scene of a
blank ends with five annotators who call the sequence blank, as many as a blank takes without a
detector that finds nothing. One more annotator holds the batch and has answered nothing. The last
tests read a sequence with an animal. Some of its rows give the batch no work, and an asked field
without a row is work all the same (D-269).
"""

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.defaults import FieldRole
from pacha.annotation.sequence_fields import field_identifier, insert_field_row
from pacha.shared_kernel.dtos import AssignmentEffect, BatchEffect, ExpertsCheckSetting
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldState,
    MembershipEnd,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    FieldValueId,
    ObservationFieldId,
)
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION
from tests.support.batch_places import coordinator
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts, Voter, open_track
from tests.support.rule_contract import bare_parameters
from tests.support.rule_fields import AnsweredFields
from tests.support.whole_answers import BLANK, AnsweredSequence

_DRAW_REASONS: Final = (ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT, ReviewReason.RANDOM_CHECK)
_TWO_PEOPLE_AGREE: Final = bare_parameters(
    minimum_agreeing_people=2, annotator_starting_reliability=0.85
)
"""The values of a rule under which two annotators who agree make a species Final."""

type _Opening = Callable[[AnsweredSequence, Voter], None]
"""What happens before the fifth blank, for the first of the five annotators."""


def _nobody_reports_an_animal(_sequence: AnsweredSequence, _first: Voter) -> None:
    """Leave the sequence without a row of any animal."""


def _she_corrects_her_animal(sequence: AnsweredSequence, first: Voter) -> None:
    # Her blank will leave the two rows of the track without an answer in force (UC-02 V10).
    sequence.save(first, "Animal")


def _a_coordinator_discards_an_animal(sequence: AnsweredSequence, _first: Voter) -> None:
    world, batch = sequence.world, sequence.batch
    mistaken = batch.take()
    sequence.save(mistaken, "Animal")
    world.service.end_batch(mistaken.person, mistaken.assignment)
    batch.arrive_waiting()
    world.service.discard_assignment_answers(
        coordinator(world),
        mistaken.assignment,
        "a moving branch",
        {batch.kinds[0], batch.behaviours[0]},
    )


def _ask_alone(world: PartitionWorld, field: ObservationFieldId) -> None:
    with world.by_hand() as rows:
        rows.execute(
            "DELETE FROM annotation_batch_asked_fields WHERE observation_field <> ?", (str(field),)
        )
        rows.execute("UPDATE annotation_batch SET recorded_fields = ?", (json.dumps([str(field)]),))


def _the_batch_asks_the_behaviour_alone(sequence: AnsweredSequence, _first: Voter) -> None:
    _ask_alone(sequence.world, sequence.batch.behaviours[0])


_OPENINGS: Final = pytest.mark.parametrize(
    "opening",
    [
        _nobody_reports_an_animal,
        _she_corrects_her_animal,
        _a_coordinator_discards_an_animal,
        _the_batch_asks_the_behaviour_alone,
    ],
    ids=lambda opening: opening.__name__.strip("_"),
)


@dataclass(frozen=True)
class _Blanks:
    """A sequence that annotators call blank, and the person who has not answered it."""

    sequence: AnsweredSequence
    holder: Voter
    people: list[Voter]

    @classmethod
    def open(
        cls, world: PartitionWorld, folder: Path, opening: _Opening, *, others: int = 0
    ) -> "_Blanks":
        """Let six people take the batch, and four of them call its first sequence blank."""
        sequence = AnsweredSequence(world, folder, others=others)
        world.people.organisation = sequence.organisation
        holder, *people = [sequence.batch.take() for _ in range(6)]
        opening(sequence, people[0])
        for voter in people[:4]:
            sequence.save(voter, BLANK)
        sequence.batch.arrive_waiting()
        return cls(sequence, holder, people)

    def become_final(self) -> None:
        """Land the fifth blank, which makes the sequence Final as blank."""
        self.sequence.save(self.people[4], BLANK)
        self.sequence.batch.arrive_waiting()


def _free(sequence: AnsweredSequence) -> None:
    """Free the sequences that nobody answered, which the arrival takes off each assignment."""
    sequence.world.service.free_unanswered_sequences(
        coordinator(sequence.world),
        sequence.batch.offer.batch,
        "de viaje",
        warning_confirmed=True,
    )
    sequence.batch.arrive_waiting()


def _leave_the_behaviour_without_a_row(sequence: AnsweredSequence) -> None:
    # A field gets its row only from a track or an answer. The tracks and the answers of an earlier
    # batch that asked the type alone give this one a sequence without a row of the behaviour.
    with sequence.world.by_hand() as rows:
        rows.execute(
            "DELETE FROM field_of_a_sequence WHERE field = ?", (str(sequence.batch.behaviours[0]),)
        )


def _draw_every_sequence(world: PartitionWorld) -> None:
    with world.by_hand() as rows:
        rows.execute("UPDATE consensus_rule SET random_check_share = 1, blank_audit_share = 1")


def _drawn(world: PartitionWorld) -> list[tuple[object, ...]]:
    return world.rows(
        "SELECT q.reason, q.waiting, f.track FROM review_queue_entry q"
        " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
        " WHERE q.reason IN (?, ?) ORDER BY q.reason",
        *(reason.value for reason in _DRAW_REASONS),
    )


def _state_of(world: PartitionWorld, assignment: AssignmentId) -> AssignmentState:
    ((state,),) = world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
    return AssignmentState(str(state))


@_OPENINGS
def test_a_holder_has_nothing_left_on_a_sequence_that_is_final_as_blank(
    tmp_path: Path, opening: _Opening
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, opening)
        holder, service = scene.holder, world.service

        def left() -> tuple[int, int | None]:
            summary = service.get_assignment(holder.person, holder.assignment)
            on_canvas = service.count_sequences_left(holder.person, holder.assignment)
            return on_canvas, summary.sequences_left

        before = left()

        scene.become_final()

        assert (before, left()) == ((1, 1), (0, 0))
        assert service.get_next_sequence(holder.person, holder.assignment) is None


@_OPENINGS
def test_a_batch_counts_a_sequence_that_is_final_as_blank_as_complete(
    tmp_path: Path, opening: _Opening
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, opening, others=1)
        batch, reader = scene.sequence.batch.offer.batch, coordinator(world)

        def figures() -> tuple[float, int]:
            share = world.service.get_batch_progress(reader, batch).share_complete
            return share, world.service.get_batch_to_distribute(reader, batch).answers_needed

        share_before, needed_before = figures()

        scene.become_final()

        share, needed = figures()
        # The other sequence asks the same as a sequence that nobody answered, and the empty one
        # asks nothing more.
        fields = len(world.rows("SELECT 1 FROM annotation_batch_asked_fields"))
        progress = world.service.get_batch_to_distribute(reader, batch).field_progress
        assert (share_before, share) == (0.0, 0.5)
        # The blank stands for every field of its sequence, those without an answer included.
        assert [each.final for each in progress] == [1] * fields
        assert needed == 3 * fields < needed_before


@_OPENINGS
def test_a_freeing_completes_the_assignment_that_holds_only_a_final_blank(
    tmp_path: Path, opening: _Opening
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, opening, others=1)
        scene.become_final()

        _free(scene.sequence)

        assert _state_of(world, scene.holder.assignment) is AssignmentState.COMPLETE


@_OPENINGS
def test_the_preview_completes_an_assignment_that_a_version_leaves_with_a_final_blank(
    tmp_path: Path, opening: _Opening
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, opening)
        world.people.names[scene.holder.person] = "Odile"

        # Four blanks reach a target of 0.9, whose range holds the detector's vote below 1.1.
        effect = world.service.get_rule_preview(
            coordinator(world), bare_parameters(ordinary_target=0.9, detector_blank_weight=1.0)
        ).effect

        ((code,),) = world.rows("SELECT code FROM batch")
        completing = AssignmentEffect(
            assignment=scene.holder.assignment, batch=BatchCode(str(code)), person="Odile"
        )
        assert completing in effect.assignments_becoming_complete


@_OPENINGS
def test_a_final_blank_enters_the_draw_without_the_rows_of_a_withdrawn_animal(
    tmp_path: Path, opening: _Opening
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, opening)
        _draw_every_sequence(world)

        scene.become_final()

        assert _drawn(world) == [(reason.value, 1, None) for reason in _DRAW_REASONS]


def test_a_final_blank_enters_the_draw_beside_a_withdrawn_animal_and_a_field_without_a_row(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, _she_corrects_her_animal)
        _draw_every_sequence(world)
        _leave_the_behaviour_without_a_row(scene.sequence)

        scene.become_final()

        assert _drawn(world) == [(reason.value, 1, None) for reason in _DRAW_REASONS]


def test_an_experts_blank_frees_the_sequence_whose_animal_one_person_reported(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        batch = sequence.batch
        alone, *others = [batch.take() for _ in range(5)]
        sequence.save(alone, "Animal")
        for voter in others:
            sequence.save(voter, BLANK)
        batch.arrive_waiting()
        ((before,),) = world.rows("SELECT held FROM batch_membership")

        sequence.save(sequence.take_as_expert(), BLANK)
        batch.arrive_waiting()

        # The rows of the animal wait until the blank falls (D-277), and the batch asks nothing.
        animal = world.rows(
            "SELECT DISTINCT state FROM field_of_a_sequence WHERE track IS NOT NULL"
        )
        reading = world.service.get_batch_to_distribute(coordinator(world), batch.offer.batch)
        stays = world.rows("SELECT held, freed_because FROM batch_membership")
        assert before == 1
        assert stays == [(0, MembershipEnd.COMPLETE.value)]
        assert (animal, reading.answers_needed) == ([(FieldState.OPEN.value,)], 0)


def test_a_final_blank_asks_nobody_for_the_open_row_of_an_animal(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _Blanks.open(world, tmp_path, _she_corrects_her_animal)
        scene.become_final()
        batch, field = scene.sequence.batch, scene.sequence.batch.behaviours[0]
        another = scene.sequence.another_track()
        row = field_identifier(batch.sequence, field, another)
        with world.own.transaction() as connection:
            insert_field_row(connection, row, (batch.sequence, field, another), "[]")

        # Somebody who answers late sees an animal, whose behaviour nobody has answered. Its row
        # waits until the blank falls (D-277).
        reading = world.service.get_batch_to_distribute(coordinator(world), batch.offer.batch)
        states = world.rows("SELECT state FROM field_of_a_sequence WHERE id = ?", str(row))

        assert (reading.answers_needed, states) == (0, [(FieldState.UNANNOTATED.value,)])


@_OPENINGS
def test_the_experts_check_asks_a_final_blank_without_the_rows_of_a_withdrawn_animal(
    tmp_path: Path, opening: _Opening
) -> None:
    experts = FakeExperts(organisation=ORGANISATION)
    irene, _ = (experts.grant(Role.EXPERT, stamp_at(0)) for _ in range(2))
    with PartitionWorld.open(tmp_path, experts=experts) as world:
        scene = _Blanks.open(world, tmp_path, opening)
        world.service.set_experts_check(
            coordinator(world),
            ExpertsCheckSetting(
                triggers=frozenset(), sequences=1, final_sequences_needed=1, experts=frozenset()
            ),
        )
        scene.sequence.batch.arrive_waiting()
        before = world.rows("SELECT 1 FROM experts_check")

        scene.become_final()

        held = world.rows(
            "SELECT f.field, f.track FROM held_field h JOIN review_batch r ON r.id = h.review_batch"
            " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence WHERE r.checked_by = ?",
            str(irene),
        )
        assert before == []
        assert held == [(str(scene.sequence.batch.kinds[0]), None)]


def _a_field_that_the_batch_does_not_ask(sequence: AnsweredSequence) -> None:
    with sequence.world.by_hand() as rows:
        rows.execute(
            "UPDATE field_of_a_sequence SET state = ? WHERE field = ?",
            (FieldState.OPEN.value, str(sequence.batch.behaviours[0])),
        )
    _ask_alone(sequence.world, sequence.batch.kinds[0])


def _a_field_of_a_joined_track(sequence: AnsweredSequence) -> None:
    world, batch = sequence.world, sequence.batch
    joined, field = open_track(world, batch.sequence), batch.kinds[0]
    with world.own.transaction() as connection:
        row = field_identifier(batch.sequence, field, joined)
        insert_field_row(connection, row, (batch.sequence, field, joined), "[]")
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO removal_record (id, removed, counts_on) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), str(joined), str(batch.track)),
        )


@pytest.mark.parametrize(
    "open_row", [_a_field_that_the_batch_does_not_ask, _a_field_of_a_joined_track]
)
def test_a_row_that_gives_the_batch_no_work_keeps_no_sequence_open(
    tmp_path: Path, open_row: Callable[[AnsweredSequence], None]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path, others=1)
        batch, service = sequence.batch, world.service
        holder, *people = [batch.take() for _ in range(5)]
        for voter in people:
            sequence.save(voter, "Animal")
        batch.arrive_waiting()
        open_row(sequence)

        left = service.count_sequences_left(holder.person, holder.assignment)
        share = service.get_batch_progress(coordinator(world), batch.offer.batch).share_complete
        _free(sequence)

        # The sequence that nobody answered is the one left, until the coordinator frees it.
        assert (left, share) == (1, 0.5)
        assert _state_of(world, holder.assignment) is AssignmentState.COMPLETE


def test_an_asked_field_without_a_row_keeps_the_assignment_open_after_a_freeing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path, others=1)
        batch, service = sequence.batch, world.service
        holder, *people = [batch.take() for _ in range(5)]
        # Two answers leave the type open. The experts settle it by hand here, since a third
        # answer would make the behaviour Final too, and the sequence would leave the batch.
        for voter in people[:2]:
            sequence.save(voter, "Animal")
        batch.arrive_waiting()
        _leave_the_behaviour_without_a_row(sequence)
        with world.by_hand() as rows:
            rows.execute(
                "UPDATE field_of_a_sequence SET state = ? WHERE field = ?",
                (FieldState.FINAL.value, str(batch.kinds[0])),
            )

        _free(sequence)

        left = service.count_sequences_left(holder.person, holder.assignment)
        share = service.get_batch_progress(coordinator(world), batch.offer.batch).share_complete
        assert (left, share) == (1, 0.0)
        assert _state_of(world, holder.assignment) is AssignmentState.ISSUED


def test_the_preview_completes_no_assignment_while_an_asked_field_has_no_row(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        organisation = AnsweredFields.found(world)
        ada, bea, cleo = organisation.annotators(3)
        held = organisation.held_batch(
            1, (ada, bea, cleo), asked=(FieldRole.SPECIES, FieldRole.BEHAVIOUR)
        )
        (sequence,) = held.offer.sequences
        organisation.answered((ada, bea), sequence=sequence, batch=held)

        effect = world.service.get_rule_preview(
            organisation.rule.coordinator, _TWO_PEOPLE_AGREE
        ).effect

        species = organisation.rule.field(FieldRole.SPECIES)
        assert [(each.sequence, each.field) for each in effect.becoming_final] == [
            (sequence, species)
        ]
        assert effect.assignments_becoming_complete == ()


def test_a_field_that_the_batch_does_not_ask_keeps_nobody_at_work(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        organisation = AnsweredFields.found(world)
        ada, bea, cleo = organisation.annotators(3)
        held = organisation.held_batch(1, (ada, bea, cleo))
        (sequence,) = held.offer.sequences
        organisation.answered((ada, bea), sequence=sequence, batch=held)
        # The two disagree on the behaviour, which would keep the third person, but the batch asks
        # the species alone.
        for person in (ada, bea):
            organisation.answered(
                (person,),
                sequence=sequence,
                value=FieldValueId(uuid.uuid4()),
                role=FieldRole.BEHAVIOUR,
                batch=held,
            )

        effect = world.service.get_rule_preview(
            organisation.rule.coordinator, _TWO_PEOPLE_AGREE
        ).effect

        assert effect.batches_holding_more == (
            BatchEffect(batch=BatchCode(held.code), people_difference=-1),
        )
        completing = [each.assignment for each in effect.assignments_becoming_complete]
        assert completing == [held.assignments[cleo]]
