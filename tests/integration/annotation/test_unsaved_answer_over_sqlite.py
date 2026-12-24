"""Integration test of an annotator's unsaved answer in Annotation's real SQLite file (UC-02 E2)."""

import datetime as dt
from pathlib import Path

from pacha.annotation.domain import LocalWork
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import BehaviourSpanView, RaisedCount, SequenceAnswer
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene

_A_MINUTE = dt.timedelta(minutes=1)


def _keep(scene: AnswerScene, service: Annotation, partial: SequenceAnswer) -> None:
    service.keep_partial_answer(scene.holder, scene.assignment, scene.sequence, partial)


def _work_after_a_restart(scene: AnswerScene) -> LocalWork:
    """Read her work over a new connection, as PACHA's next start does."""
    with open_own_file(scene.world.folder) as own:
        return LocalWorkTables(own).open_work(scene.assignment)


def _everything_on(scene: AnswerScene) -> SequenceAnswer:
    """Give an answer that fills every part which the window can send unsaved."""
    behaviour = str(scene.values[1])
    span = BehaviourSpanView(
        behaviour=behaviour, start=dt.timedelta(seconds=1), end=dt.timedelta(seconds=3)
    )
    answer = scene.answer(spans=(span,), comment="a calf behind the tree")
    return answer.model_copy(
        update={
            "raised_counts": (RaisedCount(species=str(scene.values[0]), count=7),),
            "time_on_screen": dt.timedelta(minutes=4),
        }
    )


def test_the_last_answer_that_she_kept_is_whole_after_the_file_closes_and_opens_again(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        last = _everything_on(scene)
        with open_own_file(tmp_path) as own:
            service = world.wired(world.media, LocalWorkTables(own))
            _keep(scene, service, scene.answer(number=None))
            world.clock.advance(_A_MINUTE)
            changed_at = world.clock.now()
            _keep(scene, service, last)

        work = _work_after_a_restart(scene)

        assert work.answers == {scene.sequence: last}
        assert work.left_open == {scene.sequence: changed_at}


def test_a_saved_answer_leaves_no_unsaved_one_after_a_restart(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        with open_own_file(tmp_path) as own:
            service = world.wired(world.media, LocalWorkTables(own))
            _keep(scene, service, scene.answer())
            service.record_sequence_answers(
                scene.holder, scene.assignment, scene.sequence, scene.answer()
            )

        work = _work_after_a_restart(scene)

        assert (dict(work.answers), dict(work.left_open)) == ({}, {})
