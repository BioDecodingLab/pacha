"""When an expert has finished a doubtful field that is answered for several animals (UC-16 V4).

Every scene runs on PACHA's own operations and lands their records, so the rule judges the fields
and fills the review queue itself. An expert has finished the field once no animal of it waits for
her: an animal that someone flagged after her answer still waits, an animal of a sensitive species
waits for a second expert, and an animal that nobody doubted waits for no expert.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.errors import BatchNothingLeftForHolder, ReviewBatchNothingLeft
from pacha.shared_kernel.dtos import Answer, BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentKind,
    FieldKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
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

    def review(self, animal: FoundedBatch, person: PersonId | None = None) -> None:
        """Let an expert, the scene's own when None, answer the observation type of an animal."""
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(self.batch.kinds[1]["Animal"]),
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


def test_an_expert_who_answered_one_animal_fills_a_place_while_another_one_waits(
    review: _Review,
) -> None:
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[1])
    offered = review.cut()
    review.take(offered)
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

    review.review(review.batch)
    (need,) = review.world.service.list_batch_needs(coordinator, {offered.batch})

    # The second animal takes two experts beside her, who holds the batch and answered the field.
    assert need.more_people_allowed == 2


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
    review.take(offered)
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
    assert (review.sequences_left(), review.shown()) == (0, [])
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
