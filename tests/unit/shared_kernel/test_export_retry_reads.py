"""Test that the reads of a retry on the core's thread stay short as a season grows (QA-6).

The tests of the retry (tests/integration/publication/test_export_retry.py) hold which changes each
read notices.
"""

from contextlib import closing

import pytest

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import BLANKED_ANSWERS, TAKEN_OUT_MEDIA
from tests.support.module_files import ModuleFiles


@pytest.mark.parametrize(
    ("module", "statement", "scan"),
    [
        (Module.ANNOTATION, BLANKED_ANSWERS, "SCAN answer USING COVERING INDEX answer_by_id"),
        (
            Module.MEDIA,
            TAKEN_OUT_MEDIA,
            "SCAN media USING COVERING INDEX media_by_id_file_state",
        ),
    ],
)
def test_a_read_of_a_retry_goes_through_the_index_of_the_few_rows_it_wants(
    module_files: ModuleFiles, module: Module, statement: str, scan: str
) -> None:
    module_files.create(module)

    with closing(open_file(module_files.path(module), read_only=True)) as connection:
        plan = connection.execute(f"EXPLAIN QUERY PLAN {statement}").fetchall()

    # Without its index, the read walks every row of a season while the window waits.
    assert [str(detail) for *_, detail in plan] == [scan]
