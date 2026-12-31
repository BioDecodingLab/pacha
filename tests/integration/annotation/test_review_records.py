"""An expert's review travels as records in a signed file and rebuilds the same rows.

The tests run against the module's real SQLite file and the Rust check of a record file, with
one folder per test (UC-16 main.3, UC-19 main.1, D-1046, C52 of D-1079).
"""

import datetime as dt
from pathlib import Path

from pacha.shared_kernel.dtos import Doubt, UnsavedWork
from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.consensus import land_waiting
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.review_answers import ReviewScene

_TABLES = (
    "answer",
    "observation",
    "observation_values",
    "not_public_mark",
    "bounding_box",
    "message",
    "assignment",
    "escalation",
    "escalation_escalated_fields",
    "held_field",
)


def _review(scene: ReviewScene) -> None:
    # She answers the first field with two boxes of a person, sets the second aside, and then
    # escalates it to another expert with her doubt (UC-16 V5, V8, V13).
    world = scene.world
    world.service.record_answer(
        scene.expert, scene.field, scene.value_answer(tracks=(scene.drawn(TrackKind.PERSON),))
    )
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.set_aside_field(
        scene.expert,
        scene.fields[1],
        UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[1])),
    )
    world.clock.advance(dt.timedelta(minutes=1))
    world.service.escalate_fields(
        scene.expert,
        {scene.fields[1]},
        Doubt(reason=None, text="no distingo la especie"),
        scene.another_expert(),
    )


def _written(scene: ReviewScene) -> list[Record]:
    return [record for batch in scene.world.outbox.appended for record in batch]


def _all_rows(world: PartitionWorld) -> list[list[tuple[object, ...]]]:
    return [
        world.rows(f"SELECT * FROM {table} ORDER BY 1")  # noqa: S608  # Fixed table names.
        for table in _TABLES
    ]


def test_the_review_leaves_in_a_signed_file_that_the_rust_check_accepts(tmp_path: Path) -> None:
    """Every record of the act reaches the record file whole, and the file passes the check."""
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = ReviewScene.take(world)
        _review(scene)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    kinds = [record.type for record in checked.waiting]
    assert kinds.count("Answer") == 1
    assert kinds.count("BoundingBox") == 2
    assert kinds.count("NotPublicMark") == 2
    assert kinds.count("Escalation") == 1
    assert kinds.count("Message") == 1
    assert kinds.count("HeldField") == 3


def test_a_replay_of_the_arrived_records_rebuilds_the_same_file(tmp_path: Path) -> None:
    """The rows that the author's computer derived equal a replay in arrival order."""
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ReviewScene.take(world)
        _review(scene)
        land_waiting(world)
        digest = database_digest(world.own.connection)

        assert replayed_digest(tmp_path / "replay", _written(scene), live=world) == digest


def test_a_second_handing_of_every_record_leaves_the_same_rows(tmp_path: Path) -> None:
    """Handing the arrived records again changes no row of the act (C52 of D-1079)."""
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ReviewScene.take(world)
        _review(scene)
        world.arrive(*_written(scene))
        before = _all_rows(world)

        world.arrive(*_written(scene))

        after = _all_rows(world)
    assert after == before
    assert {row[2] for row in before[9]} == {0, 1}
    assert len(before[9]) == 2
