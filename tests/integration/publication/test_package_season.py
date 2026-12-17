"""The package of an invented season, staged and validated (UC-11 main.4, E3).

The season sits in the real SQLite files of the Field register, Media and Annotation, and the
reads of the export turn it into the sources of one package. The tests write that package with the
real writer, validate it with the real ``frictionless`` and the copy of Camtrap DP 1.0.2, and
refuse every connection, so a check that fetched a schema would fail (QA-7, C17 of D-1066, D-1119).
"""

import dataclasses
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.publication.checks import validate_package
from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.rows import PackageSources
from pacha.publication.sources import read_packages
from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import ExportScope
from pacha.shared_kernel.enumerations import EvidenceLevel
from pacha.shared_kernel.identifiers import SurveyId
from tests.support.package_sources import METADATA
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON

pytestmark = pytest.mark.usefixtures("offline")


@pytest.fixture
def season(tmp_path: Path, duckdb_extensions: Path) -> Iterator[PackageSources]:
    """The sources of the one package that the invented season's survey reaches."""
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        scope = ExportScope(
            surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
        )
        designs = world.deployments().sampling_designs_of(scope)
        ((_, package),) = read_packages(
            world.analysis_files(duckdb_extensions),
            scope,
            designs,
            level=EvidenceLevel.FINAL_FIELDS,
            automated=NO_AUTOMATION,
        ).items()
        yield package


def test_the_package_of_the_season_validates_without_the_network(
    season: PackageSources, tmp_path: Path
) -> None:
    with Staging(tmp_path / "staging").export() as export:
        staged = export.add(season, METADATA)

        assert not staged.problems
        assert validate_package(staged.folder) == ()


def test_a_camera_tilt_of_120_degrees_fails_the_validation_and_names_its_deployment(
    season: PackageSources, tmp_path: Path
) -> None:
    first, second = season.deployments
    tilted = dataclasses.replace(second, camera=dataclasses.replace(second.camera, tilt=120.0))
    sources = dataclasses.replace(season, deployments=(first, tilted))

    with Staging(tmp_path / "staging").export() as export:
        staged = export.add(sources, METADATA)

    assert not staged.valid
    (problem,) = staged.problems
    assert (problem.file, problem.row, problem.field) == ("deployments.csv", 3, "cameraTilt")
    assert problem.subject == f"deployment {second.code}"
