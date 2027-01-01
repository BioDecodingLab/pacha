"""A timing starts within the 1 s of QA-9 on a computer that holds a whole season.

``time_models``, and a plan that needs a speed, read the path of every imported photo on the core's
thread before they return, because only that thread may read the module's file. A long operation
shows in Follow background work within 1 s of its start (QA-9), and a season holds 390,000 files
(QA-6). The test fills the module's own SQLite file with that many rows and times the call, with a
thread apart that never starts, so only the core's share is measured. The node approximates the
reference laptop, so the release gate repeats the budget on one (TC-4, D-1119).

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.models.timings import ModelTimings, TimingPorts
from pacha.shared_kernel.work import ThreadApart
from tests.support.media_upload import InlineApart
from tests.support.models import EXPERT, KEY, ModelsWorld

pytestmark = pytest.mark.nightly

SEASON_FILES: Final = 390_000
SECONDS_TO_SHOW: Final = 1.0


class _NeverStarts(InlineApart):
    """A thread apart that takes the work and never runs it."""

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        del name, work  # The budget is the core thread's, which ends before the work starts.
        return True


def _fill_a_season(world: ModelsWorld) -> None:
    card = str(uuid.uuid4())
    start = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)
    rows = (
        (
            str(uuid.uuid4()),
            card,
            str(uuid.uuid4()),
            f"{card}/IMG_{number:06}.JPG",
            # The times arrive out of order, so the read has to sort them.
            (start + dt.timedelta(seconds=(number * 7919) % SEASON_FILES)).isoformat(),
            str(uuid.uuid4()),
        )
        for number in range(SEASON_FILES)
    )
    with world.own.transaction() as connection:
        connection.executemany(
            "INSERT INTO imported_medium (id, card, sequence, store_path, recorded_at, record)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


def test_a_timing_of_a_season_starts_within_its_budget(
    tmp_path: Path, benchmark: BenchmarkFixture
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        _fill_a_season(world)
        timings = ModelTimings(
            world.own,
            TimingPorts(
                outbox=world.outbox,
                clock=world.clock,
                key=KEY,
                worker=world.worker,
                model_files=world.timing_files,
                media_store=world.store,
                work=world.shell.work,
                is_going=lambda _task: False,
                apart=_NeverStarts(),
            ),
        )

        benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            timings.time, args=(EXPERT, [detector]), rounds=3, iterations=1
        )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert benchmark.stats["mean"] <= SECONDS_TO_SHOW
