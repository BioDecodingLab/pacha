"""Integration tests of an expert's correction of a Final field, for the rules no scenario reaches.

Each test corrects through ``record_answer`` against Annotation's own file and lets the record
arrive, with the experts read from a fake of the people view (C12 of D-1066).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.annotation.errors import AnswererLostRole
from pacha.annotation.shown_records import lock_work_answer, set_locks
from pacha.shared_kernel.dtos import TrackEdit
from pacha.shared_kernel.enumerations import (
    FieldState,
    NotCountedReason,
    NoticeKind,
    Role,
    TrackKind,
)
from pacha.shared_kernel.identifiers import ObservationId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.correction_scenes import correction_scene
from tests.support.drawn_boxes import placed_box
from tests.support.records import sample_record

_DEER = 3
_SINCE = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)


@contextmanager
def _scene(folder: Path) -> Iterator[CorrectionScene]:
    """Open a scene with a deer's life stage, Final as adult from three annotators."""
    with correction_scene(folder) as scene:
        scene.life_stage(_DEER)
        yield scene


def _arrive_without_the_role(scene: CorrectionScene) -> None:
    """Take Greta's expert role away and let her saved records arrive after it."""
    greta = scene.people["Greta"]
    scene.experts.removals[greta] = scene.experts.grants[0][3]
    written = [record for batch in scene.queue.world.outbox.appended for record in batch]
    scene.queue.world.arrive(*written[scene.queue.landed :], verdict=Verdict.COUNTS)


def _correction_signed_by_ivo(scene: CorrectionScene) -> list[Record]:
    """Make the records of a correction that the annotator Ivo signs in Ivo's own name.

    The service refuses such a correction, so a changed copy of PACHA writes it. The records are
    those of Greta's correction, unsent, with Ivo as their author.
    """
    ivo = scene.person("Ivo", Role.ANNOTATOR)
    with scene.queue.world.outbox.held() as written:
        scene.save("Greta", value="juvenile")
    named = {"classified_by": str(ivo)}
    return [
        each.model_copy(
            update={
                "author": ivo,
                "body": {**each.body, **named} if each.type == "Answer" else each.body,
            }
        )
        for each in written
    ]


def _verdicts(scene: CorrectionScene, name: str) -> list[tuple[object, ...]]:
    return scene.queue.world.rows(
        "SELECT counted, not_counted_reason FROM answer WHERE classified_by = ?",
        str(scene.people[name]),
    )


def _boxes(scene: CorrectionScene, name: str) -> list[tuple[object, ...]]:
    return scene.queue.world.rows(
        "SELECT b.id FROM bounding_box b JOIN answer a ON a.id = b.observation"
        " WHERE a.classified_by = ?",
        str(scene.people[name]),
    )


def _boxed_animal(scene: CorrectionScene) -> TrackEdit:
    """Draw a box on the animal whose life stage the scene corrects."""
    ((track,),) = scene.queue.world.rows(
        "SELECT track FROM field_of_a_sequence WHERE id = ?", str(scene.row)
    )
    box = placed_box(scene.queue.scene.media[1])
    return TrackEdit(track=TrackId(uuid.UUID(str(track))), kind=TrackKind.ANIMAL, boxes=(box,))


def test_a_correction_that_arrives_after_the_expert_role_ended_does_not_count(
    tmp_path: Path,
) -> None:
    with _scene(tmp_path) as scene:
        scene.save("Greta", value="juvenile")

        _arrive_without_the_role(scene)

        assert _verdicts(scene, "Greta") == [(0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value)]
        assert not scene.waiting()
        assert not any(
            notice.kind is NoticeKind.FIELD_REOPENED
            for person in scene.annotators
            for notice in scene.shell.notices_of(person)
        )


def test_a_correction_whose_record_is_refused_gives_no_vote_and_no_box(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.save("Greta", value="juvenile", tracks=(_boxed_animal(scene),))

        # The arrival check refuses the record, although Greta is still an active expert.
        written = [record for batch in scene.queue.world.outbox.appended for record in batch]
        scene.queue.world.arrive(*written[scene.queue.landed :], verdict=Verdict.NOT_COUNTED)

        # With a reason, the late acts that a coordinator may count would list it (UC-10 E18.1).
        assert _verdicts(scene, "Greta") == [(0, None)]
        assert not _boxes(scene, "Greta")


def test_the_box_of_a_correction_stops_counting_with_the_expert_role(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.save("Greta", value="juvenile", tracks=(_boxed_animal(scene),))
        assert len(_boxes(scene, "Greta")) == 1

        _arrive_without_the_role(scene)

        assert not _boxes(scene, "Greta")


def test_a_later_experts_agreement_ends_the_wait_of_a_correction(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.correct("Greta", value="juvenile")
        assert scene.waiting() == ["answers disagree"]
        scene.correct("Henrik", value="adult")

        assert not scene.waiting()


def test_a_field_leaves_the_coordinators_list_once_another_expert_is_active(
    tmp_path: Path,
) -> None:
    with _scene(tmp_path) as scene:
        henrik = scene.people["Henrik"]
        scene.experts.grants = [g for g in scene.experts.grants if g[0] != henrik]
        scene.correct("Greta", value="juvenile")
        assert not scene.waiting()
        grant = sample_record(record_type="RoleGrant")
        landed = ArrivalKey(stamp_at(scene.queue.world.minutes + 1), grant.identifier)
        scene.experts.grants.append((henrik, Role.EXPERT, _SINCE, landed))
        scene.queue.world.arrive(
            grant.model_copy(update={"body": {"person": str(henrik), "role": Role.EXPERT.value}})
        )

        assert scene.waiting() == ["answers disagree"]
        assert scene.queue.world.rows(
            "SELECT needs_another_expert FROM field_of_a_sequence WHERE id = ?", str(scene.row)
        ) == [(0,)]


def test_a_waiting_correction_shows_its_author_no_wait_of_the_field(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.correct("Henrik", value="juvenile")
        world = scene.queue.world
        with world.own.transaction() as connection:
            connection.execute("UPDATE field_of_a_sequence SET needs_another_expert = 1")
        scene.save("Greta", value="adult")

        # The file still marks both waits, which her answer may end once it arrives (D-370).
        outcome = scene.outcome("Greta")
        assert (outcome.in_review_queue, outcome.waits_for_another_expert) == (False, False)
        assert scene.waiting() == ["answers disagree"]


def test_setting_the_locks_again_keeps_a_correction_locked(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.correct("Greta", value="juvenile")

        # A coordinator who is also an expert shows a field, which sets her locks again (D-737).
        with scene.queue.world.own.transaction() as connection:
            set_locks(connection, scene.people["Greta"], scene.queue.scene.sequence)

        assert scene.queue.world.rows(
            "SELECT locked FROM answer WHERE classified_by = ?", str(scene.people["Greta"])
        ) == [(1,)]


def test_a_correction_shows_on_its_authors_copy_while_it_waits_to_be_sent(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.save("Greta", value="juvenile")

        outcome = scene.outcome("Greta")
        assert outcome.state is FieldState.OPEN
        assert not outcome.in_review_queue
        assert scene.state() is FieldState.FINAL


def test_a_correction_locks_as_the_work_answers_do(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.correct("Greta", value="juvenile")
        ((answer,),) = scene.queue.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(scene.people["Greta"])
        )

        with scene.queue.world.own.transaction() as connection:
            lock_work_answer(connection, ObservationId(uuid.UUID(str(answer))))

        assert scene.queue.world.rows("SELECT locked FROM answer WHERE id = ?", str(answer)) == [
            (1,)
        ]


def test_an_annotator_cannot_correct_a_final_field(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        scene.person("Ivo", Role.ANNOTATOR)

        with pytest.raises(AnswererLostRole):
            scene.save("Ivo", value="juvenile")

        assert scene.answers() == scene.before


@pytest.mark.parametrize("verdict", [Verdict.COUNTS, Verdict.NOT_COUNTED])
def test_the_correction_of_a_person_who_never_was_an_expert_keeps_no_reason(
    tmp_path: Path, verdict: Verdict
) -> None:
    with _scene(tmp_path) as scene:
        forged = _correction_signed_by_ivo(scene)

        scene.queue.world.arrive(*forged, verdict=verdict)

        # With a reason, the late acts that a coordinator may count would list it (UC-10 E23.1).
        assert _verdicts(scene, "Ivo") == [(0, None)]
        assert scene.state() is FieldState.FINAL


def _henrik_escalates_the_field_on(scene: CorrectionScene) -> None:
    """Escalate the field to Henrik, who escalates it to Greta."""
    henrik, greta = scene.people["Henrik"], scene.people["Greta"]
    row, batch = scene.field_of(None), scene.queue.scene
    scene.queue.world.arrive(batch.escalation_record(henrik, row, sender=batch.expert))
    scene.queue.world.clock.advance(dt.timedelta(minutes=1))
    scene.queue.world.arrive(batch.escalation_record(greta, row, sender=henrik))


def _assignments_of(scene: CorrectionScene, name: str) -> list[tuple[object, ...]]:
    return scene.queue.world.rows(
        "SELECT assignment FROM answer WHERE classified_by = ?", str(scene.people[name])
    )


def test_an_expert_who_escalated_the_field_on_may_still_correct_it_once_final(
    tmp_path: Path,
) -> None:
    with _scene(tmp_path) as scene:
        _henrik_escalates_the_field_on(scene)

        scene.save("Henrik", value="juvenile")

        assert _assignments_of(scene, "Henrik") == [(None,)]


def test_an_expert_who_escalated_the_field_on_answers_it_once_it_reopened_and_waits(
    tmp_path: Path,
) -> None:
    with _scene(tmp_path) as scene:
        scene.person("Wilma", Role.EXPERT)
        _henrik_escalates_the_field_on(scene)
        scene.correct("Wilma", value="juvenile")
        assert (scene.state(), scene.waiting()) == (FieldState.OPEN, ["answers disagree"])

        scene.save("Henrik", value="adult")

        assert _assignments_of(scene, "Henrik") == [(None,)]


def test_an_answer_through_her_assignment_moves_no_wait_until_it_arrives(tmp_path: Path) -> None:
    with _scene(tmp_path) as scene:
        batch, world = scene.queue.scene, scene.queue.world

        world.service.record_answer(batch.expert, batch.fields[0], batch.value_answer())

        assert world.service.get_field_outcome(batch.expert, batch.fields[0]).in_review_queue
