"""A review batch whose doubtful field is Final and still waits for an expert (UC-16 V14).

Three causes keep a Final field waiting: the random check drew it, the audit disputes it, or it was
flagged and became Final while the organisation had no active expert (D-731, D-273). Each scene runs
on PACHA's own operations and lands their records, so the rule judges the field and fills the queue.
The batch holds that field alone, so nothing else brings an expert to it.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchPeople
from pacha.annotation.errors import (
    BatchNothingLeftForHolder,
    PersonHasNothingLeftInBatch,
    ReviewBatchNothingLeft,
)
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    ExclusionReason,
    FieldState,
    RefusalReason,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import FieldView, OwnerFile
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.consensus import FakeExperts, draw_nothing
from tests.support.exchanges_of_records import FakeExchanges
from tests.support.take import Offer

type _Cause = Callable[[AnimalsUnderReview], Offer]


def _three_annotators_agree(review: AnimalsUnderReview) -> None:
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)


def _the_random_check_drew_it(review: AnimalsUnderReview) -> Offer:
    review.draw_everything()
    _three_annotators_agree(review)
    return review.cut(ReviewReason.RANDOM_CHECK)


def _the_audit_disputes_it(review: AnimalsUnderReview) -> Offer:
    draw_nothing(review.world)
    _three_annotators_agree(review)
    review.audit(review.batch, "Persona")
    return review.cut(ReviewReason.DISAGREEMENT_OF_THE_AUDIT)


def _it_was_flagged_before_any_expert_joined(review: AnimalsUnderReview) -> Offer:
    draw_nothing(review.world)
    flagger = review.batch.take()
    others = review.batch.take(), review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, flagger)
    review.annotate(review.batch, "Animal", *review.annotators, *others)
    return review.cut(ReviewReason.FLAG)


def _report_to(
    reader: PersonId, review: AnimalsUnderReview, exchanges: FakeExchanges
) -> tuple[FieldState, str | None]:
    """Give the state and the value that the report of the one exchange shows of the field."""
    assert exchanges.rest is not None
    view = FieldView(OwnerFile.of(review.world.folder, Module.ANNOTATION))
    (change,) = [
        change
        for change in view.changed_by([exchanges.rest], reader, frozenset({Role.EXPERT}))
        if change.observation_field == review.batch.kinds[0]
    ]
    return change.state, change.final_value


_CAUSES = pytest.mark.parametrize(
    "cause",
    [
        pytest.param(_the_random_check_drew_it, id="drawn"),
        pytest.param(_the_audit_disputes_it, id="disputed by the audit"),
        pytest.param(_it_was_flagged_before_any_expert_joined, id="flagged with no expert"),
    ],
)


@pytest.fixture(name="exchanges")
def _exchanges() -> FakeExchanges:
    """One exchange that brings every record of the scene."""
    return FakeExchanges.in_one()


@pytest.fixture(name="review")
def _review(tmp_path: Path, exchanges: FakeExchanges) -> Iterator[AnimalsUnderReview]:
    """An organisation whose first expert joins only once its annotators have answered."""
    with AnimalsUnderReview.open(tmp_path, experts=FakeExperts(), exchanges=exchanges) as review:
        yield review


@pytest.fixture(name="coordinator")
def _coordinator(review: AnimalsUnderReview) -> PersonId:
    return review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)


@_CAUSES
def test_a_final_field_that_waits_reaches_an_expert_whose_answer_takes_its_batch_off_the_offer(
    review: AnimalsUnderReview, coordinator: PersonId, cause: _Cause
) -> None:
    offered = cause(review)
    first, second = review.her.person, review.another_expert()
    before = review.batch.states()[0][0], review.offers_to(first)

    review.take(offered)
    shown, left = review.shown(), review.sequences_left()
    review.review(review.batch)

    assert before == ("Final", [(offered.batch, 1, [1])])
    assert (shown, left) == ([review.batch.kind_row], 1)
    assert review.shown() == []
    assert review.offers_to(second) == []
    with pytest.raises(ReviewBatchNothingLeft):
        review.world.service.list_batch_field_needs(coordinator, offered.batch)


@_CAUSES
def test_a_coordinator_reads_one_answer_needed_on_a_final_field_that_waits_and_names_an_expert(
    review: AnimalsUnderReview, coordinator: PersonId, cause: _Cause
) -> None:
    offered = cause(review)
    review.count_places()
    service = review.world.service
    named = NamedPerson(person=review.another_expert(), time_limit=None)
    naming = BatchNaming(batch=offered.batch, people=frozenset({named}))

    fields = service.list_batch_field_needs(coordinator, offered.batch)
    (need,) = service.list_batch_needs(coordinator, {offered.batch})
    (listed,) = [
        each
        for each in service.list_batches_to_distribute(coordinator)
        if each.batch == offered.batch
    ]
    created = review.summary_of(offered)
    refused = service.list_refused_people(coordinator, {naming}, None)
    service.assign_batch(coordinator, {naming})
    review.batch.arrive_waiting()

    assert [(each.sequence_field, each.agreeing_answers_needed) for each in fields] == [
        (review.batch.kind_row, 1)
    ]
    assert (need.answers_needed, need.more_people_allowed) == (1, 1)
    assert (listed.answers_needed, set(listed.short_fields)) == (1, {review.batch.kind_row})
    # The field keeps its value while it waits, so the progress still counts it as Final.
    assert [(each.final, each.asked) for each in listed.field_progress] == [(1, 1)]
    progress = service.get_batch_progress(coordinator, offered.batch)
    assert progress.share_complete == 1.0
    assert created.answers_still_needed == 1
    assert progress.holders == {named.person}
    assert refused == []


@_CAUSES
def test_a_coordinator_names_no_specialist_on_a_batch_of_final_fields_that_wait(
    review: AnimalsUnderReview, coordinator: PersonId, cause: _Cause
) -> None:
    """PACHA refuses her answer on a Final field (UC-16 V9), so the batch holds no work for her."""
    offered = cause(review)
    specialist = review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    named = NamedPerson(person=specialist, time_limit=None)
    naming = BatchNaming(batch=offered.batch, people=frozenset({named}))

    refused = review.world.service.list_refused_people(coordinator, {naming}, None)

    assert [(each.person, each.reason) for each in refused] == [
        (specialist, RefusalReason.NOTHING_LEFT_TO_ANSWER)
    ]
    with pytest.raises(PersonHasNothingLeftInBatch):
        review.world.service.assign_batch(coordinator, {naming})


def test_an_experts_check_brings_no_other_expert_to_a_final_field_that_waits(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    """PACHA cuts one check for each expert who takes part, and names her itself (UC-47 V6)."""
    offered = _the_random_check_drew_it(review)
    review.make_experts_check(offered, review.her.person)
    service, another = review.world.service, review.another_expert()
    named = NamedPerson(person=another, time_limit=None)

    excluded = service.list_excluded_batches(coordinator, {offered.batch})

    assert review.waiting() == {ReviewReason.RANDOM_CHECK}
    assert review.needs_to_distribute(offered, coordinator) == []
    assert [(each.batch, each.reason) for each in excluded] == [
        (offered.batch, ExclusionReason.NOTHING_LEFT_TO_REVIEW)
    ]
    assert review.offers_to(another) == []
    with pytest.raises(PersonHasNothingLeftInBatch):
        service.assign_batch(
            coordinator, {BatchNaming(batch=offered.batch, people=frozenset({named}))}
        )


def test_an_expert_who_answered_the_field_before_its_draw_is_not_offered_its_batch(
    review: AnimalsUnderReview,
) -> None:
    review.draw_everything()
    review.annotate(review.batch, "Animal", *review.annotators, review.her)
    offered = review.cut(ReviewReason.RANDOM_CHECK)

    assert review.waiting() == {ReviewReason.RANDOM_CHECK}
    assert review.offers_to(review.her.person) == []
    with pytest.raises(BatchNothingLeftForHolder):
        review.take(offered)


@_CAUSES
def test_a_batch_of_a_final_field_that_waits_has_one_place(
    review: AnimalsUnderReview, cause: _Cause
) -> None:
    offered, limits = cause(review), ConsensusLimits(review.world.own)
    review.count_places()
    places = limits.people_allowed(offered.batch, BatchPeople())

    review.take(offered)

    holding = BatchPeople.of([(review.her.person, False)])
    assert (places, limits.people_allowed(offered.batch, holding)) == (1, 1)
    second = review.another_expert()
    assert review.offers_to(second) == []
    with pytest.raises(BatchNothingLeftForHolder):
        review.take(offered, second)


@_CAUSES
def test_the_report_of_an_exchange_names_no_final_value_that_its_reader_has_yet_to_check(
    review: AnimalsUnderReview, exchanges: FakeExchanges, cause: _Cause
) -> None:
    """PACHA learns an expert's reliability from an answer that she gives blind (UC-16 main.2)."""
    offered, expert = cause(review), review.another_expert()
    before = _report_to(expert, review, exchanges)

    review.take(offered, expert)
    while_it_waits = _report_to(expert, review, exchanges)
    review.review(review.batch, expert)

    assert before == (FieldState.FINAL, "Animal")
    assert while_it_waits == (FieldState.FINAL, None)
    assert _report_to(expert, review, exchanges) == (FieldState.FINAL, "Animal")


def test_an_expert_named_in_place_of_another_checks_the_drawn_field_again(
    review: AnimalsUnderReview, coordinator: PersonId
) -> None:
    """The act discards the blind answer that had ended the wait of the field (UC-07 V1.2)."""
    offered = _the_random_check_drew_it(review)
    taken = review.take(offered)
    review.review(review.batch)
    successor = review.another_expert()

    review.world.service.reassign_assignment(
        coordinator, taken.assignment, successor, "she left", {review.batch.kinds[0]}
    )
    review.batch.arrive_waiting()

    shown = review.world.service.get_next_doubtful_field(successor, None, local_media_only=False)
    assert shown is not None
    assert [each.field for each in shown.fields] == [review.batch.kind_row]
