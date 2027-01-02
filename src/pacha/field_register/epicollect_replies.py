"""How the register reads Epicollect5's replies and export files into its own values (D-363).

Epicollect5 names each answer of an entry by the question's position and words, such as
«14_Observaciones», and the saved mapping says which of those questions fills each answer that
a visit keeps (D-650, UC-13 V8.3). The functions here turn a reply of Epicollect5's interface, or
a row of a file exported from the project (D-676), into the register's ``Entry`` and
``FormQuestion`` values. They take plain values and return plain values, so the adapter keeps
the calls, the waits and the retries apart from this mapping (C15 of D-1066).

The answers come as the organisation's form words them, and PACHA reads only the standard
answers; free text stays as written, for viewing only (D-650).
"""

import datetime as dt
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from pacha.field_register.domain import (
    CarcassAnswer,
    Entry,
    WrittenAnswer,
    read_camera_label,
)
from pacha.shared_kernel.dtos import FormQuestion, Position
from pacha.shared_kernel.enumerations import VisitAction, VisitAnswerKind

type Answers = Mapping[str, JsonValue]
"""One entry's answers by key, as Epicollect5's interface gives them."""

type SavedMapping = Sequence[tuple[str, VisitAnswerKind]]
"""The saved mapping: each mapped question's key with the answer it fills (UC-13 V8.3)."""

KEY_LENGTH: Final = 20
"""The characters that Epicollect5 keeps of a question's key, position included."""

# Epicollect5 adds these columns to every entry itself, so no question of the form asks them.
ENTRY_COLUMNS: Final = frozenset(
    {"ec5_uuid", "created_at", "uploaded_at", "title", "created_by", "ec5_parent_uuid"}
)

# A CSV export splits a location question into six columns, each named by a part and the key.
_LOCATION_PARTS: Final[Mapping[str, str]] = {
    "lat": "latitude",
    "long": "longitude",
    "accuracy": "accuracy",
    "UTM_Northing": "UTM_Northing",
    "UTM_Easting": "UTM_Easting",
    "UTM_Zone": "UTM_Zone",
}
_LOCATION_COLUMN: Final = re.compile(
    r"(lat|long|accuracy|UTM_Northing|UTM_Easting|UTM_Zone)_(\d+_.*)"
)
_KEY: Final = re.compile(r"(\d+)_")

# A readme input only shows text on the phone, so Epicollect5 gives it neither a position nor
# an answer.
_NOT_QUESTIONS: Final = frozenset({"readme"})

# The leading letters of each action as forms word it, accents set aside. Forms word the actions
# in Spanish or English, so the table holds both; another language is one more word in a line
# (C13 of D-1066).
ACTION_WORDS: Final[Mapping[VisitAction, tuple[str, ...]]] = {
    VisitAction.PLACEMENT: ("coloc", "instal", "place", "set up"),
    VisitAction.REVISION: ("revis", "check", "inspect"),
    VisitAction.RETRIEVAL: ("retir", "retriev", "recog", "remov"),
    VisitAction.SWAP: ("cambi", "swap", "reempl", "replac"),
    VisitAction.RELOCATION: ("reubic", "reloc", "trasl", "mov"),
}

_YES: Final = frozenset({"si", "yes", "y", "s", "true", "1"})
_NO: Final = frozenset({"no", "n", "false", "0"})
# A carcass that the team supplied as bait, «Suministrada», counts as supplied (D-655).
_SUPPLIED_WORDS: Final = ("sumin", "suppl", "bait", "ceb")

# Epicollect5's date formats that name a whole day, each with Python's own form.
_DATE_FORMATS: Final[Mapping[str, str]] = {
    "dd/MM/YYYY": "%d/%m/%Y",
    "MM/dd/YYYY": "%m/%d/%Y",
    "YYYY/MM/dd": "%Y/%m/%d",
}
# An export file names no date format, so its dates read day first, the order of Spanish dates.
_FILE_DATE_FORMAT: Final = "dd/MM/YYYY"
_TIME_FORMATS: Final = ("%H:%M:%S", "%H:%M")

# The answers that the saved mapping reads and that Entry has no field for yet. They stay as
# written beside the free text, so the coordinator still sees them (point FREPI-3).
_KEPT_MEANINGS: Final = frozenset(
    {
        VisitAnswerKind.FIRST_PHOTO_DATE,
        VisitAnswerKind.LAST_PHOTO_DATE,
        VisitAnswerKind.CARD_TAKEN_OUT,
        VisitAnswerKind.CARD_PUT_IN,
    }
)


class _Reply(BaseModel):
    """A part of a reply: strict in its types, and blind to the fields PACHA does not read."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _Input(_Reply):
    type: str
    question: str
    datetime_format: str | None = None


class _Form(_Reply):
    inputs: tuple[_Input, ...]


class _Project(_Reply):
    slug: str
    forms: tuple[_Form, ...]


class _ProjectData(_Reply):
    project: _Project


class ProjectReply(_Reply):
    """The reply that gives a project's definition, with the inputs of each form."""

    data: _ProjectData


class _Meta(_Reply):
    current_page: int
    last_page: int
    total: int


class _EntriesData(_Reply):
    entries: tuple[dict[str, JsonValue], ...]


class EntriesReply(_Reply):
    """The reply that gives one page of a form's entries."""

    meta: _Meta
    data: _EntriesData


class TokenReply(_Reply):
    """The reply to a sign-in: the access token and the seconds it stays valid."""

    access_token: str = Field(repr=False)
    expires_in: int


@dataclass(frozen=True)
class FormShape:
    """What the form says about each question beyond its words: its kind and its date format.

    Attributes:
        kinds: The input type of each question's key, such as «date» or «time».
        date_formats: The date format of each date question's key, such as «dd/MM/YYYY».
    """

    kinds: Mapping[str, str]
    date_formats: Mapping[str, str]


FILE_SHAPE: Final = FormShape(kinds={}, date_formats={})
"""The shape of an export file, which names no input type, so each answer's text decides."""


def question_key(position: int, question: str) -> str:
    """Give the key under which Epicollect5 names a question's answers.

    Epicollect5 keeps the question's letters, digits and spaces as ASCII, turns each space into
    «_», puts the position in front and cuts the key at 20 characters.

    Args:
        position: The question's position in the form, from 1, readme inputs left out.
        question: The question as the form words it.

    Returns:
        The key.

    Example:
        Question 4, «Acción realizada en la cámara», gives «4_Accin_realizada_en».
    """
    kept = re.sub(r"[^A-Za-z0-9 _]", "", question.strip())
    return f"{position}_{kept.replace(' ', '_')}"[:KEY_LENGTH]


def project_slug(name: str) -> str:
    """Give a project's name as Epicollect5's addresses write it: plain letters and hyphens.

    Args:
        name: The project's name as the coordinator gave it, or its address part.

    Returns:
        The address part.

    Example:
        «Registro de cámaras trampa» gives «registro-de-camaras-trampa».
    """
    return re.sub(r"[^a-z0-9]+", "-", _plain(name)).strip("-")


def form_of(reply: ProjectReply) -> tuple[list[FormQuestion], FormShape]:
    """Read a project's first form: its questions in order, and the kind of each.

    Args:
        reply: The project's definition.

    Returns:
        The questions by position, and their shape.

    Raises:
        ValueError: When the project has no form.
    """
    if not reply.data.project.forms:
        message = f"the project {reply.data.project.slug} has no form"
        raise ValueError(message)
    asked = [i for i in reply.data.project.forms[0].inputs if i.type not in _NOT_QUESTIONS]
    questions: list[FormQuestion] = []
    kinds: dict[str, str] = {}
    formats: dict[str, str] = {}
    for position, asking in enumerate(asked, start=1):
        key = question_key(position, asking.question)
        questions.append(FormQuestion(position=position, title=key))
        kinds[key] = asking.type
        if asking.datetime_format is not None:
            formats[key] = asking.datetime_format
    return questions, FormShape(kinds=kinds, date_formats=formats)


def questions_of_rows(rows: Iterable[Mapping[str, object]]) -> list[FormQuestion]:
    """Read the questions of an export file from the keys of its rows (UC-13 E8).

    Args:
        rows: The file's rows, each by column or by key.

    Returns:
        One question per key that names a position, by position, a location's six columns
        giving one question.
    """
    keys: dict[str, None] = {}
    for row in rows:
        keys.update(dict.fromkeys(k for column in row if (k := _question_key_of(column))))
    found = [(int(match[1]), key) for key in keys if (match := _KEY.match(key))]
    return [FormQuestion(position=position, title=key) for position, key in sorted(found)]


def _question_key_of(column: str) -> str | None:
    """Give the question that a column answers; None for a column that Epicollect5 adds."""
    if column in ENTRY_COLUMNS:
        return None
    location = _LOCATION_COLUMN.fullmatch(column)
    return location[2] if location else column


def answers_of_row(row: Mapping[str, object]) -> dict[str, JsonValue]:
    """Give a row of an export file in the form of the interface's answers.

    A JSON export keeps each location as one value; a CSV export splits it into six columns,
    which this joins back under the question's key. Every other value stays as the file holds it.

    Args:
        row: One row of the file.

    Returns:
        The entry's answers by key.
    """
    answers: dict[str, JsonValue] = {}
    places: dict[str, dict[str, JsonValue]] = {}
    for column, value in row.items():
        location = _LOCATION_COLUMN.fullmatch(column)
        if location is not None:
            places.setdefault(location[2], {})[_LOCATION_PARTS[location[1]]] = _json_of(value)
        else:
            answers[column] = _json_of(value)
    answers.update(places)
    return answers


def _json_of(value: object) -> JsonValue:
    """Keep a value that JSON can hold, and write any other one as its text."""
    if value is None or isinstance(value, str | int | float | bool | list | dict):
        return value
    return str(value)


def action_of(answer: str) -> VisitAction | None:
    """Read a visit's action from the words of the form's answer.

    Args:
        answer: The answer, such as «Retiro» or «Cambio de cámara».

    Returns:
        The action whose word starts the answer, or None when no word of ``ACTION_WORDS`` does.

    Example:
        «Reubicación» gives a relocation, and «Retiro, funciona» a retrieval.
    """
    plain = _plain(answer)
    for action, words in ACTION_WORDS.items():
        if plain.startswith(words):
            return action
    return None


def entry_of(answers: Answers, mapping: SavedMapping, shape: FormShape) -> Entry | None:
    """Read one entry of the project, or of an export file, through the saved mapping.

    Args:
        answers: The entry's answers by key, as Epicollect5 gives them.
        mapping: The saved mapping (UC-13 V8.3).
        shape: The kind and the date format of each question; ``FILE_SHAPE`` for a file.

    Returns:
        The entry, or None when it lacks its identifier, its creation time, a camera or an
        action that ``ACTION_WORDS`` reads, since no deployment can hold it (D-650).
    """
    keys = _KeysByMeaning(mapping)
    identifier = _text(answers.get("ec5_uuid"))
    created_at = _instant(answers.get("created_at"))
    camera = _text(keys.first(answers, VisitAnswerKind.CAMERA))
    action = action_of(_text(keys.first(answers, VisitAnswerKind.ACTION)))
    if not identifier or created_at is None or not camera or action is None:
        return None
    typed = _typed_moment(answers, keys.of(VisitAnswerKind.DATE_AND_TIME), shape)
    return Entry(
        identifier=identifier,
        created_at=created_at,
        uploaded_at=_instant(answers.get("uploaded_at")) or created_at,
        station_name=_text(keys.first(answers, VisitAnswerKind.STATION_NAME)),
        camera_label=read_camera_label(camera),
        camera_typed=camera if camera != read_camera_label(camera) else None,
        action=action,
        typed_moment=typed,
        camera_on=yes_or_no(keys.first(answers, VisitAnswerKind.CAMERA_ON)),
        gps_reading=_position(keys.first(answers, VisitAnswerKind.GPS_READING)),
        altitude_metres=_number(keys.first(answers, VisitAnswerKind.ALTITUDE)),
        clock_found_wrong=yes_or_no(keys.first(answers, VisitAnswerKind.CLOCK_FOUND_WRONG)),
        camera_time_before_correction=_shown_time(
            keys.first(answers, VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION), typed
        ),
        purposes=_choices(keys.first(answers, VisitAnswerKind.PURPOSES)),
        carcass=_carcass(answers, keys),
        kept_answers=_kept(answers, keys, action),
        camera_brought=_brought(answers, keys, action),
        control_photos=tuple(
            name
            for key in keys.of(VisitAnswerKind.CONTROL_PHOTO)
            if (name := _file_name(answers.get(key)))
        ),
    )


class _KeysByMeaning:
    """The saved mapping's keys of each meaning, in the order of their positions."""

    def __init__(self, mapping: SavedMapping) -> None:
        self._keys: dict[VisitAnswerKind, list[str]] = {}
        for key, meaning in sorted(mapping, key=lambda line: (_position_of(line[0]), line[0])):
            self._keys.setdefault(meaning, []).append(key)
        self.mapped = frozenset(key for key, _ in mapping)

    def of(self, meaning: VisitAnswerKind) -> list[str]:
        """Give the keys that fill a meaning, in the order of their positions."""
        return self._keys.get(meaning, [])

    def first(self, answers: Answers, meaning: VisitAnswerKind) -> JsonValue:
        """Give the first answer of a meaning that the entry fills; None when it fills none."""
        return next((answers[k] for k in self.of(meaning) if not _empty(answers.get(k))), None)

    def kept_as_written(self, key: str, action: VisitAction) -> bool:
        """Tell whether the answer of a key stays as written: no meaning reads it."""
        # Only a swap brings a camera, so the answer of any other visit is kept, not lost.
        if action is not VisitAction.SWAP and key in self.of(VisitAnswerKind.CAMERA_BROUGHT):
            return True
        return key not in self.mapped or any(key in self.of(m) for m in _KEPT_MEANINGS)


def _position_of(key: str) -> int:
    match = _KEY.match(key)
    return int(match[1]) if match else 0


def _plain(text: str) -> str:
    """Give a text in lower case with its accents set aside, so «Sí» reads as «si»."""
    folded = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in folded if not unicodedata.combining(c))


def _empty(value: JsonValue) -> bool:
    return value is None or value in ("", [], {})


def _text(value: JsonValue) -> str:
    """Give an answer as one text: a list of choices joined, a number written out."""
    match value:
        case None:
            return ""
        case list():
            return ", ".join(_text(item) for item in value if not _empty(item))
        case dict():
            place = _position(value)
            return "" if place is None else f"{place.latitude}, {place.longitude}"
        case _:
            return str(value).strip()


def yes_or_no(value: JsonValue) -> bool | None:
    """Read a yes-or-no answer, such as «Sí», «No» or the one choice of a checkbox.

    Args:
        value: The answer.

    Returns:
        True for yes, False for no, None for an empty answer or another word.
    """
    plain = _plain(_text(value))
    if plain in _YES:
        return True
    if plain in _NO:
        return False
    return None


def _instant(value: JsonValue) -> dt.datetime | None:
    """Read Epicollect5's own time, such as «2025-02-27T15:20:11.000Z», as a time in UTC."""
    text = _text(value)
    if not text:
        return None
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return (
        moment.replace(tzinfo=dt.UTC) if moment.utcoffset() is None else moment.astimezone(dt.UTC)
    )


def _typed_moment(answers: Answers, keys: Sequence[str], shape: FormShape) -> dt.datetime | None:
    """Join the typed date and time of a visit, as the place's clock showed them (D-652).

    The mapping may give the date and the time as two questions of the meaning, or as one. A
    visit without a typed time takes the phone's time, so a date alone gives None (rule 2 of
    D-652).
    """
    day: dt.date | None = None
    time: dt.time | None = None
    for key in keys:
        text = _text(answers.get(key))
        kind = shape.kinds.get(key)
        if kind != "time" and day is None:
            day = _day(text, shape.date_formats.get(key, _FILE_DATE_FORMAT))
        if kind != "date" and time is None:
            time = _clock_time(text)
    if day is None or time is None:
        return None
    # The typed time carries no offset; the deployment's offset places it (rule 2 of D-652).
    return dt.datetime.combine(day, time)


def _day(text: str, date_format: str) -> dt.date | None:
    """Read a day written in the question's format, or in ISO form."""
    day_part = text.split(" ", maxsplit=1)[0].split("T", maxsplit=1)[0]
    pattern = _DATE_FORMATS.get(date_format)
    for form in (pattern, "%Y-%m-%d"):
        if form is not None:
            try:
                return dt.datetime.strptime(day_part, form).date()  # noqa: DTZ007  # A day has no offset.
            except ValueError:
                continue
    return None


def _clock_time(text: str) -> dt.time | None:
    """Read a clock time, alone or after a day, such as «10:15» or «1970-01-01T10:15:00.000»."""
    part = re.split(r"[ T]", text)[-1].split(".")[0] if text else ""
    for form in _TIME_FORMATS:
        try:
            return dt.datetime.strptime(part, form).time()  # noqa: DTZ007  # A clock time has no offset.
        except ValueError:
            continue
    return None


def _shown_time(value: JsonValue, typed: dt.datetime | None) -> dt.datetime | None:
    """Read the time the camera showed before the team corrected it (D-1036).

    A day and a time give the moment; a time alone takes the day typed in the visit.
    """
    text = _text(value)
    time = _clock_time(text)
    if time is None:
        return None
    day = _day(text, _FILE_DATE_FORMAT) if (" " in text or "T" in text) else None
    if day is None and typed is not None:
        day = typed.date()
    return None if day is None else dt.datetime.combine(day, time)


def _number(value: JsonValue) -> float | None:
    """Read a number, with a point or a comma before its decimals."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(_text(value).replace(",", "."))
    except ValueError:
        return None


def _position(value: JsonValue) -> Position | None:
    """Read a location answer, which Epicollect5 gives with its latitude and longitude."""
    if not isinstance(value, dict):
        return None
    latitude = _number(value.get("latitude"))
    longitude = _number(value.get("longitude"))
    if latitude is None or longitude is None:
        return None
    return Position(latitude=latitude, longitude=longitude)


def _choices(value: JsonValue) -> tuple[str, ...]:
    """Read the choices of a checkbox: a list in the interface, a text joined by «, » in a CSV."""
    if isinstance(value, list):
        return tuple(text for item in value if (text := _text(item)))
    return tuple(part.strip() for part in _text(value).split(", ") if part.strip())


def _carcass(answers: Answers, keys: _KeysByMeaning) -> CarcassAnswer | None:
    """Read the carcass that the team found or supplied, from the form's carcass questions.

    An entry holds a carcass when its carcass question reads yes, or, without that question,
    when it answers one of the carcass's details (D-655).
    """
    asked = keys.first(answers, VisitAnswerKind.CARCASS)
    details = [
        keys.first(answers, meaning)
        for meaning in (
            VisitAnswerKind.CARCASS_SUPPLIED,
            VisitAnswerKind.CARCASS_ANIMAL,
            VisitAnswerKind.CARCASS_WEIGHT,
            VisitAnswerKind.CARCASS_STATE,
        )
    ]
    held = yes_or_no(asked) if not _empty(asked) else None
    if held is False or (held is None and all(_empty(detail) for detail in details)):
        return None
    supplied, animal, weight, state = details
    return CarcassAnswer(
        supplied=yes_or_no(supplied) is True or _plain(_text(supplied)).startswith(_SUPPLIED_WORDS),
        animal=_text(animal) or None,
        weight=_number(weight),
        state=_text(state) or None,
    )


def _brought(answers: Answers, keys: _KeysByMeaning, action: VisitAction) -> str | None:
    """Read the camera that a swap brings, by its owner and number like the camera (D-650)."""
    if action is not VisitAction.SWAP:
        return None
    typed = _text(keys.first(answers, VisitAnswerKind.CAMERA_BROUGHT))
    return read_camera_label(typed) if typed else None


def _kept(answers: Answers, keys: _KeysByMeaning, action: VisitAction) -> tuple[WrittenAnswer, ...]:
    """Keep as written each answer that no meaning reads, in the order of the form (D-650)."""
    kept = [
        WrittenAnswer(question=key, text=text)
        for key, value in answers.items()
        if key not in ENTRY_COLUMNS
        and _KEY.match(key)
        and keys.kept_as_written(key, action)
        and (text := _text(value))
    ]
    return tuple(sorted(kept, key=lambda answer: _position_of(answer.question)))


def _file_name(value: JsonValue) -> str:
    """Give a photo's file name from its answer, which may be the address of the photo."""
    text = _text(value)
    named = re.search(r"[?&]name=([^&]+)", text)
    if named is not None:
        return named[1]
    return text.rsplit("/", 1)[-1]


def page_count(reply: EntriesReply) -> int:
    """Give the number of pages that a read of the entries takes, at least one.

    Args:
        reply: Any page of the read.

    Returns:
        The last page's number.
    """
    return max(reply.meta.last_page, 1)
