"""How the register shows an Epicollect import before the coordinator confirms it.

The import's queries read the Epicollect project, or a file exported from it, beside the
register's own file, and they change neither (UC-13 V6, V8, V14, V15, E8, E10). The rules here
shape their results: which questions of the form differ from the saved mapping, why a register
file cannot be read, at which station an entry's name and GPS reading place it, how the
register's spellings of one card group into that card, and which of a visit's answers Epicollect
changed. Each function takes plain values and returns plain values,
except the two that read the register file whose problem they name.
"""

import csv
import dataclasses
import datetime as dt
import enum
import io
import json
import math
import re
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Final, Protocol

from pacha.field_register.imports import PLAN_NAMESPACE
from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import ChangedQuestion, FormQuestion, Position
from pacha.shared_kernel.enumerations import QuestionChange, RegisterFileProblem
from pacha.shared_kernel.identifiers import CameraId, StationId, VisitId

EXPORT_SUFFIXES: Final = frozenset({".csv", ".json"})
"""The files that the import reads: an export of the Epicollect project in CSV or JSON (D-676)."""

EXCEL_SUFFIXES: Final = frozenset({".xlsx", ".xlsm", ".xls", ".ods"})
"""The spreadsheet files that version 1 leaves unread, since each organisation lays out its
matrix its own way (D-676)."""


class StationPoint(Protocol):
    """A station that an entry may join: a listed one, or one that the import proposes."""

    @property
    def id(self) -> StationId:
        """The station's identifier."""

    @property
    def code(self) -> str:
        """The name that the team types for the station."""

    @property
    def position(self) -> Position | None:
        """The point that a reading is measured from; None when no reading gave one."""


@dataclasses.dataclass(frozen=True, kw_only=True)
class StationJoinLimits:
    """The two distances within which an entry's GPS reading joins a station of PACHA's list.

    Both are settings of the organisation: Organisation.station_join_metres_with_name and
    station_join_metres_any_name of Synchronisation and membership (UC-13 V9.2, D-620).

    Attributes:
        with_name_metres: The reach of a station whose code the entry types, such as 100.0.
        any_name_metres: The reach of any station, whatever name the entry types, such as 30.0.
    """

    with_name_metres: float
    any_name_metres: float


STATION_JOIN_DEFAULTS: Final = StationJoinLimits(with_name_metres=100.0, any_name_metres=30.0)
"""The organisation's default limits, which the preview applies because no view gives the
register the organisation's own settings yet (point QFR4-2)."""


@dataclasses.dataclass(frozen=True, kw_only=True)
class StationJoin:
    """Where an entry's typed name and GPS reading place it.

    Attributes:
        station: The station that the entry joins; None when PACHA proposes a new one.
        far_from: The nearest station of the entry's typed name, when its point lies beyond the
            reach of a matching name; the proposed new station is then a doubt (UC-13 V9.2).
    """

    station: StationId | None
    far_from: StationPoint | None = None


def name_key(typed: str) -> str:
    """Give the form under which two spellings of a station name compare (UC-13 V9.2, D-620).

    The team types one station in several ways, so case and extra spaces do not tell names apart.

    Example:
        «RIO  CLARO» and «Rio Claro» both give «rio claro».
    """
    return " ".join(typed.split()).casefold()


def place_at_station(
    label: str,
    reading: Position | None,
    stations: Sequence["StationPoint"],
    limits: StationJoinLimits,
) -> StationJoin:
    """Place an entry at a station by its typed name and its GPS reading together (UC-13 V9.2).

    The entry joins the nearest station whose name it types, as ``name_key`` compares names,
    when its reading lies within limits.with_name_metres or when either point is missing.
    Otherwise it joins the nearest station within limits.any_name_metres, whatever the name.
    Otherwise PACHA proposes a new station, with a doubt when the name matched (D-620, D-652).

    Args:
        label: The station name typed in the entry.
        reading: The entry's GPS reading; None when the phone recorded none.
        stations: The stations of PACHA's list.
        limits: The organisation's two limits.

    Returns:
        The station that the entry joins, or a proposed new station.

    Example:
        With the defaults, «ST41» typed 60 m from ST41 joins it, «ST4l» typed 20 m from it
        joins it too, and «ST41» typed 400 m away proposes a new station with a doubt.
    """
    wanted = name_key(label)
    # Two stations may share a name, such as one proposed far from the first, so the entry reads
    # the nearest of them. A station whose distance is unknown comes after every measured one.
    named = min(
        (s for s in stations if name_key(s.code) == wanted),
        key=lambda s: (
            math.inf if s.position is None or reading is None else _metres(s.position, reading),
            s.code,
        ),
        default=None,
    )
    if named is not None:
        if named.position is None or reading is None:
            return StationJoin(station=named.id)
        if _metres(named.position, reading) <= limits.with_name_metres:
            return StationJoin(station=named.id)
    if reading is not None:
        near = sorted(
            (_metres(s.position, reading), s.code, s.id) for s in stations if s.position is not None
        )
        if near and near[0][0] <= limits.any_name_metres:
            return StationJoin(station=near[0][2])
    return StationJoin(station=None, far_from=named)


def _metres(first: Position, second: Position) -> float:
    return distance_km(first, second) * 1000


ENTRY_KEY: Final = "ec5_uuid"
"""The column, or the key, that names each entry in every Epicollect5 export."""

# A spreadsheet in the Office Open or OpenDocument form is a ZIP archive, and the older Excel
# form is an OLE compound file; both signatures name a matrix even under another suffix.
_ZIP: Final = b"PK\x03\x04"
_OLE: Final = bytes.fromhex("d0cf11e0a1b11ae1")

# Epicollect5 names each column of an export by the question's position and title, such as
# «14_Observaciones», so the position shows a question whose title the form changed.
_POSITION: Final = re.compile(r"(\d+)_")


def planned_visit_id(entry: str) -> VisitId:
    """Give the identifier under which the preview shows the visit that an entry would create.

    Args:
        entry: The entry's Epicollect identifier.

    Returns:
        A UUID named by the entry, so two previews of one entry show one visit.
    """
    return VisitId(uuid.uuid5(PLAN_NAMESPACE, f"visit|{entry}"))


def planned_camera_id(label: str) -> CameraId:
    """Give the identifier under which the preview shows a camera that PACHA does not know yet.

    Args:
        label: The camera's label as the register writes it.

    Returns:
        A UUID named by the label; confirm_import gives the new camera its own identifier.
    """
    return CameraId(uuid.uuid5(PLAN_NAMESPACE, f"camera|{label}"))


def compare_questions(
    questions: Sequence[FormQuestion], mapped: Collection[str]
) -> list[ChangedQuestion]:
    """List the questions of the form or file that differ from the saved mapping (UC-13 E8.1).

    A question that the mapping lacks is New, and a mapped question that the form lacks is
    Missing. When the form holds an unmapped question at the position of a missing mapped one,
    the title changed, and the pair is one Renamed question under its new title.

    Args:
        questions: The questions of the connected form or of the exported file.
        mapped: The titles of the saved mapping's questions.

    Returns:
        The form's changed questions by position, then the missing ones by title.

    Example:
        With «3_Accion» mapped, a form that asks «3_Accion_realizada» and «14_Observaciones»
        gives «3_Accion_realizada» Renamed and «14_Observaciones» New.
    """
    titles = {question.title for question in questions}
    missing = sorted(set(mapped) - titles)
    at_position = {position: title for title in missing if (position := _position_of(title))}
    renamed: set[str] = set()
    changed: list[ChangedQuestion] = []
    for question in sorted(questions, key=lambda q: (q.position, q.title)):
        if question.title in mapped:
            continue
        earlier = at_position.get(question.position)
        if earlier is not None and earlier not in renamed:
            renamed.add(earlier)
            changed.append(ChangedQuestion(question=question.title, change=QuestionChange.RENAMED))
        else:
            changed.append(ChangedQuestion(question=question.title, change=QuestionChange.NEW))
    changed += [
        ChangedQuestion(question=title, change=QuestionChange.MISSING)
        for title in missing
        if title not in renamed
    ]
    return changed


def _position_of(title: str) -> int | None:
    """Give the position that an export's column title starts with, such as 14; None without."""
    found = _POSITION.match(title)
    return None if found is None else int(found[1])


def file_problem(register_file: Path) -> RegisterFileProblem:
    """Say why the import cannot read a register file (UC-13 E10.1).

    Args:
        register_file: The file that the coordinator gave.

    Returns:
        ExcelMatrix for a spreadsheet, Damaged for a CSV or JSON file whose text cannot be read,
        and NotAnEpicollectExport for any other file.
    """
    head = _head_of(register_file)
    if register_file.suffix.lower() in EXCEL_SUFFIXES or head.startswith((_ZIP, _OLE)):
        return RegisterFileProblem.EXCEL_MATRIX
    if register_file.suffix.lower() in EXPORT_SUFFIXES and export_rows(register_file) is None:
        return RegisterFileProblem.DAMAGED
    return RegisterFileProblem.NOT_AN_EPICOLLECT_EXPORT


def is_readable_export(register_file: Path) -> bool:
    """Tell whether a file is an export of an Epicollect project in CSV or JSON (P3, D-676).

    Args:
        register_file: The file that the coordinator gave.

    Returns:
        True when the file's text parses and each of its rows names its entry.
    """
    rows = export_rows(register_file)
    return rows is not None and all(ENTRY_KEY in row for row in rows)


def _text_of(register_file: Path) -> str | None:
    """Give the text of a CSV or JSON file; None for another file or text that is no UTF-8."""
    if register_file.suffix.lower() not in EXPORT_SUFFIXES:
        return None
    try:
        return register_file.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _head_of(register_file: Path) -> bytes:
    """Give the first bytes of a file; none for a file that cannot be opened."""
    try:
        with register_file.open("rb") as opened:
            return opened.read(len(_OLE))
    except OSError:
        return b""


def export_rows(register_file: Path) -> list[Mapping[str, object]] | None:
    """Read the rows of an export of the project in CSV or JSON (D-676).

    Args:
        register_file: The file that the coordinator gave.

    Returns:
        Each row by column, or None when the text does not parse as CSV or JSON.
    """
    text = _text_of(register_file)
    if text is None:
        return None
    if register_file.suffix.lower() == ".csv":
        try:
            return list(csv.DictReader(io.StringIO(text, newline="")))
        except csv.Error:
            return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    # Epicollect5 wraps the entries of a JSON export in «data»; a bare list holds them too.
    found = parsed.get("data") if isinstance(parsed, dict) else parsed
    if not isinstance(found, list) or not all(isinstance(row, dict) for row in found):
        return None
    return found


@dataclasses.dataclass(frozen=True)
class CardLists:
    """The register's cards and their other spellings, for the form's search questions.

    Attributes:
        cards: One spelling for each card, sorted.
        other_spellings: Every other spelling that the register used for a card, sorted.
    """

    cards: tuple[str, ...]
    other_spellings: tuple[str, ...]


def card_lists(spellings: Iterable[str]) -> CardLists:
    """Group the register's spellings of its cards into one card each (UC-13 V15.1, D-657).

    Two spellings name one card when they agree after case, spaces, hyphens, underscores and the
    zeros that lead a number are set aside. The card keeps the shortest spelling, the first in
    alphabetical order among equals, and the others go to the list that the coordinator checks.

    Args:
        spellings: The card identifiers as the register holds them.

    Returns:
        The cards and the other spellings.

    Example:
        «CAM12_R1», «cam-012_r1» and «CAM 12 R1» give the card «CAM12_R1» and two other
        spellings.
    """
    groups: dict[str, list[str]] = {}
    for spelling in set(spellings):
        groups.setdefault(card_key(spelling), []).append(spelling)
    cards: list[str] = []
    others: list[str] = []
    for group in groups.values():
        first, *rest = sorted(group, key=lambda s: (len(s), s))
        cards.append(first)
        others += rest
    return CardLists(cards=tuple(sorted(cards)), other_spellings=tuple(sorted(others)))


def card_key(spelling: str) -> str:
    """Give the key under which two spellings of one card agree, such as CAM12R1."""
    plain = re.sub(r"[\s_-]+", "", spelling.upper())
    return re.sub(r"\d+", lambda number: str(int(number[0])), plain)


def answer_text(value: object) -> str:
    """Write an answer as the visit shows it beside the form's: a time in ISO form, yes or no.

    Args:
        value: The answer as PACHA or Epicollect holds it; None for a question left empty.

    Returns:
        The text; an empty text for an empty answer.
    """
    match value:
        case None:
            return ""
        case bool():
            return "yes" if value else "no"
        case dt.datetime():
            # Two clocks write one instant alike, so PACHA's time and the form's compare.
            return value.astimezone(dt.UTC).isoformat()
        case enum.Enum():
            return str(value.value)
        case _:
            return str(value)
