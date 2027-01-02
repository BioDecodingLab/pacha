"""Media hands on an answer in the same time however many sequences are marked as setups.

A record file that arrives late makes Media replay every record (D-1091). QA-4 gives 6 minutes to
the check of a season's 16,000 record files of about 40 answers each, which is 0.56 ms an answer.
Media must not spend more than that on the setup mark, or the replay would outlast the check. The
generated store holds 480 marked sequences of 20 answers each, where a read of every mark for each
answer took 124 ms on the node.

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
(D-1119).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.media.reactions import ANSWER, CameraSetupHandler
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import AnswerView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.bus import arrival
from tests.support.media_world import MediaWorld
from tests.support.whole_answers import AnsweredSequence, written

pytestmark = pytest.mark.nightly

SECONDS_PER_ANSWER: Final = 6 * 60 / (16_000 * 40)
MARKED: Final = 480
ANSWERS_EACH: Final = 20
ANSWERS_TIMED: Final = 200


def _copy(world: PartitionWorld, table: str, row: str, **changed: str) -> None:
    # Write a row of the table again, with some columns changed.
    columns = [str(each[1]) for each in world.rows(f"PRAGMA table_info({table})")]
    chosen = ", ".join("?" if name in changed else f'"{name}"' for name in columns)
    with world.by_hand() as rows:
        rows.execute(
            f"INSERT INTO {table}"  # noqa: S608  # The table's own columns.
            f" SELECT {chosen} FROM {table} WHERE id = ?",
            (*(changed[name] for name in columns if name in changed), row),
        )


def _mark_many(world: PartitionWorld) -> None:
    """Copy the one marked answer of the file into the generated sequences."""
    ((answer, field),) = world.rows(
        "SELECT o.id, o.field_of_a_sequence FROM observation o JOIN answer a ON a.id = o.id LIMIT 1"
    )
    for _ in range(MARKED):
        sequence, asked = str(uuid.uuid4()), str(uuid.uuid4())
        _copy(world, "field_of_a_sequence", str(field), id=asked, sequence=sequence)
        for _ in range(ANSWERS_EACH):
            copied = str(uuid.uuid4())
            _copy(
                world,
                "observation",
                str(answer),
                id=copied,
                sequence=sequence,
                field_of_a_sequence=asked,
            )
            _copy(world, "answer", str(answer), id=copied)


def test_an_answer_reads_its_mark_within_its_share_of_the_check_of_a_season(
    tmp_path: Path, benchmark: BenchmarkFixture
) -> None:
    with (
        PartitionWorld.open(tmp_path / "annotation") as world,
        MediaWorld.open(tmp_path / "media") as media,
    ):
        sequence = AnsweredSequence(world, tmp_path / "annotation")
        sequence.save(sequence.batch.take(), "Animal", setup=True)
        sequence.batch.arrive_waiting()
        _mark_many(world)
        record = next(each for each in written(world) if each.type == ANSWER)
        landed = arrival(record, 1)

        with OwnerFile.of(tmp_path / "annotation", Module.ANNOTATION).held_open() as held:
            view = AnswerView(held)
            marked = len(view.sequences_of_camera_setup())
            handler = CameraSetupHandler(media.own, view)

            def hand_on() -> None:
                with media.own.transaction(), media.own.bound():
                    for _ in range(ANSWERS_TIMED):
                        handler.handle(record, landed.key)

            benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
                hand_on, rounds=10, iterations=1, warmup_rounds=1
            )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert marked == MARKED + 1
    seconds = benchmark.stats["mean"] / ANSWERS_TIMED
    assert seconds <= SECONDS_PER_ANSWER, f"{seconds * 1000:.2f} ms an answer"
