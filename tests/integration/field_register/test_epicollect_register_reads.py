"""Integration tests of what the Epicollect adapter reads beside the project.

``OwnFileReads`` reads the connected project, the saved mapping, the stations and the cameras'
labels from the register's real SQLite file, and the adapter reads an export file in CSV or JSON
in the place of the project (UC-13 V6, D-676). Each test keeps its own folder and files.
"""

import csv
import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.adapters import OwnFileReads
from pacha.field_register.client_apps import ClientApp
from pacha.field_register.epicollect import EpicollectProject, EpicollectServer
from pacha.field_register.ports import RegisterFileUnreadableError
from pacha.field_register.tables import CameraSpellingRow
from pacha.shared_kernel.dtos import ImportRequest, QuestionMatch
from pacha.shared_kernel.enumerations import VisitAction
from tests.support.epicollect_server import (
    CLIENT_ID,
    CLIENT_SECRET,
    KEYS,
    MAPPING,
    PROJECT,
    FakePause,
    FakeReads,
    FixedApp,
    raw_entry,
)
from tests.support.field_register import (
    COORDINATOR,
    NOW,
    RegisterWorld,
    entry,
    new_deployment,
    typed_time,
)

SEASON: Final = [
    entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 2, 10, 0)),
    entry(2, VisitAction.RETRIEVAL, typed_time(2026, 1, 16, 9, 45), camera_on=False),
]


def test_the_register_s_file_gives_the_project_its_mapping_stations_and_labels(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "register") as world:
        world.service.connect_epicollect_project(COORDINATOR, PROJECT, CLIENT_ID, CLIENT_SECRET)
        matches = {QuestionMatch(question=key, meaning=meaning) for key, meaning in MAPPING}
        world.service.save_form_mapping(COORDINATOR, matches)
        camera = world.camera("CAM 207")
        world.place(new_deployment(camera, frozenset({world.survey()})))
        with world.own.transaction():
            spelling = {"id": str(uuid.uuid4()), "text": "CAM-207", "camera": str(camera)}
            CameraSpellingRow.create(**spelling)
        reads = OwnFileReads(world.own)

        found = (
            reads.project_name(),
            sorted(reads.mapping()),
            [s.code for s in reads.stations()],
            reads.camera_labels(camera),
        )

    assert found == (PROJECT, sorted(MAPPING), ["ST22"], {"CAM 207", "CAM-207"})


def test_a_register_without_a_connection_names_no_project(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "register") as world:
        assert OwnFileReads(world.own).project_name() is None


def _file_adapter(pause: FakePause) -> EpicollectProject:
    # A file takes the project's place, so no request may reach a server: the address is closed.
    mechanism = EpicollectServer(
        "http://127.0.0.1:9", FixedApp(ClientApp(CLIENT_ID, CLIENT_SECRET)), pause=pause
    )
    return EpicollectProject(mechanism, FakeReads(), now=lambda: NOW, pause=pause)


def _request(register_file: Path) -> ImportRequest:
    return ImportRequest(
        register_file=str(register_file),
        period=None,
        utc_offset=dt.timedelta(hours=-5),
        surveys=frozenset(),
    )


def _csv_export(path: Path) -> Path:
    """Write the season as a CSV export writes it: a location in six columns, choices joined."""
    rows = []
    for written in SEASON:
        answers = raw_entry(written)
        reading = answers.pop(KEYS["GPS reading"])
        assert isinstance(reading, dict)
        on = answers[KEYS["Camera on"]]
        assert isinstance(on, list)
        answers[KEYS["Camera on"]] = ", ".join(str(choice) for choice in on)
        key = KEYS["GPS reading"]
        answers |= {f"lat_{key}": reading["latitude"], f"long_{key}": reading["longitude"]}
        rows.append(answers)
    with path.open("w", newline="", encoding="utf-8") as opened:
        writer = csv.DictWriter(opened, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_a_csv_export_reads_as_the_project_s_entries(tmp_path: Path) -> None:
    pause = FakePause()
    export = _csv_export(tmp_path / "register.csv")

    read = _file_adapter(pause).read_entries(_request(export))

    assert (read, pause.waits) == (SEASON, [])


def test_a_json_export_reads_as_the_project_s_entries_and_names_its_questions(
    tmp_path: Path,
) -> None:
    export = tmp_path / "register.json"
    export.write_text(json.dumps({"data": [raw_entry(e) for e in SEASON]}), encoding="utf-8")
    adapter = _file_adapter(FakePause())

    read = adapter.read_entries(_request(export))
    questions = adapter.read_questions(str(export))

    assert (read, [q.title for q in questions]) == (SEASON, list(KEYS.values()))


def test_a_file_that_is_no_export_is_refused(tmp_path: Path) -> None:
    damaged = tmp_path / "register.json"
    damaged.write_text("{not json", encoding="utf-8")

    with pytest.raises(RegisterFileUnreadableError):
        _file_adapter(FakePause()).read_questions(str(damaged))
