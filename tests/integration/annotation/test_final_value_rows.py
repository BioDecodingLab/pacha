"""Annotation's file keeps the values that each Final field took, one row per field and value.

The subscriber writes the rows of ``field_of_a_sequence_final_values`` in the transaction that
writes the field's state, and removes them when the field leaves Final (D-184). The rows are
derived, so a replay of the records in arrival order gives every computer the same rows (C52 of
D-1079). A query of another task reads them without running the consensus rule again (D-1046).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.consensus import FoundedBatch, VoteScene

_ROWS: Final = (
    "SELECT f.field, v.field_value FROM field_of_a_sequence_final_values v"
    " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence ORDER BY f.field, v.field_value"
)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A founded organisation whose batch of one sequence its first annotator took."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield VoteScene.found(world)


def _final_values(scene: VoteScene) -> list[tuple[object, ...]]:
    return scene.world.rows(_ROWS)


def _listed(scene: VoteScene, position: int) -> tuple[object, ...]:
    return str(scene.answers.listed), str(scene.answers.values[position])


def test_a_field_final_with_one_value_keeps_one_row_and_a_count_keeps_none(
    scene: VoteScene,
) -> None:
    for voter in (scene.first, scene.annotator(), scene.annotator()):
        scene.answer(voter)
    scene.arrive_written()

    # The count is Final at 2 and keeps its number in its own row of field_of_a_sequence.
    assert scene.state(count=True) == ("Final", 4.158882, 0, 2.0)
    assert _final_values(scene) == [_listed(scene, 0)]


def test_a_field_that_never_became_final_keeps_no_row(scene: VoteScene) -> None:
    scene.answer(scene.first)
    scene.answer(scene.annotator())
    scene.arrive_written()

    assert scene.state()[0] == "Open"
    assert _final_values(scene) == []


def test_an_experts_answer_that_reopens_the_field_removes_its_rows(scene: VoteScene) -> None:
    # D-184: her other value lowers the lead to 0.682783, so the field leaves Final until two
    # more annotators agree.
    # Everyone takes the batch first, since a complete sequence leaves no work to take (D-269).
    agreeing = [scene.first, *(scene.annotator() for _ in range(4))]
    expert = scene.annotator(AssignmentKind.REVIEW)
    for voter in agreeing[:3]:
        scene.answer(voter)
    scene.arrive_written()
    final = _final_values(scene)

    scene.answer(expert, scene.answers.values[1])
    scene.arrive_written()
    reopened = _final_values(scene)
    for voter in agreeing[3:]:
        scene.answer(voter)
    scene.arrive_written()

    assert [final, reopened, _final_values(scene)] == [
        [_listed(scene, 0)],
        [],
        [_listed(scene, 0)],
    ]


def test_a_second_handing_of_every_record_changes_no_row(scene: VoteScene) -> None:
    for voter in (scene.first, scene.annotator(), scene.annotator()):
        scene.answer(voter)
    scene.arrive_written()
    before = _final_values(scene)

    scene.world.arrive(*scene.arrived)

    assert _final_values(scene) == before == [_listed(scene, 0)]


def _both_behaviours(batch: FoundedBatch) -> list[Record]:
    """Let five annotators answer «Animal» and agree on two behaviours, four answers to one.

    Returns:
        Every arrived record, in arrival order.
    """
    voters = [batch.take() for _ in range(5)]
    batch.arrive_waiting()
    both = ("Camina", "Olfatea")
    for voter, behaviours in zip(
        voters, [both, ("Camina",), ("Olfatea",), both, both], strict=True
    ):
        batch.answer(voter, "Animal", *behaviours)
    batch.arrive_waiting()
    history = batch.world.history.arrivals
    return [history[key].record for key in sorted(history)]


def _expected(batch: FoundedBatch) -> list[tuple[object, ...]]:
    kinds, behaviours = batch.kinds, batch.behaviours
    return sorted(
        [
            (str(kinds[0]), str(kinds[1]["Animal"])),
            (str(behaviours[0]), str(behaviours[1]["Camina"])),
            (str(behaviours[0]), str(behaviours[1]["Olfatea"])),
        ]
    )


def test_a_field_that_takes_several_values_keeps_one_row_per_value_found_present(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        _both_behaviours(batch)

        assert batch.states() == [("Final", 6.931470), ("Final", 4.158882)]
        assert world.rows(_ROWS) == _expected(batch)


@pytest.mark.parametrize("order", ["arrival order", "latest first"])
def test_a_replayed_file_holds_the_same_rows_as_the_live_one(tmp_path: Path, order: str) -> None:
    # Landing the latest record first makes every earlier record land before the checkpoint,
    # so the subscriber clears its derived rows and replays (C52 of D-1079).
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        records = _both_behaviours(batch)
        landing = list(reversed(range(len(records)))) if order == "latest first" else None

        replayed_digest(tmp_path / "replay", records, live=world, landing=landing)
        live = world.rows(_ROWS)

    with open_own_file(tmp_path / "replay") as replayed:
        rows = [tuple(row) for row in replayed.connection.execute(_ROWS)]

    assert rows == live == _expected(batch)
