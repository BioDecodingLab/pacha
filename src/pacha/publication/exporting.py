"""The small questions of an export that no single operation owns.

``Publication.export_package`` reads the views, builds one package for each sampling design and
writes them. The functions here answer the small questions of that script: who the package credits,
what its metadata say, when a running camera ends, how a failure shows in the list of background
work and what a refusal says. The operation then reads as the steps of the design's sequence
diagram (UC-11 main.3, main.4; Q1 to Q8).
"""

import dataclasses
import datetime as dt
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from typing import Final

from pacha.publication.checks import Problem
from pacha.publication.domain import PublishedPackage
from pacha.publication.metadata import Contributor, Licences, PackageMetadata, PublishedVersion
from pacha.publication.places import places_of
from pacha.publication.rows import DeploymentRow, PackageSources
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.identifiers import RuleVersionNumber, SurveyId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.work import TaskProgress

_PROBLEMS_SHOWN: Final = 5
"""How many problems a refusal names; the coordinator fixes them and exports again (UC-11 E3)."""

_CONTRIBUTORS: Final = (
    "SELECT DISTINCT name, role FROM field_register.contributor"
    " WHERE removed_at IS NULL AND name IS NOT NULL AND list_contains(?::VARCHAR[], survey)"
    " ORDER BY name, role"
)


class ExportStopped(Exception):  # noqa: N818  # It is no error: the coordinator cancelled the export.
    """The coordinator cancelled the export, so it stops at the next safe point (UC-50 E2)."""


@contextmanager
def showing_failure(progress: TaskProgress) -> Iterator[None]:
    """Show in the list of background work why a step of an export failed, and let the error go on.

    Both steps that run on the core's thread use it: the start of the export, which refuses what
    it can check before the work goes apart, and the end, which appends the records. The work
    apart reports its own failure, since it may not write the list (UC-50 E2).

    Args:
        progress: The export's report in the list.

    Yields:
        Nothing; the block is the step.

    Raises:
        Exception: The error that stopped the step, after the list shows it.
    """
    try:
        yield
    except Exception as error:
        progress.fail(str(error))
        raise


def contributors_of(session: CopiedTables, surveys: Iterable[SurveyId]) -> tuple[Contributor, ...]:
    """Read the people and institutions that the surveys of a package credit by name (D-762).

    A contributor whom a member's name stands for has no typed name here, and stays out until the
    task that reads the people's names gives it (P1-NAMES).

    Args:
        session: The modules' files as they stood when the session opened; the Field register's
            holds the contributors.
        surveys: The surveys that the package holds.

    Returns:
        Each name with its role, each pair once, in the alphabetical order of the names, so two
        exports of one season write one descriptor.
    """
    rows = session.execute(_CONTRIBUTORS, [[str(survey) for survey in surveys]]).fetchall()
    return tuple(Contributor(str(name), str(role)) for name, role in rows)


def metadata_of(
    request: ExportRequest,
    *,
    contributors: tuple[Contributor, ...],
    rule: RuleVersionNumber,
    created: dt.datetime,
    published: PublishedVersion | None,
) -> PackageMetadata:
    """Gather what the descriptor needs beyond the rows of one package.

    Args:
        request: The export's request, which gives the title, the licences and the level.
        contributors: The people and institutions that the package credits.
        rule: The version of the consensus rule in force, which «classifiedBy» names.
        created: The moment of the export.
        published: The version of a package for publication, or None for an internal package.

    Returns:
        The metadata. «classifiedBy» names the method and never a person (UC-11 V1).
    """
    return PackageMetadata(
        title=request.title,
        contributors=contributors,
        licences=Licences(data=request.data_licence, media=request.media_licence),
        evidence_level=request.evidence_level,
        classified_by=f"PACHA, regla de consenso v{rule}",
        created=created,
        published=published,
        places=places_of(request),
    )


def published_version(package: PublishedPackage) -> PublishedVersion:
    """Give the version that a package's descriptor names, as PACHA keeps it (Q2, Q6).

    Args:
        package: The published package.

    Returns:
        Its identifier, its number and the package it is a new version of.
    """
    return PublishedVersion(
        package=package.id, number=package.version_number, earlier=package.new_version_of
    )


def is_publication(request: ExportRequest) -> bool:
    """Tell whether the request's packages are for publication, so that they take a number."""
    return request.purpose is ExportPurpose.PUBLICATION


def ended_at(sources: PackageSources, moment: dt.datetime) -> PackageSources:
    """End each deployment that still runs at the moment of the export.

    Camtrap DP requires every deployment to end, and a camera that still runs has no end of its
    own. The package says that it worked until the export (UC-11 main.1).

    Args:
        sources: The rows of the package.
        moment: The moment of the export.

    Returns:
        The rows, with the end of each running deployment set to the moment.
    """
    return dataclasses.replace(
        sources, deployments=tuple(_ended(item, moment) for item in sources.deployments)
    )


def _ended(deployment: DeploymentRow, moment: dt.datetime) -> DeploymentRow:
    """End one deployment at the moment when it has no end."""
    if deployment.period.end is not None:
        return deployment
    return dataclasses.replace(
        deployment, period=Interval(deployment.period.start, max(moment, deployment.period.start))
    )


def refusal_text(problems: Collection[Problem]) -> str:
    """Say where a package breaks the rules, in the first few problems.

    Args:
        problems: The problems, in the order the check found them.

    Returns:
        The problems in one text, with the number of those left out.
    """
    shown = "; ".join(problem.text for problem in list(problems)[:_PROBLEMS_SHOWN])
    left = len(problems) - _PROBLEMS_SHOWN
    return shown if left <= 0 else f"{shown}; and {left} more"
