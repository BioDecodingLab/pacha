"""How the register builds one deployment from the Epicollect entries that a coordinator chose.

From a card whose visits PACHA lacks, PACHA proposes the entries of the card's station, and the
coordinator removes or adds entries before PACHA records them as one deployment with its visits
(UC-14 V11, D-653). The rules are those of D-652, with the start of a period without work as D-664
amended it. A pure function holds them, so the service only reads and records.
"""

import dataclasses
import datetime as dt
from collections.abc import Collection, Sequence
from typing import Final

from pacha.field_register.domain import Entry
from pacha.field_register.rules import camera_worked_at
from pacha.shared_kernel.enumerations import VisitAction

# The actions that one deployment's own entries take. A swap or a relocation ends one deployment
# and starts another (D-649, D-613), while this command's contract writes one deployment and only
# retrieval events (Q8, Q31 to Q36), so the import of the register records them (UC-13 V9).
_ACTIONS: Final = frozenset({VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL})


@dataclasses.dataclass(frozen=True, kw_only=True)
class EntryVisit:
    """One visit that an entry gives the deployment.

    Attributes:
        entry: The entry the visit is read from.
        moment: When the team visited the camera (rule 2 of D-652, see ``visit_moment``).
        last_working: The last moment the camera is known to have worked before the visit: the
            latest of the deployment's start, the earlier visits that found it working (D-666)
            and the earlier revisions that found it off and restarted it (D-648).
    """

    entry: Entry
    moment: dt.datetime
    last_working: dt.datetime


@dataclasses.dataclass(frozen=True, kw_only=True)
class EntryDeployment:
    """The deployment that the chosen entries describe, before PACHA records it.

    Attributes:
        camera_label: The camera that every entry names, by its owner and number (D-620).
        start: The placement's moment, which opens the deployment (rule 3 of D-652).
        end: The retrieval's moment; None while no entry retrieves the camera.
        visits: The visits in the order of their moments (rule 1 of D-652).
    """

    camera_label: str
    start: dt.datetime
    end: dt.datetime | None
    visits: tuple[EntryVisit, ...]


def visit_moment(entry: Entry, utc_offset: dt.timedelta) -> dt.datetime:
    """Give the moment of an entry's visit (rule 2 of D-652).

    The team types the place's clock time, so the deployment's offset places it in time. A visit
    with no typed time takes the time the phone created the entry.

    Args:
        entry: The entry.
        utc_offset: The deployment's offset from UTC, such as minus five hours.

    Returns:
        The moment, with its offset.
    """
    if entry.typed_moment is None:
        return entry.created_at
    return entry.typed_moment.replace(tzinfo=dt.timezone(utc_offset))


def build_deployment(entries: Collection[Entry], utc_offset: dt.timedelta) -> EntryDeployment:
    """Build the one deployment that a coordinator's chosen entries describe (D-652, D-653).

    The visits go in the order of their moments, never of their arrival in Epicollect (rule 1).
    Two visits with one moment go in the order the phone created them. The deployment runs from
    its placement to its retrieval, and stays open while no entry retrieves the camera.

    Args:
        entries: The chosen entries of one station.
        utc_offset: The deployment's offset from UTC.

    Returns:
        The deployment with its visits.

    Raises:
        ValueError: When the entries hold a doubt of UC-13 E14, which D-652 leaves to the
            coordinator: a placement follows another visit, a visit follows the retrieval, or
            the first visit is no placement (rule 3). Also when they fall outside this command:
            they are none, they name two cameras, or one is a swap or a relocation.
    """
    labels = {entry.camera_label for entry in entries}
    if len(labels) != 1:
        message = f"the chosen entries name {len(labels)} cameras, and one deployment has one"
        raise ValueError(message)
    if others := {entry.action for entry in entries} - _ACTIONS:
        message = f"a {min(others)} ends one deployment and starts another (D-649)"
        raise ValueError(message)
    ordered = sorted(
        ((visit_moment(entry, utc_offset), entry) for entry in entries),
        key=lambda pair: (pair[0], pair[1].created_at, pair[1].identifier),
    )
    actions = [entry.action for _, entry in ordered]
    if VisitAction.PLACEMENT in actions[1:]:
        message = "a placement follows another visit, so the entries hold two deployments"
        raise ValueError(message)
    if VisitAction.RETRIEVAL in actions[:-1]:
        message = "a visit follows the retrieval, so the entries hold two deployments"
        raise ValueError(message)
    if actions[0] is not VisitAction.PLACEMENT:
        # Rule 3 of D-652 starts such a deployment at its card's first photo or on a date the
        # coordinator gives. The command receives neither, so it refuses to start at a visit.
        message = "no placement opens the deployment, so its start waits for a card or a date"
        raise ValueError(message)
    start = ordered[0][0]
    visits = tuple(
        EntryVisit(entry=entry, moment=moment, last_working=_last_working(start, ordered[:n]))
        for n, (moment, entry) in enumerate(ordered)
    )
    end = ordered[-1][0] if actions[-1] is VisitAction.RETRIEVAL else None
    return EntryDeployment(camera_label=labels.pop(), start=start, end=end, visits=visits)


def _last_working(start: dt.datetime, earlier: Sequence[tuple[dt.datetime, Entry]]) -> dt.datetime:
    """Give the last moment the camera is known to have worked before a visit (D-664, D-666).

    The camera worked at the deployment's start, at each earlier visit that found it working,
    and from each earlier revision that found it off, since the team restarted it (D-648). The
    periods of two visits that found the camera off therefore never overlap (I-09). An empty
    «Encendida» proves nothing. ``FieldRegister._last_known_working`` applies the same rule to
    visits typed by hand. The new deployment holds no medium yet, so no photo's time counts.
    """
    return max(
        [
            start,
            *(
                moment
                for moment, entry in earlier
                if camera_worked_at(entry.action, camera_on=entry.camera_on)
            ),
        ]
    )
