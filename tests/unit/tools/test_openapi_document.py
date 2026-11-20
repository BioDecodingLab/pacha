"""Tests of the tool that writes the local API's OpenAPI document for the window."""

import json
from pathlib import Path

import pytest

from pacha.local_api.operations import catalog_operations
from tools.openapi_document import main, openapi_document


def test_the_document_names_the_local_api_and_one_address_per_operation() -> None:
    document = json.loads(openapi_document())

    assert document["info"]["title"] == "PACHA local API"
    assert document["openapi"].startswith("3.")
    # Each operation of the catalog has exactly one address (S1 of D-1061).
    assert len(document["paths"]) == len(catalog_operations())


def test_two_runs_give_the_same_bytes() -> None:
    assert openapi_document() == openapi_document()


def test_the_check_passes_on_a_document_just_written(tmp_path: Path) -> None:
    path = tmp_path / "openapi.json"

    written = main([str(path)])
    checked = main(["--check", str(path)])

    assert (written, checked) == (0, 0)
    assert path.read_text(encoding="utf-8") == openapi_document()


def test_the_check_fails_on_a_stale_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "openapi.json"
    path.write_text('{"paths": {"/old_address": {}}}\n', encoding="utf-8")

    result = main(["--check", str(path)])

    assert result == 1
    assert "differs from the local API" in capsys.readouterr().err


def test_the_check_fails_when_the_document_is_missing(tmp_path: Path) -> None:
    assert main(["--check", str(tmp_path / "missing.json")]) == 1


@pytest.mark.parametrize("arguments", [[], ["--check"], ["a.json", "b.json"]])
def test_wrong_arguments_print_the_usage(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == 2
    assert "usage:" in capsys.readouterr().err
