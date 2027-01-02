"""Which boxes of the detector each screen leaves out under its threshold (UC-26 V3, D-965).

The tests hold the fake view of Models and datasets and seed the boxes that the detector's
proposals hold in Annotation's file. The threshold's history over the real file of Models is read
in ``tests/integration/annotation/test_model_view_reads.py``.
"""

import datetime as dt
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.annotation.consulting import MediumDescription
from pacha.annotation.shown_boxes import RememberedThresholds
from pacha.shared_kernel.enumerations import BoxKind, FileState, ReviewReason
from pacha.shared_kernel.identifiers import InferenceRunId, MediaId, ModelId, PersonId, TrackId
from pacha.shared_kernel.model_results import RunSettings
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, insert_proposal
from tests.support.consult_scene import ConsultScene
from tests.support.review_queries import ReviewQueue
from tests.support.track_queries import seed_box

_DETECTOR = ModelId(uuid.UUID(int=26))
_EARLY = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
_LATE = dt.datetime(2100, 1, 1, tzinfo=dt.UTC)
_LATER = dt.datetime(2200, 1, 1, tzinfo=dt.UTC)
_ARRIVES_LATE = "UPDATE observation SET arrived_at = '2101-01-01T00:00:00+00:00' "


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        yield scene


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world)


def _detected(
    scene: AnswerScene,
    score: float,
    *,
    detector: ModelId = _DETECTOR,
    medium: MediaId | None = None,
) -> str:
    proposal = scene.propose(scene.values[0], 0.8, detector)
    seed_box(scene, BoxKind.DETECTED, observation=proposal, score=score, medium=medium)
    return proposal


def _boxes_listed(scene: AnswerScene) -> int:
    tracks = scene.world.service.list_tracks(scene.holder, scene.sequence)
    return sum(len(track.boxes) for track in tracks)


@pytest.mark.parametrize(
    ("threshold", "score", "shown"),
    [
        (None, 0.2, 1),  # No expert set a threshold, so 0.2 rules, and a score at it shows.
        (None, 0.19, 0),
        (0.2, 0.17, 0),  # The example of UC-26 V3.
        (0.15, 0.17, 1),
    ],
)
def test_a_sequence_that_nobody_answered_shows_the_boxes_at_or_above_the_threshold(
    scene: AnswerScene, threshold: float | None, score: float, shown: int
) -> None:
    _detected(scene, score)
    scene.world.models.detector_threshold = threshold

    assert _boxes_listed(scene) == shown


def test_a_box_follows_the_threshold_of_its_own_detector(scene: AnswerScene) -> None:
    # An old and a new detector box one sequence (UC-33 main), each with its threshold (D-965).
    newer = ModelId(uuid.UUID(int=33))
    _detected(scene, 0.17, medium=scene.media[0])
    _detected(scene, 0.25, detector=newer, medium=scene.media[1])
    scene.world.models.detector_thresholds = {_DETECTOR: 0.15, newer: 0.3}

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

    assert [frame.medium for frame in preview.frames] == [scene.media[0]]


def test_an_animal_that_keeps_no_box_leaves_the_screen_with_its_proposals(
    scene: AnswerScene,
) -> None:
    # The scene draws a person's boxes on the track, which would keep the animal on screen.
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM bounding_box WHERE kind = 'drawn'")
    _detected(scene, 0.1)

    listed = scene.world.service.list_tracks(scene.holder, scene.sequence)
    following = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert following is not None
    assert (listed, following.tracks, following.proposals) == ([], (), ())


@pytest.mark.parametrize(
    "changes",
    [
        # A box that a model filled between two detections carries no detection of its own.
        "UPDATE bounding_box SET kind = 'filled' WHERE score = 0.1",
        "UPDATE bounding_box SET score = NULL WHERE score = 0.1",
    ],
)
def test_the_threshold_hides_only_a_detected_box_with_a_score(
    scene: AnswerScene, changes: str
) -> None:
    _detected(scene, 0.1)
    with scene.world.own.transaction() as connection:
        connection.execute(changes)

    assert _boxes_listed(scene) == 1


def test_an_animal_stays_while_it_keeps_a_box_or_never_had_one(scene: AnswerScene) -> None:
    _detected(scene, 0.1)
    _detected(scene, 0.9)
    unboxed = scene.add_track()

    listed = scene.world.service.list_tracks(scene.holder, scene.sequence)

    assert {track.track: len(track.boxes) for track in listed} == {scene.track: 1, unboxed: 0}


def test_an_animal_that_she_answered_stays_when_no_box_of_it_shows(scene: AnswerScene) -> None:
    scene.record()
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM bounding_box WHERE kind = 'drawn'")
        # A sequence counts as unanswered here, so the threshold in force rules.
        connection.execute("UPDATE answer SET counted = 0, not_counted_reason = 'refused'")
    _detected(scene, 0.1)

    (listed,) = scene.world.service.list_tracks(scene.holder, scene.sequence)

    assert listed.boxes == ()
    assert listed.field_answers


def test_a_removed_box_keeps_no_animal_on_the_screen(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM bounding_box WHERE kind = 'drawn'")
    _detected(scene, 0.1)
    removed = _detected(scene, 0.9)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed)"
            " SELECT 'removal', id FROM bounding_box WHERE observation = ?",
            (removed,),
        )

    assert scene.world.service.list_tracks(scene.holder, scene.sequence) == []


def test_a_blind_batch_leaves_out_an_animal_that_only_a_model_found(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM bounding_box WHERE kind = 'drawn'")
        connection.execute("UPDATE annotation_batch SET blind = 1")
    _detected(scene, 0.1)
    _detected(scene, 0.9)

    assert scene.world.service.list_tracks(scene.holder, scene.sequence) == []


def test_the_preview_leaves_out_a_box_under_the_threshold(scene: AnswerScene) -> None:
    _detected(scene, 0.1)

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

    assert preview.frames == ()


@pytest.mark.parametrize(
    ("at_her_answer", "set_later", "shown"),
    [(0.2, 0.15, 0), (0.15, 0.25, 1)],
)
def test_an_answered_sequence_keeps_the_boxes_of_its_first_answer(
    scene: AnswerScene, at_her_answer: float, set_later: float, shown: int
) -> None:
    _detected(scene, 0.17)
    scene.world.models.threshold_changes = [(_EARLY, at_her_answer), (_LATE, set_later)]

    scene.record()

    tracks = scene.world.service.list_tracks(scene.holder, scene.sequence)
    proposed = [box for track in tracks for box in track.boxes if box.origin.value != "drawn"]
    assert len(proposed) == shown


# The threshold falls from 0.2 to 0.15 in 2100 and rises to 0.25 in 2200, so a box of 0.17 shows
# only for a first answer between the two that held it.
@pytest.mark.parametrize(
    ("answers_moved", "shown"),
    [
        # Her answers arrived after the change, though she gave them before it.
        pytest.param("SELECT id FROM answer", 1, id="every answer arrived late"),
        # One of them arrived after the change, and the first one before it.
        pytest.param("SELECT id FROM answer LIMIT 1", 0, id="the first answer arrived before"),
        # One record file carried the run and the answers, so the sequence held the box then.
        pytest.param(
            "SELECT id FROM answer UNION SELECT id FROM proposal",
            1,
            id="the box arrived with the answers",
        ),
    ],
)
def test_the_first_answer_to_arrive_fixes_the_threshold(
    scene: AnswerScene, answers_moved: str, shown: int
) -> None:
    _detected(scene, 0.17)
    scene.world.models.threshold_changes = [(_EARLY, 0.2), (_LATE, 0.15), (_LATER, 0.25)]
    scene.record()
    with scene.world.own.transaction() as connection:
        connection.execute(_ARRIVES_LATE + f"WHERE id IN ({answers_moved})")

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

    assert len(preview.frames) == shown


@pytest.mark.parametrize(
    "makes_it_count_as_none",
    [
        "UPDATE answer SET counted = 0, not_counted_reason = 'assignment_closed'",
        "INSERT INTO discard_discarded_answers (discard, answer) SELECT 'discard', id FROM answer",
    ],
)
def test_an_answer_that_counts_as_none_keeps_no_threshold(
    scene: AnswerScene, makes_it_count_as_none: str
) -> None:
    _detected(scene, 0.17)
    scene.world.models.threshold_changes = [(_EARLY, 0.2), (_LATE, 0.15)]
    scene.record()
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
            " VALUES ('discard', ?1, 'mislabelled', ?1)",
            (_EARLY.isoformat(),),
        )
        connection.execute(makes_it_count_as_none)

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

    assert len(preview.frames) == 1


def test_a_box_that_she_placed_or_kept_shows_whatever_its_score(scene: AnswerScene) -> None:
    scene.record()
    (hers,) = scene.world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ?",
        scene.row_of(scene.listed),
    )[0]
    seed_box(scene, BoxKind.DETECTED, observation=str(hers), score=0.1)

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)

    assert len(preview.frames) == 1


# Who asked for the run that boxed the animal. A recompute reads at 0.1, and Models and datasets
# holds no settings for a run whose record has not arrived.
@pytest.mark.parametrize(
    ("asked_by", "kind", "score", "shown"),
    [
        ("her", "detected", 0.15, (1, 1)),
        # Another person's recompute stays hidden above the usual threshold too (UC-02 V16.2).
        ("another", "detected", 0.5, (0, 0)),
        ("another", "filled", 0.5, (0, 0)),
        # A usual run hides the box alone, since a person's boxes keep the animal on screen.
        ("nobody", "detected", 0.15, (0, 1)),
        ("unknown", "detected", 0.5, (1, 1)),
    ],
)
def test_a_recompute_shows_its_boxes_and_proposals_to_its_annotator_alone(
    scene: AnswerScene, asked_by: str, kind: str, score: float, shown: tuple[int, int]
) -> None:
    proposal = _detected(scene, score)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE bounding_box SET kind = ? WHERE observation = ?", (kind, proposal)
        )
    ((run,),) = scene.world.rows("SELECT inference_run FROM proposal WHERE id = ?", proposal)
    recompute = RunSettings(
        finished=True, usual_settings=False, started_by=scene.holder, detection_threshold=0.1
    )
    scene.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = {
        "her": recompute,
        "another": replace(recompute, started_by=PersonId(uuid.uuid4())),
        "nobody": replace(recompute, usual_settings=True, started_by=None),
        "unknown": None,
    }[asked_by]

    preview = scene.world.service.get_animal_preview(scene.holder, scene.sequence, scene.track)
    listed = _boxes_listed(scene)
    following = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert following is not None
    # The answering screen also shows the two boxes that the scene's person drew.
    answering = sum(len(track.boxes) for track in following.tracks) - 2
    boxes, proposals = shown
    assert (listed, answering, len(following.proposals)) == (boxes, boxes, proposals)
    # The preview plays the detector's boxes alone, so it never plays a filled one.
    assert len(preview.frames) == (boxes if kind == "detected" else 0)


def _draw_two_detected(queue: ReviewQueue, media: tuple[MediaId, MediaId]) -> None:
    proposal = insert_proposal(
        queue.world,
        queue.scene.sequence,
        str(queue.scene.field),
        (queue.scene.values[0], 0.8, _DETECTOR),
    )
    with queue.world.own.transaction() as connection:
        for medium, score in zip(media, (0.1, 0.77), strict=True):
            connection.execute(
                "UPDATE bounding_box SET kind = 'detected', score = ?, observation = ?"
                " WHERE medium = ?",
                (score, proposal, str(medium)),
            )


def _draw_a_faint_animal(queue: ReviewQueue) -> TrackId:
    animal = TrackId(uuid.uuid4())
    proposal = insert_proposal(
        queue.world,
        queue.scene.sequence,
        str(queue.scene.field),
        (queue.scene.values[0], 0.8, _DETECTOR),
    )
    with queue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 9, 'animal', 'detected', ?, NULL)",
            (str(animal), str(queue.scene.sequence)),
        )
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
            " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.05, NULL, ?, ?, ?)",
            (str(uuid.uuid4()), str(queue.scene.media[0]), proposal, str(animal)),
        )
    return animal


def test_the_review_and_the_blank_sweep_leave_out_a_box_under_the_threshold(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    queue.queue(scene.fields[0], ReviewReason.DISPUTED_BLANK)
    _draw_two_detected(queue, (scene.media[0], scene.media[1]))
    faint = _draw_a_faint_animal(queue)
    unboxed = TrackId(uuid.uuid4())
    with queue.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 10, 'animal', 'drawn', ?, NULL)",
            (str(unboxed), str(scene.sequence)),
        )

    under_review = queue.world.service.get_next_doubtful_field(
        scene.expert, None, local_media_only=False
    )
    swept = queue.world.service.get_next_blank(scene.expert)

    assert under_review is not None
    assert swept is not None
    assert [box.media for track in under_review.tracks for box in track.boxes] == [scene.media[1]]
    reviewed = {track.track for track in under_review.tracks}
    assert (faint in reviewed, unboxed in reviewed) == (False, True)
    assert [each.probability for each in swept.overridden_proposals] == [0.77]


# The rule would leave the flagged field's animal with no box: another person's recompute boxed it
# above the usual threshold, or a usual run boxed it under that threshold.
@pytest.mark.parametrize(
    ("score", "recomputed"),
    [
        pytest.param(0.77, True, id="another person's recompute"),
        pytest.param(0.15, False, id="under the threshold"),
    ],
)
def test_the_review_shows_the_boxes_of_an_animal_that_it_asks_about(
    queue: ReviewQueue, score: float, *, recomputed: bool
) -> None:
    scene = queue.scene
    proposal = insert_proposal(
        queue.world, scene.sequence, str(scene.field), (scene.values[0], 0.8, _DETECTOR)
    )
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE bounding_box SET score = ?, observation = ? WHERE track = ?",
            (score, proposal, str(scene.track)),
        )
    if recomputed:
        ((run,),) = queue.world.rows("SELECT inference_run FROM proposal WHERE id = ?", proposal)
        queue.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = RunSettings(
            finished=True, usual_settings=False, started_by=queue.flagger, detection_threshold=0.1
        )

    under_review = queue.world.service.get_next_doubtful_field(
        scene.expert, None, local_media_only=False
    )

    assert under_review is not None
    assert [each.animal for each in under_review.fields] == [scene.track]
    shown = [(each.track, [box.media for box in each.boxes]) for each in under_review.tracks]
    assert shown == [(scene.track, list(scene.media))]


def test_the_review_shows_every_animal_that_it_asks_about_with_its_own_boxes(
    queue: ReviewQueue,
) -> None:
    # Another person's recompute boxes two animals that each have a doubtful field (UC-16 main.2).
    # The hiding rule empties both, so keeping the animal of one field alone would lose the other.
    scene = queue.scene
    second_row = scene.add_animal()
    queue.queue(second_row, ReviewReason.ANSWERS_DISAGREE)
    ((animal,),) = queue.world.rows(
        "SELECT track FROM field_of_a_sequence WHERE id = ?", str(second_row)
    )
    second_track = TrackId(uuid.UUID(str(animal)))
    first_proposal, second_proposal = (
        insert_proposal(queue.world, scene.sequence, str(row), (scene.values[0], 0.8, _DETECTOR))
        for row in (scene.field, second_row)
    )
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE bounding_box SET observation = ? WHERE track = ?",
            (first_proposal, str(scene.track)),
        )
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
            " track) VALUES (?, '[0.5,0.5,0.2,0.2]', 'detected', 0.77, NULL, ?, ?, ?)",
            (str(uuid.uuid4()), str(scene.media[1]), second_proposal, str(second_track)),
        )
    recompute = RunSettings(
        finished=True, usual_settings=False, started_by=queue.flagger, detection_threshold=0.1
    )
    for (run,) in queue.world.rows("SELECT inference_run FROM proposal"):
        queue.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = recompute

    under_review = queue.world.service.get_next_doubtful_field(
        scene.expert, None, local_media_only=False
    )

    assert under_review is not None
    assert {each.animal for each in under_review.fields} == {scene.track, second_track}
    shown = {each.track: [box.media for box in each.boxes] for each in under_review.tracks}
    assert shown == {scene.track: list(scene.media), second_track: [scene.media[1]]}


def test_the_experts_own_recompute_shows_on_her_review_and_her_sweep(queue: ReviewQueue) -> None:
    # An expert who also annotates recomputed this sequence, so it shows to her (UC-02 V16.2).
    scene = queue.scene
    queue.queue(scene.fields[0], ReviewReason.DISPUTED_BLANK)
    faint = _draw_a_faint_animal(queue)
    ((run,),) = queue.world.rows("SELECT inference_run FROM proposal")
    queue.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = RunSettings(
        finished=True, usual_settings=False, started_by=scene.expert, detection_threshold=0.02
    )

    under_review = queue.world.service.get_next_doubtful_field(
        scene.expert, None, local_media_only=False
    )
    swept = queue.world.service.get_next_blank(scene.expert)

    assert under_review is not None
    assert swept is not None
    assert faint in {each.track for each in under_review.tracks}
    assert [each.probability for each in swept.overridden_proposals] == [0.9, 0.9, 0.05]


# An expert types the detector's threshold after the answer, and a run that comes later still boxes
# the animal (UC-33 main).
@pytest.mark.parametrize(("typed", "score", "shown"), [(0.15, 0.17, [0.17]), (0.25, 0.22, [])])
def test_a_box_of_a_run_after_the_first_answer_follows_the_threshold_in_force(
    queue: ReviewQueue, typed: float, score: float, shown: list[float]
) -> None:
    scene = queue.scene
    queue.queue(scene.fields[0], ReviewReason.DISPUTED_BLANK)
    queue.answer(row=scene.fields[1])
    proposal = insert_proposal(
        queue.world, scene.sequence, str(scene.field), (scene.values[0], 0.8, _DETECTOR)
    )
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation SET sequence = ? WHERE id IN (SELECT id FROM answer)",
            (str(scene.sequence),),
        )
        connection.execute(
            "UPDATE bounding_box SET kind = 'detected', score = ?, observation = ?"
            " WHERE medium = ?",
            (score, proposal, str(scene.media[0])),
        )
        connection.execute("DELETE FROM bounding_box WHERE medium = ?", (str(scene.media[1]),))
        connection.execute(_ARRIVES_LATE + "WHERE id = ?", (proposal,))
    queue.world.models.threshold_changes = [(_LATE, typed)]

    swept = queue.world.service.get_next_blank(scene.expert)

    assert swept is not None
    assert [each.probability for each in swept.overridden_proposals] == shown


@pytest.mark.parametrize(("recomputed_by_her", "shown"), [(False, 0), (True, 1)])
def test_the_view_of_a_sequence_shows_a_faint_box_of_the_coordinators_recompute_alone(
    tmp_path: Path, *, recomputed_by_her: bool, shown: int
) -> None:
    with ConsultScene.open(tmp_path) as scene:
        sequence = scene.sequences[0]
        medium, run = MediaId(uuid.uuid4()), InferenceRunId(uuid.uuid4())
        if recomputed_by_her:
            scene.world.models.runs[run] = RunSettings(
                finished=True,
                usual_settings=False,
                started_by=scene.coordinator,
                detection_threshold=0.05,
            )
        scene.world.consult.descriptions[sequence] = replace(
            scene.world.consult.descriptions[sequence],
            media=(MediumDescription(medium, FileState.AVAILABLE, is_night=False),),
        )
        track, proposal = str(uuid.uuid4()), str(uuid.uuid4())
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
                (track, str(sequence)),
            )
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'machine', ?, NULL, NULL, ?,"
                " (SELECT id FROM field_of_a_sequence LIMIT 1), NULL)",
                (proposal, _EARLY.isoformat(), str(sequence)),
            )
            connection.execute(
                "INSERT INTO proposal (id, classification_probability, model_category,"
                " proposed_by, inference_run) VALUES (?, 0.8, NULL, ?, ?)",
                (proposal, str(_DETECTOR), str(run)),
            )
            connection.execute(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.1, NULL, ?, ?, ?)",
                (str(uuid.uuid4()), str(medium), proposal, track),
            )

        view = scene.world.service.get_sequence_view(scene.coordinator, sequence)

    assert [(len(each.boxes), len(each.tracks)) for each in view.media] == [(shown, shown)]


class _CountedReads:
    """Counts the questions that reach the file of Models and datasets."""

    def __init__(self) -> None:
        self.asked: list[object] = []

    def run_settings(self, runs: Iterable[InferenceRunId]) -> dict[InferenceRunId, RunSettings]:
        self.asked.append(frozenset(runs))
        return {}

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        self.asked.append((detector, at))
        return 0.5


def test_one_query_over_many_sequences_asks_for_a_run_and_a_threshold_once() -> None:
    reads = _CountedReads()
    remembered = RememberedThresholds(reads)
    run, later = InferenceRunId(uuid.uuid4()), InferenceRunId(uuid.uuid4())

    for _ in range(3):
        assert remembered.run_settings([run]) == {}
        assert remembered.detection_threshold_at(_DETECTOR, None) == 0.5
    remembered.run_settings([run, later])
    remembered.detection_threshold_at(_DETECTOR, _LATE)

    assert reads.asked == [{run}, (_DETECTOR, None), {later}, (_DETECTOR, _LATE)]
