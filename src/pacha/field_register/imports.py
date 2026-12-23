"""How the register plans the deployments of an import from the entries of a period.

A coordinator imports the register for a period, checks the deployments that PACHA builds, and
confirms them (UC-13 V9). The preview and the confirmation build the same plan from the same
entries, so each planned deployment and each doubt takes an identifier computed from the entries
themselves: the confirmation names the deployments and doubts that the preview showed, and two
computers that plan the same entries name them alike (D-647, D-652).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Collection, Iterator, Sequence
from typing import Final

from pacha.field_register.domain import Entry
from pacha.field_register.entries import EntryDeployment, build_deployment, entry_order
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction, VisitAnswerKind
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    ImportDoubtId,
    VisitId,
)
from pacha.shared_kernel.values import Interval

PLAN_NAMESPACE: Final = uuid.UUID("9b0f3c2e-5d41-4c8a-a7e6-1f2d3c4b5a69")
"""The namespace of the name-based identifiers of planned deployments and doubts."""

NEEDED_MEANINGS: Final = frozenset(
    {VisitAnswerKind.ACTION, VisitAnswerKind.DATE_AND_TIME, VisitAnswerKind.CAMERA}
)
"""The answers that every deployment needs, so a form mapping must match each (D-650, UC-13 E8)."""

# The actions of one deployment's own entries. A swap or a relocation ends one deployment and
# starts another at once (D-649, D-613); the plan leaves those entries to the preview's doubts.
_OWN_ACTIONS: Final = frozenset(
    {VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL}
)

ENDING_ACTIONS: Final = frozenset({VisitAction.RETRIEVAL, VisitAction.SWAP, VisitAction.RELOCATION})
"""The actions whose visit takes the camera out and ends its deployment (D-649, D-613)."""


@dataclasses.dataclass(frozen=True, kw_only=True)
class PlannedDeployment:
    """One deployment that the entries of an import describe, before PACHA records it.

    Attributes:
        id: The name-based identifier that the preview shows and the confirmation names.
        station_label: The station as the placement's entry types it, which the import reads as
            the station's code (Q9 of confirm_import).
        built: The deployment with its visits, as the five rules of D-652 build it.
        missing_retrieval: Whether the camera's next placement comes with no retrieval before
            it, which leaves this deployment without its end (UC-13 E14).
    """

    id: DeploymentId
    station_label: str
    built: EntryDeployment
    missing_retrieval: bool

    def doubt(self) -> ImportDoubtId | None:
        """Give the doubt that the deployment carries, if any.

        Returns:
            The identifier of its missing-retrieval doubt; None when it has none.
        """
        return doubt_id(DoubtKind.MISSING_RETRIEVAL, self.id) if self.missing_retrieval else None


def planned_id(entries: Collection[Entry]) -> DeploymentId:
    """Give the identifier of the deployment that these entries build.

    Args:
        entries: The deployment's entries, in any order.

    Returns:
        A UUID named by the entries' Epicollect identifiers, so the same entries always give it.
    """
    names = "|".join(sorted(entry.identifier for entry in entries))
    return DeploymentId(uuid.uuid5(PLAN_NAMESPACE, f"deployment|{names}"))


def doubt_id(kind: DoubtKind, deployment: DeploymentId) -> ImportDoubtId:
    """Give the identifier of a doubt about a deployment, planned or already recorded.

    Args:
        kind: The case of the doubt.
        deployment: The deployment that the doubt concerns.

    Returns:
        A UUID named by the case and the deployment.
    """
    return ImportDoubtId(uuid.uuid5(PLAN_NAMESPACE, f"{kind.value}|{deployment}"))


def plan_import(entries: Collection[Entry], utc_offset: dt.timedelta) -> list[PlannedDeployment]:
    """Plan the deployments that the entries of a period describe (D-647, D-649, D-652).

    Each camera's entries go in the order of their moments (rule 1). A placement opens a
    deployment, revisions join it, and a retrieval closes it. A placement that meets an open
    deployment of its camera opens the next one, and the earlier one carries a missing-retrieval
    doubt (UC-13 E14). The plan leaves out the entries that no placement opens, swaps and
    relocations, which the preview shows with their doubts (``import_doubts.walk_import``).

    Args:
        entries: The entries that Epicollect gives for the import's period.
        utc_offset: The offset of the import's deployments from UTC, such as minus five hours.

    Returns:
        The planned deployments, by camera label and then by start.
    """
    by_camera: dict[str, list[Entry]] = {}
    for entry in entries:
        by_camera.setdefault(entry.camera_label, []).append(entry)
    plan: list[PlannedDeployment] = []
    for label in sorted(by_camera):
        ordered = sorted(by_camera[label], key=lambda e: entry_order(e, utc_offset))
        runs = list(_runs(ordered))
        for number, (run, closed) in enumerate(runs):
            # Only a later placement shows that the deployment ended; the last open run of a
            # camera is a deployment that still runs.
            later = number + 1 < len(runs)
            plan.append(
                PlannedDeployment(
                    id=planned_id(run),
                    station_label=run[0].station_name,
                    built=build_deployment(run, utc_offset),
                    missing_retrieval=later and not closed,
                )
            )
    return plan


def _runs(ordered: Sequence[Entry]) -> Iterator[tuple[list[Entry], bool]]:
    """Split one camera's ordered entries into deployments, each with whether a retrieval ends."""
    run: list[Entry] = []
    for entry in ordered:
        if entry.action not in _OWN_ACTIONS:
            continue
        if entry.action is VisitAction.PLACEMENT:
            if run:
                yield run, False
            run = [entry]
        elif run:
            run.append(entry)
            if entry.action is VisitAction.RETRIEVAL:
                yield run, True
                run = []
    if run:
        yield run, False


def visit_doubt_id(kind: DoubtKind, visit: VisitId, camera: CameraId) -> ImportDoubtId:
    """Give the identifier of a doubt about a recorded visit that moves to another camera.

    Args:
        kind: The case of the doubt.
        visit: The visit that the doubt concerns.
        camera: The camera that the visit moves to, so her resolution of one camera's doubt
            never accepts another's.

    Returns:
        A UUID named by the case, the visit and the camera.
    """
    return ImportDoubtId(uuid.uuid5(PLAN_NAMESPACE, f"{kind.value}|{visit}|{camera}"))


def rebuilt_period(
    period: Interval[dt.datetime],
    visits: Sequence[tuple[VisitAction, dt.datetime]],
    end_date: dt.datetime | None,
    *,
    visit_gave_end: bool,
) -> Interval[dt.datetime]:
    """Give the dates of a deployment rebuilt from the visits that remain (UC-13 V14.3, V16.3).

    The deployment runs from its placement to its last visit that takes the camera out (D-649,
    D-652). A deployment that keeps no placement keeps its start, which a card's first photo or
    her date gave (rule 3). One that keeps no such visit takes the end date she gave for the
    doubt. Without her date, it runs on when a visit of its own gave its end, and keeps an end
    that no visit gave, such as a theft's.

    Args:
        period: The deployment's dates before the change.
        visits: The action and the moment of each visit that remains.
        end_date: The end date of her resolution of the deployment's missing retrieval; None
            when she gave none.
        visit_gave_end: Whether one of the deployment's visits, before the change, gave its end.

    Returns:
        The rebuilt dates.
    """
    placements = [moment for action, moment in visits if action is VisitAction.PLACEMENT]
    endings = [moment for action, moment in visits if action in ENDING_ACTIONS]
    start = min(placements, default=period.start)
    if endings:
        return Interval(start, max(endings))
    if end_date is not None:
        return Interval(start, end_date)
    return Interval(start, None if visit_gave_end else period.end)
