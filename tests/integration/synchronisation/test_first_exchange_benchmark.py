"""Benchmark of a first exchange whose files come out of arrival order, against QA-4.

A new computer checks a whole season, about 16,000 files, in under 6 minutes, which leaves
22.5 ms for each file (QA-4, D-596). A coordinator's new computer reads every file of the
coordinators' folder before those of the shared folder, so its files reach it out of their
arrival order. The arrival check of acts judges each record once per receiving turn, so that
order costs nothing more. The benchmark times the receiving turn of a new computer over 60 files
of 100 records each, read in the reverse of their arrival order; the records' modules handle them
afterwards, apart from the check.

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
and the pull-request checks leave it out (D-1119). The node approximates the reference laptop, so
the release gate repeats the budget on one (TC-4).
"""

from itertools import count
from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.incoming import Incoming
from tests.support.exchange_world import World, world_in
from tests.support.membership import found, grant, person_of

pytestmark = pytest.mark.nightly

# QA-4 leaves 22.5 ms for each file of a season: 6 minutes over 16,000 files.
QA_4_SECONDS_PER_FILE: Final = 6 * 60 / 16_000
FILES: Final = 60
RECORDS_PER_FILE: Final = 100


def _files(world: World) -> dict[str, bytes]:
    return world.store.files


def test_a_first_exchange_out_of_arrival_order_keeps_the_22_5_ms_a_file_of_qa_4(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    with world_in(tmp_path) as world:
        world.acts = MembershipCheck()
        olga = world.computer("olga", author=person_of("olga"))
        found(olga)
        grant(olga, olga.author, Role.ANNOTATOR, world.clock.now())
        olga.synchronise(SynchronisationTrigger.REQUEST)
        for _ in range(FILES):
            world.advance()
            olga.append(RECORDS_PER_FILE)
            olga.synchronise(SynchronisationTrigger.REQUEST)
        # The later files take the paths that sort first, as every file of the coordinators'
        # folder sorts before the shared folder's.
        files = _files(world)
        contents = [files.pop(path) for path in sorted(files)]
        for place, content in enumerate(reversed(contents)):
            files[f"shared/records/2030-01-01/{place:06d}-late-0001.jsonl"] = content
        world.advance()
        names = count()

        def new_computer() -> tuple[tuple[Incoming], dict[str, object]]:
            return (world.computer(f"new-{next(names)}").incoming,), {}

        received = benchmark.pedantic(  # type: ignore[no-untyped-call]  # It gives no types.
            Incoming.receive, setup=new_computer, rounds=3, iterations=1
        )

    # A turn that applied nothing would be fast and prove nothing, so the turn must have kept
    # every record: the founding file's two and those of the 60 others. The fixture keeps no
    # statistics when pytest-benchmark is disabled.
    assert received.files == len(contents)
    assert received.records == 2 + FILES * RECORDS_PER_FILE
    assert benchmark.stats is not None
    assert benchmark.stats["mean"] < QA_4_SECONDS_PER_FILE * len(contents)
