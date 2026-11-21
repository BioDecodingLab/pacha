"""Unit tests of the rules that shape the results of the camera queries (UC-12)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.camera_views import (
    code_only_place,
    free_identifier_like,
    height_band,
    names_disagree,
    registration_outcome,
    standing_last,
    state_after_undo,
    station_place,
)
from pacha.field_register.rules import DatedEvent
from pacha.shared_kernel.dtos import HeightBand, Position, StationPlace
from pacha.shared_kernel.enumerations import CameraEventKind, CameraState, RegistrationOutcomeKind
from pacha.shared_kernel.identifiers import CameraEventId
from pacha.shared_kernel.values import CameraNames

_HERE = Position(latitude=-0.61, longitude=-78.29)
_EXACT = Position(latitude=-0.6132, longitude=-78.2871)


def _event(kind: CameraEventKind, day: int) -> DatedEvent:
    return DatedEvent(
        id=CameraEventId(uuid.uuid4()),
        kind=kind,
        date=dt.date(2026, 10, day),
        record=None,
        corrected=None,
    )


def _photos(make: str | None, model: str | None, serial: str | None) -> CameraNames:
    return CameraNames(camera_make=make, camera_model=model, serial_number=serial, card="ST06_R5")


@pytest.mark.parametrize(
    ("altitude", "band"),
    [(3499.9, (3000, 3500)), (3500.0, (3500, 4000)), (0.0, (0, 500)), (3620.0, (3500, 4000))],
)
def test_the_band_holds_its_lower_edge_and_leaves_out_its_upper_edge(
    altitude: float, band: tuple[int, int]
) -> None:
    assert height_band(altitude) == HeightBand(from_metres=band[0], to_metres=band[1])


@given(st.floats(min_value=0, max_value=6500))
def test_every_band_is_500_metres_wide_and_holds_its_altitude(altitude: float) -> None:
    band = height_band(altitude)
    assert band is not None
    assert band.from_metres <= altitude < band.to_metres
    assert band.to_metres - band.from_metres == 500


def test_a_station_without_an_altitude_shows_its_place_without_a_band() -> None:
    place = station_place(
        "ST07",
        generalised=_HERE,
        altitude_metres=None,
        exact=_HERE,
        location_name=None,
        habitat=None,
    )
    assert height_band(None) is None
    assert (place.code, place.generalised_position, place.height_band) == ("ST07", _HERE, None)


def test_a_coordinator_sees_the_whole_place_and_another_role_the_code_only() -> None:
    coordinator = station_place(
        "ST07",
        generalised=_HERE,
        altitude_metres=3620.0,
        exact=_EXACT,
        location_name="Ridge trail",
        habitat="paramo",
    )
    empty = dict.fromkeys(set(StationPlace.model_fields) - {"code"})
    assert coordinator == StationPlace(
        code="ST07",
        generalised_position=_HERE,
        height_band=HeightBand(from_metres=3500, to_metres=4000),
        exact_coordinates=_EXACT,
        location_name="Ridge trail",
        height=3620.0,
        habitat="paramo",
    )
    assert code_only_place("ST07") == StationPlace.model_validate({"code": "ST07", **empty})


def test_a_restored_camera_takes_the_next_free_letter_then_a_number() -> None:
    letters = {f"CAM 203-{letter}" for letter in "bcdefghijklmnopqrstuvwxyz"}
    assert free_identifier_like("CAM 203", {"CAM 203"}) == "CAM 203-b"
    assert free_identifier_like("CAM 203", {"CAM 203", "CAM 203-b"}) == "CAM 203-c"
    assert free_identifier_like("CAM 203", letters) == "CAM 203-2"


def test_names_in_capitals_agree_and_another_serial_number_disagrees() -> None:
    recorded = ("Bushnell", "119938C", "SN 1")
    assert not names_disagree(recorded, _photos("BUSHNELL", "119938c", "SN 1"))
    assert not names_disagree((None, None, None), _photos("BUSHNELL", "119938C", "SN 2"))
    assert names_disagree(recorded, _photos("BUSHNELL", "119938C", "SN 2"))
    assert names_disagree(("Reconyx", None, None), _photos("BUSHNELL", None, None))


@pytest.mark.parametrize(
    ("live", "deleted", "mine", "outcome"),
    [
        (True, False, True, RegistrationOutcomeKind.REGISTERED),
        (True, True, False, RegistrationOutcomeKind.REFUSED),
        (False, True, False, RegistrationOutcomeKind.RESTORE_PROPOSED),
        (False, False, False, RegistrationOutcomeKind.LEFT_OUT),
    ],
)
def test_each_row_of_a_table_gets_its_outcome(
    *, live: bool, deleted: bool, mine: bool, outcome: RegistrationOutcomeKind
) -> None:
    found = registration_outcome(live_holder=live, deleted_holder=deleted, registered_by_table=mine)
    assert found is outcome


def test_an_undone_event_gives_back_the_state_of_the_event_before_it() -> None:
    registered = _event(CameraEventKind.REGISTERED, 1)
    failed = _event(CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT, 2)
    withdrawn = _event(CameraEventKind.WITHDRAWN_FROM_USE, 3)
    events = [registered, failed, withdrawn]
    assert state_after_undo(events, withdrawn, deployed_after=False) is CameraState.FAULTY
    assert state_after_undo(events, withdrawn, deployed_after=True) is CameraState.DEPLOYED
    assert state_after_undo([withdrawn], withdrawn, deployed_after=False) is CameraState.REGISTERED


def test_a_camera_whose_registration_has_not_arrived_has_no_last_event() -> None:
    with pytest.raises(LookupError):
        standing_last([])
    registered = _event(CameraEventKind.REGISTERED, 5)
    assert standing_last([registered, _event(CameraEventKind.LOST, 4)]).kind is CameraEventKind.LOST
