"""How the register reads the camera and the station that the team typed (D-620, D-655).

The first import of a register finds no listed station, so the import proposes the new stations
from the entries themselves. The stations' distances are counted north of one invented point.
"""

import dataclasses
import datetime as dt
import math
import uuid

import pytest

from pacha.field_register.domain import (
    Camera,
    Carcass,
    CarcassId,
    Deployment,
    Entry,
    Station,
    read_camera_label,
)
from pacha.field_register.import_doubts import proposed_stations
from pacha.field_register.import_views import STATION_JOIN_DEFAULTS, place_at_station
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import FeatureType, VisitAction
from pacha.shared_kernel.identifiers import OrganisationId, VisitId
from pacha.shared_kernel.values import Interval
from tests.support.field_register import HERE, entry, typed_time

OFFSET = dt.timedelta(hours=-5)


@pytest.mark.parametrize(
    ("typed", "label"),
    [
        ("CAM CT 22", "CAM 22"),
        ("CAMCT22", "CAM 22"),
        ("cam ct22", "CAM 22"),
        ("CAM22", "CAM 22"),
        (" CAM  22 ", "CAM 22"),
        ("CT 22", "CT 22"),
        ("CAM 022", "CAM 022"),
        # «CT» is the camera's mark only after an owner of three letters or more.
        ("ACT 7", "ACT 7"),
        ("PECT 22", "PECT 22"),
        ("  the new camera ", "the new camera"),
        ("the new camera", "the new camera"),
    ],
)
def test_a_camera_label_reads_by_its_owner_and_number(typed: str, label: str) -> None:
    assert read_camera_label(typed) == label


def _carcass(*, supplied: bool) -> Carcass:
    return Carcass(
        id=CarcassId(uuid.UUID(int=3)),
        supplied=supplied,
        animal=None,
        weight=None,
        state=None,
        visit=VisitId(uuid.UUID(int=2)),
    )


def _deployment(*, bait: bool) -> Deployment:
    organisation = OrganisationId(uuid.UUID(int=1))
    deployment = Deployment.create(
        "ST22 CAM 207 2025-03-02",
        Interval(dt.datetime(2025, 3, 2, 14, tzinfo=dt.UTC), None),
        OFFSET,
        Camera.create("CAM 207", organisation),
        Station.create("ST22", organisation, position=HERE),
    )
    return dataclasses.replace(deployment, bait_use=bait)


@pytest.mark.parametrize(
    ("bait", "supplied", "expected"),
    [(False, False, False), (False, True, True), (True, False, True)],
    ids=["found", "supplied", "found-beside-bait"],
)
def test_a_carcass_makes_the_place_a_carcass_feature_and_a_supplied_one_is_bait(
    *, bait: bool, supplied: bool, expected: bool
) -> None:
    changed = _deployment(bait=bait).with_carcasses([_carcass(supplied=supplied)])

    assert (changed.feature_type, changed.bait_use) == (FeatureType.CARCASS, expected)


def test_a_deployment_without_a_carcass_stays_as_it_is() -> None:
    deployment = _deployment(bait=False)

    assert deployment.with_carcasses([]) is deployment


def _north(metres: float) -> Position:
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=HERE.latitude + degrees, longitude=HERE.longitude)


def _placed(number: int, day: int, station: str, metres_north: float = 0) -> Entry:
    reading = _north(metres_north)
    placed = entry(number, VisitAction.PLACEMENT, typed_time(2025, 3, day, 9, 0))
    return dataclasses.replace(placed, station_name=station, gps_reading=reading)


def test_the_first_visit_at_a_place_names_the_station_that_later_typos_join() -> None:
    # The entries come out of order, so the visit's day decides which name the station takes.
    later, first = _placed(1, 9, "Rio Klaro", 20), _placed(2, 2, "Rio Claro")

    found = proposed_stations([later, first], OFFSET, [], STATION_JOIN_DEFAULTS)

    assert {found[e.identifier].code for e in (first, later)} == {"Rio Claro"}
    assert found[later.identifier].far_from is None


def test_a_name_typed_far_from_its_proposed_station_proposes_one_of_its_own() -> None:
    first, far = _placed(1, 2, "Rio Claro"), _placed(2, 9, "Rio Claro", 400)

    found = proposed_stations([first, far], OFFSET, [], STATION_JOIN_DEFAULTS)

    assert found[far.identifier].far_from == found[first.identifier]
    assert found[far.identifier].id != found[first.identifier].id


def test_an_entry_at_a_listed_station_proposes_no_new_one() -> None:
    listed = Station.create("Rio Claro", OrganisationId(uuid.UUID(int=1)), position=HERE)
    placed = _placed(1, 2, "Rio Claro")

    found = proposed_stations([placed], OFFSET, [listed], STATION_JOIN_DEFAULTS)

    assert not found


@pytest.mark.parametrize(
    ("typed", "metres", "expected"),
    [("RIO  CLARO", 60, "measured"), ("Rio Claro", 10, "measured"), ("Rio Claro", 390, "far")],
    ids=["inner-spaces", "a-station-without-a-point-first", "the-nearer-of-two-far-ones"],
)
def test_an_entry_reads_the_nearest_measured_station_of_its_name(
    typed: str, metres: float, expected: str
) -> None:
    organisation = OrganisationId(uuid.UUID(int=1))
    no_point = Station.create("Rio Claro", organisation)
    measured = Station.create("Rio Claro", organisation, position=HERE)
    # A code that sorts first, so only the distance can put the nearer station ahead of it.
    far = Station.create("RIO CLARO", organisation, position=_north(800))
    stations = [no_point, measured] if expected == "measured" else [far, measured]

    found = place_at_station(typed, _north(metres), stations, STATION_JOIN_DEFAULTS)

    if expected == "measured":
        assert found.station == measured.id
    else:
        assert found.far_from == measured
