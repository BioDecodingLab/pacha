"""The decision on a late answer gives one outcome on every computer, whatever it downloads first.

The tests run the real store of arrivals, its late counts and Annotation's subscriber together
(CE-7, D-694). The scene is a third annotator's answer that would make the count of a
sequence Final.
"""

import dataclasses
import datetime as dt
import tempfile
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.late_answers import LateActsDecisionHandler
from pacha.shared_kernel.enumerations import (
    FieldState,
    FolderKind,
    LateActsChoice,
    NotCountedReason,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FieldView, OwnerFile
from pacha.synchronisation.records import LATE_ACTS_DECISION, LateActsDecisionBody
from tests.support.annotation import KEY
from tests.support.bus import stamp_at
from tests.support.late_answers import LateAnswerScene
from tests.support.late_desk import LateDesk

_COUNTED: Final = ((1, None), FieldState.FINAL)
_CLOSED: Final = NotCountedReason.ASSIGNMENT_CLOSED.value


def _decision(scene: LateAnswerScene, choice: LateActsChoice) -> Record:
    now = scene.world.clock.now()
    body = LateActsDecisionBody(
        records=(scene.late,), choice=choice, folder=FolderKind.SHARED_FOLDER
    )
    return Record(
        identifier=RecordId(new_record_id(now)),
        type=LATE_ACTS_DECISION,
        version=1,
        author=scene.coordinator,
        key=KEY,
        time=now,
        superseded_record=None,
        body=body.model_dump(mode="json"),
    )


def _decide(scene: LateAnswerScene, *, minute: int) -> dt.datetime:
    """Hand Annotation's handler a decision that arrived some minutes from now."""
    arrived = scene.world.clock.now() + dt.timedelta(days=1, minutes=minute)
    decision = _decision(scene, LateActsChoice.COUNT)
    with scene.world.own.transaction():
        handler = LateActsDecisionHandler(scene.world.own)
        handler.handle(decision, ArrivalKey(arrived, decision.identifier))
    return arrived


@settings(max_examples=12, deadline=None)
@given(
    landing=st.permutations(range(3)),
    stamps=st.permutations(range(3)),
    refused=st.booleans(),
)
def test_a_count_stands_over_a_leave_in_any_order_of_arrival(
    landing: Sequence[int], stamps: Sequence[int], *, refused: bool
) -> None:
    with (
        tempfile.TemporaryDirectory() as folder,
        LateAnswerScene.open(Path(folder), landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        first = scene.world.minutes + 1
        scene.world.minutes += 3
        acts = [
            scene.answer,
            _decision(scene, LateActsChoice.LEAVE),
            _decision(scene, LateActsChoice.COUNT),
        ]

        for place in landing:
            desk.arrive(acts[place], minute=first + stamps[place], refused=refused and place == 0)

        assert (scene.verdict(), scene.state()) == _COUNTED
        assert desk.listed() == []


@pytest.mark.parametrize("refused", [True, False], ids=["the arrival check", "Annotation"])
def test_a_left_act_stays_in_the_list_and_out_of_the_work(tmp_path: Path, *, refused: bool) -> None:
    with (
        LateAnswerScene.open(tmp_path, landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        desk.arrive(scene.answer, refused=refused)
        desk.arrive(desk.decide(scene.late, choice=LateActsChoice.LEAVE))

        ((left, listed),) = [(group.left, group.acts) for group in desk.listed()]
        counted, _ = scene.verdict()
        state = scene.state()

    assert (left, [act.record for act in listed]) == (True, [scene.late])
    assert (counted, state is FieldState.FINAL) == (0, False)


def test_a_decision_of_a_person_without_the_role_counts_nothing(tmp_path: Path) -> None:
    with (
        LateAnswerScene.open(tmp_path, landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        desk.arrive(scene.answer)

        desk.arrive(_decision(scene, LateActsChoice.COUNT), refused=True, may_count=False)

        assert scene.verdict() == (0, _CLOSED)


def test_a_leave_of_a_person_without_the_role_keeps_the_act_in_the_work(tmp_path: Path) -> None:
    with (
        LateAnswerScene.open(tmp_path, landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        desk.arrive(scene.answer)

        desk.arrive(_decision(scene, LateActsChoice.LEAVE), refused=True, may_count=False)

        assert [(group.left, [act.record for act in group.acts]) for group in desk.listed()] == [
            (False, [scene.late])
        ]


def test_a_decision_never_counts_an_act_of_a_revoked_key(tmp_path: Path) -> None:
    with (
        LateAnswerScene.open(tmp_path, landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        desk.arrive(scene.answer, refused=True, may_count=False)

        desk.arrive(_decision(scene, LateActsChoice.COUNT))

        assert scene.verdict() == (0, None)
        assert desk.listed() == []


def test_a_decision_that_waits_counts_nothing(tmp_path: Path) -> None:
    with LateAnswerScene.open(tmp_path) as scene:
        scene.world.bus.hand_on_waiting([_decision(scene, LateActsChoice.COUNT)])

        assert scene.verdict() == (0, _CLOSED)


def test_annotation_passes_over_a_decision_that_it_cannot_read(tmp_path: Path) -> None:
    # A handler that raised would stop every later record of the module (D-370).
    with LateAnswerScene.open(tmp_path) as scene:
        decision = _decision(scene, LateActsChoice.COUNT)
        unreadable = decision.model_copy(update={"body": {**decision.body, "choice": "Perhaps"}})
        arrived = ArrivalKey(scene.world.clock.now(), decision.identifier)

        with scene.world.own.transaction():
            LateActsDecisionHandler(scene.world.own).handle(unreadable, arrived)

        assert scene.verdict() == (0, _CLOSED)


def test_no_decision_counts_an_answer_about_another_species(tmp_path: Path) -> None:
    # The answer names an individual of the species that an expert corrected (UC-48 E2).
    reason = NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value
    with LateAnswerScene.open(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET not_counted_reason = ? WHERE id = ?", (reason, str(scene.late))
            )

        _decide(scene, minute=1)

        assert scene.verdict() == (0, reason)
        with pytest.raises(InvalidInputError):
            scene.world.service.get_late_acts_effect(scene.coordinator, {scene.late})


def test_the_first_of_two_decisions_gives_the_instant_and_the_preview_then_refuses(
    tmp_path: Path,
) -> None:
    with LateAnswerScene.open(tmp_path) as scene:
        first = _decide(scene, minute=1)

        _decide(scene, minute=2)

        since = "SELECT counted_later_at FROM answer WHERE id = ?"
        assert scene.world.rows(since, str(scene.late)) == [(to_column(first),)]
        with pytest.raises(InvalidInputError):
            scene.world.service.get_late_acts_effect(scene.coordinator, {scene.late})


def test_the_preview_counts_an_answer_that_a_coordinator_discarded(tmp_path: Path) -> None:
    with LateAnswerScene.open(tmp_path) as scene:
        effect = scene.world.service.get_late_acts_effect(scene.coordinator, {scene.late})
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO discard_discarded_answers VALUES (?, ?)",
                (str(uuid.uuid4()), str(scene.late)),
            )

        discarded = scene.world.service.get_late_acts_effect(scene.coordinator, {scene.late})

    assert len(effect.becoming_final) == 1
    assert discarded.becoming_final == effect.becoming_final


def test_a_counted_answer_brings_back_a_field_whose_own_record_was_refused(tmp_path: Path) -> None:
    arrived = "SELECT arrived_at IS NOT NULL FROM field_of_a_sequence WHERE field = ?"
    with LateAnswerScene.open(tmp_path) as scene:
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET refused = 1, arrived_at = NULL WHERE field = ?",
                (str(scene.field),),
            )

        _decide(scene, minute=1)

        assert scene.world.rows(arrived, str(scene.field)) == [(1,)]


def test_a_counted_answer_votes_from_the_arrival_of_the_decision(tmp_path: Path) -> None:
    with (
        LateAnswerScene.open(tmp_path, landed=False) as scene,
        LateDesk.beside(scene.world) as desk,
    ):
        desk.arrive(scene.answer)
        desk.arrive(desk.decide(scene.late))
        late = scene.verdict()

        since = scene.world.rows(
            "SELECT counted_later_at > o.arrived_at, f.final_stamp = counted_later_at"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE a.id = ?",
            str(scene.late),
        )

    # The count becomes Final by her answer, so it does so at the arrival of the decision.
    assert (late, since) == ((1, None), [(1, 1)])


def test_an_answer_stops_counting_once_the_replay_refuses_the_decision(tmp_path: Path) -> None:
    # A removal of the coordinator's role that lands before her decision refuses the decision.
    with LateAnswerScene.open(tmp_path) as scene:
        decision = _decision(scene, LateActsChoice.COUNT)
        scene.world.arrive(decision)
        counted = scene.verdict()
        history = scene.world.history
        (key,) = [each for each in history.arrivals if each.record == decision.identifier]
        refused = decision.model_copy(update={"verdict": Verdict.NOT_COUNTED})
        history.arrivals[key] = dataclasses.replace(history.arrivals[key], record=refused)
        history.withdrawn += 1

        scene.world.bus.catch_up()

        assert (counted, scene.verdict()) == ((1, None), (0, _CLOSED))


def test_a_copy_counts_a_late_answer_without_the_decision(tmp_path: Path) -> None:
    # The readers of the new folder hold the copy, and the decision stays in the earlier folder.
    with LateAnswerScene.open(tmp_path, landed=False) as scene:
        copied = scene.answer.model_copy(update={"counted_by_decision": True})

        scene.world.arrive(copied)

        fields = FieldView(OwnerFile.of(scene.world.folder, Module.ANNOTATION))
        since = {scene.late: stamp_at(scene.world.minutes)}
        assert (scene.verdict(), scene.state()) == _COUNTED
        assert fields.counted_by_decision(scene.field) == since
