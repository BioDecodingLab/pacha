"""Integration test of the reads behind the identification of an animal, over the real SQLite file.

The test writes the rows that the records of a merge, a proposal and an answer would derive, in
the file that the service reads, and checks what the queries of UC-48 read back from them.
"""

import json
import uuid
from pathlib import Path

from pacha.shared_kernel.enumerations import IndividualAnswerKind, IndividualState, Role
from pacha.shared_kernel.identifiers import IndividualId, MediaId
from tests.support.annotation import PartitionWorld
from tests.support.identification import left_and_right, marked_in_turn
from tests.support.identification_queries import IdentifyingScene

_AT = "2030-01-07T09:30:00.000000+00:00"


def _merge(world: PartitionWorld, kept: IndividualId, absorbed: IndividualId) -> None:
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO merge (id, merged_at, undone_at, kept, absorbed)"
            " VALUES (?, ?, NULL, ?, ?)",
            (str(uuid.uuid4()), _AT, str(kept), str(absorbed)),
        )


def test_a_merge_row_makes_the_absorbed_individual_merged_until_its_undoing_time_is_set(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        kept = scene.scene.individual("Bear 1")
        absorbed = scene.scene.individual("Bear 2")
        service, expert = world.service, scene.scene.expert

        _merge(world, kept, absorbed)
        merged = service.get_individual_status(expert, absorbed)
        with world.own.transaction() as connection:
            connection.execute("UPDATE merge SET undone_at = ?", (_AT,))
        undone = service.get_individual_status(expert, absorbed)

        assert (merged.state, merged.merged_into) == (IndividualState.MERGED, kept)
        assert (undone.state, undone.merged_into) == (IndividualState.CONFIRMED, None)


def test_her_answer_for_a_code_that_a_merge_absorbed_names_the_other_track_for_the_code_kept(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        kept = scene.scene.individual("Bear 1")
        absorbed = scene.scene.individual("Bear 2")
        scene.scene.answer(absorbed)
        _merge(world, kept, absorbed)

        found = world.service.get_track_answered_with_individual(
            scene.scene.expert, scene.scene.second_track, kept
        )

        assert found == scene.scene.track


def test_her_answer_for_the_code_kept_names_the_other_track_for_a_code_that_a_merge_absorbed(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        kept = scene.scene.individual("Bear 1")
        absorbed = scene.scene.individual("Bear 2")
        scene.scene.answer(kept)
        _merge(world, kept, absorbed)

        found = world.service.get_track_answered_with_individual(
            scene.scene.expert, scene.scene.second_track, absorbed
        )

        assert found == scene.scene.track


def test_the_views_that_a_proposal_picked_read_back_with_their_flanks_from_the_answer_rows(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentifyingScene.take(world)
        proposed = IndividualId(uuid.uuid4())
        views = tuple(sorted(scene.scene.views))
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO individual (id, code, description, confirmed, deleted_at, state,"
                " last_seen, sighting_count, species, version, record)"
                " VALUES (?, NULL, NULL, 0, NULL, 'Proposed', NULL, 0, ?, 1, ?)",
                (str(proposed), str(scene.scene.catalogue.species), str(uuid.uuid4())),
            )
        marks = marked_in_turn(views)
        scene.vote(
            scene.person("Ana", Role.EXPERT), proposed, role=Role.EXPERT, views=views, flanks=marks
        )
        scene.scene.answer(scene.scene.individual("Bear 1", flanks=left_and_right()))
        world.arrive(*world.outbox.appended[-1])
        with world.own.transaction() as connection:
            (stored,) = connection.execute(
                "SELECT picked_views FROM answer WHERE picked_views != '[]'"
            ).fetchone()

        outcome = world.service.get_individual_outcome(scene.scene.expert, scene.scene.track)

        assert sorted(json.loads(stored)) == sorted(str(each) for each in views)
        (earlier,) = outcome.earlier_answers
        assert earlier.answer.kind is IndividualAnswerKind.NEW_INDIVIDUAL
        assert earlier.answer.individual == proposed
        assert earlier.answer.views == {MediaId(uuid.UUID(each)) for each in json.loads(stored)}
        assert earlier.answer.flanks == marks
