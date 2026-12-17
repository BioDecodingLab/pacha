"""Tests of the three commands that show the answers of a field on purpose (UC-52, UC-09 V3).

Each test builds a sequence that two annotators answered, through the real service, bus and
SQLite file (tests/support/shown_fields.py), and reads what the command wrote as records and what
the subscriber derived from them. The contract tests check each clause of the contracts; these
tests check the rules that the code decides beyond them.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.domain import ShownField
from pacha.shared_kernel.dtos import AgreementScope
from pacha.shared_kernel.enumerations import AssignmentKind, Role, TaxonRank
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Verdict
from tests.support.annotation import PartitionWorld
from tests.support.shown_fields import OPEN_SCOPE, ShownScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ShownScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield ShownScene.found(world)


@pytest.fixture
def answering(tmp_path: Path) -> Iterator[ShownScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield ShownScene.found(world, answering=True)


def test_each_field_she_opens_gets_one_shown_field_written_in_one_call(scene: ShownScene) -> None:
    before = len(scene.world.outbox.appended)

    scene.world.service.open_field_answers(
        scene.coordinator, {scene.listed_field, scene.count_field}
    )

    (act,) = scene.world.outbox.appended[before:]
    assert {record.type for record in act} == {ShownField.record_type}
    assert {record.author for record in act} == {scene.coordinator}
    assert {record.body["field_of_a_sequence"] for record in act} == {
        str(scene.listed_field),
        str(scene.count_field),
    }
    assert {record.body["sequence"] for record in act} == {str(scene.sequence)}
    assert {record.body["closes_answers"] for record in act} == {False}
    assert {record.time for record in act} == {scene.world.clock.now()}


def test_a_field_she_opened_before_gets_no_second_shown_field(scene: ShownScene) -> None:
    service = scene.world.service
    service.open_field_answers(scene.coordinator, {scene.listed_field})

    service.open_field_answers(scene.coordinator, {scene.listed_field, scene.count_field})
    written = len(scene.world.outbox.appended)
    service.open_field_answers(scene.coordinator, {scene.listed_field, scene.count_field})

    assert len(scene.world.outbox.appended) == written
    assert len(scene.written_shown()) == 2
    assert len(scene.shown_rows(scene.listed_field)) == 1


def test_one_unknown_field_refuses_the_whole_act_before_it_writes_anything(
    scene: ShownScene,
) -> None:
    before = len(scene.world.outbox.appended)
    unknown = FieldOfASequenceId(uuid.uuid4())

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.open_field_answers(scene.coordinator, {scene.listed_field, unknown})

    assert len(scene.world.outbox.appended) == before
    assert scene.shown_by(scene.listed_field) == set()


def test_each_coordinator_shows_a_field_for_herself(scene: ShownScene) -> None:
    other = scene.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

    scene.world.service.open_field_answers(scene.coordinator, {scene.listed_field})
    scene.world.service.open_field_answers(other, {scene.listed_field})

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator), str(other)}
    assert scene.shown_by(scene.count_field) == set()


def test_showing_the_sequence_shows_each_of_its_fields_and_marks_the_whole_sequence(
    scene: ShownScene,
) -> None:
    scene.world.service.open_sequence_answers(scene.coordinator, scene.sequence)

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}
    assert scene.shown_by(scene.count_field) == {str(scene.coordinator)}
    assert {record.body["closes_answers"] for record in scene.written_shown()} == {True}


def test_showing_the_sequence_skips_a_field_she_showed_before(scene: ShownScene) -> None:
    scene.world.service.open_field_answers(scene.coordinator, {scene.count_field})

    scene.world.service.open_sequence_answers(scene.coordinator, scene.sequence)

    assert len(scene.shown_rows(scene.count_field)) == 1
    assert [row[2] for row in scene.shown_rows(scene.listed_field)] == [1]
    assert [row[2] for row in scene.shown_rows(scene.count_field)] == [0]


def test_showing_the_sequence_again_writes_nothing(scene: ShownScene) -> None:
    scene.world.service.open_sequence_answers(scene.coordinator, scene.sequence)
    written = len(scene.world.outbox.appended)

    scene.world.service.open_sequence_answers(scene.coordinator, scene.sequence)

    assert len(scene.world.outbox.appended) == written


def test_showing_the_sequence_closes_her_answers_on_it_and_no_one_elses(
    answering: ShownScene,
) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])

    answering.world.service.open_sequence_answers(answering.coordinator, answering.sequence)

    assert answering.answer_flags(answering.votes.first) == [(0, 0), (0, 0)]
    assert answering.answer_flags(answering.second) == [(0, 0), (0, 0)]
    assert answering.answer_flags(answering.her) == [(1, 0), (1, 0)]


def test_showing_one_field_keeps_her_answers_open(answering: ShownScene) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])

    answering.world.service.open_field_answers(answering.coordinator, {answering.listed_field})

    assert answering.answer_flags(answering.her) == [(0, 0), (0, 0)]


def test_a_sequence_whose_fields_she_opened_one_by_one_closes_her_answers_on_it(
    answering: ShownScene,
) -> None:
    answering.answer_as_herself(answering.votes.answers.values[0])
    service = answering.world.service
    service.open_field_answers(answering.coordinator, {answering.listed_field})
    service.open_field_answers(answering.coordinator, {answering.count_field})
    written = len(answering.world.outbox.appended)

    service.open_sequence_answers(answering.coordinator, answering.sequence)

    assert len(answering.world.outbox.appended) == written
    assert answering.answer_flags(answering.her) == [(1, 0), (1, 0)]


def test_an_answer_she_gives_after_showing_a_field_is_not_blind_on_that_field_only(
    answering: ShownScene,
) -> None:
    answering.world.service.open_field_answers(answering.coordinator, {answering.listed_field})
    answering.world.clock.advance(dt.timedelta(minutes=1))

    answering.answer_as_herself(answering.votes.answers.values[0])

    marks = answering.world.rows(
        "SELECT o.field_of_a_sequence, a.not_blind FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ?",
        str(answering.coordinator),
    )
    assert {(row[0], row[1]) for row in marks} == {
        (str(answering.listed_field), 1),
        (str(answering.count_field), 0),
    }


def test_an_answer_given_at_the_moment_she_showed_the_field_is_still_blind(
    answering: ShownScene,
) -> None:
    answering.world.service.open_field_answers(answering.coordinator, {answering.listed_field})

    answering.answer_as_herself(answering.votes.answers.values[0])

    assert answering.answer_flags(answering.her) == [(0, 0), (0, 0)]


def test_a_field_where_people_disagree_is_shown_and_one_where_they_agree_is_not(
    scene: ShownScene,
) -> None:
    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)
    scene.world.service.open_field_disagreements(
        scene.coordinator, OPEN_SCOPE, scene.votes.answers.number, None
    )

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}
    assert scene.shown_by(scene.count_field) == set()
    assert {record.body["closes_answers"] for record in scene.written_shown()} == {False}


def test_a_field_where_people_agree_is_left_alone(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        agreeing = ShownScene.found(world, disagree=False)
        before = len(world.outbox.appended)

        world.service.open_field_disagreements(
            agreeing.coordinator, OPEN_SCOPE, agreeing.listed, None
        )

        assert len(world.outbox.appended) == before


def test_a_field_she_showed_before_is_left_out_of_the_disagreements(scene: ShownScene) -> None:
    scene.world.service.open_field_answers(scene.coordinator, {scene.listed_field})
    before = len(scene.world.outbox.appended)

    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)

    assert len(scene.world.outbox.appended) == before


def test_a_sequence_outside_the_scope_is_left_out(scene: ShownScene) -> None:
    elsewhere = AgreementScope(
        surveys=frozenset(),
        deployments=frozenset(),
        batches=frozenset(),
        people=frozenset({scene.coordinator}),
        period_start=None,
        period_end=None,
    )
    before = len(scene.world.outbox.appended)

    scene.world.service.open_field_disagreements(scene.coordinator, elsewhere, scene.listed, None)

    assert len(scene.world.outbox.appended) == before


def test_two_species_of_one_genus_agree_at_the_genus_and_differ_at_the_species(
    scene: ShownScene,
) -> None:
    scene.votes.make_species(sensitive=False)
    first, second = scene.votes.answers.values
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE species SET scientific_name = 'Leopardus tigrinus' WHERE id = ?", (str(first),)
        )
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, sensitive, identified_individually)"
            " VALUES (?, 'Leopardus wiedii', 'species', 0, 0)",
            (str(second),),
        )
    service = scene.world.service

    service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, TaxonRank.GENUS)
    at_genus = scene.shown_by(scene.listed_field)
    service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, TaxonRank.SPECIES)

    assert at_genus == set()
    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}


def _species_of_one_group(scene: ShownScene, rank: TaxonRank | None) -> None:
    # The two values of the list become species of two genera that join one taxonomic group. With
    # no rank, the group's row has not arrived yet, so the species name a group that has no row.
    scene.votes.make_species(sensitive=False)
    first, second = scene.votes.answers.values
    group = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        if rank is not None:
            connection.execute(
                "INSERT INTO taxonomic_group (id, name, rank, organisation) VALUES (?, ?, ?, ?)",
                (group, "Felidae", rank.value, str(uuid.uuid4())),
            )
        connection.execute(
            "UPDATE species SET scientific_name = 'Leopardus tigrinus', taxonomic_group = ?"
            " WHERE id = ?",
            (group, str(first)),
        )
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, sensitive, identified_individually,"
            " taxonomic_group) VALUES (?, 'Puma concolor', 'species', 0, 0, ?)",
            (str(second), group),
        )


def test_two_species_of_one_family_agree_at_the_family_and_differ_at_the_genus(
    scene: ShownScene,
) -> None:
    _species_of_one_group(scene, TaxonRank.FAMILY)
    service = scene.world.service

    service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, TaxonRank.FAMILY)
    at_family = scene.shown_by(scene.listed_field)
    service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, TaxonRank.GENUS)

    assert at_family == set()
    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}


@pytest.mark.parametrize("taxon_rank", [None, TaxonRank.GENUS, TaxonRank.FAMILY])
def test_a_species_whose_group_has_no_row_yet_stands_for_itself_at_every_rank(
    scene: ShownScene, taxon_rank: TaxonRank | None
) -> None:
    _species_of_one_group(scene, None)

    scene.world.service.open_field_disagreements(
        scene.coordinator, OPEN_SCOPE, scene.listed, taxon_rank
    )

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}


def test_a_group_of_another_rank_leaves_two_species_apart_at_the_family(
    scene: ShownScene,
) -> None:
    _species_of_one_group(scene, TaxonRank.ORDER)

    scene.world.service.open_field_disagreements(
        scene.coordinator, OPEN_SCOPE, scene.listed, TaxonRank.FAMILY
    )

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}


def test_only_the_field_that_she_chose_is_shown_when_another_field_disagrees_too(
    scene: ShownScene,
) -> None:
    late = scene.votes.annotator()
    scene.votes.answer(late, scene.votes.answers.values[0], count="3")
    scene.votes.arrive_written()

    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator)}
    assert scene.shown_by(scene.count_field) == set()


def test_a_field_that_another_coordinator_showed_is_still_shown_for_her(
    scene: ShownScene,
) -> None:
    other = scene.world.people.give(PersonId(uuid.uuid4()))
    scene.world.arrive(
        scene.shown_record(scene.listed_field, scene.world.clock.now(), author=other)
    )

    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)

    assert scene.shown_by(scene.listed_field) == {str(scene.coordinator), str(other)}


def test_an_answer_that_still_waits_takes_no_part_in_the_disagreement(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        agreeing = ShownScene.found(world, disagree=False)
        late = agreeing.votes.annotator()
        agreeing.votes.answer(late, agreeing.votes.answers.values[1])
        before = len(world.outbox.appended)

        world.service.open_field_disagreements(
            agreeing.coordinator, OPEN_SCOPE, agreeing.listed, None
        )

        assert len(world.outbox.appended) == before


def test_an_answer_of_a_review_batch_takes_no_part_in_the_disagreement(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        agreeing = ShownScene.found(world, disagree=False)
        reviewer = agreeing.votes.annotator(AssignmentKind.REVIEW)
        agreeing.votes.answer(reviewer, agreeing.votes.answers.values[1])
        agreeing.votes.arrive_written()

        world.service.open_field_disagreements(
            agreeing.coordinator, OPEN_SCOPE, agreeing.listed, None
        )

        assert agreeing.shown_by(agreeing.listed_field) == set()


def test_an_answer_that_did_not_count_takes_no_part_in_the_disagreement(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        agreeing = ShownScene.found(world, disagree=False)
        late = agreeing.votes.annotator()
        agreeing.votes.answer(late, agreeing.votes.answers.values[1])
        agreeing.votes.arrive_written(Verdict.NOT_COUNTED)

        world.service.open_field_disagreements(
            agreeing.coordinator, OPEN_SCOPE, agreeing.listed, None
        )

        assert agreeing.shown_by(agreeing.listed_field) == set()


def test_an_answer_that_a_newer_one_replaced_takes_no_part_in_the_disagreement(
    scene: ShownScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.votes.answer(scene.votes.first, scene.votes.answers.values[1])
    scene.votes.arrive_written()

    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)

    assert scene.shown_by(scene.listed_field) == set()


def test_a_field_of_an_ended_track_is_left_out_of_the_disagreements(scene: ShownScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, NULL)",
            (str(uuid.uuid4()), str(scene.votes.answers.track)),
        )
    before = len(scene.world.outbox.appended)

    scene.world.service.open_field_disagreements(scene.coordinator, OPEN_SCOPE, scene.listed, None)

    assert len(scene.world.outbox.appended) == before
