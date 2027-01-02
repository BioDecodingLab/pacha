"""A coordinator's decision on late answers may join or part the tracks of one animal (CE-7, UC-37).

People box one animal apart, so each of them starts a track of her own, and the match joins the
tracks whose answers count. Each test runs over the real SQLite files of the computers, and the
first of them shows the coordinator her preview.
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest

from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.shared_kernel.dtos import FieldEffect, RuleEffect
from pacha.shared_kernel.enumerations import BoxChangeKind, FieldState, LateActsChoice, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    ObservationFieldId,
    PersonId,
    RecordId,
    TrackId,
)
from pacha.shared_kernel.records import Record, make_record, new_record_id
from tests.support.animals_apart import AnimalsApart, digests_of, new_person
from tests.support.annotation import KEY
from tests.support.discards import discard_record
from tests.support.rule_versions import COORDINATOR
from tests.support.take import Scene


def _count(scene: AnimalsApart, *answers: RecordId) -> Record:
    """Make a coordinator's decision that counts some answers, without landing it."""
    return make_record(
        scene.computers[0].clock,
        record_type=LATE_ACTS_DECISION,
        version=1,
        author=COORDINATOR,
        key=KEY,
        body={
            "records": [str(answer) for answer in answers],
            "choice": LateActsChoice.COUNT.value,
        },
    )


def _answers_of(scene: AnimalsApart, person: PersonId) -> list[RecordId]:
    rows = scene.computers[0].rows(
        "SELECT id FROM answer WHERE classified_by = ? ORDER BY id", str(person)
    )
    return [RecordId(uuid.UUID(str(answer))) for (answer,) in rows]


def _preview(scene: AnimalsApart, *answers: RecordId) -> RuleEffect:
    """Ask what a decision would change, some days after the last file arrived."""
    world = scene.computers[0]
    world.clock.advance(dt.timedelta(days=30))
    world.people.give(COORDINATOR, Role.COORDINATOR)
    return world.service.get_late_acts_effect(COORDINATOR, set(answers))


def _work_on_one_animal(
    scene: AnimalsApart,
    *behaviours: str,
    detected: TrackId | None = None,
    shares: tuple[float, ...] = (),
) -> list[TrackId]:
    """Let each person answer one animal, on the track that she draws for it.

    Her box opens an answer of its own, and her newest answer votes. A minute between the two
    therefore tells them apart once a decision counts both from one instant.

    Args:
        scene: The scene.
        behaviours: The behaviour that each person chooses.
        detected: A track of the detector that the first person keeps in place of drawing one.
        shares: How much of the whole box each person's box covers; all of it by default.

    Returns:
        The track of each person.
    """
    tracks: list[TrackId] = []
    for who, behaviour in enumerate(behaviours):
        kept = detected if who == 0 else None
        share = shares[who] if shares else 1.0
        tracks.append(scene.box(who, share) if kept is None else kept)
        scene.pass_a_minute()
        scene.answer(who, tracks[-1], behaviour)
        scene.pass_a_minute()
    # The detector's rows belong to no record, so no computer may replay (``exchange``).
    scene.exchange(in_order=detected is not None)
    return tracks


def _animals_and_states(scene: AnimalsApart) -> tuple[list[TrackId], list[str]]:
    return scene.animals(), scene.states()


def _fields(effects: tuple[FieldEffect, ...]) -> list[ObservationFieldId]:
    return sorted((each.field for each in effects), key=str)


@pytest.mark.parametrize("keeps_detected", [False, True], ids=["her own track", "the detector's"])
def test_counting_discarded_answers_again_joins_their_track_to_the_animal(
    tmp_path: Path, *, keeps_detected: bool
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        detected = scene.detect(0.9, 0.9) if keeps_detected else None
        tracks = _work_on_one_animal(scene, "Camina", "Camina", "Camina", detected=detected)
        joined = _animals_and_states(scene)
        discarded = _answers_of(scene, scene.voters[0].person)
        scene.land_everywhere(discard_record(scene.computers[0], COORDINATOR, *discarded))
        parted = _animals_and_states(scene)

        effect = _preview(scene, *discarded)
        after_the_preview = _animals_and_states(scene)
        scene.land_everywhere(_count(scene, *discarded))

        counted = _animals_and_states(scene)
        digests = digests_of(scene)
        asked = sorted((scene.batch.kinds[0], scene.batch.behaviours[0]), key=str)

    assert joined == counted == ([tracks[0]], [FieldState.FINAL.value] * 2)
    assert after_the_preview == parted
    assert parted[0] == sorted(tracks[:2])
    assert FieldState.FINAL.value not in parted[1]
    # The preview names the two fields of the one animal that the decision then leaves.
    assert (_fields(effect.becoming_final), effect.leaving_final) == (asked, ())
    # The three completed the sequence, so its batch let it go and waits for no answer on it.
    assert effect.sequences_done_changing == ()
    assert len(digests) == 1


def test_the_preview_tells_that_a_late_answer_moves_the_box_of_its_animal(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        _work_on_one_animal(scene, *["Camina"] * 4, shares=(1.0, 0.9, 0.8, 0.7))
        discarded = _answers_of(scene, scene.voters[0].person)
        scene.land_everywhere(discard_record(scene.computers[0], COORDINATOR, *discarded))
        without_hers = _heights(scene)

        effect = _preview(scene, *discarded)
        after_the_preview = _heights(scene)
        scene.land_everywhere(_count(scene, *discarded))

        with_hers = _heights(scene)
        # Her answers count from the decision on, so the second person's are the first to count.
        first_to_count = _answers_of(scene, scene.voters[1].person)

    # Her track arrived first, so the animal counts on it again, and its box still only moves: the
    # middle of 0.9, 0.8 and 0.7 gives way to the midpoint of 0.9 and 0.8.
    assert without_hers == after_the_preview == [pytest.approx(0.4 * 0.80)]
    assert with_hers == [pytest.approx(0.4 * 0.85)]
    (moved,) = effect.boxes_changing
    assert (moved.change, moved.frames) == (BoxChangeKind.MOVE, 1)
    assert moved.observation in first_to_count


def _heights(scene: AnimalsApart) -> list[float]:
    """Read the height of each box in force on the first computer."""
    rows = scene.computers[0].rows("SELECT box FROM box_in_force")
    return [float(json.loads(str(box))[3]) for (box,) in rows]


def test_the_preview_tells_that_a_final_field_opens_when_a_late_answer_joins_its_track(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        tracks = _work_on_one_animal(scene, "Come", "Camina", "Camina", "Camina")
        discarded = _answers_of(scene, scene.voters[0].person)
        scene.land_everywhere(discard_record(scene.computers[0], COORDINATOR, *discarded))
        final = scene.states().count(FieldState.FINAL.value)

        effect = _preview(scene, *discarded)
        scene.land_everywhere(_count(scene, *discarded))

        animals, states = _animals_and_states(scene)
        behaviour = scene.batch.behaviours[0]

    # Three people agree on their own track. Her track arrived first, so theirs joins it, and her
    # other behaviour takes the lead away. The observation type was Final and stays so.
    assert final == 2
    assert animals == [tracks[0]]
    assert sorted(states) == [FieldState.FINAL.value, FieldState.OPEN.value]
    assert (effect.becoming_final, _fields(effect.leaving_final)) == ((), [behaviour])


def test_a_take_that_leaves_out_a_counted_answer_joins_the_tracks_that_it_told_apart(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        detected = scene.detect(0.9, 0.9)
        tracks = _work_on_one_animal(scene, "Camina", "Camina", "Camina", detected=detected)
        joined = _animals_and_states(scene)
        take = Scene(scene.computers[0]).foreign_take(
            new_person(scene, Role.ANNOTATOR), scene.batch.offer
        )
        # The second person answers the detector's track too, in an assignment whose take has not
        # arrived, so nothing shows yet that the work is another person's (UC-10 E23).
        forged = _answer_on(scene, detected, AssignmentId(take.identifier))
        scene.land_everywhere(forged)

        effect = _preview(scene, forged.identifier)
        scene.land_everywhere(_count(scene, forged.identifier))
        told_apart = _animals_and_states(scene)
        scene.land_everywhere(take)

        joined_again = _animals_and_states(scene)
        digests = digests_of(scene)
        asked = sorted((scene.batch.kinds[0], scene.batch.behaviours[0]), key=str)

    assert joined == joined_again == ([detected], [FieldState.FINAL.value] * 2)
    assert told_apart[0] == sorted(tracks[:2])
    assert FieldState.FINAL.value not in told_apart[1]
    assert (effect.becoming_final, _fields(effect.leaving_final)) == ((), asked)
    assert len(digests) == 1


def _answer_on(scene: AnimalsApart, track: TrackId, assignment: AssignmentId) -> Record:
    """Make one more answer of the second person, to the observation type of another track."""
    (hers,) = [
        record
        for record in scene.computers[1].outbox.appended[-1]
        if record.type == "Answer" and record.body["field"] == str(scene.batch.kinds[0])
    ]
    named = {
        "track": str(track),
        "field_of_a_sequence": str(scene.field(track)),
        "assignment": str(assignment),
    }
    return hers.model_copy(
        update={
            "identifier": new_record_id(scene.computers[0].clock.now()),
            "body": {**hers.body, **named},
        }
    )
