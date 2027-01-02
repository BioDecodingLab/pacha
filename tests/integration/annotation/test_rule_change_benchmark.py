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
from tests.support.copied_sequences import copy_sequence
from tests.support.rule_contract import bare_parameters

pytestmark = pytest.mark.nightly

SECONDS_PER_SEQUENCE: Final = 0.036
SEQUENCES: Final = 400
PHOTOS: Final = 10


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


def test_a_new_version_derives_every_sequence_within_its_budget(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = _answered(world)
        copy_sequence(world, batch.sequence, SEQUENCES - 1)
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
