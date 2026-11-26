"""An annotator's answers travel as records in a signed file and rebuild the same rows.

The tests run against the module's real SQLite file and the Rust check of a record file, with
one folder per test (UC-02 main.3, D-1046, C52 of D-1079).
"""

from pathlib import Path

from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.answers import AnswerScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


def _written(scene: AnswerScene) -> list[Record]:
    return [record for batch in scene.world.outbox.appended for record in batch]


def _all_rows(world: PartitionWorld, tables: tuple[str, ...]) -> list[list[tuple[object, ...]]]:
    return [
        world.rows(f"SELECT * FROM {table} ORDER BY 1")  # noqa: S608  # Fixed table names.
        for table in tables
    ]


def _work(scene: AnswerScene) -> None:
    both = (scene.chose(scene.values[0]), scene.chose(scene.person))
    scene.record(scene.answer(*both, comment="la cola parece larga"))
    scene.world.service.end_batch(scene.holder, scene.assignment)


def test_the_answers_leave_in_a_signed_file_that_the_rust_check_accepts(tmp_path: Path) -> None:
    """Every record of the act reaches the record file whole, and the file passes the check."""
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = AnswerScene.take(world)
        _work(scene)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    kinds = [record.type for record in checked.waiting]
    assert kinds.count("Answer") == 2
    assert kinds.count("NotPublicMark") == 2


def test_a_replay_of_the_arrived_records_rebuilds_the_same_file(tmp_path: Path) -> None:
    """The rows that the author's computer derived equal a replay in arrival order."""
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AnswerScene.take(world)
        _work(scene)
        records = _written(scene)
        world.arrive(*records)
        live = database_digest(world.own.connection)

        replayed = replayed_digest(tmp_path / "replay", records, live=world)

    assert replayed == live


def test_a_second_handing_of_every_record_leaves_the_same_rows(tmp_path: Path) -> None:
    """Handing the arrived records again changes no row of the act (C52 of D-1079)."""
    tables = ("answer", "observation", "observation_values", "not_public_mark", "assignment")
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AnswerScene.take(world)
        _work(scene)
        world.arrive(*_written(scene))
        before = _all_rows(world, tables)

        world.arrive(*_written(scene))

        after = _all_rows(world, tables)
    assert after == before
    assert [row[9] for row in before[0]] == [1, 1]
