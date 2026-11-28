"""Tests of the tool that writes the local API's OpenAPI document for the window.

One build of the document took 9 to 24 s on the node, and these tests made eight. They now
share the build of ``tests.support.disclosure.local_api_text``, one per test process, and only
the test of two runs builds the document again. The tests of the check give ``main`` the shared
build, since they test how ``main`` writes and compares a file (D-1119).
"""

import json
from pathlib import Path

import pytest

import tools.openapi_document
from pacha.local_api.operations import catalog_operations
from tests.support.disclosure import local_api_text
from tools.openapi_document import main, openapi_document


@pytest.fixture
def built_once(monkeypatch: pytest.MonkeyPatch) -> str:
    """Make ``main`` take the process's shared build of the document.

    Returns:
        The shared build.
    """
    monkeypatch.setattr(tools.openapi_document, "openapi_document", local_api_text)
    return local_api_text()


def test_the_document_names_the_local_api_and_one_address_per_operation() -> None:
    document = json.loads(local_api_text())

    assert document["info"]["title"] == "PACHA local API"
    assert document["openapi"].startswith("3.")
    # Each operation of the catalog has exactly one address (S1 of D-1061).
    assert len(document["paths"]) == len(catalog_operations())


def test_two_runs_give_the_same_bytes() -> None:
    assert openapi_document() == local_api_text()


def test_the_check_passes_on_a_document_just_written(tmp_path: Path, built_once: str) -> None:
    path = tmp_path / "openapi.json"

    written = main([str(path)])
    checked = main(["--check", str(path)])

    assert (written, checked) == (0, 0)
    assert path.read_text(encoding="utf-8") == built_once


@pytest.mark.usefixtures("built_once")
def test_the_check_fails_on_a_stale_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "openapi.json"
    path.write_text('{"paths": {"/old_address": {}}}\n', encoding="utf-8")

    result = main(["--check", str(path)])

    assert result == 1
    assert "differs from the local API" in capsys.readouterr().err


@pytest.mark.usefixtures("built_once")
def test_the_check_fails_when_the_document_is_missing(tmp_path: Path) -> None:
    assert main(["--check", str(tmp_path / "missing.json")]) == 1


@pytest.mark.parametrize("arguments", [[], ["--check"], ["a.json", "b.json"]])
def test_wrong_arguments_print_the_usage(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == 2
    assert "usage:" in capsys.readouterr().err
