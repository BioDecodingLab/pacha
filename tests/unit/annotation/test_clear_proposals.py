"""Tests of clear_proposals: which tracks leave her work and what stays recorded (UC-02 V6.1).

Her scene is the boxed one of tests/support/boxes.py: the animal she drew on three photos, and a
second animal that the detector found with a model's proposal.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ModelId, PersonId, TrackId
from tests.support.annotation import PartitionWorld
from tests.support.boxes import BoxScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[BoxScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield BoxScene.boxed(world)


def _clear(scene: BoxScene) -> None:
    scene.world.service.clear_proposals(scene.answers.holder, scene.answers.sequence)


def _ended(scene: BoxScene) -> set[str]:
    return {str(row[0]) for row in scene.world.rows("SELECT removed FROM removal_record")}


def _draw_new_animal(scene: BoxScene) -> TrackId:
    """Box a second animal of hers on the first photo, which starts a new track."""
    scene.place(None, scene.media[0])
    (track,) = [r.identifier for r in scene.world.outbox.appended[-1] if r.type == "Track"]
    return TrackId(track)


def _another_persons_box(scene: BoxScene, track: TrackId) -> None:
    """Give a track a box of another annotator, whose answer is current."""
    other, answer = PersonId(uuid.uuid4()), str(uuid.uuid4())
    (row,) = scene.world.rows("SELECT id FROM field_of_a_sequence WHERE track = ?", str(track))
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
            " VALUES (?, 'human', '2030-01-07T09:30:00.000000+00:00', NULL, NULL, ?, ?, NULL)",
            (answer, str(scene.answers.sequence), str(row[0])),
        )
        connection.execute(
            "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
            " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
            " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
            " assignment, accepted_from) VALUES (?, 'value', 0, NULL, NULL, 0, NULL, NULL, NULL, 0,"
            " 0, NULL, 0, 0, 0, 'Current', ?, '[]', ?, '[]')",
            (answer, str(other), str(scene.answers.assignment)),
        )
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', 'placed', NULL, NULL, ?, ?, ?)",
            (str(uuid.uuid4()), str(scene.media[0]), answer, str(track)),
        )


def test_clearing_ends_every_track_that_she_drew_and_keeps_the_detectors_and_the_proposals(
    scene: BoxScene,
) -> None:
    detected = scene.detected_track()
    second = _draw_new_animal(scene)
    scene.answers.give_row(scene.answers.listed, detected, scene.answers.sequence)
    proposal = scene.answers.propose(
        scene.answers.values[0], 0.9, ModelId(uuid.uuid4()), track=detected
    )

    _clear(scene)

    assert _ended(scene) >= {str(scene.answers.track), str(second)}
    assert str(detected) not in _ended(scene)
    assert scene.world.rows("SELECT id FROM proposal") == [(proposal,)]
    # A track's row stays with its number, so no later track takes it (I-11).
    tracks = scene.world.rows(
        "SELECT id FROM track WHERE sequence = ?", str(scene.answers.sequence)
    )
    assert {str(detected), str(second)} <= {str(row[0]) for row in tracks}


def test_clearing_ends_her_answers_on_the_tracks_that_it_ends(scene: BoxScene) -> None:
    scene.answers.record()
    answers = {
        str(row[0])
        for row in scene.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.track = ?",
            str(scene.answers.track),
        )
    }
    assert answers

    _clear(scene)

    assert answers <= _ended(scene)


def test_clearing_drops_her_unsaved_work_on_the_sequence(scene: BoxScene) -> None:
    _clear(scene)

    assert scene.world.work.cleared == [(scene.answers.holder, scene.answers.sequence)]


def test_a_track_that_holds_a_box_of_another_person_is_not_hers_and_stays(
    scene: BoxScene,
) -> None:
    shared = _draw_new_animal(scene)
    _another_persons_box(scene, shared)

    _clear(scene)

    assert str(shared) not in _ended(scene)
    assert str(scene.answers.track) in _ended(scene)


def test_clearing_twice_ends_nothing_more_but_still_drops_her_work(scene: BoxScene) -> None:
    _clear(scene)
    written = len(scene.world.outbox.appended)

    _clear(scene)

    assert len(scene.world.outbox.appended) == written
    assert len(scene.world.work.cleared) == 2  # One drop for each of the two calls.


def test_a_closed_assignment_refuses_the_clearing_and_leaves_her_work_alone(
    scene: BoxScene,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
            (str(scene.answers.assignment),),
        )
    written = len(scene.world.outbox.appended)

    with pytest.raises(AssignmentNoLongerOpen):
        _clear(scene)

    assert len(scene.world.outbox.appended) == written
    assert scene.world.work.cleared == []


def test_a_person_with_no_assignment_on_the_sequence_is_refused_as_unknown(
    scene: BoxScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.clear_proposals(PersonId(uuid.uuid4()), scene.answers.sequence)
