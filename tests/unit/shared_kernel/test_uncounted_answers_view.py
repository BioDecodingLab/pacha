"""Test that the read of the answers that do not count stays short as the answers grow.

The tests of the home (tests/unit/local_api/test_pending_work_membership.py) hold which answers the
view gives and with which facts.
"""

from contextlib import closing

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import UNCOUNTED_ANSWERS
from tests.support.module_files import ModuleFiles


def test_the_read_goes_through_the_index_of_the_answers_that_do_not_count(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.ANNOTATION)
    path = module_files.path(Module.ANNOTATION)

    with closing(open_file(path, read_only=True)) as connection:
        plan = connection.execute(f"EXPLAIN QUERY PLAN {UNCOUNTED_ANSWERS}").fetchall()

    # A scan of the table would read every answer of every season each time that a coordinator
    # opens her home, while few answers do not count.
    scans = [str(detail) for *_, detail in plan if str(detail).startswith("SCAN")]
    assert scans == ["SCAN a USING INDEX answer_by_not_counted_reason"]
