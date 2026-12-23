"""The pure rules of the Field register: readable codes, coordinates, nights, periods and names.

Each rule reads only its arguments, so the property tests can try it on any input. The design
names these rules without their form: the readable codes of a survey, an owner and a deployment
(D-348, I-81), the coordinate problems of UC-13 E4, the nights of a period, the fit of a period
without work (UC-13 E12), a habitat's number and a reference distance. The form that each
function gives is this module's choice, which docs/design/field-register.md lists.
"""

# pylint: disable=too-many-lines  # Every pure rule of the register lives here (C9 of D-1066).

import datetime as dt
import enum
import hashlib
import itertools
import math
import types
import unicodedata
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.dtos import Period, Position
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    CoordinateProblemKind,
    PeriodOrigin,
    RestoreConflictKind,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import CameraEventId, CameraId, DeploymentId, RecordId
from pacha.shared_kernel.values import Extent, Interval

_DISTANCE_INPUT: Final = "distance"
"""The parameter of record_reference_distance that carries the distance, as a refusal names it."""
FAR_FROM_OTHER_DEPLOYMENTS_KM: Final = 100.0
"""The distance past which UC-13 E4 warns that a new station lies far from the others.

UC-13 leaves the default to the code and makes it a setting of the organisation. Cameras of one
round stand up to about 54 km apart in UC-13 E14, so 100 km stays clear of a real round and
still catches swapped latitude and longitude, which move a station thousands of kilometres.
"""

_BITS_AFTER_THE_TIME: Final = 80
"""The bits of a record identifier that follow its 48 bits of milliseconds since 1970 (D-580)."""

EARTH_RADIUS_KM: Final = 6371.0088
"""The mean radius of the Earth in WGS84, which the great-circle distance uses."""

GENERALISED_DECIMALS: Final = 2
"""Decimal places of a generalised position: 0.01 degree is about 1.1 km (D-874)."""

_MAX_LATITUDE: Final = 90.0
_MAX_LONGITUDE: Final = 180.0
_MAX_INITIALS: Final = 4
_SHORT_NAME: Final = 3

# The origin of a period without work follows from the action of the visit that found the camera
# off; a period with no visit was recorded by hand (PeriodWithoutWork.origin, D-648, D-666).
_ORIGIN_OF_ACTION: Final = {
    VisitAction.REVISION: PeriodOrigin.FOUND_OFF_AT_A_REVISION,
    VisitAction.RETRIEVAL: PeriodOrigin.FAILED_RETRIEVAL,
    VisitAction.SWAP: PeriodOrigin.FAILED_RETRIEVAL,
}


def unique_code(code: str, taken: Collection[str]) -> str:
    """Give a code that no other item holds, adding «-2», «-3» and so on when it is taken.

    Args:
        code: The code that the rule proposes.
        taken: The codes that other items already hold.

    Returns:
        The code itself when it is free, or the first numbered form that is.
    """
    if code not in taken:
        return code
    number = 2
    while f"{code}-{number}" in taken:
        number += 1
    return f"{code}-{number}"


def initials(name: str) -> str:
    """Give the upper-case initials of the words of a name that start with a letter.

    Accents fall away, so «Ñuque Ávila» gives «NA». A name of one word gives its first three
    letters, so that a short code still reads as the name.

    Args:
        name: A survey's or an owner's name.

    Returns:
        Up to four letters; empty when no word starts with a letter.
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    words = [word for word in plain.split() if word[:1].isalpha()]
    if len(words) == 1:
        return "".join(letter for letter in words[0] if letter.isalpha())[:_SHORT_NAME].upper()
    return "".join(word[0] for word in words)[:_MAX_INITIALS].upper()


def survey_code(name: str, period: Period, taken: Collection[str]) -> str:
    """Give a survey the short code that starts the readable code of its batches (D-348).

    The code is the name's letters, as initials gives them, and the last two digits of the year
    its period starts. A name of several words gives its initials, so «Dry season 2026» gives
    «DS26». «Monitoring 2026» has one word that starts with a letter, so it gives «MON26». A name
    without letters gives «S».

    Args:
        name: The survey's name.
        period: The survey's period.
        taken: The codes of the other surveys, which a survey code may not repeat.

    Returns:
        The code, unique among the surveys.
    """
    letters = initials(name) or "S"
    return unique_code(f"{letters}{period.start.year % 100:02d}", taken)


def owner_code(name: str, taken: Collection[str]) -> str:
    """Give an owner the short code that starts its cameras' names (Owner.code, D-616).

    Args:
        name: The owner's name, such as «Andes Wildlife Trust», which gives «AWT».
        taken: The codes of the other owners.

    Returns:
        The code, unique among the owners; «O» stands for a name without letters.
    """
    return unique_code(initials(name) or "O", taken)


def deployment_code(station: str, camera: str, start: dt.date, taken: Collection[str]) -> str:
    """Give a deployment the readable code that lists show (Deployment.code, I-81).

    The code joins the station's code, the camera's label and the local start date, such as
    «ST22 CAM 207 2026-10-19», since those three tell one deployment from another.

    Args:
        station: The station's code.
        camera: The camera's label.
        start: The day the deployment starts, in the place's local time.
        taken: The codes of the deployments that are not deleted.

    Returns:
        The code, unique among the deployments that are not deleted (I-81).
    """
    return unique_code(f"{station} {camera} {start.isoformat()}", taken)


def coordinate_problem(position: Position) -> CoordinateProblemKind | None:
    """Tell whether a station's coordinates are missing or out of range (UC-13 E4).

    Args:
        position: The coordinates in decimal degrees.

    Returns:
        Missing for a coordinate that is no number, Invalid for one out of range, None otherwise.
    """
    if math.isnan(position.latitude) or math.isnan(position.longitude):
        return CoordinateProblemKind.MISSING
    if abs(position.latitude) > _MAX_LATITUDE or abs(position.longitude) > _MAX_LONGITUDE:
        return CoordinateProblemKind.INVALID
    return None


def distance_km(first: Position, second: Position) -> float:
    """Give the great-circle distance between two points, in kilometres (haversine formula).

    Args:
        first: One point.
        second: The other point.

    Returns:
        The distance along the Earth's surface.
    """
    lat_1, lat_2 = math.radians(first.latitude), math.radians(second.latitude)
    half_lat = (lat_2 - lat_1) / 2
    half_lon = math.radians(second.longitude - first.longitude) / 2
    chord = math.sin(half_lat) ** 2 + math.cos(lat_1) * math.cos(lat_2) * math.sin(half_lon) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(chord)))


def generalise(position: Position) -> Position:
    """Give the position at about 1 km, which members other than coordinators see (D-874).

    Args:
        position: The exact position.

    Returns:
        The position rounded to two decimal places of a degree.
    """
    return Position(
        latitude=round(position.latitude, GENERALISED_DECIMALS),
        longitude=round(position.longitude, GENERALISED_DECIMALS),
    )


def local_date(moment: dt.datetime, utc_offset: dt.timedelta) -> dt.date:
    """Give the day of an instant at a place with a given offset from UTC.

    Args:
        moment: The instant, with its time zone.
        utc_offset: The place's offset from UTC, such as -5 hours.

    Returns:
        The calendar day at that place.
    """
    return (moment.astimezone(dt.UTC) + utc_offset).date()


def nights_in(period: Interval[dt.datetime], utc_offset: dt.timedelta) -> int:
    """Count the nights that a closed period covers: the local midnights inside it.

    Args:
        period: The period; an open period covers no night yet.
        utc_offset: The place's offset from UTC.

    Returns:
        The number of nights, zero for an open period or one within a day.
    """
    if period.end is None:
        return 0
    days = local_date(period.end, utc_offset) - local_date(period.start, utc_offset)
    return max(0, days.days)


def nights_between(first: dt.date, last: dt.date) -> list[dt.date]:
    """Give the nights of a stay at a place, each by the local day on whose evening it starts.

    The stay's nights run from its first day up to its last day, which starts no night of the
    stay. A stay within one day still spends its first night, so a camera placed today counts
    tonight (D-609).

    Args:
        first: The local day of the stay's start.
        last: The local day of its end, or today for a stay that has not ended.

    Returns:
        The days, at least the first.
    """
    count = max(1, (last - first).days)
    return [first + dt.timedelta(days=offset) for offset in range(count)]


def origin_of(action: VisitAction | None) -> PeriodOrigin:
    """Give the origin of a period without work from the visit that found the camera off.

    Args:
        action: The action of that visit, or None for a period recorded by hand.

    Returns:
        The origin that PeriodWithoutWork.origin derives (D-648, D-666).

    Raises:
        ValueError: When a placement or a relocation is said to have found the camera off.
    """
    if action is None:
        return PeriodOrigin.RECORDED_BY_HAND
    origin = _ORIGIN_OF_ACTION.get(action)
    if origin is None:
        message = f"a {action.value} never starts a period without work (D-648, D-666)"
        raise ValueError(message)
    return origin


def camera_worked_at(action: VisitAction, *, camera_on: bool | None) -> bool:
    """Tell whether a visit shows that the camera worked at the visit's moment (D-648, D-666).

    A visit that found the camera on shows that it worked up to the visit. A revision that found
    it off shows that it worked from the visit on, since the team restarts the camera and leaves
    it at the station (D-648). A retrieval, a swap or a relocation that found it off takes the
    camera away without a restart, and an empty «Encendida» shows nothing.

    Example: a revision on 28 March that found the camera off counts, so a retrieval on 2 July
    that finds it off again starts its period without work on 28 March.

    Args:
        action: What the team did at the camera.
        camera_on: The answer «Encendida»; None when the visit leaves it empty.

    Returns:
        Whether the visit's moment counts as one at which the camera worked.
    """
    return camera_on is True or (camera_on is False and action is VisitAction.REVISION)


def overlaps(first: Interval[dt.datetime], second: Interval[dt.datetime]) -> bool:
    """Tell whether two periods share an instant; each runs up to its end, which it excludes.

    A deployment ends at the visit that starts the next one, so a period that ends at an instant
    and another that starts there do not overlap (I-06).

    Args:
        first: One period; an end of None leaves it open.
        second: The other period.

    Returns:
        Whether they overlap.
    """
    first_before = first.end is not None and first.end <= second.start
    second_before = second.end is not None and second.end <= first.start
    return not (first_before or second_before)


def day_outside(day: dt.date, periods: Collection[Period]) -> bool:
    """Tell whether a day lies outside every period of a set of surveys (D-609).

    Args:
        day: The day to place.
        periods: The surveys' periods, each with both days included.

    Returns:
        True when no period holds the day.
    """
    return not any(period.start <= day <= period.end for period in periods)


@dataclass(frozen=True)
class StationDeployment:
    """One deployment of a station, as the proposal of the previous deployment reads it (D-979).

    Attributes:
        id: The deployment.
        camera: Its camera.
        period: Its period; an open end means it still runs.
    """

    id: DeploymentId
    camera: CameraId
    period: Interval[dt.datetime]


def proposed_previous(
    camera: CameraId, start: dt.datetime, station: Sequence[StationDeployment]
) -> DeploymentId | None:
    """Propose the deployment that a new deployment at the same station continues (D-669, D-979).

    The proposal is the station's deployment that ended last at or before the new start. When
    two cameras stand at the station at once, it is the latest of the same camera, and the latest
    of any camera when the new camera is neither. Example: ST07 held CAM 205 until 2 June and
    CAM 216 until 9 June, one after the other, so a deployment from 10 June continues CAM 216's.

    Args:
        camera: The new deployment's camera.
        start: The new deployment's start.
        station: The station's other deployments that are not deleted.

    Returns:
        The proposed deployment, or None when none ended before the start.
    """
    ended = [d for d in station if d.period.end is not None and d.period.end <= start]
    two_at_once = any(
        first.camera != second.camera and overlaps(first.period, second.period)
        for first, second in itertools.combinations(station, 2)
    )
    same = [d for d in ended if d.camera == camera]
    pool = same if two_at_once and same else ended
    latest = max(pool, key=lambda d: (d.period.end, str(d.id)), default=None)
    return None if latest is None else latest.id


def group_recording_time(periods: Iterable[Interval[dt.datetime]]) -> dt.timedelta:
    """Add up the recording time of one deployment group, without the time between them (D-198).

    Example: a deployment from 1 to 11 June and the next from 12 to 22 June record 20 days, and
    the day between them does not count.

    Args:
        periods: The closed periods of the group's deployments; an open one counts nothing yet.

    Returns:
        The sum of their lengths.
    """
    return sum(
        (p.end - p.start for p in periods if p.end is not None and p.end > p.start),
        start=dt.timedelta(0),
    )


def restore_conflicts(
    period: Interval[dt.datetime],
    code: str,
    *,
    camera_registered: bool,
    camera_periods: Iterable[Interval[dt.datetime]],
    taken: Collection[str],
) -> list[RestoreConflictKind]:
    """Name what keeps a deleted deployment from coming back as the fixes leave it (D-674).

    The same rule reads the deployment before and after its fixes: a fix resolves a conflict
    when the conflict is gone from the deployment it leaves. Example: CAM 207 is Deployed
    elsewhere since 10 October, so a deployment without an end conflicts, and the same one ended
    on 6 October does not.

    Args:
        period: The deployment's period after the fixes.
        code: Its readable code after the fixes.
        camera_registered: Whether its camera is Registered now.
        camera_periods: The periods of the camera's other deployments that are not deleted.
        taken: The codes of the deployments that are not deleted.

    Returns:
        Each conflict that remains, in the order of UC-13 E13: camera, period, identifier.
    """
    found: list[RestoreConflictKind] = []
    # Only a deployment that comes back Active takes its camera; an ended one leaves the camera
    # in the state its later events gave it (UC-13 E13.3).
    if period.end is None and not camera_registered:
        found.append(RestoreConflictKind.CAMERA_UNAVAILABLE)
    if any(overlaps(period, other) for other in camera_periods):
        found.append(RestoreConflictKind.PERIOD_OVERLAP)
    if code in taken:
        found.append(RestoreConflictKind.IDENTIFIER_TAKEN)
    return found


class PeriodFit(enum.StrEnum):
    """How a period of days that a coordinator types fits its deployment (UC-13 E12, I-09)."""

    INSIDE = "lies inside the deployment"
    NO_NIGHT = "covers no night"
    OUTSIDE = "falls outside the deployment"


def fit_of(
    period: Period, deployment: Interval[dt.datetime], utc_offset: dt.timedelta, now: dt.datetime
) -> PeriodFit:
    """Tell whether a period of days lies inside a deployment and covers at least one night.

    A period counts its nights as a stay does (D-609): «20 to 27 September» covers the 7 nights
    that start on 20 to 26 September. Its days fit when they lie within the deployment's local
    days, from the placement's day to the end's day, or to today while the deployment runs.

    Args:
        period: The days that the coordinator gave.
        deployment: The deployment's period; an open one runs up to now.
        utc_offset: The deployment's offset from UTC.
        now: The trusted clock's time.

    Returns:
        INSIDE when the period fits; NO_NIGHT when its last day does not come after its first;
        OUTSIDE when a day of it falls before the placement or after the end.
    """
    if period.end <= period.start:
        return PeriodFit.NO_NIGHT
    if falls_outside(period, deployment, utc_offset, now):
        return PeriodFit.OUTSIDE
    return PeriodFit.INSIDE


def falls_outside(
    period: Period, deployment: Interval[dt.datetime], utc_offset: dt.timedelta, now: dt.datetime
) -> bool:
    """Tell whether a day of a period falls before a deployment's placement or after its end.

    The answer reads the days alone, whatever the nights they cover, so a period of one day, or one
    whose last day comes before its first, still falls outside a deployment that its days miss
    (I-09, UC-13 E12.1).

    Args:
        period: The days that the coordinator gave.
        deployment: The deployment's period; an open one runs up to now.
        utc_offset: The deployment's offset from UTC.
        now: The trusted clock's time.

    Returns:
        True when the first day comes before the placement's day or the last day comes after the
        end's day, or after today while the deployment runs.
    """
    first = local_date(deployment.start, utc_offset)
    last = local_date(deployment.end or now, utc_offset)
    return period.start < first or period.end > last


def stay_in(
    period: Period, deployment: Interval[dt.datetime], utc_offset: dt.timedelta
) -> Interval[dt.datetime]:
    """Give the instants of the days that a coordinator typed for a deployment's period.

    The instants run from the place's midnight that starts the first day to the one that starts
    the last day, so nights_in gives the period's nights. A period that lies outside the
    deployment keeps its days whole, so one that runs past the end still meets the camera's next
    deployment (UC-13 E12.1). A period that starts on the deployment's first day or later starts
    no earlier than the deployment: a camera placed at 09:00 on a day that another deployment of
    it ended at 08:00 leaves that earlier deployment's morning out of the period (I-06).

    Args:
        period: The days, whatever their fit (see fit_of); the last day comes after the first.
        deployment: The deployment's period.
        utc_offset: The deployment's offset from UTC.

    Returns:
        The period's instants.
    """
    zone = dt.timezone(utc_offset)
    start = dt.datetime.combine(period.start, dt.time(), tzinfo=zone)
    end = dt.datetime.combine(period.end, dt.time(), tzinfo=zone)
    if period.start < local_date(deployment.start, utc_offset):
        return Interval(start, end)
    return Interval(max(start, deployment.start), end)


def next_number(numbers: Collection[int]) -> int:
    """Give the number of a new habitat: one after the highest, or 1 for the first (UC-13 V3.2).

    Args:
        numbers: The numbers that the organisation's habitats already hold.

    Returns:
        The new number, which no habitat holds.
    """
    return max(numbers, default=0) + 1


def checked_distance(distance: float) -> float:
    """Refuse a reference distance that no photo can be taken at (UC-13 V7.1).

    Args:
        distance: The distance in metres that the coordinator typed.

    Returns:
        The distance, when it is a finite number of metres above zero.

    Raises:
        InvalidInputError: When the distance is zero, negative, infinite or not a number; a
            record cannot carry the last two, since JSON writes neither. The screen takes only a
            positive number, so the local API answers the error with 422 at the parameter
            ``distance`` of record_reference_distance, and the message omits the value.
    """
    if not math.isfinite(distance) or distance <= 0:
        message = "a reference distance is a finite, positive number of metres"
        raise InvalidInputError(_DISTANCE_INPUT, message)
    return distance


def name_after_fixes(name: str, fixes: Sequence[str | None]) -> str:
    """Give the name that a restore leaves, after the fixes the coordinator accepted (D-674).

    One rule serves the restore of a camera, a deployment and a survey: the first fix that gives
    another name wins, and without one the object keeps its own. Example: CAM 203, restored
    while a new camera holds that label, with the fix «CAM 203-b», becomes CAM 203-b.

    Args:
        name: The object's name before the restore, such as a camera's identifier.
        fixes: The new name that each accepted fix gives, or None for a fix that gives none.

    Returns:
        The name after the fixes.
    """
    return next((fix for fix in fixes if fix is not None), name)


def working_nights(
    first: dt.date, last: dt.date, idle: Collection[Interval[dt.date]]
) -> list[dt.date]:
    """Give the nights of a stay at a station on which the camera worked.

    A period without work runs from the last day the camera was known to work to the day a visit
    found it off, and its nights are those that the trap-nights leave out (D-648, UC-35). Its last
    day starts no night of the period, as nights_in counts it. Example: a stay from 1 to 11 March
    with a period without work from 4 to 6 March works the 8 nights of 1 to 3 and 6 to 10 March.

    Args:
        first: The local day of the stay's start.
        last: The local day of its end, or today for a stay that has not ended.
        idle: The local days of each period without work; an open one runs to the stay's end.

    Returns:
        The nights, each by the local day on whose evening it starts.
    """
    return [
        night
        for night in nights_between(first, last)
        if not any(
            period.start <= night and (period.end is None or night < period.end) for period in idle
        )
    ]


def nights_inside(nights: Collection[dt.date], period: Interval[dt.date]) -> int:
    """Count the nights that fall inside a survey's period, both of its days included (D-609).

    Each survey counts only the nights of its deployments inside its own period. Example: a
    deployment from 20 October 2025 to 20 January 2026 counts 12 nights in a survey that ends on
    31 October 2025 and 8 nights in one that starts on 12 January 2026.

    Args:
        nights: The nights of one deployment.
        period: The survey's period; an open end counts every night from the start.

    Returns:
        The number of nights inside the period.
    """
    return sum(
        1
        for night in nights
        if period.start <= night and (period.end is None or night <= period.end)
    )


def shown_period(period: Interval[dt.date]) -> Period:
    """Give a survey's period as the screens show it, with both of its days.

    Args:
        period: The survey's period.

    Returns:
        The first and the last day.

    Raises:
        ValueError: When the period has no end; create_survey always gives one.
    """
    if period.end is None:
        message = "a survey's period always has an end (UC-35 main-create.1)"
        raise ValueError(message)
    return Period(start=period.start, end=period.end)


def grouping_digest(deployments: Collection[uuid.UUID]) -> str:
    """Give a digest of the deployments that a survey groups, whatever their order.

    The undo of a survey's restore compares the digest at the restore with the digest now, so
    one deployment added and another removed since still show (UC-35 V2.4, D-674).

    Args:
        deployments: The identifiers of the deployments, deleted ones included.

    Returns:
        The SHA-256, in hexadecimal, of the sorted identifiers, one per line.
    """
    lines = "\n".join(sorted(str(deployment) for deployment in deployments))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def written_since(record: RecordId | None, restore: RecordId) -> bool:
    """Tell whether a row's record was made in the millisecond of a restore's record or later.

    A record identifier is a UUID version 7 whose first 48 bits hold the trusted time of its
    making (D-371, D-580), so two computers that hold the same records read the same answer
    from the two identifiers (D-674, D-711). A record of the restore's millisecond counts as
    later, because no time orders the two. Example: a deployment's record of 20 October follows
    a restore of 19 October, and a deployment's record of May that reaches the computer late
    does not.

    Args:
        record: The record that last wrote a row naming the restored object; None while that
            shared record has not reached this computer.
        restore: The restore's record.

    Returns:
        True when the record was made in the restore's millisecond or later, or is unknown here.
    """
    if record is None:
        return True
    return record.int >> _BITS_AFTER_THE_TIME >= restore.int >> _BITS_AFTER_THE_TIME


PROTECTED_DECIMALS: Final = 1
"""Decimal places of a protected station's position: 0.1 degree is about 11 km (D-672, D-949)."""

GENERALISED_KM: Final = 1.0
"""The precision, in kilometres, of an area drawn from generalised positions (D-672)."""

PROTECTED_KM: Final = 11.0
"""The precision, in kilometres, of an area that holds a protected station (D-672, D-949)."""

RESTORED_NAME_SUFFIX: Final = " (restaurada)"
"""What a restore proposes to add to a survey's name when a live survey holds it (D-674).

The proposed name is data that the screen shows and the coordinator may keep, so it is written
in the language of the screens (C1 of D-1063). Example: «Piloto 2024 (restaurada)».
"""

_CLOSE_SHORT_NAME: Final = 8
"""The longest name, in characters, that one edit already makes close to another (D-623)."""


class UndoChange(StrEnum):
    """What undoing a survey's or a camera's restore changes, as keys that the window words.

    A key that carries a value joins it after a colon, such as «name_returns:Piloto 2024» or
    «identifier_returns:CAM 203» (D-674, D-711).
    """

    DELETED_AGAIN = "deleted_again"
    NAME_RETURNS = "name_returns"
    IDENTIFIER_RETURNS = "identifier_returns"
    DEPLOYMENTS_STOP_COUNTING = "deployments_stop_counting"
    TRAP_NIGHTS_STOP_COUNTING = "trap_nights_stop_counting"
    # A deployment's restore may have given it an end and another code (UC-13 E13, D-711).
    END_RETURNS = "end_returns"
    END_RETURNS_OPEN = "end_returns_open"
    CODE_RETURNS = "code_returns"


class UndoBlocker(StrEnum):
    """The act since a survey's restore that blocks its undo, as a key that the window words.

    UC-35 V2.4 names three acts: a change of the survey, an added or removed deployment, and an
    exported package. A deployment's key carries its code after a colon (D-674).
    """

    SURVEY_CHANGED = "survey_changed"
    DEPLOYMENT_ADDED = "deployment_added"
    DEPLOYMENT_REMOVED = "deployment_removed"
    DEPLOYMENTS_CHANGED = "deployments_changed"
    # A camera's restore is blocked by a change of the camera, or by an event, a deployment or
    # a spelling written since that names it (UC-12 V4, D-674).
    CAMERA_CHANGED = "camera_changed"
    CAMERA_NAMED = "camera_named"


def keyed(key: StrEnum, value: object | None = None) -> str:
    """Give a key of a preview with its value, the form that the window reads.

    Args:
        key: The key, such as UndoChange.NAME_RETURNS.
        value: The value that the key carries, or None for a key without one.

    Returns:
        The key alone, or the key and the value joined by a colon, such as «name_returns:PIL».
    """
    return key.value if value is None else f"{key.value}:{value}"


def generalise_protected(position: Position) -> Position:
    """Give a protected station's position at about 11 km, from its generalised position.

    Members other than coordinators never read exact coordinates, so the coarser position comes
    from the position at about 1 km (D-354, D-672, D-949). Example: -0.61, -78.29 gives -0.6, -78.3.

    Args:
        position: The station's generalised position.

    Returns:
        The position rounded to one decimal place of a degree.
    """
    return Position(
        latitude=round(position.latitude, PROTECTED_DECIMALS),
        longitude=round(position.longitude, PROTECTED_DECIMALS),
    )


def extent_of(positions: Collection[Position]) -> Extent | None:
    """Give the smallest rectangle that holds some positions, the model's rule for a survey's area.

    The conceptual model derives C4.area from the stations' exact positions and C4.generalisedArea
    from their generalised ones, and leaves both empty while no station has a position. Example:
    -0.60, -78.30 and -0.62, -78.28 give south -0.62, west -78.30, north -0.60 and east -78.28.

    Args:
        positions: The positions of the stations, as the member may see them.

    Returns:
        The rectangle, or None when there is no position.
    """
    if not positions:
        return None
    latitudes = [position.latitude for position in positions]
    longitudes = [position.longitude for position in positions]
    return Extent(
        south=min(latitudes), west=min(longitudes), north=max(latitudes), east=max(longitudes)
    )


def edit_distance(first: str, second: str) -> int:
    """Count the edits that turn one text into another: insert, delete, replace or swap two.

    A swap of two neighbouring characters counts as one edit, since a typist makes it in one
    slip. Example: «Reconix» and «Reconyx» differ by one replacement.

    Args:
        first: One text.
        second: The other text.

    Returns:
        The smallest number of edits.
    """
    previous: list[int] = []
    current = list(range(len(second) + 1))
    for i, mine in enumerate(first, start=1):
        before, previous, current = previous, current, [i] + [0] * len(second)
        for j, theirs in enumerate(second, start=1):
            current[j] = min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (mine != theirs),
            )
            if i > 1 and j > 1 and mine == second[j - 2] and first[i - 2] == theirs:
                current[j] = min(current[j], before[j - 2] + 1)
    return current[-1]


def close_names(typed: str, recorded: Collection[str]) -> list[str]:
    """Give the recorded names close to a typed one, the closest first (D-623).

    Two names are close when, compared without case and with their spaces folded, one edit
    turns one into the other, or two edits for names longer than eight characters. A name
    recorded exactly as typed is no other name, so it never counts. Example: «Reconix» is close
    to «Reconyx», and «reconyx» too; «Bushnell» is not.

    Args:
        typed: The name that the coordinator types.
        recorded: The names already on the list.

    Returns:
        The close names, by their number of edits and then by name.
    """
    mine = _folded(typed)
    found: list[tuple[int, str]] = []
    for name in recorded:
        theirs = _folded(name)
        allowed = 1 if max(len(mine), len(theirs)) <= _CLOSE_SHORT_NAME else 2
        edits = edit_distance(mine, theirs)
        if name != typed and edits <= allowed:
            found.append((edits, name))
    return [name for _, name in sorted(found)]


def free_name_like(name: str, taken: Collection[str]) -> str:
    """Give a free name near a survey's own, for a restore whose name a live survey holds.

    Example: «Piloto 2024» gives «Piloto 2024 (restaurada)», or «Piloto 2024 (restaurada 2)»
    when that name is taken too (D-674).

    Args:
        name: The survey's name.
        taken: The names that live surveys hold.

    Returns:
        The first of those names that no live survey holds.
    """
    proposed = f"{name}{RESTORED_NAME_SUFFIX}"
    number = 2
    while proposed in taken:
        proposed = f"{name}{RESTORED_NAME_SUFFIX[:-1]} {number})"
        number += 1
    return proposed


def _folded(name: str) -> str:
    """Give a name without case and with each run of spaces as one, for comparing names."""
    return " ".join(name.casefold().split())


# The state that each kind of camera event leaves (Camera.state, D-612). A correction leaves no
# state of its own: it undoes the event it names, so the event before that one decides (D-624).
STATE_AFTER: Final[Mapping[CameraEventKind, CameraState]] = types.MappingProxyType(
    {
        CameraEventKind.REGISTERED: CameraState.REGISTERED,
        CameraEventKind.RETRIEVED_AND_WORKING: CameraState.REGISTERED,
        CameraEventKind.RETRIEVED_AND_FAILED: CameraState.FAULTY,
        CameraEventKind.NOT_FOUND_AT_A_VISIT: CameraState.LOST,
        CameraEventKind.LOST: CameraState.LOST,
        CameraEventKind.STOLEN: CameraState.LOST,
        CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT: CameraState.FAULTY,
        CameraEventKind.REPAIRED: CameraState.REGISTERED,
        CameraEventKind.WRITTEN_OFF: CameraState.RETIRED,
        CameraEventKind.WITHDRAWN_FROM_USE: CameraState.RETIRED,
        CameraEventKind.RECOVERED: CameraState.REGISTERED,
        CameraEventKind.RECOVERED_DAMAGED: CameraState.FAULTY,
    }
)

LOSING_EVENTS: Final = frozenset(
    {CameraEventKind.NOT_FOUND_AT_A_VISIT, CameraEventKind.LOST, CameraEventKind.STOLEN}
)
"""The events that lose a camera; its deployment ends on its last date verified working (D-910)."""

RETRIEVALS: Final = frozenset(
    {CameraEventKind.RETRIEVED_AND_WORKING, CameraEventKind.RETRIEVED_AND_FAILED}
)
"""The two retrievals, which the form for visits records (UC-13 V11, D-649)."""

# The events that each state allows next, from the transitions of the class Camera (D-612,
# D-616, D-910). No event makes a camera Deployed: saving its deployment does (UC-13), and a
# Retired camera takes no event.
_ALLOWED_FROM: Final[Mapping[CameraState, frozenset[CameraEventKind]]] = types.MappingProxyType(
    {
        CameraState.REGISTERED: frozenset(
            {CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, CameraEventKind.WITHDRAWN_FROM_USE}
        ),
        CameraState.DEPLOYED: RETRIEVALS | LOSING_EVENTS,
        CameraState.FAULTY: frozenset({CameraEventKind.REPAIRED, CameraEventKind.WRITTEN_OFF}),
        CameraState.LOST: frozenset(
            {
                CameraEventKind.RECOVERED,
                CameraEventKind.RECOVERED_DAMAGED,
                CameraEventKind.WRITTEN_OFF,
            }
        ),
        CameraState.RETIRED: frozenset(),
    }
)


def possible_events(state: CameraState) -> frozenset[CameraEventKind]:
    """Give the events that a camera in a state may take next (D-612, UC-12 E2).

    Example: a Lost camera may be recovered, recovered damaged or written off, never repaired.

    Args:
        state: The camera's state.

    Returns:
        The kinds of event; none for a Retired camera.
    """
    return _ALLOWED_FROM[state]


@dataclass(frozen=True)
class DatedEvent:
    """What the order of a camera's events reads from one event.

    Attributes:
        id: The event's identifier.
        kind: What happened.
        date: The day it happened.
        record: The record that wrote the event, a UUID version 7 that starts with the time of
            its making (D-580); None while that record has not reached this computer.
        corrected: The event that this one undoes, for a correction.
    """

    id: CameraEventId
    kind: CameraEventKind
    date: dt.date
    record: RecordId | None
    corrected: CameraEventId | None


def last_event(events: Iterable[DatedEvent]) -> DatedEvent | None:
    """Give a camera's last event that stands: no correction, and undone by none (D-612, D-624).

    The registration comes first whatever its date, since a camera may be registered today for
    the field work of an earlier season (Q20 of create_camera). The other events follow by date,
    then by the time their records were made, so two events of one day keep the order in which
    the coordinators recorded them. Every computer that holds the same records therefore names
    the same last event, whatever order the records arrived in.

    Example: retrieved and failed on 2 June, then repaired on 19 October and its correction;
    the last event that stands is the retrieval.

    Args:
        events: Every event of the camera, corrections included.

    Returns:
        The last event that stands, or None when none stands.
    """
    every = list(events)
    standing = events_that_stand(every)
    return max((x for x in every if x.id in standing), key=_in_order, default=None)


def events_that_stand(events: Iterable[DatedEvent]) -> frozenset[CameraEventId]:
    """Give the events of a camera that stand: no correction, and undone by none (D-612, D-624).

    A correction undoes exactly one earlier event, the one it names (A36 of the conceptual
    model), so an event that stands is one that still decides the camera's state. Example:
    retrieved and failed on 2 June, repaired on 10 June, and the repair corrected on 16 June;
    only the registration and the retrieval stand.

    Args:
        events: Every event of the camera, corrections included.

    Returns:
        The identifiers of the events that stand.
    """
    every = list(events)
    undone = {event.corrected for event in every if event.corrected is not None}
    return frozenset(
        event.id
        for event in every
        if event.kind is not CameraEventKind.CORRECTION and event.id not in undone
    )


def in_history_order(events: Iterable[DatedEvent]) -> list[DatedEvent]:
    """Give a camera's events in the order of its history, corrections included (UC-12 Retrieve).

    The order is the one that finds the last event: the registration, then date, then the time
    each record was made, so every computer shows one history.

    Args:
        events: Every event of the camera.

    Returns:
        The events, the earliest first.
    """
    return sorted(events, key=_in_order)


def _in_order(event: DatedEvent) -> tuple[bool, dt.date, str, str]:
    """Give the key that orders a camera's events: the registration, then date and making time."""
    made = "" if event.record is None else str(event.record)
    return (event.kind is not CameraEventKind.REGISTERED, event.date, made, str(event.id))


def state_after(events: Iterable[DatedEvent]) -> CameraState | None:
    """Give the state that a camera's events leave, outside any Active deployment (D-612).

    Args:
        events: Every event of the camera, corrections included.

    Returns:
        The state that the last event that stands leaves, or None when no event stands.
    """
    last = last_event(events)
    return None if last is None else STATE_AFTER[last.kind]


def allowed_dates(last: dt.date | None, open_start: dt.date | None, today: dt.date) -> Period:
    """Give the dates that a camera's next event may take (D-622, D-637, UC-12 E4).

    The dates run from the camera's last event, or from the start of its current deployment
    when that is later, to today. Example: last event on 10 March, deployment since 28 April,
    today 19 October: the dates run from 28 April to 19 October.

    Args:
        last: The day of the camera's last event that stands; None when none stands.
        open_start: The local day on which its Active deployment started; None without one.
        today: Today by PACHA's clock, at the camera's place.

    Returns:
        The first and the last date allowed, both included.
    """
    earliest = max((day for day in (last, open_start) if day is not None), default=today)
    return Period(start=earliest, end=today)


def end_of_day(day: dt.date, utc_offset: dt.timedelta) -> dt.datetime:
    """Give the last millisecond of a local day, the end of a deployment that a loss ends.

    A camera not found, lost or stolen worked on its last date verified working, so every photo
    of that day stays inside the deployment, while the night that starts that evening counts in
    no effort (D-395, D-910). Example: verified working on 27 August at UTC-5, the deployment
    ends at 04:59:59.999 UTC on 28 August, and its last night is that of 26 August.

    Args:
        day: The last date the camera was verified working.
        utc_offset: The offset from UTC of the deployment's place.

    Returns:
        The instant, in UTC.
    """
    midnight = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), tzinfo=dt.UTC)
    return midnight - utc_offset - dt.timedelta(milliseconds=1)
