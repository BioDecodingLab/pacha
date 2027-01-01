"""Night measure: the import, a move and a second computer (UC-14 main.4, V3.2; D-874).

Each card holds invented photos taken at a station on the equator, whose camera writes the time
five hours behind UTC: the sun rises near 06:00 and sets near 18:10 on the camera's clock.
"""

import uuid
from pathlib import Path

from pacha.media.domain import CardMedium
from pacha.media.later_changes import night_share
from pacha.media.records import card_media
from pacha.shared_kernel.dtos import FilePlacement, HeightBand, Position
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId
from pacha.shared_kernel.views import NightPlace
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import DEPLOYMENT, MediaWorld, deployment_view, jpeg, local

_EQUATOR = NightPlace(
    position=Position(latitude=-0.2, longitude=-78.3),
    band=HeightBand(from_metres=3000, to_metres=3500),
)
_POLAR_SUMMER = NightPlace(position=Position(latitude=-80.0, longitude=-78.3), band=None)
_CARD = "/cards/NIG01_R1"
_TARGET = DeploymentId(uuid.UUID(int=33))


def _photos(*hours: int) -> dict[str, bytes]:
    return {
        f"DCIM/100MEDIA/IMG_{number:04}.JPG": jpeg(local(2025, 11, 2, hour, 0))
        for number, hour in enumerate(hours, start=1)
    }


def _media(world: MediaWorld) -> list[CardMedium]:
    with world.own.bound():
        return card_media(CardId(uuid.UUID(world.cards()[0].id)))


def _marks(world: MediaWorld) -> dict[str, bool | None]:
    return {medium.file_name: medium.is_night for medium in _media(world)}


def test_the_coordinator_s_and_the_volunteer_s_computers_give_the_same_night_share(
    tmp_path: Path,
) -> None:
    with TwoComputers.open(tmp_path) as pair:
        pair.office.reads.night_places[DEPLOYMENT] = _EQUATOR
        pair.add_card(_CARD, _photos(5, 12, 20))
        pair.office.import_card(_CARD)

        pair.synchronise(pair.office)

        assert night_share(_media(pair.office)) == night_share(_media(pair.laptop)) == 2 / 3


def test_a_photo_without_a_time_counts_as_neither_day_nor_night(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world:
        world.reads.night_places[DEPLOYMENT] = _EQUATOR
        files = _photos(20, 12)
        undated = jpeg(local(2025, 11, 2, 13, 0))
        files["DCIM/100MEDIA/IMG_0003.JPG"] = undated.replace(b"2025:11:02", b"????:??:??")
        world.source.add_card(_CARD, files)

        world.import_card(_CARD)

        marks = _marks(world)
        assert marks["IMG_0001.JPG"] is True
        assert marks["IMG_0002.JPG"] is False
        assert marks["IMG_0003.JPG"] is None


def test_a_station_without_a_position_gives_no_night_mark(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(_CARD, _photos(20))

        world.import_card(_CARD)

        assert list(_marks(world).values()) == [None]


def test_a_file_placed_in_another_deployment_is_measured_at_that_station(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world:
        world.reads.night_places[DEPLOYMENT] = _EQUATOR
        world.reads.night_places[_TARGET] = _POLAR_SUMMER
        world.reads.deployments[_TARGET] = deployment_view()
        files = _photos(5, 20)
        world.source.add_card(_CARD, files)
        placement = FilePlacement(file=sorted(files)[1], deployment=_TARGET)

        world.import_card(_CARD, file_placements=(placement,))

        assert _marks(world) == {"IMG_0001.JPG": True, "IMG_0002.JPG": False}


def test_a_move_to_another_station_measures_the_media_again(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world:
        world.reads.night_places[DEPLOYMENT] = _EQUATOR
        world.reads.night_places[_TARGET] = _POLAR_SUMMER
        world.reads.deployments[_TARGET] = deployment_view()
        world.source.add_card(_CARD, _photos(5, 20))
        world.import_card(_CARD)
        before = _marks(world)
        media = {MediaId(uuid.UUID(medium.id)) for medium in world.card_media()}
        world.shell.later()

        world.service.move_media(world.coordinator, media, _TARGET)

        assert set(before.values()) == {True}
        assert set(_marks(world).values()) == {False}
