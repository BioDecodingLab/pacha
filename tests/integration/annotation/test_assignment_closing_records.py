"""The records of a cancelled assignment and of a discard, over the real SQLite file and a file.

The tests run the two commands of UC-07 through the real outbox, bus and subscriber. The records
of each act leave in a signed record file that the Rust check accepts, and a replay of the arrived
records into an empty file gives the live rows in every order that the records of one act may
reach a computer (D-581, D-1046, C52 of D-1079, D-1091).
"""

import itertools
import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.files import database_digest
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.assignment_acts import AssignmentActScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


@pytest.mark.parametrize(
    ("command", "kinds"),
    [("cancel", ["Cancellation", "Discard"]), ("discard", ["Discard"])],
)
def test_the_records_of_the_act_leave_in_a_signed_file_and_rebuild_the_live_rows(
    command: str, kinds: list[str], tmp_path: Path
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "live", key=signer.key) as world:
        scene = AssignmentActScene.open(world, complete=command == "discard", together=False)
        scene.act.together = True  # Only the last act lands as one file, as the replay expects.
        getattr(scene, command)(scene.listed)
        scene.act.land()

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

        assert checked.verdict is FileVerdict.ACCEPTED
        assert sorted(kind for kind in (r.type for r in checked.waiting) if kind in kinds) == kinds
        *earlier, last = world.outbox.appended
        before = [record for act in earlier for record in act]
        digest = database_digest(world.own.connection)
        # The records of one act share a file, and a file's records sort at random (D-1091), so
        # a replay that hands them in either order must rebuild the live rows.
        for number, order in enumerate(itertools.permutations(last)):
            fresh = tmp_path / f"replay-{number}-{uuid.uuid4()}"
            assert replayed_digest(fresh, [*before, *order], live=world, one_file=last) == digest
