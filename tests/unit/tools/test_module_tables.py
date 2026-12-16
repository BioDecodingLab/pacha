"""Tests of tools/module_tables: the rules that turn the class diagrams into each module's tables.

The rules run on small invented class diagrams, so each rule fails here before it reaches a
module's file. The last tests check that each module's additions follow their tables' names and
that the committed tables.py of every module equals a new run over the committed extract, so a
hand edit or a stale file fails the pull request. They also check that the command takes exactly
one source of the class diagrams: the design folder or the committed extract.
"""

import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

import pytest

from pacha.shared_kernel.bus import CHECKPOINT_TABLE, REACTIONS_TABLE, SUBSCRIBER_STATEMENTS
from pacha.shared_kernel.files import Module
from tools.module_tables import rules
from tools.module_tables.__main__ import main
from tools.module_tables.additions import ADDITIONS, KeptForCoordinators
from tools.module_tables.design import (
    EXTRACT,
    DesignError,
    from_json,
    module_design,
    read_design,
    snake,
    to_json,
)
from tools.module_tables.render import generated_files
from tools.module_tables.rules import PlanError, column_type, plan, statements

REPOSITORY = Path(__file__).resolve().parents[3]

# The rule tests plan a module whose code adds no table, so that the additions of a real module
# never enter a test's diagram; the additions have tests of their own.
BARE = next(module for module in Module if module not in ADDITIONS)

type Diagram = Mapping[str, object]


def _entity(name: str, *attributes: tuple[str, str], abstract: bool = False) -> Diagram:
    return {
        "name": name,
        "stereotype": "entity",
        "abstract": abstract,
        "attributes": [{"name": key, "type": value} for key, value in attributes],
    }


def _link(
    code: str,
    classes: tuple[str, str],
    ends: tuple[str, str, str, str],
    note: str,
    qualifiers: tuple[str | None, str | None] = (None, None),
) -> dict[str, object]:
    a, b = classes
    a_role, a_mult, b_role, b_mult = ends
    end_a: dict[str, str] = {"role": a_role, "mult": a_mult}
    end_b: dict[str, str] = {"role": b_role, "mult": b_mult}
    for end, qualifier in zip((end_a, end_b), qualifiers, strict=True):
        if qualifier is not None:
            end["qualifier"] = qualifier
    return {"model": code, "a": a, "b": b, "end_a": end_a, "end_b": end_b, "implementation": note}


def _columns(diagram: Diagram) -> dict[str, list[tuple[str, str, int, int]]]:
    """Run the planned statements in SQLite and read each table's columns back."""
    texts = statements(plan(module_design(BARE, [diagram])))
    with closing(sqlite3.connect(":memory:")) as memory:
        for text in texts:
            memory.execute(text)
        # Every file carries the two tables of its subscriber, which a test of their own covers.
        names = [
            row[0]
            for row in memory.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
            if row[0] not in {CHECKPOINT_TABLE, REACTIONS_TABLE}
        ]
        return {
            name: [
                (column, kind, not_null, key)
                for _, column, kind, not_null, _, key in memory.execute(
                    f"PRAGMA table_info({json.dumps(name)})"
                )
            ]
            for name in names
        }


def _indexes(diagram: Diagram) -> list[str]:
    texts = statements(plan(module_design(BARE, [diagram])))
    return [text.split('"')[1] for text in texts if text.startswith("CREATE INDEX")]


ROW = "The record names the other end; the row keeps its identifier (D-265, D-1057)."


def test_a_design_name_becomes_snake_case() -> None:
    assert [snake(name) for name in ("FieldOfASequence", "keptAnswers", "serial_number")] == [
        "field_of_a_sequence",
        "kept_answers",
        "serial_number",
    ]


@pytest.mark.parametrize(
    ("design_type", "column"),
    [
        ("str", ("TEXT", False)),
        ("Optional[str]", ("TEXT", True)),
        ("bool", ("INTEGER", False)),
        ("int", ("INTEGER", False)),
        ("Duration", ("INTEGER", False)),
        ("Optional[Duration]", ("INTEGER", True)),
        ("RuleVersionNumber", ("INTEGER", False)),
        ("float", ("REAL", False)),
        ("DateTime", ("TEXT", False)),
        ("PersonId", ("TEXT", False)),
        ("Interval[DateTime]", ("TEXT", False)),
        ("frozenset[PersonId]", ("TEXT", False)),
    ],
)
def test_each_design_type_takes_its_sqlite_type(design_type: str, column: tuple[str, bool]) -> None:
    assert column_type(design_type) == column


def test_an_entity_class_becomes_a_table_with_an_id_and_a_column_per_attribute() -> None:
    diagram = {
        "classes": [
            _entity(
                "Camera", ("identifier", "str"), ("comment", "Optional[str]"), ("lost", "bool")
            ),
            {"name": "FieldRegister", "stereotype": "service", "attributes": []},
        ]
    }

    assert _columns(diagram) == {
        "camera": [
            ("id", "TEXT", 1, 1),
            ("identifier", "TEXT", 1, 0),
            ("comment", "TEXT", 0, 0),
            ("lost", "INTEGER", 1, 0),
        ]
    }


def test_a_mandatory_column_that_only_coordinators_read_admits_null(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A member's computer keeps a habitat's number without its name (D-999). The test names
    # that column for the module it plans, since the rule tests plan a module without additions.
    kept = (KeptForCoordinators("habitat", "name", "D-999"),)
    monkeypatch.setattr(rules, "KEPT_FOR_COORDINATORS", {BARE: kept})
    diagram = {"classes": [_entity("Habitat", ("number", "int"), ("name", "str"))]}

    assert _columns(diagram) == {
        "habitat": [
            ("id", "TEXT", 1, 1),
            ("number", "INTEGER", 1, 0),
            ("name", "TEXT", 0, 0),
        ]
    }


def test_every_file_ends_with_the_tables_of_its_subscriber_checkpoint_and_reactions() -> None:
    texts = statements(
        plan(module_design(Module.MEDIA, [{"classes": [_entity("Card", ("lost", "bool"))]}]))
    )

    assert texts[-2:] == SUBSCRIBER_STATEMENTS
    assert all(texts.count(statement) == 1 for statement in SUBSCRIBER_STATEMENTS)


def test_a_bool_column_admits_only_0_and_1() -> None:
    texts = statements(
        plan(module_design(Module.MEDIA, [{"classes": [_entity("Card", ("lost", "bool"))]}]))
    )

    with closing(sqlite3.connect(":memory:")) as memory:
        memory.execute(texts[0])
        memory.execute("INSERT INTO card VALUES ('a', 1)")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            memory.execute("INSERT INTO card VALUES ('b', 2)")


@pytest.mark.parametrize(
    ("ends", "holder", "column"),
    [
        (("visit", "1", "photos", "*"), "photo", ("visit", "TEXT", 1, 0)),
        (("visits", "*", "photo", "0..1"), "visit", ("photo", "TEXT", 0, 0)),
        (("visit", "1", "photo", "0..1"), "photo", ("visit", "TEXT", 1, 0)),
        (("visit", "0..1", "photo", "1"), "visit", ("photo", "TEXT", 1, 0)),
        (("visit", "0..1", "photo", "0..1"), "photo", ("visit", "TEXT", 0, 0)),
    ],
)
def test_a_link_goes_to_the_many_end_then_the_optional_end_named_by_the_other_role(
    ends: tuple[str, str, str, str], holder: str, column: tuple[str, str, int, int]
) -> None:
    diagram = {
        "classes": [_entity("Visit"), _entity("Photo")],
        "associations": [_link("A1", ("Visit", "Photo"), ends, ROW)],
    }

    columns = _columns(diagram)

    assert columns[holder][-1] == column
    assert len(columns["visit"]) + len(columns["photo"]) == 3
    assert _indexes(diagram) == [f"{holder}_by_{column[0]}"]


def test_a_link_that_an_attribute_already_keeps_adds_no_column() -> None:
    diagram = {
        "classes": [_entity("Visit"), _entity("Photo", ("visit", "VisitId"))],
        "associations": [_link("A1", ("Visit", "Photo"), ("visit", "1", "photos", "*"), ROW)],
    }

    assert [column[0] for column in _columns(diagram)["photo"]] == ["id", "visit"]


def test_a_link_between_two_many_ends_becomes_a_table_of_pairs() -> None:
    diagram = {
        "classes": [_entity("Survey"), _entity("Deployment"), _entity("Field")],
        "associations": [
            _link("A2", ("Survey", "Deployment"), ("surveys", "*", "deployments", "*"), ROW),
            _link("A3", ("Field", "Field"), ("dependsOn", "*", "dependents", "*"), ROW),
        ],
    }

    columns = _columns(diagram)

    assert columns["survey_deployments"] == [
        ("survey", "TEXT", 1, 1),
        ("deployment", "TEXT", 1, 2),
    ]
    assert [column[0] for column in columns["field_dependents"]] == ["depends_on", "dependents"]


def test_a_table_of_linked_pairs_follows_its_note_whatever_the_ends() -> None:
    note = "A table of linked pairs in the module's SQLite file, the book's association proxy."
    diagram = {
        "classes": [_entity("Purpose"), _entity("Visit")],
        "associations": [_link("A47", ("Purpose", "Visit"), ("purposes", "*", "visit", "1"), note)],
    }

    assert "purpose_visit" in _columns(diagram)


def test_an_association_class_keeps_both_ends_in_its_own_table() -> None:
    link = _link("A64", ("Media", "Place"), ("media", "*", "places", "*"), ROW)
    diagram = {
        "classes": [_entity("Media"), _entity("Place"), _entity("Copy", ("verified", "bool"))],
        "associations": [{**link, "assoc_class": "Copy"}],
    }

    columns = _columns(diagram)

    assert [column[0] for column in columns["copy"]] == ["id", "verified", "media", "place"]
    assert set(columns) == {"media", "place", "copy"}


def test_an_unknown_association_class_is_refused() -> None:
    link = _link("A64", ("Media", "Place"), ("media", "*", "places", "*"), ROW)
    diagram = {
        "classes": [_entity("Media"), _entity("Place")],
        "associations": [{**link, "assoc_class": "Copy"}],
    }

    with pytest.raises(PlanError, match="association class Copy"):
        plan(module_design(Module.MEDIA, [diagram]))


def test_a_derived_link_or_a_link_to_a_service_keeps_nothing() -> None:
    diagram = {
        "classes": [
            _entity("Visit"),
            _entity("Photo"),
            {"name": "Register", "stereotype": "service"},
        ],
        "associations": [
            _link(
                "A1",
                ("Visit", "Photo"),
                ("visit", "1", "photos", "*"),
                "Derived: computed (D-235).",
            ),
            _link("store", ("Register", "Photo"), ("register", "1", "photos", "*"), ROW),
        ],
    }

    assert _columns(diagram) == {"photo": [("id", "TEXT", 1, 1)], "visit": [("id", "TEXT", 1, 1)]}


def test_a_qualifier_adds_its_column_and_indexes_it_with_the_link() -> None:
    ends = ("calibration", "1", "average", "0..1")
    link = _link("A123", ("Calibration", "Average"), ends, ROW, ("role: Role", None))
    diagram = {"classes": [_entity("Calibration"), _entity("Average")], "associations": [link]}

    assert [column[0] for column in _columns(diagram)["average"]] == ["id", "calibration", "role"]
    assert _indexes(diagram) == ["average_by_calibration_role"]


def test_a_qualifier_of_the_service_indexes_the_columns_that_it_names() -> None:
    qualifier = "CardId, label, importedBy; a partition"
    ends = ("register", "1", "cards", "*")
    store = _link("store", ("Register", "Card"), ends, "The Card rows.", (None, qualifier))
    diagram = {
        "classes": [_entity("Card", ("label", "str"), ("imported_by", "PersonId"))],
        "associations": [store],
    }

    assert _indexes(diagram) == ["card_by_imported_by", "card_by_label"]


def test_an_addition_brings_its_table_and_the_indexes_it_names() -> None:
    texts = statements(plan(module_design(Module.FIELD_REGISTER, [{"classes": []}])))

    created = [text.split('"')[1] for text in texts if text.startswith("CREATE")]
    assert {"medium_placement", "medium_placement_by_medium"} <= set(created)


def test_an_identifier_of_another_module_becomes_a_column_once() -> None:
    diagram = {
        "classes": [_entity("Camera", ("organisation", "OrganisationId")), _entity("Station")],
        "foreign": [
            {"model": "A177", "local": "Camera", "kept_as": "organisation: OrganisationId"},
            {"model": "A178", "local": "Station", "kept_as": "organisation: OrganisationId"},
            {"model": "A210", "local": "Station", "kept_as": "current model: a map kept elsewhere"},
        ],
    }

    columns = _columns(diagram)

    assert [column[0] for column in columns["camera"]] == ["id", "organisation"]
    assert [column[0] for column in columns["station"]] == ["id", "organisation"]


def test_a_kind_keeps_its_own_attributes_and_the_id_of_its_general_row() -> None:
    diagram = {
        "classes": [
            _entity("Media", ("taken_at", "DateTime"), abstract=True),
            _entity("CardMedium", ("file_name", "str")),
        ],
        "generalizations": [{"general": "Media", "specific": ["CardMedium"]}],
    }

    design = module_design(Module.MEDIA, [diagram])
    texts = statements(plan(design))

    assert [entity.general for entity in design.classes] == ["Media", None]
    assert "-- the identifier of its Media row" in texts[0]
    assert [column[0] for column in _columns(diagram)["card_medium"]] == ["id", "file_name"]


def test_two_diagrams_of_one_module_merge_their_classes_and_links() -> None:
    first = {
        "classes": [_entity("Batch", ("code", "str"))],
        "associations": [_link("A1", ("Batch", "Batch"), ("parent", "0..1", "children", "*"), ROW)],
    }
    second = {
        "classes": [_entity("Batch", ("code", "str"), ("survey", "Optional[SurveyId]"))],
        "associations": [
            _link("A1", ("Batch", "Batch"), ("parent", "0..1", "children", "*"), "Other.")
        ],
    }

    design = module_design(Module.ANNOTATION, [first, second])

    assert [attribute.name for attribute in design.classes[0].attributes] == ["code", "survey"]
    assert len(design.links) == 1


@pytest.mark.parametrize(
    ("second", "problem"),
    [
        ({"classes": [_entity("Batch", ("code", "int"))]}, "two types"),
        (
            {
                "classes": [_entity("Batch", ("code", "str"))],
                "associations": [_link("A1", ("Batch", "Batch"), ("up", "1", "down", "*"), ROW)],
            },
            "two different ends",
        ),
        (
            {"generalizations": [{"general": "Other", "specific": ["Batch"]}]},
            "a kind of two classes",
        ),
    ],
)
def test_two_diagrams_that_contradict_each_other_are_refused(second: Diagram, problem: str) -> None:
    first = {
        "classes": [_entity("Batch", ("code", "str")), _entity("Other"), _entity("General")],
        "associations": [_link("A1", ("Batch", "Batch"), ("parent", "0..1", "children", "*"), ROW)],
        "generalizations": [{"general": "General", "specific": ["Batch"]}],
    }

    with pytest.raises(DesignError, match=problem):
        module_design(Module.ANNOTATION, [first, second])


def test_two_items_that_would_share_a_table_are_refused() -> None:
    diagram = {
        "classes": [_entity("Survey"), _entity("Deployment"), _entity("SurveyDeployments")],
        "associations": [
            _link("A2", ("Survey", "Deployment"), ("surveys", "*", "deployments", "*"), ROW)
        ],
    }

    with pytest.raises(PlanError, match="survey_deployments"):
        plan(module_design(BARE, [diagram]))


def test_a_long_note_moves_above_its_column() -> None:
    long_type = "frozenset[" + "VeryLongIdentifierName" * 3 + "]"
    texts = statements(
        plan(module_design(Module.MEDIA, [{"classes": [_entity("Card", ("tags", long_type))]}]))
    )

    assert f'  -- {long_type}\n  "tags" TEXT NOT NULL\n' in texts[0]
    assert max(len(line) for line in texts[0].splitlines()) <= len(f"  -- {long_type}")


def test_the_design_folder_gives_one_design_per_module(tmp_path: Path) -> None:
    folder = tmp_path / "p4" / "design"
    folder.mkdir(parents=True)
    diagram = {"module": "BC5", "classes": [_entity("Card")]}
    (folder / "dcd_BC5.json").write_text(json.dumps(diagram), encoding="utf-8")

    designs = read_design(tmp_path)

    assert [design.module for design in designs] == list(Module)
    assert [entity.name for entity in designs[4].classes] == ["Card"]
    assert from_json(to_json(designs)) == designs


@pytest.mark.parametrize("module", list(ADDITIONS))
def test_each_module_lists_its_additions_in_the_order_of_their_tables(module: Module) -> None:
    tables = [addition.table for addition in ADDITIONS[module]]

    # Two additions of one table give equal names, so only a table out of its place makes the
    # lists differ.
    assert tables == sorted(tables)


def test_every_module_tables_file_equals_a_new_run_over_the_extract() -> None:
    designs = from_json(EXTRACT.read_text(encoding="utf-8"))

    for path, text in generated_files(designs):
        assert (REPOSITORY / path).read_text(encoding="utf-8") == text, (
            f"{path} differs from a new run; run python -m tools.module_tables --extract"
        )


@pytest.mark.parametrize(
    "design_folder", [None, "design"], ids=["without PACHA_DESIGN", "with an empty design folder"]
)
def test_the_command_with_extract_writes_every_tables_file_from_the_committed_extract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, design_folder: str | None
) -> None:
    # A command that needed a design folder would stop without PACHA_DESIGN, and one that read a
    # folder without class diagrams would write tables without the diagrams' classes.
    monkeypatch.delenv("PACHA_DESIGN", raising=False)
    if design_folder is not None:
        monkeypatch.setenv("PACHA_DESIGN", str(tmp_path / design_folder))
    for module in Module:
        (tmp_path / "src" / "pacha" / str(module)).mkdir(parents=True)
    # Ruff formats every file before the command would save the extract, so a rewrite of the
    # extract, even with the same bytes, would change its time.
    extract_changed_at = EXTRACT.stat().st_mtime_ns

    status = main(["--root", str(tmp_path), "--extract"])

    assert status == 0
    for module in Module:
        path = Path("src") / "pacha" / str(module) / "tables.py"
        assert (tmp_path / path).read_bytes() == (REPOSITORY / path).read_bytes(), path
    assert EXTRACT.stat().st_mtime_ns == extract_changed_at


@pytest.mark.parametrize(
    "arguments", [[], ["--design", "design", "--extract"]], ids=["no source", "both sources"]
)
def test_the_command_stops_with_its_usage_unless_it_has_exactly_one_source_of_the_diagrams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    monkeypatch.delenv("PACHA_DESIGN", raising=False)

    with pytest.raises(SystemExit) as stop:
        main(["--root", str(tmp_path), *arguments])

    assert stop.value.code == 2
    assert not list(tmp_path.iterdir())
