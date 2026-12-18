"""The staging folder finds the export of a request while it runs and keeps files on demand.

The destination receives only the request, so it finds the packages to copy through the staging
folder, and it must not find them once the export has ended (UC-11 E6, D-880).
"""

import logging
from pathlib import Path

import pytest

from pacha.publication.staging import KEPT_FOLDER, Staging
from pacha.shared_kernel.errors import InvalidInputError
from tests.support.package_sources import METADATA, request, sources


def test_the_export_of_a_request_is_found_while_it_runs_and_not_after(tmp_path: Path) -> None:
    staging = Staging(tmp_path / "staging")
    asked = request()

    with staging.export_for(asked) as export:
        assert staging.staged(asked) is export
        folder = export.add(sources(), METADATA).folder

    assert not folder.exists()
    with pytest.raises(LookupError, match="no export"):
        staging.staged(asked)


def test_the_exports_of_two_requests_stay_apart(tmp_path: Path) -> None:
    staging = Staging(tmp_path / "staging")
    first, second = request(title="First"), request(title="Second")

    with staging.export_for(first) as one, staging.export_for(second) as other:
        assert (staging.staged(first), staging.staged(second)) == (one, other)
        assert one is not other


def test_the_files_that_an_export_keeps_outlive_it_in_the_kept_folder_without_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    staging = Staging(tmp_path / "staging")

    with caplog.at_level(logging.WARNING), staging.export_for(request()) as export:
        package = export.add(sources(), METADATA)
        kept = staging.keep(export)

    assert kept.parent == tmp_path / "staging" / KEPT_FOLDER
    assert (kept / package.name / "datapackage.json").is_file()
    assert caplog.records == []


def test_a_second_export_of_a_request_that_still_runs_is_refused_and_leaves_the_first_alone(
    tmp_path: Path,
) -> None:
    staging = Staging(tmp_path / "staging")
    asked = request()

    with staging.export_for(asked) as first:
        with (
            pytest.raises(InvalidInputError, match="already running") as refused,
            staging.export_for(asked),
        ):
            pytest.fail("the second export of one request must not open")
        found = staging.staged(asked)

    assert refused.value.location == "request"
    assert found is first
    with pytest.raises(LookupError, match="no export"):
        staging.staged(asked)
    assert not list((tmp_path / "staging").iterdir())
