"""How the register proposes and builds one deployment from the station's Epicollect entries.

From a card whose visits PACHA lacks, PACHA proposes the entries of the card's station, and the
coordinator removes or adds entries before PACHA records them as one deployment with its visits
(UC-14 V11, D-653). The rules are those of D-652, with the start of a period without work as D-664
amended it. Pure functions hold them, so the service only reads and records.
"""

import dataclasses
import datetime as dt
from collections.abc import Collection, Sequence
from typing import Final

from pacha.field_register.domain import Entry
from pacha.field_register.rules import camera_worked_at, local_date
from pacha.shared_kernel.enumerations import VisitAction

# The actions that one deployment's own entries take. A swap or a relocation ends one deployment
# and starts another (D-649, D-613), while this command's contract writes one deployment and only
# retrieval events (Q8, Q31 to Q36), so the import of the register records them (UC-13 V9).
_ACTIONS: Final = frozenset({VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL})

# The actions after which the camera's next entry belongs to another deployment: a retrieval ends
# the deployment, and a swap or a relocation ends one and starts another (D-649, D-613).
_ENDS_A_DEPLOYMENT: Final = frozenset(
    {VisitAction.RETRIEVAL, VisitAction.SWAP, VisitAction.RELOCATION}
)


@dataclasses.dataclass(frozen=True, kw_only=True)
class EntryVisit:
    """One visit that an entry gives the deployment.

    Attributes:
        entry: The entry the visit is read from.
        moment: When the team visited the camera (rule 2 of D-652, see ``visit_moment``).
        last_working: The last moment the camera is known to have worked before the visit: the
            latest of the deployment's start, the earlier visits that found it working (D-666)
            and the earlier revisions that found it off and restarted it (D-648).
        utc_offset: The offset from UTC that placed the moment, which places the entry's other
            typed times too (D-647). A deployment that the visit continues may hold another one.
    """

    entry: Entry
    moment: dt.datetime
    last_working: dt.datetime
    utc_offset: dt.timedelta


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
        EntryVisit(
            entry=entry,
            moment=moment,
            last_working=_last_working(start, ordered[:n]),
            utc_offset=utc_offset,
        )
        for n, (moment, entry) in enumerate(ordered)
    )
    end = ordered[-1][0] if actions[-1] is VisitAction.RETRIEVAL else None
    return EntryDeployment(camera_label=labels.pop(), start=start, end=end, visits=visits)


def shown_deployment(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One input per fact that places a visit.
    ordered: Sequence[Entry],
    utc_offset: dt.timedelta,
    *,
    label: str,
    end: dt.datetime | None,
    start: dt.datetime | None = None,
    worked: dt.datetime | None = None,
) -> EntryDeployment:
    """Build a deployment that the import's preview shows, doubts of UC-13 E14.1 included.

    The visits follow the rules of ``build_deployment``. A swap or a relocation may also end
    the deployment or start it, and a deployment that no placement opens starts at its first
    visit until the coordinator gives its start (rule 3 of D-652). Visits that continue the
    camera's recorded deployment keep that deployment's start instead. Their last working
    moments count from the last moment that the register knows the camera worked, so the
    preview and confirm_import give a period without work the same start (D-664, D-666).

    Args:
        ordered: One camera's entries of the deployment, in the order of their visits. A
            deployment that a swap starts may hold none yet.
        utc_offset: The deployment's offset from UTC.
        label: The camera of the deployment, which a swap or her resolution may give entries
            that name another one.
        end: The moment of the visit that ends it; None while it runs.
        start: The moment that opens the deployment before its first visit: the swap that
            brings its camera, or the start of the recorded deployment that these visits
            continue; None when the first visit opens it.
        worked: The last moment that the register knows the camera worked before these visits;
            None when only the start counts.

    Returns:
        The deployment with its visits.

    Example:
        CAM 301 stands at ST41 since 2 March, the register holds its revision of 10 March that
        found it working, and the import holds its revision of 25 March, which found it off.
        The deployment starts on 2 March, and the period without work on 10 March.
    """
    pairs = [(visit_moment(entry, utc_offset), entry) for entry in ordered]
    begun = pairs[0][0] if start is None else start
    since = begun if worked is None else max(begun, worked)
    visits = tuple(
        EntryVisit(
            entry=entry,
            moment=moment,
            last_working=_last_working(since, pairs[:n]),
            utc_offset=utc_offset,
        )
        for n, (moment, entry) in enumerate(pairs)
    )
    return EntryDeployment(camera_label=label, start=begun, end=end, visits=visits)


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


def entry_order(entry: Entry, utc_offset: dt.timedelta) -> tuple[dt.datetime, dt.datetime, str]:
    """Give the key that orders entries as their visits: moment, then creation, then identifier.

    Rule 1 of D-652 orders the visits by the time typed in them, never by their arrival in
    Epicollect. Two visits with one moment go in the order the phone created them, and the
    identifier settles the rest, so every computer lists the same order.

    Args:
        entry: The entry.
        utc_offset: The offset that places a typed time (rule 2 of D-652).

    Returns:
        The key.
    """
    return visit_moment(entry, utc_offset), entry.created_at, entry.identifier


def entries_around(
    entries: Collection[Entry], first_photo: dt.datetime, utc_offset: dt.timedelta
) -> list[Entry]:
    """Pick the whole deployment that took a card out, from its placement to its retrieval.

    A card's first photo is right, and the card belongs to the station's first visit after that
    photo that took a card out, which is any visit but a placement (D-664, D-683). PACHA proposes
    that visit's whole deployment, so the other cards of the deployment find their visits by
    themselves (D-653). Each camera's entries split into deployments at each placement and after
    each retrieval, swap or relocation. A camera competes only when its deployment began by that
    first visit, since a camera placed later never held the card. A station that held two
    cameras at once therefore proposes one deployment per camera, and the coordinator removes the
    one that does not belong (UC-14 V11.2, D-683).

    Example: CAM 301, placed on 27 February, revised on 28 March and 7 May, and retrieved on
    2 July, with a first photo on 1 March, proposes all four entries. CAM 305, placed at the same
    station the next January, proposes nothing, because its deployment began after the revision
    of 28 March.

    Args:
        entries: The station's entries, as the Epicollect port read them.
        first_photo: The time of the card's first photo, with its offset.
        utc_offset: The offset that places a typed time (rule 2 of D-652).

    Returns:
        The proposed entries, in the order of their visits; none when no visit after the first
        photo took a card out.
    """
    taken_out = [
        visit_moment(entry, utc_offset)
        for entry in entries
        if _took_card_out_after(entry, first_photo, utc_offset)
    ]
    if not taken_out:
        return []
    first_taken_out = min(taken_out)
    proposed: list[Entry] = []
    for label in sorted({entry.camera_label for entry in entries}):
        ordered = sorted(
            (entry for entry in entries if entry.camera_label == label),
            key=lambda entry: entry_order(entry, utc_offset),
        )
        for deployment in _deployments(ordered):
            if any(_took_card_out_after(entry, first_photo, utc_offset) for entry in deployment):
                # A camera placed after the station's first visit that took a card out never held
                # the card (D-683). The bound is that visit, since a placement typed a few minutes
                # after the photo still opens the card's deployment.
                if visit_moment(deployment[0], utc_offset) <= first_taken_out:
                    proposed.extend(deployment)
                break
    return sorted(proposed, key=lambda entry: entry_order(entry, utc_offset))


def _took_card_out_after(entry: Entry, first_photo: dt.datetime, utc_offset: dt.timedelta) -> bool:
    """Tell whether the entry's visit took a card out after the first photo (D-664, D-683).

    Every visit but a placement takes the camera's card out, and a visit at the photo's own
    moment took out no card that holds that photo.
    """
    return (
        entry.action is not VisitAction.PLACEMENT and visit_moment(entry, utc_offset) > first_photo
    )


def entries_in(
    entries: Collection[Entry], first_day: dt.date, last_day: dt.date, utc_offset: dt.timedelta
) -> list[Entry]:
    """Keep the entries whose visit falls on a local day of a period, both ends included.

    The coordinator filters the station's entries by dates (UC-14 V9.3, V11.2), and a typed date
    is already the place's day (rule 2 of D-652). An entry typed on 7 May therefore stays in a
    period from 1 to 7 May, whatever its hour.

    Args:
        entries: The station's entries, as the Epicollect port read them.
        first_day: The period's first day.
        last_day: The period's last day.
        utc_offset: The offset that places a typed time.

    Returns:
        The entries inside the period, in the order of their visits.
    """
    inside = (
        entry
        for entry in entries
        if first_day <= local_date(visit_moment(entry, utc_offset), utc_offset) <= last_day
    )
    return sorted(inside, key=lambda entry: entry_order(entry, utc_offset))


def _deployments(ordered: Sequence[Entry]) -> list[list[Entry]]:
    """Split one camera's ordered entries into its deployments (D-649, D-652).

    A placement opens a deployment, and a retrieval, a swap or a relocation closes one. The first
    entry opens a deployment whatever its action, since a deployment that began before the
    organisation used its form has no placement in the register (rule 3 of D-652).
    """
    deployments: list[list[Entry]] = []
    ended = True
    for entry in ordered:
        if ended or entry.action is VisitAction.PLACEMENT:
            deployments.append([])
        deployments[-1].append(entry)
        ended = entry.action in _ENDS_A_DEPLOYMENT
    return deployments
