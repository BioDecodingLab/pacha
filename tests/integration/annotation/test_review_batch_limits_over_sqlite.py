"""The places of a review batch, counted from the experts that each doubtful field takes (UC-07 V3).

The count runs over the real bus and the real SQLite file, as the arrival of a take does.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchAssignment, BatchPeople
from pacha.annotation.doubt_reads import DoubtRows
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import FieldKind, ReviewReason, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, ObservationId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.batch_places import (
    coordinator,
    counted,
    give_field,
    newcomers,
    still_allowed_on,
)
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts, take_batch
from tests.support.media_facts import MediaFacts
from tests.support.review_answers import ReviewScene
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import seed_vote
from tests.support.take import Scene


@pytest.fixture
def review(tmp_path: Path) -> Iterator[ReviewScene]:
    """A review batch of two doubtful fields that an expert holds.

    The first field has no answer and takes two experts who agree. An annotator answered the
    second one, which takes one expert who agrees with her.
    """
    with PartitionWorld.open(tmp_path / "world", counts_places=True) as world:
        world.arrive(founding_record(world.clock))
        scene = ReviewScene.take(world)
        annotator = scene.another_expert(Role.ANNOTATOR)
        seed_vote(world, annotator, scene.values[0], role=Role.ANNOTATOR, row=scene.fields[1])
        scene.world.arrive(*scene.scene.written())
        yield scene


def _allowed_in(review: ReviewScene) -> int:
    return still_allowed_on(review.world, review.offer)


def _hand_on(review: ReviewScene, *places: int) -> None:
    fields = {review.fields[place] for place in places}
    doubt = Doubt(reason=None, text="una sombra")
    review.world.service.escalate_fields(review.expert, fields, doubt, None)


def _land_written(review: ReviewScene) -> None:
    landed = {each.record.identifier for each in review.world.history.arrivals.values()}
    review.world.arrive(
        *(record for record in review.scene.written() if record.identifier not in landed)
    )


def test_a_review_batch_has_the_places_of_its_most_demanding_doubtful_field(
    review: ReviewScene,
) -> None:
    takes = newcomers(review.world, review.offer, 2)

    review.world.arrive(*takes)

    # The expert who holds it is one of the two that the first field takes (UC-07 V3).
    assert counted(review.world, takes) == [True, False]


def test_a_doubtful_field_that_the_expert_handed_on_stops_counting_once_that_arrived(
    review: ReviewScene,
) -> None:
    before = _allowed_in(review)
    _hand_on(review, 0)
    waiting = _allowed_in(review)

    _land_written(review)

    # Only the field that takes one expert is left, and the one who holds the batch gives it.
    assert (before, waiting, _allowed_in(review)) == (1, 1, 0)


def test_a_doubtful_field_that_she_handed_on_leaves_the_reads_of_her_computer_at_once(
    review: ReviewScene,
) -> None:
    _hand_on(review, 0)

    held = DoubtRows(review.world.own.connection).held_by(review.offer.batch)

    # Her own screens show her act before it arrives (D-370), unlike the count of the places.
    assert [each.identifier for each in held] == [review.fields[1]]


def test_a_doubtful_field_that_she_handed_on_and_media_withdrew_stops_counting_at_once(
    review: ReviewScene,
) -> None:
    _hand_on(review, 0)

    review.world.arrive(
        MediaFacts(review.world).sequence(review.offer.sequences[0], withdrawn=True)
    )

    # Every other computer closed its holding at the withdrawal, so hers must not count it while
    # her escalation waits (D-537).
    assert _allowed_in(review) == 0


@pytest.mark.parametrize(("doubted", "allowed"), [(True, 1), (False, 0)])
def test_a_second_animal_of_a_doubtful_sequence_takes_experts_only_once_somebody_doubted_it(
    review: ReviewScene, *, doubted: bool, allowed: int
) -> None:
    # Both doubts now take one expert, and she will answer them. The second animal has no answer.
    annotator = review.another_expert(Role.ANNOTATOR)
    seed_vote(review.world, annotator, review.values[0], role=Role.ANNOTATOR, row=review.fields[0])
    before = _allowed_in(review)

    row = review.add_animal()
    if doubted:
        _queue(review, row, ReviewReason.FLAG)

    # The new animal takes two experts, and the one who holds the batch is one of them (UC-16 V4).
    assert (before, _allowed_in(review)) == (0, allowed)


def _queue(
    review: ReviewScene, row: FieldOfASequenceId, reason: ReviewReason, *, waits: bool = True
) -> None:
    queue = ReviewQueue(scene=review, flagger=review.expert, entries={})
    queue.queue(row, reason, waiting=waits)


def _make_final(review: ReviewScene, *, drawn: bool) -> None:
    """Make each doubtful field Final, the first one drawn, beside a drawn field of no batch."""
    elsewhere = review.add_row(
        give_field(review.world, FieldKind.LIST_OF_VALUES), track=review.track
    )
    with review.world.own.transaction() as connection:
        connection.execute("UPDATE field_of_a_sequence SET state = 'Final'")
    _queue(review, review.fields[0], ReviewReason.RANDOM_CHECK, waits=drawn)
    _queue(review, elsewhere, ReviewReason.RANDOM_CHECK)


@pytest.mark.parametrize(("drawn", "places"), [(True, 1), (False, 0)])
def test_a_final_field_takes_one_expert_while_its_draw_waits_for_her(
    review: ReviewScene, *, drawn: bool, places: int
) -> None:
    # The random check asks one expert for a blind answer to a field that is Final (D-721).
    _make_final(review, drawn=drawn)

    counted = ConsensusLimits(review.world.own).people_allowed(review.offer.batch, BatchPeople())

    assert counted == places


@pytest.mark.parametrize(("drawn", "places"), [(True, 1), (False, 0)])
def test_a_discard_that_leaves_a_field_final_leaves_it_only_the_place_of_its_draw(
    review: ReviewScene, *, drawn: bool, places: int
) -> None:
    answers = [
        seed_vote(review.world, PersonId(uuid.uuid4()), review.values[0], role=Role.EXPERT, row=row)
        for row in review.fields
        for _ in range(3)
    ]
    _make_final(review, drawn=drawn)
    # The draw came after the experts' answers, or an answer that the discard leaves checked it.
    since_the_answers = dt.timedelta(minutes=1 if drawn else -1)
    drawn_at = to_column(stamp_at(0) + since_the_answers)
    with review.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET entered_queue_at = ?1, first_drawn_at = ?1,"
            " entered_queue_record = ?2, first_drawn_record = ?2 WHERE field_of_a_sequence = ?3",
            (drawn_at, str(uuid.uuid4()), str(review.field)),
        )
    one_of_each = frozenset(ObservationId(uuid.UUID(answers[place])) for place in (0, 3))

    counted = ConsensusLimits(review.world.own).people_allowed(
        review.offer.batch, BatchPeople(), one_of_each
    )

    assert counted == places


def test_a_review_batch_before_any_consensus_rule_has_no_limit(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path, counts_places=True) as world:
        offer = Scene(world).review_batch()

        assert ConsensusLimits(world.own).people_allowed(offer.batch, BatchPeople()) is None


def test_an_experts_check_batch_has_the_one_place_of_its_expert(review: ReviewScene) -> None:
    with review.world.own.transaction() as connection:
        connection.execute("UPDATE review_batch SET is_experts_check = 1")
    takes = newcomers(review.world, review.offer, 1)

    review.world.arrive(*takes)

    assert counted(review.world, takes) == [False]


def test_an_answer_under_a_take_that_lost_the_place_unlocks_on_her_computer_too(
    tmp_path: Path,
) -> None:
    with AnimalsUnderReview.open(tmp_path / "hers", counts_places=True) as review:
        world, expert = review.world, review.another_expert()
        review.annotate(review.batch, "Animal", review.annotators[0])
        review.flag(review.batch, review.annotators[1])
        offered = review.cut()
        winners = newcomers(world, offered, 1)
        take_batch(world, offered, expert)
        review.write_review(review.batch, expert, "Animal")
        waiting = world.service.get_answer_lock(expert, review.batch.kind_row)

        world.arrive(*winners)
        review.batch.arrive_waiting()

        # Her answer locked as she saved it (D-737), and it counts for nothing once her take lost.
        # A lock that stayed would refuse her answer to the field in a later batch.
        assert waiting.locked
        assert not world.service.get_answer_lock(expert, review.batch.kind_row).locked
        arrived = [each.record for _, each in sorted(world.history.arrivals.items())]
        rebuilt = replayed_digest(tmp_path / "another", arrived, live=world)
        assert rebuilt == database_digest(world.own.connection)


# --- The places of the expert whom a coordinator names in place of another (UC-07 V3)


def _all_agree(review: ReviewScene) -> None:
    """Let the expert close two doubts from an analysis, the second one without her answer too."""
    for row in review.fields:
        _queue(review, row, ReviewReason.DOUBTED_IN_AN_ANALYSIS)
    for row, colleagues in zip(review.fields, (1, 2), strict=True):
        for _ in range(colleagues):
            colleague = PersonId(uuid.uuid4())
            seed_vote(review.world, colleague, review.values[0], role=Role.EXPERT, row=row)
        review.world.service.record_answer(review.expert, row, review.value_answer())
    _land_written(review)


def _reassign_to_another_expert(review: ReviewScene) -> Record:
    """Name another expert in place of the holder, whose answers on the field the act discards."""
    review.world.service.reassign_assignment(
        coordinator(review.world),
        review.assignment,
        review.another_expert(),
        "she left",
        {review.observation_field},
    )
    return next(
        record
        for record in reversed(review.scene.written())
        if record.type == BatchAssignment.record_type
    )


def _make_species_sensitive(review: ReviewScene) -> None:
    """Make the doubtful field the species, whose first value the rule marks sensitive."""
    with review.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'species' WHERE id = ?",
            (str(review.observation_field),),
        )
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, sensitive, identified_individually)"
            " VALUES (?, 'Tapirus pinchaque', 'species', 1, 0)",
            (str(review.values[0]),),
        )


def _annotators_agree(review: ReviewScene, people: int) -> None:
    """Let some annotators give each doubtful field its first value."""
    for row in review.fields:
        for _ in range(people):
            annotator = PersonId(uuid.uuid4())
            seed_vote(review.world, annotator, review.values[0], role=Role.ANNOTATOR, row=row)


def _two_annotators_name_a_sensitive_species(review: ReviewScene) -> None:
    """Let the expert agree with two annotators on a sensitive species, which makes it Final."""
    _make_species_sensitive(review)
    _annotators_agree(review, people=2)
    for row in review.fields:
        review.world.service.record_answer(review.expert, row, review.value_answer())
    _land_written(review)


@pytest.mark.parametrize(
    "answered",
    [
        pytest.param(_all_agree, id="the experts agree"),
        pytest.param(
            _two_annotators_name_a_sensitive_species, id="the species waits for an expert (D-944)"
        ),
    ],
)
def test_an_expert_takes_the_place_of_one_whose_answers_the_same_act_discards(
    review: ReviewScene, answered: Callable[[ReviewScene], None]
) -> None:
    answered(review)

    named = _reassign_to_another_expert(review)

    # Without her answer, a doubt takes one more expert (UC-07 V3).
    assert named.body["covered_sequences"] == sorted(map(str, review.offer.sequences))


def _elsewhere(_: ReviewScene) -> None:
    """Leave the other doubt that the batch holds in its own sequence."""


def _beside_it(review: ReviewScene) -> None:
    """Make the other doubt that the batch holds another field of the same sequence."""
    other = give_field(review.world, FieldKind.LIST_OF_VALUES)
    with review.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET sequence = ?, field = ? WHERE id = ?",
            (str(review.sequence), str(other), str(review.fields[1])),
        )


@pytest.mark.parametrize(
    "other_doubt",
    [
        pytest.param(_elsewhere, id="the batch holds the field in another sequence"),
        pytest.param(_beside_it, id="the batch holds another field of the sequence"),
    ],
)
def test_a_discard_opens_no_doubt_that_another_review_batch_holds(
    review: ReviewScene, other_doubt: Callable[[ReviewScene], None]
) -> None:
    _all_agree(review)
    other_doubt(review)
    other = Scene(review.world).review_batch(doubts=1)
    with review.world.own.transaction() as connection:
        connection.execute(
            "UPDATE held_field SET held = 0 WHERE field_of_a_sequence = ?", (str(review.field),)
        )
        connection.execute(
            "UPDATE held_field SET field_of_a_sequence = ? WHERE review_batch = ?",
            (str(review.field), str(other.batch)),
        )

    # The doubt that the discard opens left this batch after she answered it (UC-06 V6.2).
    with pytest.raises(errors.PersonHasNothingLeftInBatch):
        _reassign_to_another_expert(review)


def test_a_species_final_before_the_first_expert_joined_waits_for_her_replacement(
    tmp_path: Path,
) -> None:
    """The discard leaves the species Final, and it still waits for an expert (UC-16 V14)."""
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts, counts_places=True) as world:
        world.arrive(founding_record(world.clock))
        review = ReviewScene.take(world, doubts=1)
        _land_written(review)
        _make_species_sensitive(review)
        _annotators_agree(review, people=4)
        experts.grant(Role.EXPERT, stamp_at(1))
        world.service.record_answer(
            review.expert, review.field, review.value_answer(value=review.values[1])
        )
        _land_written(review)
        ((disputed,),) = world.rows("SELECT state FROM field_of_a_sequence")

        named = _reassign_to_another_expert(review)
        _land_written(review)

        # The annotators alone made the species Final, since nobody could check it then (D-273).
        ((left,),) = world.rows("SELECT state FROM field_of_a_sequence")
        assert (disputed, left) == ("Open", "Final")
        assert named.body["covered_sequences"] == sorted(map(str, review.offer.sequences))
