"""When an expert has finished a doubtful field that is answered for several animals (UC-16 V4).

Every scene runs on PACHA's own operations and lands their records, so the rule judges the fields
and fills the review queue itself. An expert has finished the field once no animal of it waits for
her: an animal that someone flagged after her answer still waits, an animal of a sensitive species
waits for a second expert, and an animal that nobody doubted waits for no expert.
"""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.domain import Audit, AuditDisagreement
from pacha.annotation.doubt_reads import DoubtRows, RowInReview
from pacha.annotation.errors import BatchNothingLeftForHolder, ReviewBatchNothingLeft
from pacha.shared_kernel.dtos import Answer, BatchNaming, Doubt, NamedPerson
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentKind,
    AssignmentState,
    AuditModel,
    FieldKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import make_record
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.consensus import FoundedBatch, Voter, take_batch
from tests.support.take import Offer, Scene


@dataclass(frozen=True)
class _Review:
    """Two animals of one sequence, which annotators answer and an expert reviews.

    Attributes:
        batch: The annotation batch, over the first animal.
        second: The same batch, over the second animal.
        annotators: Two annotators who hold the annotation batch.
        her: The expert, who is an annotator too and holds the annotation batch.
    """

    batch: FoundedBatch
    second: FoundedBatch
    annotators: tuple[Voter, Voter]
    her: Voter

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.batch.world

    def annotate(self, animal: FoundedBatch, kind: str, *voters: Voter) -> None:
        """Let annotators give an animal the same observation type, and land their acts."""
        for voter in voters:
            animal.answer(voter, kind, "Camina")
        self.batch.arrive_waiting()

    def flag(self, animal: FoundedBatch, annotator: Voter) -> None:
        """Let an annotator flag the observation type of an animal, and land her act."""
        animal.flag(annotator, "Camina")
        self.batch.arrive_waiting()

    def doubt_in_an_analysis(self, animal: FoundedBatch) -> None:
        """Let an expert doubt an animal's type behind a figure, and land her act (UC-21 V16)."""
        doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
        self.world.service.doubt_field(self.another_expert(), animal.kind_row, doubt)
        self.batch.arrive_waiting()

    def audit(self, animal: FoundedBatch, preferred: str) -> None:
        """Land an audit whose model prefers another type for an animal (UC-47 V3.2)."""
        ((organisation, rule),) = self.world.rows("SELECT organisation, id FROM consensus_rule")
        disagreement = AuditDisagreement(
            found_by=AuditModel.MACE,
            confidence=0.8,
            field_of_a_sequence=animal.kind_row,
            preferred_value=self.batch.kinds[1][preferred],
        )
        self.world.arrive(
            make_record(
                self.world.clock,
                record_type=Audit.record_type,
                version=1,
                author=PersonId(uuid.uuid4()),
                key=self.world.key,
                body=Audit(
                    id=RecordId(uuid.uuid4()),
                    organisation=OrganisationId(uuid.UUID(str(organisation))),
                    made_at=self.world.clock.now(),
                    ran_under=RecordId(uuid.UUID(str(rule))),
                    disagreements=(disagreement,),
                ).body(),
            )
        )

    def make_species(self, *, sensitive: str, plain: str) -> None:
        """Make the observation type the species field, with two of its values as species.

        Args:
            sensitive: The Spanish name of the value that the rule marks sensitive (D-696).
            plain: The Spanish name of a value that it does not mark.
        """
        field, values = self.batch.kinds
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(field)),
            )
            connection.executemany(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, 'species', ?, 0)",
                [
                    (str(values[sensitive]), "Tapirus inventus", 1),
                    (str(values[plain]), "Odocoileus inventus", 0),
                ],
            )

    def cut(self, reason: ReviewReason = ReviewReason.FLAG) -> Offer:
        """Cut the review batch over the observation type of the sequence, and land it."""
        offer = Scene(self.world).review_batch_over(
            ((self.batch.sequence, self.batch.kinds[0]),), reason
        )
        self.batch.arrive_waiting()
        return offer

    def another_expert(self) -> PersonId:
        """Make one more expert, who has answered nothing."""
        return self.world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)

    def take(self, review: Offer, person: PersonId | None = None) -> Voter:
        """Let an expert take the review batch, the scene's own when None, and land her take."""
        taken = take_batch(self.world, review, person or self.her.person)
        self.batch.arrive_waiting()
        return taken

    def review(
        self, animal: FoundedBatch, person: PersonId | None = None, kind: str = "Animal"
    ) -> None:
        """Let an expert, the scene's own when None, answer the observation type of an animal."""
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(self.batch.kinds[1][kind]),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        self.world.service.record_answer(person or self.her.person, animal.kind_row, answer)
        self.batch.arrive_waiting()

    def needs_offered_to(self, person: PersonId) -> list[int]:
        """Give the answers that each doubtful field on offer to an expert still needs."""
        offers = self.world.service.list_offered_review_batches(person, local_media_only=False)
        return [need.answers_still_needed for each in offers for need in each.doubtful_fields]

    def needs_to_distribute(self, review: Offer, coordinator: PersonId) -> list[int]:
        """Give the answers that the review batch still needs, once if a coordinator sees it."""
        listed = self.world.service.list_batches_to_distribute(coordinator)
        return [each.answers_needed for each in listed if each.batch == review.batch]

    def rows_held(
        self, review: Offer, discarded: frozenset[ObservationId] = frozenset()
    ) -> tuple[RowInReview, ...]:
        """Read the rows that count in the review batch, once some answers are discarded."""
        connection = self.world.own.connection
        without = FieldStates(connection).without(discarded)
        return DoubtRows(connection).held_by(review.batch, without)

    def asking(self, rows: tuple[RowInReview, ...]) -> set[str]:
        """Name the animals that ask an expert for an answer, by the rows that count."""
        asking = {each.identifier for each in rows if each.waits_in_queue or not each.is_final}
        named = {"first": self.batch, "second": self.second}
        return {name for name, animal in named.items() if animal.kind_row in asking}

    def answers_of(self, expert: Voter) -> frozenset[ObservationId]:
        """Give the answers of an expert in the review batch that she took."""
        found = self.world.rows(
            "SELECT id FROM answer WHERE assignment = ?", str(expert.assignment)
        )
        return frozenset(ObservationId(uuid.UUID(str(answer))) for (answer,) in found)

    def discard(self, expert: Voter) -> None:
        """Let an expert end her batch and a coordinator discard her answers, and land both acts."""
        coordinator = self.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        service = self.world.service
        service.end_batch(expert.person, expert.assignment)
        service.discard_assignment_answers(
            coordinator, expert.assignment, "she mistook the species", {self.batch.kinds[0]}
        )
        self.batch.arrive_waiting()

    def shown(self) -> list[FieldOfASequenceId]:
        """Give the rows of the next doubtful field that PACHA shows her."""
        found = self.world.service.get_next_doubtful_field(
            self.her.person, None, local_media_only=False
        )
        return [] if found is None else [each.field for each in found.fields]

    def sequences_left(self) -> int:
        """Give the sequences that her open review assignment still has for her."""
        held = self.world.service.get_open_assignment(self.her.person, AssignmentKind.REVIEW)
        assert held is not None
        assert held.sequences_left is not None
        return held.sequences_left


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[_Review]:
    with PartitionWorld.open(tmp_path) as world:
        batch = FoundedBatch.found(world)
        give_facts(world, [batch.sequence])
        first, second = batch.with_more_animals(1)
        her = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR, Role.EXPERT)
        voters = batch.take(), batch.take(), take_batch(world, batch.offer, her)
        batch.arrive_waiting()
        yield _Review(first, second, voters[:2], voters[2])


def test_an_expert_who_answered_one_animal_as_an_annotator_may_review_another(
    review: _Review,
) -> None:
    review.batch.answer(review.her, "Animal", "Camina")
    review.flag(review.second, review.annotators[0])
    offered = review.cut()

    review.take(offered)

    assert review.sequences_left() == 1
    assert review.shown() == [review.second.kind_row]


def test_an_expert_who_ended_her_batch_may_take_it_again_for_an_animal_flagged_later(
    review: _Review,
) -> None:
    review.flag(review.batch, review.annotators[0])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch)
    review.world.service.end_batch(taken.person, taken.assignment)
    review.flag(review.second, review.annotators[1])
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    naming = BatchNaming(
        batch=offered.batch,
        people=frozenset({NamedPerson(person=taken.person, time_limit=None)}),
    )

    refused = review.world.service.list_refused_people(coordinator, {naming}, None)
    offers = review.world.service.list_offered_review_batches(taken.person, local_media_only=False)
    review.take(offered)

    assert not refused
    assert [(each.batch, each.fields_left) for each in offers] == [(offered.batch, 1)]
    assert review.shown() == [review.second.kind_row]


def test_a_sequence_stays_left_for_an_expert_until_she_answered_every_flagged_animal(
    review: _Review,
) -> None:
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[1])
    review.take(review.cut())

    review.review(review.batch)
    after_one = review.sequences_left(), review.shown()
    review.review(review.second)
    after_both = review.sequences_left(), review.shown()

    assert after_one == (1, [review.second.kind_row])
    assert after_both == (0, [])


def test_an_expert_who_answered_one_animal_still_answers_another_that_waits(
    review: _Review,
) -> None:
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[1])
    offered = review.cut()
    review.take(offered)
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

    review.review(review.batch)
    (need,) = review.world.service.list_batch_needs(coordinator, {offered.batch})

    # The second animal takes two experts. She holds the batch and receives a doubtful field one
    # animal at a time, so she is one of the two (UC-16 V4).
    assert need.more_people_allowed == 1


def _an_expert_doubted_both_in_an_analysis(review: _Review) -> None:
    """Let an annotator name both animals and an expert doubt both behind a figure."""
    for animal in (review.batch, review.second):
        review.annotate(animal, "Animal", review.annotators[0])
        review.doubt_in_an_analysis(animal)


def _the_audit_disputes_one_beside_a_flag(review: _Review) -> None:
    """Let the audit dispute a Final animal, beside a flagged one that takes one more answer."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.second, review.annotators[0])
    review.annotate(review.second, "Animal", review.annotators[1])
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.audit(review.batch, "Persona")


@pytest.mark.parametrize(
    "doubt",
    [_an_expert_doubted_both_in_an_analysis, _the_audit_disputes_one_beside_a_flag],
    ids=["doubted in an analysis", "disputed by the audit"],
)
def test_a_final_animal_whose_doubt_an_expert_answered_asks_for_nobody_more(
    review: _Review, doubt: Callable[[_Review], None]
) -> None:
    """The holder gives the other animal the one answer it needs (UC-07 V3, D-731)."""
    doubt(review)
    offered = review.cut()
    review.take(offered)
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

    review.review(review.batch)
    (need,) = review.world.service.list_batch_needs(coordinator, {offered.batch})

    assert [animal.states()[0][0] for animal in (review.batch, review.second)] == ["Final", "Open"]
    assert need.more_people_allowed == 0


def test_an_animal_that_nobody_doubted_leaves_nothing_for_an_expert_who_answered_the_doubt(
    review: _Review,
) -> None:
    review.flag(review.batch, review.annotators[0])
    review.second.answer(review.annotators[1], "Animal", "Camina")
    review.batch.arrive_waiting()
    offered = review.cut()
    taken = review.take(offered)

    review.review(review.batch)
    left = review.sequences_left(), review.shown()
    review.world.service.end_batch(taken.person, taken.assignment)
    review.batch.arrive_waiting()

    assert left == (0, [])
    with pytest.raises(BatchNothingLeftForHolder):
        review.take(offered)


@pytest.mark.parametrize("keeps_the_doubted", [True, False], ids=["doubted row", "other row"])
def test_a_review_batch_asks_no_answer_on_an_animal_that_nobody_doubted(
    review: _Review,
    keeps_the_doubted: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    """The batch keeps the row that arrived first, whether or not someone doubted its animal."""
    doubted, other = review.batch, review.second
    if keeps_the_doubted:
        review.flag(doubted, review.annotators[0])
    other.answer(review.annotators[1], "Animal", "Camina")
    review.batch.arrive_waiting()
    if not keeps_the_doubted:
        review.flag(doubted, review.annotators[0])
    offered = review.cut()
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    first, second, third = (review.another_expert() for _ in range(3))
    service = review.world.service

    # The scene's own expert takes the batch and answers nothing.
    taken = review.take(offered)
    review.take(offered, first)
    review.review(doubted, first)
    fields = service.list_batch_field_needs(coordinator, offered.batch)
    (batch,) = service.list_batch_needs(coordinator, {offered.batch})
    after_one = (
        review.needs_offered_to(second),
        batch.answers_needed,
        review.needs_to_distribute(offered, coordinator),
    )
    review.take(offered, second)
    review.review(doubted, second)

    ((kept,),) = review.world.rows("SELECT field_of_a_sequence FROM held_field")
    assert kept == str((doubted if keeps_the_doubted else other).kind_row)
    assert after_one == ([1], 1, [1])
    assert {each.sequence_field: each.agreeing_answers_needed for each in fields} == {
        doubted.kind_row: 1
    }
    assert not review.needs_offered_to(third)
    assert not review.needs_to_distribute(offered, coordinator)
    # Nothing is left for the scene's expert, so PACHA completes her assignment (UC-16 V14.1).
    assert (
        service.get_open_assignment(review.her.person, AssignmentKind.REVIEW),
        review.world.rows("SELECT state FROM assignment WHERE id = ?", str(taken.assignment)),
        review.shown(),
    ) == (None, [(AssignmentState.COMPLETE.value,)], [])
    with pytest.raises(BatchNothingLeftForHolder):
        review.take(offered, third)
    with pytest.raises(ReviewBatchNothingLeft):
        service.list_batch_field_needs(coordinator, offered.batch)


@pytest.mark.parametrize("keeps_the_disputed", [True, False], ids=["disputed row", "other row"])
def test_an_animal_that_one_expert_left_open_stays_on_offer_until_a_second_one_answers_it(
    review: _Review,
    keeps_the_disputed: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    """An expert who agrees on a sensitive species ends its wait, not its review (UC-07 V3)."""
    review.make_species(sensitive="Animal", plain="Persona")
    disputed, other = review.batch, review.second
    dissenting = review.batch.take(), review.batch.take()
    review.batch.arrive_waiting()
    # The scene's own expert answers the other animal as an annotator, before or after the votes.
    if not keeps_the_disputed:
        review.annotate(other, "Persona", review.her)
    review.annotate(disputed, "Animal", *review.annotators)
    review.annotate(disputed, "Persona", *dissenting)
    if keeps_the_disputed:
        review.annotate(other, "Persona", review.her)
    offered = review.cut(ReviewReason.SENSITIVE_SPECIES)
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    first, third = review.another_expert(), review.another_expert()

    review.take(offered, first)
    review.review(disputed, first)
    fields = review.world.service.list_batch_field_needs(coordinator, offered.batch)
    after_one = (
        review.needs_offered_to(review.her.person),
        review.needs_to_distribute(offered, coordinator),
    )
    review.take(offered)
    review.review(disputed)

    ((kept,),) = review.world.rows("SELECT field_of_a_sequence FROM held_field")
    assert kept == str((disputed if keeps_the_disputed else other).kind_row)
    assert {each.sequence_field: each.agreeing_answers_needed for each in fields} == {
        disputed.kind_row: 1
    }
    assert after_one == ([1], [1])
    assert [animal.states()[0][0] for animal in (disputed, other)] == ["Final", "Open"]
    assert not review.needs_offered_to(third)


# --- The animals that ask an expert for an answer once a discard lands (UC-07 V1.2)


def _she_alone_dissents(review: _Review) -> tuple[Offer, Voter]:
    """Let her alone keep a flagged animal open, on which another expert agrees with the rest."""
    review.flag(review.batch, review.annotators[0])
    review.annotate(review.batch, "Animal", review.annotators[1])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch, kind="Persona")
    review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _she_answered_an_animal_that_nobody_doubted(review: _Review) -> tuple[Offer, Voter]:
    """Let her answer make an animal Final that is in no doubt, beside a Final one that was."""
    review.flag(review.batch, review.annotators[0])
    review.annotate(review.second, "Animal", review.annotators[1])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second)
    for _ in range(2):
        review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _the_annotators_agree_no_more(review: _Review) -> tuple[Offer, Voter]:
    """Let one of two annotators change her answer after an expert agreed with both of them."""
    review.make_species(sensitive="Animal", plain="Persona")
    dissenting = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)
    review.annotate(review.batch, "Persona", dissenting)
    offered = review.cut(ReviewReason.SENSITIVE_SPECIES)
    taken = review.take(offered)
    review.review(review.batch)
    review.annotate(review.batch, "Vehículo", review.annotators[1])
    return offered, taken


def _another_expert_agreed_with_the_annotators(review: _Review) -> tuple[Offer, Voter]:
    """Let another expert end the wait of a sensitive species, which still needs a second one."""
    review.make_species(sensitive="Animal", plain="Persona")
    dissenting = review.batch.take(), review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)
    review.annotate(review.batch, "Persona", *dissenting)
    offered = review.cut(ReviewReason.SENSITIVE_SPECIES)
    taken = review.take(offered)
    review.review(review.batch, kind="Persona")
    review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _she_closed_a_field_that_the_random_check_took(review: _Review) -> tuple[Offer, Voter]:
    """Let her answer make an animal Final that nobody doubted, before the draw takes both."""
    with review.world.own.transaction() as connection:
        connection.execute("UPDATE consensus_rule SET random_check_share = 1.0")
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, third)
    review.annotate(review.batch, "Animal", *review.annotators)
    review.annotate(review.second, "Animal", *review.annotators)
    review.annotate(review.second, "Persona", third)
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second)
    review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _a_flag_came_while_she_alone_dissented(review: _Review) -> tuple[Offer, Voter]:
    """Let a flag arrive on the second animal, which only her answer had kept from being Final."""
    review.annotate(review.batch, "Animal", review.annotators[0])
    review.annotate(review.second, "Animal", review.annotators[0])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second, kind="Persona")
    review.review(review.second, review.take(offered, review.another_expert()).person)
    review.flag(review.second, review.annotators[1])
    return offered, taken


def _she_answered_one_of_two_flagged_animals(review: _Review) -> tuple[Offer, Voter]:
    """Let her answer the second of two animals that an annotator flagged."""
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[0])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second)
    return offered, taken


def _she_closed_a_type_that_an_expert_doubted_in_an_analysis(
    review: _Review,
) -> tuple[Offer, Voter]:
    """Let her close a type that an annotator had flagged and then named, beside a Final animal."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, review.annotators[0])
    review.annotate(review.second, "Animal", *review.annotators, third)
    review.annotate(review.batch, "Animal", *review.annotators)
    review.doubt_in_an_analysis(review.batch)
    offered = review.cut(ReviewReason.DOUBTED_IN_AN_ANALYSIS)
    taken = review.take(offered)
    review.review(review.batch)
    return offered, taken


def _she_answered_a_final_type_that_the_audit_disputed(review: _Review) -> tuple[Offer, Voter]:
    """Let her dissent on a Final animal that the audit listed, beside one that was flagged."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, third)
    review.annotate(review.second, "Animal", *review.annotators, third)
    review.audit(review.second, "Persona")
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second, kind="Persona")
    return offered, taken


def _an_annotator_agreed_after_she_closed_a_doubt_from_an_analysis(
    review: _Review,
) -> tuple[Offer, Voter]:
    """Let three annotators agree with her on a doubted animal, beside a flagged one."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.second, review.annotators[0])
    review.annotate(review.batch, "Animal", *review.annotators)
    review.doubt_in_an_analysis(review.batch)
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch)
    review.annotate(review.batch, "Animal", third)
    return offered, taken


def _the_audit_disputed_a_type_that_she_had_closed(review: _Review) -> tuple[Offer, Voter]:
    """Let the audit dispute an animal after her answer, before she answers the other animal."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[0])
    review.annotate(review.batch, "Animal", review.annotators[1])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch)
    review.audit(review.batch, "Persona")
    review.review(review.second)
    review.annotate(review.batch, "Animal", third)
    return offered, taken


@pytest.mark.parametrize(
    ("scene", "asking", "left"),
    [
        pytest.param(_she_alone_dissents, {"first"}, set(), id="the others agree without her"),
        pytest.param(
            _she_answered_an_animal_that_nobody_doubted,
            set(),
            set(),
            id="it opens an animal that nobody doubted",
        ),
        pytest.param(
            _the_annotators_agree_no_more,
            {"first"},
            set(),
            id="the annotators no longer agree on a species",
        ),
        pytest.param(
            _a_flag_came_while_she_alone_dissented,
            {"second"},
            {"first"},
            id="it takes the only doubt on the field away",
        ),
        pytest.param(
            _another_expert_agreed_with_the_annotators,
            {"first"},
            {"first"},
            id="a sensitive species still needs a second expert",
        ),
        pytest.param(
            _she_closed_a_field_that_the_random_check_took,
            {"first", "second"},
            {"first"},
            id="it opens a field that the random check took",
        ),
        pytest.param(
            _she_answered_one_of_two_flagged_animals,
            {"first", "second"},
            {"first", "second"},
            id="a flag stands on both animals",
        ),
        pytest.param(
            _she_closed_a_type_that_an_expert_doubted_in_an_analysis,
            set(),
            {"first"},
            id="a doubt from an analysis outlives an earlier flag",
        ),
        pytest.param(
            _she_answered_a_final_type_that_the_audit_disputed,
            {"first", "second"},
            {"first", "second"},
            id="a disagreement of the audit waits on a Final animal",
        ),
        pytest.param(
            _an_annotator_agreed_after_she_closed_a_doubt_from_an_analysis,
            {"second"},
            {"second"},
            id="a doubt from an analysis ends on an animal that stays Final",
        ),
        pytest.param(
            _the_audit_disputed_a_type_that_she_had_closed,
            {"first", "second"},
            {"first", "second"},
            id="a disagreement of the audit waits for a later answer of an expert",
        ),
    ],
)
def test_a_review_batch_reads_before_a_discard_as_the_discard_leaves_it(
    review: _Review,
    scene: Callable[[_Review], tuple[Offer, Voter]],
    asking: set[str],
    left: set[str],
) -> None:
    offered, expert = scene(review)
    before = review.rows_held(offered)

    foreseen = review.rows_held(offered, review.answers_of(expert))
    review.discard(expert)

    assert review.asking(before) == asking
    assert review.asking(foreseen) == left
    assert foreseen == review.rows_held(offered)
