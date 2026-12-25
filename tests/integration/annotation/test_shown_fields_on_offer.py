"""A review batch whose doubtful field a coordinator who is also an expert has shown (UC-16 E9).

She can no longer answer the field blind, so PACHA leaves it to another active expert. While she is
the only active expert, PACHA brings it back to her, marked not blind (D-744, D-782). Each scene
runs on PACHA's own operations over the module's own file and lands their records. A flag makes the
first animal doubtful, and the review batch holds that animal alone.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchPeople
from pacha.annotation.errors import BatchNothingLeftForHolder, PersonHasNothingLeftInBatch
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import AssignmentKind, RefusalReason, ReviewReason, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.consensus import draw_nothing
from tests.support.take import Offer


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[AnimalsUnderReview]:
    """An organisation whose expert is a coordinator too, and a flagged animal."""
    with AnimalsUnderReview.open(tmp_path) as review:
        draw_nothing(review.world)
        review.world.people.give(review.her.person, Role.ANNOTATOR, Role.EXPERT, Role.COORDINATOR)
        review.flag(review.batch, review.annotators[0])
        yield review


@pytest.fixture(name="coordinator")
def _coordinator(review: AnimalsUnderReview) -> PersonId:
    return review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)


def _naming(offered: Offer, person: PersonId) -> BatchNaming:
    named = NamedPerson(person=person, time_limit=None)
    return BatchNaming(batch=offered.batch, people=frozenset({named}))


def _hold_as_a_specialist(review: AnimalsUnderReview, coordinator: PersonId) -> AssignmentId:
    offered, service = review.cut(), review.world.service
    specialist = review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    service.assign_batch(coordinator, {_naming(offered, specialist)})
    review.batch.arrive_waiting()
    held = service.get_open_assignment(specialist, AssignmentKind.REVIEW)
    assert held is not None
    return held.assignment


def test_a_field_that_she_showed_is_left_to_the_other_active_expert(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    offered, her, other = review.cut(), review.her.person, review.another_expert()
    service, naming = review.world.service, _naming(offered, her)

    review.show(review.batch)

    assert review.offers_to(her) == []
    assert [batch for batch, *_ in review.offers_to(other)] == [offered.batch]
    (refused,) = service.list_refused_people(coordinator, {naming}, None)
    assert (refused.person, refused.reason) == (her, RefusalReason.NOTHING_LEFT_TO_ANSWER)
    with pytest.raises(BatchNothingLeftForHolder):
        service.take_batch(her, offered.batch)
    with pytest.raises(PersonHasNothingLeftInBatch):
        service.assign_batch(coordinator, {naming})


def test_her_own_computer_leaves_the_field_to_the_other_expert_before_her_show_arrives(
    review: AnimalsUnderReview,
) -> None:
    offered, her, service = review.cut(), review.her.person, review.world.service
    review.another_expert()

    service.open_field_answers(her, {review.batch.kind_row})

    assert review.offers_to(her) == []
    with pytest.raises(BatchNothingLeftForHolder):
        service.take_batch(her, offered.batch)


def _she_showed_the_type_of_the_other_animal(review: AnimalsUnderReview) -> None:
    review.world.service.open_field_answers(review.her.person, {review.second.kind_row})


def _she_showed_the_behaviour_of_the_same_animal(review: AnimalsUnderReview) -> None:
    animal = review.batch
    behaviour = field_identifier(animal.sequence, animal.behaviours[0], animal.track)
    review.world.service.open_field_answers(review.her.person, {behaviour})


def _another_expert_showed_the_field(review: AnimalsUnderReview) -> None:
    other = review.world.people.give(PersonId(uuid.uuid4()), Role.EXPERT, Role.COORDINATOR)
    review.world.service.open_field_answers(other, {review.batch.kind_row})


@pytest.mark.parametrize(
    "show",
    [
        _she_showed_the_type_of_the_other_animal,
        _she_showed_the_behaviour_of_the_same_animal,
        _another_expert_showed_the_field,
    ],
)
def test_a_show_of_another_row_or_by_another_person_leaves_the_field_to_her(
    review: AnimalsUnderReview, show: Callable[[AnimalsUnderReview], None]
) -> None:
    review.annotate(review.second, "Animal", review.annotators[1])
    offered = review.cut()
    review.another_expert()

    show(review)
    review.batch.arrive_waiting()

    assert [batch for batch, *_ in review.offers_to(review.her.person)] == [offered.batch]
    review.take(offered)
    assert review.shown() == [review.batch.kind_row]


def test_a_field_that_both_active_experts_showed_is_offered_to_neither(
    review: AnimalsUnderReview,
) -> None:
    # Each of them is another expert for the other one, whatever she showed herself (D-787).
    review.cut()
    other = review.world.people.give(PersonId(uuid.uuid4()), Role.EXPERT, Role.COORDINATOR)

    for person in (review.her.person, other):
        review.world.service.open_field_answers(person, {review.batch.kind_row})
    review.batch.arrive_waiting()

    assert review.offers_to(review.her.person) == review.offers_to(other) == []


def test_a_field_that_she_showed_is_offered_to_the_only_active_expert_who_takes_it_not_blind(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    # The specialist beside her is no other expert (UC-16 E9.2).
    review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    offered, her, service = review.cut(), review.her.person, review.world.service

    review.show(review.batch)

    assert [(batch, left) for batch, left, _ in review.offers_to(her)] == [(offered.batch, 1)]
    assert service.list_refused_people(coordinator, {_naming(offered, her)}, None) == []
    review.take(offered)
    shown = service.get_next_doubtful_field(her, None, local_media_only=False)
    assert shown is not None
    assert [(each.field, each.not_blind) for each in shown.fields] == [
        (review.batch.kind_row, True)
    ]


def test_a_coordinator_names_the_only_active_expert_on_a_field_that_she_showed(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    offered, her = review.cut(), review.her.person
    review.show(review.batch)

    review.world.service.assign_batch(coordinator, {_naming(offered, her)})
    review.batch.arrive_waiting()

    assert review.shown() == [review.batch.kind_row]


def test_a_specialist_leaves_a_field_that_she_showed_to_the_only_active_expert(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    offered, service = review.cut(), review.world.service
    specialist = review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST, Role.COORDINATOR)
    naming = _naming(offered, specialist)
    before = service.list_refused_people(coordinator, {naming}, None)

    service.open_field_answers(specialist, {review.batch.kind_row})
    review.batch.arrive_waiting()

    assert before == []
    (refused,) = service.list_refused_people(coordinator, {naming}, None)
    assert (refused.person, refused.reason) == (specialist, RefusalReason.NOTHING_LEFT_TO_ANSWER)


def test_a_batch_passes_from_a_specialist_to_the_only_active_expert_who_showed_its_field(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    held = _hold_as_a_specialist(review, coordinator)
    review.show(review.batch)

    review.world.service.reassign_assignment(
        coordinator, held, review.her.person, "the specialist is away", set()
    )
    review.batch.arrive_waiting()

    assert review.shown() == [review.batch.kind_row]


def test_a_batch_never_passes_to_her_with_a_field_that_she_showed_while_another_expert_is_active(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    held = _hold_as_a_specialist(review, coordinator)
    review.show(review.batch)
    review.another_expert()

    with pytest.raises(PersonHasNothingLeftInBatch):
        review.world.service.reassign_assignment(
            coordinator, held, review.her.person, "the specialist is away", set()
        )


@pytest.mark.parametrize(("another", "left"), [(False, 1), (True, 0)], ids=["alone", "not alone"])
def test_her_assignment_counts_a_field_that_she_showed_only_while_she_is_the_only_active_expert(
    review: AnimalsUnderReview, coordinator: PersonId, *, another: bool, left: int
) -> None:
    offered, her, service = review.cut(), review.her.person, review.world.service
    if another:
        review.another_expert()
    taken = review.take(offered)
    review.show(review.batch)

    summaries = [
        service.get_assignment(her, taken.assignment),
        service.get_open_assignment(her, AssignmentKind.REVIEW),
        *service.list_open_assignments(her, her),
        *service.list_issued_assignments(coordinator, {offered.batch}),
    ]

    counted = [
        each.sequences_left
        for each in summaries
        if each is not None and each.batch == offered.batch
    ]
    assert counted == [left] * 4


def test_the_place_of_a_holder_who_showed_the_field_is_free_once_her_show_arrives(
    review: AnimalsUnderReview,
) -> None:
    review.draw_everything()
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.second, "Animal", *review.annotators, third)
    review.annotate(review.batch, "Animal", *review.annotators, third)
    offered, other = review.cut(ReviewReason.RANDOM_CHECK), review.another_expert()
    review.count_places()
    review.take(offered)

    held = review.offers_to(other)
    review.world.service.open_field_answers(review.her.person, {review.batch.kind_row})
    waiting = review.offers_to(other)
    review.batch.arrive_waiting()

    assert (held, waiting) == ([], [])
    assert [batch for batch, *_ in review.offers_to(other)] == [offered.batch]


@pytest.mark.parametrize(
    "show",
    [_she_showed_the_type_of_the_other_animal, _she_showed_the_behaviour_of_the_same_animal],
)
def test_a_holder_who_showed_another_row_still_fills_her_place(
    review: AnimalsUnderReview, show: Callable[[AnimalsUnderReview], None]
) -> None:
    # The flagged animal takes two experts, and the audit asks one about the other animal, which is
    # Final. She is one of the two, whatever she showed elsewhere.
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.second, "Animal", *review.annotators, third)
    review.audit(review.second, "Persona")
    offered = review.cut()
    review.take(offered)
    limits = ConsensusLimits(review.world.own)
    holding = BatchPeople.of([(review.her.person, False)])
    before = limits.people_allowed(offered.batch, holding)

    show(review)
    review.batch.arrive_waiting()

    assert (before, limits.people_allowed(offered.batch, holding)) == (2, 2)
