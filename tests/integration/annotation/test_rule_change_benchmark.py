"""A new version of the consensus rule derives every field again within QA-8's 36 ms a sequence.

QA-8 asks that the states of 100,000 sequences follow a change of the rule within an hour, which
is 36 ms a sequence. The test answers one sequence through the real service, gives its animal the
boxes of three people on ten photos, and copies its rows to a generated store of 400 sequences
with two answered fields each. It lands versions that alternately ask three and four agreeing
people, and each version's arrival judges every field and votes every box again. The first version
asks three people, as the default does, so it leaves every field Final, and each later version
moves every field between Final and Open, and every box in force or out of it. The arrival runs
the real subscriber over the real SQLite file: the version's handler, the judge of every field of
the organisation, the vote on the boxes (D-687) and the draw of every sequence (D-694, D-1085).

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
and the pull-request checks leave it out (D-1119). The node approximates the reference laptop,
so the release gate repeats the budget on one (TC-4).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId, RuleVersionNumber
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION
from tests.support.boxes_by_hand import answers_to, boxes_by_hand
from tests.support.consensus import FoundedBatch
from tests.support.rule_contract import bare_parameters

pytestmark = pytest.mark.nightly

SECONDS_PER_SEQUENCE: Final = 0.036
SEQUENCES: Final = 400
PHOTOS: Final = 10
# The rows of one answered sequence, in the order that lets each row name the rows before it.
_COPIED: Final = (
    "track",
    "field_of_a_sequence",
    "observation",
    "answer",
    "observation_values",
    "bounding_box",
)
# The tables whose rows have an identifier of their own, which each copy renames.
_IDENTIFIED: Final = ("field_of_a_sequence", "observation", "bounding_box")


def _answered(world: PartitionWorld) -> FoundedBatch:
    """Let three annotators answer and box the animal of the batch's one sequence."""
    world.people.organisation = ORGANISATION
    batch = FoundedBatch.found(world)
    batch.arrive_waiting()
    for _ in range(3):
        voter = batch.take()
        batch.arrive_waiting()
        batch.answer(voter, "Animal", "Camina")
        batch.arrive_waiting()
    with world.by_hand() as rows:
        boxes_by_hand(
            rows,
            batch.track,
            dict.fromkeys(answers_to(world, batch.kind_row).values(), 0.2),
            PHOTOS,
        )
    return batch


def _copy_sequence(world: PartitionWorld, batch: FoundedBatch, copies: int) -> None:
    """Copy the answered sequence's rows, each copy under identifiers of its own."""
    connection = world.own.connection
    rows = {
        table: world.rows(
            f'SELECT * FROM "{table}" WHERE {_OF_SEQUENCE[table]}',  # noqa: S608  # Names fixed above.
            str(batch.sequence),
        )
        for table in _COPIED
    }
    own = {str(batch.sequence), str(batch.track)}
    own |= {str(row[0]) for table in _IDENTIFIED for row in rows[table]}
    with world.own.transaction():
        for _ in range(copies):
            renamed = {old: str(uuid.uuid4()) for old in own}
            for table in _COPIED:
                for row in rows[table]:
                    marks = ", ".join("?" for _ in row)
                    connection.execute(
                        f'INSERT INTO "{table}" VALUES ({marks})',  # noqa: S608  # Names fixed above.
                        tuple(renamed.get(str(value), value) for value in row),
                    )


# Each table's rows that belong to one sequence, read through the field of the sequence.
_OF_SEQUENCE: Final = {
    "track": "sequence = ?",
    "field_of_a_sequence": "sequence = ?",
    "observation": "field_of_a_sequence IN (SELECT id FROM field_of_a_sequence WHERE sequence = ?)",
    "answer": (
        "id IN (SELECT o.id FROM observation o JOIN field_of_a_sequence f"
        " ON f.id = o.field_of_a_sequence WHERE f.sequence = ?)"
    ),
    "observation_values": (
        "observation IN (SELECT o.id FROM observation o JOIN field_of_a_sequence f"
        " ON f.id = o.field_of_a_sequence WHERE f.sequence = ?)"
    ),
    "bounding_box": "track IN (SELECT id FROM track WHERE sequence = ?)",
}


def test_a_new_version_derives_every_sequence_within_its_budget(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = _answered(world)
        _copy_sequence(world, batch, SEQUENCES - 1)
        coordinator = PersonId(uuid.uuid4())
        world.people.give(coordinator, Role.COORDINATOR)
        signed = iter(range(1, 100))
        boxes_kept: list[object] = []

        def sign() -> tuple[tuple[Record], dict[str, object]]:
            boxes_kept.extend(*world.rows("SELECT COUNT(*) FROM box_in_force"))
            replaces = next(signed)
            world.service.update_consensus_rule(
                coordinator,
                RuleVersionNumber(replaces),
                bare_parameters(minimum_agreeing_people=4 - replaces % 2),
            )
            return (world.outbox.appended[-1][-1],), {}

        benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            world.arrive, setup=sign, rounds=4, iterations=1, warmup_rounds=0
        )
        states = world.rows("SELECT DISTINCT state FROM field_of_a_sequence")
        sequences = world.rows("SELECT COUNT(DISTINCT sequence) FROM field_of_a_sequence")

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    per_sequence = benchmark.stats["mean"] / SEQUENCES
    # The last version asks four people, so every copied field left Final at its arrival.
    assert (states, sequences) == ([("Open",)], [(SEQUENCES,)])
    # A version that asks three people puts the box of each photo in force, and the next one takes
    # them all away, so each round votes every box.
    assert boxes_kept[1:] == [SEQUENCES * PHOTOS, 0, SEQUENCES * PHOTOS]
    assert per_sequence <= SECONDS_PER_SEQUENCE, f"{per_sequence * 1000:.1f} ms a sequence"
