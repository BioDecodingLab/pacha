"""The takes that the places of a batch let count, over the real bus and the real SQLite file.

People take, answer and finish through the service, and their records land as they would from the
shared folder. The consensus rule then says how many people each batch has work for (UC-07 step 2
and E7, D-541, D-901). A take counts by the records that arrived before it, so the last tests land
the same records in other orders and beside records that still wait (D-370, D-694).
"""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation import errors
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import BatchPeople
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FileState,
    HandBackReason,
    MembershipEnd,
    NotCountedReason,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.annotation import SEEDED_ARRIVAL, FakeLimits, PartitionWorld
from tests.support.annotation_records import (
    check_every_landing,
    field_record,
    record_seeded_fields,
    replayed_digest,
)
from tests.support.batch_places import (
    THREE_NAMES,
    add_animal,
    answered_by_three,
    ask_another_field,
    counted,
    give_field,
    newcomers,
    people_still_allowed,
    still_allowed_on,
    three_people,
)
from tests.support.consensus import FakeExperts, FoundedBatch, Voter, take_batch
from tests.support.media_facts import MediaFacts
from tests.support.partition_data import end_membership
from tests.support.review_votes import seed_vote
from tests.support.take import Offer, Scene


@pytest.fixture
def batch(tmp_path: Path) -> Iterator[FoundedBatch]:
    """A batch of one sequence with one animal, whose places the consensus rule counts."""
    with PartitionWorld.open(tmp_path / "world", counts_places=True) as world:
        yield FoundedBatch.found(world)


def _second_animal(batch: FoundedBatch) -> str:
    """Seed a second animal, which nobody of the batch answered, as another person drew it."""
    track = add_animal(batch.world, batch.sequence, (batch.kinds[0], batch.behaviours[0]))
    return str(track)


# --- Which takes of an annotation batch count


def test_a_fourth_person_who_takes_a_fresh_batch_does_not_count(batch: FoundedBatch) -> None:
    takes = newcomers(batch.world, batch.offer, 4)

    batch.world.arrive(*takes)

    # An ordinary species needs three annotators who agree (UC-07 E7).
    assert counted(batch.world, takes) == [True, True, True, False]


def test_a_batch_whose_three_answers_differ_takes_the_people_its_open_field_needs(
    batch: FoundedBatch,
) -> None:
    answered_by_three(batch, *THREE_NAMES)
    allowed = people_still_allowed(batch)
    takes = newcomers(batch.world, batch.offer, 4)

    batch.world.arrive(*takes)

    # Three more who agree on one name outweigh the other two names (UC-07 V8, D-901).
    assert (allowed, counted(batch.world, takes)) == (3, [True, True, True, False])


def test_an_answer_that_needs_more_people_adds_places_before_anybody_finishes(
    batch: FoundedBatch,
) -> None:
    voters = three_people(batch)
    for voter, kind in zip(voters, THREE_NAMES, strict=True):
        batch.answer(voter, kind, "Camina")
    before = people_still_allowed(batch)

    batch.arrive_waiting()

    # The answers that still wait open no place. The three hold the batch, but each has answered
    # its one animal, so nobody of them gives the answers that the field still takes (D-905).
    assert (before, people_still_allowed(batch)) == (0, 3)


def test_a_batch_that_three_people_call_blank_takes_the_people_that_a_blank_needs(
    batch: FoundedBatch,
) -> None:
    answered_by_three(batch, "Vacía", "Vacía", "Vacía")
    # A sequence that everyone calls blank has a row for its observation type alone, since nobody
    # describes an animal that is not there. The scene's answers give a behaviour as well.
    with batch.world.own.transaction() as connection:
        connection.execute(
            "DELETE FROM field_of_a_sequence WHERE field = ?", (str(batch.behaviours[0]),)
        )
    takes = newcomers(batch.world, batch.offer, 3)

    batch.world.arrive(*takes)

    # A blank weighs half as much as an animal, so three who agree leave this one two people short
    # while no detector calls it blank too (UC-07 V8). The behaviour has no row and adds nobody;
    # counted as a field that nobody answered, it would take three.
    assert counted(batch.world, takes) == [True, True, False]


def test_a_field_that_an_expert_reopens_gives_no_annotator_a_place(batch: FoundedBatch) -> None:
    voters = three_people(batch)
    track = add_animal(batch.world, batch.sequence, (batch.kinds[0],))
    row = _row_of(batch.world, track, batch.kinds[0])
    agreed, disputed = batch.kinds[1]["Animal"], batch.kinds[1]["Persona"]
    # The seeded answers share a stamp, so their identifiers order them (D-1091). Three annotators
    # make the type Final, and the expert then takes it out of Final.
    for number, voter in enumerate(voters, start=1):
        identifier = uuid.UUID(int=number)
        seed_vote(
            batch.world, voter.person, agreed, role=Role.ANNOTATOR, row=row, identifier=identifier
        )
    expert = PersonId(uuid.uuid4())
    seed_vote(batch.world, expert, disputed, role=Role.EXPERT, row=row, identifier=uuid.UUID(int=4))
    with batch.world.own.transaction() as connection:
        connection.execute(
            "DELETE FROM annotation_batch_asked_fields WHERE observation_field <> ?",
            (str(batch.kinds[0]),),
        )
    allowed = people_still_allowed(batch)
    takes = newcomers(batch.world, batch.offer, 1)

    batch.world.arrive(*takes)

    # The type waits for another expert, so the batch keeps its three people (D-943, UC-07 E7).
    assert (allowed, counted(batch.world, takes)) == (0, [False])


@pytest.mark.parametrize(("answers", "newcomer_counts"), [(True, False), (False, True)])
def test_a_hand_back_frees_a_place_only_for_what_its_person_left_unanswered(
    batch: FoundedBatch, *, answers: bool, newcomer_counts: bool
) -> None:
    leaver, *_ = three_people(batch)
    if answers:
        batch.answer(leaver, "Animal", "Camina")
    batch.world.service.hand_back_assignment(
        leaver.person, leaver.assignment, HandBackReason.NO_TIME, None
    )
    batch.arrive_waiting()
    takes = newcomers(batch.world, batch.offer, 1)

    batch.world.arrive(*takes)

    # Her answer still counts, so the two who hold the batch are all that the field takes (D-905).
    assert counted(batch.world, takes) == [newcomer_counts]


def test_the_command_refuses_the_take_that_the_arrival_would_drop(batch: FoundedBatch) -> None:
    three_people(batch)
    fourth = batch.world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)

    with pytest.raises(errors.BatchNothingLeftForHolder, match="has the 3 people"):
        batch.world.service.take_batch(fourth, batch.offer.batch)


def test_a_batch_before_any_consensus_rule_has_no_limit(tmp_path: Path) -> None:
    # The founding's record gives the rule, and it may arrive after the batch (D-1098).
    with PartitionWorld.open(tmp_path, counts_places=True) as world:
        offer = Scene(world).annotation_batch(sequences=2)
        # One sequence has an animal, whose field no rule judges either.
        add_animal(world, offer.sequences[0], offer.fields)
        takes = newcomers(world, offer, 4)

        world.arrive(*takes)

        assert counted(world, takes) == [True] * 4


def test_a_batch_before_any_consensus_rule_asks_the_coordinator_for_nobody(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path, counts_places=True) as world:
        offer = Scene(world).annotation_batch(sequences=1)

        assert still_allowed_on(world, offer) == 0


def test_a_field_whose_creation_has_not_arrived_adds_no_place(batch: FoundedBatch) -> None:
    unknown = ObservationFieldId(uuid.uuid4())
    offer = Scene(batch.world).annotation_batch(sequences=1, founded=(batch.kinds[0], unknown))
    takes = newcomers(batch.world, offer, 4)

    batch.world.arrive(*takes)

    # No rule judges a field that this file lacks, and the other field still limits the batch.
    assert counted(batch.world, takes) == [True, True, True, False]


# --- What each field of an annotation batch adds


@pytest.mark.parametrize("finish", [True, False])
def test_a_second_animal_that_nobody_answered_adds_the_people_it_needs(
    batch: FoundedBatch, *, finish: bool
) -> None:
    answered_by_three(batch, "Animal", "Animal", "Animal", finish=finish)
    before = people_still_allowed(batch)

    _second_animal(batch)

    # PACHA gives no sequence twice to one person, so the three answer the second animal neither
    # after they finish nor while they still hold the batch (UC-07 main.4, D-901).
    assert (before, people_still_allowed(batch)) == (0, 3)


def _stops_counting(world: PartitionWorld, answer: str) -> None:
    """Leave an answer out of the vote, as one that arrived after its assignment closed."""
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ? WHERE id = ?",
            (NotCountedReason.ASSIGNMENT_CLOSED.value, answer),
        )


def test_an_answer_that_does_not_count_still_keeps_its_author_from_answering_again(
    batch: FoundedBatch,
) -> None:
    voter = batch.take()
    batch.arrive_waiting()
    batch.answer(voter, "Animal", "Camina")
    batch.arrive_waiting()

    for (answer,) in batch.world.rows("SELECT id FROM answer"):
        _stops_counting(batch.world, str(answer))

    # She holds the batch again, and PACHA does not ask her for the sequence a second time.
    assert people_still_allowed(batch) == 3


def test_a_holder_whose_one_animal_was_removed_answers_its_sequence_no_more(
    batch: FoundedBatch,
) -> None:
    voter = batch.take()
    batch.arrive_waiting()
    batch.answer(voter, "Animal", "Camina")
    batch.arrive_waiting()

    _removed(SEEDED_ARRIVAL)(batch, str(batch.track))

    # The sequence has no field left with a row, and she has answered it, so three others do.
    assert people_still_allowed(batch) == 3


def _type_is_final(batch: FoundedBatch, sequence: SequenceId) -> None:
    track = add_animal(batch.world, sequence, (batch.kinds[0],))
    _end_vote(batch.world, _row_of(batch.world, track, batch.kinds[0]))


def _agree(world: PartitionWorld, row: FieldOfASequenceId, value: FieldValueId, *, by: int) -> None:
    for _ in range(by):
        seed_vote(world, PersonId(uuid.uuid4()), value, role=Role.ANNOTATOR, row=row)


def _two_agree_on_the_type(batch: FoundedBatch, sequence: SequenceId) -> None:
    row = _row_of(batch.world, add_animal(batch.world, sequence, (batch.kinds[0],)), batch.kinds[0])
    _agree(batch.world, row, batch.kinds[1]["Animal"], by=2)


def _blank_is_final(batch: FoundedBatch, sequence: SequenceId) -> None:
    row = _row_of(batch.world, add_animal(batch.world, sequence, (batch.kinds[0],)), batch.kinds[0])
    # Without a detector that finds nothing, a blank takes five annotators.
    _agree(batch.world, row, batch.kinds[1]["Vacía"], by=5)
    _end_vote(batch.world, row)


def _one_of_two_tracks_is_blank(batch: FoundedBatch, sequence: SequenceId) -> None:
    _type_is_final(batch, sequence)
    _blank_is_final(batch, sequence)


@pytest.mark.parametrize(
    "earlier_batch",
    [
        pytest.param(_type_is_final, id="its type is Final"),
        pytest.param(_two_agree_on_the_type, id="its type takes one more person"),
        pytest.param(_one_of_two_tracks_is_blank, id="only one of its two tracks is a blank"),
    ],
)
def test_an_asked_field_with_no_row_takes_the_people_of_a_field_that_nobody_answered(
    batch: FoundedBatch, earlier_batch: Callable[[FoundedBatch, SequenceId], None]
) -> None:
    # An earlier batch asked the observation type alone, so the sequence has no row for the
    # behaviour that this one asks as well (UC-06 main.1, D-502).
    asked = (batch.kinds[0], batch.behaviours[0])
    offer = Scene(batch.world).annotation_batch(sequences=1, founded=asked)
    earlier_batch(batch, offer.sequences[0])
    allowed = still_allowed_on(batch.world, offer)
    takes = newcomers(batch.world, offer, 4)

    batch.world.arrive(*takes)

    assert (allowed, counted(batch.world, takes)) == (3, [True, True, True, False])


def _beside_nothing(_batch: FoundedBatch, _sequence: SequenceId) -> None:
    """Leave the blank sequence alone, beside the animal of the other sequence."""


def _beside_a_removed_animal(batch: FoundedBatch, sequence: SequenceId) -> None:
    _removed(SEEDED_ARRIVAL)(batch, str(add_animal(batch.world, sequence, (batch.kinds[0],))))


def _beside_a_field_of_another_batch(batch: FoundedBatch, sequence: SequenceId) -> None:
    add_animal(batch.world, sequence, (batch.behaviours[0],))


@pytest.mark.parametrize(
    "beside",
    [
        pytest.param(_beside_nothing, id="another sequence of the batch shows an animal"),
        pytest.param(_beside_a_removed_animal, id="its other animal was removed"),
        pytest.param(_beside_a_field_of_another_batch, id="another batch asked it another field"),
    ],
)
def test_a_sequence_that_the_vote_calls_blank_adds_nobody_for_a_field_with_no_row(
    batch: FoundedBatch, beside: Callable[[FoundedBatch, SequenceId], None]
) -> None:
    asked = (batch.kinds[0], give_field(batch.world, FieldKind.LIST_OF_VALUES))
    offer = Scene(batch.world).annotation_batch(sequences=2, founded=asked)
    blank, animal = offer.sequences
    _blank_is_final(batch, blank)
    track = add_animal(batch.world, animal, asked)
    for field in asked:
        _end_vote(batch.world, _row_of(batch.world, track, field))

    beside(batch, blank)

    # A blank leaves no animal that a person could describe (D-277).
    assert still_allowed_on(batch.world, offer) == 0


def _is_in_repair(batch: FoundedBatch, sequence: SequenceId, _: Offer) -> None:
    facts = MediaFacts(batch.world)
    medium = facts.medium_of(sequence)
    batch.world.arrive(facts.medium(medium, sequence, FileState.UNREADABLE))


def _is_withdrawn(batch: FoundedBatch, sequence: SequenceId, _: Offer) -> None:
    batch.world.arrive(MediaFacts(batch.world).sequence(sequence, withdrawn=True))


def _is_answered_by_the_holder(batch: FoundedBatch, sequence: SequenceId, offer: Offer) -> None:
    holder = take_batch(batch.world, offer).person
    batch.arrive_waiting()
    track = add_animal(batch.world, sequence, (batch.kinds[0],))
    row = _row_of(batch.world, track, batch.kinds[0])
    seed_vote(batch.world, holder, batch.kinds[1]["Animal"], role=Role.ANNOTATOR, row=row)


@pytest.mark.parametrize(
    ("other", "allowed"),
    [
        pytest.param(_is_in_repair, 3, id="the other is in repair"),
        pytest.param(_is_withdrawn, 3, id="the other is withdrawn"),
        pytest.param(_is_answered_by_the_holder, 2, id="the one holder answered only the other"),
    ],
)
def test_a_sequence_takes_its_people_whatever_happens_to_another_of_its_batch(
    batch: FoundedBatch,
    other: Callable[[FoundedBatch, SequenceId, Offer], None],
    allowed: int,
) -> None:
    asked = (batch.kinds[0], batch.behaviours[0])
    offer = Scene(batch.world).annotation_batch(sequences=2, founded=asked)

    other(batch, offer.sequences[1], offer)

    # Nobody answered the first sequence, which takes three people, a holder among them.
    assert still_allowed_on(batch.world, offer) == allowed


def test_an_open_field_of_a_sequence_outside_the_batch_adds_no_place(batch: FoundedBatch) -> None:
    answered_by_three(batch, "Animal", "Animal", "Animal")

    add_animal(batch.world, SequenceId(uuid.uuid4()), (batch.kinds[0],))

    # The three made every field of the batch's one sequence Final (UC-07 E7).
    assert people_still_allowed(batch) == 0


def test_an_open_field_that_only_another_batch_asks_adds_no_place(batch: FoundedBatch) -> None:
    answered_by_three(batch, "Animal", "Animal", "Animal")
    other = give_field(batch.world, FieldKind.LIST_OF_VALUES)
    Scene(batch.world).annotation_batch(sequences=1, founded=(other,))

    add_animal(batch.world, batch.sequence, (other,))

    # A person who took this batch for that field would find nothing to answer (UC-07 E7).
    assert people_still_allowed(batch) == 0


_Change = Callable[[FoundedBatch, str], None]


def _its_records_wait(batch: FoundedBatch, track: str) -> None:
    with batch.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET arrived_at = NULL WHERE track = ?", (track,)
        )


def _removed(arrived_at: str | None) -> _Change:
    def remove(batch: FoundedBatch, track: str) -> None:
        with batch.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, ?)",
                (str(uuid.uuid4()), track, arrived_at),
            )

    return remove


def _moved_out(batch: FoundedBatch, _: str) -> None:
    moved_out = MembershipEnd.MOVED_OUT_BY_A_COORDINATOR
    end_membership(batch.world, batch.offer.batch, batch.sequence, moved_out)


def _medium_becomes(*states: FileState) -> _Change:
    def change(batch: FoundedBatch, _: str) -> None:
        facts = MediaFacts(batch.world)
        medium = facts.medium_of(batch.sequence)
        batch.world.arrive(*(facts.medium(medium, batch.sequence, state) for state in states))

    return change


@pytest.mark.parametrize(
    ("change", "allowed"),
    [
        pytest.param(_its_records_wait, 0, id="its fields wait on their author's computer"),
        pytest.param(_removed(SEEDED_ARRIVAL), 0, id="its removal arrived"),
        pytest.param(_removed(None), 3, id="its removal waits on its author's computer"),
        pytest.param(_moved_out, 0, id="a coordinator moved its sequence out (UC-06 V8)"),
        pytest.param(
            _medium_becomes(FileState.UNREADABLE),
            0,
            id="a medium of its sequence does not open (UC-02 E1.2)",
        ),
        pytest.param(
            _medium_becomes(FileState.UNREADABLE, FileState.AVAILABLE),
            3,
            id="the medium of its sequence opens again (D-301)",
        ),
    ],
)
def test_a_second_animal_adds_places_while_every_computer_has_it_to_answer(
    batch: FoundedBatch, change: _Change, allowed: int
) -> None:
    answered_by_three(batch, "Animal", "Animal", "Animal")

    change(batch, _second_animal(batch))

    assert people_still_allowed(batch) == allowed


def test_a_person_counts_as_finished_only_once_her_completion_arrived(
    batch: FoundedBatch,
) -> None:
    # Wanda finishes on this computer, and then the batch starts to ask a field that she never
    # answered. She will not answer it, so it leaves a place free, but no other computer knows
    # that before the record of her completion.
    wanda, *_ = three_people(batch)
    batch.answer(wanda, "Animal", "Camina")
    batch.arrive_waiting()
    batch.world.service.end_batch(wanda.person, wanda.assignment)
    ask_another_field(batch)
    early, late = newcomers(batch.world, batch.offer, 2)

    batch.world.arrive(early)
    batch.arrive_waiting()
    batch.world.arrive(late)

    assert counted(batch.world, [early, late]) == [False, True]


@pytest.mark.parametrize(
    ("experts", "allowed"),
    [
        pytest.param(None, 0, id="the organisation has its experts"),
        pytest.param(FakeExperts(), 2, id="no expert is on hand"),
    ],
)
def test_a_flag_sends_a_field_to_the_experts_only_while_an_expert_is_on_hand(
    tmp_path: Path, experts: FakeExperts | None, allowed: int
) -> None:
    with PartitionWorld.open(tmp_path, experts=experts, counts_places=True) as world:
        batch = FoundedBatch.found(world)
        first, second, doubtful = three_people(batch)
        batch.answer(first, "Animal", "Camina")
        batch.answer(second, "Animal", "Camina")
        batch.flag(doubtful, "Camina")

        batch.arrive_waiting()

        # With nobody to send the field to, two more annotators who agree close it (D-273).
        assert people_still_allowed(batch) == allowed


@dataclass(frozen=True)
class _Bear:
    """An animal that two annotators named and left, with the rows of its fields.

    Attributes:
        batch: The batch of its sequence, which asks its species and its individual.
        people: The two who answered and finished the batch.
        species: The row of its species, which both answered alike.
        individual: The row of its individual, which nobody answered yet.
        individual_of_other: The row of the individual of another animal of the sequence, Final.
    """

    batch: Offer
    people: tuple[PersonId, PersonId]
    species: FieldOfASequenceId
    individual: FieldOfASequenceId
    individual_of_other: FieldOfASequenceId


def _bear(batch: FoundedBatch) -> _Bear:
    world = batch.world
    asked = (
        batch.kinds[0],
        give_field(world, FieldKind.SPECIES),
        give_field(world, FieldKind.INDIVIDUAL),
    )
    offer = Scene(world).annotation_batch(sequences=1, founded=asked)
    track, other = (add_animal(world, offer.sequences[0], each) for each in (asked, asked[1:]))
    observed, species_row, individual_row = (_row_of(world, track, field) for field in asked)
    beside = [_row_of(world, other, field) for field in asked[1:]]
    # Its observation type is Final, and so are the species and the individual of another animal
    # beside it. None of them says anything about its own species.
    _agree(world, observed, batch.kinds[1]["Animal"], by=3)
    for row in beside:
        _agree(world, row, FieldValueId(uuid.uuid4()), by=3)
    for row in (observed, *beside):
        _end_vote(world, row)
    people = (PersonId(uuid.uuid4()), PersonId(uuid.uuid4()))
    name = FieldValueId(uuid.uuid4())
    for person in people:
        seed_vote(world, person, name, role=Role.ANNOTATOR, row=species_row)
    return _Bear(offer, people, species_row, individual_row, beside[1])


def _row_of(world: PartitionWorld, track: TrackId, field: ObservationFieldId) -> FieldOfASequenceId:
    ((row,),) = world.rows(
        "SELECT id FROM field_of_a_sequence WHERE track = ? AND field = ?", str(track), str(field)
    )
    return FieldOfASequenceId(uuid.UUID(str(row)))


def _end_vote(world: PartitionWorld, row: FieldOfASequenceId) -> None:
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", (str(row),)
        )


def _places_of(batch: FoundedBatch, bear: _Bear, *discarded: str) -> int | None:
    return ConsensusLimits(batch.world.own).people_allowed(
        bear.batch.batch,
        BatchPeople(finished=frozenset(bear.people)),
        frozenset(ObservationId(uuid.UUID(answer)) for answer in discarded),
    )


@pytest.mark.parametrize(
    ("who_named_it", "places"),
    [
        pytest.param(2, 3, id="both named the individual, so the species alone takes one more"),
        pytest.param(1, 3, id="one named the individual, which then waits for an expert"),
    ],
)
def test_an_individual_asks_nobody_again_while_the_species_of_its_animal_is_open(
    batch: FoundedBatch, who_named_it: int, places: int
) -> None:
    bear = _bear(batch)
    name = FieldValueId(uuid.uuid4())

    for person in bear.people[:who_named_it]:
        seed_vote(batch.world, person, name, role=Role.ANNOTATOR, row=bear.individual)

    # The answers on the individual have no vote yet and count once the species is Final (UC-48).
    assert _places_of(batch, bear) == places


def _both_name_an_individual(batch: FoundedBatch, bear: _Bear, *, beside: bool = False) -> str:
    """Let both people name an individual, the second one that of the other animal if asked."""
    rows = (bear.individual, bear.individual_of_other if beside else bear.individual)
    _, second = (
        seed_vote(batch.world, person, FieldValueId(uuid.uuid4()), role=Role.ANNOTATOR, row=row)
        for person, row in zip(bear.people, rows, strict=True)
    )
    return second


def test_an_answer_on_the_individual_of_another_animal_spares_this_one_no_person(
    batch: FoundedBatch,
) -> None:
    bear = _bear(batch)

    _both_name_an_individual(batch, bear, beside=True)

    # One annotator named this individual, and an expert confirms it (D-286).
    assert _places_of(batch, bear) == 3


def test_an_answer_that_the_act_discards_spares_an_individual_no_person(
    batch: FoundedBatch,
) -> None:
    bear = _bear(batch)

    second = _both_name_an_individual(batch, bear)

    assert _places_of(batch, bear, second) == 3


def test_an_answer_that_does_not_count_spares_an_individual_no_person(
    batch: FoundedBatch,
) -> None:
    bear = _bear(batch)
    second = _both_name_an_individual(batch, bear)

    _stops_counting(batch.world, second)

    assert _places_of(batch, bear) == 3


def test_an_individual_whose_answers_wait_takes_nobody_while_an_expert_decides_the_species(
    batch: FoundedBatch,
) -> None:
    bear = _bear(batch)
    _both_name_an_individual(batch, bear)
    # Three more annotators name three more species, so the species asks an expert alone.
    for _ in range(3):
        another = FieldValueId(uuid.uuid4())
        voter = PersonId(uuid.uuid4())
        seed_vote(batch.world, voter, another, role=Role.ANNOTATOR, row=bear.species)

    with batch.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, stopped_by_species = 1 WHERE id IN"
            " (SELECT id FROM observation WHERE field_of_a_sequence = ?)",
            (str(bear.individual),),
        )

    # Both answers on the individual count once the species is Final, so nobody gives them again.
    assert _places_of(batch, bear) == 2


def test_an_individual_that_two_annotators_named_waits_for_an_expert_and_no_annotator(
    batch: FoundedBatch,
) -> None:
    bear = _bear(batch)
    for person in bear.people:
        name = FieldValueId(uuid.uuid4())
        seed_vote(batch.world, person, name, role=Role.ANNOTATOR, row=bear.individual)

    _end_vote(batch.world, bear.species)

    # The two named two individuals, and one expert is enough for either name (D-286, UC-48).
    assert _places_of(batch, bear) == 2


def test_a_discard_that_reopens_the_species_leaves_the_answers_on_its_individual_without_a_vote(
    batch: FoundedBatch,
) -> None:
    world = batch.world
    asked = tuple(give_field(world, kind) for kind in (FieldKind.SPECIES, FieldKind.INDIVIDUAL))
    offer = Scene(world).annotation_batch(sequences=1, founded=asked)
    track = add_animal(world, offer.sequences[0], asked)
    species, individual = (_row_of(world, track, field) for field in asked)
    name = FieldValueId(uuid.uuid4())
    first, second, third = (PersonId(uuid.uuid4()) for _ in range(3))
    votes = [
        seed_vote(world, person, name, role=Role.ANNOTATOR, row=species)
        for person in (first, second, third)
    ]
    for person in (first, second):
        other = FieldValueId(uuid.uuid4())
        seed_vote(world, person, other, role=Role.ANNOTATOR, row=individual)
    _end_vote(world, species)

    places = ConsensusLimits(world.own).people_allowed(
        offer.batch,
        BatchPeople(finished=frozenset({first, second})),
        frozenset({ObservationId(uuid.UUID(votes[2]))}),
    )

    # Without the third answer both fields take one more person. With a vote, the two names of
    # the individual would ask for three (UC-48 E9).
    assert places == 3


# --- Every computer keeps the same takes


def test_the_order_in_which_a_computer_receives_the_records_changes_no_take(
    batch: FoundedBatch, tmp_path: Path
) -> None:
    # Three annotators name the animal three ways while a fourth person comes too early, and three
    # more people take the batch once the answers arrived, the last one too late.
    record_seeded_fields(batch.world)
    voters = three_people(batch)
    takes = newcomers(batch.world, batch.offer, 5)
    batch.world.arrive(takes[0])
    for voter, kind in zip(voters, THREE_NAMES, strict=True):
        batch.answer(voter, kind, "Camina")
        batch.world.service.end_batch(voter.person, voter.assignment)
        batch.arrive_waiting()
    batch.world.arrive(*takes[1:])
    records = [each.record for _, each in sorted(batch.world.history.arrivals.items())]

    assert counted(batch.world, takes) == [False, True, True, True, False]
    check_every_landing(tmp_path, records, batch.world)


@settings(max_examples=25, deadline=None)
@given(st.lists(st.sampled_from(["act", "land", "newcomer", "animal"]), max_size=24))
def test_records_that_wait_on_their_authors_computer_change_no_take(
    tmp_path_factory: pytest.TempPathFactory, events: list[str]
) -> None:
    folder = tmp_path_factory.mktemp("waiting")
    with PartitionWorld.open(folder / "world", counts_places=True) as world:
        batch = FoundedBatch.found(world)
        record_seeded_fields(world)
        # A newcomer finds the batch in the shared folder, so its own records arrived before hers.
        batch.arrive_waiting()
        acts = _acts_of_three(batch)
        for event in events:
            if event == "act":
                next(acts, None)
            elif event == "land":
                batch.arrive_waiting()
            elif event == "newcomer":
                world.arrive(*newcomers(world, batch.offer, 1))
            else:
                _another_animal(batch)
        batch.arrive_waiting()
        records = [each.record for _, each in sorted(world.history.arrivals.items())]

        # The fresh file never held a record that waits, as every other computer of the project.
        assert replayed_digest(folder / "other", records, live=world) == database_digest(
            world.own.connection
        )


def _another_animal(batch: FoundedBatch) -> None:
    """Land the fields of one more animal, which another computer recorded."""
    track = TrackId(uuid.uuid4())
    for observation_field in (batch.kinds[0], batch.behaviours[0]):
        batch.world.arrive(field_record(batch.world, batch.sequence, observation_field, track))


def _acts_of_three(batch: FoundedBatch) -> Iterator[None]:
    """Let three people take, answer and finish the batch on this computer, one act at a time."""
    voters: list[Voter] = []
    for _ in range(3):
        try:
            voters.append(batch.take())
        except errors.BatchNothingLeftForHolder:
            # Newcomers from other computers may have filled the batch before her.
            return
        yield
    for voter, kind in zip(voters, THREE_NAMES, strict=True):
        if _open(batch, voter.assignment):
            batch.answer(voter, kind, "Camina")
            yield
            batch.world.service.end_batch(voter.person, voter.assignment)
            yield


def _open(batch: FoundedBatch, assignment: AssignmentId) -> bool:
    # A take of hers that arrived after the batch was full has no assignment to answer through.
    return bool(batch.world.rows("SELECT 1 FROM assignment WHERE id = ?", str(assignment)))


def test_the_file_declares_one_reaction_whatever_limit_judges_its_takes(tmp_path: Path) -> None:
    # A changed declaration makes a file replay every record. The places and the taker's role are
    # new ways to judge a take, so a file of an older version replays, and the limit that a
    # computer wires changes nothing in what the records mean (C52 of D-1079).
    with open_own_file(tmp_path) as own:
        declared = {
            AnnotationSubscriber(own, limits=limits).subscriber.reactions.to_json()
            for limits in (None, FakeLimits(), ConsensusLimits(own))
        }

    (declaration,) = declared
    judged = "by the taker's role at the arrival and the places that the rule counts"
    assert f"BatchAssignmentHandler {judged}" in declaration
