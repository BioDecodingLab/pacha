"""Annotation's file keeps what the vote puts ahead on each field that is not Final (D-530).

The subscriber writes one row of ``field_of_a_sequence_values_ahead`` per field and value ahead,
and a count's number ahead in ``field_of_a_sequence.number_ahead``, in the transaction that writes
the field's state. A field that becomes Final or falls into a tie loses them. The rows are
derived, so a replay of the records into an empty file gives the same rows (C52 of D-1079), and an
export reads them without running the consensus rule again (D-1046).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.files import database_digest
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest
from tests.support.consensus import FoundedBatch, VoteScene

_ROWS: Final = (
    "SELECT f.field, v.field_value FROM field_of_a_sequence_values_ahead v"
    " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence ORDER BY f.field, v.field_value"
)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A founded organisation whose batch of one sequence its first annotator took."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield VoteScene.found(world)


def _ahead(scene: VoteScene) -> tuple[list[tuple[object, ...]], object]:
    """Read the values ahead of every field and the count's number ahead."""
    return scene.world.rows(_ROWS), scene.field_row(count=True)["number_ahead"]


def _leader(scene: VoteScene) -> tuple[object, ...]:
    return str(scene.answers.listed), str(scene.answers.values[0])


def test_an_open_field_keeps_its_leader_and_a_count_its_number(scene: VoteScene) -> None:
    scene.answer(scene.first)
    scene.answer(scene.annotator())
    scene.arrive_written()

    assert scene.state()[0] == scene.state(count=True)[0] == "Open"
    assert _ahead(scene) == ([_leader(scene)], 2.0)


def test_a_tie_keeps_no_row_and_no_number(scene: VoteScene) -> None:
    scene.answer(scene.first, count="2")
    scene.answer(scene.annotator(), scene.answers.values[1], count="3")
    scene.arrive_written()

    assert scene.state()[:2] == ("Open", 0.0)
    assert _ahead(scene) == ([], None)


def test_the_rows_leave_when_the_field_becomes_final_and_return_when_it_reopens(
    scene: VoteScene,
) -> None:
    # D-184: the expert's other value lowers the deer's lead to 0.682783, under the target, so
    # the field leaves Final and its leader is ahead again.
    # Everyone takes the batch first, since a complete sequence leaves no work to take (D-269).
    agreeing = [scene.first, scene.annotator(), scene.annotator()]
    expert = scene.annotator(AssignmentKind.REVIEW)
    for voter in agreeing[:2]:
        scene.answer(voter)
    scene.arrive_written()
    opened = _ahead(scene)

    scene.answer(agreeing[2])
    scene.arrive_written()
    final = _ahead(scene)
    scene.answer(expert, scene.answers.values[1])
    scene.arrive_written()

    assert [opened, final, _ahead(scene)] == [
        ([_leader(scene)], 2.0),
        ([], None),
        ([_leader(scene)], None),
    ]
    assert [scene.state()[0], scene.state(count=True)[0]] == ["Open", "Final"]


def _one_behaviour_ahead(batch: FoundedBatch) -> list[tuple[object, ...]]:
    """Let two annotators answer «Animal», one with two behaviours and one with one.

    Returns:
        The rows that the vote puts ahead: «Animal», and «Camina», which leads two present to
        none. «Olfatea» ties one to one, so it stays out (D-688).
    """
    first, second = batch.take(), batch.take()
    batch.arrive_waiting()
    batch.answer(first, "Animal", "Camina", "Olfatea")
    batch.answer(second, "Animal", "Camina")
    batch.arrive_waiting()
    kinds, behaviours = batch.kinds, batch.behaviours
    animal = (str(kinds[0]), str(kinds[1]["Animal"]))
    return sorted([animal, (str(behaviours[0]), str(behaviours[1]["Camina"]))])


@pytest.mark.parametrize("latest_first", [False, True], ids=["arrival order", "latest first"])
def test_a_replay_into_an_empty_file_gives_the_same_rows(
    tmp_path: Path, *, latest_first: bool
) -> None:
    # Landing the latest record first makes every earlier record land before the checkpoint, so
    # the subscriber clears its derived rows and replays (C52 of D-1079).
    with PartitionWorld.open(tmp_path / "world") as world:
        expected = _one_behaviour_ahead(FoundedBatch.found(world))
        records = [arrived.record for _, arrived in sorted(world.history.arrivals.items())]
        landing = list(reversed(range(len(records)))) if latest_first else None
        live_digest = database_digest(world.own.connection)

        replayed = replayed_digest(tmp_path / "replay", records, live=world, landing=landing)
        live = world.rows(_ROWS)

    with open_own_file(tmp_path / "replay") as rebuilt:
        rows = [tuple(row) for row in rebuilt.connection.execute(_ROWS)]

    assert rows == live == expected
    assert replayed == live_digest
