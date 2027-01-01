"""Validate a package against Camtrap DP 1.0.2 without the network (QA-7, UC-11 main.4 and E3).

A package leaves PACHA only with zero problems. The check reads the package from disk, as a
person who receives it would, and runs three steps:

1. The descriptor ``datapackage.json`` against the profile of Camtrap DP, with ``jsonschema``.
   The profile refers to the Data Package profile and to a GeoJSON profile by web address, so the
   check registers the copies under those addresses, and no request leaves the computer.
2. Each resource of the descriptor against the entry that the writer declares for its table
   (``Table.resource``), whole. A receiver reads a table as its resource says, so a wrong
   ``format``, ``encoding`` or ``dialect`` there breaks the package even when the file is right.
3. The three tables against the standard's table schemas, with ``frictionless``, the validator
   that the standard names. The check hands it each resource as the writer declares it, with the
   schema address swapped for its copy, so ``frictionless`` reads no address either (C17 of
   D-1066).

``jsonschema`` checks a string format only when the library for it is installed. PACHA's lock
holds none of ``rfc3339-validator``, ``rfc3987`` and ``rfc3986-validator``, so step 1 skips the
format «date-time» of ``created`` and the format «uri» of ``profile``, ``project.path`` and
``homepage``. Nobody may rely on this check for those keys; the tests of the descriptor pin
``created`` and ``profile``.

Each problem names the file, the row and the column, and the deployment that the row belongs to,
because the coordinator fixes the package at that deployment (UC-11 E3).

``scan_for_exact_coordinates`` is the second check of a package that carries no exact places
(UC-11 E8, QA-0). It reads every cell of every table, every text and number of the descriptor,
the GPS block of every still and the tags and tracks of every clip, because a coordinate leaks as
easily through a note that a person typed as through a column that the writer fills. The four
columns of a box in ``observations.csv`` are the one exception: they hold shares of a photo, such
as 0.451 of its width, and never a place.
"""

import csv
import json
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Final

import frictionless
import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from pacha.publication import standard
from pacha.publication.camtrap_dp import MediaColumn, ObservationsTableColumn
from pacha.publication.cell_text import number_text
from pacha.publication.clips import UnreadableClipError, clip_holds_gps
from pacha.publication.gps import UnreadableStillError, holds_gps
from pacha.publication.package import MEDIA_FOLDER
from pacha.publication.standard import DESCRIPTOR_FILE, MEDIA_TYPES, Table
from pacha.shared_kernel.dtos import Position

_SUBJECTS: Final = {
    Table.DEPLOYMENTS: ("deployment", "deploymentID"),
    Table.MEDIA: ("medium", "mediaID"),
    Table.OBSERVATIONS: ("observation", "observationID"),
}
"""The word that names a row of each table, and the column that holds its identifier."""

_STILL_SUFFIXES: Final = frozenset(
    suffix for suffix, kind in MEDIA_TYPES.items() if kind.startswith("image/")
)
"""The suffixes of the stills that PACHA reads (D-1048), whose GPS block the scan opens."""
_CLIP_FAMILY: Final = "video/"
"""The start of the media type that the writer gives every clip, in a table row or as a family."""
# A number with a point or a comma and three decimals or more, which is how a person or a program
# writes a place: «-0.4512», «0,4512», «78.140613». Three decimals are about 110 m, which is
# finer than any place that a package may show (D-952). A number with fewer decimals is no exact
# place: a station at about 1 km, «-0.45, -78.14», has two, and UC-11 E8 asks the scan for exact
# coordinates only.
_DECIMAL: Final = re.compile(r"(\d+)[.,](\d{3,})(?!\d)")
_MOST_DECIMALS: Final = 15
_GRID: Final = Decimal("0.1")
_FOUND: Final = "holds an exact coordinate of a station of the package"
_GPS_FIELD: Final = "GPS metadata"
# The box columns hold shares of the photo's width and height, which PACHA computes from the
# boxes in force. A share such as 0.451 would match a station at 0.4512 degrees south of
# the equator and stop an export that holds no place in those cells.
_BOX_COLUMNS: Final = frozenset(
    column.value
    for column in (
        ObservationsTableColumn.BBOX_X,
        ObservationsTableColumn.BBOX_Y,
        ObservationsTableColumn.BBOX_WIDTH,
        ObservationsTableColumn.BBOX_HEIGHT,
    )
)


@dataclass(frozen=True, slots=True)
class Problem:
    """One place where a package breaks Camtrap DP.

    Attributes:
        file: The file of the package that holds the problem, such as «deployments.csv».
        row: The row of a table, counted as a spreadsheet counts it, so the first row of data is
            row 2 below the header; None for a problem of the descriptor or of a whole column.
        field: The column of a table, or the path in the descriptor, such as «contributors/0/role»;
            None for a problem of a whole file.
        subject: What the row describes, such as «deployment ST04_R1», or None when it names none.
        message: What breaks the standard, in the words of the validator.
    """

    file: str
    row: int | None
    field: str | None
    subject: str | None
    message: str

    @property
    def text(self) -> str:
        """Say the problem in one line, from where it sits to what breaks."""
        place = self.file
        if self.row is not None:
            place += f", row {self.row}"
        if self.subject is not None:
            place += f" ({self.subject})"
        if self.field is not None:
            place += f", {self.field}"
        return f"{place}: {self.message}"


def validate_package(folder: Path) -> tuple[Problem, ...]:
    """Validate a package folder against Camtrap DP 1.0.2.

    Args:
        folder: The folder of the package, with its descriptor and its three tables.

    Returns:
        Every problem that the check finds, descriptor first; empty when the package validates.
    """
    try:
        descriptor = json.loads((folder / DESCRIPTOR_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return (Problem(DESCRIPTOR_FILE, None, None, None, f"cannot be read as JSON: {error}"),)
    return (*_profile_problems(descriptor), *_table_problems(folder))


def _profile_problems(descriptor: object) -> list[Problem]:
    """Check the descriptor against the profile, then its resources against the standard."""
    registry = Registry().with_resources(
        (address, Resource.from_contents(document, default_specification=DRAFT4))
        for address, document in (
            (standard.DATA_PACKAGE_ADDRESS, standard.data_package_profile()),
            (standard.GEOJSON_ADDRESS, standard.geojson_profile()),
        )
    )
    validator = jsonschema.Draft4Validator(
        standard.profile(), registry=registry, format_checker=jsonschema.FormatChecker()
    )
    errors = sorted(validator.iter_errors(descriptor), key=lambda item: list(map(str, item.path)))
    found = [
        Problem(DESCRIPTOR_FILE, None, "/".join(map(str, error.path)) or None, None, error.message)
        for error in errors
    ]
    return [*found, *_resource_problems(descriptor)]


def _resource_problems(descriptor: object) -> list[Problem]:
    """Check that the descriptor declares each table as the writer does, key by key."""
    listed = _resources_by_name(descriptor)
    problems = []
    for table in Table:
        resource = listed.get(table.value)
        if resource is None:
            problems.append(_resource_problem(table, "the descriptor must list the resource"))
            continue
        declared = table.resource
        problems.extend(
            _resource_problem(table, f"the resource {table.value} must give {key} {expected}")
            for key, expected in declared.items()
            if resource.get(key) != expected
        )
        problems.extend(
            _resource_problem(table, f"the resource {table.value} must not give {key}")
            for key in resource
            if key not in declared
        )
    return problems


def _resource_problem(table: Table, message: str) -> Problem:
    return Problem(DESCRIPTOR_FILE, None, f"resources/{table.value}", None, message)


def _resources_by_name(descriptor: object) -> Mapping[str, Mapping[str, object]]:
    """Index the descriptor's resources by name, skipping any entry that is no object."""
    resources = descriptor.get("resources") if isinstance(descriptor, dict) else None
    items = resources if isinstance(resources, list) else []
    return {str(item["name"]): item for item in items if isinstance(item, dict) and "name" in item}


def _table_problems(folder: Path) -> list[Problem]:
    """Validate the three tables with frictionless, each as its resource declares it."""
    package = frictionless.Package.from_descriptor(
        {
            "name": "camtrap-dp",
            "profile": "tabular-data-package",
            "resources": [
                {**table.resource, "schema": standard.table_schema(table)} for table in Table
            ],
        },
        basepath=str(folder),
    )
    report = package.validate()
    # The package above is built in code, so frictionless reports no error of the package itself
    # today. The next statement stays as a guard: a package leaves only with zero problems
    # (QA-7), so an error that a later version of frictionless reports must never go unseen.
    problems = [
        Problem(DESCRIPTOR_FILE, None, None, None, error.message) for error in report.errors
    ]
    for task in report.tasks:
        table = Table(task.name)
        errors = [(_row_of(error), error) for error in task.errors]
        subjects = _subjects(folder, table, {row for row, _ in errors if row is not None})
        problems.extend(
            Problem(
                table.file_name,
                row,
                getattr(error, "field_name", None),
                subjects.get(row) if row is not None else None,
                error.message,
            )
            for row, error in errors
        )
    return problems


def _row_of(error: frictionless.Error) -> int | None:
    """Give the row that an error of a table sits in; a label error sits in the header, in none."""
    return getattr(error, "row_number", None)


def _subjects(folder: Path, table: Table, rows: Collection[int]) -> Mapping[int, str]:
    """Name what each of the given rows of a table describes, reading the table once."""
    if not rows:
        return {}
    word, column = _SUBJECTS[table]
    found: dict[int, str] = {}
    with (folder / table.file_name).open(encoding="utf-8", newline="") as handle:
        for number, record in enumerate(csv.DictReader(handle), start=2):
            if number in rows:
                found[number] = _subject(word, record, column, table)
    return found


def _subject(word: str, record: Mapping[str, str | None], column: str, table: Table) -> str:
    """Name a row by its identifier and, for a medium or an observation, by its deployment."""
    name = f"{word} {record.get(column)}"
    if table is Table.DEPLOYMENTS:
        return name
    return f"{name} of deployment {record.get('deploymentID')}"


def scan_for_exact_coordinates(
    folder: Path, exact_places: Iterable[Position]
) -> tuple[Problem, ...]:
    """Scan every file of a package for an exact coordinate, for the package that carries none.

    A number is an exact coordinate when three things hold: it has three decimals or more, it
    lies off the grid of 0.1 degree that a package may show, and it copies the exact latitude or
    longitude of one of the package's stations, rounded or cut at the number's own decimals.
    The sign does not count, so «0.4512 S» matches a latitude of -0.4512. A still holds one when
    its tags hold a GPS block, which is true of any still whatever the stations' places are. A
    clip holds one when ``clip_holds_gps`` finds a tag, a track, a stream's header or XMP text
    that may give a position.

    The scan reads the cells of every ``.csv`` file, every text and number of the descriptor, and
    every still and clip. It never names the coordinate it found, so a log or a screen that shows
    the problem leaks nothing.

    Args:
        folder: The folder of the package.
        exact_places: The exact places of the package's stations, as ``places.exact_places`` lists
            them from the rows before they lost their exact places. An empty list leaves only the
            check of the stills and the clips, which every package needs, exact places or none.

    Returns:
        Each place that holds an exact coordinate, files in the order of their paths; empty when
        the package holds none.
    """
    known = [
        Decimal(repr(abs(coordinate)))
        for place in exact_places
        for coordinate in (place.latitude, place.longitude)
    ]
    return tuple(_scan_files(folder, known, _clips_of(folder)))


def _clips_of(folder: Path) -> frozenset[str]:
    """List the paths that ``media.csv`` gives to clips, which the scan opens as clips.

    The writer gives every clip a media type that starts with «video/». Media reads every video
    format that FFmpeg reads (D-1048), so a clip may end in «.mpg», in «.ts» or in nothing. A table
    that cannot be read lists no clip, so the scan opens every file of ``media`` as a still, and
    ``_scan_table`` names the table.
    """
    path_column, type_column = MediaColumn.FILE_PATH.value, MediaColumn.FILE_MEDIATYPE.value
    try:
        with (folder / Table.MEDIA.file_name).open(encoding="utf-8", newline="") as handle:
            return frozenset(
                row.get(path_column, "")
                for row in csv.DictReader(handle, restval="")
                if row.get(type_column, "").startswith(_CLIP_FAMILY)
            )
    except (OSError, ValueError, csv.Error):
        return frozenset()


def _scan_files(
    folder: Path, known: Collection[Decimal], clips: Collection[str]
) -> Iterator[Problem]:
    """Open each file of the package by what it is, in the order of the paths."""
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if not path.is_file():
            continue
        if path.suffix.lower() == ".csv":
            yield from _scan_table(path, name, known)
        elif name == DESCRIPTOR_FILE:
            yield from _scan_descriptor(path, known)
        elif name in clips:
            found = "holds a tag, a track, a stream header or a text that may give a GPS position"
            yield from _scan_media(name, partial(clip_holds_gps, path), found)
        elif _is_still(name):
            found = "holds a GPS position"
            yield from _scan_media(name, partial(_still_holds_gps, path), found)


def _still_holds_gps(path: Path) -> bool:
    return holds_gps(path.read_bytes())


def _is_still(name: str) -> bool:
    """Tell whether the scan opens as a still a file that ``media.csv`` lists as no clip.

    Every such file of the folder ``media`` is a still, because ``stage_files`` writes a still
    under a name that may hold no suffix, and a still must not escape the scan that way. A file
    elsewhere is one when its suffix names a still. A file that no row of ``media.csv`` names
    fails the scan when nobody can open it, so the export stops and no GPS position leaves unseen.
    """
    in_media = PurePosixPath(name).parts[0] == MEDIA_FOLDER.name
    return in_media or PurePosixPath(name).suffix.lower() in _STILL_SUFFIXES


def _scan_table(path: Path, name: str, known: Collection[Decimal]) -> list[Problem]:
    """Read each cell of a table, naming the row and the column that holds a coordinate."""
    table = next((item for item in Table if item.file_name == name), None)
    shares = _BOX_COLUMNS if table is Table.OBSERVATIONS else frozenset()
    problems: list[Problem] = []
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
            for number, cells in enumerate(reader, start=2):
                record = dict(zip(header, cells, strict=False))
                problems.extend(
                    Problem(name, number, _column(header, index), _named(table, record), _FOUND)
                    for index, cell in enumerate(cells)
                    if _column(header, index) not in shares and _holds_exact(cell, known)
                )
    except (OSError, ValueError, csv.Error) as error:
        problems.append(Problem(name, None, None, None, f"cannot be read as a table: {error}"))
    return problems


def _column(header: list[str], index: int) -> str:
    """Name the column of a cell by its header, or by its place when the row is longer."""
    return header[index] if index < len(header) else f"column {index + 1}"


def _named(table: Table | None, record: Mapping[str, str]) -> str | None:
    """Name what a row of a table of the standard describes; None for any other file."""
    if table is None:
        return None
    word, column = _SUBJECTS[table]
    return _subject(word, record, column, table)


def _scan_descriptor(path: Path, known: Collection[Decimal]) -> list[Problem]:
    """Read every text and number of the descriptor, naming the path that holds a coordinate."""
    try:
        descriptor = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [Problem(DESCRIPTOR_FILE, None, None, None, f"cannot be read as JSON: {error}")]
    return [
        Problem(DESCRIPTOR_FILE, None, where, None, _FOUND)
        for where, text in _texts(descriptor, ())
        if _holds_exact(text, known)
    ]


def _texts(value: object, path: tuple[str, ...]) -> Iterator[tuple[str, str]]:
    """Walk a JSON value, giving each text and each number as text with its path."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _texts(item, (*path, str(key)))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _texts(item, (*path, str(index)))
    elif isinstance(value, str):
        yield "/".join(path), value
    elif isinstance(value, float):
        # The number as plain decimals, since a place near the equator may print as «1e-05».
        yield "/".join(path), number_text(value)


def _scan_media(name: str, holds: Callable[[], bool], finding: str) -> list[Problem]:
    """Open a file of media, because a GPS position in it is exact whatever its numbers are."""
    try:
        found = holds()
    except OSError as error:
        return [Problem(name, None, None, None, f"cannot be read: {error}")]
    except (UnreadableStillError, UnreadableClipError):
        message = "cannot be opened, so its GPS data cannot be checked"
        return [Problem(name, None, _GPS_FIELD, None, message)]
    return [Problem(name, None, _GPS_FIELD, None, finding)] if found else []


def _holds_exact(text: str, known: Collection[Decimal]) -> bool:
    """Tell whether a text holds a number that copies an exact coordinate of a known station."""
    return any(_copies(*number, known) for number in _numbers(text))


def _numbers(text: str) -> Iterator[tuple[Decimal, int]]:
    """Find the numbers of a text that have three decimals or more, each with its decimals."""
    for match in _DECIMAL.finditer(text):
        fraction = match.group(2)[:_MOST_DECIMALS]
        yield Decimal(f"{match.group(1)}.{fraction}"), len(fraction)


def _copies(number: Decimal, decimals: int, known: Collection[Decimal]) -> bool:
    """Tell whether a number is off the grid and copies one of the exact coordinates."""
    if number % _GRID == 0:
        return False
    unit = Decimal(1).scaleb(-decimals)
    return any(
        number in (exact.quantize(unit, ROUND_HALF_UP), exact.quantize(unit, ROUND_DOWN))
        for exact in known
    )
