"""Judging one count takes as long in a full file as in an empty one (QA-8, D-693).

A count is raised by hand when it exceeds the animals that its author named as one species, so the
judge reads her answers on the other animals of the sequence for each count. QA-8 gives the judge
36 ms for a whole sequence when the rule changes, and the file of a season holds hundreds of
thousands of answers. The test therefore judges one count beside 3,000 other sequences with the same
12 answers each. A read of every answer in the file takes longer than the budget there, while a
read of the sequence's own answers takes the same time beside any number of sequences.

The strategy measures this budget in the nightly run, so the test carries the marker `nightly` and
the pull-request checks leave it out (D-1119).
"""

from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import FieldRole
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.enumerations import FieldState
from tests.support.annotation import PartitionWorld
from tests.support.copied_sequences import copy_sequence
from tests.support.whole_answers import AnsweredSequence

pytestmark = pytest.mark.nightly

SECONDS_PER_COUNT: Final = 0.036
OTHER_SEQUENCES: Final = 3_000


def test_a_count_is_judged_within_its_budget_beside_thousands_of_sequences(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence.counting(world, tmp_path)
        batch = sequence.batch
        for _ in range(3):
            sequence.save_counted(batch.take(), batch.track, 0, "2")
        batch.arrive_waiting()
        copy_sequence(world, batch.sequence, OTHER_SEQUENCES)
        count = field_identifier(batch.sequence, batch.further[FieldRole.COUNT][0], batch.track)
        states = FieldStates(world.own.connection)

        judged = benchmark(states.judgement, count)

        answers = world.rows("SELECT COUNT(*) FROM answer")

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert (judged.state, judged.final_number) == (FieldState.FINAL, 2.0)
    assert answers == [(12 * (OTHER_SEQUENCES + 1),)]
    mean = benchmark.stats["mean"]
    assert mean <= SECONDS_PER_COUNT, f"{mean * 1000:.1f} ms a count"
