"""Unit tests of the rules that shape the offer, the take's result and the open assignments.

Each test cuts its batches through the coordinator's commands in a module of its own, seeds what
later tasks write, calls one query and reads its result (UC-01).
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.consensus.ranks import FinalRank
from pacha.annotation.consensus.taxa import SpeciesList, Taxon, taxon_named
from pacha.annotation.domain import ROOM_FLOOR_BYTES, MediumFacts
from pacha.annotation.errors import AssignmentStillOpen
from pacha.annotation.kind_reads import read_answers_on_final_fields
from pacha.annotation.offers import FinalOutcome, FinalTaxa, GivenAnswer, answer_matches
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentKind,
    AssignmentState,
    BatchFilter,
    BatchKind,
    FieldKind,
    FieldReaders,
    FileState,
    FinalKind,
    PersonStatus,
    RecommendationCriterion,
    ReviewReason,
    Role,
    TakeResult,
    TaxonRank,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    DeploymentId,
    FieldValueId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Verdict, new_record_id
from pacha.shared_kernel.values import PersonReading
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.offer_scene import ANOTHER, MEDIA_BYTES, NAMED, FinalSeed, OfferScene
from tests.support.take import Offer, Scene

_ELEVEN_MINUTES = dt.timedelta(minutes=11)
"""Longer than a partition lock holds without its holder's mark (D-904)."""


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[OfferScene]:
    """Give a fresh module with no batch yet."""
    with PartitionWorld.open(tmp_path) as world:
        yield OfferScene(Scene(world))


def _annotator(scene: OfferScene, name: str = "Ada") -> PersonId:
    return scene.scene.person(name, Role.ANNOTATOR)


def _timed_answer(scene: OfferScene, person: PersonId, sequence: SequenceId, seconds: int) -> str:
    """Seed an answer of a person on a new field of a sequence, with its time on her screen."""
    observation_field = ObservationFieldId(uuid.uuid4())
    scene.scene.world.give_field(observation_field, FieldReaders.EVERY_MEMBER)
    answer = scene.scene.seed_answer(person, sequence, observation_field)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET time_taken = ? WHERE id = ?", (seconds * 1_000_000, answer)
        )
    return answer


def _code(scene: OfferScene, batch: BatchId) -> str:
    (row,) = scene.scene.world.rows("SELECT code FROM batch WHERE id = ?", str(batch))
    return str(row[0])


def _timed_sequence(scene: OfferScene) -> SequenceId:
    """Make a sequence outside every batch, which the fake reads describe without proposals."""
    sequence = SequenceId(uuid.uuid4())
    scene.describe([sequence])
    return sequence


def test_an_offer_describes_the_batch_for_her(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.timed(ada, count=30, seconds=50, proposals=False)
    offer = scene.batch(sequences=4, night=True)
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.batch == offer.batch
    assert shown.sequences_left == 4
    assert shown.night_share == 1.0
    assert not shown.carries_proposals
    assert shown.expected_duration == dt.timedelta(seconds=200)
    assert shown.recommended_by is RecommendationCriterion.SHORTEST_TIME
    assert shown.people_count == 0


def test_an_offer_names_the_deployments_of_its_batch_by_code_in_alphabetical_order(
    scene: OfferScene,
) -> None:
    # The first deployment comes first by identifier and by the sequences' turns, and its code
    # sorts last, so only the order of the codes puts the second deployment ahead.
    ada = _annotator(scene)
    first, second, third = (DeploymentId(uuid.UUID(int=n)) for n in (8, 18, 28))
    spanning, alone = scene.batch(sequences=4), scene.batch(sequences=2)
    scene.describe(
        spanning.sequences,
        deployments={first: "ST22 CAM 207 2030-01-01", second: "ST07 CAM 031 2030-01-01"},
    )
    scene.describe(alone.sequences, deployments={third: "ST15 CAM 012 2030-01-01"})

    offers = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    shown = {offer.batch: offer for offer in offers}

    assert shown[spanning.batch].deployment_codes == (
        "ST07 CAM 031 2030-01-01",
        "ST22 CAM 207 2030-01-01",
    )
    assert shown[spanning.batch].deployments == {first, second}
    assert shown[alone.batch].deployment_codes == ("ST15 CAM 012 2030-01-01",)


def test_an_offer_lists_a_code_twice_when_two_of_its_deployments_share_it(
    scene: OfferScene,
) -> None:
    # A coordinator may delete a deployment that keeps its media and give its code to a new one
    # (UC-13 E3, D-390), so the batch's sequences name two deployments with one code.
    ada = _annotator(scene)
    first, second = (DeploymentId(uuid.UUID(int=n)) for n in (8, 18))
    spanning = scene.batch(sequences=4)
    scene.describe(
        spanning.sequences,
        deployments={first: "ST22 CAM 207 2030-01-01", second: "ST22 CAM 207 2030-01-01"},
    )

    (offer,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)

    assert offer.deployments == {first, second}
    assert offer.deployment_codes == ("ST22 CAM 207 2030-01-01", "ST22 CAM 207 2030-01-01")


def test_a_sequence_takes_the_longest_time_among_one_persons_answers_on_it(
    scene: OfferScene,
) -> None:
    # The answers given together on a sequence share its time on her screen, so the longest
    # one stands for the sequence (D-414).
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    timed = _timed_sequence(scene)
    _timed_answer(scene, bea, timed, 40)
    _timed_answer(scene, bea, timed, 60)
    scene.batch(sequences=1)
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.expected_duration == dt.timedelta(seconds=60)


def test_a_discarded_answer_gives_no_time(scene: OfferScene) -> None:
    # A discarded answer counts as no answer, its time included (D-521).
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    _timed_answer(scene, bea, _timed_sequence(scene), 10)
    scene.scene.seed_discard(_timed_answer(scene, bea, _timed_sequence(scene), 100))
    scene.batch(sequences=1)
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.expected_duration == dt.timedelta(seconds=10)


def test_a_person_who_answered_without_an_assignment_counts_among_the_people(
    scene: OfferScene,
) -> None:
    # A person who handed the batch back holds no assignment, yet her answers keep her place on
    # the sequences she answered (UC-01 main.2, UC-05).
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    offer = scene.batch(sequences=2)
    for sequence in offer.sequences:
        scene.scene.seed_answer(bea, sequence, offer.fields[0])
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.people_count == 1


def test_a_sequence_she_answered_leaves_her_count(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=3)
    scene.scene.seed_answer(ada, offer.sequences[0], offer.fields[0])
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.sequences_left == 2
    assert shown.people_count == 0  # Two sequences still have nobody.


def test_a_batch_she_answered_in_full_leaves_her_offer(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=2)
    for sequence in offer.sequences:
        scene.scene.seed_answer(ada, sequence, offer.fields[0])
    assert scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL) == []


def test_a_batch_with_the_people_its_rule_needs_leaves_the_offer(scene: OfferScene) -> None:
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    offer = scene.batch()
    scene.scene.world.limits.allowed[offer.batch] = 1
    scene.take(bea, offer)
    assert scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL) == []
    scene.scene.world.limits.allowed[offer.batch] = 2
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.people_count == 1


def test_a_sensitive_species_with_the_experts_needs_no_more_annotators(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=1)
    scene.queue_as_sensitive(offer.sequences[0], offer.fields[0])
    assert scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL) == []


def test_a_sensitive_species_that_the_experts_answered_returns_once_it_reopens(
    scene: OfferScene,
) -> None:
    # The experts' answers end the entry's wait, and a calibration that turns the field Open
    # again sends it back for more answers (D-942), so the annotators see it again.
    ada = _annotator(scene)
    offer = scene.batch(sequences=1)
    scene.queue(offer.sequences[0], offer.fields[0], ReviewReason.SENSITIVE_SPECIES, waiting=False)
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.batch == offer.batch
    assert shown.sequences_left == 1


def test_a_field_with_the_experts_for_another_reason_stays_her_work(scene: OfferScene) -> None:
    # Only «Especie sensible» takes a field from the annotators (D-944); a flag marks the field
    # and changes no state (D-241).
    ada = _annotator(scene)
    offer = scene.batch(sequences=1)
    scene.queue(offer.sequences[0], offer.fields[0], ReviewReason.FLAG, waiting=True)
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert shown.batch == offer.batch
    assert shown.sequences_left == 1


def test_restricted_fields_and_coordinators_batches_stay_out(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.batch(readers=FieldReaders.COORDINATORS_ONLY)
    service = scene.scene.world.service
    assert service.list_offered_batches(ada, BatchFilter.ALL) == []
    both = scene.scene.person("Cleo", Role.ANNOTATOR, Role.COORDINATOR)
    assert len(service.list_offered_batches(both, BatchFilter.ALL)) == 1
    with scene.scene.world.own.transaction() as connection:
        connection.execute("UPDATE batch SET coordinators_only = 1")
    assert len(service.list_offered_batches(both, BatchFilter.ALL)) == 1
    open_to_all = scene.batch()
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET coordinators_only = 1 WHERE id = ?", (str(open_to_all.batch),)
        )
    assert service.list_offered_batches(ada, BatchFilter.ALL) == []


def test_an_inactive_person_or_one_without_the_role_sees_nothing(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.batch()
    people = scene.scene.world.people
    people.readings[ada] = PersonReading(
        status=PersonStatus.INACTIVE, roles_in_force=frozenset({Role.ANNOTATOR})
    )
    service = scene.scene.world.service
    assert service.list_offered_batches(ada, BatchFilter.ALL) == []
    expert = scene.expert("Eva")
    assert service.list_offered_batches(expert, BatchFilter.ALL) == []


def test_a_held_off_or_cancelled_batch_leaves_the_offer(scene: OfferScene) -> None:
    ada = _annotator(scene)
    held_off, cancelled = scene.batch(), scene.batch()
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE annotation_batch SET held_off_offer = 1 WHERE id = ?", (str(held_off.batch),)
        )
        connection.execute(
            "UPDATE batch SET state = 'Cancelled' WHERE id = ?", (str(cancelled.batch),)
        )
    assert scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL) == []


def test_a_locked_batch_leaves_the_offer_until_the_lock_lapses(scene: OfferScene) -> None:
    ada = _annotator(scene)
    locked, free = scene.batch(), scene.batch()
    world = scene.scene.world
    scope = station_scope(locked.station, kind=BatchKind.ANNOTATION)
    world.cover(scope, *locked.sequences)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(PersonId(uuid.uuid4()), lock, scope)
    shown = world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert [o.batch for o in shown] == [free.batch]
    # A lock whose holder stops marking it lapses, and the batch returns to the offer (D-904).
    world.clock.advance(_ELEVEN_MINUTES)
    shown = world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert {o.batch for o in shown} == {locked.batch, free.batch}


def test_she_holds_an_open_annotation_batch_and_gets_no_list(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch()
    scene.take(ada, offer)
    service = scene.scene.world.service
    with pytest.raises(AssignmentStillOpen):
        service.list_offered_batches(ada, BatchFilter.ALL)
    held = service.get_open_assignment(ada, AssignmentKind.ANNOTATION)
    assert held is not None
    assert held.batch == offer.batch
    assert service.get_open_assignment(ada, AssignmentKind.REVIEW) is None


def test_a_take_that_still_waits_shows_no_assignment_and_keeps_her_from_a_second_batch(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    offer = scene.batch()
    world = scene.scene.world
    world.arrive(*scene.scene.written())
    world.service.take_batch(ada, offer.batch)
    assert world.service.get_open_assignment(ada, AssignmentKind.ANNOTATION) is None
    assert world.service.list_open_assignments(ada, ada) == []
    with pytest.raises(AssignmentStillOpen):
        world.service.list_offered_batches(ada, BatchFilter.ALL)
    (mine,) = world.outbox.appended[-1]
    world.arrive(mine)
    held = world.service.get_open_assignment(ada, AssignmentKind.ANNOTATION)
    assert held is not None
    assert held.batch == offer.batch


def test_the_filters_and_the_counts_agree(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.batch(night=True, proposals=True)
    scene.batch(night=False, proposals=True)
    scene.batch(night=False, proposals=False)
    service = scene.scene.world.service
    counts = service.get_offer_counts(ada)
    assert (counts.day, counts.night) == (2, 1)
    assert (counts.with_proposals, counts.without_proposals) == (2, 1)
    assert len(service.list_offered_batches(ada, BatchFilter.DAY)) == counts.day
    assert len(service.list_offered_batches(ada, BatchFilter.NIGHT)) == counts.night
    assert len(service.list_offered_batches(ada, BatchFilter.WITH_PROPOSALS)) == 2
    assert len(service.list_offered_batches(ada, BatchFilter.WITHOUT_PROPOSALS)) == 1
    picked = [o for o in service.list_offered_batches(ada, BatchFilter.DAY) if o.recommended_by]
    assert len(picked) == 1


def test_the_recommendation_follows_the_priority(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.batch(sequences=1)
    ranked = scene.batch(sequences=5)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE annotation_batch SET priority = 1 WHERE id = ?", (str(ranked.batch),)
        )
    shown = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    picked = {o.batch: o.recommended_by for o in shown}
    assert picked[ranked.batch] is RecommendationCriterion.HIGHEST_PRIORITY
    assert sum(1 for criterion in picked.values() if criterion is not None) == 1


def test_a_blind_batch_carries_no_proposal_for_her(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(proposals=True)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE annotation_batch SET blind = 1 WHERE id = ?", (str(offer.batch),)
        )
    (shown,) = scene.scene.world.service.list_offered_batches(ada, BatchFilter.ALL)
    assert not shown.carries_proposals


def test_review_batches_put_the_ones_nobody_holds_first(scene: OfferScene) -> None:
    eva, ivy = scene.expert("Eva"), scene.expert("Ivy")
    held, free = scene.review(doubts=2), scene.review(doubts=3)
    scene.take(ivy, held)
    shown = scene.scene.world.service.list_offered_review_batches(eva, local_media_only=False)
    assert [o.batch for o in shown] == [free.batch, held.batch]
    assert shown[0].holders == frozenset()
    assert shown[0].assignment is None
    assert shown[0].fields_left == 3
    assert {need.answers_still_needed for need in shown[0].doubtful_fields} == {1}
    assert shown[1].holders == frozenset({ivy})
    assert shown[1].assignment is not None


def test_a_field_she_escalated_to_nobody_leaves_her_review_offer(scene: OfferScene) -> None:
    eva = scene.expert("Eva")
    offer = scene.review(doubts=2)
    scene.escalate_to_nobody(eva, offer.sequences[0], offer.fields[0])
    service = scene.scene.world.service
    (shown,) = service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.fields_left == 1
    scene.escalate_to_nobody(eva, offer.sequences[1], offer.fields[0])
    assert service.list_offered_review_batches(eva, local_media_only=False) == []
    other = scene.expert("Ivy")
    assert len(service.list_offered_review_batches(other, local_media_only=False)) == 1


def test_a_field_she_escalated_to_nobody_returns_once_another_expert_answers_it(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    offer = scene.review(doubts=2)
    for sequence in offer.sequences:
        scene.escalate_to_nobody(eva, sequence, offer.fields[0])
    ivy = scene.expert("Ivy")
    scene.answer_escalated(ivy, offer.sequences[0], offer.fields[0])
    (shown,) = scene.scene.world.service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.fields_left == 1
    assert [need.sequence for need in shown.doubtful_fields] == [offer.sequences[0]]


def test_a_field_returns_to_her_offer_for_an_animal_flagged_after_she_escalated_another(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    offer = scene.review(doubts=1)
    sequence, field = offer.sequences[0], offer.fields[0]
    scene.queue(sequence, field, ReviewReason.FLAG, waiting=True)
    scene.escalate_to_nobody(eva, sequence, field)
    service = scene.scene.world.service
    before = service.list_offered_review_batches(eva, local_media_only=False)

    scene.flag_another_animal(sequence, field)
    after = service.list_offered_review_batches(eva, local_media_only=False)

    assert before == []
    assert [(shown.batch, shown.fields_left) for shown in after] == [(offer.batch, 1)]


def test_a_field_she_escalated_to_a_named_expert_stays_in_her_review_offer(
    scene: OfferScene,
) -> None:
    eva, ivy = scene.expert("Eva"), scene.expert("Ivy")
    offer = scene.review(doubts=2)
    scene.escalate_to(eva, ivy, offer.sequences[0], offer.fields[0])
    (shown,) = scene.scene.world.service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.fields_left == 2


def test_a_field_answered_per_animal_needs_the_answers_of_its_most_demanding_row(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    offer = scene.review(doubts=1)
    scene.hold_track_row(offer, offer.sequences[0], offer.fields[0], answers_still_needed=2)
    (shown,) = scene.scene.world.service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.fields_left == 1
    (need,) = shown.doubtful_fields
    assert need.answers_still_needed == 2


def test_the_review_list_keeps_only_the_batches_held_here_in_full_when_she_asks(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    whole, part, absent = scene.review(), scene.review(), scene.review()
    media = scene.scene.world.media
    media.local[whole.batch] = MEDIA_BYTES
    media.local[part.batch] = MEDIA_BYTES * 3 // 5
    service = scene.scene.world.service
    here = service.list_offered_review_batches(eva, local_media_only=True)
    everywhere = service.list_offered_review_batches(eva, local_media_only=False)
    assert [o.batch for o in here] == [whole.batch]
    assert {o.batch for o in everywhere} == {whole.batch, part.batch, absent.batch}


def test_a_review_batch_that_lacks_one_medium_here_leaves_the_list(scene: OfferScene) -> None:
    eva = scene.expert("Eva")
    offer = scene.review(doubts=2)
    # Each of its two sequences has one medium of half the batch's bytes, and one of them lies here.
    scene.scene.world.media.local[offer.batch] = MEDIA_BYTES // 2
    assert scene.scene.world.service.list_offered_review_batches(eva, local_media_only=True) == []


def test_a_review_batch_without_media_leaves_the_list_of_batches_held_here(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    offer = scene.review()
    scene.scene.world.media.sizes[offer.batch] = 0
    service = scene.scene.world.service
    assert service.list_offered_review_batches(eva, local_media_only=True) == []
    (shown,) = service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.batch == offer.batch


def test_the_batches_held_here_keep_the_order_of_the_review_list(scene: OfferScene) -> None:
    eva, ivy = scene.expert("Eva"), scene.expert("Ivy")
    # A code ends with characters of the batch's random identifier, so Ivy takes the batch with
    # the first code, and only the rule «nobody holds it first» puts the other ahead (D-503).
    taken, free = sorted((scene.review(), scene.review()), key=lambda o: _code(scene, o.batch))
    scene.take(ivy, taken)
    for offer in (taken, free):
        scene.scene.world.media.local[offer.batch] = MEDIA_BYTES
    shown = scene.scene.world.service.list_offered_review_batches(eva, local_media_only=True)
    assert [o.batch for o in shown] == [free.batch, taken.batch]


def test_an_open_review_assignment_refuses_the_list_of_batches_held_here(
    scene: OfferScene,
) -> None:
    eva = scene.expert("Eva")
    review = scene.review()
    scene.take(eva, review)
    with pytest.raises(AssignmentStillOpen):
        scene.scene.world.service.list_offered_review_batches(eva, local_media_only=True)


def test_an_open_review_assignment_refuses_only_the_review_list(scene: OfferScene) -> None:
    both = scene.scene.person("Eva", Role.ANNOTATOR, Role.EXPERT)
    review = scene.review()
    scene.take(both, review)
    scene.batch()
    service = scene.scene.world.service
    with pytest.raises(AssignmentStillOpen):
        service.list_offered_review_batches(both, local_media_only=False)
    assert len(service.list_offered_batches(both, BatchFilter.ALL)) == 1


def test_the_take_result_follows_its_arrival(scene: OfferScene) -> None:
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    offer = scene.batch()
    world = scene.scene.world
    world.limits.allowed[offer.batch] = 1
    world.arrive(*scene.scene.written())
    world.service.take_batch(ada, offer.batch)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.NEVER_REACHED_CLOUD_STORE
    world.arrive(scene.scene.foreign_take(bea, offer))
    (mine,) = world.outbox.appended[-1]
    world.arrive(mine)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.ANOTHER_TAKE_CAME_FIRST
    assert world.service.get_take_result(bea, offer.batch) is TakeResult.COUNTED


def test_a_second_take_answers_for_itself_and_not_for_her_completed_one(
    scene: OfferScene,
) -> None:
    # A coordinator discarded her counts, so the batch returns to her offer after she completed
    # it, and she takes it again (UC-01 main).
    ada, bea = _annotator(scene), _annotator(scene, "Bea")
    offer = scene.batch()
    world = scene.scene.world
    world.limits.allowed[offer.batch] = 2
    scene.take(ada, offer)
    with world.own.transaction() as connection:
        connection.execute("UPDATE assignment SET state = 'Complete'")
    world.service.take_batch(ada, offer.batch)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.NEVER_REACHED_CLOUD_STORE
    (again,) = world.outbox.appended[-1]
    world.arrive(scene.scene.foreign_take(bea, offer), again)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.ANOTHER_TAKE_CAME_FIRST


def test_the_take_result_answers_for_the_newest_take(scene: OfferScene) -> None:
    # She took the batch on another computer as well, and that earlier take reached this one
    # after this computer wrote its own; step 4 asks about the take just written (UC-01 main.4).
    ada = _annotator(scene)
    offer = scene.batch()
    world = scene.scene.world
    world.arrive(*scene.scene.written())
    elsewhere = scene.scene.foreign_take(ada, offer)
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.take_batch(ada, offer.batch)
    world.arrive(elsewhere)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.NEVER_REACHED_CLOUD_STORE


def test_a_review_take_that_still_waits_names_no_holder(scene: OfferScene) -> None:
    # A take that waits shows no assignment, so the review offer names nobody for it yet
    # (UC-01 main.4, V1.2).
    eva, ivy = scene.expert("Eva"), scene.expert("Ivy")
    review = scene.review(doubts=2)
    world = scene.scene.world
    world.arrive(*scene.scene.written())
    world.service.take_batch(ivy, review.batch)
    (shown,) = world.service.list_offered_review_batches(eva, local_media_only=False)
    assert shown.holders == frozenset()
    assert shown.assignment is None


def test_a_take_not_counted_at_arrival_reads_as_lost(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch()
    world = scene.scene.world
    world.arrive(*scene.scene.written())
    world.service.take_batch(ada, offer.batch)
    (mine,) = world.outbox.appended[-1]
    world.arrive(mine, verdict=Verdict.NOT_COUNTED)
    assert world.service.get_take_result(ada, offer.batch) is TakeResult.ANOTHER_TAKE_CAME_FIRST


def test_an_assignment_counts_her_sequences_left_and_its_media(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=3, size=1_800_000_000)
    scene.take(ada, offer)
    scene.scene.seed_answer(ada, offer.sequences[0], offer.fields[0])
    service = scene.scene.world.service
    (summary,) = service.list_open_assignments(ada, ada)
    assert summary.sequence_count == 3
    assert summary.sequences_left == 2
    assert summary.media_size == 1_800_000_000
    assert summary.state is AssignmentState.ISSUED
    assert summary.holder == ada
    assert summary.code is not None
    assert service.get_assignment(ada, summary.assignment) == summary
    with scene.scene.world.own.transaction() as connection:
        connection.execute("UPDATE assignment SET state = 'Complete'")
    assert service.list_open_assignments(ada, ada) == []
    assert service.get_assignment(ada, summary.assignment).state is AssignmentState.COMPLETE


def test_a_sequence_whose_species_is_with_the_experts_still_counts_as_left_to_her(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=3)
    scene.take(ada, offer)
    scene.queue_as_sensitive(offer.sequences[0], offer.fields[0])
    service = scene.scene.world.service

    held = service.get_open_assignment(ada, AssignmentKind.ANNOTATION)

    # Her canvas and her home still show her the sequence, so every read gives their number. A take
    # alone skips it, since three agreeing answers sent its species to the experts (D-944).
    assert held is not None
    assert held.sequences_left == 3
    assert service.get_assignment(ada, held.assignment).sequences_left == 3
    assert [each.sequences_left for each in service.list_open_assignments(ada, ada)] == [3]
    assert service.count_sequences_left(ada, held.assignment) == 3
    (offered,) = service.list_offered_batches(_annotator(scene, "Bea"), BatchFilter.ALL)
    assert offered.sequences_left == 2


def test_the_sequences_left_are_only_those_her_assignment_covers(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(sequences=3)
    scene.take(ada, offer)
    # A coordinator's assignment may cover part of a batch (UC-07), so the column is rewritten
    # as that task will write it, without the batch's last sequence.
    with scene.scene.world.own.transaction() as connection:
        (column,) = connection.execute("SELECT covered_sequences FROM batch_assignment").fetchone()
        kept = json.loads(column)
        kept["sequences"] = sorted(str(s) for s in offer.sequences[:2])
        connection.execute("UPDATE batch_assignment SET covered_sequences = ?", (json.dumps(kept),))
    (summary,) = scene.scene.world.service.list_open_assignments(ada, ada)
    assert summary.sequences_left == 2
    assert summary.sequence_count == 2


def test_an_unknown_assignment_is_a_broken_precondition(scene: OfferScene) -> None:
    ada = _annotator(scene)
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.get_assignment(ada, AssignmentId(uuid.uuid4()))


def test_the_take_result_of_an_unknown_batch_is_a_broken_precondition(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    scene.batch()
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.get_take_result(ada, BatchId(uuid.uuid4()))


def test_the_open_assignments_of_an_unknown_holder_are_a_broken_precondition(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.list_open_assignments(ada, PersonId(uuid.uuid4()))


def test_the_room_check_never_goes_below_zero(scene: OfferScene) -> None:
    ada = _annotator(scene)
    offer = scene.batch(size=1_800_000_000)
    world = scene.scene.world
    world.store.free = ROOM_FLOOR_BYTES + 1_000
    room = world.service.get_room_check(ada, offer.batch)
    assert (room.media_size, room.free_above_floor) == (1_800_000_000, 1_000)
    world.store.free = ROOM_FLOOR_BYTES - 1
    assert world.service.get_room_check(ada, offer.batch).free_above_floor == 0


def test_the_room_check_of_an_unknown_batch_is_a_broken_precondition(scene: OfferScene) -> None:
    ada = _annotator(scene)
    scene.batch()
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.get_room_check(ada, BatchId(uuid.uuid4()))


_TIGRINUS: Final = FieldValueId(uuid.UUID(int=81))
_CONCOLOR: Final = FieldValueId(uuid.UUID(int=82))
_LEOPARDUS: Final = FieldValueId(uuid.UUID(int=83))
_CATS: Final = {
    _TIGRINUS: ("Leopardus tigrinus", TaxonRank.SPECIES),
    _CONCOLOR: ("Puma concolor", TaxonRank.SPECIES),
    _LEOPARDUS: ("Leopardus", TaxonRank.GENUS),
}


def _matched(scene: OfferScene, person: PersonId) -> list[bool]:
    """Judge her answers on the Final fields as the offer does."""
    connection = scene.scene.world.own.connection
    return [
        answer_matches(each.given, each.outcome)
        for each in read_answers_on_final_fields(connection, person)
    ]


def _value(*values: FieldValueId) -> GivenAnswer:
    return GivenAnswer(AnswerKind.VALUE, frozenset(values))


def _final(*values: FieldValueId) -> FinalOutcome:
    return FinalOutcome(FinalKind.VALUE, frozenset(values))


@pytest.mark.parametrize(
    ("given", "outcome", "expected"),
    [
        (_value(NAMED), _final(NAMED), True),
        (_value(NAMED), _final(ANOTHER), False),
        (_value(NAMED, ANOTHER), _final(NAMED, ANOTHER), True),
        (_value(NAMED), _final(NAMED, ANOTHER), False),
        (_value(NAMED, ANOTHER), _final(NAMED), False),
        (
            GivenAnswer(AnswerKind.VALUE, number=3.0),
            FinalOutcome(FinalKind.VALUE, number=3.0),
            True,
        ),
        (
            GivenAnswer(AnswerKind.VALUE, number=4.0),
            FinalOutcome(FinalKind.VALUE, number=3.0),
            False,
        ),
        (
            GivenAnswer(AnswerKind.NOT_VISIBLE),
            FinalOutcome(FinalKind.NOT_VISIBLE),
            True,
        ),
        (_value(NAMED), FinalOutcome(FinalKind.NOT_VISIBLE), False),
        (GivenAnswer(AnswerKind.NOT_VISIBLE), _final(NAMED), False),
        (GivenAnswer(AnswerKind.UNKNOWN), FinalOutcome(FinalKind.UNKNOWN), True),
        (GivenAnswer(AnswerKind.UNKNOWN), FinalOutcome(FinalKind.NOT_VISIBLE), False),
    ],
)
def test_an_answer_matches_when_it_names_what_the_final_field_took(
    scene: OfferScene, given: GivenAnswer, outcome: FinalOutcome, *, expected: bool
) -> None:
    ada = _annotator(scene)
    scene.final_answer(ada, given, outcome)
    assert _matched(scene, ada) == [expected]


@pytest.mark.parametrize(
    ("named", "settled", "expected"),
    [
        (_TIGRINUS, TaxonRank.GENUS, True),
        (_CONCOLOR, TaxonRank.GENUS, False),
        (_LEOPARDUS, TaxonRank.SPECIES, True),
        (_CONCOLOR, TaxonRank.SPECIES, False),
    ],
)
def test_a_species_answer_matches_at_the_coarser_of_its_rank_and_the_final_rank(
    scene: OfferScene, named: FieldValueId, settled: TaxonRank, *, expected: bool
) -> None:
    # The field is Final at the genus Leopardus or at Leopardus tigrinus, with every rank above
    # it, so a Puma agrees with neither, although all three share the family Felidae (D-293).
    ada = _annotator(scene)
    genus = (
        FinalRank(TaxonRank.GENUS, taxon_named(TaxonRank.GENUS, "Leopardus"), _LEOPARDUS),
        FinalRank(TaxonRank.FAMILY, taxon_named(TaxonRank.FAMILY, "Felidae"), None),
    )
    species = (FinalRank(TaxonRank.SPECIES, Taxon(str(_TIGRINUS)), _TIGRINUS), *genus)
    ranks = genus if settled is TaxonRank.GENUS else species
    seeded = scene.final_answer(
        ada,
        _value(named),
        FinalOutcome(FinalKind.VALUE, taxa=FinalTaxa(SpeciesList(), ranks)),
    )
    scene.give_species(seeded.field, _CATS, family="Felidae")
    assert _matched(scene, ada) == [expected]


@pytest.mark.parametrize(
    ("added_at", "expected"),
    [("2030-01-01T09:00:00.000000+00:00", False), ("2030-01-08T09:00:00.000000+00:00", True)],
)
def test_a_value_that_joined_the_list_after_she_answered_stays_out_of_her_match(
    scene: OfferScene, added_at: str, *, expected: bool
) -> None:
    # She answered on 7 January and named one of the two values that the field took. She misses
    # the other only when it was in the list by then (D-886).
    ada = _annotator(scene)
    seeded = scene.final_answer(ada, _value(NAMED), _final(NAMED, ANOTHER))
    scene.give_values(seeded.field, {NAMED: "Camina"})
    scene.give_values(seeded.field, {ANOTHER: "Olfatea"}, added_at=added_at)
    assert _matched(scene, ada) == [expected]


def test_each_final_field_of_a_sequence_counts_on_its_own(scene: OfferScene) -> None:
    ada = _annotator(scene)
    first = scene.final_answer(ada, _value(NAMED), _final(NAMED))
    scene.final_answer(ada, _value(NAMED), _final(ANOTHER), sequence=first.sequence)
    assert sorted(_matched(scene, ada)) == [False, True]


def _update(scene: OfferScene, statement: str, *parameters: object) -> None:
    with scene.scene.world.own.transaction() as connection:
        connection.execute(statement, parameters)


def test_only_her_standing_answers_on_final_fields_count(scene: OfferScene) -> None:
    ada, bea = _annotator(scene), _annotator(scene, "Bea")

    def seeded(person: PersonId) -> FinalSeed:
        return scene.final_answer(person, _value(NAMED), _final(NAMED))

    kept, reopened, superseded, discarded, individual, _ = (
        seeded(ada),
        seeded(ada),
        seeded(ada),
        seeded(ada),
        seeded(ada),
        seeded(bea),
    )
    _update(
        scene,
        "UPDATE field_of_a_sequence SET state = 'Open' WHERE sequence = ?",
        str(reopened.sequence),
    )
    _update(scene, "UPDATE answer SET state = 'Superseded' WHERE id = ?", superseded.answer)
    scene.scene.seed_discard(discarded.answer)
    _update(
        scene,
        "UPDATE observation_field SET kind = ? WHERE id = ?",
        FieldKind.INDIVIDUAL.value,
        str(individual.field),
    )
    read = read_answers_on_final_fields(scene.scene.world.own.connection, ada)
    # The individual that an annotator names is a vote like any other (D-286, UC-02 V15.2).
    assert {each.sequence for each in read} == {kept.sequence, individual.sequence}


@pytest.mark.parametrize(
    ("first_counts", "expected"),
    [
        # Her newer answer that does not count replaces nothing, so the counted one stands.
        (True, True),
        # While neither counts, her newer answer is the one.
        (False, False),
    ],
)
def test_one_answer_counts_for_each_field(
    scene: OfferScene, *, first_counts: bool, expected: bool
) -> None:
    ada = _annotator(scene)
    first = scene.final_answer(ada, _value(NAMED), _final(NAMED))
    # The newer answer takes the smallest identifier, so that only its time places it last.
    newer = scene.scene.seed_answer(ada, first.sequence, first.field, identifier=uuid.UUID(int=1))
    _update(scene, "UPDATE answer SET counted = 0 WHERE id = ?", newer)
    _update(scene, "UPDATE answer SET counted = ? WHERE id = ?", int(first_counts), first.answer)
    _update(
        scene,
        "UPDATE observation SET classification_timestamp = ? WHERE id = ?",
        "2030-01-08T09:30:00.000000+00:00",
        newer,
    )
    _update(
        scene,
        "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
        newer,
        str(ANOTHER),
    )
    assert _matched(scene, ada) == [expected]


def _day_and_night_batches(scene: OfferScene, person: PersonId) -> tuple[Offer, Offer]:
    """Cut two batches that the shortest time alone would order: the day batch, then the night.

    She takes 10 seconds on a sequence, so the day batch of 2 sequences takes her less time than
    the night batch of 5.
    """
    scene.timed(person, count=30, seconds=10, proposals=False)
    return scene.batch(sequences=2), scene.batch(sequences=5, night=True)


def _recommended(
    scene: OfferScene, person: PersonId
) -> dict[BatchId, RecommendationCriterion | None]:
    shown = scene.scene.world.service.list_offered_batches(person, BatchFilter.ALL)
    return {offer.batch: offer.recommended_by for offer in shown}


@pytest.mark.parametrize(
    ("day_answers", "night_answers", "counts"),
    [(30, 29, False), (29, 30, False), (30, 30, True)],
)
def test_the_kind_she_answers_best_counts_from_her_thirtieth_answer_of_each_kind(
    scene: OfferScene, day_answers: int, night_answers: int, *, counts: bool
) -> None:
    ada = _annotator(scene)
    day, night = _day_and_night_batches(scene, ada)
    scene.judged(ada, count=day_answers, night=False, matched=0)
    scene.judged(ada, count=night_answers, night=True, matched=night_answers)
    assert _recommended(scene, ada) == (
        {day.batch: None, night.batch: RecommendationCriterion.BEST_KIND}
        if counts
        else {day.batch: RecommendationCriterion.SHORTEST_TIME, night.batch: None}
    )


def test_equal_shares_leave_the_recommendation_to_the_shortest_time(scene: OfferScene) -> None:
    ada = _annotator(scene)
    day, night = _day_and_night_batches(scene, ada)
    scene.judged(ada, count=30, night=False, matched=15)
    scene.judged(ada, count=40, night=True, matched=20)
    assert _recommended(scene, ada) == {
        day.batch: RecommendationCriterion.SHORTEST_TIME,
        night.batch: None,
    }


def test_a_higher_priority_wins_over_the_kind_she_answers_best(scene: OfferScene) -> None:
    ada = _annotator(scene)
    day, night = _day_and_night_batches(scene, ada)
    scene.judged(ada, count=30, night=False, matched=0)
    scene.judged(ada, count=30, night=True, matched=30)
    for priority, offer in enumerate((day, night), start=1):
        _update(
            scene,
            "UPDATE annotation_batch SET priority = ? WHERE id = ?",
            priority,
            str(offer.batch),
        )
    assert _recommended(scene, ada) == {
        day.batch: RecommendationCriterion.HIGHEST_PRIORITY,
        night.batch: None,
    }


def test_what_to_start_recommends_the_batch_of_the_kind_she_answers_best(
    scene: OfferScene,
) -> None:
    ada = _annotator(scene)
    _, night = _day_and_night_batches(scene, ada)
    scene.judged(ada, count=30, night=False, matched=0)
    scene.judged(ada, count=30, night=True, matched=30)
    assert scene.scene.world.service.get_what_to_start(ada).recommended == night.batch


@pytest.mark.parametrize(
    ("night_media", "night_sequence"),
    [((False, True), False), ((False, True, True), True), ((None, None), False)],
)
def test_a_sequence_is_a_night_sequence_when_more_than_half_of_its_media_are_night(
    scene: OfferScene, night_media: tuple[bool | None, ...], *, night_sequence: bool
) -> None:
    # Her 30 answers on sequences with these media match, and her 30 on sequences of the other
    # kind miss, so PACHA recommends the batch of the kind that the first sequences count as. A
    # medium without a known time counts for neither kind, so such a sequence is a day one.
    ada = _annotator(scene)
    day, night = _day_and_night_batches(scene, ada)
    for _ in range(30):
        seeded = scene.final_answer(ada, _value(NAMED), _final(NAMED))
        facts = scene.scene.world.reads.facts
        facts[seeded.sequence] = dataclasses.replace(
            facts[seeded.sequence],
            media=tuple(MediumFacts(FileState.AVAILABLE, is_night) for is_night in night_media),
        )
    scene.judged(ada, count=30, night=not night_sequence, matched=0)
    best = night if night_sequence else day
    assert _recommended(scene, ada)[best.batch] is RecommendationCriterion.BEST_KIND
