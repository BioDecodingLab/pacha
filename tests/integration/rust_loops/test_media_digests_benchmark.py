"""Benchmark of the media digests against the import rate of QA-6.

A coordinator imports a season of about 4 TB in under 8 hours (QA-6), so the whole import,
copy and grouping included, must read at least 139 MB a second. The digests are one step of the
import, so they must keep at least that rate alone: a slower step would push the whole import
past 8 hours by itself. The copy and the grouping need time of their own beyond this floor.
The benchmarks run alone and pinned to four cores, as the reference laptop has four (D-1119).
"""

import random
from typing import Final

import pacha_loops
import pytest
from pytest_benchmark.fixture import BenchmarkFixture

# The test strategy measures the import rate of QA-6 in the nightly run, as for the benchmark of
# the import (D-1119). In a pull-request check the node's load decides the timing: this benchmark
# failed 2 of the node's last 40 check runs, at 98.6 million bytes a second against 138.9, on
# pull requests that touch no media code.
pytestmark = pytest.mark.nightly

# QA-6 gives 4 TB in 8 hours, which is 4e12 / (8 * 3600) = 138.9 million bytes a second.
QA_6_BYTES_PER_SECOND: Final = 4 * 10**12 / (8 * 3600)
# One clip of 32 MiB, as large as the clips of a camera card, keeps a round to a fraction of a
# second.
CLIP_BYTES: Final = 32 * 1024 * 1024


def test_the_four_digests_of_a_clip_keep_the_import_rate_of_qa_6(
    benchmark: BenchmarkFixture,
) -> None:
    clip = random.Random(6).randbytes(CLIP_BYTES)  # noqa: S311 -- invented test bytes, not a secret.

    benchmark(pacha_loops.digest_media, clip)

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    assert CLIP_BYTES / benchmark.stats["mean"] >= QA_6_BYTES_PER_SECOND
