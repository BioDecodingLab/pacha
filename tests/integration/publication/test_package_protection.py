"""The package of an invented season, for publication and for internal use, scanned file by file.

The season sits in the real SQLite files of the Field register, Media and Annotation, with a
protected station and a medium that shows a person. The test reads it, protects it, copies its
files from a local store, writes it with the real writer, validates it with the real
``frictionless`` and scans every file that it wrote (UC-11 V1, E2, E8, QA-0, BC-6).
"""

import dataclasses
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.publication.camtrap_dp import write_package
from pacha.publication.checks import scan_for_exact_coordinates, validate_package
from pacha.publication.gps import holds_gps
from pacha.publication.package import (
    FilePlan,
    OrganisationChoices,
    Withheld,
    plan_files,
    stage_files,
)
from pacha.publication.places import exact_places, places_of, protect
from pacha.publication.rows import PackageSources
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.identifiers import MediaId
from tests.support import media_samples as samples
from tests.support.package_sources import METADATA, request
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON, WEST_PLACE

pytestmark = pytest.mark.usefixtures("offline")

PUBLICATION = request(purpose=ExportPurpose.PUBLICATION)
EVERYTHING = request(
    people_files=True,
    exact_places=True,
    password="invented-password",  # noqa: S106  # A made-up value for a test.
)
ALLOWED = OrganisationChoices(people_media=True, clip_sound=True)
NOTHING_ALLOWED = OrganisationChoices()
NAME = "Cañón del puma"
EXACT_NUMBERS = ("0.4512", "78.1406", "0.7731", "78.2967")
TAPIR, TAPIR_AGAIN, CLIP, PERSON, PROTECTED = (
    MediaId(SEASON.media[SEASON.tapir][0]),
    MediaId(SEASON.media[SEASON.tapir][1]),
    MediaId(SEASON.media[SEASON.genus][0]),
    MediaId(SEASON.media[SEASON.person][0]),
    MediaId(SEASON.media[SEASON.silent][0]),
)


@dataclass
class Written:
    """A package that the test wrote, with what it decided on the way."""

    folder: Path
    plan: FilePlan
    exact: tuple[Position, ...]

    def text(self) -> str:
        """Join every table and the descriptor, which are the files that hold text."""
        names = ("deployments.csv", "media.csv", "observations.csv", "datapackage.json")
        return "\n".join((self.folder / name).read_text(encoding="utf-8") for name in names)

    def files(self) -> list[str]:
        """List the files that the package holds under its folder of media."""
        folder = self.folder / "media"
        return sorted(item.name for item in folder.iterdir()) if folder.is_dir() else []


@dataclass
class Scene:
    """The season, read once, with the files of its media in a local store."""

    sources: PackageSources
    store: Path
    folder: Path

    def write(
        self,
        asked: ExportRequest,
        choices: OrganisationChoices = NOTHING_ALLOWED,
        name: str = "package",
    ) -> Written:
        """Protect, plan, copy and write a package; give the folder that holds it."""
        folder = self.folder / name
        folder.mkdir()
        protected = protect(self.sources, asked)
        plan = plan_files(protected, asked, choices)
        staged = stage_files(protected, plan, self.store, folder)
        metadata = dataclasses.replace(METADATA, places=places_of(asked))
        write_package(folder, staged.sources, metadata)
        return Written(folder, staged.plan, exact_places(self.sources))


def _store(folder: Path) -> Path:
    """Put the file of each medium of the season into a local store."""
    gps = samples.exif(position=samples.INVENTED_POSITION)
    files = {
        "IMG_0001.JPG": samples.photo("JPEG"),
        "IMG_0002.JPG": samples.photo("JPEG", tags=gps),
        "IMG_0004.MP4": samples.clip("mp4", "mpeg4"),
        "IMG_0005.JPG": samples.photo("JPEG", tags=gps),
        "ST09_0001.JPG": samples.photo("JPEG", tags=gps),
    }
    for name, content in files.items():
        (folder / "cards").mkdir(parents=True, exist_ok=True)
        (folder / "cards" / name).write_bytes(content)
    return folder


@pytest.fixture
def scene(tmp_path: Path, duckdb_extensions: Path) -> Iterator[Scene]:
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        package = world.season_package(duckdb_extensions)
        # The season's protected station has no name, so the test gives it one to hide.
        deployments = tuple(
            dataclasses.replace(
                item,
                station=dataclasses.replace(item.station, location_name=NAME),
            )
            if item.station.protected
            else item
            for item in package.deployments
        )
        # The season's clip keeps the name of a photo, which a real clip never has.
        media = tuple(
            dataclasses.replace(item, file_name="IMG_0004.MP4", store_path="cards/IMG_0004.MP4")
            if item.id == CLIP
            else item
            for item in package.media
        )
        # An observation at the open station names the protected one, as an annotator may write.
        observations = tuple(
            dataclasses.replace(item, comments="the same tapir as at ST09", individual="ST09-T1")
            if item.deployment == SEASON.east
            else item
            for item in package.observations
        )
        (tmp_path / "out").mkdir()
        yield Scene(
            dataclasses.replace(
                package, deployments=deployments, media=media, observations=observations
            ),
            _store(tmp_path / "store"),
            tmp_path / "out",
        )


def test_a_package_for_publication_holds_no_exact_place_no_protected_name_and_no_person(
    scene: Scene,
) -> None:
    written = scene.write(PUBLICATION)

    assert validate_package(written.folder) == ()
    assert not scan_for_exact_coordinates(written.folder, written.exact)
    text = written.text()
    assert not any(number in text for number in EXACT_NUMBERS)
    assert "ST09" not in text.upper()
    assert NAME not in text
    assert text.count("X7Q2") > 0


def test_a_package_for_publication_rounds_every_place_and_records_the_uncertainty(
    scene: Scene,
) -> None:
    written = scene.write(PUBLICATION)

    rows = (written.folder / "deployments.csv").read_text(encoding="utf-8").splitlines()
    assert [row.split(",")[:6] for row in rows[1:]] == [
        ["ST04_R1", "ST04", "Quebrada alta", "-0.5", "-78.1", "11000"],
        ["X7Q2_R1", "X7Q2", "", "-0.8", "-78.3", "11000"],
    ]


def test_a_package_for_publication_carries_only_the_files_that_every_rule_lets_leave(
    scene: Scene,
) -> None:
    written = scene.write(PUBLICATION)

    stills = [f"{TAPIR}.jpg", f"{TAPIR_AGAIN}.jpg"]
    assert written.files() == sorted([*stills, f"{CLIP}.mp4"])
    assert written.plan.withheld == {
        PERSON: Withheld.PERSON_OR_VEHICLE,
        PROTECTED: Withheld.PROTECTED_STATION,
    }
    assert written.plan.silenced == {CLIP}
    for name in stills:
        assert not holds_gps((written.folder / "media" / name).read_bytes())


def test_a_package_for_publication_marks_the_rows_without_a_file_as_not_public(
    scene: Scene,
) -> None:
    written = scene.write(PUBLICATION)

    rows = (written.folder / "media.csv").read_text(encoding="utf-8").splitlines()
    by_name = {row.split(",")[6]: row.split(",") for row in rows[1:]}
    assert {name: (row[4], row[5]) for name, row in by_name.items()} == {
        "IMG_0001.JPG": (f"media/{TAPIR}.jpg", "true"),
        "IMG_0002.JPG": (f"media/{TAPIR_AGAIN}.jpg", "true"),
        "IMG_0004.MP4": (f"media/{CLIP}.mp4", "true"),
        "IMG_0005.JPG": ("IMG_0005.JPG", "false"),
        "X7Q2_0001.JPG": ("X7Q2_0001.JPG", "false"),
    }


def test_an_internal_package_with_the_exact_places_and_the_people_files_holds_them_all(
    scene: Scene,
) -> None:
    written = scene.write(EVERYTHING, ALLOWED)

    assert validate_package(written.folder) == ()
    assert len(written.files()) == 5
    assert written.plan.withheld == {}
    text = written.text()
    assert all(number in text for number in EXACT_NUMBERS)
    assert "ST09" in text
    assert NAME in text
    # An exact place is allowed here, yet no still keeps the GPS block of its camera.
    assert not scan_for_exact_coordinates(written.folder, ())


@pytest.mark.parametrize(
    ("name", "suffix"),
    [("IMG_0004.MPG", ".mpg"), ("IMG_0004.TS", ".ts"), ("IMG_0004", "")],
    ids=["a format outside the table", "another format", "no suffix"],
)
def test_an_internal_package_with_a_clip_of_any_suffix_validates_and_scans_clean(
    scene: Scene, name: str, suffix: str
) -> None:
    media = tuple(
        dataclasses.replace(item, file_name=name) if item.id == CLIP else item
        for item in scene.sources.media
    )
    renamed = dataclasses.replace(scene, sources=dataclasses.replace(scene.sources, media=media))

    written = renamed.write(EVERYTHING, ALLOWED)

    assert f"{CLIP}{suffix}" in written.files()
    assert validate_package(written.folder) == ()
    assert not scan_for_exact_coordinates(written.folder, ())


def test_the_scan_names_the_columns_where_an_exact_package_holds_its_places(scene: Scene) -> None:
    written = scene.write(EVERYTHING, ALLOWED)

    problems = scan_for_exact_coordinates(written.folder, written.exact)

    assert {(item.file, item.field) for item in problems} >= {
        ("deployments.csv", "latitude"),
        ("deployments.csv", "longitude"),
    }
    assert all(re.search(r"exact coordinate", item.message) for item in problems)


def test_the_exact_place_of_the_protected_station_is_the_one_that_the_scan_looks_for(
    scene: Scene,
) -> None:
    assert WEST_PLACE in exact_places(scene.sources)
