"""Tests of the scan of a folder for exact positions (QA-0, threat RF-4).

A scan that misses a position lets a release show where a camera stands, and a scan that prints
one shows it itself (D-355). Every station here is invented.
"""

import errno
import io
import json
import os
import sqlite3
import sys
import traceback
import zipfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.local_api.data_folder_lock import data_folder_unlocked, kept_key
from pacha.shared_kernel.own_lock import DataFolderId, FileKey, open_file, save_locked
from pacha.synchronisation.ports import SecretStoreError
from tests.support.closed_folders import refusing_to_list
from tests.support.secret_stores import FakeComputerKeyStore
from tools import coordinate_scan
from tools.coordinate_scan import (
    CannotScanError,
    Finding,
    ListedPosition,
    main,
    read_positions,
    scan_folder,
)

# An open station, whose form is -0.61, -78.3, and a protected one, whose form is -2.3, -77.9.
OPEN: Final = ListedPosition(name="ST22", latitude=-0.612345, longitude=-78.298765, protected=False)
PROTECTED: Final = ListedPosition(
    name="ST03", latitude=-2.317182, longitude=-77.883846, protected=True
)
STATIONS: Final = (OPEN, PROTECTED)
EXACT_LINE: Final = '{"latitude":-0.612345,"longitude":-78.298765}'
NUMBERS: Final = ("0.612345", "78.298765", "2.317182", "77.883846")
NAMED_BY_ITS_PLACE: Final = "ST22 at -0.612345 -78.298765"
"""The name that a person may give a file or a table, which a report shows as «ST22 at * *»."""
WITH_COMMAS: Final = NAMED_BY_ITS_PLACE.replace(".", ",")
"""The same name with decimal commas, as Spanish writes them. The scan does not find it."""

NORTH: Final = ListedPosition(name="ST30", latitude=0.612345, longitude=78.298765, protected=False)
"""A station whose coordinates carry no sign, so a digit before one would change it."""
AFTER_A_DAMAGED_BYTE: Final = b"7\xff0.612345"
"""The latitude of ST30 after a byte that is no text; without that byte, it would read 70.612345."""


def _found(folder: Path) -> list[tuple[str, str, str]]:
    findings = scan_folder(folder, STATIONS).findings
    return [(finding.file, finding.place, finding.station) for finding in findings]


@contextmanager
def _module_file(path: Path) -> Iterator[sqlite3.Connection]:
    """Open a SQLite file in WAL mode, as a module of the core keeps its own (D-1057)."""
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = wal")
        connection.execute(
            "CREATE TABLE station (code TEXT PRIMARY KEY, latitude REAL, longitude REAL)"
        )
        connection.commit()
        yield connection


def _delete_a_row(path: Path, content: str | bytes, *, live: str = "a live row") -> None:
    """Write a SQLite file that holds one live row and the bytes of a deleted one."""
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA secure_delete = off")
        connection.execute("CREATE TABLE station (position TEXT)")
        connection.executemany("INSERT INTO station VALUES (?)", [(live,), (content,)])
        connection.commit()
        connection.execute("DELETE FROM station WHERE rowid = 2")
        connection.commit()


def _coordinates_printed_by(refusal: CannotScanError) -> list[str]:
    """Name each coordinate in the refusal's traceback, which an uncaught refusal prints."""
    printed = "".join(traceback.format_exception(refusal))
    return [number for number in NUMBERS if number in printed]


@pytest.mark.parametrize(
    ("line", "station"),
    [
        ("-0.612345, -78.298765", "ST22"),
        ("-0.6124, -78.2989", "ST22"),
        ("-0.612, -78.30", "ST22"),
        ("-0.61, -78.30", None),
        ("-0.6190, -78.2900", None),
        ("-2.317182, -77.883846", "ST03"),
        ("-2.32, -77.88", "ST03"),
        ("-2.3, -77.9", None),
        ("-2.41, -77.85", None),
    ],
    ids=[
        "open-exact",
        "open-inside",
        "open-inside-on-one-axis",
        "open-at-its-form",
        "open-outside",
        "protected-exact",
        "protected-at-one-kilometre",
        "protected-at-its-form",
        "protected-outside",
    ],
)
def test_a_position_is_found_only_inside_the_generalised_distance(
    tmp_path: Path, line: str, station: str | None
) -> None:
    (tmp_path / "note.txt").write_text(line, encoding="utf-8")

    assert _found(tmp_path) == ([] if station is None else [("note.txt", "line 1", station)])


def test_a_line_names_each_station_that_it_shows(tmp_path: Path) -> None:
    neighbour = ListedPosition(name="ST23", latitude=-0.6121, longitude=-78.2981, protected=False)
    line = "-0.6121, -78.2981, -0.612345, -78.298765, -2.32, -77.88"
    (tmp_path / "note.txt").write_text(line, encoding="utf-8")

    findings = scan_folder(tmp_path, [*STATIONS, neighbour]).findings

    # ST22 and ST23 show by a number alone, and ST03 by a pair of numbers.
    assert [finding.station for finding in findings] == ["ST03", "ST22", "ST23"]


def test_a_record_file_names_its_path_and_its_line(tmp_path: Path) -> None:
    record_file = tmp_path / "records" / "2030-01-07" / "0001.jsonl"
    record_file.parent.mkdir(parents=True)
    # A record of many fields runs over hundreds of characters before its position, and Unicode's
    # line separator (U+2028) in a note ends no line of a record file.
    record = {"notes": "x" * 500 + "\u2028", "position": EXACT_LINE}
    body = json.dumps(record, ensure_ascii=False)
    record_file.write_text(f'{{"format":1}}\n{{"id":7}}\n{body}\n', encoding="utf-8")

    assert _found(tmp_path) == [("records/2030-01-07/0001.jsonl", "line 3", "ST22")]


def test_a_hidden_file_is_read_too(tmp_path: Path) -> None:
    (tmp_path / ".trash").mkdir()
    (tmp_path / ".trash" / ".held.jsonl").write_text(EXACT_LINE, encoding="utf-8")

    assert _found(tmp_path) == [(".trash/.held.jsonl", "line 1", "ST22")]


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        ("ST03 at -2.32 -77.88.txt", "ST03 at * *.txt"),
        ("ST03 at -2.32 -77.88/note.txt", "ST03 at * */note.txt"),
    ],
    ids=["the-files-name", "its-folders-name"],
)
def test_a_position_at_about_one_kilometre_in_a_path_is_found(
    tmp_path: Path, path: str, shown: str
) -> None:
    named = tmp_path / path
    named.parent.mkdir(exist_ok=True)
    named.write_text("a note", encoding="utf-8")

    assert _found(tmp_path) == [(shown, "its name", "ST03")]


def test_a_latitude_and_a_longitude_on_two_lines_are_both_found(tmp_path: Path) -> None:
    indented = json.dumps({"latitude": -2.317182, "longitude": -77.883846}, indent=1)
    (tmp_path / "place.json").write_text(indented, encoding="utf-8")

    assert _found(tmp_path) == [
        ("place.json", "line 2", "ST03"),
        ("place.json", "line 3", "ST03"),
    ]


def test_a_number_alone_is_found_from_its_third_decimal_on(tmp_path: Path) -> None:
    # -2.32 may be the latitude of any open station on that parallel; -2.317 repeats ST03's.
    # -78.298 cuts ST22's longitude after its third decimal, about 85 m from the station.
    log = "from -2.32\nfrom -2.317\nfrom -2.319\nto -78.298\n"
    (tmp_path / "core.log").write_text(log, encoding="utf-8")

    assert _found(tmp_path) == [("core.log", "line 2", "ST03"), ("core.log", "line 4", "ST22")]


def test_a_number_alone_with_two_decimals_may_belong_to_any_station(tmp_path: Path) -> None:
    near_the_parallel = ListedPosition(
        name="ST05", latitude=-2.3204, longitude=-77.883846, protected=True
    )
    (tmp_path / "core.log").write_text("from -2.32\nfrom -2.320\nfrom -2.3204\n", encoding="utf-8")

    findings = scan_folder(tmp_path, [near_the_parallel]).findings

    assert findings == (Finding("core.log", "line 3", "ST05"),)


def test_an_open_station_beside_a_protected_one_keeps_its_own_form(tmp_path: Path) -> None:
    neighbour = ListedPosition(name="ST04", latitude=-2.3214, longitude=-77.8831, protected=False)
    (tmp_path / "open.txt").write_text("-2.32, -77.88", encoding="utf-8")
    (tmp_path / "other.txt").write_text("-2.31, -77.89", encoding="utf-8")

    findings = scan_folder(tmp_path, [PROTECTED, neighbour]).findings

    assert findings == (Finding("other.txt", "line 1", "ST03"),)


def test_a_row_of_a_sqlite_file_names_its_table_even_before_the_checkpoint(tmp_path: Path) -> None:
    with _module_file(tmp_path / "field_register.sqlite3") as connection:
        connection.execute("INSERT INTO station VALUES ('ST01', -1.5, -78.5)")
        connection.execute("INSERT INTO station VALUES ('ST22', -0.612345, -78.298765)")
        connection.commit()

        # The rows lie in the file «-wal» alone, which SQLite reads with its owner.
        scan = scan_folder(tmp_path, STATIONS)

    assert scan.findings == (Finding("field_register.sqlite3", "table station, row 2", "ST22"),)
    assert not scan.unread


def test_every_table_of_a_sqlite_file_is_read(tmp_path: Path) -> None:
    # Only a row shows a position at about 1 km, since the search of the pages reads exact
    # coordinates alone, so no finding of the pages stands in for a table left out.
    with _module_file(tmp_path / "field_register.sqlite3") as connection:
        connection.execute("CREATE TABLE visit (place TEXT)")
        connection.execute("INSERT INTO station VALUES ('ST03', -2.32, -77.88)")
        connection.execute("INSERT INTO visit VALUES ('-2.32, -77.88')")
        connection.commit()

    assert _found(tmp_path) == [
        ("field_register.sqlite3", "table station, row 1", "ST03"),
        ("field_register.sqlite3", "table visit, row 1", "ST03"),
    ]


def test_two_numbers_of_two_rows_are_no_position(tmp_path: Path) -> None:
    # The file keeps both numbers as text, so its pages hold them near each other too.
    with _module_file(tmp_path / "field_register.sqlite3") as connection:
        connection.execute("INSERT INTO station (code) VALUES ('-2.32'), ('-77.88')")
        connection.commit()

    assert not _found(tmp_path)


def test_two_columns_without_a_sign_are_read_apart(tmp_path: Path) -> None:
    north = ListedPosition(name="ST31", latitude=2.317182, longitude=77.883846, protected=True)
    with _module_file(tmp_path / "field_register.sqlite3") as connection:
        connection.execute("INSERT INTO station VALUES ('ST31', 2.32, 77.88)")
        connection.commit()

    findings = scan_folder(tmp_path, [north]).findings

    assert findings == (Finding("field_register.sqlite3", "table station, row 1", "ST31"),)


@pytest.mark.parametrize(
    "insert",
    ["INSERT INTO station VALUES (CAST(? AS TEXT))", "INSERT INTO station VALUES (?)"],
    ids=["text", "bytes"],
)
def test_a_number_beside_a_damaged_byte_in_a_cell_stays_whole(tmp_path: Path, insert: str) -> None:
    with closing(sqlite3.connect(tmp_path / "register.sqlite3")) as connection:
        connection.execute("CREATE TABLE station (position TEXT)")
        connection.execute(insert, (AFTER_A_DAMAGED_BYTE,))
        connection.commit()

    findings = scan_folder(tmp_path, [NORTH]).findings

    assert findings == (Finding("register.sqlite3", "table station, row 1", "ST30"),)


def test_a_number_beside_a_damaged_byte_in_a_text_stays_whole(tmp_path: Path) -> None:
    (tmp_path / "damaged.log").write_bytes(AFTER_A_DAMAGED_BYTE)

    findings = scan_folder(tmp_path, [NORTH]).findings

    assert findings == (Finding("damaged.log", "line 1", "ST30"),)


def test_a_record_file_kept_in_a_cell_names_the_line(tmp_path: Path) -> None:
    # The first bytes identify a SQLite file, so a copy under any name is read row by row.
    with closing(sqlite3.connect(tmp_path / "held.copy")) as connection:
        connection.execute("CREATE TABLE held_file (number INTEGER, content BLOB)")
        content = f"-0.612345\n-78.5\n{EXACT_LINE}\n".encode()
        connection.execute("INSERT INTO held_file VALUES (1, ?)", (content,))
        connection.commit()

    assert _found(tmp_path) == [
        ("held.copy", "table held_file, row 1, line 1", "ST22"),
        ("held.copy", "table held_file, row 1, line 3", "ST22"),
    ]


def test_a_deleted_row_is_found_in_the_pages(tmp_path: Path) -> None:
    _delete_a_row(tmp_path / "register.sqlite3", EXACT_LINE)

    assert _found(tmp_path) == [("register.sqlite3", "a deleted row of register.sqlite3", "ST22")]


def test_a_deleted_row_is_found_beside_a_row_of_another_station(tmp_path: Path) -> None:
    _delete_a_row(tmp_path / "register.sqlite3", EXACT_LINE, live="-2.317182, -77.883846")

    assert _found(tmp_path) == [
        ("register.sqlite3", "table station, row 1", "ST03"),
        ("register.sqlite3", "a deleted row of register.sqlite3", "ST22"),
    ]


def test_a_number_between_the_other_bytes_of_a_deleted_row_stays_whole(tmp_path: Path) -> None:
    _delete_a_row(tmp_path / "register.sqlite3", AFTER_A_DAMAGED_BYTE)

    findings = scan_folder(tmp_path, [NORTH]).findings

    assert findings == (Finding("register.sqlite3", "a deleted row of register.sqlite3", "ST30"),)


def test_a_deleted_row_is_found_in_the_file_and_in_the_file_of_its_last_writes(
    tmp_path: Path,
) -> None:
    with _module_file(tmp_path / "register.sqlite3") as connection:
        connection.execute("PRAGMA secure_delete = off")
        connection.execute("INSERT INTO station VALUES (?, NULL, NULL)", (EXACT_LINE,))
        connection.commit()
        connection.execute("DELETE FROM station")
        connection.commit()
        # The checkpoint copies the pages into the file and leaves them in «-wal» too.
        connection.execute("PRAGMA wal_checkpoint(PASSIVE)")

        found = _found(tmp_path)

    assert found == [
        ("register.sqlite3", "a deleted row of register.sqlite3", "ST22"),
        ("register.sqlite3", "a deleted row of register.sqlite3-wal", "ST22"),
    ]


def test_a_weekly_bundle_names_its_member(tmp_path: Path) -> None:
    # The content identifies a ZIP, so a copy under any name is read member by member.
    with zipfile.ZipFile(tmp_path / "2030-W02.copy", "w") as bundle:
        bundle.writestr("0001.jsonl", '{"format":1}\n')
        bundle.writestr("0002.jsonl", f'{{"format":1}}\n{EXACT_LINE}\n')

    assert _found(tmp_path) == [("2030-W02.copy > 0002.jsonl", "line 2", "ST22")]


@pytest.mark.parametrize(
    ("method", "mark", "offset", "damage"),
    [
        (zipfile.ZIP_STORED, b"0001.jsonl", 10, b"A"),
        (zipfile.ZIP_DEFLATED, b"0001.jsonl", 10, b"\xff"),
        (zipfile.ZIP_BZIP2, b"0001.jsonl", 10, b"\xff"),
        (zipfile.ZIP_LZMA, b"0001.jsonl", 14, b"\xff"),
        (zipfile.ZIP_STORED, b"PK\x01\x02", 8, b"\x01"),
    ],
    ids=["wrong-checksum", "damaged-deflate", "damaged-bzip2", "damaged-lzma", "password"],
)
def test_the_scan_goes_on_after_a_member_that_it_cannot_read(
    tmp_path: Path, method: int, mark: bytes, offset: int, damage: bytes
) -> None:
    path = tmp_path / "2030-W02.zip"
    with zipfile.ZipFile(path, "w", method) as bundle:
        bundle.writestr("0001.jsonl", "a line of a record file")
        bundle.writestr("0002.jsonl", EXACT_LINE)
    # The content of a member follows its name, and the ninth byte of its entry in the ZIP's
    # directory says whether a password protects it.
    content = path.read_bytes()
    at = content.index(mark) + offset
    path.write_bytes(content[:at] + damage + content[at + len(damage) :])

    scan = scan_folder(tmp_path, STATIONS)

    assert scan.unread == ("2030-W02.zip > 0001.jsonl",)
    assert scan.findings == (Finding("2030-W02.zip > 0002.jsonl", "line 1", "ST22"),)


def test_a_file_that_the_scan_cannot_read_is_listed(tmp_path: Path) -> None:
    (tmp_path / "IMG_0001.JPG").write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF")
    (tmp_path / "damaged.log").write_bytes(b"\xff start\n")
    bundle_path = tmp_path / "week.zip"
    with zipfile.ZipFile(bundle_path, "w") as bundle:
        bundle.writestr("0001.jsonl", "a line of a record file")
    whole = bundle_path.read_bytes()
    bundle_path.write_bytes(whole.replace(b"PK\x01\x02", b"PK\x01\x03"))

    scan = scan_folder(tmp_path, STATIONS)

    assert scan.unread == ("IMG_0001.JPG", "week.zip")
    assert scan.files == 3


def test_a_file_named_like_one_of_sqlites_own_is_left_out_only_beside_its_sqlite_file(
    tmp_path: Path,
) -> None:
    # The first bytes of a write-ahead file, whose SQLite file is gone.
    (tmp_path / "lost.sqlite3-wal").write_bytes(b"\x37\x7f\x06\x82\x00\x2d\xe2\x18")
    (tmp_path / "notes").write_text("a note", encoding="utf-8")
    for name in ("notes-wal", "-wal"):
        (tmp_path / name).write_text(EXACT_LINE, encoding="utf-8")

    scan = scan_folder(tmp_path, STATIONS)

    assert scan.unread == ("lost.sqlite3-wal",)
    assert [finding.file for finding in scan.findings] == ["-wal", "notes-wal"]


def test_a_link_to_a_file_is_read_and_a_link_to_a_folder_is_listed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "0001.jsonl").write_text(EXACT_LINE, encoding="utf-8")
    folder = tmp_path / "shared"
    folder.mkdir()
    (folder / "0001.jsonl").symlink_to(outside / "0001.jsonl")
    (folder / "gone.jsonl").symlink_to(outside / "gone.jsonl")
    (folder / "records").symlink_to(outside, target_is_directory=True)

    scan = scan_folder(folder, STATIONS)

    assert scan.findings == (Finding("0001.jsonl", "line 1", "ST22"),)
    assert scan.unread == ("gone.jsonl", "records")
    assert scan.files == 3


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps no device in a folder")
def test_a_file_that_may_never_end_is_listed_and_not_opened(tmp_path: Path) -> None:
    # A scan that opened a pipe would wait without end and hang this test. The null device stands
    # for the pipe: it is no plain file either, and a scan that opened it would leave it unlisted.
    (tmp_path / "pipe").symlink_to(os.devnull)

    assert scan_folder(tmp_path, STATIONS).unread == ("pipe",)


def test_the_report_never_holds_a_coordinate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "shared"
    folder.mkdir()
    (folder / f"{NAMED_BY_ITS_PLACE}.JPG").write_bytes(b"\xff\xd8\x00")
    (folder / f"{WITH_COMMAS}.JPG").write_bytes(b"\xff\xd8\x00")
    (folder / f"{NAMED_BY_ITS_PLACE}.txt").write_text(EXACT_LINE, encoding="utf-8")
    with _module_file(folder / "register.sqlite3") as connection:
        connection.execute("INSERT INTO station VALUES ('ST03', -2.317182, -77.883846)")
        connection.execute("INSERT INTO station VALUES (?, NULL, NULL)", (EXACT_LINE,))
        connection.execute(f'ALTER TABLE station RENAME TO "{NAMED_BY_ITS_PLACE}"')
        connection.commit()

    status = main([str(folder), str(_positions_file(tmp_path))])

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out.splitlines() == [
        "ST22 at * *.JPG, its name: closer to ST22 than its generalised form",
        "ST22 at * *.txt, its name: closer to ST22 than its generalised form",
        "ST22 at * *.txt, line 1: closer to ST22 than its generalised form",
        "register.sqlite3, table ST22 at * *, row 1: closer to ST03 than its generalised form",
        "register.sqlite3, table ST22 at * *, row 2: closer to ST22 than its generalised form",
        "ST22 at * *.JPG: not read, so it may hold a position",
        "ST22 at * *.JPG: not read, so it may hold a position",
        "findings: 5, not read: 2, files: 4",
    ]
    assert not printed.err


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        ("ST22 at -0,612345 -78,298765.JPG", "ST22 at * *.JPG"),
        ("ST22,0.612345,78.298765.JPG", "ST*.JPG"),
        ("ST22_-.612345_.298765.JPG", "ST22_*_*.JPG"),
        ("ST22 at -6.1e-05.JPG", "ST22 at *.JPG"),
        ("N0.612345E78.298765.JPG", "N**.JPG"),
        ("ST22 at -,612345° S.JPG", "ST22 at * S.JPG"),
        ("ST22,04,0°36 S.JPG", "ST* S.JPG"),
        ("ST22 at 0°36'44,4\"S 78°17'56.3\"W.JPG", "ST22 at *S *W.JPG"),
        ("ST22 at 0 ° 36 ' 44 '' S.JPG", "ST22 at * S.JPG"),
        ("0\u00ba36\u201944\u201d 78\u00ba17\u201956\u201d.JPG", "*.JPG"),
        ("ST22 at 0\u02da36\u203244\u2033S.JPG", "ST22 at *S.JPG"),
        ("0°36\u00b444\u00b4\u00b4S 78°17\u00b456\u00b4\u00b4O.JPG", "*S *O.JPG"),
        ("0°36'44'' 78°17'56''.JPG", "*.JPG"),
        ("table 0°36'44'', row 1", "table *, row 1"),
        ("0°36'44''/78°17'56''\\note.txt", "*/*\\note.txt"),
        ("2030-01-07 04270139.JPG", "2030-01-07 04270139.JPG"),
        ("register.7z", "register.7z"),
    ],
    ids=[
        "decimal-commas",
        "commas-between-the-numbers",
        "no-zero-before-the-point",
        "an-exponent",
        "an-e-of-east-between-the-numbers",
        "degrees-with-no-zero",
        "degrees-after-commas",
        "degrees-minutes-seconds",
        "spaces-between",
        "ordinal-sign-and-curly-marks",
        "ring-and-primes",
        "acute-accents",
        "no-letter-between-the-two",
        "a-comma-after-it",
        "folders-of-both-systems",
        "a-date-and-a-file-number",
        "an-extension-that-starts-with-a-digit",
    ],
)
def test_each_form_in_which_a_person_writes_a_coordinate_is_masked(
    written: str, shown: str
) -> None:
    # A refusal takes any text, and Windows refuses a file whose name holds a quotation mark.
    assert str(CannotScanError(written)) == shown


@given(
    first=st.sampled_from(["0.612345", "0,612345", "-.612345", "0°36'44''"]),
    between=st.text(alphabet="NSEWOe .,;-_/", max_size=2),
    second=st.sampled_from(["78.298765", "-78,298765", "78°17'56''"]),
)
# The mask reads «E78» as an exponent, so the degree sign after it stands alone. A hundred draws can
# miss this name.
@example(first="0.612345", between="E", second="78°17'56''")
def test_no_digit_of_two_coordinates_shows_whatever_joins_them(
    first: str, between: str, second: str
) -> None:
    shown = str(CannotScanError(f"{first}{between}{second}"))

    assert not any(character.isdigit() for character in shown)


def test_two_stations_whose_names_the_mask_makes_alike_keep_their_numbers(tmp_path: Path) -> None:
    # The pages hold a live row too. A scan that named the station differently in its row and in
    # the pages would report a deleted row that does not exist.
    with _module_file(tmp_path / "register.sqlite3") as connection:
        connection.execute("INSERT INTO station (code) VALUES (?)", (EXACT_LINE,))
        connection.execute("INSERT INTO station (code) VALUES ('-2.317182, -77.883846')")
        connection.commit()
    # A station's number is its place in the positions file, which follows no order of names. ST30
    # counts too, though the mask leaves its name whole.
    stations = [
        NORTH,
        OPEN.model_copy(update={"name": "Km 4.5"}),
        PROTECTED.model_copy(update={"name": "Km 3.5"}),
    ]

    findings = scan_folder(tmp_path, stations).findings

    assert findings == (
        Finding(
            "register.sqlite3", "table station, row 1", "Km * (number 2 in the positions file)"
        ),
        Finding(
            "register.sqlite3", "table station, row 2", "Km * (number 3 in the positions file)"
        ),
    )


def test_a_name_that_the_output_cannot_hold_is_written_with_an_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "shared"
    folder.mkdir()
    (folder / "ST22 → ST23.JPG").write_bytes(b"\xff\xd8\x00")
    (folder / "ST22 → ST23.txt").write_text(EXACT_LINE, encoding="utf-8")
    positions = _positions_file(tmp_path)
    printed = io.BytesIO()
    # cp1252 is the code page of many Windows computers, and it holds no arrow.
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(printed, "cp1252", write_through=True))

    status = main([str(folder), str(positions)])

    assert status == 1
    assert printed.getvalue().decode("cp1252").splitlines() == [
        r"ST22 \u2192 ST23.txt, line 1: closer to ST22 than its generalised form",
        r"ST22 \u2192 ST23.JPG: not read, so it may hold a position",
        "findings: 1, not read: 1, files: 2",
    ]


def _positions_file(folder: Path) -> Path:
    path = folder / "positions.json"
    listed = [json.loads(station.model_dump_json()) for station in STATIONS]
    path.write_text(json.dumps(listed), encoding="utf-8")
    return path


def test_a_folder_without_findings_passes_and_lists_what_was_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "shared"
    folder.mkdir()
    (folder / "photo.jpg").write_bytes(b"\xff\xd8\x00")

    assert main([str(folder), str(_positions_file(tmp_path))]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "photo.jpg: not read, so it may hold a position",
        "findings: 0, not read: 1, files: 1",
    ]


@pytest.mark.parametrize(
    ("folder", "refusal"),
    [("shared", "shared holds no file to scan"), ("shraed", "shraed cannot be listed")],
    ids=["an-empty-folder", "a-folder-that-does-not-exist"],
)
def test_a_folder_without_files_is_no_clean_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str, refusal: str
) -> None:
    (tmp_path / "shared").mkdir()

    status = main([str(tmp_path / folder), str(_positions_file(tmp_path))])

    assert status == 2
    assert refusal in capsys.readouterr().err


def test_a_folder_that_cannot_be_listed_stops_the_scan(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("a note", encoding="utf-8")
    closed = tmp_path / NAMED_BY_ITS_PLACE
    closed.mkdir()

    with (
        refusing_to_list(closed),
        pytest.raises(CannotScanError, match=r"ST22 at \* \* cannot be listed") as refused,
    ):
        scan_folder(tmp_path, STATIONS)

    assert not _coordinates_printed_by(refused.value)


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows opens a file whose folder refuses the account"
)
def test_a_folder_that_lists_its_files_and_does_not_open_them_stops_the_scan(
    tmp_path: Path,
) -> None:
    closed = tmp_path / "records"
    closed.mkdir()
    (closed / f"{NAMED_BY_ITS_PLACE}.txt").write_text(EXACT_LINE, encoding="utf-8")
    closed.chmod(0o400)
    try:
        with pytest.raises(CannotScanError, match=r"ST22 at \* \*\.txt cannot be read") as refused:
            scan_folder(tmp_path, STATIONS)
    finally:
        closed.chmod(0o700)

    assert not _coordinates_printed_by(refused.value)


def test_a_sqlite_file_that_does_not_open_stops_the_scan(tmp_path: Path) -> None:
    damaged = tmp_path / f"{NAMED_BY_ITS_PLACE}.sqlite3"
    with closing(sqlite3.connect(damaged)) as connection:
        connection.execute(f'CREATE TABLE "{NAMED_BY_ITS_PLACE}" (code TEXT)')
        connection.execute("PRAGMA writable_schema = on")
        connection.execute("UPDATE sqlite_schema SET sql = 'CREATE TABLE'")
        connection.commit()

    # SQLite's own error names the table, so the refusal masks that name and hides the error.
    refusal = r"SQLite cannot read ST22 at \* \*\.sqlite3: malformed .*ST22 at \* \*"
    with pytest.raises(CannotScanError, match=refusal) as refused:
        scan_folder(tmp_path, STATIONS)

    assert not _coordinates_printed_by(refused.value)


def test_a_file_that_the_system_refuses_stops_the_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / f"{NAMED_BY_ITS_PLACE}.log").write_text("a line", encoding="utf-8")

    def refuse(path: Path, *_: object, **__: object) -> None:
        raise PermissionError(errno.EACCES, "Permission denied", str(path))

    monkeypatch.setattr(Path, "open", refuse)

    refusal = r"ST22 at \* \*\.log cannot be read: Permission denied"
    with pytest.raises(CannotScanError, match=refusal) as refused:
        scan_folder(tmp_path, STATIONS)

    assert not _coordinates_printed_by(refused.value)


@pytest.mark.parametrize(
    ("positions", "refusal"),
    [
        ([], "no position to look for"),
        (
            [
                OPEN,
                ListedPosition(name="ST09", latitude=-0.61, longitude=-78.3, protected=False),
                PROTECTED,
            ],
            "ST09 equals a generalised form",
        ),
    ],
    ids=["no-station", "a-station-on-its-own-form"],
)
def test_the_scan_refuses_positions_that_it_could_never_find(
    tmp_path: Path, positions: list[ListedPosition], refusal: str
) -> None:
    (tmp_path / "note.txt").write_text("-0.61, -78.3", encoding="utf-8")

    with pytest.raises(CannotScanError, match=refusal):
        scan_folder(tmp_path, positions)


@pytest.mark.parametrize(
    ("content", "wrong"),
    [
        ('[{"name":"ST22","latitude":-0.612345,"longitude":-78.298765}]', "0.protected: missing"),
        (
            '[{"name":"ST22","latitude":"-0.612345","longitude":-78.298765,"protected":true}]',
            "0.latitude: float_type",
        ),
        (
            '[{"name":"ST22","latitude":-0.612345,"longitude":-78.3,"protected":true,"at":1}]',
            "0.at: extra_forbidden",
        ),
        ("[-0.612345", "the file: json_invalid"),
    ],
    ids=["protection-not-said", "a-text-for-a-number", "an-unknown-key", "no-json"],
)
def test_a_wrong_positions_file_is_refused_without_its_values(
    tmp_path: Path, content: str, wrong: str
) -> None:
    path = tmp_path / "positions.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(CannotScanError) as refused:
        read_positions(path)

    assert str(refused.value) == f"{path} is no list of positions: {wrong}"
    assert not _coordinates_printed_by(refused.value)


def test_a_missing_positions_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(CannotScanError, match=r"ST22 at \* \*\.json cannot be read") as refused:
        read_positions(tmp_path / f"{NAMED_BY_ITS_PLACE}.json")

    assert not _coordinates_printed_by(refused.value)


# Files under PACHA's own lock (D-880) ---------------------------------------------------------


@pytest.fixture
def secure_store(monkeypatch: pytest.MonkeyPatch) -> FakeComputerKeyStore:
    """Give the scan a fake of this computer's secure store."""
    store = FakeComputerKeyStore()
    monkeypatch.setattr(coordinate_scan, "ADAPTERS", SimpleNamespace(secret_store=lambda: store))
    return store


@pytest.fixture
def data_folder(tmp_path: Path, secure_store: FakeComputerKeyStore) -> Iterator[Path]:
    """Give a core's data folder, whose key the secure store keeps."""
    folder = tmp_path / "pacha-data"
    folder.mkdir()
    with data_folder_unlocked(folder, secure_store):
        yield folder


@pytest.fixture
def key(data_folder: Path, secure_store: FakeComputerKeyStore) -> FileKey:
    kept = kept_key(data_folder, secure_store)
    assert kept is not None
    return kept


@contextmanager
def _locked_file(path: Path) -> Iterator[sqlite3.Connection]:
    """Open a locked file in WAL mode, with a row of a protected station that was deleted."""
    with closing(open_file(path)) as connection:
        connection.execute("PRAGMA journal_mode = wal")
        connection.execute("PRAGMA secure_delete = off")
        connection.execute("CREATE TABLE station (position TEXT)")
        connection.executemany(
            "INSERT INTO station VALUES (?)", [(EXACT_LINE,), ("-2.317182, -77.883846",)]
        )
        connection.commit()
        connection.execute("DELETE FROM station WHERE rowid = 2")
        connection.commit()
        yield connection


def test_a_locked_file_shows_its_rows_and_its_deleted_rows_to_the_holder_of_the_key(
    data_folder: Path, key: FileKey
) -> None:
    with _locked_file(data_folder / "register.sqlite3") as connection:
        # The checkpoint copies the pages into the file and leaves them in «-wal» too.
        connection.execute("PRAGMA wal_checkpoint(PASSIVE)")

        scan = scan_folder(data_folder, STATIONS, key)

    assert [(finding.place, finding.station) for finding in scan.findings] == [
        ("table station, row 1", "ST22"),
        ("a deleted row of register.sqlite3", "ST03"),
        ("a deleted row of register.sqlite3-wal", "ST03"),
    ]
    assert not scan.unread


def test_a_locked_file_is_listed_as_unread_without_its_key(data_folder: Path) -> None:
    with _locked_file(data_folder / "register.sqlite3"):
        for key in (None, FileKey.random()):
            scan = scan_folder(data_folder, STATIONS, key)

            assert scan.unread == ("register.sqlite3",)
            assert not scan.findings


def test_a_record_file_that_waits_to_go_up_is_read_with_the_key(
    data_folder: Path, key: FileKey
) -> None:
    save_locked(data_folder / "0001.jsonl", f"{{}}\n{EXACT_LINE}\n".encode())
    (data_folder / "notes.txt").write_text(EXACT_LINE, encoding="utf-8")

    found = scan_folder(data_folder, STATIONS, key).findings

    assert [(finding.file, finding.place) for finding in found] == [
        ("0001.jsonl", "line 2"),
        ("notes.txt", "line 1"),
    ]


def test_the_command_takes_the_key_of_a_data_folder_from_the_secure_store(
    data_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with _locked_file(data_folder / "register.sqlite3"):
        status = main([str(data_folder), str(_positions_file(data_folder.parent))])

    assert status == 1
    assert "table station, row 1" in capsys.readouterr().out


def test_the_command_stops_when_the_store_holds_no_key_for_the_data_folder(
    data_folder: Path, secure_store: FakeComputerKeyStore, capsys: pytest.CaptureFixture[str]
) -> None:
    secure_store.folder_keys.clear()

    status = main([str(data_folder), str(_positions_file(data_folder.parent))])

    assert status == 2
    assert "holds no key" in capsys.readouterr().err


def test_the_command_stops_when_the_secure_store_does_not_answer(
    data_folder: Path,
    secure_store: FakeComputerKeyStore,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(folder: DataFolderId) -> None:
        message = f"the secure store refused to give the key of data folder {folder}"
        raise SecretStoreError(message)

    monkeypatch.setattr(secure_store, "folder_key_of", refuse)

    status = main([str(data_folder), str(_positions_file(data_folder.parent))])

    assert status == 2
    assert "the secure store refused" in capsys.readouterr().err
