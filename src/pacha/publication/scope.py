"""The rules for which deployments a package holds and how a period cuts them (UC-11 main.1).

The rules are pure functions of values, so a test checks them without a file. Camtrap DP holds one
sampling design in each package, so PACHA writes one package for each design of the chosen surveys,
and a deployment goes once into the package of each design that reaches it (D-761, D-766).
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.identifiers import DeploymentId, SurveyId
from pacha.shared_kernel.values import Interval


@dataclass(frozen=True, slots=True)
class Cut:
    """A deployment's dates after the export's period cut them (D-764).

    Attributes:
        period: The dates that remain, in UTC. The end is None while the camera still runs and
            no period cuts it.
        partial: Whether the period moved an edge of the deployment's own dates.
    """

    period: Interval[dt.datetime]
    partial: bool


def period_window(days: Period, utc_offset: dt.timedelta) -> tuple[dt.datetime, dt.datetime]:
    """Give the first and the last instant of a period of days, as a deployment's clock reads them.

    A coordinator picks days, and a deployment's photos carry the times of its own offset from UTC,
    so the period starts at the deployment's midnight of its first day and ends at the last
    microsecond of its last day (QA-7). Both days belong to the period.

    Args:
        days: The first and the last day of the export's period.
        utc_offset: The offset from UTC at which the deployment writes its times.

    Returns:
        The first and the last instant of the period, in UTC.
    """
    zone = dt.timezone(utc_offset)
    first = dt.datetime.combine(days.start, dt.time.min, tzinfo=zone)
    last = dt.datetime.combine(days.end, dt.time.max, tzinfo=zone)
    return first.astimezone(dt.UTC), last.astimezone(dt.UTC)


def cut_to_period(
    dates: Interval[dt.datetime], utc_offset: dt.timedelta, days: Period | None
) -> Cut | None:
    """Cut a deployment's dates at the edges of the export's period, and say whether it cut them.

    A deployment that shares no instant with the period gives no cut, and the package leaves it
    out. A deployment that lies inside the period keeps its dates and is not partial (D-764).

    Args:
        dates: The deployment's own dates in UTC, with no end while the camera runs.
        utc_offset: The offset from UTC at which the deployment writes its times.
        days: The export's period, or None for no period.

    Returns:
        The cut, or None when the deployment lies outside the period.
    """
    if days is None:
        return Cut(dates, partial=False)
    first, last = period_window(days, utc_offset)
    start = max(dates.start, first)
    end = last if dates.end is None else min(dates.end, last)
    if start > end:
        return None
    return Cut(Interval(start, end), partial=start != dates.start or end != dates.end)


def deployments_by_design(
    designs: Mapping[SamplingDesign, frozenset[SurveyId]],
    holders: Iterable[tuple[SurveyId, DeploymentId]],
    scope: ExportScope,
) -> dict[SamplingDesign, tuple[DeploymentId, ...]]:
    """Give the deployments that the package of each design holds, each deployment once.

    A deployment goes into the package of a design when a survey of that design holds it and either
    the scope chose that survey or chose the deployment by itself. A deployment that two chosen
    surveys of one design hold goes once into that design's package, and a deployment that surveys
    of two designs hold goes once into each (D-761, D-766).

    Args:
        designs: The surveys of each design that the scope reaches, as the Field register's view
            groups them.
        holders: One pair for each deployment of a survey, so a deployment of two surveys appears
            twice.
        scope: The surveys and the deployments that the coordinator chose.

    Returns:
        The deployments of each design in the order of their identifiers. A design that no
        deployment reaches holds none.
    """
    found: dict[SamplingDesign, set[DeploymentId]] = defaultdict(set)
    design_of = {survey: design for design, surveys in designs.items() for survey in surveys}
    for survey, deployment in holders:
        design = design_of.get(survey)
        if design is not None and (survey in scope.surveys or deployment in scope.deployments):
            found[design].add(deployment)
    return {design: tuple(sorted(found[design], key=str)) for design in designs}


def other_designs(
    packages: Mapping[SamplingDesign, tuple[DeploymentId, ...]],
) -> dict[DeploymentId, frozenset[SamplingDesign]]:
    """Give, for each deployment, every design whose package holds it.

    A package subtracts its own design to name the other packages in a deployment's
    deploymentComments (UC-11 main.1).

    Args:
        packages: The deployments of each design, as ``deployments_by_design`` gives them.

    Returns:
        The designs of each deployment that some package holds.
    """
    designs: dict[DeploymentId, set[SamplingDesign]] = defaultdict(set)
    for design, deployments in packages.items():
        for deployment in deployments:
            designs[deployment].add(design)
    return {deployment: frozenset(found) for deployment, found in designs.items()}
