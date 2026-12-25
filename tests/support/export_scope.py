"""The invented season as the queries of the export's screen in Annotation and Media read it.

Three queries serve the export's screen outside Publication: the count of media that show people
and the list of species belong to Annotation, and the list of media missing from this computer to
Media (UC-11 E2.1, V1.1, E5.1). Each reads the season of tests/support/publication_season.py
through the kernel's real views, so a test arranges rows in the modules' files and reads them back
through the same views that the core wires (D-1038, D-1057).
"""

import uuid
from contextlib import closing
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.enumerations import FieldKind
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import DeploymentId, SurveyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, OwnerFile
from tests.contracts.operations.contract import Call
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import SEASON, Season, arrange_season

SURVEY: Final = SurveyId(SEASON.survey)
"""The season's survey, as a scope names it."""
EAST: Final = DeploymentId(SEASON.east)
"""The season's deployment at the open station."""
WEST: Final = DeploymentId(SEASON.west)
"""The season's deployment at the protected station."""
PERSON_MEDIUM: Final = SEASON.media[SEASON.person][0]
"""The medium of the third sequence, on which the season's person track draws its box."""
SENSITIVE_SPECIES: Final = SEASON.values["Mountain tapir"]
"""The species that the organisation's list marks sensitive."""
PERSON_TRACK: Final = uuid.UUID(int=4003)
"""The season's track of kind person."""


def season_scope(*, period: Period | None = None) -> ExportScope:
    """Give the scope of the season's survey, with the period that a test names.

    Args:
        period: The days that the export covers, or None for every day.

    Returns:
        The scope.
    """
    return ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=period)


def update(
    files: ModuleFiles, module: Module, table: str, identifier: object, **columns: object
) -> None:
    """Change columns of one row of a module's file, as a later act would.

    Args:
        files: The test's files.
        module: The module that owns the file.
        table: The table.
        identifier: The row's ``id``.
        **columns: Each column with its new value.
    """
    sets = ", ".join(f'"{name}" = ?' for name in columns)
    values = [to_column(value) for value in columns.values()]
    with closing(open_file(files.path(module))) as connection:
        # The names are the test's own literals, and the values travel as parameters.
        sql = f'UPDATE "{table}" SET {sets} WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed names only.
        connection.execute(sql, (*values, str(identifier)))
        connection.commit()


def arrange_scope_state(files: ModuleFiles) -> Season:
    """Write the season, a box of the person track, and the species field as the screen reads it.

    The person track draws one box on the third sequence's medium, and the species field takes the
    kind that the species list reads. The mountain tapir is marked sensitive, as the organisation's
    list holds it.

    Args:
        files: The test's files.

    Returns:
        The season's identifiers.
    """
    season = arrange_season(files)
    files.arrange(
        Module.ANNOTATION,
        "bounding_box",
        {"medium": PERSON_MEDIUM, "track": PERSON_TRACK, "observation": uuid.uuid4()},
    )
    update(
        files,
        Module.ANNOTATION,
        "observation_field",
        season.fields["Species"],
        kind=FieldKind.SPECIES,
    )
    update(files, Module.ANNOTATION, "species", SENSITIVE_SPECIES, sensitive=True)
    return season


def survey_exists(files: ModuleFiles, survey: object) -> bool:
    """Tell whether the Field register's file holds a survey.

    Args:
        files: The test's files.
        survey: The survey, as a call's argument gives it.

    Returns:
        Whether the file holds it.
    """
    return bool(
        files.owner_file(Module.FIELD_REGISTER).rows(
            'SELECT 1 FROM "survey" WHERE "id" = ?', (str(survey),)
        )
    )


def scope_exists(files: ModuleFiles, call: Call) -> bool:
    """Tell whether every survey of a call's scope exists in the Field register's file.

    Args:
        files: The test's files.
        call: A call whose ``scope`` argument the arrangement built with ``season_scope``.

    Returns:
        Whether the file holds each survey.
    """
    scope = call.arguments["scope"]
    assert isinstance(scope, ExportScope)  # The arrangement builds it.
    return all(survey_exists(files, survey) for survey in scope.surveys)


def media_view(folder: Path) -> MediaView:
    """Make Media's real view over the files of a folder, as the core wires it.

    Args:
        folder: The test's data folder.

    Returns:
        The view, which reads Media's file and the Field register's, opened read-only.
    """
    return MediaView(
        OwnerFile.of(folder, Module.MEDIA),
        BatchView(OwnerFile.of(folder, Module.ANNOTATION)),
        DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER)),
        local_store=folder / "media-store",
    )
