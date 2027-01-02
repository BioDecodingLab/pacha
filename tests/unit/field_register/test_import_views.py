"""Unit tests of the rules that shape the import's previews (UC-13 V14, V15, E8, E10)."""

import datetime as dt
import json
import math
import uuid
import zipfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Station
from pacha.field_register.import_views import (
    STATION_JOIN_DEFAULTS,
    StationJoin,
    StationJoinLimits,
    answer_text,
    card_key,
    card_lists,
    compare_questions,
    file_problem,
    is_readable_export,
    place_at_station,
)
from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.shared_kernel.dtos import ChangedQuestion, FormQuestion, Position
from pacha.shared_kernel.enumerations import QuestionChange, RegisterFileProblem, VisitAction
from pacha.shared_kernel.identifiers import OrganisationId

_MAPPED = {"3_Accion", "4_Fecha", "5_Camara"}

_STATION_POINT = Position(latitude=-0.61, longitude=-78.29)
_ST41 = Station.create("ST41", OrganisationId(uuid.UUID(int=7)), position=_STATION_POINT)
_ST50_POINT = Position(latitude=-0.6, longitude=-78.3)
_ST50 = Station.create("ST50", OrganisationId(uuid.UUID(int=7)), position=_ST50_POINT)


def _north(metres: float) -> Position:
    """Give the point this many metres north of ST41, on the haversine's sphere."""
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=_STATION_POINT.latitude + degrees, longitude=_STATION_POINT.longitude)


def _placed(label: str, metres: float) -> StationJoin:
    return place_at_station(label, _north(metres), [_ST50, _ST41], STATION_JOIN_DEFAULTS)


def _form(*titles: str) -> list[FormQuestion]:
    return [FormQuestion(position=int(t.split("_")[0]), title=t) for t in titles]


def test_a_form_that_matches_the_mapping_changes_nothing() -> None:
    assert compare_questions(_form("3_Accion", "4_Fecha", "5_Camara"), _MAPPED) == []


def test_a_new_question_and_a_missing_one_are_named_apart() -> None:
    changed = compare_questions(_form("4_Fecha", "5_Camara", "14_Observaciones"), _MAPPED)
    assert changed == [
        ChangedQuestion(question="14_Observaciones", change=QuestionChange.NEW),
        ChangedQuestion(question="3_Accion", change=QuestionChange.MISSING),
    ]


def test_a_question_at_the_position_of_a_missing_one_is_renamed() -> None:
    changed = compare_questions(_form("3_Accion_realizada", "4_Fecha", "5_Camara"), _MAPPED)
    assert changed == [
        ChangedQuestion(question="3_Accion_realizada", change=QuestionChange.RENAMED)
    ]


def test_a_title_without_a_position_never_counts_as_renamed() -> None:
    mapped = {"Accion"}
    changed = compare_questions([FormQuestion(position=0, title="Action")], mapped)
    assert [c.change for c in changed] == [QuestionChange.NEW, QuestionChange.MISSING]


@given(st.sets(st.sampled_from(sorted(_MAPPED | {"14_Observaciones", "9_Propositos"}))))
def test_every_title_appears_at_most_once_and_only_when_it_differs(titles: set[str]) -> None:
    changed = compare_questions(_form(*sorted(titles)), _MAPPED)
    named = [c.question for c in changed]
    assert len(named) == len(set(named))
    assert not set(named) & (titles & _MAPPED)
    assert titles - _MAPPED <= set(named)


def test_a_spreadsheet_is_an_excel_matrix_whatever_its_suffix(tmp_path: Path) -> None:
    matrix = tmp_path / "matrix.csv"
    with zipfile.ZipFile(matrix, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook/>")
    assert file_problem(matrix) is RegisterFileProblem.EXCEL_MATRIX
    assert file_problem(tmp_path / "missing.xlsx") is RegisterFileProblem.EXCEL_MATRIX


def test_broken_text_is_damaged_and_other_files_are_no_export(tmp_path: Path) -> None:
    broken = tmp_path / "entries.json"
    broken.write_text('{"data": [', encoding="utf-8")
    latin = tmp_path / "entries.csv"
    latin.write_bytes("ec5_uuid,nota\n1,\xf1and\xfa\n".encode("latin-1"))
    image = tmp_path / "photo.jpg"
    image.write_bytes(b"\xff\xd8\xff")
    assert file_problem(broken) is RegisterFileProblem.DAMAGED
    assert file_problem(latin) is RegisterFileProblem.DAMAGED
    assert file_problem(image) is RegisterFileProblem.NOT_AN_EPICOLLECT_EXPORT


def test_an_export_names_each_entry_in_csv_or_json(tmp_path: Path) -> None:
    csv_file = tmp_path / "visits.csv"
    csv_file.write_text("ec5_uuid,3_Accion\na1,Colocación\n", encoding="utf-8-sig")
    json_file = tmp_path / "visits.json"
    json_file.write_text(json.dumps({"data": [{"ec5_uuid": "a1"}]}), encoding="utf-8")
    other = tmp_path / "people.csv"
    other.write_text("name,role\nAna,technician\n", encoding="utf-8")
    assert is_readable_export(csv_file)
    assert is_readable_export(json_file)
    assert not is_readable_export(other)
    assert file_problem(other) is RegisterFileProblem.NOT_AN_EPICOLLECT_EXPORT


def test_spellings_of_one_card_group_under_the_shortest() -> None:
    lists = card_lists(["CAM12_R1", "cam-012_r1", "CAM 12 R1", "PTR03_R2"])
    assert lists.cards == ("CAM12_R1", "PTR03_R2")
    assert lists.other_spellings == ("CAM 12 R1", "cam-012_r1")


def test_two_numbers_that_differ_name_two_cards() -> None:
    assert not card_lists(["CAM12_R1", "CAM12_R10"]).other_spellings


@given(st.lists(st.from_regex(r"[A-Za-z]{2,4}[ _-]?0{0,2}[1-9][0-9]?(_R[1-9])?", fullmatch=True)))
def test_every_spelling_is_a_card_or_another_spelling_once(spellings: list[str]) -> None:
    lists = card_lists(spellings)
    assert sorted([*lists.cards, *lists.other_spellings]) == sorted(set(spellings))
    assert len({card_key(card) for card in lists.cards}) == len(lists.cards)


def test_answers_are_written_alike_from_both_sides() -> None:
    utc = dt.datetime(2025, 5, 7, 16, 53, tzinfo=dt.UTC)
    local = utc.astimezone(dt.timezone(dt.timedelta(hours=-5)))
    assert answer_text(utc) == answer_text(local) == "2025-05-07T16:53:00+00:00"
    answers = [None, True, False]
    assert [answer_text(a) for a in answers] == ["", "yes", "no"]
    assert answer_text(VisitAction.REVISION) == VisitAction.REVISION.value
    assert answer_text("CAM 23") == "CAM 23"


@pytest.mark.parametrize(
    ("label", "metres", "expected"),
    [
        # The figures of UC-13 V9: ST41 60 m away joins, ST4l 20 m away joins whatever
        # its name, and ST41 400 m away proposes a new station with a doubt.
        ("ST41", 60.0, StationJoin(station=_ST41.id)),
        ("ST4l", 20.0, StationJoin(station=_ST41.id)),
        ("ST41", 150.0, StationJoin(station=None, far_from=_ST41)),
        ("ST41", 400.0, StationJoin(station=None, far_from=_ST41)),
        # The two limits of the defaults, 100 m with the name and 30 m whatever the name.
        ("ST41", 99.0, StationJoin(station=_ST41.id)),
        ("ST41", 101.0, StationJoin(station=None, far_from=_ST41)),
        ("ST4l", 29.0, StationJoin(station=_ST41.id)),
        ("ST4l", 31.0, StationJoin(station=None)),
    ],
)
def test_an_entry_joins_a_station_by_its_name_and_its_reading(
    label: str, metres: float, expected: StationJoin
) -> None:
    assert _placed(label, metres) == expected


def test_a_reading_within_30_m_joins_the_nearest_station_whatever_the_name() -> None:
    # The reading lies 1.6 km from ST41, whose name it types, 10 m from ST50 and 25 m
    # from ST51, so it joins ST50.
    def from_st50(metres: float) -> Position:
        degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
        return Position(latitude=_ST50_POINT.latitude + degrees, longitude=_ST50_POINT.longitude)

    baja = Station.create("ST51", OrganisationId(uuid.UUID(int=7)), position=from_st50(35.0))
    stations = [baja, _ST41, _ST50]
    shown = place_at_station("ST41", from_st50(10.0), stations, STATION_JOIN_DEFAULTS)
    assert shown == StationJoin(station=_ST50.id)


def test_a_missing_point_joins_the_station_of_the_name() -> None:
    unplaced = Station.create("ST41", OrganisationId(uuid.UUID(int=7)))
    assert place_at_station("ST41", _north(400.0), [unplaced], STATION_JOIN_DEFAULTS) == (
        StationJoin(station=unplaced.id)
    )
    assert place_at_station("ST41", None, [_ST41], STATION_JOIN_DEFAULTS) == (
        StationJoin(station=_ST41.id)
    )
    assert place_at_station("ST4l", None, [_ST41], STATION_JOIN_DEFAULTS) == (
        StationJoin(station=None)
    )


def test_the_organisation_s_own_limits_decide_the_join() -> None:
    wider = StationJoinLimits(with_name_metres=500.0, any_name_metres=50.0)
    assert place_at_station("ST41", _north(400.0), [_ST41], wider).station == (_ST41.id)
    assert place_at_station("ST4l", _north(40.0), [_ST41], wider).station == (_ST41.id)


def test_a_name_compares_without_case_or_spaces_and_the_nearest_station_of_it_answers() -> None:
    # Two stations share a name, 400 m apart. A reading 450 m north lies 50 m from the second.
    twin = Station.create("st41 ", OrganisationId(uuid.UUID(int=7)), position=_north(400.0))

    shown = place_at_station(" St41", _north(450.0), [_ST41, twin], STATION_JOIN_DEFAULTS)

    assert shown == StationJoin(station=twin.id)
