"""Tests of the reads behind the screens of an escalation and of a correction (UC-18, UC-19).

Each test builds an expert's review batch of three doubtful fields in a real SQLite file, arranges
the people and the answers around the first field and reads the query's result.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.dtos import Doubt, FieldLeavingFinal, RefusedField
from pacha.shared_kernel.enumerations import (
    AnswerPlace,
    FieldReaders,
    HoldingLostReason,
    PersonStatus,
    RefusalReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.escalation_queries import DOUBT, EscalationQueue
from tests.support.review_answers import ReviewScene
from tests.support.review_votes import ReviewVotes


@contextmanager
def open_scene(folder: Path) -> Iterator[tuple[EscalationQueue, ReviewVotes]]:
    with PartitionWorld.open(folder) as world:
        scene = EscalationQueue.take(world)
        yield scene, ReviewVotes(scene.queue)


def _named(scene: EscalationQueue, person: PersonId, name: str) -> PersonId:
    scene.queue.world.people.names[person] = name
    return person


def test_a_field_waiting_in_the_queue_belongs_in_a_review_batch(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        service = scene.queue.world.service
        quiet = scene.queue.scene.fields[1]
        votes.mark_needs_another_expert(scene.queue.scene.fields[2])
        with scene.queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                (str(quiet),),
            )

        assert service.get_answer_place(scene.expert, scene.field) is AnswerPlace.REVIEW_BATCH
        assert service.get_answer_place(scene.expert, quiet) is AnswerPlace.ANNOTATE_SEQUENCE
        assert (
            service.get_answer_place(scene.expert, scene.queue.scene.fields[2])
            is AnswerPlace.REVIEW_BATCH
        )


def test_a_field_that_waits_in_no_queue_and_needs_another_expert_goes_to_another_expert(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, votes):
        needy = scene.queue.scene.fields[2]
        votes.mark_needs_another_expert(needy)
        with scene.queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                (str(needy),),
            )

        place = scene.queue.world.service.get_answer_place(scene.expert, needy)

        assert place is AnswerPlace.ANOTHER_EXPERT_OR_SPECIALIST


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        ("Reassigned", HoldingLostReason.REPLACED),
        ("Cancelled", HoldingLostReason.ASSIGNMENT_CANCELLED),
        ("Handed back", HoldingLostReason.HANDED_BACK),
        ("Complete", HoldingLostReason.DOUBT_DISCARDED),
    ],
)
def test_a_closed_assignment_gives_the_reason_that_she_lost_the_field(
    tmp_path: Path, state: str, reason: HoldingLostReason
) -> None:
    with open_scene(tmp_path) as (scene, _):
        scene.queue.scene.close(scene.queue.scene.assignment, state)

        holding = scene.queue.world.service.get_field_holding(scene.expert, scene.field)

        assert (holding.reason, holding.holder) == (reason, None)


def test_a_cancelled_batch_and_a_final_field_each_give_their_own_reason(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        world, review = scene.queue.world, scene.queue.scene
        review.close(review.assignment, "Cancelled")
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = 'Cancelled'")
        by_batch = world.service.get_field_holding(scene.expert, scene.field)
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = 'Taken'")
            connection.execute("UPDATE assignment SET state = 'Complete'")
            # Only her field is Final, so another row's state decides nothing.
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", (str(scene.field),)
            )
        by_state = world.service.get_field_holding(scene.expert, scene.field)

        assert by_batch.reason is HoldingLostReason.BATCH_CANCELLED
        assert by_state.reason is HoldingLostReason.FIELD_BECAME_FINAL


def test_the_expert_who_replaced_her_is_the_holder_that_the_screen_names(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review = scene.queue.scene
        henrik = _named(scene, review.another_expert(), "Henrik")
        review.close(review.assignment, "Reassigned")
        # Henrik takes the batch after her assignment ended, so his assignment is the later one.
        scene.queue.world.clock.advance(dt.timedelta(hours=1))
        votes.hold_as_expert(henrik)

        holding = scene.queue.world.service.get_field_holding(scene.expert, scene.field)

        assert (holding.reason, holding.holder) == (HoldingLostReason.REPLACED, "Henrik")


def test_her_latest_assignment_on_the_field_decides_why_she_lost_it(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        review.close(review.assignment, "Reassigned")
        world.clock.advance(dt.timedelta(hours=1))
        later = review.escalate_to(scene.expert, review.field)
        review.close(later, "Handed back")

        holding = world.service.get_field_holding(scene.expert, scene.field)

        assert holding.reason is HoldingLostReason.HANDED_BACK


def test_a_review_batch_that_holds_the_field_is_named_before_an_open_escalation(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review = scene.queue.scene
        henrik = _named(scene, review.another_expert(), "Henrik")
        _named(scene, scene.other, "Iker")
        review.close(review.assignment, "Reassigned")
        votes.hold_as_expert(henrik)
        review.escalate_to(scene.other, review.field)

        holding = scene.queue.world.service.get_field_holding(scene.expert, scene.field)

        assert holding.holder == "Henrik"


def test_an_escalation_to_another_person_does_not_end_her_hold_for_her(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        review.close(review.assignment, "Cancelled")
        world.clock.advance(dt.timedelta(hours=1))
        review.escalate_to(scene.other, review.field)

        holding = world.service.get_field_holding(scene.expert, scene.field)

        assert holding.reason is HoldingLostReason.ASSIGNMENT_CANCELLED


def test_an_escalation_that_another_person_issued_is_no_reason_for_her_loss(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        bystander = review.another_expert()
        scene.escalate()

        holding = world.service.get_field_holding(bystander, scene.field)

        assert holding.reason is HoldingLostReason.DOUBT_DISCARDED


def test_an_assignment_on_another_batch_says_nothing_of_why_she_lost_the_field(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        review.close(review.assignment, "Cancelled")
        world.clock.advance(dt.timedelta(hours=1))
        ReviewScene.take(world, doubts=1, holder=scene.expert)

        holding = world.service.get_field_holding(scene.expert, scene.field)

        assert holding.reason is HoldingLostReason.ASSIGNMENT_CANCELLED


def test_a_hold_through_a_batch_covers_each_animal_of_the_field_in_its_sequence(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, _):
        review = scene.queue.scene
        second_animal = review.add_animal()
        review.close(review.assignment, "Cancelled")

        holding = scene.queue.world.service.get_field_holding(scene.expert, second_animal)

        assert holding.reason is HoldingLostReason.ASSIGNMENT_CANCELLED


def test_a_field_escalated_to_a_person_names_her_when_no_batch_holds_it(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        scene.escalate()

        holding = scene.queue.world.service.get_field_holding(scene.expert, scene.field)

        assert holding.holder == str(scene.other)


def test_a_field_escalated_to_two_people_names_the_one_with_the_lowest_identifier(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        lena = _named(scene, world.people.give(PersonId(uuid.UUID(int=2)), Role.EXPERT), "Lena")
        hugo = _named(scene, world.people.give(PersonId(uuid.UUID(int=9)), Role.EXPERT), "Hugo")
        # A set lists identifier 9 before identifier 2, so only the sort puts Lena first.
        scene.escalate(hugo)
        review.escalate_to(lena, scene.field)

        holding = world.service.get_field_holding(scene.expert, scene.field)

        assert holding.holder == "Lena"


def test_each_person_who_cannot_receive_a_field_gets_the_first_reason_that_applies(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        annotator = review.scene.person("annotator", Role.ANNOTATOR)
        answered = review.another_expert()
        flagged = review.another_expert()
        votes.cast(answered, review.values[0], role=Role.EXPERT)
        votes.flag(flagged, "the tail looks long")
        wanda = review.another_expert(Role.SPECIALIST)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET readers = ?", (FieldReaders.COORDINATORS_ONLY.value,)
            )

        def refused(person: PersonId) -> list[RefusedField]:
            return world.service.list_refused_fields(scene.expert, {scene.field}, person)

        reasons = {
            "annotator": refused(annotator),
            "answered": refused(answered),
            "flagged": refused(flagged),
            "specialist": refused(wanda),
        }

        assert reasons["annotator"] == [
            RefusedField(field=scene.field, reason=RefusalReason.ROLE_MISSING)
        ]
        assert reasons["specialist"] == [
            RefusedField(field=scene.field, reason=RefusalReason.FIELD_NOT_VISIBLE)
        ]
        assert reasons["answered"][0].reason is RefusalReason.FIELD_NOT_VISIBLE
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET readers = ?", (FieldReaders.EVERY_MEMBER.value,)
            )
        assert refused(answered)[0].reason is RefusalReason.ALREADY_ANSWERED
        assert refused(flagged)[0].reason is RefusalReason.ALREADY_FLAGGED
        assert refused(wanda) == []


def test_a_person_who_cannot_receive_one_of_the_fields_is_no_candidate_for_the_set(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        henrik = _named(scene, review.another_expert(), "Henrik")
        greta = _named(scene, review.another_expert(), "Greta")
        wanda = _named(scene, review.another_expert(Role.SPECIALIST), "Wanda")
        nadia = _named(scene, review.scene.person("nadia", Role.COORDINATOR, Role.EXPERT), "Nadia")
        inactive = _named(scene, review.another_expert(), "Zoe")
        world.people.give(inactive, Role.EXPERT, status=PersonStatus.INACTIVE)
        votes.cast(greta, review.values[0], role=Role.EXPERT, row=review.fields[1])
        _named(scene, scene.other, "Iker")

        one = world.service.list_escalation_candidates(scene.expert, {review.fields[0]})
        both = world.service.list_escalation_candidates(
            scene.expert, {review.fields[0], review.fields[1]}
        )

        assert [(c.display_name, c.role) for c in one] == [
            ("Greta", Role.EXPERT),
            ("Henrik", Role.EXPERT),
            ("Iker", Role.EXPERT),
            ("Nadia", Role.EXPERT),
            ("Wanda", Role.SPECIALIST),
        ]
        assert {c.person for c in both} == {henrik, scene.other, nadia, wanda}


def test_a_person_with_two_roles_is_listed_once_for_each(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        both = review.another_expert(Role.EXPERT, Role.SPECIALIST)

        found = world.service.list_escalation_candidates(scene.expert, {review.fields[0]})

        assert sorted(c.role.value for c in found if c.person == both) == ["expert", "specialist"]


def test_the_history_lists_each_escalation_in_the_order_it_was_issued(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        first = _named(scene, scene.other, "Henrik")
        greta = _named(scene, review.another_expert(), "Greta")
        sender = review.another_expert()
        issued = world.clock.now()
        earlier = review.escalation_record(first, review.field, sender=sender)
        world.clock.advance(dt.timedelta(hours=2))
        # The later escalation has the lower identifier and arrives first, so only the time of
        # issue can put the two in order.
        later = review.escalation_record(
            greta,
            review.field,
            sender=sender,
            identifier=new_record_id(issued - dt.timedelta(days=1)),
        )
        world.arrive(later, earlier)

        history = world.service.list_escalation_history(scene.expert, scene.field)

        assert [each.holder for each in history] == ["Henrik", "Greta"]
        assert history[0].escalated_at < history[1].escalated_at


def test_each_escalation_of_a_field_shows_its_own_doubt(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        henrik = _named(scene, scene.other, "Henrik")
        greta = _named(scene, review.another_expert(), "Greta")
        # Only the first escalation has a doubt, so the second row shows words only when the
        # query reads another escalation's doubt (UC-19 E3.1).
        scene.escalate(henrik, "the head is hidden")
        world.clock.advance(dt.timedelta(hours=2))
        world.arrive(review.escalation_record(greta, review.field, sender=henrik))

        history = world.service.list_escalation_history(scene.expert, scene.field)

        assert [each.doubt for each in history] == [
            Doubt(reason=None, text="the head is hidden"),
            Doubt(reason=None, text=None),
        ]


def test_an_escalation_of_two_rows_of_the_field_is_listed_once(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        second_animal = review.add_animal()
        world.service.escalate_fields(
            scene.expert,
            {scene.field, second_animal},
            Doubt(reason=None, text=DOUBT),
            scene.other,
        )
        scene.queue.land()

        history = world.service.list_escalation_history(scene.expert, scene.field)

        assert len(history) == 1


def test_the_history_of_a_field_leaves_out_the_escalations_of_other_fields(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        review = scene.queue.scene
        scene.escalate()
        review.escalate_to(scene.other, review.fields[1])

        history = scene.queue.world.service.list_escalation_history(scene.expert, scene.field)

        assert len(history) == 1


def test_each_field_of_an_escalation_shows_the_doubt_that_was_written_for_it(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, _):
        review, world = scene.queue.scene, scene.queue.world
        first, second = review.fields[:2]
        world.service.escalate_fields(
            scene.expert,
            {first, second},
            Doubt(reason=None, text="the head is hidden"),
            scene.other,
        )
        scene.queue.land()
        with world.own.transaction() as connection:
            # The doubt of the other field is the earlier one, so only the field decides.
            connection.execute(
                "UPDATE message SET text = 'the tail is cut',"
                " written_at = '2000-01-01T00:00:00+00:00' WHERE field_of_a_sequence = ?",
                (str(second),),
            )

        (history,) = world.service.list_escalation_history(scene.expert, first)

        assert history.doubt == Doubt(reason=None, text="the head is hidden")


def test_an_erased_doubt_shows_no_words(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        scene.escalate(text=DOUBT)
        with scene.queue.world.own.transaction() as connection:
            connection.execute("UPDATE message SET erased = 1")

        history = scene.queue.world.service.list_escalation_history(scene.expert, scene.field)

        assert history[0].doubt == Doubt(reason=None, text=None)


def test_the_answers_on_a_field_come_with_their_points_and_flags(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        annotator = _named(scene, review.scene.person("ann", Role.ANNOTATOR), "Ana")
        votes.cast(annotator, review.values[0], role=Role.ANNOTATOR, comment="a long tail")
        flagger = _named(scene, scene.queue.flagger, "Flo")
        votes.flag(flagger, "I cannot tell")
        scene.queue.answer()

        answers = {
            a.author: a for a in world.service.list_answers_on_field(scene.expert, scene.field)
        }

        assert set(answers) == {"Ana", "Flo", str(scene.expert)}
        assert answers["Ana"].comment == "a long tail"
        assert answers["Ana"].counted_as_vote
        assert answers["Ana"].points is not None
        assert answers["Flo"].flagged
        flag = answers["Flo"].doubt
        assert flag is not None
        assert flag.text == "I cannot tell"
        assert not answers["Flo"].counted_as_vote


def test_the_rank_of_a_species_answer_is_the_rank_of_its_value(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        # Her value is a genus and the other value of the list is a species, so only her own
        # value can give the rank.
        votes.make_species(sensitive=(), plain=review.values[1:])
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, 'invented genus', 'genus', 0, 0)",
                (str(review.values[0]),),
            )
        scene.queue.answer()

        (answer,) = world.service.list_answers_on_field(scene.expert, scene.field)

        assert answer.rank is TaxonRank.GENUS


def test_an_answer_with_several_values_has_no_rank(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review = scene.queue.scene
        votes.make_species(sensitive=(), plain=review.values)
        scene.queue.answer()
        with scene.queue.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation_values (observation, field_value)"
                " SELECT id, ? FROM answer WHERE classified_by = ?",
                (str(review.values[1]), str(scene.expert)),
            )

        (answer,) = scene.queue.world.service.list_answers_on_field(scene.expert, scene.field)

        assert answer.rank is None


def test_a_field_that_other_answers_keep_final_is_not_listed_as_leaving(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        carried = review.fields[1]
        voters = [review.scene.person(f"voter-{n}", Role.ANNOTATOR) for n in range(4)]
        for voter in voters:
            votes.cast(voter, review.values[0], role=Role.ANNOTATOR, row=carried)
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=carried)
        votes.settle(carried)
        scene.settle_with_her_vote()

        leaving = world.service.list_fields_leaving_final(scene.expert, scene.expert, Role.EXPERT)

        assert leaving == [
            FieldLeavingFinal(sequence=review.sequence, field=review.observation_field)
        ]
        assert world.rows("SELECT state FROM field_of_a_sequence WHERE id = ?", str(carried)) == [
            ("Final",)
        ]


def test_the_fields_leaving_final_come_in_the_order_of_their_sequences(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        by_sequence = sorted(
            zip(review.offer.sequences, review.fields, strict=True), key=lambda pair: str(pair[0])
        )
        (first_sequence, first_row), (second_sequence, second_row) = by_sequence[:2]
        # The expert's answers get identifiers in the reverse order of their sequences. Without an
        # ORDER BY the query lists the rows in the order of those identifiers, so only the order
        # of the sequences can put the two fields in order.
        for row, number in ((first_row, 2), (second_row, 1)):
            annotator = review.scene.person(f"voter-{row}", Role.ANNOTATOR)
            votes.cast(annotator, review.values[0], role=Role.ANNOTATOR, row=row)
            votes.cast(
                scene.expert,
                review.values[0],
                role=Role.EXPERT,
                row=row,
                identifier=uuid.UUID(int=number),
            )
            votes.settle(row)

        leaving = world.service.list_fields_leaving_final(scene.expert, scene.expert, Role.EXPERT)

        assert [each.sequence for each in leaving] == [first_sequence, second_sequence]


def test_a_field_that_the_file_lacks_is_not_judged_without_answers(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        states = FieldStates(scene.queue.world.own.connection)

        judged = states.final_without(FieldOfASequenceId(uuid.uuid4()), frozenset())

        assert judged is None


def test_an_answer_of_another_role_is_no_part_of_what_leaves_final(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, _):
        scene.settle_with_her_vote()

        as_specialist = scene.queue.world.service.list_fields_leaving_final(
            scene.expert, scene.expert, Role.SPECIALIST
        )

        assert as_specialist == []


def test_a_field_that_is_not_final_leaves_nothing_when_her_answers_are_excluded(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, votes):
        review, world = scene.queue.scene, scene.queue.world
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT)

        leaving = world.service.list_fields_leaving_final(scene.expert, scene.expert, Role.EXPERT)

        assert world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(review.field)
        ) == [("Open",)]
        assert leaving == []
