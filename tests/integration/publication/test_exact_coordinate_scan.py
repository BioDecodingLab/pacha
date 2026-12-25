"""The scan of a package for exact coordinates, on disk (UC-11 E8, QA-0).

Each test writes a package that holds only places at 0.1 degree, plants one exact coordinate in
one file, and reads what the scan names. The scan compares every cell, every text and number of
the descriptor, and every still with the exact places of the package's stations.
"""

import csv
import dataclasses
import json
import tempfile
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.publication.camtrap_dp import COLUMNS, write_package
from pacha.publication.checks import scan_for_exact_coordinates
from pacha.publication.standard import DESCRIPTOR_FILE, Table
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import MediaKind
from tests.support import media_samples as samples
from tests.support.package_sources import METADATA, medium, observation, sources

PLACE = Position(latitude=-0.4512, longitude=-78.1406)
"""The exact place of the first invented station, which the package holds only as -0.5, -78.1."""
PLACES = (PLACE,)


def _package(folder: Path) -> Path:
    """Write a package whose deployment carries its station at 0.1 degree, not at ``PLACE``."""
    write_package(folder, sources(media=(medium(),), observations=(observation(),)), METADATA)
    return folder


def _plant(folder: Path, table: Table, column: str, text: str, row: int = 0) -> None:
    """Put a text into one cell of a table."""
    path = folder / table.file_name
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    rows[1 + row][rows[0].index(column)] = text
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)


def _plant_in_descriptor(folder: Path, *path: str, value: object) -> None:
    descriptor = json.loads((folder / DESCRIPTOR_FILE).read_text(encoding="utf-8"))
    target = descriptor
    for key in path[:-1]:
        target = target[int(key) if isinstance(target, list) else key]
    target[int(path[-1]) if isinstance(target, list) else path[-1]] = value
    (folder / DESCRIPTOR_FILE).write_text(json.dumps(descriptor), encoding="utf-8")


def test_a_package_that_holds_only_the_rounded_places_holds_no_exact_coordinate(
    tmp_path: Path,
) -> None:
    assert not scan_for_exact_coordinates(_package(tmp_path), PLACES)


@pytest.mark.parametrize(
    "text",
    [
        "-0.4512, -78.1406",
        "\N{MINUS SIGN}0.4512, \N{MINUS SIGN}78.1406",
        "0,4512 S, 78,1406 W",
        "camera at -78.1406",
        "latitude:-0.4512;",
        "-0.451",
        "-78.14060000",
        "-78.140",
        "-78.141",
        "-0.4512" + "0" * 26,
        "see notes...0.4512",
    ],
    ids=[
        "the pair",
        "with the minus sign of a text editor",
        "with decimal commas and hemispheres",
        "the longitude alone",
        "glued to a word",
        "cut at three decimals",
        "with trailing zeros",
        "the longitude cut at three decimals",
        "the longitude rounded at three decimals",
        "a number with thirty decimals",
        "right after a point",
    ],
)
def test_a_note_that_copies_the_exact_place_is_named_by_its_file_row_and_column(
    tmp_path: Path, text: str
) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.DEPLOYMENTS, "deploymentComments", f"seen at {text} today")

    (problem,) = scan_for_exact_coordinates(folder, PLACES)

    assert (problem.file, problem.row, problem.field) == (
        "deployments.csv",
        2,
        "deploymentComments",
    )
    assert problem.subject == "deployment ST01_R1"


@pytest.mark.parametrize(
    "text",
    ["-0.4513", "-0.45", "-0.5", "-78.1", "0.4000", "1.25", "-0.4511", "version 1.0.2", "9.8765"],
    ids=[
        "another number at four decimals",
        "the place at 1 km",
        "a place on the grid",
        "a longitude on the grid",
        "a number on the grid with decimals",
        "a camera height",
        "a neighbour of the latitude",
        "a version",
        "an unrelated number",
    ],
)
def test_a_number_that_does_not_copy_an_exact_place_is_no_finding(
    tmp_path: Path, text: str
) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.DEPLOYMENTS, "deploymentComments", text)

    assert not scan_for_exact_coordinates(folder, PLACES)


def test_a_place_on_the_grid_is_no_finding_even_when_it_is_the_exact_place(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.DEPLOYMENTS, "deploymentComments", "at -0.5000, -78.1000")

    assert not scan_for_exact_coordinates(folder, (Position(latitude=-0.5, longitude=-78.1),))


def test_a_place_near_the_equator_that_the_descriptor_writes_as_an_exponent_is_found(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    _plant_in_descriptor(folder, "spatial", "coordinates", "0", "0", "0", value=0.0000123)

    (problem,) = scan_for_exact_coordinates(
        folder, (Position(latitude=-0.4512, longitude=0.0000123),)
    )

    assert problem.field == "spatial/coordinates/0/0/0"


def test_the_table_of_media_and_observations_are_read_too(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.MEDIA, "fileName", "IMG_-78.1406.JPG")
    _plant(folder, Table.OBSERVATIONS, "observationComments", "at 0.4512")

    media, observations = scan_for_exact_coordinates(folder, PLACES)

    assert (media.file, media.row, media.field) == ("media.csv", 2, "fileName")
    assert media.subject is not None
    assert media.subject.startswith("medium ")
    assert (observations.file, observations.row, observations.field) == (
        "observations.csv",
        2,
        "observationComments",
    )


def test_a_problem_never_names_the_coordinate_that_it_found(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.DEPLOYMENTS, "deploymentComments", "at -0.4512, -78.1406")

    (problem,) = scan_for_exact_coordinates(folder, PLACES)

    assert "0.4512" not in problem.text
    assert "78.1406" not in problem.text
    assert problem.text.startswith(
        "deployments.csv, row 2 (deployment ST01_R1), deploymentComments:"
    )


def test_a_text_of_the_descriptor_that_copies_the_exact_place_is_named_by_its_path(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    _plant_in_descriptor(folder, "title", value="Trap at -0.4512, -78.1406")
    _plant_in_descriptor(folder, "contributors", "0", "title", value="Ana near 78.1406")

    first, second = scan_for_exact_coordinates(folder, PLACES)

    assert (first.file, first.field) == (DESCRIPTOR_FILE, "title")
    assert (second.file, second.field) == (DESCRIPTOR_FILE, "contributors/0/title")


def test_a_number_of_the_descriptor_that_copies_the_exact_place_is_found(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    _plant_in_descriptor(folder, "spatial", "coordinates", "0", "0", "0", value=-78.1406)

    (problem,) = scan_for_exact_coordinates(folder, PLACES)

    assert (problem.file, problem.field) == (DESCRIPTOR_FILE, "spatial/coordinates/0/0/0")


def test_a_still_with_a_gps_block_is_found_whatever_the_stations_places_are(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    (folder / "media").mkdir()
    gps = samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))
    (folder / "media" / "a.jpg").write_bytes(gps)
    (folder / "media" / "b.jpg").write_bytes(samples.photo("JPEG"))
    (folder / "media" / "c.heic").write_bytes(samples.heic(position=samples.INVENTED_POSITION))
    (folder / "media" / "d.png").write_bytes(
        samples.photo("PNG", tags=samples.exif(position=samples.INVENTED_POSITION))
    )

    problems = scan_for_exact_coordinates(folder, ())

    assert [(item.file, item.field, item.message) for item in problems] == [
        ("media/a.jpg", "GPS metadata", "holds a GPS position"),
        ("media/c.heic", "GPS metadata", "holds a GPS position"),
        ("media/d.png", "GPS metadata", "holds a GPS position"),
    ]


@pytest.mark.parametrize(
    "name", ["media/0001", "media/0001.a-b", "media/0001.toolongsuffix", "extra/PHOTO.JPG"]
)
def test_a_still_is_found_by_its_place_in_the_package_or_its_suffix_whatever_its_name(
    tmp_path: Path, name: str
) -> None:
    folder = _package(tmp_path)
    (folder / name).parent.mkdir(exist_ok=True)
    (folder / name).write_bytes(
        samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))
    )

    (problem,) = scan_for_exact_coordinates(folder, ())

    assert (problem.file, problem.field) == (name, "GPS metadata")


def _package_with_clips(folder: Path, *names: str) -> None:
    """Write a package whose media table lists one clip for each name, with the clips' files.

    Each file sits under ``media/<medium id>`` with the suffix of its name, as ``stage_files``
    writes it, and the row's ``filePath`` says where.
    """
    rows = []
    for number, name in enumerate(names, start=1):
        row = medium(number)
        suffix = PurePosixPath(name).suffix.lower()
        path = f"media/{row.id}{suffix}"
        rows.append(
            dataclasses.replace(row, kind=MediaKind.CLIP, file_name=name, package_path=path)
        )
        (folder / path).parent.mkdir(exist_ok=True)
        (folder / path).write_bytes(samples.clip("mp4", "mpeg4"))
    write_package(folder, sources(media=tuple(rows)), METADATA)


@pytest.mark.parametrize(
    "name",
    ["CLIP_0001.MP4", "CLIP_0001.MPG", "CLIP_0001.TS", "CLIP_0001"],
    ids=["a suffix of the table", "a format outside the table", "another format", "no suffix"],
)
def test_a_clip_is_never_opened_as_a_still_whatever_its_suffix(tmp_path: Path, name: str) -> None:
    _package_with_clips(tmp_path, name, "CLIP_0002.mp4")
    (tmp_path / "notes.txt").write_bytes(b"invented notes")

    assert not scan_for_exact_coordinates(tmp_path, ())


@pytest.mark.parametrize(
    "table",
    [
        "mediaID,filePath,fileMediatype\n",
        "mediaID,filePath,fileMediatype\nm1\n",
        "mediaID\nm1\n",
        "mediaID,filePath,fileMediatype\nm1,media/0001.mp4,image/jpeg\n",
    ],
    ids=[
        "lists no clip",
        "has a row cut short",
        "has neither the path nor the type",
        "lists the file as a still",
    ],
)
def test_a_file_of_media_that_the_table_lists_as_no_clip_is_opened_as_a_still(
    tmp_path: Path, table: str
) -> None:
    folder = _package(tmp_path)
    (folder / Table.MEDIA.file_name).write_text(table, encoding="utf-8")
    (folder / "media").mkdir()
    (folder / "media" / "0001.mp4").write_bytes(b"invented clip bytes")

    (problem,) = scan_for_exact_coordinates(folder, ())

    assert (problem.file, problem.field) == ("media/0001.mp4", "GPS metadata")
    assert "cannot be opened" in problem.message


def test_a_still_that_nobody_can_open_is_a_finding_because_its_gps_cannot_be_checked(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    (folder / "media").mkdir()
    (folder / "media" / "broken.jpg").write_bytes(b"not a photo")

    (problem,) = scan_for_exact_coordinates(folder, ())

    assert (problem.file, problem.field) == ("media/broken.jpg", "GPS metadata")
    assert "cannot be opened" in problem.message


def test_a_still_that_cannot_be_read_is_a_finding_that_names_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _package(tmp_path)
    (folder / "media").mkdir()
    (folder / "media" / "a.jpg").write_bytes(samples.photo("JPEG"))

    def refuse(_self: Path) -> bytes:
        raise PermissionError(13, "invented refusal")

    monkeypatch.setattr(Path, "read_bytes", refuse)

    (problem,) = scan_for_exact_coordinates(folder, ())

    assert (problem.file, problem.row, problem.field) == ("media/a.jpg", None, None)
    assert problem.message.startswith("cannot be read")


def test_a_table_beyond_the_three_of_the_standard_is_read_and_names_no_subject(
    tmp_path: Path,
) -> None:
    folder = _package(tmp_path)
    (folder / "notes.csv").write_text("note\nat -0.4512\n", encoding="utf-8")

    (problem,) = scan_for_exact_coordinates(folder, PLACES)

    assert (problem.file, problem.row, problem.field, problem.subject) == (
        "notes.csv",
        2,
        "note",
        None,
    )


def test_a_package_with_no_known_place_checks_only_its_stills(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    _plant(folder, Table.DEPLOYMENTS, "deploymentComments", "at -0.4512, -78.1406")

    assert not scan_for_exact_coordinates(folder, ())


def test_a_file_that_cannot_be_read_as_a_table_or_as_json_is_a_finding(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    (folder / Table.MEDIA.file_name).write_bytes(b"\xff\xfe\x00 not utf-8")
    (folder / DESCRIPTOR_FILE).write_text("{not json", encoding="utf-8")

    descriptor, media = scan_for_exact_coordinates(folder, PLACES)

    assert (media.file, media.row, media.field) == ("media.csv", None, None)
    assert media.message.startswith("cannot be read as a table")
    assert (descriptor.file, descriptor.message.startswith("cannot be read as JSON")) == (
        DESCRIPTOR_FILE,
        True,
    )


def test_a_cell_beyond_the_header_is_named_by_its_place(tmp_path: Path) -> None:
    folder = _package(tmp_path)
    path = folder / Table.MEDIA.file_name
    with path.open(encoding="utf-8", newline="") as handle:
        width = len(next(csv.reader(handle)))
    path.write_text(path.read_text(encoding="utf-8").rstrip("\n") + ",-0.4512\n", encoding="utf-8")

    (problem,) = scan_for_exact_coordinates(folder, PLACES)

    assert (problem.file, problem.row, problem.field) == ("media.csv", 2, f"column {width + 1}")


# A coordinate with four or six decimals, the last one never zero, so the number is written with
# three decimals or more and lies off the grid of 0.1 degree.
_COORDINATES = st.one_of(
    st.integers(min_value=1, max_value=899_999).filter(lambda n: n % 10).map(lambda n: n / 10_000),
    st.integers(min_value=100, max_value=89_999_999)
    .filter(lambda n: n % 10)
    .map(lambda n: n / 1_000_000),
)
_TEXTS = st.sampled_from(["{}", "at {} m", "x{}y", "{}, 12.3456 and more"])


@settings(max_examples=60)
@given(
    latitude=_COORDINATES,
    longitude=_COORDINATES,
    column=st.sampled_from([item.value for item in COLUMNS[Table.DEPLOYMENTS]]),
    text=_TEXTS,
)
def test_a_coordinate_planted_in_any_column_of_a_table_is_found(
    latitude: float, longitude: float, column: str, text: str
) -> None:
    place = Position(latitude=-latitude, longitude=-longitude)
    planted = text.format(f"{-latitude}")
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write_package(folder, sources(), METADATA)
        _plant(folder, Table.DEPLOYMENTS, column, planted)

        problems = scan_for_exact_coordinates(folder, (place,))

    assert [(item.file, item.row, item.field) for item in problems] == [
        ("deployments.csv", 2, column)
    ]


@settings(max_examples=40)
@given(
    latitude=_COORDINATES,
    longitude=_COORDINATES,
    key=st.sampled_from(["title", "description", "name", "project/title", "licenses/0/title"]),
)
def test_a_coordinate_planted_in_the_descriptor_is_found(
    latitude: float, longitude: float, key: str
) -> None:
    place = Position(latitude=latitude, longitude=longitude)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write_package(folder, sources(), METADATA)
        _plant_in_descriptor(folder, *key.split("/"), value=f"at {longitude}")

        problems = scan_for_exact_coordinates(folder, (place,))

    assert [(item.file, item.field) for item in problems] == [(DESCRIPTOR_FILE, key)]


@settings(max_examples=30)
@given(
    degrees=st.tuples(
        st.integers(0, 89).map(float), st.integers(0, 59).map(float), st.integers(0, 59).map(float)
    ),
    format_name=st.sampled_from(["JPEG", "HEIC"]),
)
def test_a_position_planted_in_the_gps_block_of_a_still_is_found(
    degrees: tuple[float, float, float], format_name: str
) -> None:
    position = (degrees, degrees)
    photo = (
        samples.heic(position=position)
        if format_name == "HEIC"
        else samples.photo("JPEG", tags=samples.exif(position=position))
    )
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / f"photo.{format_name.lower()}").write_bytes(photo)

        problems = scan_for_exact_coordinates(folder, ())

    assert [item.field for item in problems] == ["GPS metadata"]
