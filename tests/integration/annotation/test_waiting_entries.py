"""When an entry of the review queue waits for an expert, and when its wait ends (UC-06 V5).

An entry waits exactly while its doubt stands (D-943). The scenes read the queue as the experts and
the coordinators do, after the records of each act arrived.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.experts_check_records import ROLE_GRANT
from pacha.annotation.pending_reads import PendingReads, Reader, SubjectNames
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AnswerPlace, ReviewReason, Role
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.annotation_records import check_every_landing
from tests.support.bus import stamp_at
from tests.support.clock import START
from tests.support.consensus import FakeExperts, Voter, draw_nothing
from tests.support.take import Offer


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[AnimalsUnderReview]:
    with AnimalsUnderReview.open(tmp_path) as review:
        yield review


def _one_expert_agreed_on_a_sensitive_species(
    review: AnimalsUnderReview, first: PersonId
) -> tuple[Offer, Voter]:
    """Let one expert agree with two annotators on a sensitive species that two others dispute."""
    offered = review.dispute_a_sensitive_species()
    taken = review.take(offered, first)
    review.review(review.batch, first)
    return offered, taken


def _one_expert_reopened_a_final_animal(
    review: AnimalsUnderReview, first: PersonId
) -> tuple[Offer, Voter]:
    """Let one expert dispute an animal that three annotators made Final, beside a flagged one."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.flag(review.second, third)
    offered = review.cut()
    taken = review.take(offered, first)
    review.review(review.batch, first, kind="Persona")
    return offered, taken


class _Unnamed(SubjectNames):
    """Names nothing, as a computer without the records of the other modules."""

    def code_of(self, sequence: SequenceId) -> None:
        del sequence

    def name_of(self, person: PersonId) -> None:
        del person


def _days_on_the_coordinators_list(review: AnimalsUnderReview) -> list[int | None]:
    """Give the days that a coordinator's home shows for her list, three days after the start."""
    coordinator = Reader(
        PersonId(uuid.uuid4()), frozenset({Role.COORDINATOR}), is_only_expert=False
    )
    now = START + dt.timedelta(days=3)
    reads = PendingReads(review.world.own.connection, coordinator, _Unnamed(), now)
    return [item.waited_days for item in reads.fields_needing_another_expert()]


def test_a_second_expert_and_a_specialist_read_why_a_sensitive_species_still_waits(
    review: AnimalsUnderReview,
) -> None:
    """The first expert's agreement leaves it Open, 3.48 points against 4.18 (UC-07 V3)."""
    draw_nothing(review.world)
    late = review.batch.take()
    review.batch.arrive_waiting()
    first = review.another_expert()
    specialist = review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    service = review.world.service

    offered, _ = _one_expert_agreed_on_a_sensitive_species(review, first)
    waiting = review.waiting()
    place = service.get_answer_place(review.her.person, review.batch.kind_row)
    review.take(offered)
    to_second = service.get_next_doubtful_field(review.her.person, None, local_media_only=False)
    doubt = Doubt(reason=ReviewReason.SENSITIVE_SPECIES, text="una trompa corta")
    service.escalate_fields(first, {review.batch.kind_row}, doubt, specialist)
    review.batch.arrive_waiting()
    to_specialist = service.get_next_doubtful_field(specialist, None, local_media_only=False)
    # Annotators may answer again once an expert agrees (D-741, D-944).
    review.annotate(review.batch, "Animal", late)

    assert waiting == {ReviewReason.SENSITIVE_SPECIES}
    assert place is AnswerPlace.REVIEW_BATCH
    for shown in (to_second, to_specialist):
        assert shown is not None
        assert {each.field: each.reasons for each in shown.fields} == {
            review.batch.kind_row: {ReviewReason.SENSITIVE_SPECIES}
        }
    # The late answer makes the species Final, 4.87 points with one expert, so nothing waits.
    assert review.batch.states()[0][0] == "Final"
    assert review.waiting() == set()


@pytest.mark.parametrize(
    ("scene", "reason"),
    [
        (_one_expert_agreed_on_a_sensitive_species, ReviewReason.SENSITIVE_SPECIES),
        (_one_expert_reopened_a_final_animal, ReviewReason.ANSWERS_DISAGREE),
    ],
    ids=["a sensitive species", "a reopened animal"],
)
@pytest.mark.parametrize("others", [0, 1], ids=["the only expert", "one of two experts"])
def test_a_field_goes_to_the_next_partition_only_while_another_expert_is_active(
    tmp_path: Path,
    scene: Callable[[AnimalsUnderReview, PersonId], tuple[Offer, Voter]],
    reason: ReviewReason,
    others: int,
) -> None:
    """Without another expert, the field is on the coordinators' list (UC-07 V3, D-941)."""
    experts = FakeExperts()
    first, *_ = (experts.grant(Role.EXPERT, START) for _ in range(1 + others))
    with AnimalsUnderReview.open(tmp_path, experts=experts) as review:
        draw_nothing(review.world)
        review.world.people.give(first, Role.EXPERT)

        offered, _ = scene(review, first)

        assert review.waiting() == {reason}
        assert review.on_the_coordinators_list() is (others == 0)
        assert _days_on_the_coordinators_list(review) == ([] if others else [2])
        assert review.proposed_again(offered, reason) is (others == 1)


def test_a_sensitive_species_joins_the_coordinators_list_once_the_other_expert_leaves(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    first, other = (experts.grant(Role.EXPERT, START) for _ in range(2))
    with AnimalsUnderReview.open(tmp_path, experts=experts) as review:
        review.world.people.give(first, Role.EXPERT)
        _one_expert_agreed_on_a_sensitive_species(review, first)
        before = review.on_the_coordinators_list()
        removal = make_record(
            review.world.clock,
            record_type=ROLE_GRANT,
            version=1,
            author=PersonId(uuid.uuid4()),
            key=review.world.key,
            body={"person": str(other), "role": Role.EXPERT.value, "removed": True},
        )
        experts.remove(other, ArrivalKey(stamp_at(review.world.minutes + 1), removal.identifier))

        review.world.arrive(removal)

        assert (before, review.on_the_coordinators_list()) == (False, True)


def test_a_sensitive_species_that_too_few_annotators_still_name_waits_for_no_expert(
    review: AnimalsUnderReview,
) -> None:
    """One of the two annotators replaces her answer before any expert answers (UC-06 V5)."""
    review.make_species(sensitive="Animal", plain="Persona")
    review.annotate(review.batch, "Animal", *review.annotators)
    waiting = review.waiting()

    review.annotate(review.batch, "Persona", review.annotators[1])

    assert waiting == {ReviewReason.SENSITIVE_SPECIES}
    assert review.waiting() == set()


def test_a_flag_that_its_author_replaced_waits_for_no_second_expert(
    review: AnimalsUnderReview,
) -> None:
    """Only a sensitive species still waits once an expert answered it (UC-06 V5, D-731)."""
    review.flag(review.batch, review.annotators[0])
    review.take(review.cut())
    review.review(review.batch)
    waiting = review.waiting()

    review.annotate(review.batch, "Persona", review.annotators[0])

    assert waiting == {ReviewReason.FLAG}
    assert review.batch.states()[0][0] == "Open"
    assert review.waiting() == set()


def test_a_reopened_animal_waits_until_the_answer_that_reopened_it_is_discarded(
    review: AnimalsUnderReview,
) -> None:
    draw_nothing(review.world)
    _, first = _one_expert_reopened_a_final_animal(review, review.another_expert())
    waiting = review.waiting()

    review.discard(first)

    assert waiting == {ReviewReason.ANSWERS_DISAGREE}
    assert review.batch.states()[0][0] == "Final"
    assert review.waiting() == set()


def test_a_reopened_animal_waits_until_another_expert_agrees_with_the_annotators(
    review: AnimalsUnderReview,
) -> None:
    draw_nothing(review.world)
    offered, _ = _one_expert_reopened_a_final_animal(review, review.another_expert())
    review.take(offered)

    review.review(review.batch)

    assert review.batch.states()[0][0] == "Final"
    assert review.waiting() == set()


def test_a_doubt_from_an_analysis_waits_exactly_while_its_animal_is_not_final(
    review: AnimalsUnderReview,
) -> None:
    draw_nothing(review.world)
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)

    review.doubt_in_an_analysis(review.batch)
    while_open = review.waiting()
    review.annotate(review.batch, "Animal", third)
    once_final = review.waiting()
    review.discard(third)

    assert while_open == {ReviewReason.DOUBTED_IN_AN_ANALYSIS}
    assert once_final == set()
    assert review.waiting() == {ReviewReason.DOUBTED_IN_AN_ANALYSIS}


def test_a_doubt_from_an_analysis_that_arrives_on_a_final_animal_never_waits(
    review: AnimalsUnderReview,
) -> None:
    draw_nothing(review.world)
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)

    review.doubt_in_an_analysis(review.batch)

    assert review.waiting() == set()


def test_a_batch_keeps_the_reason_of_a_doubt_from_an_analysis_that_ended(
    review: AnimalsUnderReview,
) -> None:
    """The list of created batches shows a doubtful field by its reason (UC-06 step 4)."""
    draw_nothing(review.world)
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)
    review.doubt_in_an_analysis(review.batch)
    offered = review.cut(ReviewReason.DOUBTED_IN_AN_ANALYSIS)
    while_it_waits = review.reasons_of_batch(offered)

    review.annotate(review.batch, "Animal", third)

    assert review.waiting() == set()
    assert while_it_waits == [ReviewReason.DOUBTED_IN_AN_ANALYSIS]
    assert review.reasons_of_batch(offered) == while_it_waits


def test_an_expert_never_receives_an_animal_that_she_doubted_in_an_analysis(
    review: AnimalsUnderReview,
) -> None:
    """Her doubt ends once the animal is Final, and another expert answers the audit (UC-16 E2)."""
    draw_nothing(review.world)
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)
    review.doubt_in_an_analysis(review.batch, review.her.person)
    review.annotate(review.batch, "Animal", third)
    review.audit(review.batch, "Persona")
    review.flag(review.second, third)

    review.take(review.cut())

    assert review.waiting() == {ReviewReason.DISAGREEMENT_OF_THE_AUDIT}
    assert review.shown() == [review.second.kind_row]


def test_a_disagreement_of_the_audit_waits_until_an_expert_answers_after_it(
    review: AnimalsUnderReview,
) -> None:
    """Her answer before the audit checked nothing, and a discarded one checks nothing (D-731)."""
    draw_nothing(review.world)
    disagreement = {ReviewReason.DISAGREEMENT_OF_THE_AUDIT}
    third, late = review.batch.take(), review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.flag(review.second, third)
    offered = review.cut()
    review.take(offered)
    second = review.take(offered, review.another_expert())
    review.review(review.batch)

    review.audit(review.batch, "Persona")
    after_the_audit = review.waiting()
    review.annotate(review.batch, "Animal", late)
    after_an_annotator = review.waiting()
    review.review(review.batch, second.person)
    # Her answer to the other animal leaves the marks of this one as they are.
    review.review(review.second, second.person)
    after_an_expert = review.waiting()
    review.discard(second)

    assert after_the_audit == after_an_annotator == disagreement
    assert after_an_expert == set()
    assert review.waiting() == disagreement
    assert review.batch.states()[0][0] == "Final"


def test_a_disagreement_of_the_audit_waits_on_an_animal_that_is_not_final(
    review: AnimalsUnderReview,
) -> None:
    """An expert's later answer that opens the animal ends no doubt on it (UC-47 V3.2)."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.flag(review.second, third)
    review.audit(review.batch, "Persona")
    review.take(review.cut())

    review.review(review.batch, kind="Persona")

    assert review.batch.states()[0][0] == "Open"
    assert ReviewReason.DISAGREEMENT_OF_THE_AUDIT in review.waiting()


@pytest.mark.parametrize("audit_first", [True, False], ids=["audit first", "answer first"])
def test_the_identifiers_decide_between_an_audit_and_an_answer_of_one_file(
    review: AnimalsUnderReview,
    audit_first: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    """The two records share one stamp, so their identifiers order them (D-1091)."""
    draw_nothing(review.world)
    third, late = review.batch.take(), review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.flag(review.second, third)
    review.take(review.cut())
    landed = {key.record for key in review.world.history.arrivals}

    # A record's identifier begins with its time, so the later record has the greater one.
    if audit_first:
        audit = review.audit_record(review.batch, "Persona")
        review.world.clock.advance(dt.timedelta(seconds=1))
        review.write_review(review.batch, review.her.person, "Animal")
    else:
        review.write_review(review.batch, review.her.person, "Animal")
        review.world.clock.advance(dt.timedelta(seconds=1))
        audit = review.audit_record(review.batch, "Persona")
    written = [record for act in review.world.outbox.appended for record in act]
    answers = [record for record in written if record.identifier not in landed]
    review.world.arrive_in_one_file(audit, *answers)
    # An audit enters the queue as waiting, so only a later judgement compares the identifiers when
    # the audit comes second. An annotator's answer ends no wait and brings that judgement.
    review.annotate(review.batch, "Animal", late)

    assert review.waiting() == (set() if audit_first else {ReviewReason.DISAGREEMENT_OF_THE_AUDIT})


def test_any_order_of_receiving_the_records_gives_the_same_marks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every computer that holds the same records keeps the same entries waiting (D-1091)."""
    # Each fresh file takes the rule from the founding, so the founding itself draws nothing.
    drawing_none = dataclasses.replace(DEFAULT_RULE, random_check_share=0.0, blank_audit_share=0.0)
    monkeypatch.setattr("pacha.annotation.subscriber.DEFAULT_RULE", drawing_none)
    with AnimalsUnderReview.open(tmp_path / "world") as review:
        offered, _ = _one_expert_reopened_a_final_animal(review, review.another_expert())
        second = review.take(offered)
        review.doubt_in_an_analysis(review.batch)
        review.audit(review.batch, "Persona")
        review.review(review.batch)
        while_final = review.waiting()
        review.discard(second)
        history = review.world.history.arrivals
        records = [history[key].record for key in sorted(history)]

        check_every_landing(tmp_path, records, review.world)

        # Without the second expert's answer, the animal is open again and each doubt stands.
        assert while_final == set()
        assert review.waiting() == {
            ReviewReason.ANSWERS_DISAGREE,
            ReviewReason.DOUBTED_IN_AN_ANALYSIS,
            ReviewReason.DISAGREEMENT_OF_THE_AUDIT,
        }
