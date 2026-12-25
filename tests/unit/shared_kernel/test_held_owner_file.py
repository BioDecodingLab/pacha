"""An owner's file held open for a reader of many records (``OwnerFile.held_open``).

The core holds Annotation's file open for the Desktop shell's audience while Annotation keeps
writing it, so the reader must find each new commit and must never write (D-1038, D-1057).
"""

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.files import Module
from tests.support.module_files import ModuleFiles

_COUNT = "SELECT COUNT(*) FROM reopened_field"


def test_a_held_file_reads_what_its_owner_committed_after_it_was_opened(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.ANNOTATION)
    with module_files.owner_file(Module.ANNOTATION).held_open() as held:
        before = held.rows(_COUNT, ())
        module_files.arrange(Module.ANNOTATION, "reopened_field", {"record": "r", "authors": "[]"})

        assert (before, held.rows(_COUNT, ())) == ([(0,)], [(1,)])


def test_a_held_file_refuses_a_write_and_closes_at_the_end_of_its_block(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.ANNOTATION)
    with (
        module_files.owner_file(Module.ANNOTATION).held_open() as held,
        pytest.raises(sqlcipher.OperationalError, match="readonly"),
    ):
        held.rows("DELETE FROM reopened_field", ())
    with pytest.raises(sqlcipher.ProgrammingError, match="closed"):
        held.rows(_COUNT, ())
