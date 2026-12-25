"""Tests of the reads behind an animal's track, its guide and its individual pick (UC-02).

Each test takes an annotator's batch of one sequence with one track in a real SQLite file,
arranges the boxes, the species or the catalogue that the query reads and reads its result.
"""

# pylint: disable=duplicate-code  # Related bindings share the shape that the contracts call.

import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import BehaviourSpanView, PhotoUpload
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BoxKind,
    BoxOrigin,
    FileState,
    Flank,
    GuidePartName,
    Role,
    TrackKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    IndividualId,
    MediaId,
    ModelId,
    PersonId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.values import Interval
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, give_facts
from tests.support.catalogue import Catalogue, both_flanks
from tests.support.track_queries import her_listed_answer, seed_box


@contextmanager
def open_scene(folder: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(folder) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        yield scene


def _hers(scene: AnswerScene) -> str:
    scene.record()
    return her_listed_answer(scene)


def _boxes_of(scene: AnswerScene) -> list[BoxOrigin]:
    (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)
    return [each.origin for each in view.boxes]


def _answered_by_another(scene: AnswerScene, **changes: str) -> str:
    """Copy her recorded answer as a second annotator's answer and return the copy's identifier.

    Args:
        scene: The annotator's scene, where she answered.
        **changes: The columns of the copy's observation that differ from hers.

    Returns:
        The identifier of the other annotator's answer.
    """
    mine = her_listed_answer(scene)
    other = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        _copy_row(connection, "observation", mine, other, **changes)
        _copy_row(connection, "answer", mine, other, classified_by=str(uuid.uuid4()))
    return other


def test_a_track_shows_her_boxes_and_the_proposals_but_no_other_annotators(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
        seed_box(scene, BoxKind.DETECTED, observation=proposal)
        seed_box(scene, BoxKind.PLACED, observation=_hers(scene))
        seed_box(scene, BoxKind.PLACED, observation=_answered_by_another(scene))

        assert sorted(_boxes_of(scene)) == sorted(
            [BoxOrigin.PROPOSED_BY_DETECTOR, BoxOrigin.PLACED_BY_PERSON]
        )


def test_a_track_shows_its_boxes_in_the_order_of_their_instants(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        mine = _hers(scene)
        seed_box(scene, BoxKind.PLACED, observation=mine, instant=2_000_000)
        seed_box(scene, BoxKind.PLACED, observation=mine, instant=1_000_000)

        (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

        assert [each.instant for each in view.boxes] == [
            dt.timedelta(seconds=1),
            dt.timedelta(seconds=2),
        ]


def test_the_next_sequence_shows_the_boxes_of_a_track_in_the_order_of_their_instants(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        seed_box(scene, BoxKind.DETECTED, instant=2_000_000)
        seed_box(scene, BoxKind.DETECTED, instant=1_000_000)

        shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

        assert shown is not None
        (view,) = [each for each in shown.tracks if each.track == scene.track]
        # The two boxes that the scene gives the track lie in a photo, so they have no instant.
        in_a_clip = [each.instant for each in view.boxes if each.instant is not None]
        assert in_a_clip == [dt.timedelta(seconds=1), dt.timedelta(seconds=2)]


def test_a_blind_batch_hides_the_proposals_boxes_from_the_annotator(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
        seed_box(scene, BoxKind.DETECTED, observation=proposal)
        seed_box(scene, BoxKind.PLACED, observation=_hers(scene))
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE annotation_batch SET blind = 1")

        assert _boxes_of(scene) == [BoxOrigin.PLACED_BY_PERSON]


def test_a_plain_batch_shows_a_track_with_no_box_and_no_answer(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute("DELETE FROM bounding_box")

        shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

        assert shown is not None
        assert scene.track in [each.track for each in shown.tracks]


def test_a_box_that_a_removal_ended_shows_no_more(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        box = seed_box(scene, BoxKind.PLACED, observation=_hers(scene))
        before = _boxes_of(scene)
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), box)
            )

        assert (before, _boxes_of(scene)) == ([BoxOrigin.PLACED_BY_PERSON], [])


def test_a_track_names_the_individual_that_her_answer_gives_it(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        individual = catalogue.individual(catalogue.draft("T-07"))
        row = scene.row_of(scene.listed)
        scene.record()
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET named_individual = ? WHERE field_of_a_sequence = ?"
                " AND id IN (SELECT id FROM answer)",
                (str(individual), row),
            )

        other = catalogue.individual(catalogue.draft("T-08"))
        # The other annotator answered later and names another individual on the same track.
        _answered_by_another(
            scene, named_individual=str(other), classification_timestamp="2031-01-01"
        )

        (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

        assert view.individual == "T-07"
        assert view.observation_type is TrackKind.PERSON


def test_a_track_names_the_individual_of_her_latest_answer(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        first = catalogue.individual(catalogue.draft("T-07"))
        later = catalogue.individual(catalogue.draft("T-08"))
        scene.record()
        mine = her_listed_answer(scene)
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET named_individual = ? WHERE id = ?", (str(first), mine)
            )
            newer = str(uuid.uuid4())
            _copy_row(
                connection,
                "observation",
                mine,
                newer,
                named_individual=str(later),
                classification_timestamp="2031-01-01",
            )
            _copy_row(connection, "answer", mine, newer)

        (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

        assert view.individual == "T-08"


def _take_again(scene: AnswerScene, *, first: AssignmentState, later: AssignmentState) -> None:
    """Give her a later assignment on a second batch of the sequence, which is not blind.

    Args:
        scene: The annotator's scene, whose first batch holds the sequence and is made blind.
        first: The state of her first assignment, on the blind batch.
        later: The state of her later assignment, on the batch that is not blind.
    """
    ((assignment, batch),) = scene.world.rows(
        "SELECT a.id, b.batch FROM assignment a JOIN batch_assignment b ON b.id = a.id"
    )
    ((membership,),) = scene.world.rows("SELECT id FROM batch_membership")
    new_assignment, new_batch, new_membership = (str(uuid.uuid4()) for _ in range(3))
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE annotation_batch SET blind = 1")
        connection.execute("UPDATE assignment SET state = ?", (first.value,))
        _copy_row(connection, "batch", batch, new_batch)
        _copy_row(connection, "annotation_batch", batch, new_batch, blind="0")
        _copy_row(
            connection,
            "assignment",
            assignment,
            new_assignment,
            issued_at="2030-02-07T09:30:00.000000+00:00",
            state=later.value,
        )
        _copy_row(connection, "batch_assignment", assignment, new_assignment, batch=new_batch)
        _copy_row(connection, "batch_membership", membership, new_membership, batch=new_batch)


def test_her_latest_assignment_decides_whether_the_batch_is_blind_when_none_is_open(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
        seed_box(scene, BoxKind.DETECTED, observation=proposal)
        seed_box(scene, BoxKind.PLACED, observation=_hers(scene))
        # She handed back a blind batch and took the sequence again on a batch that is not blind.
        _take_again(scene, first=AssignmentState.HANDED_BACK, later=AssignmentState.COMPLETE)

        assert sorted(_boxes_of(scene)) == sorted(
            [BoxOrigin.PROPOSED_BY_DETECTOR, BoxOrigin.PLACED_BY_PERSON]
        )


def test_her_open_assignment_decides_whether_the_batch_is_blind_before_a_later_closed_one(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
        seed_box(scene, BoxKind.DETECTED, observation=proposal)
        seed_box(scene, BoxKind.PLACED, observation=_hers(scene))
        _take_again(scene, first=AssignmentState.BEING_WORKED, later=AssignmentState.COMPLETE)

        assert _boxes_of(scene) == [BoxOrigin.PLACED_BY_PERSON]


def test_a_blind_batch_hides_nothing_from_a_person_who_holds_no_assignment_on_it(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
        seed_box(scene, BoxKind.DETECTED, observation=proposal)
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE annotation_batch SET blind = 1")

        (view,) = scene.world.service.list_tracks(
            scene.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR), scene.sequence
        )

        assert [each.origin for each in view.boxes] == [BoxOrigin.PROPOSED_BY_DETECTOR]


def test_the_preview_plays_only_the_frames_where_the_detector_found_the_animal(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        seed_box(scene, BoxKind.DETECTED)
        seed_box(scene, BoxKind.DETECTED)
        seed_box(scene, BoxKind.PLACED)
        seed_box(scene, BoxKind.FILLED)
        with scene.world.own.transaction() as connection:
            (gone,) = connection.execute(
                "SELECT id FROM bounding_box WHERE kind = 'detected' LIMIT 1"
            ).fetchone()
            connection.execute(
                "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), gone)
            )

        preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

        assert [each.origin for each in preview.frames] == [BoxOrigin.PROPOSED_BY_DETECTOR]


def test_the_preview_plays_its_frames_in_the_order_of_their_instants(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        seed_box(scene, BoxKind.DETECTED, instant=2_000_000)
        seed_box(scene, BoxKind.DETECTED, instant=1_000_000)

        preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

        assert [each.instant for each in preview.frames] == [
            dt.timedelta(seconds=1),
            dt.timedelta(seconds=2),
        ]


def test_the_preview_of_a_track_of_another_sequence_is_refused(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        other = SequenceId(uuid.uuid4())

        with pytest.raises(UnknownIdentifierError):
            scene.world.service.get_animal_preview(scene.holder, other, scene.track)


def test_the_people_of_a_sequence_count_its_person_tracks_and_its_media_still_marked(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.add_track(kind="animal")
        scene.add_track(kind="person")
        with scene.world.own.transaction() as connection:
            for lifted, medium in ((0, scene.media[0]), (1, scene.media[1])):
                connection.execute(
                    "INSERT INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
                    " VALUES (?, ?, ?, NULL, NULL)",
                    (str(uuid.uuid4()), lifted, str(medium)),
                )

        people = scene.world.service.get_people_in_sequence(scene.holder, scene.sequence)

        assert people.people_count == 2
        assert people.media_not_public == (scene.media[0],)


def test_the_guide_shows_five_parts_until_she_closes_it_and_again_from_the_help(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        service = scene.world.service
        before = service.list_guide_parts(scene.holder, scene.assignment, from_help=False)
        service.close_guide(scene.holder)
        by_itself = service.list_guide_parts(scene.holder, scene.assignment, from_help=False)
        from_the_help = service.list_guide_parts(scene.holder, scene.assignment, from_help=True)
        # The help shows the guide and records nothing, so it stays closed (UC-02 V18.1).
        by_itself_later = service.list_guide_parts(scene.holder, scene.assignment, from_help=False)

        assert [each.part for each in before] == list(GuidePartName)
        assert by_itself == []
        assert from_the_help == before
        assert by_itself_later == []


def test_a_look_at_the_guide_from_the_help_does_not_close_it(tmp_path: Path) -> None:
    # She may open the help before her first sequence. The call records nothing, so the guide still
    # opens by itself afterwards (UC-02 V18.1).
    with open_scene(tmp_path) as scene:
        service = scene.world.service
        service.list_guide_parts(scene.holder, scene.assignment, from_help=True)

        by_itself = service.list_guide_parts(scene.holder, scene.assignment, from_help=False)

        assert [each.part for each in by_itself] == list(GuidePartName)


@pytest.mark.parametrize("from_help", [False, True])
def test_a_blind_batch_leaves_the_proposals_out_of_the_guide(
    tmp_path: Path, *, from_help: bool
) -> None:
    with open_scene(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE annotation_batch SET blind = 1")

        parts = scene.world.service.list_guide_parts(
            scene.holder, scene.assignment, from_help=from_help
        )

        assert GuidePartName.MODEL_PROPOSALS not in [each.part for each in parts]
        assert len(parts) == 4


def _identify(scene: AnswerScene, *, individually: bool = True) -> Catalogue:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'species' WHERE id = ?", (str(scene.listed),)
        )
    catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
    if not individually:
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE species SET identified_individually = 0")
    scene.record()
    return catalogue


_COPIED: Final = {
    "observation": "SELECT * FROM observation WHERE id = ?",
    "answer": "SELECT * FROM answer WHERE id = ?",
    "batch": "SELECT * FROM batch WHERE id = ?",
    "annotation_batch": "SELECT * FROM annotation_batch WHERE id = ?",
    "assignment": "SELECT * FROM assignment WHERE id = ?",
    "batch_assignment": "SELECT * FROM batch_assignment WHERE id = ?",
    "batch_membership": "SELECT * FROM batch_membership WHERE id = ?",
}


def _copy_row(
    connection: sqlite3.Connection, table: str, old: object, new: str, **changes: str
) -> None:
    """Copy the row of a table that has the identifier ``old`` under the identifier ``new``."""
    cursor = connection.execute(_COPIED[table], (old,))
    columns = [each[0] for each in cursor.description]
    values = {**dict(zip(columns, cursor.fetchone(), strict=True)), "id": new, **changes}
    marks = ", ".join("?" for _ in columns)
    # The table and its columns come from this module's own file, and the values travel as
    # parameters.
    names = ", ".join(columns)
    sql = f"INSERT INTO {table} ({names}) VALUES ({marks})"  # noqa: S608  # A table of this module.
    connection.execute(sql, [values[each] for each in columns])


def _seen(scene: AnswerScene, individual: IndividualId, *, station: bool, days: int) -> None:
    """Give the individual a sighting in a new sequence, at this station or another one."""
    sequence = SequenceId(uuid.uuid4())
    give_facts(scene.world, [sequence])
    facts = scene.world.reads.facts[sequence]
    mine = scene.world.reads.facts[scene.sequence]
    scene.world.reads.facts[sequence] = replace(
        facts,
        station=mine.station if station else facts.station,
        captured_at=mine.captured_at - dt.timedelta(days=days),
    )
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'drawn', ?, ?)",
            (str(uuid.uuid4()), str(sequence), str(individual)),
        )


def test_the_known_individuals_of_this_station_come_first_then_the_most_recent(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        far_old = catalogue.individual(catalogue.draft("T-01"))
        far_new = catalogue.individual(catalogue.draft("T-02"))
        here_old = catalogue.individual(catalogue.draft("T-03"))
        here_new = catalogue.individual(catalogue.draft("T-04"))
        _seen(scene, far_old, station=False, days=30)
        _seen(scene, far_new, station=False, days=2)
        _seen(scene, here_old, station=True, days=20)
        _seen(scene, here_new, station=True, days=5)

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [(each.code, each.seen_at_station) for each in found] == [
            ("T-04", True),
            ("T-03", True),
            ("T-02", False),
            ("T-01", False),
        ]


def test_two_individuals_of_the_same_standing_come_in_the_order_of_their_codes(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        # The catalogue saves T-02 a second before T-01, so T-02 has the lower identifier and
        # only the order of the codes can put T-01 first.
        catalogue.individual(catalogue.draft("T-02"))
        scene.world.clock.advance(dt.timedelta(seconds=1))
        catalogue.individual(catalogue.draft("T-01"))

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.code for each in found] == ["T-01", "T-02"]


def test_an_individual_that_nobody_saw_comes_after_those_that_someone_saw(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        # The code puts the unseen T-01 first, so only its date can put it last.
        catalogue.individual(catalogue.draft("T-01"))
        seen = catalogue.individual(catalogue.draft("T-02"))
        _seen(scene, seen, station=False, days=30)

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.code for each in found] == ["T-02", "T-01"]
        assert found[1].last_seen == dt.date.min


def test_an_individual_seen_at_this_station_and_at_another_counts_as_seen_here(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        both = catalogue.individual(catalogue.draft("T-01"))
        _seen(scene, both, station=False, days=30)
        _seen(scene, both, station=True, days=20)

        (card,) = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert card.seen_at_station


def test_a_species_that_the_organisation_does_not_tell_apart_has_no_individual_to_pick(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene, individually=False)
        catalogue.individual(catalogue.draft("T-01"))

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert found == []


def test_an_individual_without_an_answer_on_the_species_is_offered_to_nobody(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        catalogue.individual(catalogue.draft("T-01"))

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert found == []


def test_a_merged_individual_and_a_deleted_one_are_left_out_of_the_pick(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        kept = catalogue.individual(catalogue.draft("T-01"))
        merged = catalogue.individual(catalogue.draft("T-02"))
        deleted = catalogue.individual(catalogue.draft("T-03"))
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO merge (id, merged_at, undone_at, kept, absorbed)"
                " VALUES (?, '2030-01-01T00:00:00+00:00', NULL, ?, ?)",
                (str(uuid.uuid4()), str(kept), str(merged)),
            )
            connection.execute(
                "UPDATE individual SET deleted_at = '2030-01-02T00:00:00+00:00' WHERE id = ?",
                (str(deleted),),
            )

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.code for each in found] == ["T-01"]


def test_the_sightings_of_an_individual_list_the_media_of_each_sequence_with_its_file(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        individual = catalogue.individual(catalogue.draft("T-07", photos=both_flanks()))
        _seen(scene, individual, station=False, days=3)
        sighted = scene.world.rows(
            "SELECT sequence FROM track WHERE individual = ?", str(individual)
        )
        (sequence,) = (SequenceId(uuid.UUID(str(row[0]))) for row in sighted)
        scene.world.media.orders[sequence] = scene.media

        sightings = scene.world.service.list_individual_sightings(scene.holder, individual)

        assert [each.medium for each in sightings] == list(scene.media)
        assert {each.file_state for each in sightings} == {FileState.AVAILABLE}


def test_the_sightings_of_an_individual_that_the_catalogue_lacks_are_refused(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene, pytest.raises(UnknownIdentifierError):
        scene.world.service.list_individual_sightings(scene.holder, IndividualId(uuid.uuid4()))


def _answers_that_show_no_span(scene: AnswerScene, answer: str) -> list[str]:
    """Make the answers whose spans she never sees: another annotator's, her superseded and removed.

    Args:
        scene: The annotator's scene.
        answer: Her recorded answer, which the superseded and the removed one copy.

    Returns:
        The identifiers of the three answers.
    """
    other = _answered_by_another(scene)
    superseded, removed = str(uuid.uuid4()), str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        for copy, changes in ((superseded, {"state": "Superseded"}), (removed, {})):
            _copy_row(connection, "observation", answer, copy)
            _copy_row(connection, "answer", answer, copy, **changes)
        connection.execute(
            "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), removed)
        )
    return [other, superseded, removed]


def test_a_track_shows_the_behaviour_spans_of_her_answers_as_offsets_from_the_first_moment(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        answer = _hers(scene)
        first = scene.world.reads.facts[scene.sequence].captured_at
        hidden = _answers_that_show_no_span(scene, answer)
        with scene.world.own.transaction() as connection:
            # The later span has the smaller identifier, so only its start can order them.
            spans = [
                ("00000000-0000-4000-8000-000000000001", answer, scene.values[1], 5, 9),
                ("ffffffff-ffff-4fff-8fff-ffffffffffff", answer, scene.values[0], 0, 4),
                (str(uuid.uuid4()), str(uuid.uuid4()), scene.values[0], 1, 2),
                *((str(uuid.uuid4()), each, scene.values[0], 2, 3) for each in hidden),
            ]
            for identifier, observation, behaviour, begin, end in spans:
                span = Interval(
                    first + dt.timedelta(seconds=begin), first + dt.timedelta(seconds=end)
                )
                connection.execute(
                    "INSERT INTO behaviour_span (id, span, observation, value) VALUES (?, ?, ?, ?)",
                    (identifier, to_column(span), observation, str(behaviour)),
                )

        (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

        assert view.behaviour_spans == (
            BehaviourSpanView(
                behaviour=str(scene.values[0]),
                start=dt.timedelta(seconds=0),
                end=dt.timedelta(seconds=4),
            ),
            BehaviourSpanView(
                behaviour=str(scene.values[1]),
                start=dt.timedelta(seconds=5),
                end=dt.timedelta(seconds=9),
            ),
        )


def test_a_behaviour_span_without_an_end_ends_where_it_starts(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        answer = _hers(scene)
        first = scene.world.reads.facts[scene.sequence].captured_at
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO behaviour_span (id, span, observation, value) VALUES (?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    to_column(Interval(first + dt.timedelta(seconds=3), None)),
                    answer,
                    str(scene.values[0]),
                ),
            )

        (view,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

        assert view.behaviour_spans == (
            BehaviourSpanView(
                behaviour=str(scene.values[0]),
                start=dt.timedelta(seconds=3),
                end=dt.timedelta(seconds=3),
            ),
        )


def test_the_reference_photos_of_a_pick_come_best_first(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        individual = catalogue.individual(catalogue.draft("T-07", photos=both_flanks()))
        photos = catalogue.photos_of(individual)
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE reference_photo SET best = 0, added_at = '2030-01-01'")
            connection.execute(
                "UPDATE reference_photo SET best = 1, added_at = '2030-02-01' WHERE flank = 'right'"
            )
        scene.world.media.orders[SequenceId(uuid.uuid4())] = tuple(
            MediaId(uuid.UUID(photo[3])) for photo in photos
        )

        (card,) = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.flank.value for each in card.reference_photos] == ["right", "left"]


def test_her_latest_answer_on_the_species_decides_which_individuals_she_picks_from(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        catalogue.individual(catalogue.draft("T-07"))
        with scene.world.own.transaction() as connection:
            row = connection.execute(
                "SELECT a.id, o.field_of_a_sequence FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE o.field_of_a_sequence = ?",
                (scene.row_of(scene.listed),),
            ).fetchone()
            newer = str(uuid.uuid4())
            _copy_row(
                connection, "observation", row[0], newer, classification_timestamp="2031-01-01"
            )
            _copy_row(connection, "answer", row[0], newer)
            connection.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (newer, str(scene.values[1])),
            )

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        # The newer answer names a species with no individual, so no individual is offered.
        assert found == []


def test_a_track_that_a_removal_ended_is_no_sighting_of_the_individual(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        individual = catalogue.individual(catalogue.draft("T-07"))
        _seen(scene, individual, station=False, days=3)
        _seen(scene, individual, station=False, days=4)
        (ended, kept) = scene.world.rows(
            "SELECT id, sequence FROM track WHERE individual = ? ORDER BY rowid", str(individual)
        )
        still = MediaId(uuid.uuid4())
        scene.world.media.orders[SequenceId(uuid.UUID(str(ended[1])))] = scene.media
        scene.world.media.orders[SequenceId(uuid.UUID(str(kept[1])))] = (still,)
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO removal_record (id, removed) VALUES (?, ?)",
                (str(uuid.uuid4()), str(ended[0])),
            )

        sightings = scene.world.service.list_individual_sightings(scene.holder, individual)

        assert [each.medium for each in sightings] == [still]


def test_a_sequence_where_two_tracks_name_the_individual_lists_its_media_once(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        individual = catalogue.individual(catalogue.draft("T-07"))
        _seen(scene, individual, station=False, days=3)
        (row,) = scene.world.rows(
            "SELECT sequence FROM track WHERE individual = ?", str(individual)
        )
        sequence = SequenceId(uuid.UUID(str(row[0])))
        scene.world.media.orders[sequence] = scene.media
        # Two computers that name the individual on two tracks of one sequence before they
        # synchronise leave both tracks naming it (UC-02 V15.3).
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 2, 'animal', 'drawn', ?, ?)",
                (str(uuid.uuid4()), str(sequence), str(individual)),
            )

        sightings = scene.world.service.list_individual_sightings(scene.holder, individual)

        assert [each.medium for each in sightings] == list(scene.media)


def test_a_sighting_shows_the_state_that_media_gives_its_file(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        catalogue = Catalogue(scene.world, species=SpeciesId(scene.values[0]))
        individual = catalogue.individual(catalogue.draft("T-07"))
        _seen(scene, individual, station=False, days=3)
        (row,) = scene.world.rows(
            "SELECT sequence FROM track WHERE individual = ?", str(individual)
        )
        scene.world.media.orders[SequenceId(uuid.UUID(str(row[0])))] = scene.media
        scene.world.media.states[scene.media[0]] = FileState.LOST

        sightings = scene.world.service.list_individual_sightings(scene.holder, individual)

        assert [each.file_state for each in sightings] == [FileState.LOST, FileState.AVAILABLE]


def test_a_reference_photo_shows_the_state_that_media_gives_its_file(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        individual = catalogue.individual(catalogue.draft("T-07", photos=both_flanks()))
        photos = [MediaId(uuid.UUID(photo[3])) for photo in catalogue.photos_of(individual)]
        scene.world.media.orders[SequenceId(uuid.uuid4())] = tuple(photos)
        scene.world.media.states[photos[0]] = FileState.UNREADABLE

        (card,) = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert {each.medium: each.file_state for each in card.reference_photos} == {
            photos[0]: FileState.UNREADABLE,
            photos[1]: FileState.AVAILABLE,
        }


def test_a_discarded_answer_on_the_species_decides_no_individual_to_pick(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        catalogue.individual(catalogue.draft("T-07"))
        answers = scene.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(scene.holder)
        )
        before = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
                " VALUES ('discard', ?1, ?2, ?1)",
                ("2030-01-08T09:30:00.000000+00:00", "the card was mislabelled"),
            )
            connection.executemany(
                "INSERT INTO discard_discarded_answers (discard, answer) VALUES ('discard', ?)",
                [(str(each[0]),) for each in answers],
            )

        after = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert ([each.code for each in before], after) == (["T-07"], [])


def test_an_individual_whose_merge_was_undone_is_offered_again(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        kept = catalogue.individual(catalogue.draft("T-01"))
        absorbed = catalogue.individual(catalogue.draft("T-02"))
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO merge (id, merged_at, undone_at, kept, absorbed)"
                " VALUES (?, '2030-01-01T00:00:00+00:00', '2030-01-02T00:00:00+00:00', ?, ?)",
                (str(uuid.uuid4()), str(kept), str(absorbed)),
            )

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.code for each in found] == ["T-01", "T-02"]


def test_an_individual_was_last_seen_at_the_latest_of_its_sightings(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        scene.world.reads.facts.clear()
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        twice = catalogue.individual(catalogue.draft("T-01"))
        once = catalogue.individual(catalogue.draft("T-02"))
        _seen(scene, twice, station=False, days=30)
        _seen(scene, twice, station=False, days=2)
        _seen(scene, once, station=False, days=10)

        found = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [each.code for each in found] == ["T-01", "T-02"]
        filmed = scene.world.reads.facts[scene.sequence].captured_at
        assert [each.last_seen for each in found] == [
            (filmed - dt.timedelta(days=days)).date() for days in (2, 10)
        ]


def test_the_preview_of_a_track_that_a_give_or_a_join_ended_is_refused(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO removal_record (id, removed) VALUES (?, ?)",
                (str(uuid.uuid4()), str(scene.track)),
            )

        with pytest.raises(UnknownIdentifierError):
            scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)


def test_a_known_individual_gives_a_brought_photo_the_state_of_its_file(tmp_path: Path) -> None:
    with open_scene(tmp_path) as scene:
        give_facts(scene.world, scene.offer.sequences)
        catalogue = _identify(scene)
        photos = (PhotoUpload(file="left.jpg", flank=Flank.LEFT),)
        oso = catalogue.individual(catalogue.draft("T-01", photos=photos))
        # A brought photo lies in no sequence, so only Media's row of the medium tells its state.
        medium = catalogue.medium_of(oso, Flank.LEFT)
        scene.world.media.states[medium] = FileState.RETAINED

        (card,) = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert [photo.file_state for photo in card.reference_photos] == [FileState.RETAINED]
