"""Integration tests of the wait of a correction that disagrees with a Final field (D-184, D-996).

The scenarios of UC-18 follow a field that reopens. These tests hold the field Final, so only the
wait of the correction calls another expert.
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.shared_kernel.dtos import Answer
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.correction_scenes import correction_scene
from tests.support.discards import discard_record
from tests.support.records import sample_record
from tests.support.review_votes import seed_vote

_ANSWERS_DISAGREE = ["answers disagree"]


def _final_as_adult(scene: CorrectionScene) -> None:
    """Give an animal's life stage, Final as adult from six annotators' 8.33 points."""
    row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
    scene.vote(row, 6, value="adult")
    scene.final(row)


def _answer_later(
    scene: CorrectionScene,
    name: str,
    role: Role,
    value: str | None = "adult",
    *,
    sent: bool = True,
) -> None:
    """Seed an answer that arrived after every record so far, or that waits, and judge again."""
    world, row = scene.queue.world, scene.field_of(None)
    given = None if value is None else scene.row_values[row][value]
    kind = AnswerKind.NOT_VISIBLE if value is None else AnswerKind.VALUE
    answer = seed_vote(world, scene.person(name, role), given, role=role, row=row, kind=kind)
    world.minutes += 1
    arrival = ArrivalKey(stamp_at(world.minutes), RecordId(uuid.UUID(answer)))
    with world.by_hand() as rows:
        rows.execute(
            "UPDATE observation SET arrived_at = ?, classification_timestamp = ? WHERE id = ?",
            (
                to_column(arrival.stamp) if sent else None,
                (arrival.stamp + dt.timedelta(days=1)).isoformat(),
                answer,
            ),
        )
    with world.own.transaction() as connection:
        states = FieldStates(connection, scene.experts)
        judgement = states.derive(row, arrival)
        assert judgement is not None
        ReviewQueue(connection).keep(row, judgement)
        CorrectionQueue(connection, scene.experts, states.judged_before).keep(
            {row: judgement}, arrival
        )


def test_a_count_that_stays_final_waits_for_an_expert_after_another_number(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.NUMBER, track=scene.animal())
        # Five annotators give 6.93 points, so an expert's 3.48 points leave a lead of 3.45.
        scene.vote(row, 5, number=3)
        scene.final(row)

        scene.correct("Greta", count=2)

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_an_experts_answer_from_before_the_correction_does_not_check_it(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        wilma = scene.person("Wilma", Role.EXPERT)
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        scene.vote(row, 3, value="adult")
        scene.vote(row, 1, value="adult", role=Role.EXPERT, person=wilma)
        scene.final(row)

        scene.correct("Greta", value="juvenile")

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_a_waiting_correction_moves_to_the_coordinators_list_with_the_last_other_expert(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        scene.vote(row, 6, value="adult")
        scene.final(row)
        scene.correct("Greta", value="juvenile")
        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)
        world, henrik = scene.queue.world, scene.people["Henrik"]
        left = sample_record(record_type="Person")
        scene.experts.removals[henrik] = ArrivalKey(
            stamp_at(world.minutes), RecordId(uuid.UUID(int=0))
        )

        world.arrive(left.model_copy(update={"body": {"person": str(henrik)}}))

        assert not scene.waiting()
        assert scene.outcome("Greta").waits_for_another_expert


@pytest.mark.parametrize(
    ("name", "role", "sent"),
    [
        ("Ingrid", Role.ANNOTATOR, True),
        ("Greta", Role.EXPERT, True),
        ("Henrik", Role.EXPERT, False),
    ],
    ids=["an annotator", "the corrector", "an expert whose record waits"],
)
def test_only_another_experts_arrived_answer_checks_a_correction(
    tmp_path: Path, name: str, role: Role, *, sent: bool
) -> None:
    with correction_scene(tmp_path) as scene:
        _final_as_adult(scene)
        scene.correct("Greta", value="juvenile")

        _answer_later(scene, name, role, sent=sent)

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_a_second_correction_waits_again_after_the_first_one_was_checked(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Selma", Role.EXPERT)
        _final_as_adult(scene)
        scene.correct("Greta", value="juvenile")
        _answer_later(scene, "Wilma", Role.EXPERT)
        assert not scene.waiting()

        _answer_later(scene, "Henrik", Role.EXPERT, "juvenile")

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_an_expert_who_finds_it_not_visible_disagrees_with_a_final_value(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        _final_as_adult(scene)

        _answer_later(scene, "Greta", Role.EXPERT, None)

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_an_experts_unknown_disagrees_with_a_field_final_as_not_visible(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        for number in range(6):
            ivo = scene.person(f"Annotator {number}", Role.ANNOTATOR)
            kind, world = AnswerKind.NOT_VISIBLE, scene.queue.world
            seed_vote(world, ivo, None, role=Role.ANNOTATOR, row=row, kind=kind)
        scene.settle(row)
        scene.final(row)

        unknown = Answer(
            kind=AnswerKind.UNKNOWN, value=None, rank=None, count=None, comment=None, tracks=()
        )
        scene.queue.world.service.record_answer(scene.people["Greta"], row, unknown)
        scene.queue.land()

        # Neither answer holds a value, so only their kinds differ.
        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_a_correction_waits_on_after_more_annotators_make_the_field_final_again(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        scene.correct("Greta", value="juvenile")
        assert (scene.state(), scene.waiting()) == (FieldState.OPEN, _ANSWERS_DISAGREE)

        _answer_later(scene, "Ingrid", Role.ANNOTATOR)
        _answer_later(scene, "Ivo", Role.ANNOTATOR)

        # The annotators outweigh her, and no other expert has checked her correction (D-996).
        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_a_correction_waits_on_after_a_coordinator_discards_an_answer_that_it_met(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        nadia, world = scene.person("Nadia", Role.COORDINATOR), scene.queue.world
        scene.life_stage(3)
        row = scene.field_of(None)
        ((discarded,), *_) = world.rows(
            "SELECT id FROM observation WHERE field_of_a_sequence = ?", str(row)
        )
        scene.correct("Greta", value="juvenile")
        readings = [_wait_of(scene)]

        world.arrive(discard_record(world, nadia, discarded))
        readings.append(_wait_of(scene))
        for name in ("Ingrid", "Ivo", "Selma"):
            _answer_later(scene, name, Role.ANNOTATOR)
        readings.append(_wait_of(scene))

        # The discarded answer counted when Greta corrected the field, which was Final then. No
        # other expert has seen her correction yet (D-184, D-996).
        assert readings == [
            (FieldState.OPEN, _ANSWERS_DISAGREE, True),
            (FieldState.OPEN, _ANSWERS_DISAGREE, True),
            (FieldState.FINAL, _ANSWERS_DISAGREE, True),
        ]


def test_an_answer_discarded_before_a_correction_made_nothing_final_for_it(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        nadia, world = scene.person("Nadia", Role.COORDINATOR), scene.queue.world
        scene.life_stage(3)
        row = scene.field_of(None)
        ((discarded,), *_) = world.rows(
            "SELECT id FROM observation WHERE field_of_a_sequence = ?", str(row)
        )
        scene.save("Greta", value="juvenile")

        # The field leaves Final before her correction arrives, so she corrects nothing.
        world.arrive(discard_record(world, nadia, discarded))
        scene.queue.land()

        assert _wait_of(scene) == (FieldState.OPEN, [], False)


def _wait_of(scene: CorrectionScene) -> tuple[FieldState, list[str], bool]:
    """Read the field's state, its waits and what Greta reads of the field that she met."""
    return scene.state(), scene.waiting(), scene.outcome("Greta").was_final_when_answered


def test_an_expert_who_agreed_calls_no_expert_once_a_new_rule_reopens_the_field(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        scene.correct("Greta", value="adult")
        # Henrik leaves, so a disagreement would put the field on the coordinators' list.
        scene.experts.removals[scene.people["Henrik"]] = ArrivalKey(
            stamp_at(scene.queue.world.minutes), RecordId(uuid.UUID(int=0))
        )
        with scene.queue.world.by_hand() as rows:
            rows.execute("UPDATE consensus_rule SET ordinary_target = 0.99999")

        _answer_later(scene, "Ingrid", Role.ANNOTATOR, "juvenile")

        assert (scene.state(), scene.waiting()) == (FieldState.OPEN, [])
        assert not scene.outcome("Greta").waits_for_another_expert


def test_a_correction_that_leaves_out_one_of_the_final_values_disagrees(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.LIST_OF_VALUES, "eating", "walking", track=scene.animal())
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET several_values = 1 WHERE id ="
                " (SELECT field FROM field_of_a_sequence WHERE id = ?)",
                (str(row),),
            )
        scene.vote(row, 6, value="eating")
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO observation_values (observation, field_value)"
                " SELECT id, ? FROM observation WHERE field_of_a_sequence = ?",
                (str(scene.row_values[row]["walking"]), str(row)),
            )
        scene.settle(row)
        scene.final(row)

        scene.correct("Greta", value="eating")

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, _ANSWERS_DISAGREE)


def test_a_specialists_later_answer_checks_a_correction(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        _final_as_adult(scene)
        scene.correct("Greta", value="juvenile")

        _answer_later(scene, "Ulla", Role.SPECIALIST)

        assert (scene.state(), scene.waiting()) == (FieldState.FINAL, [])


def test_a_wait_counts_from_the_correction_and_not_from_the_expert_who_came_later(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        henrik, world = scene.people["Henrik"], scene.queue.world
        scene.experts.removals[henrik] = ArrivalKey(stamp_at(0), RecordId(uuid.UUID(int=0)))
        _final_as_adult(scene)
        scene.correct("Greta", value="juvenile")
        assert not scene.waiting()

        # Henrik holds the role again, and the arrival that says so judges the waiting fields.
        del scene.experts.removals[henrik]
        world.arrive(
            sample_record(record_type="Person").model_copy(update={"body": {"person": str(henrik)}})
        )

        ((entered,),) = world.rows(
            "SELECT entered_queue_at FROM review_queue_entry"
            " WHERE waiting = 1 AND field_of_a_sequence = ?",
            str(scene.field_of(None)),
        )
        ((corrected,),) = world.rows(
            "SELECT o.arrived_at FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE a.classified_by = ?",
            str(scene.people["Greta"]),
        )
        assert dt.datetime.fromisoformat(str(entered)) == dt.datetime.fromisoformat(str(corrected))


def test_a_correction_that_waits_to_be_sent_asks_no_expert(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        _final_as_adult(scene)

        _answer_later(scene, "Greta", Role.EXPERT, "juvenile", sent=False)

        assert not scene.waiting()


def test_a_correction_waits_for_the_coordinators_when_the_other_expert_passed_the_field_on(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        _final_as_adult(scene)
        row, henrik = str(scene.field_of(None)), str(scene.people["Henrik"])
        ended = stamp_at(0).isoformat()
        # He gave the field of his review batch to nobody, with his doubt (UC-19 V4).
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO held_field"
                " (id, period, held, review_batch, field_of_a_sequence, passed_by)"
                " VALUES (?, ?, 0, ?, ?, ?)",
                (str(uuid.uuid4()), json.dumps({"end": ended}), str(uuid.uuid4()), row, henrik),
            )
            rows.execute(
                "INSERT INTO message (id, text, written_at, author_role, erased, sequence, author,"
                " field_of_a_sequence, counted)"
                " VALUES (?, 'long ears', ?, 'expert', 0, ?, ?, ?, 1)",
                (str(uuid.uuid4()), ended, str(scene.queue.scene.sequence), henrik, row),
            )

        scene.correct("Greta", value="juvenile")

        assert not scene.waiting()
        assert scene.outcome("Greta").waits_for_another_expert
