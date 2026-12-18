"""Benchmark of a new computer's first exchange over a season of bundled weeks, against QA-4.

A new computer checks a season of about 16,000 record files in under 6 minutes (QA-4, D-596). The
season here holds 20 weeks of 800 files, about as many as the busiest week of UC-10 V4: one file
in 20 goes to the coordinators' folder, and the rest to the shared folder. Greta's computer packs
every past week of both folders, and the benchmark times the whole receiving turn of Iker's new
computer, which reads each past week from its bundle. Each file still passes the whole arrival
check, so a cost that grows faster than the number of files shows at this size. The test carries
the marker `nightly`, so the pull-request checks leave it out (D-1119).
"""

from pathlib import Path
from typing import Final

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.bundles import WriteOnly, bundle_world
from tests.support.exchange_world import PERSON, SHARED
from tests.support.misplaced_copy import COORDINATORS
from tests.support.store_room import grant_role

pytestmark = pytest.mark.nightly

QA_4_SECONDS: Final = 6 * 60
"""QA-4 gives a new computer 6 minutes to check a season of 16,000 record files."""
WEEKS: Final = 20
FILES_A_WEEK: Final = 800
COORDINATORS_EVERY: Final = 20
"""One file in this many goes to the coordinators' folder."""
REQUEST: Final = SynchronisationTrigger.REQUEST


def test_a_first_exchange_over_a_bundled_season_keeps_the_6_minutes_of_qa_4(
    benchmark: BenchmarkFixture, tmp_path: Path
) -> None:
    both = FolderList((SHARED, COORDINATORS))
    with bundle_world(tmp_path) as (world, store):
        for week in range(WEEKS):
            # Each week has senders of its own, as a season has many computers; one sender for
            # the whole season would spend its time on its own growing history.
            shared = world.computer(f"shared-{week}", plan=WriteOnly(SHARED))
            coordinators = world.computer(f"coordinators-{week}", plan=WriteOnly(COORDINATORS))
            for sent in range(FILES_A_WEEK):
                sender = coordinators if sent % COORDINATORS_EVERY == 0 else shared
                sender.append(1)
                sender.synchronise(REQUEST)
                world.advance(7 * 24 * 60 / FILES_A_WEEK)
        season = [path for path in store.files if "/records/" in path]
        greta = world.computer("greta", plan=both, bundles=True)
        grant_role(greta.own, PERSON, Role.COORDINATOR)
        # The first exchange receives the season and packs every past week; the next one sends
        # the Bundle records.
        greta.synchronise(REQUEST)
        world.advance()
        greta.synchronise(REQUEST)
        store.reads.clear()
        iker = world.computer("iker", plan=both, bundles=True)
        received = benchmark.pedantic(  # type: ignore[no-untyped-call]  # It gives no types.
            iker.incoming.receive, rounds=1, iterations=1
        )
        loose = [path for path in store.reads if "/records/" in path]
    # A turn that read the season one by one would prove nothing about the bundles. The fixture
    # keeps no statistics when pytest-benchmark is disabled.
    assert received.files > len(season)
    assert len(loose) < FILES_A_WEEK
    assert benchmark.stats is not None
    assert benchmark.stats["mean"] < QA_4_SECONDS
