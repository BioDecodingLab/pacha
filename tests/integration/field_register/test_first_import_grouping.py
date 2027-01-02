"""One import reads the spellings of a camera and of a station as one (UC-13 V9.2, D-620).

Each test runs the register's service over its real SQLite file with a fake Epicollect project.
"""

import dataclasses
import math
import uuid
from pathlib import Path

import pytest

from pacha.field_register.adapters import OwnFileReads
from pacha.field_register.domain import CarcassAnswer
from pacha.field_register.errors import DeploymentAlreadyRegistered
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.field_register.tables import (
    CameraRow,
    CameraSpellingRow,
    DeploymentRow,
    StationRow,
)
from pacha.shared_kernel.dtos import (
    GroupingCorrection,
    ImportConfirmation,
    ImportPreview,
    NewDeployment,
    Position,
    StationGrouping,
)
from pacha.shared_kernel.enumerations import (
    DeploymentWarning,
    DoubtKind,
    FeatureType,
    GroupingKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import StationId
from tests.contract_bindings.field_register.epicollect import (
    connected,
    request,
    visit_entry,
)
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    RegisterWorld,
    new_deployment,
    typed_time,
)
from tests.support.import_confirmation import (
    confirm,
    grouping_correction,
    resolve_all,
    shown_of,
)


def _north_of_here(metres: float) -> Position:
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=HERE.latitude + degrees, longitude=HERE.longitude)


def _put(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per answer a test sets.
    world: RegisterWorld,
    number: int,
    action: VisitAction,
    day: int,
    *,
    camera: str = "CAM 301",
    station: str = "Rio Claro",
    typed: str | None = None,
    metres_north: float | None = 0,
    carcass: CarcassAnswer | None = None,
    altitude: float | None = None,
) -> None:
    found = visit_entry(
        number, action, typed_time(2026, 3, day, 9, 0), camera=camera, station=station
    )
    reading = None if metres_north is None else _north_of_here(metres_north)
    world.epicollect.add(
        dataclasses.replace(
            found,
            gps_reading=reading,
            carcass=carcass,
            altitude_metres=altitude,
            camera_typed=typed,
        )
    )


def _preview(world: RegisterWorld) -> ImportPreview:
    return world.service.get_import_preview(COORDINATOR, request(frozenset()))


def _confirm(world: RegisterWorld, *corrections: GroupingCorrection) -> None:
    offered = frozenset(d.built_deployment for d in _preview(world).deployments)
    everything = ImportConfirmation(
        request=request(frozenset()),
        grouping_corrections=corrections,
        confirmed_deployments=offered,
        doubt_resolutions=(),
    )
    world.service.confirm_import(COORDINATOR, everything)


def _confirm_resolving(world: RegisterWorld, *, accepted: bool) -> None:
    """Confirm the preview's deployments, giving every doubt the same answer."""
    shown = shown_of(world)
    confirm(world, shown, resolve_all(shown, accepted=accepted))


def _listed(world: RegisterWorld, code: str, metres_north: float) -> None:
    """Put a station in the list through another camera's deployment."""
    camera = world.camera(f"CAM {900 + len(world.rows(CameraRow))}")
    placed = new_deployment(camera, frozenset()).model_dump()
    place = {"code": code, "location_name": code, "coordinates": _north_of_here(metres_north)}
    request_ = NewDeployment.model_validate(
        placed | {"new_station": place, "acknowledged_warnings": frozenset(DeploymentWarning)}
    )
    world.place(request_)


def test_a_station_typed_in_capitals_at_the_retrieval_ends_the_same_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.RETRIEVAL, 9, station="RIO  CLARO")

        shown = _preview(world)

    ((built,), (station,)) = (shown.deployments, shown.stations)
    assert built.doubts == ()
    assert station.spellings == frozenset({"Rio Claro", "RIO  CLARO"})
    # The deployment starts at the placement, so her choice sends that name alone.
    assert station.labels == frozenset({"Rio Claro"})


def test_two_cameras_whose_station_is_typed_two_ways_get_one_station(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.PLACEMENT, 3, camera="CAM 302", station="Rio Klaro")

        _confirm(world)

        assert [row.code for row in world.rows(StationRow)] == ["Rio Claro"]


def test_a_placement_far_from_the_proposed_station_of_its_name_carries_a_doubt(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", metres_north=400)

        shown = _preview(world)

    (far,) = [s for s in shown.stations if s.doubt is not None]
    assert far.doubt is not None
    assert far.doubt.kind is DoubtKind.NEW_STATION_FAR_FROM_NAME


def test_a_later_visit_at_a_listed_station_adds_no_grouping_where_none_starts(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "ST90", 5_000)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.REVISION, 9, station="ST90", metres_north=5_000)

        shown = _preview(world)

    assert [s.spellings for s in shown.stations] == [frozenset({"Rio Claro"})]


@pytest.mark.parametrize("registered", ["CAM CT 22", "CAMCT22"])
def test_an_entry_finds_the_camera_registered_under_another_spelling(
    tmp_path: Path, registered: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera(registered)
        _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 22")

        (group,) = _preview(world).cameras

    assert (group.camera, group.proposed_new) == (camera, False)


def test_two_spellings_corrected_to_one_camera_keep_one_spelling_that_serves_later(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 5")
        _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 22")
        corrections = tuple(
            GroupingCorrection(
                typed_label=typed,
                kind=GroupingKind.CAMERA,
                station=None,
                camera=camera,
                memory_card=None,
                confirmed_as_new=False,
                restore_deleted_camera=False,
            )
            for typed in ("CAMCT22", "CAM CT 22")
        )

        _confirm(world, *corrections)
        spellings = [row.text for row in world.rows(CameraSpellingRow)]
        read = OwnFileReads(world.own).camera_labels(camera)
        # The later import reads a period that holds the retrieval alone, whose camera the
        # adapter reads as «CAM 22» again.
        world.epicollect.entries.clear()
        _put(world, 2, VisitAction.RETRIEVAL, 9, camera="CAM 22")
        (group,) = _preview(world).cameras

    assert spellings == ["CAM CT 22"]
    assert read == {"CAM 22", "CAM 5"}
    assert (group.camera, group.proposed_new) == (camera, False)
    # A camera that a spelling reaches stays apart from the label, so she may part them again.
    assert group.labels == frozenset({"CAM 22"})


def test_a_later_import_that_corrects_another_spelling_keeps_the_one_already_kept(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 5")
        first, later = (
            GroupingCorrection(
                typed_label=typed,
                kind=GroupingKind.CAMERA,
                station=None,
                camera=camera,
                memory_card=None,
                confirmed_as_new=False,
                restore_deleted_camera=False,
            )
            for typed in ("CAM CT 22", "CAMCT22")
        )
        _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 22")
        _confirm(world, first)

        _put(world, 2, VisitAction.PLACEMENT, 9, station="Alto")
        _confirm(world, later)
        spellings = [row.text for row in world.rows(CameraSpellingRow)]

    assert spellings == ["CAM CT 22"]


@pytest.mark.parametrize("action", [VisitAction.REVISION, VisitAction.RETRIEVAL])
def test_a_carcass_that_a_later_import_brings_changes_the_recorded_deployment(
    tmp_path: Path, action: VisitAction
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _confirm(world)
        goat = CarcassAnswer(supplied=True, animal="goat", weight=12.5, state="fresh")
        # The later import reads a period that holds the later visit alone.
        world.epicollect.entries.clear()
        _put(world, 2, action, 9, carcass=goat)

        _confirm(world)

        (row,) = world.rows(DeploymentRow)
    assert (row.feature_type, row.bait_use) == (FeatureType.CARCASS.value, True)


def test_a_placement_typed_again_while_its_camera_is_deployed_is_named_already_registered(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera = world.camera()
        deployment = world.deployment(camera, frozenset({world.survey()}))
        again = new_deployment(camera, frozenset(), station=world.station_of(deployment))

        with pytest.raises(DeploymentAlreadyRegistered):
            world.place(again)


def _three_cameras_at_one_name(world: RegisterWorld, third_metres: float) -> None:
    """Place CAM 301 at «Rio Claro», and CAM 302 and CAM 303 about 400 m north of it."""
    connected(world)
    _put(world, 1, VisitAction.PLACEMENT, 2)
    _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", metres_north=400)
    _put(world, 3, VisitAction.PLACEMENT, 16, camera="CAM 303", metres_north=third_metres)


def _station_of_each_camera(world: RegisterWorld) -> dict[str, str]:
    """Give the code of the station where each camera's deployment stands."""
    codes = {row.id: row.code for row in world.rows(StationRow)}
    cameras = {row.id: row.identifier for row in world.rows(CameraRow)}
    return {cameras[row.camera]: codes[row.station] for row in world.rows(DeploymentRow)}


@pytest.mark.parametrize("third_metres", [402, 450])
def test_placements_far_from_their_name_share_the_station_that_lies_there(
    tmp_path: Path, third_metres: float
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _three_cameras_at_one_name(world, third_metres)

        shown = _preview(world)
        _confirm_resolving(world, accepted=True)

        doubted = [d for d in shown.deployments if d.doubts]
        placed = _station_of_each_camera(world)
    assert len(doubted) == 2
    assert [s.code for s in world.rows(StationRow)] == ["Rio Claro", "Rio Claro-2"]
    assert placed == {"CAM 301": "Rio Claro", "CAM 302": "Rio Claro-2", "CAM 303": "Rio Claro-2"}


@pytest.mark.parametrize("third_metres", [402, 800])
def test_a_refused_far_station_puts_each_deployment_at_the_station_of_the_name(
    tmp_path: Path, third_metres: float
) -> None:
    # At 800 m, CAM 303's nearest station of the name is the refused one at 400 m.
    with RegisterWorld.open(tmp_path) as world:
        _three_cameras_at_one_name(world, third_metres)

        _confirm_resolving(world, accepted=False)

        assert [row.code for row in world.rows(StationRow)] == ["Rio Claro"]


def test_a_revision_typed_another_way_near_a_new_station_carries_no_doubt(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.REVISION, 9, station="Rio Klaro", metres_north=20)

        (built,) = _preview(world).deployments

    assert built.doubts == ()


def test_a_new_station_takes_the_altitude_of_its_first_entry_and_the_band_follows(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2, altitude=3_620.0)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", altitude=3_700.0)

        _confirm(world)

        (station,) = world.rows(StationRow)
    assert (station.altitude_metres, station.height_band) == (3_620.0, "3500\u20134000 m")


@pytest.mark.parametrize(
    ("second", "confirmed"), [("Rio Klaro", "Rio Claro"), ("RIO CLARO", "RIO CLARO")]
)
def test_a_station_she_confirms_as_new_stays_the_one_that_the_import_proposes(
    tmp_path: Path, second: str, confirmed: str
) -> None:
    as_new = grouping_correction(GroupingKind.STATION, confirmed)
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", station=second, metres_north=20)

        _confirm(world, as_new)

        assert [row.code for row in world.rows(StationRow)] == ["Rio Claro"]


def test_a_move_counts_its_distance_from_the_proposed_station_s_point(tmp_path: Path) -> None:
    # CAM 301's reading at 0 m places the new station, which CAM 302's at 90 m joins. A move of
    # CAM 302 to 110 m lies 20 m from its own placement and 110 m from its station.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", metres_north=90)
        _put(world, 3, VisitAction.RELOCATION, 16, camera="CAM 302", metres_north=110)

        shown = _preview(world)

    kinds = [doubt.kind for built in shown.deployments for doubt in built.doubts]
    assert DoubtKind.MOVE_TO_NEW_STATION in kinds


def test_a_later_visit_without_a_carcass_leaves_the_recorded_deployment_unwritten(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _confirm(world)
        (before,) = world.rows(DeploymentRow)
        world.epicollect.entries.clear()
        _put(world, 2, VisitAction.REVISION, 9)

        _confirm(world)

        (after,) = world.rows(DeploymentRow)
    assert after.record == before.record


def test_a_new_station_keeps_what_its_first_entry_says_when_she_leaves_that_one_out(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 302", altitude=3_620.0)
        _put(
            world,
            2,
            VisitAction.PLACEMENT,
            9,
            station="Rio Klaro",
            metres_north=20,
            altitude=3_700.0,
        )
        _, later = sorted(_preview(world).deployments, key=lambda d: d.start)

        confirm(world, (later,), ())

        (station,) = world.rows(StationRow)
    assert (station.code, station.altitude_metres) == ("Rio Claro", 3_620.0)
    assert station.position == HERE.model_dump_json()


def test_a_name_she_confirms_as_new_beside_a_listed_one_gets_a_number_and_its_altitude(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _put(world, 1, VisitAction.PLACEMENT, 2, station="RIO CLARO", altitude=1_200.0)

        _confirm(world, grouping_correction(GroupingKind.STATION, "RIO CLARO"))

        (_, added) = sorted(world.rows(StationRow), key=lambda row: len(row.code))
    # The codes differ by more than capitals (FW4-4).
    assert (added.code, added.altitude_metres) == ("RIO CLARO-2", 1_200.0)


def test_another_name_that_she_confirms_as_new_parts_a_proposed_station(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2, station="Norte")
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", station="Sur", metres_north=25)

        _confirm(world, grouping_correction(GroupingKind.STATION, "Sur"))

        placed = _station_of_each_camera(world)
    assert placed == {"CAM 301": "Norte", "CAM 302": "Sur"}


@pytest.mark.parametrize(
    ("registered", "labels"),
    [
        ("CAM CT 22", {"CAM 22", "CAM CT 22"}),
        ("CAMCT22", {"CAM 22", "CAMCT22"}),
        ("CAM 5", {"CAM 22"}),
    ],
)
def test_a_deleted_camera_answers_to_no_label_of_it(
    tmp_path: Path, registered: str, labels: set[str]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera(registered)
        # «CAM 5» answers to the label by a spelling that an earlier import kept.
        if registered == "CAM 5":
            _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 22")
            _confirm(world, grouping_correction(GroupingKind.CAMERA, "CAM CT 22", camera=camera))
            world.epicollect.entries.clear()
        world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 22", station="Alto", metres_north=900)

        (group,) = _preview(world).cameras

    assert (group.camera, group.proposed_new, group.labels) == (None, True, frozenset(labels))


@pytest.mark.parametrize(
    ("registered", "labels"),
    [(None, {"CAM 22"}), ("CAM 22", {"CAM 22"}), ("CAMCT22", {"CAM 22", "CAMCT22"})],
)
def test_a_camera_grouping_shows_the_typed_texts_and_names_the_labels_apart(
    tmp_path: Path, registered: str | None, labels: set[str]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        if registered is not None:
            world.camera(registered)
        _put(world, 1, VisitAction.PLACEMENT, 2, camera="CAM 22", typed="CAM CT 22")

        (group,) = _preview(world).cameras

    assert group.spellings == frozenset({"CAM CT 22"})
    assert group.labels == frozenset(labels)


@pytest.mark.parametrize("listed_at_loma", ["Rio Claro", "RIO CLARO"])
def test_an_entry_far_from_the_listed_station_of_its_name_keeps_its_doubt_at_a_new_one(
    tmp_path: Path, listed_at_loma: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _put(world, 1, VisitAction.PLACEMENT, 2, station="Loma", metres_north=400)
        _put(
            world,
            2,
            VisitAction.PLACEMENT,
            9,
            camera="CAM 302",
            station=listed_at_loma,
            metres_north=410,
        )

        (doubt,) = [d for built in _preview(world).deployments for d in built.doubts]

    # The doubt names the station as the list writes it.
    assert doubt.kind is DoubtKind.NEW_STATION_FAR_FROM_NAME
    assert "Rio Claro" in doubt.reason


@pytest.mark.parametrize(("accepted", "first"), [(True, "Rio Claro-2"), (False, "Rio Claro")])
def test_a_name_that_matches_no_station_joins_a_far_one_without_a_doubt(
    tmp_path: Path, *, accepted: bool, first: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _put(world, 1, VisitAction.PLACEMENT, 2, metres_north=400)
        _put(
            world,
            2,
            VisitAction.PLACEMENT,
            9,
            camera="CAM 302",
            station="Quebrada Honda",
            metres_north=410,
        )
        doubts = [len(d.doubts) for d in sorted(_preview(world).deployments, key=lambda d: d.start)]

        _confirm_resolving(world, accepted=accepted)

        placed = _station_of_each_camera(world)
    assert doubts == [1, 0]
    assert (placed["CAM 301"], placed["CAM 302"]) == (first, "Rio Claro-2")


@pytest.mark.parametrize(("name", "metres"), [("Rio Claro", 400), ("Paso 18", 3_000)])
def test_a_grouping_of_later_visits_alone_takes_no_choice_and_moves_nothing(
    tmp_path: Path, name: str, metres: float
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.REVISION, 9, station=name, metres_north=metres)
        shown = _preview(world)

        _confirm_resolving(world, accepted=True)

        placed = _station_of_each_camera(world)
    assert [(s.spellings, s.labels, s.doubt) for s in shown.stations] == [
        (frozenset({"Rio Claro"}), frozenset({"Rio Claro"}), None),
        (frozenset({name}), frozenset(), None),
    ]
    assert placed["CAM 301"] == "Rio Claro"


def test_a_grouping_of_a_recorded_deployment_takes_no_choice(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _confirm(world)
        world.epicollect.entries.clear()
        _put(world, 2, VisitAction.RETRIEVAL, 9)

        (station,) = _preview(world).stations

    assert station.labels == frozenset()


def test_a_later_visit_listed_first_keeps_its_name_in_the_placements_grouping(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _put(world, 1, VisitAction.PLACEMENT, 2, station="Loma", metres_north=5_000)
        _put(world, 2, VisitAction.REVISION, 9, station="RIO CLARO")
        _put(world, 3, VisitAction.PLACEMENT, 10, camera="CAM 302")

        spellings = [s.spellings for s in _preview(world).stations if s.station is not None]

    assert spellings == [frozenset({"Rio Claro", "RIO CLARO"})]


@pytest.mark.parametrize(("first_altitude", "altitude"), [(None, 3_620.0), (3_500.0, 3_500.0)])
def test_a_station_whose_first_entry_has_no_reading_takes_the_next_point(
    tmp_path: Path, first_altitude: float | None, altitude: float
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2, metres_north=None, altitude=first_altitude)
        # An altitude without a reading says nothing of the point that the station takes.
        _put(world, 4, VisitAction.PLACEMENT, 5, camera="CAM 304", metres_north=None, altitude=9.0)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", altitude=3_620.0)
        _put(world, 3, VisitAction.PLACEMENT, 16, camera="CAM 303", metres_north=4_000)
        shown = _preview(world)

        _confirm_resolving(world, accepted=True)

        first = world.rows(StationRow, StationRow.code == "Rio Claro")[0]
    doubts = [len(d.doubts) for d in sorted(shown.deployments, key=lambda d: d.start)]
    assert doubts == [0, 0, 0, 1]
    assert (first.position, first.altitude_metres) == (HERE.model_dump_json(), altitude)


def _station_named(world: RegisterWorld, grouping: StationGrouping, code: str) -> None:
    """Confirm, pairing a grouping with a listed station by the names that the window sends."""
    (row,) = world.rows(StationRow, StationRow.code == code)
    corrections = tuple(
        GroupingCorrection(
            typed_label=name,
            kind=GroupingKind.STATION,
            station=StationId(uuid.UUID(row.id)),
            camera=None,
            memory_card=None,
            confirmed_as_new=False,
            restore_deleted_camera=False,
        )
        for name in grouping.labels
    )
    shown = shown_of(world)
    confirm(world, shown, resolve_all(shown), corrections)


def test_a_name_typed_at_a_later_visit_moves_no_other_camera(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Norte", 0)
        _listed(world, "Sur", 5_000)
        _listed(world, "Alto", 10_000)
        _put(world, 1, VisitAction.PLACEMENT, 2, station="Norte")
        # The team typed «Sur» by mistake at the revision of CAM 301 at «Norte».
        _put(world, 2, VisitAction.REVISION, 9, station="Sur")
        _put(
            world,
            3,
            VisitAction.PLACEMENT,
            3,
            camera="CAM 302",
            station="Sur",
            metres_north=5_000,
        )
        (norte,) = [s for s in _preview(world).stations if "Norte" in s.spellings]

        _station_named(world, norte, "Alto")

        placed = _station_of_each_camera(world)
    assert (norte.spellings, norte.labels) == (frozenset({"Norte", "Sur"}), frozenset({"Norte"}))
    assert (placed["CAM 301"], placed["CAM 302"]) == ("Alto", "Sur")


def test_a_deployment_without_a_doubt_moves_alone_from_a_doubtful_grouping(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _listed(world, "Rio Claro", 0)
        _listed(world, "Alto", 10_000)
        _put(world, 1, VisitAction.PLACEMENT, 2, metres_north=400)
        _put(
            world,
            2,
            VisitAction.PLACEMENT,
            9,
            camera="CAM 302",
            station="Quebrada Honda",
            metres_north=410,
        )
        (grouping,) = [s for s in _preview(world).stations if s.doubt is not None]

        _station_named(world, grouping, "Alto")

        placed = _station_of_each_camera(world)
    assert grouping.labels == frozenset({"Quebrada Honda"})
    assert (placed["CAM 301"], placed["CAM 302"]) == ("Rio Claro-2", "Alto")


def test_a_new_name_far_from_itself_carries_the_doubt_whatever_its_capitals(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        _put(world, 1, VisitAction.PLACEMENT, 2)
        _put(world, 2, VisitAction.PLACEMENT, 9, camera="CAM 302", metres_north=400)
        _put(
            world,
            3,
            VisitAction.PLACEMENT,
            16,
            camera="CAM 303",
            station="RIO CLARO",
            metres_north=410,
        )

        doubts = [len(d.doubts) for d in sorted(_preview(world).deployments, key=lambda d: d.start)]

    assert doubts == [0, 1, 1]
