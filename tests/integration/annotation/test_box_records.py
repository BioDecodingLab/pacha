"""Integration tests of the box commands' records against the real SQLite file and record files."""

import datetime as dt
import json
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import FrameRef, TrackStretch
from pacha.shared_kernel.identifiers import AssignmentId, MediaId, RecordId, TrackId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import write_and_check
from tests.support.boxes import BoxScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


def test_the_records_of_a_new_animal_and_a_given_stretch_leave_in_a_file_that_checks(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = BoxScene.boxed(world)
        answers = scene.answers
        world.service.give_stretch(answers.holder, answers.sequence, scene.stretch(1, 2), None)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert {"Track", "FieldOfASequence", "Answer", "BoundingBox"} <= {
        record.type for record in checked.waiting
    }


def test_the_records_of_a_join_and_an_emptied_track_count_for_nothing_after_her_assignment_closed(
    tmp_path: Path,
) -> None:
    """A join passes her label and ends her answers; a give ends a drawn track (D-440, D-442).

    Their records leave this computer in one signed file and arrive after her assignment closed,
    so none of them counts (D-370).
    """
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = BoxScene.boxed(world)
        answers = scene.answers
        answers.record()
        clip = MediaId(uuid.uuid4())
        world.media.orders[answers.sequence] = (*scene.media, clip)
        first, emptied = (_animal_at(scene, clip, seconds) for seconds in (1, 2))
        world.arrive(*(record for act in world.outbox.appended for record in act))
        label = _visible_answers(world, answers.track)
        world.service.join_tracks(answers.holder, answers.sequence, first, answers.track)
        world.service.give_stretch(
            answers.holder, answers.sequence, _second_frame_of(emptied, clip), first
        )
        acts = {record.identifier for act in world.outbox.appended[-2:] for record in act}
        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")
        _hand_back(world, answers.assignment)

        world.arrive(*(record for record in checked.lines if record.identifier in acts))

        passed = [r for r in checked.lines if r.identifier in acts and r.type == "Answer"]
        kept = {str(row[0]) for row in world.rows("SELECT id FROM removal_record")}
        counted = world.rows(
            "SELECT counted FROM answer WHERE id IN (SELECT value FROM json_each(?))",
            json.dumps([str(r.identifier) for r in passed]),
        )
        assert checked.verdict is FileVerdict.ACCEPTED
        landed = [r for r in checked.lines if r.identifier in acts]
        assert {"Answer", "FieldOfASequence"} <= {r.type for r in landed}
        assert ("Track", str(emptied)) in {
            (r.body.get("removes"), r.body.get("removed")) for r in landed
        }
        assert counted == [(0,)] * len(passed)
        assert not kept & {str(identifier) for identifier in acts}
        assert _visible_answers(world, answers.track) == label
        assert scene.boxes_of(emptied)


def test_a_track_removal_that_names_a_detector_s_track_ends_nothing(tmp_path: Path) -> None:
    """The detector's tracks stay recorded, so only a drawn track ends (Q1 of clear_proposals).

    The removal copies the one that her give writes for an emptied drawn track, with the
    detector's track in its body, as another command may write it.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = BoxScene.boxed(world)
        answers = scene.answers
        clip = MediaId(uuid.uuid4())
        world.media.orders[answers.sequence] = (*scene.media, clip)
        detected = scene.detected_track()
        scene.place(detected, clip, dt.timedelta(seconds=2))
        drawn = _animal_at(scene, clip, 1)
        first = FrameRef(medium=clip, instant=dt.timedelta(seconds=1))
        stretch = TrackStretch(track=drawn, first=first, last=first)
        world.service.give_stretch(answers.holder, answers.sequence, stretch, None)
        (ended,) = [r for r in world.outbox.appended[-1] if r.body.get("removes") == "Track"]
        world.arrive(*(record for act in world.outbox.appended for record in act))
        copy = ended.model_copy(
            update={
                "identifier": RecordId(new_record_id(world.clock.now())),
                "body": {**ended.body, "removed": str(detected)},
            }
        )

        world.arrive(copy)

        assert not world.rows("SELECT 1 FROM removal_record WHERE removed = ?", str(detected))
        world.service.give_stretch(
            answers.holder, answers.sequence, _second_frame_of(detected, clip), None
        )
        assert not scene.boxes_of(detected)


def _second_frame_of(track: TrackId, clip: MediaId) -> TrackStretch:
    frame = FrameRef(medium=clip, instant=dt.timedelta(seconds=2))
    return TrackStretch(track=track, first=frame, last=frame)


def _hand_back(world: PartitionWorld, assignment: AssignmentId) -> None:
    # A closing task writes the state; until it exists the test writes it (UC-05).
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = 'Handed back' WHERE id = ?", (str(assignment),)
        )


def _animal_at(scene: BoxScene, clip: MediaId, seconds: int) -> TrackId:
    scene.place(None, clip, dt.timedelta(seconds=seconds))
    (track,) = [r.identifier for r in scene.world.outbox.appended[-1] if r.type == "Track"]
    return TrackId(track)


def _visible_answers(world: PartitionWorld, track: TrackId) -> list[str]:
    rows = world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.track = ?"
        " AND a.id NOT IN (SELECT removed FROM removal_record) ORDER BY a.id",
        str(track),
    )
    return [str(row[0]) for row in rows]
