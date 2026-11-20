"""Invented cards whose camera clock failed during a deployment, for UC-14 E4 and E19.

A Given step adds the photos it describes to a ``ClockCard``, which numbers them as a camera
does, so the card's files keep the order of the steps. The visits use the deployment's offset of
UTC-5, so a visit typed at 10:00 sits at 15:00 UTC.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.identifiers import VisitId
from pacha.shared_kernel.views import Visit
from tests.support.media_world import CAMERA, DEPLOYMENT, UTC_MINUS_5, jpeg

REVISION: Final = VisitId(uuid.UUID(int=52))
PLACEMENT: Final = VisitId(uuid.UUID(int=53))
OFFSET: Final = dt.timezone(UTC_MINUS_5)


class ClockCard:
    """The photos of one card in the camera's numbering, with the time the camera wrote on each.

    Attributes:
        files: The bytes of each photo, by its path in the card folder.
        times: The camera's local time of each photo, by its path.
    """

    def __init__(self) -> None:
        """Start without a photo."""
        self.files: dict[str, bytes] = {}
        self.times: dict[str, dt.datetime] = {}

    def add(self, *times: dt.datetime) -> list[str]:
        """Add photos that the camera dated at the given local times, after the ones before.

        Args:
            *times: The camera's local times, without a zone, in the order the camera took them.

        Returns:
            The paths of the new photos.
        """
        paths = []
        for taken in times:
            path = f"DCIM/100MEDIA/IMG_{len(self.files) + 1:04d}.JPG"
            self.files[path] = jpeg(taken)
            self.times[path] = taken
            paths.append(path)
        return paths

    def path_at(self, taken: dt.datetime) -> str:
        """Give the path of the last photo that the camera dated at a local time.

        Args:
            taken: The camera's local time.

        Returns:
            The path.
        """
        return [path for path, time in self.times.items() if time == taken][-1]


def every(first: dt.datetime, step: dt.timedelta, count: int) -> list[dt.datetime]:
    """Give a number of times, the first one given and each one step after the one before.

    Args:
        first: The first time.
        step: The time between two neighbours.
        count: How many times to give.

    Returns:
        The times, in order.
    """
    return [first + step * number for number in range(count)]


def field_visit(action: VisitAction, typed: dt.datetime) -> Visit:
    """Make a visit as the Field register keeps it, with no answer on the clock.

    Args:
        action: What the team did.
        typed: The local time typed in the visit, without a zone.

    Returns:
        The visit.
    """
    return Visit(
        moment=typed.replace(tzinfo=OFFSET).astimezone(dt.UTC),
        action=action,
        camera_found=True,
        camera_on=True,
        photo_dates=None,
        clock_found_wrong=None,
        camera_time_before_correction=None,
        added_by_hand=False,
        clock_disagrees=False,
        clock_offset_on_arrival=None,
        card_taken_out=None,
        card_put_in=None,
    )


def card_visit(visit: VisitId, seen: Visit) -> CardVisit:
    """Make the visit that took the card out, as the import screen shows it.

    Args:
        visit: The visit's identifier.
        seen: The visit as the Field register keeps it.

    Returns:
        The visit of the card.
    """
    return CardVisit(
        visit=visit,
        action=seen.action,
        moment=seen.moment,
        camera=CAMERA,
        deployment=DEPLOYMENT,
        deployment_state=DeploymentState.ACTIVE,
        station="CAM07",
    )
