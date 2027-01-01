"""The rules that shape what the screens of Manage deployments show (UC-13).

Each rule reads values that the service has already read from the register's own file, so the
rules open no file and change nothing (D-1057). The service composes them into the results of
get_deployment, get_deployment_group, get_reopen_offer and the restore queries.
"""

import datetime as dt
import itertools
from collections.abc import Collection, Iterable, Sequence
from typing import Final

from pacha.field_register.camera_views import height_band
from pacha.field_register.domain import Deployment, PeriodWithoutWork, StandingRestore, Visit
from pacha.field_register.reactions import WorkedWithoutData
from pacha.field_register.rules import (
    UndoChange,
    end_of_day,
    generalise_protected,
    keyed,
    local_date,
    nights_in,
    unique_code,
)
from pacha.shared_kernel.dtos import (
    CameraSettings,
    CameraStatus,
    DeploymentRestoreConflict,
    DeploymentSummary,
    DetectionGeometry,
    EffortExclusion,
    Period,
    Position,
    RestoreFixes,
    StationPlace,
)
from pacha.shared_kernel.enumerations import (
    CardProblem,
    EffortExclusionKind,
    EndCause,
    RestoreConflictKind,
    RetrievalResult,
)
from pacha.shared_kernel.identifiers import CameraEventId, DeploymentId
from pacha.shared_kernel.values import Interval


def generalised_place(
    code: str, *, generalised: Position | None, protected: bool, altitude_metres: float | None
) -> StationPlace:
    """Give a station's place as an expert or a specialist sees it.

    They see the code, the generalised position and the height band, and never the exact
    coordinates, the location's name, the height to 100 m or the habitat (UC-13 Retrieve,
    D-672, D-874). A protected station shows its position at about 11 km, rounded from the
    position at about 1 km, so no reply gives a closer one (D-354, D-949). A fact that the
    station lacks stays empty.

    Args:
        code: The station's code, such as ST07.
        generalised: The position rounded to about 1 km; None when the station has none.
        protected: Whether a sensitive species was recorded at the station.
        altitude_metres: The station's altitude, which gives the band.

    Returns:
        The place.
    """
    if generalised is not None and protected:
        generalised = generalise_protected(generalised)
    return StationPlace(
        code=code,
        generalised_position=generalised,
        height_band=height_band(altitude_metres),
        exact_coordinates=None,
        location_name=None,
        height=None,
        habitat=None,
    )


def camera_settings_of(deployment: Deployment) -> CameraSettings:
    """Give a deployment's camera settings, which an import may leave unrecorded.

    The result type has no empty form, so a deployment without settings shows a delay of zero
    and an empty capture setting (FRQ3-3 of docs/design/field-register.md).

    Args:
        deployment: The deployment.

    Returns:
        The settings.
    """
    return CameraSettings(
        camera_delay=deployment.camera_delay or dt.timedelta(0),
        capture_setting=deployment.capture_setting or "",
    )


def detection_geometry_of(deployment: Deployment) -> DetectionGeometry | None:
    """Give a deployment's detection geometry, or None while it is not measured whole.

    The geometry holds four measures that come together (UC-13 main-create): the distance, the
    height, the tilt and the heading. A deployment that lacks any of them shows none, so the
    screen never shows a half-measured camera.

    Args:
        deployment: The deployment.

    Returns:
        The geometry, with the angle of view and the marked area when the organisation
        calibrates its cameras (UC-13 V7.1).
    """
    measures = (
        deployment.detection_distance,
        deployment.camera_height,
        deployment.camera_tilt,
        deployment.camera_heading,
    )
    distance, height, tilt, heading = measures
    if distance is None or height is None or tilt is None or heading is None:
        return None
    return DetectionGeometry(
        distance=distance,
        height=height,
        tilt=tilt,
        heading=heading,
        angle_of_view_degrees=deployment.angle_of_view_degrees,
        marked_area_square_metres=deployment.marked_area_square_metres,
    )


_GONE_WITH_ITS_CARD: Final = frozenset(
    {EndCause.NOT_FOUND_AT_A_VISIT, EndCause.LOST, EndCause.STOLEN}
)
"""The causes after which the card that the camera held is gone with it (UC-13 V2, D-668)."""


def period_gone_with_camera(
    deployment: Deployment, visits: Iterable[Visit]
) -> Interval[dt.datetime] | None:
    """Give the period whose card went with a camera that was lost, stolen or not found.

    The card that the camera held since the last visit that took a card out went with it, so
    the nights from that visit to the deployment's end are worked without data (UC-13 V2,
    D-668). A deployment that no visit took a card out of holds the card that its placement put
    in. When the last visit took the card out, the period holds no night, and none is marked.
    Example: CAM 212 took a card out on 2 July and was stolen with the last date verified working
    on 27 August, so the period runs from 2 July to 27 August, 56 nights.

    Args:
        deployment: The deployment, whose end is the last date verified working.
        visits: The deployment's visits, in any order.

    Returns:
        The period, or None when the deployment did not end by a loss, or the period holds no
        night.
    """
    end = deployment.period.end
    if deployment.end_cause not in _GONE_WITH_ITS_CARD or end is None:
        return None
    # The card that went with the camera is the one that no visit up to the end took out.
    taken = [x.moment for x in visits if x.card_taken_out is not None and x.moment <= end]
    gone = Interval(max(taken, default=deployment.period.start), end)
    return gone if nights_in(gone, deployment.utc_offset) > 0 else None


def effort_exclusions(
    idle: Iterable[PeriodWithoutWork],
    unread: Iterable[WorkedWithoutData],
    utc_offset: dt.timedelta,
    gone: Interval[dt.datetime] | None = None,
    without_media: tuple[Interval[dt.datetime], str] | None = None,
) -> tuple[EffortExclusion, ...]:
    """List the nights that a deployment's effort leaves out, in the order of their days.

    A period without work, a lost or unreadable card's period, the period whose card went with
    a lost camera and the stay of a deployment without media are all left out (D-648, D-668).
    Each shows from the local day on whose evening
    its first night starts to the day of its end, which starts no night. The nights marked
    «hora no recuperable» wait for the task that marks them (FRQ3-4 of
    docs/design/field-register.md).

    Args:
        idle: The deployment's periods without work.
        unread: Its periods worked without data.
        utc_offset: The deployment's offset from UTC.
        gone: The period whose card went with the camera, as period_gone_with_camera gives it.
        without_media: The stay of an ended deployment that produced no media, with the reason
            that the coordinator typed.

    Returns:
        The exclusions, by first day, then by kind.
    """
    found = [
        EffortExclusion(
            kind=EffortExclusionKind.PERIOD_WITHOUT_WORK,
            period=_days_of(item.period, utc_offset),
            reason=item.reason,
        )
        for item in idle
    ]
    found += [
        EffortExclusion(
            kind=EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA,
            period=_days_of(item.period, utc_offset),
            reason=item.kind.value,
        )
        for item in unread
    ]
    if gone is not None:
        found.append(
            EffortExclusion(
                kind=EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA,
                period=_days_of(gone, utc_offset),
                reason=CardProblem.LOST.value,
            )
        )
    if without_media is not None:
        stay, reason = without_media
        found.append(
            EffortExclusion(
                kind=EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA,
                period=_days_of(stay, utc_offset),
                reason=reason,
            )
        )
    return tuple(sorted(found, key=lambda x: (x.period.start, x.period.end, x.kind.value)))


def _days_of(period: Interval[dt.datetime], utc_offset: dt.timedelta) -> Period:
    """Give a period's local days; an open period shows its first day twice."""
    first = local_date(period.start, utc_offset)
    last = first if period.end is None else local_date(period.end, utc_offset)
    return Period(start=first, end=last)


def group_of(chosen: DeploymentId, station: Collection[Deployment]) -> list[Deployment]:
    """Give the deployment group that holds a deployment, in the order of time (D-198, D-669).

    The group is the chain that the deployments' links to the one before them form: from the
    first deployment that continues no other, through each deployment that continues the last.
    Only deployments of the one station are given, and only those that are not deleted.
    Example: CAM 212 at ST16 until 27 August and CAM 206 from 19 October, linked, make one group.

    Args:
        chosen: The deployment whose group is wanted.
        station: The live deployments of the chosen deployment's station, itself included.

    Returns:
        The chain, the chosen deployment among it; the chosen deployment alone when none links.
    """
    by_id = {x.id: x for x in station}
    chain = [by_id[chosen]]
    while (before := chain[0].previous) is not None and before in by_id:
        chain.insert(0, by_id[before])
    followers = {x.previous: x for x in station if x.previous is not None}
    while (after := followers.get(chain[-1].id)) is not None:
        chain.append(after)
    return chain


def nights_between_not_counted(group: Sequence[Deployment]) -> int:
    """Count the nights between a group's deployments, which count in no effort.

    The gap runs from the local day on which one deployment ended to the local day on which the
    next one starts. Example: CAM 212 ended on 27 August and CAM 206 starts on 19 October, so
    53 nights count in no effort (UC-13 V1.4).

    Args:
        group: The group's deployments in the order of time.

    Returns:
        The nights of every gap; a deployment that has not ended leaves none after it.
    """
    total = 0
    for earlier, later in itertools.pairwise(group):
        if earlier.period.end is None:
            continue
        ended = local_date(earlier.period.end, earlier.utc_offset)
        started = local_date(later.period.start, later.utc_offset)
        total += max(0, (started - ended).days)
    return total


def reopen_offered(
    *,
    deployment: Deployment,
    media_count: int,
    replaced: Deployment | None,
    last_event_of_replaced_camera: CameraEventId | None,
    replaced_camera_free: bool,
) -> bool:
    """Tell whether deleting a deployment may reopen the one it replaced (UC-13 V17, D-670).

    The offer stands while four things hold: the deployment holds no media, it replaced another
    camera's deployment at the same station on the same day, that camera has had no event since
    the swap, and it stands in no other deployment now. Example: CAM 208 replaced CAM 210 at ST13
    on 19 October and CAM 210's last event is still the retrieval that the swap recorded, so the
    offer stands, unless CAM 210 has gone out to ST12 since.

    Args:
        deployment: The deployment that is to be deleted.
        media_count: The media that it holds.
        replaced: The deployment before it in its group, if any.
        last_event_of_replaced_camera: The last event of the replaced deployment's camera that
            no correction undid.
        replaced_camera_free: Whether the replaced camera has no Active deployment now; a camera
            that went out again records no event, since its state follows its deployments.

    Returns:
        Whether the offer stands.
    """
    if media_count > 0 or replaced is None or replaced.deleted_at is not None:
        return False
    if not replaced_camera_free:
        return False
    if replaced.camera == deployment.camera or replaced.station != deployment.station:
        return False
    if replaced.period.end is None or replaced.ending_event is None:
        return False
    swapped = local_date(replaced.period.end, replaced.utc_offset)
    placed = local_date(deployment.period.start, deployment.utc_offset)
    return swapped == placed and replaced.ending_event == last_event_of_replaced_camera


def proposed_end(blocking: DeploymentSummary | None, start: dt.datetime) -> RestoreFixes | None:
    """Propose the end that frees a deleted deployment's period from the one that blocks it.

    The proposal ends the restored deployment where the blocking deployment starts, so the two
    no longer overlap (I-06, UC-13 E13). It stays empty when no deployment blocks, or when the
    blocking one starts at or before the restored one, since no end resolves that.

    Args:
        blocking: The camera's other deployment that the period overlaps, if any.
        start: The restored deployment's start.

    Returns:
        The fix: that end, retrieved and working; the coordinator may change the result.
    """
    if blocking is None or blocking.start <= start:
        return None
    return RestoreFixes(
        ended_at=blocking.start,
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )


def proposed_end_before_camera_event(
    deployment: Deployment, camera_status: CameraStatus
) -> RestoreFixes | None:
    """Propose the end that frees a deleted deployment from its camera's state (UC-13 E13.1).

    A camera that stands at no station became Faulty or Retired, or was lost, after the
    deployment's deletion, and an ended deployment leaves the camera in the state of its later
    events (E13.3). The proposal ends the deployment on the day before the camera's last event,
    so the retrieval that the restore records stays earlier than that event and the camera keeps
    its state. Example: CAM 207 was written off on 12 October, so its deployment ends on 11 October.

    Args:
        deployment: The deleted deployment.
        camera_status: The state and station of its camera now, with the date of its last event.

    Returns:
        The fix: that end, retrieved and working; the coordinator may change the result. None
        when the camera stands at a station, or when the event does not fall after the
        deployment's first day.
    """
    if camera_status.station is not None or camera_status.since is None:
        return None
    ended = end_of_day(camera_status.since - dt.timedelta(days=1), deployment.utc_offset)
    if ended <= deployment.period.start:
        return None
    return RestoreFixes(
        ended_at=ended,
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )


def restore_conflict_list(
    kinds: Iterable[RestoreConflictKind],
    *,
    deployment: Deployment,
    taken_codes: Collection[str],
    camera_status: CameraStatus,
    blocking: DeploymentSummary | None,
) -> list[DeploymentRestoreConflict]:
    """Give each conflict that keeps a deleted deployment from coming back, with its fix (D-674).

    The camera's conflict names its state and station, the period's conflict names the
    deployment that it overlaps, and the identifier's conflict proposes a free code. Both of the
    first two propose the end that proposed_end gives; the camera's conflict falls back on the end
    that proposed_end_before_camera_event gives when no blocking deployment gives one.

    Args:
        kinds: The conflicts that rules.restore_conflicts found, in the order of UC-13 E13.
        deployment: The deleted deployment.
        taken_codes: The codes of the deployments that are not deleted.
        camera_status: The state and station of the deployment's camera now.
        blocking: The camera's other deployment that the period overlaps, if any.

    Returns:
        One item for each conflict.
    """
    end_fix = proposed_end(blocking, deployment.period.start)
    camera_fix = end_fix or proposed_end_before_camera_event(deployment, camera_status)
    items: list[DeploymentRestoreConflict] = []
    for kind in kinds:
        match kind:
            case RestoreConflictKind.CAMERA_UNAVAILABLE:
                items.append(
                    DeploymentRestoreConflict(
                        kind=kind,
                        camera_status=camera_status,
                        conflicting_deployment=None,
                        proposed_fix=camera_fix,
                    )
                )
            case RestoreConflictKind.PERIOD_OVERLAP:
                items.append(
                    DeploymentRestoreConflict(
                        kind=kind,
                        camera_status=None,
                        conflicting_deployment=blocking,
                        proposed_fix=end_fix,
                    )
                )
            case _:
                other = RestoreFixes(
                    ended_at=None,
                    retrieval_result=None,
                    new_readable_code=unique_code(deployment.code, taken_codes),
                )
                items.append(
                    DeploymentRestoreConflict(
                        kind=kind,
                        camera_status=None,
                        conflicting_deployment=None,
                        proposed_fix=other,
                    )
                )
    return items


def undo_changes(standing: StandingRestore, current: Deployment) -> tuple[str, ...]:
    """List what undoing a deployment's restore would change, as keys that the window words.

    The undo deletes the deployment again, gives back the end it had before the restore's fixes
    and the code it had before them (UC-13 V10, E13, D-711). A key for an end or a code appears
    only when the fixes changed it.

    Args:
        standing: What the restore kept of the deployment before its fixes.
        current: The deployment as the restore left it.

    Returns:
        The keys, the deletion first.
    """
    changes = [keyed(UndoChange.DELETED_AGAIN)]
    if standing.period_end != current.period.end:
        if standing.period_end is None:
            changes.append(keyed(UndoChange.END_RETURNS_OPEN))
        else:
            ended = local_date(standing.period_end, current.utc_offset)
            changes.append(keyed(UndoChange.END_RETURNS, ended.isoformat()))
    if standing.code != current.code:
        changes.append(keyed(UndoChange.CODE_RETURNS, standing.code))
    return tuple(changes)
