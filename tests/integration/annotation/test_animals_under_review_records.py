"""When an expert has finished a doubtful field that is answered for several animals (UC-16 V4).

Every scene runs on PACHA's own operations and lands their records, so the rule judges the fields
and fills the review queue itself. An expert has finished the field once no animal of it waits for
her: an animal that someone flagged after her answer still waits, an animal of a sensitive species
waits for a second expert, and an animal that nobody doubted waits for no expert.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.doubt_reads import DoubtKey
from pacha.annotation.errors import BatchNothingLeftForHolder, ReviewBatchNothingLeft
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    PersonId,
)
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.consensus import (
    Voter,
    draw_nothing,
)
from tests.support.take import Offer


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[AnimalsUnderReview]:
    with AnimalsUnderReview.open(tmp_path) as review:
        yield review


def test_an_expert_who_answered_one_animal_as_an_annotator_may_review_another(
    review: AnimalsUnderReview,
) -> None:
    review.batch.answer(review.her, "Animal", "Camina")
    review.flag(review.second, review.annotators[0])
    offered = review.cut()

    review.take(offered)

    assert review.sequences_left() == 1
    assert review.shown() == [review.second.kind_row]


def test_an_expert_who_ended_her_batch_may_take_it_again_for_an_animal_flagged_later(
    review: AnimalsUnderReview,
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
    review: AnimalsUnderReview,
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
    review: AnimalsUnderReview,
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


def _an_expert_doubted_both_in_an_analysis(review: AnimalsUnderReview) -> None:
    """Let an annotator name both animals and an expert doubt both behind a figure."""
    for animal in (review.batch, review.second):
        review.annotate(animal, "Animal", review.annotators[0])
        review.doubt_in_an_analysis(animal)


def _the_audit_disputes_one_beside_a_flag(review: AnimalsUnderReview) -> None:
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
    review: AnimalsUnderReview, doubt: Callable[[AnimalsUnderReview], None]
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


def test_a_specialist_is_left_the_open_animal_alone_beside_a_final_one_that_waits(
    review: AnimalsUnderReview,
) -> None:
    """Only an expert checks a Final animal that waits (UC-16 V9, UC-16 V14)."""
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.second, review.annotators[0])
    review.annotate(review.batch, "Animal", *review.annotators, third)
    review.audit(review.batch, "Persona")
    offered = review.cut()
    specialist = review.world.people.give(PersonId(uuid.uuid4()), Role.SPECIALIST)
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    named = NamedPerson(person=specialist, time_limit=None)
    review.world.service.assign_batch(
        coordinator, {BatchNaming(batch=offered.batch, people=frozenset({named}))}
    )
    review.batch.arrive_waiting()
    before = review.sequences_left(specialist)

    review.review(review.second, specialist)

    assert review.asking(review.rows_held(offered)) == {"first", "second"}
    assert (before, review.sequences_left(specialist)) == (1, 0)


def test_a_coordinator_reads_the_answers_of_a_final_animal_that_waits_and_of_an_open_one_once(
    review: AnimalsUnderReview,
) -> None:
    _the_audit_disputes_one_beside_a_flag(review)
    offered = review.cut()
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

    fields = review.world.service.list_batch_field_needs(coordinator, offered.batch)
    (need,) = review.world.service.list_batch_needs(coordinator, {offered.batch})

    assert {each.sequence_field: each.agreeing_answers_needed for each in fields} == {
        review.batch.kind_row: 1,
        review.second.kind_row: 2,
    }
    assert need.answers_needed == 3


def test_an_animal_that_nobody_doubted_leaves_nothing_for_an_expert_who_answered_the_doubt(
    review: AnimalsUnderReview,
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
    review: AnimalsUnderReview,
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
    review: AnimalsUnderReview,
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


def _she_alone_dissents(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let her alone keep a flagged animal open, on which another expert agrees with the rest."""
    review.flag(review.batch, review.annotators[0])
    review.annotate(review.batch, "Animal", review.annotators[1])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch, kind="Persona")
    review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _she_answered_an_animal_that_nobody_doubted(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let her answer make an animal Final that is in no doubt, beside a Final one that was."""
    review.flag(review.batch, review.annotators[0])
    review.annotate(review.second, "Animal", review.annotators[1])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second)
    for _ in range(2):
        review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _the_annotators_agree_no_more(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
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


def _another_expert_agreed_with_the_annotators(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let another expert end the wait of a sensitive species, which still needs a second one."""
    offered = review.dispute_a_sensitive_species()
    taken = review.take(offered)
    review.review(review.batch, kind="Persona")
    review.review(review.batch, review.take(offered, review.another_expert()).person)
    return offered, taken


def _she_closed_a_field_that_the_random_check_took(
    review: AnimalsUnderReview,
) -> tuple[Offer, Voter]:
    """Let her answer make an animal Final that nobody doubted, before the draw takes both."""
    review.draw_everything()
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


def _a_flag_came_while_she_alone_dissented(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let a flag arrive on the second animal, which only her answer had kept from being Final."""
    review.annotate(review.batch, "Animal", review.annotators[0])
    review.annotate(review.second, "Animal", review.annotators[0])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second, kind="Persona")
    review.review(review.second, review.take(offered, review.another_expert()).person)
    review.flag(review.second, review.annotators[1])
    return offered, taken


def _she_answered_one_of_two_flagged_animals(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let her answer the second of two animals that an annotator flagged."""
    review.flag(review.batch, review.annotators[0])
    review.flag(review.second, review.annotators[0])
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.second)
    return offered, taken


def _she_closed_a_type_that_an_expert_doubted_in_an_analysis(
    review: AnimalsUnderReview,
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


def _she_answered_a_final_type_that_the_audit_disputed(
    review: AnimalsUnderReview,
) -> tuple[Offer, Voter]:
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
    review: AnimalsUnderReview,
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


def _the_audit_disputed_a_type_that_she_had_closed(
    review: AnimalsUnderReview,
) -> tuple[Offer, Voter]:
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


def _she_checked_an_animal_that_the_draw_took(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let her answer end the wait of a Final animal that the draw took (UC-16 V14)."""
    review.draw_everything()
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    offered = review.cut(ReviewReason.RANDOM_CHECK)
    taken = review.take(offered)
    review.review(review.batch)
    return offered, taken


def _another_expert_checked_it_too(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    """Let a second expert, who took the batch as well, answer the drawn animal after her."""
    review.draw_everything()
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    offered = review.cut(ReviewReason.RANDOM_CHECK)
    other = review.take(offered, review.another_expert())
    taken = review.take(offered)
    review.review(review.batch)
    review.review(review.batch, other.person)
    return offered, taken


def _the_draw_took_an_animal_that_only_her_answer_had_closed(
    review: AnimalsUnderReview,
) -> tuple[Offer, Voter]:
    """Let the one annotator who dissented agree after the draw, when no other draw follows."""
    review.draw_everything()
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators)
    review.annotate(review.batch, "Persona", third)
    offered = review.cut(ReviewReason.ANSWERS_DISAGREE)
    taken = review.take(offered)
    review.review(review.batch)
    review.annotate(review.batch, "Animal", third)
    draw_nothing(review.world)
    return offered, taken


def _the_draw_took_a_flagged_animal_that_she_had_closed(
    review: AnimalsUnderReview,
) -> tuple[Offer, Voter]:
    """Let her answer end the flag of an animal, which makes it Final and opens the draw."""
    review.draw_everything()
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.flag(review.batch, third)
    review.annotate(review.batch, "Animal", *review.annotators)
    offered = review.cut()
    taken = review.take(offered)
    review.review(review.batch)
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
            set(),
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
        pytest.param(
            _she_checked_an_animal_that_the_draw_took,
            set(),
            {"first"},
            id="a drawn animal waits again without the answer that checked it",
        ),
        pytest.param(
            _another_expert_checked_it_too,
            set(),
            set(),
            id="another expert's answer still checks a drawn animal",
        ),
        pytest.param(
            _the_draw_took_an_animal_that_only_her_answer_had_closed,
            {"first"},
            set(),
            id="an animal that became Final after its draw waits no more",
        ),
        pytest.param(
            _the_draw_took_a_flagged_animal_that_she_had_closed,
            {"first"},
            {"first"},
            id="the flag of a drawn animal waits again",
        ),
    ],
)
def test_a_review_batch_reads_before_a_discard_as_the_discard_leaves_it(
    review: AnimalsUnderReview,
    scene: Callable[[AnimalsUnderReview], tuple[Offer, Voter]],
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


# --- A doubt that a discard ends (UC-06 V5.4)


def test_a_batch_leaves_the_offer_once_the_flag_that_filled_it_is_discarded(
    review: AnimalsUnderReview,
) -> None:
    coordinator = review.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
    flagger = review.annotators[0]
    review.flag(review.batch, flagger)
    offered, expert = review.cut(), review.another_expert()
    before = review.offers_to(expert)

    foreseen = review.rows_held(offered, review.answers_of(flagger))
    review.discard(flagger)

    assert [batch for batch, *_ in before] == [offered.batch]
    assert foreseen == review.rows_held(offered) == ()
    assert review.offers_to(expert) == []
    with pytest.raises(BatchNothingLeftForHolder):
        review.take(offered, expert)
    with pytest.raises(ReviewBatchNothingLeft):
        review.world.service.list_batch_field_needs(coordinator, offered.batch)


def test_a_discard_takes_only_its_own_field_out_of_a_batch_of_fields_that_nobody_doubts(
    tmp_path: Path,
) -> None:
    """The batch keeps two fields of one sequence, and one of the two on another sequence."""
    with AnimalsUnderReview.open(tmp_path, apart=True) as review:
        (first, second), (discarded, other) = (review.batch, review.second), review.annotators
        review.annotate(first, "Animal", discarded)
        review.annotate(second, "Animal", other)
        reached = DoubtKey(first.sequence, first.kinds[0])
        spared = {
            DoubtKey(first.sequence, first.behaviours[0]),
            DoubtKey(second.sequence, second.kinds[0]),
        }
        offered = review.cut_over(*((each.sequence, each.field) for each in (reached, *spared)))
        before = review.rows_held(offered)

        foreseen = review.rows_held(offered, review.answers_of(discarded))
        review.discard(discarded)

        assert {row.doubt for row in before} == {reached, *spared}
        assert {row.doubt for row in foreseen} == spared
        assert foreseen == review.rows_held(offered)


def test_an_experts_check_still_asks_a_final_field_that_a_discard_reopens(
    review: AnimalsUnderReview,
) -> None:
    """A check asks for every row that it keeps, whether or not anyone doubts it (UC-47 V6)."""
    draw_nothing(review.world)
    third = review.batch.take()
    review.batch.arrive_waiting()
    review.annotate(review.batch, "Animal", *review.annotators, third)
    offered = review.cut(ReviewReason.RANDOM_CHECK)
    review.make_experts_check(offered, review.her.person)
    before = review.asking(review.rows_held(offered))

    foreseen = review.rows_held(offered, review.answers_of(third))
    review.discard(third)

    assert foreseen == review.rows_held(offered)
    assert (before, review.asking(foreseen)) == (set(), {"first"})


def test_a_flag_on_another_animal_keeps_the_field_in_the_batch_after_the_discard(
    review: AnimalsUnderReview,
) -> None:
    flagger, other = review.annotators
    review.flag(review.batch, flagger)
    review.flag(review.second, other)
    offered, expert = review.cut(), review.another_expert()

    foreseen = review.rows_held(offered, review.answers_of(flagger))
    review.discard(flagger)

    assert foreseen == review.rows_held(offered)
    assert [row.identifier for row in foreseen] == [review.second.kind_row]
    assert [batch for batch, *_ in review.offers_to(expert)] == [offered.batch]
