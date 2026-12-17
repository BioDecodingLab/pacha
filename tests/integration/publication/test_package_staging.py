"""The staging folder, where an export builds and validates its packages (UC-11 main.4, E3, E6).

Each test stages packages in a folder of its own and looks at what stays on disk, since the point
of staging is that nothing outlives the export and nothing reaches the destination early.
"""

import dataclasses
import logging
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.publication.staging import Staging
from pacha.shared_kernel.enumerations import SamplingDesign
from tests.support.package_sources import METADATA, deployment, sources

pytestmark = pytest.mark.usefixtures("offline")


def test_a_package_is_built_in_a_folder_of_its_name(tmp_path: Path) -> None:
    with Staging(tmp_path / "staging").export() as export:
        staged = export.add(sources(), METADATA)

        assert staged.name == "highland-survey-2025-simple-random"
        assert staged.folder.name == staged.name


def test_a_package_that_follows_the_standard_is_valid_and_one_that_breaks_it_is_not(
    tmp_path: Path,
) -> None:
    tilted = dataclasses.replace(
        deployment(), camera=dataclasses.replace(deployment().camera, tilt=120.0)
    )

    with Staging(tmp_path / "staging").export() as export:
        good = export.add(sources(), METADATA)
        bad = export.add(sources(deployments=(tilted,), design=SamplingDesign.TARGETED), METADATA)

        assert (good.valid, bad.valid) == (True, False)
        assert not good.problems
        assert len(bad.problems) == 1


def test_the_packages_of_one_export_with_different_designs_sit_side_by_side(
    tmp_path: Path,
) -> None:
    with Staging(tmp_path / "staging").export() as export:
        first = export.add(sources(design=SamplingDesign.SIMPLE_RANDOM), METADATA)
        second = export.add(sources(design=SamplingDesign.TARGETED), METADATA)

        assert first.folder.parent == second.folder.parent
        assert first.folder != second.folder


def test_two_packages_of_one_export_with_the_same_name_are_refused(tmp_path: Path) -> None:
    with Staging(tmp_path / "staging").export() as export:
        export.add(sources(), METADATA)

        with pytest.raises(FileExistsError):
            export.add(sources(), METADATA)


def test_the_export_folder_and_every_package_in_it_go_when_the_export_ends(tmp_path: Path) -> None:
    staging = tmp_path / "staging"

    with Staging(staging).export() as export:
        staged = export.add(sources(), METADATA)

    assert not staged.folder.exists()
    assert not list(staging.iterdir())


def test_the_export_folder_goes_too_when_the_export_ends_by_an_error(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    message = "the destination is full"

    def stage_then_fail() -> None:
        with Staging(staging).export() as export:
            export.add(sources(), METADATA)
            raise OSError(message)

    with pytest.raises(OSError, match=message):
        stage_then_fail()

    assert not list(staging.iterdir())


def test_two_exports_at_once_stage_in_folders_of_their_own(tmp_path: Path) -> None:
    staging = Staging(tmp_path / "staging")

    with staging.export() as one, staging.export() as other:
        first = one.add(sources(), METADATA)
        second = other.add(sources(), METADATA)

        assert first.folder != second.folder
        assert first.valid
        assert second.valid


def test_the_staging_folder_is_created_with_its_parents_when_it_does_not_exist(
    tmp_path: Path,
) -> None:
    staging = tmp_path / "data" / "exports" / "staging"

    with Staging(staging).export() as export:
        staged = export.add(sources(), METADATA)

        assert staged.folder.is_relative_to(staging)


def _refuse_every_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the system refuse to delete, as a locked file does, in the way `rmtree` reports it.

    The stand-in follows the contract of `shutil.rmtree`: with a handler for errors it calls the
    handler and returns; without one it raises, and `ignore_errors` hides the error.
    """

    def refuse(
        path: Path, *, ignore_errors: bool = False, onexc: Callable[..., object] | None = None
    ) -> None:
        failure = PermissionError("locked")
        if onexc is not None:
            onexc(shutil.rmtree, str(path / "deployments.csv"), failure)
        elif not ignore_errors:
            raise failure

    monkeypatch.setattr(shutil, "rmtree", refuse)


def test_a_folder_that_cannot_be_deleted_when_the_export_ended_well_is_logged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _refuse_every_delete(monkeypatch)

    with caplog.at_level(logging.WARNING), Staging(tmp_path / "staging").export() as export:
        staged = export.add(sources(), METADATA)

    assert [record.getMessage() for record in caplog.records] == [
        f"a staged export left {staged.folder.parent / 'deployments.csv'} behind: PermissionError"
    ]


def test_an_error_that_ends_the_export_still_surfaces_when_its_folder_cannot_be_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _refuse_every_delete(monkeypatch)
    message = "the destination is full"

    def stage_then_fail() -> None:
        with Staging(tmp_path / "staging").export() as export:
            export.add(sources(), METADATA)
            raise OSError(message)

    with caplog.at_level(logging.WARNING), pytest.raises(OSError, match=message):
        stage_then_fail()

    assert len(caplog.records) == 1
