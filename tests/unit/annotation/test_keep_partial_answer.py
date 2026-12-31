"""The rules of an annotator's unsaved answer: what keeps it and what ends it (UC-02 E2).

Each test takes a batch of two or three sequences without a model's confidence
(tests/support/answers.py), so the first sequence comes first unless her kept work moves it. The
world's fake keeps the work, and tests/integration/annotation/test_unsaved_answer_over_sqlite.py
keeps it in the real file.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import (
    KeptMarks,
    ProposalAcceptance,
    RaisedCount,
    SequenceAnswer,
)
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import AssignmentId, ModelId, PersonId, SequenceId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, accepted_value


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world, sequences=2)
        world.media.orders.update(dict.fromkeys(scene.offer.sequences, scene.media))
        yield scene


def _keep(scene: AnswerScene, sequence: SequenceId) -> SequenceAnswer:
    """Keep an answer without a track on one sequence, and give it."""
    partial = scene.answer_tracks({}, sequence=sequence, comment="a tail at the edge")
    scene.world.service.keep_partial_answer(scene.holder, scene.assignment, sequence, partial)
    return partial


def _shown_first(scene: AnswerScene) -> SequenceId | None:
    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)
    return None if shown is None else shown.sequence


def test_keeping_an_answer_writes_no_record_and_leaves_the_assignment_unopened(
    scene: AnswerScene,
) -> None:
    # Setting the sequence aside records the opening of her assignment, and keeping work does not
    # (UC-02 V11.2, D-1050).
    written = list(scene.world.outbox.appended)

    partial = _keep(scene, scene.sequence)

    assert scene.world.work.kept == [(scene.holder, scene.sequence, partial)]
    assert scene.world.outbox.appended == written
    assert scene.world.rows("SELECT state, opened_at FROM assignment") == [("Issued", None)]


def test_an_answer_of_another_sequence_is_refused_and_not_kept(scene: AnswerScene) -> None:
    partial = scene.answer_tracks({}, sequence=SequenceId(uuid.uuid4()))

    with pytest.raises(InvalidInputError):
        scene.world.service.keep_partial_answer(
            scene.holder, scene.assignment, scene.sequence, partial
        )

    assert scene.world.work.kept == []


def test_saving_the_sequence_ends_its_unsaved_answer(scene: AnswerScene) -> None:
    _keep(scene, scene.sequence)

    scene.record()

    assert scene.world.work.open_work(scene.assignment).answers == {}


def test_a_save_that_never_reaches_the_disk_leaves_her_unsaved_answer(
    scene: AnswerScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial = _keep(scene, scene.sequence)

    def lose_the_power(*records: Record) -> None:
        message = f"the power went off before {len(records)} records reached the disk"
        raise OSError(message)

    monkeypatch.setattr(scene.world.outbox, "append", lose_the_power)

    with pytest.raises(OSError, match="the power went off"):
        scene.record()

    assert scene.world.work.open_work(scene.assignment).answers == {scene.sequence: partial}


def test_setting_the_sequence_aside_moves_it_from_the_front_to_the_end(scene: AnswerScene) -> None:
    first, second = scene.offer.sequences
    partial = _keep(scene, second)
    before = _shown_first(scene)

    scene.world.service.set_aside_sequence(scene.holder, scene.assignment, second, partial)
    after = _shown_first(scene)
    scene.record(sequence=first)

    # She finds it again once no other sequence is left (UC-02 V11.2).
    assert (before, after, _shown_first(scene)) == (second, first, second)


def test_the_sequence_that_she_changed_last_comes_first(scene: AnswerScene) -> None:
    # More than one sequence can hold unsaved work, as after she leaves one half-done to correct an
    # earlier answer (UC-02 V10).
    first, second = scene.offer.sequences
    _keep(scene, second)
    scene.world.clock.advance(dt.timedelta(minutes=1))

    _keep(scene, first)

    assert _shown_first(scene) == first


def test_a_sequence_with_an_accepted_value_comes_first_with_the_rest_of_her_work(
    scene: AnswerScene,
) -> None:
    # The acceptance saves an answer at once, so the sequence already counts as answered when the
    # power goes off, and her own label waits only in the unsaved work (UC-02 V5.3, E2.1).
    model, value = ModelId(uuid.uuid4()), str(scene.values[0])
    scene.propose(scene.values[0], 0.9, model)
    acceptance = ProposalAcceptance(
        scope=AcceptanceScope.ONE_VALUE,
        track=scene.track,
        field=scene.listed,
        value=value,
        model=model,
    )
    scene.world.service.accept_proposals(scene.holder, scene.sequence, acceptance)
    partial = scene.answer(accepted_value(scene.listed, value, model), number="3")
    scene.world.service.keep_partial_answer(scene.holder, scene.assignment, scene.sequence, partial)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.sequence == scene.sequence
    assert shown.tracks[0].field_answers == partial.track_answers[0].field_answers


def test_the_hand_back_preview_names_the_sequences_left_open_before_those_set_aside(
    tmp_path: Path,
) -> None:
    # Handing the batch back loses the work on each of the three (UC-05 main.1, D-483).
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world, sequences=3)
        aside, earlier, latest = scene.offer.sequences
        world.service.set_aside_sequence(
            scene.holder, scene.assignment, aside, scene.answer_tracks({}, sequence=aside)
        )
        _keep(scene, earlier)
        world.clock.advance(dt.timedelta(minutes=1))
        _keep(scene, latest)

        preview = world.service.get_hand_back_preview(scene.holder, scene.assignment)

    assert (preview.open_sequence, preview.set_aside) == (latest, (earlier, aside))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(Annotation.keep_partial_answer, id="the sequence left open (E2.1)"),
        pytest.param(Annotation.set_aside_sequence, id="the sequence set aside (V11.2)"),
    ],
)
def test_the_next_sequence_carries_what_no_track_holds_of_her_kept_work(
    scene: AnswerScene,
    command: Callable[[Annotation, PersonId, AssignmentId, SequenceId, SequenceAnswer], None],
) -> None:
    # One sequence only, so the set-aside sequence is the next one again.
    scene.record()
    second = scene.offer.sequences[1]
    partial = scene.answer_tracks({}, sequence=second, comment="a tail at the edge").model_copy(
        update={
            "marked_camera_setup": True,
            "raised_counts": (RaisedCount(species="species-1", count=4),),
            "time_on_screen": dt.timedelta(seconds=42),
        }
    )

    command(scene.world.service, scene.holder, scene.assignment, second, partial)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)
    assert shown is not None
    assert shown.kept == KeptMarks(
        comment="a tail at the edge",
        marked_camera_setup=True,
        raised_counts=(RaisedCount(species="species-1", count=4),),
        time_on_screen=dt.timedelta(seconds=42),
    )


def test_a_sequence_without_kept_work_carries_no_kept_marks(scene: AnswerScene) -> None:
    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.kept is None
