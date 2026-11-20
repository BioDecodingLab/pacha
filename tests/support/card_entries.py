"""Invented scenes for the queries of the import screen that the Field register answers.

A card's visit: CAM 207 stands at station ST22 from 15 May 2026, and its revision of 8 September
2026 took card ST22_R5 out. A station's entries: CAM 301 at ST22 was placed on 27 February 2026,
revised on 28 March and 7 May, and retrieved working on 2 July, the dates of UC-14 V11, with a
later placement on 3 July that starts its next deployment.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.domain import Entry
from pacha.field_register.tables import VisitRow
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, EpicollectEntryId, StationId, VisitId
from tests.support.field_register import (
    COORDINATOR,
    UTC_MINUS_5,
    RegisterWorld,
    card_record,
    entry,
    new_visit,
    typed_time,
)

CARD: Final = "ST22_R5"
"""The card folder's name that the revision took out."""

REVISED_AT: Final = dt.datetime(2026, 9, 8, 15, 0, tzinfo=dt.UTC)
"""The revision's moment: 10:00 at the station, on UTC minus five."""

FIRST_PHOTO: Final = dt.datetime(2026, 3, 1, 9, 0, tzinfo=dt.timezone(UTC_MINUS_5))
"""The first photo of the card of UC-14 V11, after the placement of 27 February 2026."""


def revision_holding_card(world: RegisterWorld, label: str = CARD) -> tuple[DeploymentId, VisitId]:
    """Place CAM 207 at ST22, revise it on 8 September 2026 and let the revision take a card out.

    The card's record reaches the register as Media's import writes it, so the revision holds
    the card (reactions.CardTakenOut).

    Args:
        world: The register.
        label: The card folder's name.

    Returns:
        The deployment and the revision.
    """
    deployment = world.deployment(world.camera(), frozenset({world.survey()}))
    world.service.add_visit_by_hand(
        COORDINATOR, deployment, new_visit(VisitAction.REVISION, REVISED_AT)
    )
    (row,) = world.rows(
        VisitRow,
        VisitRow.deployment == str(deployment),
        VisitRow.action == VisitAction.REVISION.value,
    )
    revision = VisitId(uuid.UUID(row.id))
    world.outbox.append(card_record(world, label, revision))
    return deployment, revision


def station_entries() -> list[Entry]:
    """Give the five entries of CAM 301 at ST22, in an order other than their visits'."""
    return [
        entry(4, VisitAction.RETRIEVAL, typed_time(2026, 7, 2, 11, 30), camera_label="CAM 301"),
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 2, 27, 9, 15), camera_label="CAM 301"),
        entry(3, VisitAction.REVISION, typed_time(2026, 5, 7, 10, 0), camera_label="CAM 301"),
        entry(2, VisitAction.REVISION, typed_time(2026, 3, 28, 10, 0), camera_label="CAM 301"),
        entry(5, VisitAction.PLACEMENT, typed_time(2026, 7, 3, 9, 0), camera_label="CAM 301"),
    ]


def put_entries(world: RegisterWorld) -> StationId:
    """Place CAM 207 at ST22 and put the five entries of CAM 301 at that station.

    Args:
        world: The register.

    Returns:
        The station, ST22.
    """
    station = world.station_of(world.deployment(world.camera(), frozenset({world.survey()})))
    world.epicollect.add(*station_entries(), station=station)
    return station


def entry_id(number: int) -> EpicollectEntryId:
    """Give the identifier of the scene's entry with this number."""
    return EpicollectEntryId(f"5f1c2e9a-0000-4000-8000-{number:012d}")
