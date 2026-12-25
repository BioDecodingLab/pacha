"""Scan a folder for exact positions that only the coordinators may hold (QA-0, D-355).

Threat RF-4 is a volunteer who looks for a camera's exact position in the shared folder or in a
member's data folder (docs/security/threat-model.md). The scan takes such a folder with the exact
position of each station, and names every place that puts a station closer than its generalised
form: the position rounded to about 1 km, or to about 11 km at a protected station (D-949).

The scan reads three kinds of files:

- a text file, such as a record file or a log, line by line;
- a SQLite file, row by row, and then the pages that hold rows already deleted;
- a weekly bundle, which is a ZIP of record files, member by member (D-596).

PACHA locks its own files in a data folder with one key, which the computer's secure store keeps
(D-880). The command asks that store for the key of such a folder, since the person at the computer
could read her files the same way, and it stops when the store holds none. A file under another
key, such as one that PACHA set aside after it lost the key, stays unread.

Any other file, such as a photo, stays unread too, and so does a link to a folder. The report lists
each of them, because it may hold a position, and a file or a folder that does not open stops the
scan. A clean scan still does not rule out the following positions:

- a position in any form other than PACHA's own, which is two numbers with a decimal point and their
  sign. Other forms are «0.612345 S», «-0,612345», «0°36'44" S» and a UTM position;
- in a deleted row, a protected station's position at about 1 km, or an exact coordinate from a
  column of numbers (PACHA's modules keep each position as text, where the scan finds it);
- a protected station's position at about 1 km whose two numbers stand on two lines, as indented
  JSON writes them;
- a position in the name of an empty folder, because the scan reads the paths of files and links;
- a position in a ZIP outside the content of its members, such as in a member's name;
- a position that someone wrote into the file «-shm» beside a SQLite file. The scan passes over that
  file, because SQLite keeps no row in it.

At a station less than a degree north of the equator, a finding may be a false alarm, because a
confidence such as 0.613 may read as the latitude.

The report names the file, the place in it and the station, and never the number that it found,
because people without the coordinator role read the output of a release (D-355). A name may hold a
position too, so the report masks two kinds of number in it: each number with a decimal point or
comma, and each number with a degree sign, together with what follows up to the next letter or
slash. A name that holds a position in another form still shows it. Examples are a UTM position,
«0 36 44 S», «0°36m44s» and «S.612345».

The following command runs the scan::

    python -m tools.coordinate_scan FOLDER POSITIONS.json

POSITIONS.json lists the stations, each with every key::

    [{"name": "ST22", "latitude": -0.612345, "longitude": -78.298765, "protected": false}]
"""

import argparse
import re
import sqlite3
import sys
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import closing, suppress
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Final

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.local_api.data_folder_lock import IDENTITY_FILE, kept_key
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.files import FILE_SUFFIX, quoted
from pacha.shared_kernel.own_lock import FileKey, WrongKeyError, open_file, read_locked, unlocked
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.ports import SecretStoreError
from tools.coordinate_search import KnownStation, exposed_coordinates, exposed_positions

# The decimals of the two generalised forms are written here again on purpose. Read from the Field
# register's rules, they would move with a fault in those rules, and the scan would pass it.
_OPEN_DECIMALS: Final = 2
_PROTECTED_DECIMALS: Final = 1
# A number alone counts as an exact coordinate when it repeats three decimals or more of it. Three
# decimals, rounded or cut, lie within a thousandth of a degree, about 110 m.
_ALONE_DEGREES: Final = 0.001

_SQLITE_HEADER: Final = b"SQLite format 3\x00"
_BESIDE_SQLITE: Final = ("-wal", "-shm")
"""The ends of the names of the two files that SQLite keeps beside a file in WAL mode."""

# The sizes of SQLCipher 4's pages and of SQLite's log, in bytes, from the documents of each.
_PAGE: Final = 4096
_PAGE_END: Final = 80
_CIPHER_BLOCK: Final = 16
_LOG_START: Final = b"\x37\x7f\x06"
_LOG_HEADER: Final = 32
_LOG_FRAME_HEADER: Final = 24

# The mask hides more than the search finds, because a person may name a file by a position in
# another form than PACHA's: with a decimal comma, as Spanish writes it, or in degrees and minutes.
# A number may lack its zero, as in «-.612345», but a point after a letter starts an extension. A
# point after a digit goes on with a number whose start the pattern took for an exponent, as in
# «0.612345E78.298765», where the «E» of East joins the two coordinates.
_WHOLE_PART: Final = r"(?:\d+|(?<![^\W\d_]))"
# A run of digits, points and commas is one number here. In «ST22,0.612345,78.298765», a comma also
# joins the coordinates, and a pattern that stopped after one comma would print the last decimals.
_WITH_DECIMALS: Final = rf"{_WHOLE_PART}(?:[.,]\d+)+(?:[eE][-+]?\d+)?"
# Two signs look like the degree sign and are easy to type: the ordinal sign (U+00BA) on a Spanish
# keyboard and the ring (U+02DA) on a Mac. People mark minutes and seconds with too many signs to
# list, such as the apostrophe, the acute accent and the prime, so a letter or a slash ends the
# coordinate, and no sign does.
_IN_DEGREES: Final = (
    rf"{_WHOLE_PART}(?:[.,]\d+)*\s*[°\u00ba\u02da]"
    r"(?:[^A-Za-z/\\]*[^A-Za-z/\\\s.,])?"
)
_COORDINATE: Final = re.compile(rf"-?(?:{_IN_DEGREES}|{_WITH_DECIMALS})")

_FOUND: Final = 1
_NOT_SCANNED: Final = 2


class CannotScanError(Exception):
    """The scan could not do its work, so its silence would prove nothing.

    The constructor masks each coordinate of the reason. The name of a file or of a table may hold
    a position, and people without the coordinator role read the output of a release (D-355).
    Raise the refusal «from None», because a traceback would print the error behind it unmasked.
    """

    def __init__(self, reason: str) -> None:
        """Keep the reason, masked.

        Args:
            reason: What stopped the scan, such as the file that did not open.
        """
        super().__init__(_masked(reason))


class ListedPosition(BaseModel):
    """One station of the positions file.

    Attributes:
        name: The name that the report gives the station, such as its code.
        latitude: The exact latitude, in decimal degrees.
        longitude: The exact longitude, in decimal degrees.
        protected: Whether a sensitive species protects the station, so that its generalised form
            is at about 11 km. The file must say it, since a guess of false would hide a leak.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    name: str
    latitude: float
    longitude: float
    protected: bool

    def station(self, number: int) -> KnownStation:
        """Give the station with its generalised form, under a name that the report may print.

        The mask hides a number in the name too, so «Km 3.5» and «Km 4.5» would both read «Km *».
        The station's number in the positions file then tells the two apart.

        Args:
            number: The station's place in the positions file, counted from 1.
        """
        printable = _masked(self.name)
        if printable != self.name:
            printable = f"{printable} (number {number} in the positions file)"
        decimals = _PROTECTED_DECIMALS if self.protected else _OPEN_DECIMALS
        return KnownStation(
            code=printable,
            exact=Position(latitude=self.latitude, longitude=self.longitude),
            shown=Position(
                latitude=round(self.latitude, decimals), longitude=round(self.longitude, decimals)
            ),
        )


@dataclass(frozen=True, slots=True)
class Finding:
    """A place in a file that puts a station closer than its generalised form.

    Attributes:
        file: The file's path in the scanned folder, with each coordinate masked.
        place: Where in the file, such as «line 3» or «table station, row 1», masked too.
        station: The name of the station, masked too. When the mask hides a part of it, the
            station's number in the positions file follows.
    """

    file: str
    place: str
    station: str

    def __str__(self) -> str:
        """Say what the scan found, without the coordinate."""
        return f"{self.file}, {self.place}: closer to {self.station} than its generalised form"


@dataclass(frozen=True, slots=True)
class Scan:
    """What one scan of a folder read and found.

    Attributes:
        findings: Each finding, files in one order on every system.
        unread: The files, the members of a ZIP and the links to a folder that the scan did not
            read, masked too. Any of them may hold a position.
        files: How many files and links the folder holds, the unread ones included.
    """

    findings: tuple[Finding, ...]
    unread: tuple[str, ...]
    files: int


class _Wanted:
    """The stations that the scan looks for, each of which it can tell from its generalised form.

    The constructor keeps that rule. A station that stands exactly on its generalised form would
    never be found, and the scan would pass a folder that shows it.
    """

    def __init__(self, listed: Iterable[ListedPosition]) -> None:
        self._stations = [
            position.station(number) for number, position in enumerate(listed, start=1)
        ]
        # An open station's position at about 1 km may lie closer to a protected neighbour than
        # the neighbour's own form at about 11 km, and it gives only the open station away.
        self._forms = frozenset(station.shown for station in self._stations)
        if not self._stations:
            message = "the scan has no position to look for"
            raise CannotScanError(message)
        for station in self._stations:
            if station.code not in self.in_line(
                f"{station.exact.latitude} {station.exact.longitude}"
            ):
                message = f"the exact position of {station.code} equals a generalised form"
                raise CannotScanError(message)

    def in_line(self, line: str) -> set[str]:
        """Name each station that a line places too close, by a position or a number alone."""
        placed = exposed_positions(line, self._stations)
        return self.alone_in(line) | {
            exposure.station for exposure in placed if exposure.found not in self._forms
        }

    def alone_in(self, text: str) -> set[str]:
        """Name each station whose exact latitude or longitude a text holds, on its own.

        A file may hold the latitude and the longitude on two lines, and a log may hold one alone.
        """
        return {
            exposure.station
            for exposure in exposed_coordinates(text, self._stations)
            if exposure.gap_degrees < _ALONE_DEGREES
            and round(exposure.found, _OPEN_DECIMALS) != exposure.found
        }


def read_positions(path: Path) -> list[ListedPosition]:
    """Read the positions file.

    Args:
        path: The JSON file, in the form that the module's docstring shows.

    Returns:
        The stations, in the file's order.

    Raises:
        CannotScanError: When the file does not read as such a list. The message names each wrong
            key and never repeats its value, which may be a coordinate.
    """
    try:
        return TypeAdapter(list[ListedPosition]).validate_json(path.read_bytes())
    except OSError as error:
        message = f"{path} cannot be read: {error.strerror}"
        raise CannotScanError(message) from None
    except ValidationError as error:
        wrong = "; ".join(
            f"{'.'.join(str(part) for part in each['loc']) or 'the file'}: {each['type']}"
            for each in error.errors()
        )
        message = f"{path} is no list of positions: {wrong}"
        raise CannotScanError(message) from None


def scan_folder(
    folder: Path, positions: Iterable[ListedPosition], key: FileKey | None = None
) -> Scan:
    """Search every file under a folder for the exact positions of some stations.

    Args:
        folder: The folder, such as the shared folder or a computer's data folder. The scan
            changes none of its files, though SQLite may add its two files «-wal» and «-shm»
            beside a file that it reads. Stop the computer's core first, since a running core
            removes files while the scan lists them.
        positions: The stations to look for, in the order of the positions file.
        key: The key of PACHA's own files under the folder; without it, the locked files stay
            unread.

    Returns:
        What the scan found, and what it did not read.

    Raises:
        CannotScanError: When the scan has no folder, no file or no position to work on, when it
            could not tell a position from its generalised form, or when a file or a folder does
            not open. Each would otherwise read as a folder without findings.
    """
    wanted = _Wanted(positions)
    files = _files_under(folder)
    if not files:
        message = f"{folder} holds no file to scan"
        raise CannotScanError(message)
    findings: list[Finding] = []
    unread: list[str] = []
    for path in files:
        name = path.relative_to(folder).as_posix()
        findings += _findings(name, "its name", wanted.in_line(name))
        try:
            found, passed_over = _scan_file(path, name, wanted, key)
        except (sqlite3.Error, sqlcipher.Error) as error:
            message = f"SQLite cannot read {name}: {error}"
            raise CannotScanError(message) from None
        except OSError as error:
            message = f"{name} cannot be read: {error.strerror}"
            raise CannotScanError(message) from None
        findings += found
        unread += passed_over
    return Scan(tuple(findings), tuple(_masked(file) for file in unread), len(files))


def _scan_file(
    path: Path, name: str, wanted: _Wanted, key: FileKey | None
) -> tuple[list[Finding], list[str]]:
    """Give the findings of one file, and the names of what the scan could not read in it."""
    if not path.is_file():
        # A link to a folder may lead outside the scanned one, and a pipe may never end.
        return [], [name]
    if _is_sqlite(path):
        # Python's sqlite3 reads a plain file, which PACHA's own driver could not open.
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as plain:
            return _scan_sqlite(plain, _plain_pages(path), name, wanted), []
    if path.suffix == FILE_SUFFIX:
        locked = _scan_locked_sqlite(path, name, wanted, key)
        return ([], [name]) if locked is None else (locked, [])
    if _is_beside_sqlite(path):
        return [], []
    findings: list[Finding] = []
    unread: list[str] = []
    for file, content in _contents_of(path, name, key):
        if content is None or b"\x00" in content:
            unread.append(file)
        else:
            findings += _scan_text(content, file, wanted)
    return findings, unread


def _files_under(folder: Path) -> list[Path]:
    """List each file and each link under a folder, in one order on every system.

    Path.walk passes over a folder that does not open unless its caller raises the error, and the
    files of that folder would then pass in silence.
    """

    def refuse(error: OSError) -> None:
        raise error

    try:
        files = [
            parent / name for parent, _, names in folder.walk(on_error=refuse) for name in names
        ]
    except OSError as error:
        message = f"{error.filename} cannot be listed: {error.strerror}"
        raise CannotScanError(message) from None
    # Windows compares two paths without regard to case, and their parts as every system does.
    return sorted(files, key=lambda path: path.parts)


def _findings(file: str, place: str, stations: Iterable[str]) -> list[Finding]:
    return [Finding(_masked(file), _masked(place), station) for station in sorted(stations)]


def _masked(text: str) -> str:
    """Hide each coordinate of a name, since a file or a table may carry a position in it."""
    return _COORDINATE.sub("*", text)


def _is_sqlite(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER


def _is_beside_sqlite(path: Path) -> bool:
    """Tell whether SQLite reads a file as a part of the SQLite file beside it."""
    owners = (Path(str(path).removesuffix(end)) for end in _BESIDE_SQLITE)
    return any(
        owner.is_file() and (owner.suffix == FILE_SUFFIX or _is_sqlite(owner)) for owner in owners
    )


def _contents_of(path: Path, name: str, key: FileKey | None) -> Iterator[tuple[str, bytes | None]]:
    """Give a file's name and bytes, or those of each member when the file is a ZIP.

    A record file that waits to go up is locked with the folder's key, so its bytes come in the
    clear when the key is given (D-880).

    A ZIP that does not open gives None in place of its bytes, and so does a member that does not
    read, such as one behind a password.
    """
    if not zipfile.is_zipfile(path):
        yield name, _in_the_clear(path, key)
        return
    bundle = _unless_damaged(partial(zipfile.ZipFile, path))
    if bundle is None:
        yield name, None
        return
    with bundle:
        for member in bundle.infolist():
            yield f"{name} > {member.filename}", _unless_damaged(partial(bundle.read, member))


def _in_the_clear(path: Path, key: FileKey | None) -> bytes:
    """Give a file's bytes, opened with the key when the key locked them."""
    if key is not None:
        with unlocked(path.parent, key), suppress(WrongKeyError):
            return read_locked(path)
    return path.read_bytes()


def _unless_damaged[Part](read: Callable[[], Part]) -> Part | None:
    """Give what one call of zipfile reads, or None when the call fails.

    A damaged ZIP raises errors of many kinds, such as the ones of zlib, lzma and bz2, and
    zipfile's documentation lists no whole set of them. The report lists whatever gave None as
    unread, so catching every kind hides nothing.
    """
    try:
        return read()
    # pylint: disable-next=broad-exception-caught  # The report lists the part as unread.
    except Exception:  # noqa: BLE001  # The report lists the part as unread.
        return None


def _scan_text(content: bytes, name: str, wanted: _Wanted) -> list[Finding]:
    return [
        finding
        for place, line in _lines_of(content)
        for finding in _findings(name, place, wanted.in_line(line))
    ]


def _lines_of(content: bytes) -> Iterator[tuple[str, str]]:
    """Give each line of a text with its place, whatever bytes a damaged line holds."""
    for number, line in enumerate(content.decode(errors="replace").split("\n"), start=1):
        yield f"line {number}", line


def _plain_pages(path: Path) -> dict[str, bytes]:
    """Give the bytes of a plain SQLite file and of the log beside it, by the name of each."""
    beside = path.with_name(f"{path.name}-wal")
    return {file.name: file.read_bytes() for file in (path, beside) if file.is_file()}


def _scan_locked_sqlite(
    path: Path, name: str, wanted: _Wanted, key: FileKey | None
) -> list[Finding] | None:
    """Search a file of PACHA under its own lock; None when no given key opens the file."""
    if key is None:
        return None
    pages = {file: _opened(content, key) for file, content in _plain_pages(path).items()}
    try:
        with unlocked(path.parent, key), closing(open_file(path, read_only=True)) as own:
            return _scan_sqlite(own, pages, name, wanted)
    except WrongKeyError:
        return None


def _opened(content: bytes, key: FileKey) -> bytes:
    """Decrypt the pages of a file that SQLCipher 4 locked, or of the log beside the file.

    SQLCipher gives no call that reads a page, and its rows show no deleted one. Each page ends
    with the number that its encryption took and a check of the page, and each page of the log
    follows a header. The first page of a file starts with the file's salt in the clear, so its
    first 32 bytes come out wrong; they belong to SQLite's header and hold no row.
    """
    is_log = content[: len(_LOG_START)] == _LOG_START
    start, header = (_LOG_HEADER, _LOG_FRAME_HEADER) if is_log else (0, 0)
    opened = []
    for frame in range(start, len(content), header + _PAGE):
        page = content[frame + header : frame + header + _PAGE]
        sealed, number = page[:-_PAGE_END], page[-_PAGE_END:][:_CIPHER_BLOCK]
        if len(page) == _PAGE:
            decryptor = Cipher(algorithms.AES(key.secret), modes.CBC(number)).decryptor()
            opened.append(decryptor.update(sealed) + decryptor.finalize())
    return b"".join(opened)


def _scan_sqlite(
    connection: sqlite3.Connection, pages: Mapping[str, bytes], name: str, wanted: _Wanted
) -> list[Finding]:
    """Search the rows of a SQLite file, then its pages for what no row shows any more.

    SQLite leaves a deleted row's bytes in the file until it needs the room, so whoever copies a
    member's data folder may still read them, and so may whoever holds the key of a locked file.
    """
    findings = [
        finding
        for place, line in _rows_of(connection)
        for finding in _findings(name, place, wanted.in_line(line))
    ]
    in_rows = {finding.station for finding in findings}
    for file, content in pages.items():
        # Latin-1 gives every byte a character, so the numbers between binary bytes stay whole.
        in_pages = wanted.alone_in(content.decode("latin-1"))
        findings += _findings(name, f"a deleted row of {file}", in_pages - in_rows)
    return findings


def _rows_of(connection: sqlite3.Connection) -> Iterator[tuple[str, str]]:
    """Give each row of each table as one line of text, with its place.

    A latitude and a longitude in two columns therefore stand on one line. A cell that holds
    several lines, such as a kept record file, gives each of them apart, since its records differ.
    """
    connection.text_factory = lambda raw: raw.decode(errors="replace")
    query = "SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name"
    for (table,) in connection.execute(query).fetchall():
        # The table's name comes from the file's own schema.
        every_row = f"SELECT * FROM {quoted(table)}"  # noqa: S608  # nosec B608  # Quoted schema name.
        for number, row in enumerate(connection.execute(every_row), start=1):
            place = f"table {table}, row {number}"
            cells = [_text_of(value) for value in row]
            yield place, " ".join(cell for cell in cells if "\n" not in cell)
            for cell in cells:
                if "\n" in cell:
                    for line_place, line in _lines_of(cell.encode()):
                        yield f"{place}, {line_place}", line


def _text_of(value: object) -> str:
    return value.decode(errors="replace") if isinstance(value, bytes) else str(value)


def _key_of_folder(folder: Path) -> FileKey | None:
    """Ask the computer's secure store for a folder's key; None for a folder that is no core's.

    A waiting record file shows nothing without the key, so a scan without it could look clean.
    """
    if not (folder / IDENTITY_FILE).exists():
        return None
    key = kept_key(folder, ADAPTERS.secret_store())
    if key is None:
        message = "this computer's secure store holds no key for the files of this data folder"
        raise CannotScanError(message)
    return key


def _write_line(line: str) -> None:
    """Write one line of the report, with an escape for each letter that the output cannot hold.

    Many Windows computers write in the code page cp1252, which has no «→». A file's name with such
    a letter would end the command in a traceback, whose status is the one of a finding.
    """
    encoding = sys.stdout.encoding
    sys.stdout.write(f"{line}\n".encode(encoding, "backslashreplace").decode(encoding))


def main(arguments: Sequence[str] | None = None) -> int:
    """Scan the folder that the command names, and print each finding.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        0 when the scan found nothing, 1 when it found a position, and 2 when it could not scan.
    """
    parser = argparse.ArgumentParser(
        prog="python -m tools.coordinate_scan",
        description="Name each place in a folder that holds a station's exact position.",
    )
    parser.add_argument("folder", type=Path, help="the folder to scan")
    parser.add_argument("positions", type=Path, help="the JSON file of the exact positions")
    given = parser.parse_args(arguments)
    try:
        scan = scan_folder(
            given.folder, read_positions(given.positions), _key_of_folder(given.folder)
        )
    except (CannotScanError, SecretStoreError) as refusal:
        sys.stderr.write(f"{refusal}\n")
        return _NOT_SCANNED
    for finding in scan.findings:
        _write_line(str(finding))
    for file in scan.unread:
        _write_line(f"{file}: not read, so it may hold a position")
    counts = f"findings: {len(scan.findings)}, not read: {len(scan.unread)}, files: {scan.files}"
    _write_line(counts)
    return _FOUND if scan.findings else 0


if __name__ == "__main__":
    sys.exit(main())
