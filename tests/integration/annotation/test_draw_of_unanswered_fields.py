"""A field that a batch asks and that nobody answered keeps its sequence out of the draw (D-269).

Such a field has no row. The annotators answer the scene's list and count through the real service,
and their records land through the real bus. The batch then asks one field more, and each case
changes the batch, the sequence or that field (D-721, D-1085).
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import (
    BatchState,
    FieldReaders,
    FieldState,
    MembershipEnd,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import ColumnValue, to_column
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.clock import START
from tests.support.consensus import FakeExperts, VoteScene, open_track
from tests.support.review_draw import draw_again, open_animal, removal_of


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A batch of one sequence that its first annotator took, with an expert on hand."""
    experts = FakeExperts()
    experts.grant(Role.EXPERT, START)
    with PartitionWorld.open(tmp_path / "world", experts=experts) as world:
        yield VoteScene.found(world)


def _all_answer(scene: VoteScene, people: int) -> None:
    for voter in [scene.first, *(scene.annotator() for _ in range(people - 1))]:
        scene.answer(voter)


def _draw_every_sequence(scene: VoteScene) -> None:
    _change(scene, "UPDATE consensus_rule SET random_check_share = 1.0, blank_audit_share = 1.0")


def _fields_drawn(scene: VoteScene, reason: ReviewReason) -> set[str]:
    rows = scene.world.rows(
        "SELECT f.field FROM review_queue_entry q"
        " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence WHERE q.reason = ?",
        reason.value,
    )
    return {str(field) for (field,) in rows}


def _ask_another_field(scene: VoteScene) -> ObservationFieldId:
    # The scene's batch asks the list and the count; this field is one that nobody answered.
    asked = ObservationFieldId(uuid.uuid4())
    scene.world.give_field(asked, FieldReaders.EVERY_MEMBER)
    _change(
        scene,
        "INSERT INTO annotation_batch_asked_fields SELECT id, ? FROM annotation_batch",
        str(asked),
    )
    return asked


def _change(scene: VoteScene, statement: str, *values: ColumnValue) -> None:
    with scene.world.by_hand() as rows:
        rows.execute(statement, values)


def _nothing_more(_scene: VoteScene, _asked: ObservationFieldId) -> None:
    return None


def _its_one_animal_was_removed(scene: VoteScene, asked: ObservationFieldId) -> None:
    removed = open_animal(scene)
    scene.answers.give_row(asked, removed, scene.answers.sequence)
    scene.arrive([removal_of(scene.world, removed, scene.first)])


def _another_sequence_has_its_row(scene: VoteScene, asked: ObservationFieldId) -> None:
    another = SequenceId(uuid.uuid4())
    track = open_track(scene.world, another)
    scene.answers.give_row(asked, track, another, state=FieldState.FINAL.value)


def _its_row_waits(scene: VoteScene, asked: ObservationFieldId) -> None:
    final = FieldState.FINAL.value
    scene.answers.give_row(asked, scene.answers.track, scene.answers.sequence, state=final)
    _change(scene, "UPDATE field_of_a_sequence SET arrived_at = NULL WHERE field = ?", str(asked))


def _the_batch_freed_the_sequence_as_complete(scene: VoteScene, _asked: ObservationFieldId) -> None:
    complete = MembershipEnd.COMPLETE.value
    _change(scene, "UPDATE batch_membership SET held = 0, freed_because = ?", complete)


def _the_batch_is_complete(scene: VoteScene, _asked: ObservationFieldId) -> None:
    _change(scene, "UPDATE batch SET state = ?", BatchState.COMPLETE.value)


def _a_coordinator_moved_the_sequence_out(scene: VoteScene, _asked: ObservationFieldId) -> None:
    moved_out = MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value
    _change(scene, "UPDATE batch_membership SET held = 0, freed_because = ?", moved_out)


def _the_batch_was_cancelled(scene: VoteScene, _asked: ObservationFieldId) -> None:
    _change(scene, "UPDATE batch SET state = ?", BatchState.CANCELLED.value)


def _the_batch_waits(scene: VoteScene, _asked: ObservationFieldId) -> None:
    _change(scene, "UPDATE annotation_batch SET arrived = 0")


def _the_stay_waits(scene: VoteScene, _asked: ObservationFieldId) -> None:
    _change(scene, "UPDATE batch_membership SET arrived = 0")


@pytest.mark.parametrize(
    ("change", "drawn"),
    [
        (_nothing_more, False),
        (_its_one_animal_was_removed, False),
        (_its_row_waits, False),
        (_another_sequence_has_its_row, False),
        (_the_batch_freed_the_sequence_as_complete, False),
        (_the_batch_is_complete, False),
        (_a_coordinator_moved_the_sequence_out, True),
        (_the_batch_was_cancelled, True),
        (_the_batch_waits, True),
        (_the_stay_waits, True),
    ],
    ids=lambda case: getattr(case, "__name__", str(case)).strip("_"),
)
def test_a_sequence_stays_out_of_the_draw_only_while_a_batch_asks_a_field_without_a_row(
    scene: VoteScene, change: Callable[[VoteScene, ObservationFieldId], None], *, drawn: bool
) -> None:
    _draw_every_sequence(scene)
    _all_answer(scene, people=3)
    asked = _ask_another_field(scene)
    scene.arrive_written()
    change(scene, asked)

    draw_again(scene)

    answered = {str(scene.answers.listed), str(scene.answers.number)}
    assert _fields_drawn(scene, ReviewReason.RANDOM_CHECK) == (answered if drawn else set())


def test_an_open_row_keeps_its_sequence_out_of_the_draw_once_no_batch_asks_its_field(
    scene: VoteScene,
) -> None:
    _draw_every_sequence(scene)
    _all_answer(scene, people=3)
    asked = _ask_another_field(scene)
    scene.arrive_written()
    still_open = FieldState.OPEN.value
    scene.answers.give_row(asked, scene.answers.track, scene.answers.sequence, state=still_open)
    _the_batch_was_cancelled(scene, asked)

    draw_again(scene)

    assert _fields_drawn(scene, ReviewReason.RANDOM_CHECK) == set()


@pytest.mark.parametrize(
    ("another", "drawn"), [(None, True), ("blank", True), ("animal", False)], ids=str
)
def test_a_sequence_that_is_all_blank_is_drawn_without_its_unanswered_fields(
    scene: VoteScene, another: str | None, *, drawn: bool
) -> None:
    # A blank weighs half as much as an animal, so five annotators make the type Final (D-277).
    _all_answer(scene, people=5)
    scene.term_blank_and_animal()
    _draw_every_sequence(scene)
    _ask_another_field(scene)
    if another is not None:
        track = open_animal(scene)
        _change(
            scene,
            "UPDATE field_of_a_sequence SET state = 'Final', final_stamp = ?, final_record = ?,"
            " final_blank = ? WHERE track = ?",
            to_column(START),
            str(uuid.uuid4()),
            int(another == "blank"),
            str(track),
        )

    scene.arrive_written()

    swept = _fields_drawn(scene, ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT)
    assert (str(scene.answers.listed) in swept) is drawn
