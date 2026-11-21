"""The rules that shape what the screens of Manage cameras show (UC-12).

Each rule reads values that the service has already read from the register's own file, so the
rules open no file and change nothing (D-1057). The service composes them into the results of
get_camera, list_cameras and the previews of an undo or a changed retrieval.
"""

import string
from collections.abc import Collection, Iterable
from typing import Final

from pacha.field_register.rules import DatedEvent, last_event, state_after
from pacha.shared_kernel.dtos import HeightBand, Position, StationPlace
from pacha.shared_kernel.enumerations import CameraState, RegistrationOutcomeKind
from pacha.shared_kernel.values import CameraNames

HEIGHT_BAND_METRES: Final = 500
"""The width of a station's height band (D-874), such as 3500-4000 m."""

_SUFFIXES: Final = string.ascii_lowercase[1:]
"""The letters that a restored camera's identifier takes in turn: «-b», then «-c» (D-674)."""


def height_band(altitude_metres: float | None) -> HeightBand | None:
    """Give the 500 m band that holds an altitude, or None when the altitude is unknown.

    Example: 3,620 m lies in the band from 3,500 to 4,000 m (D-874).

    Args:
        altitude_metres: The station's altitude.

    Returns:
        The band, its lower edge included and its upper edge left out.
    """
    if altitude_metres is None:
        return None
    lower = int(altitude_metres // HEIGHT_BAND_METRES) * HEIGHT_BAND_METRES
    return HeightBand(from_metres=lower, to_metres=lower + HEIGHT_BAND_METRES)


# pylint: disable-next=too-many-arguments  # One keyword per fact of the station that a role sees.
def station_place(  # noqa: PLR0913  # One keyword per fact of the station that a coordinator sees.
    code: str,
    *,
    generalised: Position | None,
    altitude_metres: float | None,
    exact: Position | None,
    location_name: str | None,
    habitat: str | None,
) -> StationPlace:
    """Give a station's place as a coordinator sees it, with every fact that the register holds.

    A coordinator sees the code, the generalised position, the height band, the exact
    coordinates, the location's name, the height and the habitat (D-354, D-874). A fact that the
    station lacks stays empty, so a station without an altitude shows no band.

    Args:
        code: The station's code, such as ST07.
        generalised: The position rounded to about 1 km, or None when the station has none.
        altitude_metres: The station's altitude, which gives the band and the height.
        exact: The exact coordinates, or None when the station has none.
        location_name: The location's name.
        habitat: The habitat's name.

    Returns:
        The place.
    """
    return StationPlace(
        code=code,
        generalised_position=generalised,
        height_band=height_band(altitude_metres),
        exact_coordinates=exact,
        location_name=location_name,
        height=altitude_metres,
        habitat=habitat,
    )


def code_only_place(code: str) -> StationPlace:
    """Give a station's place as get_camera shows it to a member who is no coordinator.

    Such a member sees the station's code only, never its position, band or coordinates (UC-12
    Retrieve step 2, D-635). The list of deployments of UC-13 differs: it gives experts and
    specialists a generalised position too (D-672).

    Args:
        code: The station's code, such as ST07.

    Returns:
        The place with its code and every other fact empty.
    """
    return StationPlace(
        code=code,
        generalised_position=None,
        height_band=None,
        exact_coordinates=None,
        location_name=None,
        height=None,
        habitat=None,
    )


def free_identifier_like(identifier: str, taken: Collection[str]) -> str:
    """Give a free identifier near a camera's own, for a restore whose identifier is taken.

    Example: «CAM 203» gives «CAM 203-b», or «CAM 203-c» when «CAM 203-b» is taken too
    (D-674). After «-z», the numbered forms «-2», «-3» follow.

    Args:
        identifier: The deleted camera's identifier.
        taken: The identifiers that cameras which are not deleted hold.

    Returns:
        The first of those identifiers that no such camera holds.
    """
    for letter in _SUFFIXES:
        proposed = f"{identifier}-{letter}"
        if proposed not in taken:
            return proposed
    number = 2
    while f"{identifier}-{number}" in taken:
        number += 1
    return f"{identifier}-{number}"


def state_after_undo(
    events: Iterable[DatedEvent], undone: DatedEvent, *, deployed_after: bool
) -> CameraState:
    """Give the state that a camera takes back when the undo of its last event takes effect.

    A camera with an Active deployment after the undo is Deployed, whether the undo reopens the
    deployment or the event came during it (D-612, D-624). Otherwise the last event that stands
    once the undone one leaves decides, and a camera with none is Registered. Example: a theft
    that ended CAM 212's deployment at ST16 returns the camera to Deployed (UC-12 V5).

    Args:
        events: Every event of the camera, corrections included.
        undone: The event that the undo takes back.
        deployed_after: Whether the camera has an Active deployment once the undo takes effect.

    Returns:
        The state.
    """
    if deployed_after:
        return CameraState.DEPLOYED
    left = [event for event in events if event.id != undone.id]
    return state_after(left) or CameraState.REGISTERED


def standing_last(events: Iterable[DatedEvent]) -> DatedEvent:
    """Give a camera's last event that stands, which every camera has from its registration.

    Args:
        events: Every event of the camera, corrections included.

    Returns:
        The event.

    Raises:
        LookupError: No event stands, so the camera's registration has not reached this
            computer yet.
    """
    last = last_event(events)
    if last is None:
        message = "no event of the camera stands on this computer"
        raise LookupError(message)
    return last


def registration_outcome(
    *, live_holder: bool, deleted_holder: bool, registered_by_table: bool
) -> RegistrationOutcomeKind:
    """Give what happened to one row of a table registration (UC-12 V3.2, D-789).

    A row that the table registered holds its camera; a row whose identifier a live camera held
    before is refused (E1); a row whose identifier only a deleted camera holds waits for the
    proposal to restore that camera; any other row was left out. Example: after a table of seven
    rows, «CAM 214» is Registered, «CAM 205» Refused and «CAM 211» RestoreProposed.

    Args:
        live_holder: Whether a camera that is not deleted holds the row's identifier.
        deleted_holder: Whether a deleted camera holds it.
        registered_by_table: Whether the coordinator's last table registered it.

    Returns:
        The outcome.
    """
    if live_holder:
        if registered_by_table:
            return RegistrationOutcomeKind.REGISTERED
        return RegistrationOutcomeKind.REFUSED
    if deleted_holder:
        return RegistrationOutcomeKind.RESTORE_PROPOSED
    return RegistrationOutcomeKind.LEFT_OUT


def names_disagree(
    recorded: tuple[str | None, str | None, str | None], photos: CameraNames
) -> bool:
    """Tell whether the photos name another make, model or serial number than the record.

    Only a name that both give counts, compared without case, since the photos often write the
    make in capitals: BUSHNELL agrees with Bushnell. A name that the record lacks goes to the
    proposal of UC-12 V6 instead (D-623). Example: a card of another Bushnell 119938C carries
    another serial number, so it disagrees although the make and model agree (UC-12 E7).

    Args:
        recorded: The record's make, model and serial number.
        photos: The names that the card's photos carry.

    Returns:
        Whether one name disagrees.
    """
    shown = (photos.camera_make, photos.camera_model, photos.serial_number)
    return any(
        mine is not None and theirs is not None and mine.casefold() != theirs.casefold()
        for mine, theirs in zip(recorded, shown, strict=True)
    )
