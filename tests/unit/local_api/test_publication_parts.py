"""The folder from which the core loads DuckDB's sqlite extension (C17 of D-1066)."""

from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.publication_parts import duckdb_extensions_folder

_DATA: Final = Path("/home/ana/core")
_INSTALLED: Final = "/opt/PACHA/resources/duckdb-extensions"


@pytest.mark.parametrize(
    ("environment", "folder"),
    [
        pytest.param(
            {"PACHA_DUCKDB_EXTENSIONS": _INSTALLED}, Path(_INSTALLED), id="the-window-names-one"
        ),
        pytest.param({}, _DATA / "duckdb-extensions", id="no-variable"),
        pytest.param(
            {"PACHA_DUCKDB_EXTENSIONS": ""}, _DATA / "duckdb-extensions", id="an-empty-variable"
        ),
    ],
)
def test_the_core_takes_the_folder_that_the_window_names_or_else_the_data_folder_s(
    environment: dict[str, str], folder: Path
) -> None:
    chosen = duckdb_extensions_folder(environment, _DATA)

    assert chosen == folder
