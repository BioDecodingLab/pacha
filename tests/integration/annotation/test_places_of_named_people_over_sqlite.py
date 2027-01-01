"""The places of a batch when a coordinator names people or reassigns an assignment (UC-07).

The service counts the places again for each person of one act, and a reassignment counts them
without the answers that it discards, in the command and at the arrival alike (D-545, D-1091).
"""

import itertools
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation import errors
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    FieldReaders,
    FileState,
    HandBackReason,
    MembershipEnd,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, SequenceId, TrackId
from pacha.shared_kernel.records import Record
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.batch_places import (
    THREE_NAMES,
    add_animal,
    answered_by_three,
    ask_another_field,
    coordinator,
    three_people,
)
from tests.support.consensus import (
    FakeExperts,
    FoundedBatch,
    Voter,
    VoteScene,
    take_batch,
)
from tests.support.media_facts import MediaFacts
from tests.support.partition_data import end_membership
from tests.support.review_draw import open_animal
from tests.support.review_votes import seed_vote
from tests.support.take import Scene


@pytest.fixture
def batch(tmp_path: Path) -> Iterator[FoundedBatch]:
    """A batch of one sequence with one animal, whose places the consensus rule counts."""
    with PartitionWorld.open(tmp_path / "world", counts_places=True) as world:
        yield FoundedBatch.found(world)


def _naming(batch: FoundedBatch, people: list[PersonId]) -> set[BatchNaming]:
    named = frozenset(NamedPerson(person=person, time_limit=None) for person in people)
    return {BatchNaming(batch=batch.offer.batch, people=named)}


@pytest.fixture
def returning(batch: FoundedBatch) -> PersonId:
    """One of three people who disagreed on the type and left a batch that asks one more field.

    The type takes three more people, and so does the new field, which the returning person can
    still answer. Her identifier is the lowest, so an act that names several people reaches her
    first.
    """
    person = batch.world.people.give(PersonId(uuid.UUID(int=1)), Role.ANNOTATOR)
    voters = [take_batch(batch.world, batch.offer, person), batch.take(), batch.take()]
    batch.arrive_waiting()
    for voter, kind in zip(voters, THREE_NAMES, strict=True):
        batch.answer(voter, kind, "Camina")
        batch.world.service.hand_back_assignment(
            voter.person, voter.assignment, HandBackReason.NO_TIME, None
        )
    batch.arrive_waiting()
    ask_another_field(batch)
    return person


def test_an_act_that_names_several_people_counts_the_places_again_for_each(
    batch: FoundedBatch, returning: PersonId
) -> None:
    newcomers = [batch.world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR) for _ in range(3)]

    batch.world.service.assign_batch(
        coordinator(batch.world), _naming(batch, [returning, *newcomers])
    )

    # She has answered the type, so her place comes on top of the three that the type takes
    # (UC-07 E7, D-545).
    assert batch.world.rows("SELECT COUNT(*) FROM assignment WHERE state = 'Issued'") == [(4,)]


def test_the_list_of_refused_people_counts_the_places_again_for_each(
    batch: FoundedBatch, returning: PersonId
) -> None:
    newcomers = sorted(
        (batch.world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR) for _ in range(4)),
        key=str,
    )

    refused = batch.world.service.list_refused_people(
        coordinator(batch.world), _naming(batch, [returning, *newcomers]), None
    )

    assert [(each.person, each.reason) for each in refused] == [
        (newcomers[-1], RefusalReason.RULE_NEEDS_NO_MORE_PEOPLE)
    ]


def _only_she_answered(batch: FoundedBatch) -> Voter:
    replaced, *_ = three_people(batch)
    batch.answer(replaced, "Animal", "Camina")
    batch.arrive_waiting()
    return replaced


def _agree(batch: FoundedBatch, voters: list[Voter]) -> Voter:
    for voter in voters:
        batch.answer(voter, "Animal", "Camina")
    batch.arrive_waiting()
    return voters[0]


def _all_three_agreed(batch: FoundedBatch) -> Voter:
    return _agree(batch, three_people(batch))


def _the_batch_freed_the_sequence(batch: FoundedBatch) -> Voter:
    voters = three_people(batch)
    # A batch whose fields changed since its record frees each sequence that is complete.
    with batch.world.own.transaction() as connection:
        connection.execute("UPDATE annotation_batch SET recorded_fields = '[]'")
    return _agree(batch, voters)


def _its_animal_was_removed(batch: FoundedBatch) -> Voter:
    replaced = _all_three_agreed(batch)
    _remove_animal(batch, batch.track)
    return replaced


def _another_animal_is_complete(batch: FoundedBatch) -> Voter:
    replaced = _all_three_agreed(batch)
    _add_a_complete_animal(batch)
    return replaced


def _add_a_complete_animal(batch: FoundedBatch) -> None:
    """Add a second animal to the sequence, which three other annotators answered alike."""
    track = add_animal(batch.world, batch.sequence, (batch.kinds[0], batch.behaviours[0]))
    _agree_on(batch, track, people=3)
    _close_votes(batch, track)


def _a_field_was_not_created_yet(batch: FoundedBatch) -> Voter:
    replaced = _only_she_answered(batch)
    with batch.world.own.transaction() as connection:
        connection.execute(
            "DELETE FROM observation_field WHERE id = ?", (str(batch.behaviours[0]),)
        )
    return replaced


def _remove_animal(batch: FoundedBatch, track: TrackId) -> None:
    with batch.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), str(track), SEEDED_ARRIVAL),
        )


def _reassign_elsewhere(
    batch: FoundedBatch, replaced: Voter, newcomer: PersonId | None = None
) -> tuple[PersonId, list[Record]]:
    """Name a newcomer in place of a person, whose every answer the act discards."""
    world = batch.world
    if newcomer is None:
        newcomer = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    fields = {batch.kinds[0], batch.behaviours[0]}
    with world.outbox.held() as records:
        world.service.reassign_assignment(
            coordinator(world), replaced.assignment, newcomer, "she left", fields
        )
    return newcomer, sorted(records, key=lambda record: record.type)


_ANSWERED: Final = [
    pytest.param(_only_she_answered, id="only the person replaced answered"),
    pytest.param(_all_three_agreed, id="every field was Final"),
    pytest.param(_the_batch_freed_the_sequence, id="the batch had freed the sequence"),
    pytest.param(_its_animal_was_removed, id="the one animal of the sequence was removed"),
    pytest.param(_another_animal_is_complete, id="another animal of the sequence is complete"),
    pytest.param(_a_field_was_not_created_yet, id="the creation of a field has not arrived"),
]


@pytest.mark.parametrize("answered", _ANSWERED)
def test_a_person_takes_the_place_of_one_whose_answers_the_same_act_discards(
    batch: FoundedBatch, answered: Callable[[FoundedBatch], Voter]
) -> None:
    replaced = answered(batch)

    _, (take, _, _) = _reassign_elsewhere(batch, replaced)

    # The discard leaves each field one person short, and she covers the sequence (UC-07 V1.1).
    assert take.body["covered_sequences"] == [str(batch.sequence)]


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
@pytest.mark.parametrize("answered", _ANSWERED)
def test_the_place_of_the_person_named_counts_in_every_order_of_the_records_of_the_act(
    batch: FoundedBatch, answered: Callable[[FoundedBatch], Voter], order: tuple[int, ...]
) -> None:
    newcomer, records = _reassign_elsewhere(batch, answered(batch))

    batch.world.arrive(*(records[place] for place in order))

    # The records of one act sort by random identifiers, so the discard may come last (D-1091).
    assert batch.world.rows(
        "SELECT a.state, m.held FROM assignment a JOIN batch_assignment b ON b.id = a.id"
        " JOIN batch_membership m ON m.batch = b.batch WHERE a.holder = ?",
        str(newcomer),
    ) == [("Issued", 1)]


def _withdrawn(batch: FoundedBatch) -> None:
    batch.world.arrive(MediaFacts(batch.world).sequence(batch.sequence, withdrawn=True))


def _in_repair(batch: FoundedBatch) -> None:
    facts = MediaFacts(batch.world)
    medium = facts.medium_of(batch.sequence)
    batch.world.arrive(facts.medium(medium, batch.sequence, FileState.UNREADABLE))


def _moved_to_another_batch(batch: FoundedBatch) -> None:
    moved_out = MembershipEnd.MOVED_OUT_BY_A_COORDINATOR
    end_membership(batch.world, batch.offer.batch, batch.sequence, moved_out)
    asked = (batch.kinds[0], batch.behaviours[0])
    Scene(batch.world).annotation_batch(sequences=1, founded=asked, held=(batch.sequence,))
    _hold_a_complete_sequence(batch)


def _hold_a_complete_sequence(batch: FoundedBatch) -> TrackId:
    """Let the batch hold one more sequence with one animal, whose fields are all Final."""
    sequence = SequenceId(uuid.uuid4())
    track = add_animal(batch.world, sequence, (batch.kinds[0], batch.behaviours[0]))
    with batch.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO batch_membership (id, rank, period, held, freed_because, sequence, batch,"
            " freeing, arrived) SELECT ?, rank, period, 1, NULL, ?, batch, NULL, 1"
            " FROM batch_membership WHERE batch = ?",
            (str(uuid.uuid4()), str(sequence), str(batch.offer.batch)),
        )
    _close_votes(batch, track)
    return track


def _its_animal_gave_way_to_another(batch: FoundedBatch) -> None:
    """Remove the animal that the three answered, beside another one whose fields are Final."""
    _add_a_complete_animal(batch)
    _remove_animal(batch, batch.track)


def _close_votes(batch: FoundedBatch, track: TrackId) -> None:
    with batch.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Final' WHERE track = ?", (str(track),)
        )


def _agree_on(batch: FoundedBatch, track: TrackId, *, people: int) -> None:
    """Seed the answers of new annotators who all say that the animal of a track walks."""
    values = (
        (batch.kinds[0], batch.kinds[1]["Animal"]),
        (batch.behaviours[0], batch.behaviours[1]["Camina"]),
    )
    for field, value in values:
        ((row,),) = batch.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(field),
            str(track),
        )
        for _ in range(people):
            seed_vote(
                batch.world,
                PersonId(uuid.uuid4()),
                value,
                role=Role.ANNOTATOR,
                row=FieldOfASequenceId(uuid.UUID(str(row))),
            )


@pytest.mark.parametrize(
    ("answered", "change"),
    [
        pytest.param(_all_three_agreed, _withdrawn, id="Media withdrew its sequence (D-537)"),
        pytest.param(
            _the_batch_freed_the_sequence,
            _withdrawn,
            id="Media withdrew a sequence that the batch had freed as complete",
        ),
        pytest.param(
            _all_three_agreed,
            _in_repair,
            id="a medium of its sequence does not open (D-301, UC-02 E1.2)",
        ),
        pytest.param(
            _all_three_agreed,
            _moved_to_another_batch,
            id="a coordinator moved its sequence to another batch (UC-06 V8)",
        ),
        pytest.param(
            _all_three_agreed,
            _its_animal_gave_way_to_another,
            id="its animal was removed beside another whose fields are Final",
        ),
    ],
)
def test_a_discard_opens_no_field_that_leaves_no_work_in_the_batch(
    batch: FoundedBatch,
    answered: Callable[[FoundedBatch], Voter],
    change: Callable[[FoundedBatch], None],
) -> None:
    replaced = answered(batch)

    change(batch)

    # The discard takes the third answer from each field, but nobody would find it to answer.
    with pytest.raises(errors.PersonHasNothingLeftInBatch):
        _reassign_elsewhere(batch, replaced)


def _an_open_sequence_outside_the_batch(batch: FoundedBatch) -> None:
    add_animal(batch.world, SequenceId(uuid.uuid4()), (batch.kinds[0], batch.behaviours[0]))


def _only_her_flag_keeps_the_type_open(batch: FoundedBatch) -> Voter:
    doubtful, *others = three_people(batch)
    batch.flag(doubtful, "Camina")
    _agree_on(batch, batch.track, people=1)
    _agree(batch, others)
    return doubtful


def test_a_discard_that_leaves_every_field_final_leaves_nothing_for_another_person(
    batch: FoundedBatch,
) -> None:
    doubtful = _only_her_flag_keeps_the_type_open(batch)
    before = [state for state, _ in batch.states()]
    _an_open_sequence_outside_the_batch(batch)

    # Three other annotators agree, so her flag alone keeps the type open (UC-07 E6).
    with pytest.raises(errors.PersonHasNothingLeftInBatch):
        _reassign_elsewhere(batch, doubtful)

    assert before == ["Open", "Final"]


def test_a_sequence_that_lost_its_only_animal_is_work_for_the_person_named(
    batch: FoundedBatch,
) -> None:
    doubtful = _only_her_flag_keeps_the_type_open(batch)
    track = _hold_a_complete_sequence(batch)
    _agree_on(batch, track, people=3)
    _remove_animal(batch, track)

    _, records = _reassign_elsewhere(batch, doubtful)

    # No animal is left to hold an answer, so somebody answers the sequence again (D-269).
    assert [record.type for record in records] == ["BatchAssignment", "Discard", "Reassignment"]


def test_a_discard_opens_no_field_that_stays_final_because_no_expert_is_on_hand(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path, experts=FakeExperts(), counts_places=True) as world:
        batch = FoundedBatch.found(world)
        replaced, colleague, doubtful = three_people(batch)
        batch.flag(doubtful, "Camina")
        _agree_on(batch, batch.track, people=3)
        _agree(batch, [replaced, colleague])

        # Four annotators still agree without her, which closes a flagged field while no expert
        # can answer it (D-273).
        with pytest.raises(errors.PersonHasNothingLeftInBatch):
            _reassign_elsewhere(batch, replaced)


def _ask_a_species(world: PartitionWorld, *, sensitive: bool) -> VoteScene:
    """Cut a batch that asks nothing but a species, whose first value may be a sensitive one."""
    scene = VoteScene.found(world)
    scene.make_species(sensitive=sensitive)
    with world.own.transaction() as connection:
        connection.execute(
            "DELETE FROM annotation_batch_asked_fields WHERE observation_field = ?",
            (str(scene.answers.number),),
        )
    return scene


def _reassign_species(scene: VoteScene, replaced: Voter) -> list[str]:
    """Name a newcomer in place of a person whose species the act discards, and list the records."""
    world = scene.world
    newcomer = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    with world.outbox.held() as records:
        world.service.reassign_assignment(
            coordinator(world), replaced.assignment, newcomer, "she left", {scene.answers.listed}
        )
    return sorted(record.type for record in records)


def test_a_discard_that_sends_a_sensitive_species_to_the_experts_opens_it_to_no_annotator(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path, experts=experts, counts_places=True) as world:
        scene = _ask_a_species(world, sensitive=True)
        for voter in (scene.first, scene.annotator(), scene.annotator()):
            scene.answer(voter, count=None)
        scene.arrive_written()
        # The three close the species while no expert is on hand, and one joins later (D-273).
        experts.grant(Role.EXPERT, world.clock.now())

        # The two who still agree send it to the experts, who alone may answer it (D-944).
        with pytest.raises(errors.PersonHasNothingLeftInBatch):
            _reassign_species(scene, scene.first)


def test_a_sensitive_species_that_its_expert_answered_stays_open_to_annotators(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _ask_a_species(world, sensitive=True)
        sensitive, ordinary = scene.answers.values
        expert, replaced = scene.annotator(AssignmentKind.REVIEW), scene.annotator()
        for voter, species in (
            (scene.first, sensitive),
            (scene.annotator(), ordinary),
            (scene.annotator(), ordinary),
            (expert, sensitive),
            (replaced, sensitive),
        ):
            scene.answer(voter, species, count=None)
            scene.arrive_written()

        written = _reassign_species(scene, replaced)

    # The expert's answer ended the wait for the experts, and two annotators still name another
    # species, so the vote takes more annotators (D-741).
    assert written == ["BatchAssignment", "Discard", "Reassignment"]


def _four_annotators_and_an_expert_who_disagrees(scene: VoteScene) -> Voter:
    """Let the species become Final for four annotators and an expert open it, and give the last."""
    named, other = scene.answers.values
    annotators = [scene.first, *(scene.annotator() for _ in range(3))]
    expert = scene.annotator(AssignmentKind.REVIEW)
    for voter in annotators:
        scene.answer(voter, named, count=None)
    scene.answer(expert, other, count=None)
    scene.arrive_written()
    return annotators[-1]


def _name_a_newcomer(scene: VoteScene) -> list[str]:
    """Name a new annotator on the scene's batch, and list the records of the act."""
    world = scene.world
    newcomer = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    named = frozenset({NamedPerson(person=newcomer, time_limit=None)})
    with world.outbox.held() as records:
        world.service.assign_batch(
            coordinator(world), {BatchNaming(batch=scene.answers.offer.batch, people=named)}
        )
    return [record.type for record in records]


def test_an_expert_who_opens_a_final_field_leaves_an_annotator_nothing_in_the_batch(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _ask_a_species(world, sensitive=False)
        _four_annotators_and_an_expert_who_disagrees(scene)

        # The species waits for another expert or specialist, so the batch asks no annotator
        # (D-943).
        with pytest.raises(errors.PersonHasNothingLeftInBatch):
            _name_a_newcomer(scene)


def test_an_open_animal_beside_one_that_an_expert_opened_is_work_for_an_annotator(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _ask_a_species(world, sensitive=False)
        _four_annotators_and_an_expert_who_disagrees(scene)
        open_animal(scene)

        written = _name_a_newcomer(scene)

    assert written == ["BatchAssignment"]


def test_a_discard_opens_no_field_to_an_annotator_that_an_expert_took_out_of_final(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = _ask_a_species(world, sensitive=False)
        replaced = _four_annotators_and_an_expert_who_disagrees(scene)

        # Three annotators still make the species Final before the expert opens it (D-943).
        with pytest.raises(errors.PersonHasNothingLeftInBatch):
            _reassign_species(scene, replaced)


def test_a_person_who_may_not_see_a_field_that_a_discard_opens_is_refused(
    batch: FoundedBatch,
) -> None:
    replaced = _all_three_agreed(batch)
    with batch.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?",
            (FieldReaders.COORDINATORS_ONLY.value, str(batch.behaviours[0])),
        )
        # The restriction asks three agreeing answers, so the discard of one opens the field. By
        # default one is enough, and the field would stay Final (D-955).
        connection.execute(
            "INSERT INTO field_consensus_setting (id, agreeing_answers, consensus_rule,"
            " observation_field) SELECT ?, 3, id, ? FROM consensus_rule"
            " ORDER BY arrived_at DESC, arrived_record DESC LIMIT 1",
            (str(uuid.uuid4()), str(batch.behaviours[0])),
        )

    # The behaviour was Final, so it stopped nobody before the discard opened it (UC-07 E2).
    with pytest.raises(errors.PersonMayNotHoldBatch, match=str(batch.behaviours[0])):
        _reassign_elsewhere(batch, replaced)


def test_a_person_whose_answer_stands_on_every_field_that_a_discard_opens_is_refused(
    batch: FoundedBatch,
) -> None:
    replaced, finished, _ = answered_by_three(batch, "Animal", "Animal", "Animal", finish=False)
    batch.world.service.end_batch(finished.person, finished.assignment)
    batch.arrive_waiting()

    # The discard opens both fields, and she answered them already (UC-07 E6).
    with pytest.raises(errors.PersonHasNothingLeftInBatch):
        _reassign_elsewhere(batch, replaced, finished.person)
