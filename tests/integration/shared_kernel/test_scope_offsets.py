"""The deployments that an export's scope reaches, over the Field register's real file (UC-11).

The view that Annotation's and Media's queries read gives each deployment of the scope with the
offset of its clock, and leaves out what a coordinator deleted (D-390).
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import ExportScope
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, SurveyId
from pacha.shared_kernel.views import DeploymentView
from tests.support.export_scope import EAST, SURVEY, WEST, update
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import OFFSET, SEASON, arrange_season


def _reached(files: ModuleFiles, scope: ExportScope) -> dict[uuid.UUID, dt.timedelta]:
    view = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    return dict(view.offsets_in_scope(scope))  # type: ignore[arg-type]  # A DeploymentId is a UUID.


def _season(tmp_path: Path) -> ModuleFiles:
    files = ModuleFiles(tmp_path)
    arrange_season(files)
    return files


def test_a_survey_reaches_each_deployment_it_holds_with_the_offset_of_its_clock(
    tmp_path: Path,
) -> None:
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None)

    assert _reached(_season(tmp_path), scope) == {SEASON.east: OFFSET, SEASON.west: OFFSET}


def test_a_deployment_that_the_scope_names_by_itself_is_reached_without_its_survey(
    tmp_path: Path,
) -> None:
    scope = ExportScope(surveys=frozenset(), deployments=frozenset({WEST}), period=None)

    assert _reached(_season(tmp_path), scope) == {SEASON.west: OFFSET}


def test_a_deleted_survey_reaches_no_deployment_by_itself(tmp_path: Path) -> None:
    files = _season(tmp_path)
    update(
        files,
        Module.FIELD_REGISTER,
        "survey",
        SEASON.survey,
        deleted_at=dt.datetime(2025, 5, 1, tzinfo=dt.UTC),
    )
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None)

    assert not _reached(files, scope)


def test_a_deleted_deployment_is_never_reached(tmp_path: Path) -> None:
    files = _season(tmp_path)
    update(
        files,
        Module.FIELD_REGISTER,
        "deployment",
        SEASON.east,
        deleted_at=dt.datetime(2025, 5, 1, tzinfo=dt.UTC),
    )
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset({EAST}), period=None)

    assert _reached(files, scope) == {SEASON.west: OFFSET}


def test_an_empty_scope_reaches_nothing(tmp_path: Path) -> None:
    scope = ExportScope(surveys=frozenset(), deployments=frozenset(), period=None)

    assert not _reached(_season(tmp_path), scope)


def test_a_survey_and_a_deployment_that_the_file_lacks_are_named(tmp_path: Path) -> None:
    files = _season(tmp_path)
    view = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    lacking_survey, lacking_deployment = (
        SurveyId(uuid.UUID(int=998)),
        DeploymentId(uuid.UUID(int=999)),
    )
    scope = ExportScope(
        surveys=frozenset({SURVEY, lacking_survey}),
        deployments=frozenset({EAST, lacking_deployment}),
        period=None,
    )

    assert view.missing_in(scope) == (frozenset({lacking_survey}), frozenset({lacking_deployment}))


def test_a_deleted_survey_still_counts_as_held(tmp_path: Path) -> None:
    files = _season(tmp_path)
    deleted = dt.datetime(2025, 5, 1, tzinfo=dt.UTC)
    update(files, Module.FIELD_REGISTER, "survey", SEASON.survey, deleted_at=deleted)
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None)

    assert DeploymentView(files.owner_file(Module.FIELD_REGISTER)).missing_in(scope) == (
        frozenset(),
        frozenset(),
    )
