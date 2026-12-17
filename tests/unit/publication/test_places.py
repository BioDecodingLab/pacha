"""Unit and property tests of the places and names that a package lets out (UC-11 V1, D-952)."""

import dataclasses
import math
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.metadata import Places
from pacha.publication.places import (
    PUBLISHED_UNCERTAINTY_METRES,
    ProtectedStationWithoutCodeError,
    exact_places,
    places_of,
    protect,
    rounded,
)
from pacha.publication.rows import DeploymentRow, ObservationTag
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.package_sources import deployment, medium, observation, request, sources

PUBLICATION = request(purpose=ExportPurpose.PUBLICATION)
EXACT = request(exact_places=True, password="invented-password")  # noqa: S106  # A made-up value for a test.


def _protected(code: str = "ST01", random: str | None = "X7Q2") -> DeploymentRow:
    """Make the first deployment sit at a protected station that carries a name."""
    base = deployment()
    station = dataclasses.replace(
        base.station, code=code, protected=True, random_code=random, location_name="Ridge pass"
    )
    return dataclasses.replace(base, code=f"{code}_R1", station=station)


@pytest.mark.parametrize(
    ("degrees", "tenth"),
    [
        (0.049999, 0.0),
        (0.05, 0.1),
        (0.15, 0.2),
        (0.25, 0.3),
        (-0.05, -0.1),
        (-0.45, -0.5),
        (-0.4512, -0.5),
        (-78.1406, -78.1),
        (-78.15, -78.2),
        (89.96, 90.0),
        (-179.96, -180.0),
    ],
)
def test_a_coordinate_rounds_to_the_tenth_of_a_degree_with_a_half_going_away_from_zero(
    degrees: float, tenth: float
) -> None:
    assert rounded(Position(latitude=degrees, longitude=degrees)) == Position(
        latitude=tenth, longitude=tenth
    )


def test_a_coordinate_that_rounds_to_zero_is_zero_and_never_negative_zero() -> None:
    place = rounded(Position(latitude=-0.04, longitude=-0.0001))

    assert math.copysign(1.0, place.latitude) == 1.0
    assert math.copysign(1.0, place.longitude) == 1.0


@given(
    latitude=st.floats(min_value=-90, max_value=90, allow_nan=False),
    longitude=st.floats(min_value=-180, max_value=180, allow_nan=False),
)
def test_a_rounded_place_lies_on_the_grid_of_a_tenth_of_a_degree_within_half_a_cell(
    latitude: float, longitude: float
) -> None:
    place = rounded(Position(latitude=latitude, longitude=longitude))

    for original, tenth in ((latitude, place.latitude), (longitude, place.longitude)):
        assert abs(tenth * 10 - round(tenth * 10)) < 1e-9
        assert abs(tenth - original) <= 0.05 + 1e-9
    assert rounded(place) == place


def test_a_package_without_exact_places_records_the_uncertainty_of_a_tenth_of_a_degree() -> None:
    assert places_of(request()) == Places(exact=False, uncertainty=PUBLISHED_UNCERTAINTY_METRES)
    assert PUBLISHED_UNCERTAINTY_METRES == 11_000


def test_only_an_internal_package_that_asks_for_them_carries_the_exact_places() -> None:
    assert places_of(EXACT) == Places(exact=True, uncertainty=None)
    assert places_of(request(purpose=ExportPurpose.PUBLICATION, exact_places=True)) == Places(
        exact=False, uncertainty=PUBLISHED_UNCERTAINTY_METRES
    )


@pytest.mark.parametrize(
    "asked",
    [request(), PUBLICATION, request(purpose=ExportPurpose.PUBLICATION, exact_places=True)],
    ids=["internal", "publication", "publication asking for exact places"],
)
def test_a_package_without_exact_places_holds_each_station_at_a_tenth_of_a_degree(
    asked: ExportRequest,
) -> None:
    (row,) = protect(sources(), asked).deployments

    assert row.station.position is None
    assert row.station.generalised_position == Position(latitude=-0.5, longitude=-78.1)


def test_the_place_rounds_from_the_exact_position_and_not_from_the_one_at_a_kilometre() -> None:
    base = deployment()
    # 0.0451 lies in the cell of 0.0, while its place at 1 km, 0.05, would round up to 0.1.
    station = dataclasses.replace(
        base.station,
        position=Position(latitude=0.0451, longitude=-78.0451),
        generalised_position=Position(latitude=0.05, longitude=-78.05),
    )

    (row,) = protect(sources((dataclasses.replace(base, station=station),)), request()).deployments

    assert row.station.generalised_position == Position(latitude=0.0, longitude=-78.0)


def test_a_station_with_only_a_generalised_place_rounds_that_place() -> None:
    base = deployment()
    station = dataclasses.replace(
        base.station, position=None, generalised_position=Position(latitude=-0.45, longitude=-78.14)
    )

    (row,) = protect(sources((dataclasses.replace(base, station=station),)), request()).deployments

    assert row.station.generalised_position == Position(latitude=-0.5, longitude=-78.1)


def test_a_station_with_no_place_keeps_none() -> None:
    base = deployment()
    station = dataclasses.replace(base.station, position=None, generalised_position=None)

    (row,) = protect(sources((dataclasses.replace(base, station=station),)), request()).deployments

    assert row.station.generalised_position is None


def test_an_internal_package_that_asks_for_the_exact_places_keeps_every_row_as_it_is() -> None:
    package = sources()

    assert protect(package, EXACT) == package


def test_a_publication_hides_the_name_and_replaces_the_code_of_a_protected_station_everywhere() -> (
    None
):
    package = sources(
        (_protected(),),
        (dataclasses.replace(medium(), file_name="img_st01_0001.JPG"),),
        (
            dataclasses.replace(
                observation(),
                comments="Seen near ST01.",
                tags=(dataclasses.replace(_tag(), name="ST01 site", value="by ST01"),),
            ),
        ),
    )

    protected = protect(package, PUBLICATION)

    (row,) = protected.deployments
    assert (row.code, row.station.code, row.station.location_name) == ("X7Q2_R1", "X7Q2", None)
    assert protected.media[0].file_name == "img_X7Q2_0001.JPG"
    assert protected.observations[0].comments == "Seen near X7Q2."
    assert [(tag.name, tag.value) for tag in protected.observations[0].tags] == [
        ("X7Q2 site", "by X7Q2")
    ]


def test_the_code_of_a_protected_station_goes_from_the_rows_of_an_open_station_too() -> None:
    open_station = deployment(2)
    package = sources(
        (_protected(), open_station),
        (dataclasses.replace(medium(), deployment=open_station.id),),
        (
            dataclasses.replace(
                observation(),
                deployment=open_station.id,
                behavior="walks to ST01",
                individual="ST01-T1",
                comments="the same tapir as at ST01",
            ),
        ),
    )

    protected = protect(package, PUBLICATION)

    (hidden_observation,) = protected.observations
    assert hidden_observation.behavior == "walks to X7Q2"
    assert hidden_observation.individual == "X7Q2-T1"
    assert hidden_observation.comments == "the same tapir as at X7Q2"
    assert protected.deployments[1].code == "ST02_R1"


def test_a_publication_leaves_no_text_of_any_row_that_holds_the_code_of_a_protected_station() -> (
    None
):
    base = deployment(2)
    open_station = dataclasses.replace(
        base,
        code="ST02_R1 after ST01",
        feature_type="trail ST01",
        camera=dataclasses.replace(
            base.camera, identifier="CAM ST01", make="ST01 Co", model="Trail ST01"
        ),
        station=dataclasses.replace(base.station, code="ST02-ST01", location_name="near ST01"),
    )
    watched = dataclasses.replace(
        observation(),
        deployment=open_station.id,
        scientific_name="Tapirus ST01",
        life_stage="ST01",
        sex="ST01",
        behavior="walks to ST01",
        individual="ST01-T1",
        comments="the same tapir as at ST01",
        tags=(dataclasses.replace(_tag(), name="ST01 site", value="by ST01"),),
    )
    package = sources(
        (_protected(), open_station),
        (dataclasses.replace(medium(), deployment=open_station.id, file_name="IMG_ST01.JPG"),),
        (watched,),
    )

    protected = protect(package, PUBLICATION)

    assert "st01" not in repr(protected).lower()
    assert "ST01" in repr(package)


def test_each_protected_station_gets_its_own_random_code_in_a_text_that_names_several() -> None:
    first, second = _protected("ST1", "X7Q2"), _protected("ST10", "K3M9")
    second = dataclasses.replace(
        second,
        id=deployment(2).id,
        station=dataclasses.replace(second.station, id=deployment(2).station.id),
    )
    watched = dataclasses.replace(observation(), comments="from st10 to ST1, never ST100")

    protected = protect(sources((first, second), observations=(watched,)), PUBLICATION)

    assert protected.observations[0].comments == "from K3M9 to X7Q2, never ST100"
    assert [item.station.code for item in protected.deployments] == ["X7Q2", "K3M9"]
    assert [item.code for item in protected.deployments] == ["X7Q2_R1", "K3M9_R1"]


def test_the_camera_of_a_protected_station_loses_the_code_that_its_identifier_holds() -> None:
    base = _protected()
    camera = dataclasses.replace(base.camera, identifier="CAM-ST01")

    (row,) = protect(sources((dataclasses.replace(base, camera=camera),)), PUBLICATION).deployments

    assert row.camera.identifier == "CAM-X7Q2"


def test_a_code_inside_the_code_of_another_station_stays() -> None:
    base = _protected()
    camera = dataclasses.replace(base.camera, identifier="ST010 and ST01_B and XST01 and 1ST01")

    (row,) = protect(sources((dataclasses.replace(base, camera=camera),)), PUBLICATION).deployments

    assert row.camera.identifier == "ST010 and X7Q2_B and XST01 and 1ST01"


def test_a_code_with_a_dot_matches_only_itself_and_no_other_character() -> None:
    base = _protected("ST.1")
    camera = dataclasses.replace(base.camera, identifier="ST.1 and STx1 and ST+1")

    (row,) = protect(sources((dataclasses.replace(base, camera=camera),)), PUBLICATION).deployments

    assert row.camera.identifier == "X7Q2 and STx1 and ST+1"


@pytest.mark.parametrize(
    ("code", "text", "hidden"),
    [
        ("ST\u00df1", "CAM-ST\u00df1", "CAM-X7Q2"),
        ("ST\u00df1", "at st\u00df1 and ST\u1e9e1", "at X7Q2 and X7Q2"),
        ("ID1", "at \u0131d1 and \u0130D1", "at X7Q2 and X7Q2"),
    ],
    ids=["a code with an eszett", "the same code in other cases", "a code with a dotless i"],
)
def test_a_code_is_found_as_the_station_writes_it_whatever_the_folding_of_its_letters(
    code: str, text: str, hidden: str
) -> None:
    base = _protected(code)
    camera = dataclasses.replace(base.camera, identifier=text)

    (row,) = protect(sources((dataclasses.replace(base, camera=camera),)), PUBLICATION).deployments

    assert row.camera.identifier == hidden
    assert row.code == "X7Q2_R1"


def test_an_internal_package_keeps_the_name_and_the_code_of_a_protected_station() -> None:
    package = sources((_protected(),))

    (row,) = protect(package, request()).deployments

    assert (row.code, row.station.code, row.station.location_name) == (
        "ST01_R1",
        "ST01",
        "Ridge pass",
    )


def test_a_publication_leaves_an_open_station_and_its_rows_as_they_are() -> None:
    package = sources((deployment(),), (medium(),), (observation(),))

    protected = protect(package, PUBLICATION)

    assert protected.deployments[0].code == "ST01_R1"
    assert protected.deployments[0].station.location_name == "Ridge pass"
    assert protected.media == package.media
    assert protected.observations == package.observations


@pytest.mark.parametrize("random", [None, ""])
def test_a_protected_station_without_a_random_code_stops_a_publication(random: str | None) -> None:
    with pytest.raises(ProtectedStationWithoutCodeError, match="ST01"):
        protect(sources((_protected(random=random),)), PUBLICATION)


@pytest.mark.parametrize("random", [None, ""])
def test_an_internal_package_needs_no_random_code(random: str | None) -> None:
    protect(sources((_protected(random=random),)), request())


def test_the_exact_place_of_each_station_is_listed_once_before_protect_takes_it_out() -> None:
    first, second = deployment(1), deployment(2)
    shared = dataclasses.replace(second, station=first.station)
    without = dataclasses.replace(
        deployment(3), station=dataclasses.replace(deployment(3).station, position=None)
    )
    package = sources((first, shared, without))

    assert exact_places(package) == (Position(latitude=-0.4512, longitude=-78.1406),)
    assert not exact_places(protect(package, request()))


def _tag() -> ObservationTag:
    return ObservationTag("coat", "wet", ObservationFieldId(uuid.UUID(int=9)))
