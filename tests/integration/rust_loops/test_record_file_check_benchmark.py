"""Benchmark of the record-file check against the 20 ms of QA-4.

A computer checks every record file that arrives, and a new computer checks a whole season,
about 16,000 files, in under 6 minutes, which leaves 22.5 ms for each file (QA-4, D-596). The
quality attribute asks for under 20 ms for one file on the reference laptop. The file here
holds 1,000 records, several times the records that one exchange of a busy computer packs, so
the measure leaves room on files of any real size. The benchmarks run alone and pinned to four
cores, as the reference laptop has four (D-1119).
"""

from typing import Final

import pacha_loops
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import encode_record
from tests.support.record_check import GOLDEN_PREVIOUS, first_line_for, golden_signer
from tests.support.records import sample_record

# QA-4 asks for under 20 ms to check one record file.
QA_4_SECONDS: Final = 0.020
RECORDS_IN_THE_FILE: Final = 1_000


def test_the_check_of_a_file_of_1000_records_stays_under_the_20_ms_of_qa_4(
    benchmark: BenchmarkFixture,
) -> None:
    signer = golden_signer()
    first = first_line_for(signer, 2, GOLDEN_PREVIOUS)
    lines = [encode_record(sample_record(signer.key, number=n)) for n in range(RECORDS_IN_THE_FILE)]
    content = write_record_file(first, lines, signer).content

    entries = benchmark(
        pacha_loops.check_record_file,
        content,
        signer.public_key(),
        bytes.fromhex(GOLDEN_PREVIOUS),
    )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured. A check that rejected the file would be fast and
    # prove nothing, so the file's entry must also say that it passed.
    assert entries[0][0] == 0
    assert len(entries) == 1 + RECORDS_IN_THE_FILE
    assert benchmark.stats is not None
    assert benchmark.stats["mean"] < QA_4_SECONDS
