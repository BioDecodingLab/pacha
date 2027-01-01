"""The answers on an animal's individual while its species changes, over Annotation's file.

The scenarios of UC-48 E2 and E9 read one correction of the species. These tests read what the
scenarios leave out: every order of the answers, the acts that meet a stopped answer, and the code
that the rule gives a new individual.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.new_individuals import NewIndividuals
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldReaders,
    NotCountedReason,
    Role,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    IndividualId,
    ObservationId,
    PersonId,
    RecordId,
    SpeciesId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.bus import stamp_at
from tests.support.catalogue_scene import answered, final_field
from tests.support.consensus import FakeExperts
from tests.support.discards import discard_record
from tests.support.species_votes import SpeciesVotes
from tests.support.votes import START

_OTHER_SPECIES = NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value
_FIRST = RecordId(uuid.UUID(int=0))
# Whether an answer counts, why it does not, and whether the species stops it.
_COUNTS, _WAITS, _STOPPED = (1, None, 0), (0, None, 1), (0, _OTHER_SPECIES, 1)


@pytest.fixture(name="votes")
def _votes(tmp_path: Path) -> Iterator[SpeciesVotes]:
    with PartitionWorld.open(tmp_path / "world") as world:
        yield SpeciesVotes.take(world)


def _bear_agreed(votes: SpeciesVotes) -> SpeciesId:
    """Make the species Final on the bear with two experts, and give its identifier."""
    bear = votes.scene.catalogue.species
    votes.land(*(votes.species_answer(votes.expert(), bear) for _ in range(2)))
    return bear


def _marks(votes: SpeciesVotes, author: PersonId) -> list[tuple[object, ...]]:
    """Read whether her answers on the individual count, why not, and what the species does."""
    return votes.scene.world.rows(
        "SELECT a.counted, a.not_counted_reason, a.stopped_by_species FROM answer a"
        " JOIN observation o ON o.id = a.id WHERE a.classified_by = ?"
        " AND o.field_of_a_sequence = ? ORDER BY o.arrived_at",
        str(author),
        str(votes.scene.review.field),
    )


def _individual_state(votes: SpeciesVotes) -> object:
    row = str(votes.scene.review.field)
    return votes.scene.world.rows("SELECT state FROM field_of_a_sequence WHERE id = ?", row)[0][0]


def _told(votes: SpeciesVotes) -> list[tuple[int, list[str]]]:
    """Read whom each record's stop concerns, in the order of the arrivals."""
    order = {str(record.identifier): place for place, record in enumerate(votes.landed)}
    rows = votes.scene.world.rows(
        "SELECT record, species_open, authors FROM stopped_individual_answer"
    )
    return [
        (int(str(is_open)), json.loads(str(authors)))
        for _, is_open, authors in sorted(rows, key=lambda row: order[str(row[0])])
    ]


def _agree_on(votes: SpeciesVotes, species: SpeciesId, *, experts: int) -> None:
    votes.land(*(votes.species_answer(votes.expert(), species) for _ in range(experts)))


def test_a_discard_while_the_species_is_open_still_holds_once_it_is_final_again(
    votes: SpeciesVotes,
) -> None:
    bear, tapir = _bear_agreed(votes), votes.another_species()
    anna = votes.expert()
    # They take the batch now, since the reopened species leaves it nothing to ask another expert.
    for_tapir, for_bear = ([votes.expert() for _ in range(2)] for _ in range(2))
    answer = votes.individual_answer(anna, votes.scene.individual("Bear 1"))
    votes.land(answer)
    votes.land(*(votes.species_answer(each, tapir) for each in for_tapir))
    while_open = _marks(votes, anna)

    votes.land(discard_record(votes.scene.world, anna, answer.identifier))
    votes.land(*(votes.species_answer(each, bear) for each in for_bear))

    discarded = NotCountedReason.DISCARDED_BY_A_COORDINATOR.value
    assert while_open == [_WAITS]
    assert _marks(votes, anna) == [(0, discarded, None)]


def test_a_species_that_changes_twice_restores_the_answer_that_names_the_last_one(
    votes: SpeciesVotes,
) -> None:
    bear, puma = _bear_agreed(votes), votes.another_species()
    anna, carla = votes.expert(), votes.expert()
    # They take the batch before the individual is Final, which leaves nothing to take.
    for_puma, for_bear = ([votes.expert() for _ in range(count)] for count in (3, 3))
    votes.land(votes.individual_answer(anna, votes.scene.individual("Bear 1")))
    votes.land(votes.individual_answer(carla, None))

    votes.land(*(votes.species_answer(each, puma) for each in for_puma))
    as_puma = _marks(votes, anna), _marks(votes, carla)
    votes.land(*(votes.species_answer(each, bear) for each in for_bear))

    # «Not identifiable» names no individual of the bear, so it still answers for the puma.
    assert as_puma == ([(0, _OTHER_SPECIES, 1)], [(1, None, 0)])
    assert _marks(votes, anna) == [(1, None, 0)]
    # The puma stops both while the species is Open, then Anna's answer as another species'.
    both = sorted([str(anna), str(carla)])
    assert _told(votes)[:2] == [(1, both), (0, [str(anna)])]


def test_an_author_who_may_no_longer_see_the_individual_field_is_told_of_no_stop(
    tmp_path: Path,
) -> None:
    experts = FakeExperts()
    with PartitionWorld.open(tmp_path / "restricted", experts=experts) as world:
        votes = SpeciesVotes.take(world)
        _bear_agreed(votes)
        anna, carla, *for_puma = (votes.expert() for _ in range(4))
        votes.land(*(votes.individual_answer(each, None) for each in (anna, carla)))
        stamp = stamp_at(world.minutes)
        # Carla is still an expert, and Anna's role ended before the coordinators restricted the
        # field (D-955).
        experts.grants.append((carla, Role.EXPERT, START, ArrivalKey(START, _FIRST)))
        with world.by_hand() as rows:
            rows.execute(
                "INSERT INTO field_version (id, entity, record_type, number, supersedes, author,"
                " body, arrived_stamp, counts) SELECT ?, field, 'ObservationField', 2, NULL, ?,"
                " json_object('readers', ?), ?, 1 FROM field_of_a_sequence WHERE id = ?",
                (
                    str(uuid.uuid4()),
                    str(carla),
                    FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS.value,
                    to_column(stamp),
                    str(votes.scene.review.field),
                ),
            )

        puma = votes.another_species()
        votes.land(*(votes.species_answer(each, puma) for each in for_puma))

        # The species opens again and stops both answers, and only Carla may hear of it (UC-18).
        assert _marks(votes, anna) == _marks(votes, carla) == [_WAITS]
        assert _told(votes) == [(1, [str(carla)])]


def test_a_replay_forgets_whom_an_earlier_reading_of_the_records_stopped(
    votes: SpeciesVotes,
) -> None:
    earlier = str(uuid.uuid4())
    with votes.scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO stopped_individual_answer (record, field_of_a_sequence, species_open,"
            " authors) VALUES (?, ?, 1, '[]')",
            (earlier, str(votes.scene.review.field)),
        )

    bear = votes.scene.catalogue.species
    answers = [votes.species_answer(votes.expert(), bear) for _ in range(2)]
    # The first answer comes after the second one, so PACHA reads every record again (D-694).
    votes.scene.world.receive(answers, [1, 0])

    assert votes.scene.world.rows("SELECT record FROM stopped_individual_answer") == []


def test_an_answer_that_arrives_after_the_correction_never_counts_and_its_author_is_told(
    votes: SpeciesVotes,
) -> None:
    bear_1 = votes.scene.individual("Bear 1")
    _agree_on(votes, votes.another_species(), experts=2)
    anna = votes.expert()

    votes.land(votes.individual_answer(anna, bear_1))

    assert _marks(votes, anna) == [(0, _OTHER_SPECIES, 1)]
    assert _told(votes) == [(0, [str(anna)])]


def test_an_answer_that_arrives_while_the_species_is_open_waits_and_tells_nobody(
    votes: SpeciesVotes,
) -> None:
    _agree_on(votes, votes.scene.catalogue.species, experts=1)
    anna = votes.expert()

    votes.land(votes.individual_answer(anna, votes.scene.individual("Bear 1")))
    votes.land(votes.individual_answer(anna, votes.scene.individual("Bear 2")))

    assert _marks(votes, anna) == [(0, None, 1), (0, None, 1)]
    states = votes.scene.world.rows(
        "SELECT state FROM answer a JOIN observation o ON o.id = a.id WHERE classified_by = ?"
        " AND named_individual IS NOT NULL ORDER BY o.arrived_at",
        str(anna),
    )
    assert states == [("Superseded",), ("Current",)]
    assert _told(votes) == []


def test_an_answer_waits_for_the_species_although_another_field_of_its_animal_is_final(
    votes: SpeciesVotes,
) -> None:
    _agree_on(votes, votes.scene.catalogue.species, experts=1)
    scene, anna, value = votes.scene, votes.expert(), str(uuid.uuid4())
    final_field(scene.world, scene.track, scene.sequence, value, FieldKind.LIST_OF_VALUES)

    votes.land(votes.individual_answer(anna, scene.individual("Bear 1")))

    assert _marks(votes, anna) == [_WAITS]


def test_the_record_of_an_individual_that_follows_its_answer_tells_its_species(
    votes: SpeciesVotes,
) -> None:
    anna = votes.expert()
    proposed, creation = votes.proposal(anna)
    _agree_on(votes, votes.another_species(), experts=2)
    votes.land(votes.individual_answer(anna, proposed, votes.scene.views[:1]))
    before = _marks(votes, anna)

    votes.land(creation)

    assert before == [(1, None, 0)]
    assert _marks(votes, anna) == [(0, _OTHER_SPECIES, 1)]


def test_an_answer_that_she_replaced_counts_for_no_species_and_tells_her_nothing(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    puma, anna = votes.another_species(), votes.expert()
    for_puma = [votes.expert() for _ in range(3)]
    votes.land(votes.individual_answer(anna, votes.scene.individual("Bear 1")))
    puma_1 = _individual_of(votes, puma, "Puma 1")

    votes.land(votes.individual_answer(anna, puma_1))
    votes.land(*(votes.species_answer(each, puma) for each in for_puma))

    assert _marks(votes, anna) == [(0, _OTHER_SPECIES, 1), (1, None, 0)]
    # She hears once, when she named a puma on an animal that was Final as a bear.
    assert _told(votes) == [(0, [str(anna)])]


def test_an_answer_that_has_not_arrived_gets_no_mark_and_tells_her_nothing(
    votes: SpeciesVotes,
) -> None:
    bear_1, puma = votes.scene.individual("Bear 1"), votes.another_species()
    anna, for_puma = votes.expert(), [votes.expert() for _ in range(2)]
    votes.scene.world.outbox.append(votes.individual_answer(anna, bear_1))
    waiting = _marks(votes, anna)

    votes.land(*(votes.species_answer(each, puma) for each in for_puma))

    assert _marks(votes, anna) == waiting
    assert _told(votes) == []


def test_a_final_individual_that_waits_for_its_species_sends_no_notice_of_a_reopened_field(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    tapir = votes.another_species()
    anna, carla, *for_tapir = (votes.expert() for _ in range(4))
    bear_1 = votes.scene.individual("Bear 1")
    votes.land(*(votes.individual_answer(each, bear_1) for each in (anna, carla)))
    final = _individual_state(votes)

    votes.land(*(votes.species_answer(each, tapir) for each in for_tapir))

    assert (final, _individual_state(votes)) == ("Final", "Unannotated")
    assert _told(votes) == [(1, sorted([str(anna), str(carla)]))]
    reopened = votes.scene.world.rows("SELECT field_of_a_sequence FROM reopened_field")
    assert [row for (row,) in reopened if row == str(votes.scene.review.field)] == []


def _individual_of(votes: SpeciesVotes, species: SpeciesId, code: str) -> IndividualId:
    """Put an individual of another species in the catalogue, with its records landed."""
    catalogue = votes.scene.catalogue
    draft = catalogue.draft(code).model_copy(update={"species": species})
    individual = catalogue.individual(draft)
    votes.land(*votes.scene.world.outbox.appended[-1])
    return individual


def _propose(
    votes: SpeciesVotes,
    *,
    views: int = 1,
    species: SpeciesId | None = None,
    author: PersonId | None = None,
) -> IndividualId:
    author = author or votes.expert()
    proposed, creation = votes.proposal(author, species)
    answer = votes.individual_answer(author, proposed, votes.scene.views[:views])
    votes.land(creation, answer)
    return proposed


def _entry(votes: SpeciesVotes, individual: IndividualId) -> tuple[object, ...]:
    """Read an individual's code, its state and its number of reference photos."""
    ((code, state),) = votes.scene.world.rows(
        "SELECT code, state FROM individual WHERE id = ?", str(individual)
    )
    photos = votes.scene.world.rows(
        "SELECT medium FROM reference_photo WHERE individual = ?", str(individual)
    )
    return code, state, len(photos)


def _named_by_the_track(votes: SpeciesVotes) -> object:
    """Read the individual that the animal's track names, once its field is Final on one."""
    track = str(votes.scene.track)
    return votes.scene.world.rows("SELECT individual FROM track WHERE id = ?", track)[0][0]


def test_two_proposals_for_one_animal_give_the_first_the_next_code_and_both_their_views(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    votes.scene.individual("Bear 7")
    votes.land(*votes.scene.world.outbox.appended[-1])

    first, second = _propose(votes, views=1), _propose(votes, views=2)

    assert _entry(votes, first) == ("Bear 8", "Confirmed", 2)
    assert _entry(votes, second) == (None, "Proposed", 0)
    assert _named_by_the_track(votes) == str(first)


def test_a_proposal_of_another_species_that_came_first_takes_no_vote_from_the_animals_own(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    puma = _propose(votes, species=votes.another_species())

    bear, same_bear = _propose(votes), _propose(votes)

    assert _entry(votes, puma)[:2] == (None, "Proposed")
    assert _entry(votes, bear)[1] == "Confirmed"
    assert _entry(votes, same_bear)[1] == "Proposed"


def test_a_proposal_that_waits_on_her_computer_takes_no_vote_from_those_that_arrived(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    anna = votes.expert()
    waiting, creation = votes.proposal(anna)
    votes.scene.world.outbox.append(
        creation, votes.individual_answer(anna, waiting, votes.scene.views[:1])
    )

    first, _ = _propose(votes), _propose(votes)

    assert _named_by_the_track(votes) == str(first)


def test_a_voter_for_another_bear_gives_the_new_one_no_reference_photo(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    bear_1, carla = votes.scene.individual("Bear 1"), votes.expert()
    # They take the batch now, since a later take finds the field with enough answers.
    proposers = [votes.expert() for _ in range(3)]
    votes.land(votes.individual_answer(carla, bear_1, votes.scene.views[1:2]))

    first, *_ = [_propose(votes, author=each) for each in proposers]

    # Each proposal picked the first view, and Carla's pick shows the bear that she named.
    assert _entry(votes, first)[1:] == ("Confirmed", 1)


def test_an_individual_proposed_first_on_another_animal_is_no_new_proposal_here(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    carla = votes.expert()
    elsewhere, creation = votes.proposal(carla)
    votes.land(creation)
    answered(votes.scene.world, elsewhere)
    with votes.scene.world.by_hand() as rows:
        rows.execute(
            "UPDATE observation SET arrived_at = ? WHERE named_individual = ?",
            (to_column(START), str(elsewhere)),
        )

    _propose(votes)
    votes.land(votes.individual_answer(carla, elsewhere, votes.scene.views[:1]))

    # Two proposals of new bears agree, and a bear that another animal already has is another one.
    assert _individual_state(votes) == "Open"


def test_a_new_individual_that_is_seen_elsewhere_later_keeps_the_votes_of_this_animal(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    first = _propose(votes)
    answered(votes.scene.world, first)
    with votes.scene.world.by_hand() as rows:
        rows.execute(
            "UPDATE observation SET arrived_at = ? WHERE named_individual = ?"
            " AND field_of_a_sequence <> ?",
            (to_column(START + dt.timedelta(days=30)), str(first), str(votes.scene.review.field)),
        )

    _propose(votes)

    assert _individual_state(votes) == "Final"


def test_a_change_that_waits_here_touches_neither_the_code_nor_the_entry_that_the_rule_gives(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    first, rows = _propose(votes), votes.scene.world.rows
    creation = rows("SELECT id FROM catalogue_version WHERE entity = ?", str(first))
    with votes.scene.world.by_hand() as by_hand:
        # Every other computer gives the code without this change, which waits here (D-370).
        by_hand.execute(
            "INSERT INTO catalogue_version"
            " (id, entity, number, supersedes, body, arrived_stamp, counts, author)"
            " SELECT ?, entity, 2, id, json_set(body, '$.code', 'Bear 30'), NULL, counts, author"
            " FROM catalogue_version WHERE entity = ?",
            (str(uuid.uuid4()), str(first)),
        )

    _propose(votes)

    given = "SELECT supersedes FROM catalogue_version WHERE json_extract(body, '$.given_by_rule')"
    assert rows(given) == creation


@pytest.mark.parametrize(
    ("last", "of_the_bears", "expected"),
    [
        pytest.param("Puma 1", False, "Bear 8", id="a later code of another species"),
        pytest.param("MPC-3", True, "MPC-4", id="a later series of the same species"),
    ],
)
def test_the_code_of_a_new_individual_follows_the_last_code_of_its_species(
    votes: SpeciesVotes, last: str, *, of_the_bears: bool, expected: str
) -> None:
    bear = _bear_agreed(votes)
    _individual_of(votes, bear, "Bear 7")
    _individual_of(votes, bear if of_the_bears else votes.another_species(), last)

    first, _ = _propose(votes), _propose(votes)

    assert _entry(votes, first)[0] == expected


def test_a_field_was_final_before_an_answer_that_follows_two_agreeing_proposals(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    dana = votes.expert()
    _propose(votes)
    _propose(votes)
    answer = votes.individual_answer(dana, votes.scene.individual("Bear 30"))
    votes.land(answer)

    states = FieldStates(votes.scene.world.own.connection)

    assert states.final_before(votes.scene.review.field, ObservationId(answer.identifier))


def test_a_creation_that_lost_its_code_starts_no_series_for_its_species(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    _individual_of(votes, votes.another_species(), "Puma 1")
    votes.scene.individual("Bear 7")
    votes.land(*votes.scene.world.outbox.appended[-1])
    _, creation = votes.proposal(votes.expert())
    votes.land(creation.model_copy(update={"body": {**creation.body, "code": "Puma 1"}}))

    first, _ = _propose(votes), _propose(votes)

    assert _entry(votes, first)[0] == "Bear 8"


def test_the_first_code_of_a_species_skips_one_that_another_species_holds(
    votes: SpeciesVotes,
) -> None:
    ((name,),) = votes.scene.world.rows(
        "SELECT json_extract(name, '$.es') FROM field_value WHERE id = ?",
        str(_bear_agreed(votes)),
    )
    _individual_of(votes, votes.another_species(), f"{name} 1")

    first, _ = _propose(votes), _propose(votes)

    assert _entry(votes, first)[0] == f"{name} 2"


def test_a_creation_that_arrives_with_the_code_the_rule_gave_does_not_count(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    votes.scene.individual("Bear 7")
    votes.land(*votes.scene.world.outbox.appended[-1])
    rival = votes.scene.individual("Bear 8")
    creation = votes.scene.world.outbox.appended[-1]
    given_code = [_propose(votes), _propose(votes)][0]

    votes.land(*creation)

    assert _entry(votes, given_code)[0] == "Bear 8"
    assert votes.scene.world.rows("SELECT 1 FROM individual WHERE id = ?", str(rival)) == []


def test_a_creation_that_still_waits_here_loses_its_code_to_the_one_the_rule_gives(
    votes: SpeciesVotes,
) -> None:
    votes.scene.individual("Bear 7")
    votes.land(*votes.scene.world.outbox.appended[-1])
    rival = votes.scene.individual("Bear 8")
    proposed, creation = votes.proposal(votes.expert())
    votes.land(creation)

    with votes.scene.world.own.transaction() as connection:
        entering = NewIndividuals(connection)
        uncoded = entering.without_a_code([FieldValueId(proposed)])
        entering.enter(uncoded, [], ArrivalKey(votes.scene.world.clock.now(), creation.identifier))

    assert _entry(votes, proposed)[0] == "Bear 8"
    # Her own screen stops showing the code before her creation arrives (UC-49 E1).
    assert votes.scene.world.rows("SELECT 1 FROM individual WHERE id = ?", str(rival)) == []


def test_the_first_individual_of_a_species_takes_its_name_and_keeps_the_code_it_was_given(
    votes: SpeciesVotes,
) -> None:
    _bear_agreed(votes)
    # They take the batch now, since a later take finds every field Final.
    rivals = [votes.expert(), votes.expert()]
    first = _propose(votes)
    _propose(votes)
    puma = votes.another_species()

    votes.land(*(votes.species_answer(rival, puma) for rival in rivals))

    assert _individual_state(votes) != "Final"
    assert _entry(votes, first)[:2] == ("Oso andino 1", "Confirmed")


def _any_order(rivals: int) -> st.SearchStrategy[tuple[int, list[int]]]:
    return st.tuples(st.just(rivals), st.permutations(range(6 + rivals)))


def _seed_the_species_again(votes: SpeciesVotes) -> None:
    """Make the species Final by hand, as the scene seeds it before any record lands.

    The replay copies the seeded rows of the live file, so it must find them as the live file began.
    """
    with votes.scene.world.by_hand() as rows:
        rows.execute(
            "UPDATE field_of_a_sequence SET state = 'Final' WHERE field = ?",
            (str(votes.scene.species_field),),
        )


def _rival_answers(
    votes: SpeciesVotes, bear: SpeciesId, rivals: list[SpeciesId]
) -> tuple[list[PersonId], list[Record]]:
    """Make the answers on one animal, with none landed: on its individual and on its species.

    Args:
        votes: The scene.
        bear: The species that two experts name.
        rivals: The species that each other expert names.

    Returns:
        Who proposes a new bear, who names Bear 1 and who cannot identify it; then every record.
    """
    votes.scene.reopen_species(votes.scene.track)
    bear_1 = votes.scene.individual("Bear 1")
    votes.land(*votes.scene.world.outbox.appended[-1])
    authors = [votes.expert() for _ in range(3)]
    proposer, matcher, unsure = authors
    proposed, creation = votes.proposal(proposer)
    return authors, [
        creation,
        votes.individual_answer(proposer, proposed, votes.scene.views[:1]),
        votes.individual_answer(matcher, bear_1),
        votes.individual_answer(unsure, None),
        *(votes.species_answer(votes.expert(), species) for species in [bear, bear, *rivals]),
    ]


@settings(max_examples=8, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(drawn=st.integers(0, 4).flatmap(_any_order))
def test_every_order_of_the_answers_leaves_the_marks_of_the_last_species_and_a_replay_agrees(
    tmp_path_factory: pytest.TempPathFactory, drawn: tuple[int, list[int]]
) -> None:
    rivals, order = drawn
    folder = tmp_path_factory.mktemp("order")
    with PartitionWorld.open(folder / "live") as world:
        votes = SpeciesVotes.take(world)
        bear, puma = votes.scene.catalogue.species, votes.another_species()
        (proposer, matcher, unsure), answers = _rival_answers(votes, bear, [puma] * rivals)

        votes.land(*(answers[place] for place in order))

        final = world.rows(
            "SELECT v.field_value FROM field_of_a_sequence_final_values v"
            " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence WHERE f.field = ?",
            str(votes.scene.species_field),
        )
        # Two experts for the bear against none or one make it Final, two against two tie, and
        # three or four make the puma Final.
        assert final == ([(str(bear),)] if rivals < 2 else [(str(puma),)] if rivals > 2 else [])
        assert _marks(votes, matcher) == _marks(votes, proposer)
        assert _marks(votes, proposer) == [
            _COUNTS if rivals < 2 else _STOPPED if rivals > 2 else _WAITS
        ]
        assert _marks(votes, unsure) == [_WAITS if rivals == 2 else _COUNTS]
        live = database_digest(world.own.connection)
        _seed_the_species_again(votes)
        assert replayed_digest(folder / "replay", votes.landed, live=world) == live
