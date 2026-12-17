"""A package of generated deployments either validates or names each value outside the standard.

Camtrap DP bounds a latitude, a longitude, a camera tilt, a heading and a height. The test hands
the writer deployments whose values may leave those bounds, validates the package that comes out,
and expects the validation to name exactly the deployments whose values break one (QA-7, UC-11 E3).
"""

import dataclasses
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.publication.camtrap_dp import write_package
from pacha.publication.checks import validate_package
from pacha.publication.rows import DeploymentRow
from pacha.shared_kernel.dtos import Position
from tests.support.package_sources import METADATA, deployment, sources

_FEW = st.integers(min_value=1, max_value=4)
_DEGREES = st.integers(min_value=-200, max_value=500)


@st.composite
def _deployments(draw: st.DrawFn) -> tuple[DeploymentRow, ...]:
    """Draw up to four deployments, whose measures may lie outside what Camtrap DP allows."""
    rows = []
    for number in range(1, draw(_FEW) + 1):
        base = deployment(number)
        rows.append(
            dataclasses.replace(
                base,
                camera=dataclasses.replace(
                    base.camera,
                    tilt=float(draw(_DEGREES)),
                    heading=float(draw(_DEGREES)),
                    height=draw(st.integers(min_value=-5, max_value=40)) / 2,
                ),
                station=dataclasses.replace(
                    base.station,
                    generalised_position=Position(
                        latitude=draw(st.integers(min_value=-120, max_value=120)) / 1.0,
                        longitude=draw(st.integers(min_value=-200, max_value=200)) / 1.0,
                    ),
                ),
            )
        )
    return tuple(rows)


def _breaks_the_standard(row: DeploymentRow) -> bool:
    place = row.station.generalised_position
    assert place is not None
    return (
        not -90 <= (row.camera.tilt or 0) <= 90
        or not 0 <= (row.camera.heading or 0) <= 360
        or (row.camera.height or 0) < 0
        or not -90 <= place.latitude <= 90
        or not -180 <= place.longitude <= 180
    )


@settings(max_examples=20)
@given(_deployments())
def test_a_package_validates_or_names_each_deployment_with_a_value_outside_the_standard(
    rows: tuple[DeploymentRow, ...],
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        write_package(Path(folder), sources(deployments=rows), METADATA)
        problems = validate_package(Path(folder))

    named = {problem.subject for problem in problems if problem.file == "deployments.csv"}
    breaking = {f"deployment {row.code}" for row in rows if _breaks_the_standard(row)}
    assert named == breaking
    assert bool(problems) == bool(breaking)
