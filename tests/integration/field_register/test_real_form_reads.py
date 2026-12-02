"""The mapping of Epicollect5's replies, checked on the organisation's real form and export.

The test reads the folder that PACHA_PRIVATE_DATA names and skips without it, so it runs only in
the nightly run on the node (D-1107, D-1119). It finds the project's definition and the export
by what they hold, never by a name, and compares counts only: nothing of the form or of its
entries is copied or quoted (C23 of D-1066, D-1082). It checks the two rules that the invented
replies cannot: Epicollect5's key of each question, and the words of the form's actions.
"""

import csv
import io
import json
import os
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from pacha.field_register.epicollect_replies import (
    ProjectReply,
    action_of,
    answers_of_row,
    entry_of,
    form_of,
    questions_of_rows,
)
from pacha.shared_kernel.enumerations import VisitAnswerKind
from tests.conftest import PRIVATE_DATA

pytestmark = pytest.mark.private_data


def _root() -> Path:
    return Path(os.environ.get(PRIVATE_DATA, "/nonexistent"))


def _definition() -> tuple[ProjectReply, dict[str, Any]]:
    """Find the project's definition: the JSON file whose data is of the type «project»."""
    found = None
    for path in sorted(_root().rglob("*.json")):
        plain = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(plain, dict) and plain.get("data", {}).get("type") == "project":
            found = plain
    if found is None:
        pytest.skip("the private folder holds no project definition")
    return ProjectReply.model_validate_json(json.dumps(found)), found


def _inputs(plain: dict[str, Any]) -> list[dict[str, Any]]:
    """Give the inputs of the definition's first form that are questions, readme left out."""
    asked: list[dict[str, Any]] = plain["data"]["project"]["forms"][0]["inputs"]
    return [i for i in asked if i["type"] != "readme"]


def _export_rows() -> list[Mapping[str, object]]:
    """Find the CSV export, inside its ZIP archive, by its column of entry identifiers."""
    found: list[Mapping[str, object]] = []
    for path in sorted(_root().rglob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                text = archive.read(name).decode("utf-8-sig")
                rows = list(csv.DictReader(io.StringIO(text, newline="")))
                if rows and "ec5_uuid" in rows[0]:
                    found = list(rows)
    if not found:
        pytest.skip("the private folder holds no CSV export")
    return found


def test_every_question_s_key_of_the_definition_names_a_column_of_the_export() -> None:
    reply, _ = _definition()
    questions, _ = form_of(reply)

    from_columns = questions_of_rows(_export_rows())

    assert [q.title for q in questions] == [q.title for q in from_columns]


def test_every_action_of_the_form_and_of_its_entries_reads_as_a_visit_action() -> None:
    reply, plain = _definition()
    questions, _ = form_of(reply)
    inputs = _inputs(plain)
    lists = [
        (question.title, [a["answer"] for a in asked["possible_answers"]])
        for question, asked in zip(questions, inputs, strict=True)
        if asked["type"] == "dropdown"
    ]
    actions = [key for key, answers in lists if all(action_of(a) for a in answers)]
    rows = _export_rows()

    unread = [row for row in rows if row[actions[0]] and action_of(str(row[actions[0]])) is None]

    assert (len(actions), len({action_of(a) for a in dict(lists)[actions[0]]}), unread) == (
        1,
        5,
        [],
    )


def test_nearly_every_entry_of_the_export_reads_with_a_typed_moment() -> None:
    reply, plain = _definition()
    questions, shape = form_of(reply)
    inputs = _inputs(plain)
    kinds = {q.title: asked for q, asked in zip(questions, inputs, strict=True)}
    action = next(
        key
        for key, asked in kinds.items()
        if asked["type"] == "dropdown"
        and all(action_of(a["answer"]) for a in asked["possible_answers"])
    )
    camera = next(
        key for key, asked in kinds.items() if asked["type"] == "text" and asked["is_title"]
    )
    mapping = [(action, VisitAnswerKind.ACTION), (camera, VisitAnswerKind.CAMERA)]
    mapping += [
        (key, VisitAnswerKind.DATE_AND_TIME)
        for key, asked in kinds.items()
        if asked["type"] in {"date", "time"}
    ][:2]
    rows = _export_rows()

    read = [entry_of(answers_of_row(row), mapping, shape) for row in rows]

    held = [entry for entry in read if entry is not None]
    timed = [entry for entry in held if entry.typed_moment is not None]
    assert len(held) >= 0.95 * len(rows)
    assert len(timed) >= 0.95 * len(held)
