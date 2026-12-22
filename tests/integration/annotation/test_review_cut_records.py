"""The records of an accepted review partition on a second computer, over its own file.

The records of one act arrive in any order, and a computer may handle a batch's record before the
row of the species group that it names (C52 of D-1079, D-1091).
"""

from pathlib import Path

from pacha.shared_kernel.identifiers import PartitionLockId
from tests.support.annotation import PartitionWorld
from tests.support.review_cut import ALMA, ReviewScene

_ROW = "SELECT id, is_experts_check, cut_by FROM review_batch"


def _group_shown(world: PartitionWorld, lock: PartitionLockId) -> str | None:
    (summary,) = world.service.list_created_batches(ALMA, lock)
    return summary.species_group


def test_a_batch_that_arrives_before_its_group_names_it_once_the_group_row_exists(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "first") as first:
        scene = ReviewScene(first)
        birds = scene.group("birds")
        jay = scene.species("jay", birds)
        scene.answer(scene.doubt(), jay)
        lock = scene.accept()
        records = [
            record
            for act in first.outbox.appended
            for record in act
            if record.type in {"ReviewBatch", "HeldField"}
        ]
    with PartitionWorld.open(tmp_path / "second") as second:
        other = ReviewScene(second)
        other.doubt()

        second.arrive(*records)
        before = _group_shown(second, lock), second.rows(_ROW)
        other.group("birds")
        second.arrive(*records)

        assert before == (None, second.rows(_ROW))
        assert [row[2] for row in second.rows(_ROW)] == [str(birds)]
        assert _group_shown(second, lock) == "birds"
