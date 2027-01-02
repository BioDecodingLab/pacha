"""What Annotation's readers make of an answer that its animal's species stops (UC-48 E2, E9).

An answer on an individual waits while the species field is Open: it has no vote, and its author
answers nothing again. Once the species is Final on another one, the answer counts as none, and
PACHA asks her again. Each test here reads one of those two answers through one reader.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.assignment_reports import AssignmentLine, AssignmentReads
from pacha.annotation.batch_reads import BatchActReads
from pacha.annotation.batch_records import answered_by
from pacha.annotation.consensus.corrections import answered_before
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchPeople
from pacha.annotation.doubt_reads import DoubtKey, DoubtRows
from pacha.annotation.escalation_records import fields_left
from pacha.annotation.identifying_reads import IdentifyingReads
from pacha.annotation.kind_reads import read_answers_on_final_fields
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.rule_effect import RuleEffects
from pacha.annotation.sequence_fields import let_answer_bring_refused_field
from pacha.annotation.standing_reads import StandingReads
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    NotCountedReason,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldValueId,
    IndividualId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.views import AnswerView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.rule_contract import bare_parameters
from tests.support.seeded_escalations import seed_escalation
from tests.support.species_votes import SpeciesVotes


@dataclass
class _Waiting:
    """An expert's answer on an individual, which waits while the species field is Open.

    Attributes:
        votes: The animal and its votes.
        anna: The expert.
        named: The individual that she named, a bear.
        answer: Her answer.
    """

    votes: SpeciesVotes
    anna: PersonId
    named: IndividualId
    answer: ObservationId

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.votes.scene.world

    @property
    def assignment(self) -> AssignmentId:
        """The assignment of the review batch that she answered through."""
        ((found,),) = self.world.rows("SELECT id FROM assignment WHERE holder = ?", str(self.anna))
        return AssignmentId(uuid.UUID(str(found)))

    @property
    def individual_field(self) -> ObservationFieldId:
        """The observation field that asks the individual."""
        row = str(self.votes.scene.review.field)
        ((found,),) = self.world.rows("SELECT field FROM field_of_a_sequence WHERE id = ?", row)
        return ObservationFieldId(uuid.UUID(str(found)))

    def agree_on_the_bear(self) -> None:
        """Make the species Final on the bear, whose individual she named."""
        self._agree_on(self.votes.scene.catalogue.species, experts=1)

    def correct_to_the_puma(self) -> None:
        """Make the species Final on another one, against the single vote for the bear."""
        self._agree_on(self.votes.another_species(), experts=3)

    def _agree_on(self, species: SpeciesId, *, experts: int) -> None:
        voters = [self.votes.expert() for _ in range(experts)]
        self.votes.land(*(self.votes.species_answer(each, species) for each in voters))

    def mark(self) -> tuple[object, ...]:
        """Read whether her answer counts, why not, and whether the species stops it."""
        (found,) = self.world.rows(
            "SELECT counted, not_counted_reason, stopped_by_species FROM answer WHERE id = ?",
            str(self.answer),
        )
        return found


@pytest.fixture(name="waiting")
def _waiting(tmp_path: Path) -> Iterator[_Waiting]:
    with PartitionWorld.open(tmp_path / "world") as world:
        votes = SpeciesVotes.take(world)
        votes.land(votes.species_answer(votes.expert(), votes.scene.catalogue.species))
        anna, bear_1 = votes.expert(), votes.scene.individual("Bear 1")
        given = votes.individual_answer(anna, bear_1)
        votes.land(given)
        made = _Waiting(votes, anna, bear_1, ObservationId(given.identifier))
        # One expert is too few for the species, so the answer waits from its arrival.
        assert made.mark() == (0, None, 1)
        yield made


def test_the_work_of_her_assignment_holds_the_answer_that_waits(waiting: _Waiting) -> None:
    (answer,) = AssignmentReads(waiting.world.own.connection).answers_of(waiting.assignment)

    assert (answer.field, answer.counted) == (waiting.votes.scene.review.field, True)


def test_an_answer_that_waits_deals_with_its_field_of_an_escalation(waiting: _Waiting) -> None:
    field = waiting.votes.scene.review.field
    issuer = waiting.votes.expert()
    escalation = seed_escalation(waiting.world.own, holder=waiting.anna, sender=issuer, field=field)
    with waiting.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET assignment = ?", (escalation,))
    now = waiting.world.clock.now()
    line = AssignmentLine(
        assignment=AssignmentId(uuid.UUID(escalation)),
        kind=AssignmentKind.ESCALATION,
        state=AssignmentState.ISSUED,
        holder=waiting.anna,
        issued_by=issuer,
        issued_at=now,
        reached_at=now,
        last_answer_at=None,
        time_limit=dt.timedelta(days=1),
        batch=None,
    )

    left = fields_left(waiting.world.own.connection, escalation)
    answered, total = AssignmentReads(waiting.world.own.connection).progress(line)

    assert left == []
    assert (answered, total) == (1, 1)


def test_a_discard_of_a_batch_or_of_a_field_takes_the_answer_that_waits(waiting: _Waiting) -> None:
    reads = BatchActReads(waiting.world.own.connection)

    in_batch = reads.answers_given(waiting.votes.scene.review.offer.batch)
    on_field = reads.answers_on_fields(waiting.assignment, [waiting.individual_field])

    assert waiting.answer in in_batch
    assert on_field == [waiting.answer]


def test_an_answer_excluded_while_it_waits_stays_out_once_the_species_is_final(
    waiting: _Waiting,
) -> None:
    votes = waiting.votes
    coordinator, for_bear = votes.scene.review.another_expert(Role.COORDINATOR), votes.expert()

    waiting.world.service.exclude_person_answers(coordinator, waiting.anna, Role.EXPERT)
    votes.land(*waiting.world.outbox.appended[-1])
    votes.land(votes.species_answer(for_bear, votes.scene.catalogue.species))

    assert waiting.mark() == (0, NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, None)


def test_an_answer_that_waits_keeps_its_refused_field_in_the_work(waiting: _Waiting) -> None:
    field = waiting.votes.scene.review.field
    with waiting.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET refused = 1, arrived_at = NULL WHERE id = ?",
            (str(field),),
        )

        let_answer_bring_refused_field(connection, field)

    assert waiting.world.rows(
        "SELECT f.arrived_at = o.arrived_at FROM field_of_a_sequence f"
        " JOIN observation o ON o.field_of_a_sequence = f.id WHERE f.id = ?",
        str(field),
    ) == [(1,)]


@pytest.mark.parametrize("corrected", [False, True], ids=["it waits", "another species"])
def test_no_answer_that_the_species_stops_is_a_late_act(
    waiting: _Waiting, *, corrected: bool
) -> None:
    if corrected:
        waiting.correct_to_the_puma()

    listed = AnswerView(OwnerFile.of(waiting.world.folder, Module.ANNOTATION)).uncounted_answers()

    # A coordinator has nothing to decide: the species alone stops the answer or lets it count.
    assert listed == []


def test_only_a_corrected_species_lets_her_name_the_individual_on_another_track(
    waiting: _Waiting,
) -> None:
    scene, beside = waiting.votes.scene, TrackId(uuid.uuid4())
    reads = IdentifyingReads(waiting.world.own.connection)

    def on_other_track() -> tuple[ObservationId, TrackId] | None:
        return reads.answer_naming_on_other_track(
            waiting.anna, waiting.named, sequence=scene.sequence, track=beside
        )

    while_it_waits = on_other_track()
    waiting.correct_to_the_puma()

    assert while_it_waits == (waiting.answer, scene.track)
    assert on_other_track() is None


def test_her_sequence_is_answered_until_the_species_is_corrected(waiting: _Waiting) -> None:
    connection, sequence = waiting.world.own.connection, waiting.votes.scene.sequence
    standing = StandingReads(connection, waiting.anna, [waiting.individual_field])

    def answered() -> tuple[bool, bool]:
        return standing.of(sequence).answered, answered_by(connection, str(waiting.anna), sequence)

    while_it_waits = answered()
    waiting.correct_to_the_puma()

    assert (while_it_waits, answered()) == ((True, True), (False, False))


def _before_and_after(waiting: _Waiting, read: Callable[[], object]) -> tuple[object, object]:
    """Read once while the answer waits, and once after the species is corrected to the puma."""
    while_it_waits = read()
    waiting.correct_to_the_puma()
    return while_it_waits, read()


def test_a_message_to_her_waits_for_an_answer_again_once_the_species_is_corrected(
    waiting: _Waiting,
) -> None:
    author = waiting.votes.expert()

    def reads_after_answering() -> bool:
        return (
            waiting.world.service.get_addressee_notice(
                author, waiting.votes.scene.sequence, waiting.individual_field, waiting.anna
            )
            is not None
        )

    assert _before_and_after(waiting, reads_after_answering) == (False, True)


def test_her_progress_counts_the_answer_until_the_species_is_corrected(waiting: _Waiting) -> None:
    def answered() -> int:
        service = waiting.world.service
        return service.get_review_progress(waiting.anna, waiting.assignment).answered

    assert _before_and_after(waiting, answered) == (1, 0)


def test_what_arrived_of_her_work_holds_the_answer_until_the_species_is_corrected(
    waiting: _Waiting,
) -> None:
    def answered() -> bool:
        # Every computer reads her work alike here, from the records that arrived (D-370).
        held = ReviewReads(waiting.world.own.connection).held_rows(
            waiting.anna, waiting.assignment, arrived_only=True
        )
        return {each.field: each.answered for each in held}[waiting.votes.scene.review.field]

    assert _before_and_after(waiting, answered) == (True, False)


def test_her_batch_asks_her_the_field_again_once_the_species_is_corrected(
    waiting: _Waiting,
) -> None:
    def answered() -> bool:
        reads = DoubtRows(waiting.world.own.connection)
        rows = reads.held_by(waiting.votes.scene.review.offer.batch)
        doubt = DoubtKey(waiting.votes.scene.sequence, waiting.individual_field)
        return (waiting.votes.scene.review.field, waiting.anna) in reads.work_on(rows)[
            doubt
        ].answers

    assert _before_and_after(waiting, answered) == (True, False)


def test_her_batch_keeps_a_place_for_her_second_answer(waiting: _Waiting) -> None:
    waiting.correct_to_the_puma()

    places = ConsensusLimits(waiting.world.own, None).people_allowed(
        waiting.votes.scene.review.offer.batch, BatchPeople(holders=frozenset({waiting.anna}))
    )

    # The individual takes two experts who agree. She is one of them, since PACHA asks her again.
    assert places == 2


def test_the_preview_of_a_rule_counts_nobody_for_an_answer_on_the_corrected_species(
    waiting: _Waiting,
) -> None:
    waiting.correct_to_the_puma()
    ((organisation,),) = waiting.world.rows("SELECT DISTINCT organisation FROM consensus_rule")

    effect = RuleEffects(waiting.world.own.connection, None).effect(
        OrganisationId(uuid.UUID(str(organisation))),
        bare_parameters(expert_starting_reliability=0.8),
        waiting.world.clock.now(),
        str,
        positions_under=lambda _: (),
    )

    # An expert then weighs 1.39 points, and the individual takes three of them for its 2.94. Six
    # people hold the batch, so three are more than it needs.
    assert [each.people_difference for each in effect.batches_holding_more] == [-3]


def test_a_discard_of_the_answer_on_the_old_species_ends_the_individual_to_confirm(
    waiting: _Waiting,
) -> None:
    waiting.correct_to_the_puma()
    connection, field = waiting.world.own.connection, waiting.votes.scene.review.field
    # An experts' check keeps its rows whatever the queue says. Here only the wait keeps the row.
    with waiting.world.own.transaction():
        connection.execute("DELETE FROM review_queue_entry WHERE reason <> 'individual to confirm'")
    reads, batch = DoubtRows(connection), waiting.votes.scene.review.offer.batch

    def waits(discarded: frozenset[ObservationId]) -> bool:
        left = reads.held_by(batch, FieldStates(connection).without(discarded))
        return any(each.identifier == field and each.waits_in_queue for each in left)

    assert waits(frozenset())
    assert not waits(frozenset({waiting.answer}))


def test_the_summary_before_a_discard_and_her_own_list_hold_the_answer_that_waits(
    waiting: _Waiting,
) -> None:
    service, coordinator = waiting.world.service, waiting.votes.expert()

    summary = service.get_answer_summary(coordinator, waiting.assignment)
    listed = service.list_person_answers(waiting.anna, waiting.anna, waiting.assignment)

    assert summary.answer_count == 1
    assert [each.field for each in summary.fields] == [waiting.individual_field]
    assert len(listed) == 1


def test_her_answer_bars_her_correction_until_the_species_is_corrected(waiting: _Waiting) -> None:
    def barred() -> bool:
        field = waiting.votes.scene.review.field
        return answered_before(waiting.world.own.connection, field, waiting.anna)

    assert _before_and_after(waiting, barred) == (True, False)


def _final_individual(waiting: _Waiting, person: PersonId) -> list[frozenset[FieldValueId]]:
    """Read which individual her answer on the Final field names, as her score compares it."""
    found = read_answers_on_final_fields(waiting.world.own.connection, person)
    return [each.given.values for each in found if each.sequence == waiting.votes.scene.sequence]


def test_her_score_reads_a_second_proposal_as_the_first_one(waiting: _Waiting) -> None:
    votes = waiting.votes
    proposers = [votes.expert() for _ in range(3)]
    waiting.agree_on_the_bear()
    made = [votes.proposal(each) for each in proposers]

    for person, (proposed, creation) in zip(proposers, made, strict=True):
        votes.land(creation, votes.individual_answer(person, proposed))

    first, _ = made[0]
    assert _final_individual(waiting, proposers[1]) == [frozenset({FieldValueId(first)})]


def test_her_score_reads_an_absorbed_individual_as_the_one_kept(waiting: _Waiting) -> None:
    votes, bear_2 = waiting.votes, waiting.votes.scene.individual("Bear 2")
    carla = votes.expert()
    waiting.agree_on_the_bear()
    votes.land(votes.individual_answer(carla, waiting.named))

    votes.scene.merge(bear_2, waiting.named)
    votes.land(*waiting.world.outbox.appended[-1])

    assert _final_individual(waiting, carla) == [frozenset({FieldValueId(bear_2)})]


def test_the_preview_of_a_late_name_asks_the_expert_whom_its_disagreement_needs(
    waiting: _Waiting,
) -> None:
    votes, bear_2 = waiting.votes, waiting.votes.scene.individual("Bear 2")
    *agreeing, dana = (votes.expert() for _ in range(3))
    coordinator = votes.scene.review.another_expert(Role.COORDINATOR)
    waiting.agree_on_the_bear()
    votes.land(*(votes.individual_answer(each, waiting.named) for each in agreeing))
    late = votes.individual_answer(dana, bear_2)
    votes.land(late)
    with waiting.world.own.transaction() as connection:
        # She corrected the field outside her batch, once her role had ended, so her answer does
        # not count until a coordinator counts it.
        connection.execute(
            "UPDATE answer SET assignment = NULL, counted = 0, not_counted_reason = ? WHERE id = ?",
            (NotCountedReason.ROLE_OR_ACCESS_ENDED.value, str(late.identifier)),
        )
        connection.execute("DELETE FROM review_queue_entry")

    # The decision would arrive after every record here, as it does on the computer she works on.
    clock = waiting.world.clock
    clock.advance(stamp_at(waiting.world.minutes + 1) - clock.now())

    effect = waiting.world.service.get_late_acts_effect(coordinator, {late.identifier})

    # The field stays Final on Bear 1, and one expert checks the answer that disagrees. Three
    # holders never named the individual, so two of them are more than the batch needs.
    assert effect.leaving_final == ()
    assert [each.people_difference for each in effect.batches_holding_more] == [-2]
