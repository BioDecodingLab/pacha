"""The export screen's queries of Annotation and Media's view, over the real SQLite files.

The tests arrange rows in the files of the Field register, Media and Annotation, and read them
back through Media's real view, so the scope's deployments, its period and the media in
«Papelera» decide what Annotation counts and lists (UC-11 E2.1, V1.1; D-956, D-764).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import ExportScope, Period, ScopeSpecies
from pacha.shared_kernel.enumerations import CaptureMethod, FieldState, FileState, MediaKind, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.periods import period_window
from tests.support.annotation import PartitionWorld
from tests.support.export_scope import (
    PERSON_MEDIUM,
    PERSON_TRACK,
    SENSITIVE_SPECIES,
    WEST,
    arrange_scope_state,
    media_view,
    season_scope,
    update,
)
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import OFFSET, SEASON

_PERSON_DAY = dt.date(2025, 3, 12)
"""The day of the person's medium."""
_OTHER_DAY = dt.date(2025, 3, 20)


class _Scene:
    """Annotation's service over the season's real files and Media's real view."""

    def __init__(self, world: PartitionWorld) -> None:
        self.files = ModuleFiles(world.folder)
        arrange_scope_state(self.files)
        self.service = world.wired(media_view(world.folder))
        self.coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[_Scene]:
    """The season in the files of a fresh Annotation module."""
    with PartitionWorld.open(tmp_path) as world:
        yield _Scene(world)


def _count(scene: _Scene, scope: ExportScope) -> int:
    return scene.service.count_media_showing_people(scene.coordinator, scope)


def _on(day: dt.date) -> ExportScope:
    return season_scope(period=Period(start=day, end=day))


def test_the_media_that_a_person_track_lights_inside_the_scope_are_counted(scene: _Scene) -> None:
    assert _count(scene, season_scope()) == 1


def test_a_period_that_cuts_the_medium_away_counts_none(scene: _Scene) -> None:
    assert _count(scene, _on(_OTHER_DAY)) == 0
    assert _count(scene, _on(_PERSON_DAY)) == 1


@pytest.mark.parametrize(
    ("edge", "shift", "counted"),
    [(0, 0, 1), (0, -1, 0), (1, 0, 1), (1, 1, 0)],
    ids=[
        "the first instant",
        "one microsecond before",
        "the last instant",
        "one microsecond after",
    ],
)
def test_a_medium_counts_from_the_first_instant_of_the_period_to_its_last(
    scene: _Scene, edge: int, shift: int, counted: int
) -> None:
    taken = period_window(Period(start=_PERSON_DAY, end=_PERSON_DAY), OFFSET)[edge]
    taken += dt.timedelta(microseconds=shift)
    update(scene.files, Module.MEDIA, "card_medium", PERSON_MEDIUM, timestamp=taken)

    assert _count(scene, _on(_PERSON_DAY)) == counted


def test_a_period_cuts_at_the_midnights_of_the_deployment_s_own_clock(scene: _Scene) -> None:
    # 03:00 UTC on 13 March is 22:00 of 12 March at the deployment's offset of -5 hours.
    late = dt.datetime(2025, 3, 13, 3, 0, tzinfo=dt.UTC)
    update(scene.files, Module.MEDIA, "card_medium", PERSON_MEDIUM, timestamp=late)

    assert _count(scene, _on(_PERSON_DAY)) == 1
    assert _count(scene, _on(_PERSON_DAY + dt.timedelta(days=1))) == 0


def _light(scene: _Scene, medium: uuid.UUID) -> None:
    """Draw a box of the season's person track on a medium, as a person's answer would."""
    scene.files.arrange(
        Module.ANNOTATION,
        "bounding_box",
        {"medium": medium, "track": PERSON_TRACK, "observation": uuid.uuid4()},
    )


def test_a_period_cuts_each_deployment_at_the_midnights_of_its_own_clock(scene: _Scene) -> None:
    # The person's medium keeps the season's offset of -5 hours, where 03:00 UTC on 13 March is
    # 22:00 of 12 March. The other deployment writes its times 9 hours ahead of UTC, where 16:00
    # UTC on 11 March is 01:00 of 12 March. No single offset puts both on that day.
    late = dt.datetime(2025, 3, 13, 3, 0, tzinfo=dt.UTC)
    early = dt.datetime(2025, 3, 11, 16, 0, tzinfo=dt.UTC)
    west_medium = SEASON.media[SEASON.silent][0]
    ahead = dt.timedelta(hours=9)
    update(scene.files, Module.FIELD_REGISTER, "deployment", WEST, utc_offset=ahead)
    update(scene.files, Module.MEDIA, "card_medium", PERSON_MEDIUM, timestamp=late)
    update(scene.files, Module.MEDIA, "card_medium", west_medium, timestamp=early)
    _light(scene, west_medium)

    assert _count(scene, _on(_PERSON_DAY)) == 2


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.ERASED])
def test_a_medium_without_its_file_is_no_medium_that_shows_a_person(
    scene: _Scene, state: FileState
) -> None:
    # The person track lights this medium, and its sequence keeps two other media in the scope,
    # so only the rule of «Papelera» and erased files keeps it out of the count (D-956, D-968).
    update(scene.files, Module.MEDIA, "media", SEASON.binned, file_state=state)
    _light(scene, SEASON.binned)

    assert _count(scene, season_scope()) == 1


def test_a_period_that_cuts_a_sequence_in_two_counts_the_lit_media_of_the_days_it_keeps(
    scene: _Scene,
) -> None:
    # A second medium of the person's sequence lies on another day, and the same track lights it.
    later = uuid.UUID(int=1107)
    taken = dt.datetime(2025, 3, 20, 14, 0, tzinfo=dt.UTC)
    scene.files.arrange(
        Module.MEDIA,
        "media",
        {"id": later, "kind": MediaKind.STILL, "file_state": FileState.AVAILABLE},
    )
    scene.files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": later,
            "file_name": "IMG_0007.JPG",
            "capture_method": CaptureMethod.ACTIVITY_DETECTION,
            "timestamp": taken,
            "camera_timestamp": taken,
            "deployment": SEASON.east,
            "sequence": SEASON.person,
            "store_path": "cards/IMG_0007.JPG",
        },
    )
    _light(scene, later)

    assert _count(scene, season_scope()) == 2
    assert _count(scene, _on(_PERSON_DAY)) == 1
    assert _count(scene, _on(_OTHER_DAY)) == 1


def test_a_track_of_an_animal_lights_no_person(scene: _Scene) -> None:
    update(scene.files, Module.ANNOTATION, "track", PERSON_TRACK, kind="animal")

    assert _count(scene, season_scope()) == 0


def test_a_scope_of_a_deployment_that_a_coordinator_deleted_reaches_nothing(scene: _Scene) -> None:
    update(
        scene.files,
        Module.FIELD_REGISTER,
        "deployment",
        SEASON.east,
        deleted_at=dt.datetime(2025, 5, 1, tzinfo=dt.UTC),
    )

    assert _count(scene, season_scope()) == 0
    assert scene.service.list_scope_species(scene.coordinator, season_scope()) == []


def test_a_scope_of_one_deployment_reaches_the_media_of_that_deployment_only(scene: _Scene) -> None:
    west = ExportScope(surveys=frozenset(), deployments=frozenset({WEST}), period=None)

    assert _count(scene, west) == 0
    assert scene.service.list_scope_species(scene.coordinator, west) == []


def test_the_species_of_the_scope_come_once_in_alphabetical_order_with_their_mark(
    scene: _Scene,
) -> None:
    species = scene.service.list_scope_species(scene.coordinator, season_scope())

    assert species == [
        ScopeSpecies(scientific_name="Tapirus", sensitive=False),
        ScopeSpecies(scientific_name="Tapirus pinchaque", sensitive=True),
    ]


def test_the_species_come_in_alphabetical_order_whatever_their_marks(scene: _Scene) -> None:
    # The genus is marked and the species is not, so the order of the marks is the other one.
    update(scene.files, Module.ANNOTATION, "species", SEASON.values["Tapir"], sensitive=True)
    update(scene.files, Module.ANNOTATION, "species", SENSITIVE_SPECIES, sensitive=False)

    species = scene.service.list_scope_species(scene.coordinator, season_scope())

    assert [item.scientific_name for item in species] == ["Tapirus", "Tapirus pinchaque"]


def test_a_species_field_that_is_not_final_adds_no_species(scene: _Scene) -> None:
    # The tapir sequence's species field falls back to open, as a correction does (UC-18).
    update(
        scene.files,
        Module.ANNOTATION,
        "field_of_a_sequence",
        uuid.UUID(int=6001),
        state=FieldState.OPEN,
    )

    species = scene.service.list_scope_species(scene.coordinator, season_scope())

    assert [item.scientific_name for item in species] == ["Tapirus"]


def test_a_period_leaves_out_the_species_of_the_media_it_cuts_away(scene: _Scene) -> None:
    species = scene.service.list_scope_species(scene.coordinator, _on(_PERSON_DAY))

    # The person's sequence holds no species field, and the tapir and genus sequences lie on
    # other days.
    assert species == []


def test_media_in_scope_counts_only_the_media_that_it_is_given(scene: _Scene) -> None:
    view = media_view(scene.files.folder)

    assert view.count_in_scope(frozenset({MediaId(PERSON_MEDIUM)}), season_scope()) == 1
    assert view.count_in_scope(frozenset({MediaId(uuid.uuid4())}), season_scope()) == 0
    assert view.count_in_scope(frozenset(), season_scope()) == 0
