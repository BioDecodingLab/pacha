"""Which boxes and answers decide the match of two tracks, and when (UC-37 main.1, UC-26 V3)."""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.annotation.box_records import BoundingBoxHandler
from pacha.annotation.held_boxes import HeldBoxes
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import Answer, BoxDeletion, FrameRef
from pacha.shared_kernel.enumerations import AnswerKind, DeletionReach
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import make_record
from tests.support.animals_apart import AnimalsApart, digests_of, land_escalation, sign_overlap
from tests.support.annotation import KEY
from tests.support.annotation_records import field_record
from tests.support.answers import blank_answer
from tests.support.bus import stamp_at

if TYPE_CHECKING:
    from pydantic import JsonValue


@pytest.mark.parametrize(("first", "later", "joins"), [(0.9, 0.3, False), (0.3, 0.9, True)])
def test_her_latest_box_decides_the_match_even_when_the_box_before_it_arrives_last(
    tmp_path: Path, *, first: float, later: float, joins: bool
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays = scene.box(0)
        scene.exchange()
        joined = scene.box(1, 0.2)
        scene.exchange()
        for share in (first, later):
            scene.pass_a_minute()
            scene.box(1, share, track=joined)

        for act in reversed(scene.withhold(1, 2)):
            scene.land(act)

        assert scene.animals() == ([stays] if joins else sorted((stays, joined)))
        assert len(digests_of(scene)) == 1


def _delete_first_photo(scene: AnimalsApart) -> None:
    (shown,) = scene.animals(1)
    frame = FrameRef(medium=scene.media[scene.sequences[0]][0], instant=None)
    scene.computers[1].service.delete_boxes(
        scene.voters[1].person,
        scene.sequences[0],
        BoxDeletion(reach=DeletionReach.ONE_FRAME, track=shown, from_frame=frame, stretch=None),
    )


def _redraw(scene: AnimalsApart) -> None:
    scene.box(1, 0.3, track=scene.animals(1)[0])


def _delete_the_animal(scene: AnimalsApart) -> None:
    scene.delete_animal(1, scene.animals(1)[0])


@pytest.mark.parametrize(
    "act",
    [_redraw, _delete_first_photo, _delete_the_animal],
    ids=["a box", "a removal of one box", "a removal of the animal"],
)
def test_a_record_that_waits_parts_no_tracks_when_another_persons_record_arrives(
    tmp_path: Path, act: Callable[[AnimalsApart], None]
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays, joined = scene.box(0), scene.box(1, 0.9)
        scene.box(1, track=joined, photo=1)
        scene.exchange()
        scene.pass_a_minute()

        act(scene)
        scene.answer(0, stays, "Camina")
        scene.land_act_of(0)
        while_it_waits = scene.computers[1].rows(
            "SELECT counts_on FROM removal_record WHERE removed = ? AND counts_on IS NOT NULL",
            str(joined),
        )
        scene.exchange()

        # Her box on the first photo was the one that matched. The second photo has only hers.
        assert while_it_waits == [(str(stays),)]
        assert scene.animals() == scene.animals(1) == sorted((stays, joined))
        assert len(digests_of(scene)) == 1


def test_an_answer_that_waits_moves_no_track_to_the_detectors_box_that_she_keeps(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        detected = scene.detect(0.95, 0.9)
        stays, joined = scene.box(0), scene.box(1, 0.8)
        scene.exchange(in_order=True)

        scene.answer(1, detected, "Corre")
        scene.answer(0, stays, "Camina")
        scene.land_act_of(0)
        while_it_waits = scene.animals(1)
        scene.exchange(in_order=True)

        # Her answer says that she saw two animals, and the detector's box is closer to S.
        assert while_it_waits == sorted((detected, stays))
        assert scene.animals() == scene.animals(1) == sorted((detected, joined))


def test_the_detectors_proposal_that_waits_matches_nobody(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        detected = scene.detect(0.9, 0.9)
        for computer in scene.computers:
            with computer.by_hand() as rows:
                rows.execute(
                    "UPDATE observation SET arrived_at = NULL WHERE id IN (SELECT id FROM proposal)"
                )
        scene.answer(0, detected, "Camina")
        drawn = scene.box(1)

        scene.exchange(in_order=True)

        assert scene.animals() == sorted((detected, drawn))


@pytest.mark.parametrize(
    ("then", "now", "answers_again", "joins"),
    [(0.2, 0.5, False, True), (0.5, 0.2, False, False), (0.2, 0.5, True, False)],
)
def test_the_threshold_at_her_last_answer_tells_which_detectors_box_she_kept(
    tmp_path: Path, *, then: float, now: float, answers_again: bool, joins: bool
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        drawn = scene.box(1)
        scene.exchange(in_order=True)
        # The detector's box comes after the first answer of the sequence, so only the moment of
        # her own answer tells which threshold her screen applied (UC-26 V3).
        proposed_at = to_column(stamp_at(scene.minute) + dt.timedelta(seconds=30))
        detected = scene.detect(0.9, 0.4)
        for computer in scene.computers:
            computer.models.threshold_changes = [(stamp_at(0), then)]
            with computer.by_hand() as rows:
                rows.execute(
                    "UPDATE observation SET arrived_at = ?1, classification_timestamp = ?1"
                    " WHERE id IN (SELECT id FROM proposal)",
                    (proposed_at,),
                )
        scene.answer(0, detected, "Camina")
        scene.exchange(in_order=True)
        changed_at = stamp_at(scene.minute) + dt.timedelta(seconds=30)
        for computer in scene.computers:
            computer.models.threshold_changes.append((changed_at, now))
        if answers_again:
            scene.pass_a_minute()
            scene.answer(0, detected, "Corre")
            scene.exchange(in_order=True)

        scene.answer(1, scene.animals(1)[0] if joins else drawn, "Camina")
        scene.exchange(in_order=True)

        assert scene.animals() == ([detected] if joins else sorted((detected, drawn)))


def test_her_removed_answer_no_longer_tells_two_animals_apart(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays = scene.box(0)
        scene.exchange()
        scene.answer(1, stays, "Camina")
        given = [each for each in scene.withhold(1)[0] if each.type in _OF_AN_ANSWER]
        scene.land(given)
        drawn = scene.box(1, 0.9)
        scene.exchange()
        apart = scene.animals()

        her = scene.voters[1].person
        world = scene.computers[1]
        for answer in (each for each in given if each.type == "Answer"):
            body: dict[str, JsonValue] = {"removed": str(answer.identifier), "removes": "Answer"}
            scene.land_everywhere(
                make_record(
                    world.clock,
                    record_type="RemovalRecord",
                    version=1,
                    author=her,
                    key=KEY,
                    body=body,
                )
            )

        assert apart == sorted((stays, drawn))
        assert scene.animals() == [stays]


_OF_AN_ANSWER = ("FieldOfASequence", "Answer", "BatchAssignment")


@pytest.mark.parametrize("answered_by", ["nobody", "her", "an expert"])
def test_a_field_that_only_the_match_made_leaves_the_track_when_the_tracks_part(
    tmp_path: Path, answered_by: str
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays, joined = scene.box(0), scene.box(1, 0.55)
        scene.answer(1, joined, "Camina")
        scene.exchange()
        behaviour = str(scene.field(stays, behaviour=True))
        if answered_by == "her":
            scene.answer(0, stays, "Corre")
        elif answered_by == "an expert":
            expert, _ = land_escalation(scene, scene.field(stays, behaviour=True))
            value = str(scene.batch.behaviours[1]["Corre"])
            answer = Answer(
                kind=AnswerKind.VALUE, value=value, rank=None, count=None, comment=None, tracks=()
            )
            service = scene.computers[0].service
            service.record_answer(expert, scene.field(stays, behaviour=True), answer)
        scene.exchange()
        arrived = "SELECT arrived_at IS NOT NULL FROM field_of_a_sequence WHERE id = ?"
        matched = scene.computers[0].rows(arrived, behaviour)

        sign_overlap(scene, 0.60)

        assert matched == [(1,)]
        assert scene.computers[0].rows(arrived, behaviour) == [(int(answered_by != "nobody"),)]
        assert len(digests_of(scene)) == 1


def test_an_answer_that_waits_does_not_tell_which_boxes_another_person_saw(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        detected = scene.detect(0.9, 0.4)
        changed_at = stamp_at(scene.minute) + dt.timedelta(seconds=30)
        for computer in scene.computers:
            computer.models.threshold_changes = [(stamp_at(0), 0.2), (changed_at, 0.5)]
        # The third person wrote her answer before the threshold changed, and it still waits. The
        # first answer that arrived came after the change, so its screen hid the detector's box.
        scene.answer(2, detected, "Camina")
        scene.answer(0, detected, "Camina")
        drawn = scene.box(1)
        for who in (0, 1):
            scene.land_act_of(who)

        assert scene.animals(2) == scene.animals(0) == sorted((detected, drawn))


def test_a_track_that_its_author_ended_takes_no_part_from_the_arrival_of_the_removal_on(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        stays, ended = scene.box(0), scene.box(1, 0.3)
        scene.exchange()
        # She ends her animal before she learns that a third person boxed it too.
        scene.box(2, 0.9, track=ended)
        scene.computers[1].service.clear_proposals(scene.voters[1].person, scene.sequences[0])
        scene.land_act_of(2)
        counts_on = "SELECT counts_on FROM removal_record WHERE removed = ?"
        while_it_waits = scene.computers[1].rows(
            counts_on + " AND counts_on IS NOT NULL", str(ended)
        )

        # The records of one act come in no fixed order, and the removal of the track may be last.
        (act,) = scene.withhold(1)
        for record in sorted(act, key=lambda each: each.body.get("removes") == "Track"):
            scene.land([record])

        assert while_it_waits == [(str(stays),)]
        assert scene.computers[0].rows(counts_on, str(ended)) == [(None,)]
        assert len(digests_of(scene)) == 1


def test_an_answer_on_the_whole_sequence_leaves_the_match_of_the_boxes_alone(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays, _ = scene.box(0), scene.box(1, 0.9)
        scene.exchange()
        sequence, kind = scene.sequences[0], scene.batch.kinds[0]
        # An answer on a track gives the body, since a blank would also end her boxes (D-241).
        given = next(each for each in scene.records() if each.type == "Answer")
        whole = {"track": None, "field_of_a_sequence": str(field_identifier(sequence, kind, None))}
        body = {**given.body, **whole}

        scene.land_everywhere(field_record(scene.computers[0], sequence, kind))
        scene.land_everywhere(
            given.model_copy(update={"identifier": RecordId(uuid.uuid4()), "body": body})
        )

        assert scene.animals(0) == [stays]


def test_her_blank_ends_her_boxes_until_she_answers_the_animal_again(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        track, sequence = scene.box(0), scene.sequences[0]
        computer, voter = scene.computers[0], scene.voters[0]
        held = HeldBoxes(computer.own.connection, None)
        scene.exchange()
        # No blank ends the box of this other person, whatever the first one saves.
        scene.box(1, track=track)
        read = []
        for blank in (False, True, False):
            if blank:
                computer.service.record_sequence_answers(
                    voter.person, voter.assignment, sequence, blank_answer(sequence)
                )
            else:
                scene.answer(0, track, next(iter(scene.batch.behaviours[1])))
            scene.exchange()
            read.append(
                tuple(
                    voter.person in of[track]
                    for of in (held.placed(sequence), held.answered(sequence))
                )
            )

        assert read == [(True, True), (False, False), (True, True)]


def test_two_animals_stay_apart_while_the_record_of_her_field_is_on_its_way(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays = scene.box(0)
        scene.exchange()
        scene.box(1, 0.3, track=stays)
        scene.exchange()
        drawn = scene.box(1, 0.9)
        (act,) = scene.withhold(1)

        shown = []
        for record in sorted(act, key=lambda each: each.type == "FieldOfASequence"):
            scene.land([record])
            shown.append(scene.animals())

        # Her box tells that she worked on both tracks, before her answer has a field.
        assert shown[-2:] == [sorted((stays, drawn))] * 2


def test_a_box_keeps_its_arrival_when_the_bus_hands_its_waiting_copy_again(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        scene.box(0)
        world = scene.computers[0]
        (box,) = [each for each in world.outbox.appended[-1] if each.type == "BoundingBox"]
        scene.exchange()
        arrived = "SELECT arrived_at FROM bounding_box"
        before = world.rows(arrived)

        with world.own.transaction():
            BoundingBoxHandler(world.own).handle(box, None)

        assert before == world.rows(arrived) != [(None,)]


def test_a_box_that_parts_the_tracks_judges_the_fields_of_both_again(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.9, 0.9))]
        for who, track in enumerate(tracks):
            scene.answer(who, track, "Camina")
        scene.exchange()
        joined = scene.states()

        scene.pass_a_minute()
        scene.box(2, 0.3, track=tracks[0])
        scene.exchange()

        # Two people are left on the animal, one on the other, and Final takes three.
        assert joined == ["Final"] * 2
        assert scene.animals() == sorted((tracks[0], tracks[2]))
        assert scene.states() == ["Open"] * 4
