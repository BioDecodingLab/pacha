"""Tests of the helper that arranges rows in any module's own file before its commands exist."""

import uuid

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.files import Module
from tests.support.module_files import OPENERS, TABLES, ModuleFiles


def test_the_helper_knows_the_opener_and_the_tables_of_every_module() -> None:
    assert set(OPENERS) == set(Module)
    assert {module: tables.module for module, tables in TABLES.items()} == {
        module: module for module in Module
    }


def test_a_row_without_an_id_takes_a_new_uuid(module_files: ModuleFiles) -> None:
    identifiers = module_files.arrange(
        Module.MEDIA, "card", {"label": "CARD 7"}, {"label": "CARD 8"}
    )

    assert len({uuid.UUID(identifier).version for identifier in identifiers}) == 1
    assert identifiers[0] != identifiers[1]


def test_a_column_left_out_takes_a_neutral_value_of_its_type(module_files: ModuleFiles) -> None:
    module_files.arrange(Module.MEDIA, "card", {"id": "card-1", "backed_up": True})

    rows = module_files.owner_file(Module.MEDIA).rows(
        "SELECT label, backed_up, awaits_answer, grouping_interval FROM card"
    )

    assert rows == [("", 1, 0, None)]


def test_a_value_that_the_table_refuses_fails_the_arrangement(module_files: ModuleFiles) -> None:
    with pytest.raises(sqlcipher.IntegrityError, match="CHECK constraint failed"):
        module_files.arrange(Module.MEDIA, "card", {"id": "card-1", "backed_up": 2})
