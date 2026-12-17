"""The records of a reassignment, over the real SQLite file and a signed record file.

The test runs the command of UC-07 V1 through the real outbox, bus and subscriber. The records of
the act leave in a signed record file that the Rust check accepts, and a replay of the arrived
records into an empty file gives the live rows in every order that the records of one file may
reach a computer (D-581, D-1046, C52 of D-1079, D-1091).
"""

import itertools
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.assignment_acts import AssignmentActScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


@pytest.mark.parametrize(
    "kinds",
    [["BatchAssignment", "Reassignment"], ["BatchAssignment", "Discard", "Reassignment"]],
    ids=["keeps every answer", "discards the list field's answers"],
)
def test_the_records_of_the_act_leave_in_a_signed_file_and_rebuild_the_live_rows(
    kinds: list[str], tmp_path: Path
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "live", key=signer.key) as world:
        scene = AssignmentActScene.open(world, together=False)
        scene.act.together = True  # Only the last act lands as one file, as the replay expects.
        fields = [scene.listed] if "Discard" in kinds else []
        scene.reassign(scene.annotator("replacement"), *fields)
        scene.act.land()

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

        *earlier, last = world.outbox.appended
        assert checked.verdict is FileVerdict.ACCEPTED
        act = {record.identifier for record in last}
        assert sorted(r.type for r in checked.waiting if r.identifier in act) == kinds
        before = [record for act in earlier for record in act]
        digest = database_digest(world.own.connection)
        assert world.rows("SELECT id FROM reassignment") != []
        # The records of one act share a file, and a file's records sort at random (D-1091), so
        # a replay that hands them in any order must rebuild the live rows.
        for number, order in enumerate(itertools.permutations(last)):
            fresh = tmp_path / f"replay-{number}-{uuid.uuid4()}"
            assert replayed_digest(fresh, [*before, *order], live=world, one_file=last) == digest


def _kept_of(world: PartitionWorld, person: PersonId, take: Record) -> list[tuple[object, ...]]:
    # What the file keeps for the person named: her assignments and the take's row of covered
    # sequences, which no reader of the assignments sees.
    return [
        *world.rows("SELECT id FROM assignment WHERE holder = ?", str(person)),
        *world.rows("SELECT id FROM batch_assignment WHERE id = ?", str(take.identifier)),
    ]


def _name_again(scene: AssignmentActScene, person: PersonId) -> None:
    # A coordinator names the person on the batch, which refuses a person who already holds it.
    naming = BatchNaming(
        batch=scene.act.offer.batch, people=frozenset({NamedPerson(person=person, time_limit=None)})
    )
    scene.world.service.assign_batch(scene.coordinator, {naming})


def _another_closing(scene: AssignmentActScene, kind: str) -> list[Record]:
    # The records of a closing that another computer wrote and that arrives before the act: the
    # closing comes first in its file, so that it counts.
    if kind == "hand-back":
        return scene.elsewhere(scene.hand_back)
    records = scene.elsewhere(lambda: scene.reassign(scene.annotator("third person")))
    return sorted(records, key=lambda record: record.type != "Reassignment")


# The orders in which the other closing and the act's two records arrive. The take waits for its
# reassignment when it comes first, and the other closing then ends the assignment under it.
_ORDERS: Final = {
    "the closing, then the take": ("other", "closing", "take"),
    "the take, then the closing": ("other", "take", "closing"),
    "the take waits, then the other closing, then the closing": ("take", "other", "closing"),
}


@pytest.mark.parametrize("order", list(_ORDERS))
@pytest.mark.parametrize("kind", ["hand-back", "second reassignment"])
def test_a_reassignment_that_another_closing_beat_leaves_no_row_on_her_own_computer(
    kind: str, order: str, tmp_path: Path
) -> None:
    # The coordinator's computer holds the new assignment from the moment she acts. Another
    # closing ends the assignment before her reassignment arrives, so her reassignment counts for
    # nothing and the person named holds nothing, as on every other computer and in a rebuild of
    # this file (D-370, C52 of D-1079).
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = AssignmentActScene.open(world, together=False)
        other = scene.annotator("replacement")
        earlier = _another_closing(scene, kind)
        scene.reassign(other)
        *before, act = world.outbox.appended
        take = next(record for record in act if record.type == "BatchAssignment")
        closing = next(record for record in act if record.type == "Reassignment")
        arriving = {"other": earlier, "closing": [closing], "take": [take]}
        landed = [record for part in _ORDERS[order] for record in arriving[part]]

        world.arrive(*landed)

        assert _kept_of(world, other, take) == []
        rebuilt = replayed_digest(
            tmp_path / "replay", [*(r for a in before for r in a), *landed], live=world
        )
        assert rebuilt == database_digest(world.own.connection)
        _name_again(scene, other)


@pytest.mark.parametrize("take_first", [True, False])
def test_a_reassignment_that_the_arrival_check_refused_leaves_no_assignment_on_her_own_computer(
    tmp_path: Path, *, take_first: bool
) -> None:
    # A coordinator who lost her role before her act arrived still holds the annotator role,
    # which admits her take. The arrival check refuses her closing and her discard, the assignment
    # she meant to replace keeps working, and the person named holds no assignment, as on every
    # other computer and in a rebuild of this file (D-544, D-370, C52 of D-1079).
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = AssignmentActScene.open(world, together=False)
        other = scene.annotator("replacement")
        scene.reassign(other, scene.listed)
        *before, act = world.outbox.appended
        take = next(record for record in act if record.type == "BatchAssignment")
        refused = [record for record in act if record.type != "BatchAssignment"]

        if take_first:
            world.arrive(take)
        world.arrive(*refused, verdict=Verdict.NOT_COUNTED)
        if not take_first:
            world.arrive(take)

        assert world.rows("SELECT id FROM assignment WHERE holder = ?", str(other)) == []
        landed = [take, *refused] if take_first else [*refused, take]
        rebuilt = replayed_digest(
            tmp_path / "replay",
            [*(r for a in before for r in a), *landed],
            refused=refused,
            live=world,
        )
        assert rebuilt == database_digest(world.own.connection)
        _name_again(scene, other)
