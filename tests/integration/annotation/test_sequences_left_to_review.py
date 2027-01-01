"""The kernel tells which sequences an expert still has to review (UC-16 main.2, D-1018).

``sequences_left_to_review`` hides a Final value, in the report of an exchange, from an expert who
still has to answer a field of the sequence blind. An expert takes a review batch of one flagged
field, each case changes what her screen would read of it, and the statement then tells whether the
sequence waits for her. The people are invented.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AssignmentState, ReviewReason, Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import ModelId, PersonId, SequenceId
from pacha.shared_kernel.review_waits import sequences_left_to_review
from pacha.shared_kernel.views import OwnerFile
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.consensus import FoundedBatch, Voter
from tests.support.take import Offer


@dataclass(frozen=True)
class _Scene:
    """A review batch over one flagged field of a sequence of two animals, which an expert took.

    Attributes:
        review: The two animals, whose first one is flagged.
        offer: The review batch.
        taken: The expert, who holds no other batch, with her assignment.
    """

    review: AnimalsUnderReview
    offer: Offer
    taken: Voter

    def change(self, statement: str, *values: object) -> None:
        """Change rows of Annotation's file as no record of the scene does."""
        with self.review.world.own.transaction() as connection:
            connection.execute(statement, values)


def _left_to(reader: PersonId, review: AnimalsUnderReview) -> list[SequenceId]:
    file = OwnerFile.of(review.world.folder, Module.ANNOTATION)
    rows = file.rows(*sequences_left_to_review(reader))
    return [SequenceId(uuid.UUID(str(sequence))) for (sequence,) in rows]


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[_Scene]:
    with AnimalsUnderReview.open(tmp_path) as review:
        review.flag(review.batch, review.annotators[0])
        review.annotate(review.second, "Animal", *review.annotators)
        offer = review.cut()
        yield _Scene(review, offer, review.take(offer, review.another_expert()))


def _end_the_assignment_of(person: PersonId, scene: _Scene) -> None:
    scene.change(
        "UPDATE assignment SET state = ? WHERE holder = ?",
        AssignmentState.COMPLETE.value,
        str(person),
    )


def _nothing(scene: _Scene) -> None:
    del scene  # The untouched scene leaves the sequence to her.


def _her_assignment_ended(scene: _Scene) -> None:
    _end_the_assignment_of(scene.taken.person, scene)


def _the_field_left_the_batch(scene: _Scene) -> None:
    scene.change("UPDATE held_field SET held = 0")


def _the_doubt_ended(scene: _Scene) -> None:
    scene.change("UPDATE review_queue_entry SET waiting = 0")


def _the_batch_is_her_own_check(scene: _Scene) -> None:
    _the_doubt_ended(scene)
    scene.review.make_experts_check(scene.offer, scene.taken.person)


def _the_batch_is_the_check_of_another_expert(scene: _Scene) -> None:
    _the_doubt_ended(scene)
    scene.review.make_experts_check(scene.offer, scene.review.her.person)


def _her_own_check_is_another_batch(scene: _Scene) -> None:
    _the_doubt_ended(scene)
    scene.change(
        "INSERT INTO review_batch (id, is_experts_check, checked_by) VALUES (?, 1, ?)",
        str(uuid.uuid4()),
        str(scene.taken.person),
    )


def _only_the_other_animal_waits(scene: _Scene) -> None:
    scene.change(
        "UPDATE review_queue_entry SET field_of_a_sequence = ?", str(scene.review.second.kind_row)
    )


def _only_a_field_outside_the_batch_waits(scene: _Scene) -> None:
    scene.change(
        "UPDATE review_queue_entry SET field_of_a_sequence ="
        " (SELECT id FROM field_of_a_sequence WHERE field = ? LIMIT 1)",
        str(scene.review.batch.behaviours[0]),
    )


def _an_expert_answered_only_the_other_animal_of_a_sensitive_species(scene: _Scene) -> None:
    # The mark of the first animal ended, and no expert's answer on it asks for a second one.
    scene.change(
        "UPDATE review_queue_entry SET waiting = 0, reason = ?",
        ReviewReason.SENSITIVE_SPECIES.value,
    )
    scene.change(
        "UPDATE answer SET author_role = ? WHERE id IN"
        " (SELECT id FROM observation WHERE field_of_a_sequence = ?)",
        Role.EXPERT.value,
        str(scene.review.second.kind_row),
    )


def _only_a_joined_track_waits(scene: _Scene) -> None:
    _only_the_other_animal_waits(scene)
    scene.change(
        "INSERT INTO removal_record (id, removed, counts_on) VALUES (?, ?, ?)",
        str(uuid.uuid4()),
        str(scene.review.second.track),
        str(scene.review.batch.track),
    )


def _she_answers(scene: _Scene) -> None:
    scene.review.review(scene.review.batch, scene.taken.person)


def _her_answer_is_discarded(scene: _Scene) -> None:
    _she_answers(scene)
    scene.change(
        "INSERT INTO discard_discarded_answers SELECT ?, id FROM answer WHERE classified_by = ?",
        str(uuid.uuid4()),
        str(scene.taken.person),
    )
    scene.change("UPDATE review_queue_entry SET waiting = 1")
    scene.change("UPDATE assignment SET state = ?", AssignmentState.BEING_WORKED.value)
    scene.change("UPDATE held_field SET held = 1")


def _she_raised_the_doubt(scene: _Scene) -> None:
    scene.change("UPDATE review_queue_entry SET raised_by = ?", str(scene.taken.person))


def _she_doubted_the_other_animal(scene: _Scene) -> None:
    scene.review.doubt_in_an_analysis(scene.review.second, scene.taken.person)


def _she_doubted_the_label_of_a_model(scene: _Scene) -> None:
    _she_raised_the_doubt(scene)
    scene.change("UPDATE review_queue_entry SET model_label = ?", str(ModelId(uuid.uuid4())))


def _she_showed_the_answers(scene: _Scene) -> None:
    scene.change(
        "INSERT INTO shown_field"
        " (id, shown_at, field_of_a_sequence, person, sequence, closes_answers)"
        " VALUES (?, ?, ?, ?, ?, 0)",
        str(uuid.uuid4()),
        to_column(scene.review.world.clock.now()),
        str(scene.review.batch.kind_row),
        str(scene.taken.person),
        str(scene.review.batch.sequence),
    )


def _she_showed_the_one_animal_of_her_check(scene: _Scene) -> None:
    # The check holds the row of the first animal alone, and no doubt waits on the second one.
    _the_batch_is_her_own_check(scene)
    _she_showed_the_answers(scene)


def _the_sequence_is_in_repair(scene: _Scene) -> None:
    scene.change(
        "INSERT INTO sequence_repair (sequence, in_repair) VALUES (?, 1)",
        str(scene.review.batch.sequence),
    )


@pytest.mark.parametrize(
    ("change", "waits"),
    [
        (_nothing, True),
        (_her_assignment_ended, False),
        (_the_field_left_the_batch, False),
        (_the_doubt_ended, False),
        (_the_batch_is_her_own_check, True),
        (_the_batch_is_the_check_of_another_expert, False),
        (_her_own_check_is_another_batch, False),
        (_only_the_other_animal_waits, True),
        (_only_a_field_outside_the_batch_waits, False),
        (_an_expert_answered_only_the_other_animal_of_a_sensitive_species, False),
        (_only_a_joined_track_waits, False),
        (_she_answers, False),
        (_her_answer_is_discarded, True),
        (_she_raised_the_doubt, False),
        (_she_doubted_the_other_animal, True),
        (_she_doubted_the_label_of_a_model, True),
        (_she_showed_the_answers, False),
        (_she_showed_the_one_animal_of_her_check, False),
        (_the_sequence_is_in_repair, True),
    ],
    ids=lambda case: getattr(case, "__name__", str(case)).strip("_"),
)
def test_a_sequence_is_left_to_an_expert_while_a_field_of_her_batch_waits_for_her(
    scene: _Scene, change: Callable[[_Scene], object], *, waits: bool
) -> None:
    change(scene)

    sequence = scene.review.batch.sequence
    assert _left_to(scene.taken.person, scene.review) == ([sequence] if waits else [])
    assert _left_to(scene.review.her.person, scene.review) == []


def test_a_take_leaves_her_a_sequence_to_review_only_once_it_arrived(tmp_path: Path) -> None:
    with AnimalsUnderReview.open(tmp_path) as review:
        review.flag(review.batch, review.annotators[0])
        offer, expert = review.cut(), review.another_expert()
        review.world.service.take_batch(expert, offer.batch)
        while_it_waits = _left_to(expert, review)

        review.batch.arrive_waiting()

        # PACHA may still take the batch back until the take counts (UC-01 main.4, E9.1).
        assert while_it_waits == []
        assert _left_to(expert, review) == [review.batch.sequence]


def test_a_batch_leaves_her_no_other_sequence_on_which_its_field_waits(tmp_path: Path) -> None:
    with AnimalsUnderReview.open(tmp_path, apart=True) as review:
        for animal in (review.batch, review.second):
            review.flag(animal, review.annotators[0])
        offer = review.cut()

        taken = review.take(offer, review.another_expert())

        assert _left_to(taken.person, review) == [review.batch.sequence]


@pytest.fixture(name="pair")
def _pair(tmp_path: Path) -> Iterator[AnimalsUnderReview]:
    """Two animals, each flagged on a sequence of its own, whose batch the first expert took."""
    with AnimalsUnderReview.open(tmp_path, apart=True) as review:
        animals = (review.batch, review.second)
        for animal in animals:
            review.flag(animal, review.annotators[0])
        review.take(review.cut_over(*[(animal.sequence, animal.kinds[0]) for animal in animals]))
        yield review


def _escalate(
    review: AnimalsUnderReview, member: PersonId, holder: PersonId, *animals: FoundedBatch
) -> None:
    # A later escalation is one that began after hers, so time passes between the two.
    review.world.clock.advance(dt.timedelta(minutes=1))
    review.world.service.escalate_fields(
        member,
        {animal.kind_row for animal in animals},
        Doubt(reason=None, text="it may be a brocket deer"),
        holder,
    )
    review.batch.arrive_waiting()


def test_an_escalation_leaves_each_sequence_to_its_holder_until_she_gives_the_field_back(
    pair: AnimalsUnderReview,
) -> None:
    first, second = pair.batch, pair.second
    specialist = pair.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    _escalate(pair, pair.her.person, specialist, first, second)
    escalated = _left_to(pair.her.person, pair), set(_left_to(specialist, pair))

    pair.world.service.give_back_field(
        specialist, first.kind_row, "nothing tells the two deer apart"
    )
    pair.batch.arrive_waiting()

    assert escalated == ([], {first.sequence, second.sequence})
    assert _left_to(specialist, pair) == [second.sequence]


def test_an_expert_who_escalates_an_escalated_field_on_keeps_the_other_one_to_review(
    pair: AnimalsUnderReview,
) -> None:
    first, second = pair.batch, pair.second
    another, third = pair.another_expert(), pair.another_expert()
    _escalate(pair, pair.her.person, another, first, second)

    _escalate(pair, another, third, first)

    assert _left_to(another, pair) == [second.sequence]
    assert _left_to(third, pair) == [first.sequence]


def test_an_escalation_that_ended_leaves_its_holder_no_sequence(scene: _Scene) -> None:
    review, another = scene.review, scene.review.another_expert()
    _escalate(review, scene.taken.person, another, review.batch)

    _end_the_assignment_of(another, scene)

    assert _left_to(another, review) == []
