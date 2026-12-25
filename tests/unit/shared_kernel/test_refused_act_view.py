"""Unit test of the view of the refused acts that a coordinator may count (D-1057, UC-10 E9.1).

The shell asks the view once for each refused act, on every computer and again at each replay, so
the read must cost the same however many records have arrived (QA-4). The integration tests of
the arrival check read the view's answers.
"""

import uuid
from contextlib import closing
from pathlib import Path

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import KEPT_BESIDE
from tests.support.module_files import ModuleFiles


def test_the_acts_kept_beside_one_are_found_without_a_scan_of_the_arrived_records(
    tmp_path: Path,
) -> None:
    files = ModuleFiles(tmp_path)
    files.create(Module.SYNCHRONISATION)
    path, act = files.path(Module.SYNCHRONISATION), str(uuid.UUID(int=1))

    with closing(open_file(path, read_only=True)) as connection:
        plan = connection.execute(f"EXPLAIN QUERY PLAN {KEPT_BESIDE}", (act,)).fetchall()

    # The query calls the refused acts «kept», and only they may be read whole. A scan of the
    # records took 52 s for a late file of 200 acts once a season of 640,000 had arrived.
    steps = [str(detail) for *_, detail in plan]
    assert [step for step in steps if step.startswith("SCAN")] == ["SCAN kept"], steps
