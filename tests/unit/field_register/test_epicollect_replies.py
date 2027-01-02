"""Unit tests of the mapping from Epicollect5's replies and export rows to the register's values.

Each test gives the answers of one invented entry, as the interface or an export file gives them,
and checks the ``Entry`` that the saved mapping reads: its dates, its cards, its control photos,
its carcass and the answers kept as written (D-650, D-652, D-655, D-1036).
"""

import datetime as dt
import json
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.field_register.domain import CarcassAnswer, Entry, WrittenAnswer
from pacha.field_register.epicollect_replies import (
    FILE_SHAPE,
    FormShape,
    ProjectReply,
    action_of,
    answers_of_row,
    entry_of,
    form_of,
    project_slug,
    question_key,
    questions_of_rows,
    yes_or_no,
)
from pacha.shared_kernel.dtos import FormQuestion, Position
from pacha.shared_kernel.enumerations import VisitAction, VisitAnswerKind
from tests.support.epicollect_server import KEYS, MAPPING, definition, raw_entry
from tests.support.field_register import entry, typed_time

ACTION: Final = KEYS["Action at the camera"]
CARD: Final = KEYS["Card taken out"]
PHOTO: Final = KEYS["Control photo"]
NOTES: Final = KEYS["Notes"]


def _definition() -> ProjectReply:
    """Read the invented definition as the adapter reads a reply: from its JSON text."""
    return ProjectReply.model_validate_json(json.dumps(definition()))


SHAPE: Final = form_of(_definition())[1]


def _answers(**changes: JsonValue) -> dict[str, JsonValue]:
    """Give the retrieval of CAM 207 on 16 January 2026, with some answers changed by key."""
    answers = raw_entry(entry(3, VisitAction.RETRIEVAL, typed_time(2026, 1, 16, 9, 45)))
    return {**answers, **changes}


def _read(answers: dict[str, JsonValue], *extra: tuple[str, VisitAnswerKind]) -> Entry:
    found = entry_of(answers, [*MAPPING, *extra], SHAPE)
    assert found is not None
    return found


def test_a_question_s_key_keeps_its_plain_letters_and_stops_at_twenty_characters() -> None:
    keys = [question_key(4, "Acción realizada en la cámara"), question_key(14, " Observaciones ")]

    assert keys == ["4_Accin_realizada_en", "14_Observaciones"]


def test_a_project_s_name_becomes_its_address_part() -> None:
    assert project_slug("Registro de Cámaras  Trampa") == "registro-de-camaras-trampa"


def test_the_form_leaves_its_readme_out_and_numbers_its_questions_from_one() -> None:
    questions, shape = form_of(_definition())

    assert (questions[0], questions[-1], shape.date_formats) == (
        FormQuestion(position=1, title="1_Date_of_the_visit"),
        FormQuestion(position=11, title="11_Notes"),
        {"1_Date_of_the_visit": "dd/MM/YYYY"},
    )


def test_a_project_definition_without_a_form_is_refused() -> None:
    reply = definition()
    reply["data"]["project"]["forms"] = []  # type: ignore[index, call-overload]  # The invented reply is a dict.

    with pytest.raises(ValueError, match="has no form"):
        form_of(ProjectReply.model_validate_json(json.dumps(reply)))


def test_an_entry_gives_its_typed_moment_its_phone_times_and_its_reading() -> None:
    read = _read(_answers())

    assert (read.typed_moment, read.created_at, read.gps_reading, read.altitude_metres) == (
        dt.datetime(2026, 1, 16, 9, 45),  # noqa: DTZ001  # The typed time carries no offset.
        dt.datetime(2026, 1, 16, 14, 50, tzinfo=dt.UTC),
        Position(latitude=-0.61, longitude=-78.29),
        2140.0,
    )


def test_a_date_without_a_time_leaves_the_visit_to_the_phone_s_time() -> None:
    read = _read(_answers(**{KEYS["Time of the visit"]: ""}))

    assert read.typed_moment is None


def test_a_time_without_its_date_gives_no_typed_moment() -> None:
    # Epicollect5 writes a time answer on the day 1970-01-01, which is no visit's day, so the
    # time question never gives the date (point FREPI-10).
    answers = {KEYS["Date of the visit"]: "", KEYS["Time of the visit"]: "1970-01-01T10:15:00.000"}

    read = _read(_answers(**answers))

    assert read.typed_moment is None


@pytest.mark.parametrize(
    ("day", "time"),
    [("16/01/2026", "1970-01-01T09:45:00.000"), ("2026-01-16T00:00:00.000", "09:45:00")],
    ids=["iso-time", "iso-date"],
)
def test_iso_dates_and_times_read_as_the_typed_ones(day: str, time: str) -> None:
    read = _read(_answers(**{KEYS["Date of the visit"]: day, KEYS["Time of the visit"]: time}))

    assert read.typed_moment == dt.datetime(2026, 1, 16, 9, 45)  # noqa: DTZ001  # No offset typed.


@pytest.mark.parametrize(
    ("date_format", "day"),
    [("dd/MM/YYYY", "03/02/2026"), ("MM/dd/YYYY", "02/03/2026"), ("YYYY/MM/dd", "2026/02/03")],
    ids=["day-first", "month-first", "year-first"],
)
def test_a_typed_date_reads_in_the_order_of_its_question_s_format(
    date_format: str, day: str
) -> None:
    # Each day differs from its month, so a date read in another order gives another day.
    date_key = KEYS["Date of the visit"]
    shape = FormShape(kinds=SHAPE.kinds, date_formats={date_key: date_format})
    answers = _answers(**{date_key: day, KEYS["Time of the visit"]: "09:45"})

    read = entry_of(answers, MAPPING, shape)

    assert read is not None
    assert read.typed_moment == dt.datetime(2026, 2, 3, 9, 45)  # noqa: DTZ001  # No offset typed.


def test_a_card_answer_stays_as_written_while_no_field_of_the_entry_holds_it() -> None:
    read = _read(_answers(**{CARD: "ST22_R1", NOTES: "Rain all week"}))

    assert read.kept_answers == (
        WrittenAnswer(question=CARD, text="ST22_R1"),
        WrittenAnswer(question=NOTES, text="Rain all week"),
    )


@pytest.mark.parametrize(
    ("action", "brought", "kept"),
    [
        (VisitAction.SWAP, "CAM 302", ()),
        (VisitAction.REVISION, None, (WrittenAnswer(question=NOTES, text="CAM 302"),)),
    ],
)
def test_the_camera_brought_is_read_from_a_swap_and_kept_as_written_on_any_other_visit(
    action: VisitAction, brought: str | None, kept: tuple[WrittenAnswer, ...]
) -> None:
    answers = raw_entry(entry(3, action, typed_time(2026, 1, 16, 9, 45)))

    read = _read({**answers, NOTES: "CAM 302"}, (NOTES, VisitAnswerKind.CAMERA_BROUGHT))

    assert (read.camera_brought, read.kept_answers) == (brought, kept)


@pytest.mark.parametrize(
    ("answer", "name"),
    [
        ("https://five.example/api/export/media/p?type=photo&name=1f3c_9081.jpg", "1f3c_9081.jpg"),
        ("photos/1f3c_9082.jpg", "1f3c_9082.jpg"),
        ("1f3c_9083.jpg", "1f3c_9083.jpg"),
    ],
    ids=["address", "path", "name"],
)
def test_a_control_photo_gives_its_file_name(answer: str, name: str) -> None:
    read = _read(_answers(**{PHOTO: answer}))

    assert read.control_photos == (name,)


def test_a_supplied_carcass_gives_its_details_and_a_found_one_is_not_supplied() -> None:
    lines = (
        (NOTES, VisitAnswerKind.CARCASS_SUPPLIED),
        (CARD, VisitAnswerKind.CARCASS_WEIGHT),
    )

    supplied = _read(_answers(**{NOTES: "Suministrada", CARD: "12,5"}), *lines)
    found = _read(_answers(**{NOTES: "Natural", CARD: ""}), *lines)

    assert (supplied.carcass, found.carcass) == (
        CarcassAnswer(supplied=True, weight=12.5),
        CarcassAnswer(supplied=False),
    )


def test_a_carcass_question_that_reads_no_gives_no_carcass() -> None:
    lines = ((NOTES, VisitAnswerKind.CARCASS), (CARD, VisitAnswerKind.CARCASS_ANIMAL))

    read = _read(_answers(**{NOTES: "No", CARD: "goat"}), *lines)

    assert read.carcass is None


def test_purposes_come_from_a_list_or_from_a_csv_text() -> None:
    line = (NOTES, VisitAnswerKind.PURPOSES)

    chosen: dict[str, JsonValue] = {NOTES: ["Monitoring", "Carcass study"]}
    listed = _read(_answers(**chosen), line)
    joined = _read(_answers(**{NOTES: "Monitoring, Carcass study"}), line)

    assert listed.purposes == joined.purposes == ("Monitoring", "Carcass study")


def test_a_time_shown_before_the_correction_takes_the_typed_day() -> None:
    read = _read(
        _answers(**{NOTES: "08:10"}), (NOTES, VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION)
    )

    assert read.camera_time_before_correction == dt.datetime(2026, 1, 16, 8, 10)  # noqa: DTZ001  # No offset typed.


@pytest.mark.parametrize(
    "changes",
    [
        {"ec5_uuid": ""},
        {"created_at": "not a time"},
        {KEYS["Camera"]: " "},
        {ACTION: "Mantenimiento"},
    ],
    ids=["no-identifier", "no-creation", "no-camera", "unknown-action"],
)
def test_an_entry_that_no_deployment_can_hold_is_left_out(changes: dict[str, JsonValue]) -> None:
    assert entry_of(_answers(**changes), MAPPING, SHAPE) is None


@pytest.mark.parametrize(
    ("answer", "action"),
    [
        ("Colocación", VisitAction.PLACEMENT),
        ("Revisión", VisitAction.REVISION),
        ("Retiro, funciona", VisitAction.RETRIEVAL),
        ("Reubicación", VisitAction.RELOCATION),
        ("Cambio de cámara", VisitAction.SWAP),
        ("Replacement of the camera", VisitAction.SWAP),
        ("Placement", VisitAction.PLACEMENT),
        ("Lunch break", None),
    ],
)
def test_an_action_reads_from_the_word_that_starts_its_answer(
    answer: str, action: VisitAction | None
) -> None:
    assert action_of(answer) is action


@pytest.mark.parametrize(
    ("answer", "read"),
    [("Sí", True), (["Si"], True), ("Yes", True), ("No", False), ([], None), ("Maybe", None)],
)
def test_a_yes_or_no_answer_reads_its_word(answer: JsonValue, *, read: bool | None) -> None:
    assert yes_or_no(answer) is read


def test_a_csv_row_joins_its_location_columns_under_the_question_s_key() -> None:
    row = {"ec5_uuid": "e-1", "lat_3_GPS_reading": "-0.61", "long_3_GPS_reading": "-78.29"}

    answers = answers_of_row(row)

    assert answers == {
        "ec5_uuid": "e-1",
        "3_GPS_reading": {"latitude": "-0.61", "longitude": "-78.29"},
    }


def test_a_file_s_questions_come_from_its_columns_by_position() -> None:
    rows = [
        {"ec5_uuid": "e-1", "created_at": "", "2_Time": "", "lat_3_GPS": "", "long_3_GPS": ""},
        {"1_Date": "", "12_Notes": ""},
    ]

    questions = questions_of_rows(rows)

    assert [q.title for q in questions] == ["1_Date", "2_Time", "3_GPS", "12_Notes"]


def test_a_file_reads_its_dates_by_their_text_without_a_form() -> None:
    read = entry_of(_answers(), MAPPING, FILE_SHAPE)

    assert read is not None
    assert read.typed_moment == dt.datetime(2026, 1, 16, 9, 45)  # noqa: DTZ001  # No offset typed.


# Typed times carry no offset, since the deployment's offset places them (rule 2 of D-652).
_EARLIEST: Final = dt.datetime(2020, 1, 1)  # noqa: DTZ001  # A typed time has no offset.
_LATEST: Final = dt.datetime(2035, 1, 1)  # noqa: DTZ001  # A typed time has no offset.
_MOMENTS: Final = st.datetimes(min_value=_EARLIEST, max_value=_LATEST)


@given(
    action=st.sampled_from(VisitAction),
    typed=st.none() | _MOMENTS.map(lambda moment: moment.replace(second=0, microsecond=0)),
    camera_on=st.none() | st.booleans(),
    label=st.from_regex(r"[A-Z]{2,4} [0-9]{1,3}", fullmatch=True),
)
def test_every_entry_written_as_the_interface_gives_it_reads_back_the_same(
    action: VisitAction, typed: dt.datetime | None, *, camera_on: bool | None, label: str
) -> None:
    written = entry(7, action, typed, camera_on=camera_on, camera_label=label)

    read = entry_of(raw_entry(written), MAPPING, SHAPE)

    assert read == written


def test_a_shape_without_kinds_reads_one_question_that_holds_date_and_time() -> None:
    answers = _answers(
        **{KEYS["Date of the visit"]: "16/01/2026 09:45", KEYS["Time of the visit"]: ""}
    )

    read = entry_of(answers, MAPPING, FormShape(kinds={}, date_formats={}))

    assert read is not None
    assert read.typed_moment == dt.datetime(2026, 1, 16, 9, 45)  # noqa: DTZ001  # No offset typed.


@pytest.mark.parametrize(
    ("typed", "shown"), [("CAMCT22", "CAMCT22"), ("CAM 22", None)], ids=["typo", "as-read"]
)
def test_an_entry_keeps_the_typed_camera_beside_its_label_only_where_they_differ(
    typed: str, shown: str | None
) -> None:
    read = _read(_answers(**{KEYS["Camera"]: typed}))

    assert (read.camera_label, read.camera_typed) == ("CAM 22", shown)


def test_the_camera_that_a_swap_brings_reads_by_its_owner_and_number() -> None:
    answers = _answers(**{ACTION: "Swap", NOTES: "cam ct23"})

    read = _read(answers, (NOTES, VisitAnswerKind.CAMERA_BROUGHT))

    assert read.camera_brought == "CAM 23"
