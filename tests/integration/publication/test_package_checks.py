"""The validation of a package on disk against Camtrap DP 1.0.2 (QA-7, UC-11 E3).

Each test writes a package that follows the standard, breaks one thing in one file, and reads the
problems that the check reports. The check runs with every connection refused, so it reads the
copy of the standard that travels with PACHA and never an address (C17 of D-1066).
"""

import dataclasses
import json
import uuid
from pathlib import Path

import frictionless
import pytest

from pacha.publication.camtrap_dp import write_package
from pacha.publication.checks import Problem, validate_package
from pacha.publication.metadata import Licences, PublishedVersion
from pacha.publication.standard import DESCRIPTOR_FILE, Table
from pacha.shared_kernel.identifiers import PublishedPackageId
from pacha.shared_kernel.values import Interval
from tests.support.package_sources import (
    METADATA,
    START,
    deployment,
    medium,
    observation,
    sources,
)

pytestmark = pytest.mark.usefixtures("offline")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A package that follows the standard: two deployments, one medium and one observation."""
    write_package(tmp_path, sources(deployments=(deployment(1), deployment(2))), METADATA)
    return tmp_path


def _edit_descriptor(folder: Path, change: dict[str, object | None]) -> None:
    """Set each key of the descriptor to the given value, or delete it when the value is None."""
    path = folder / DESCRIPTOR_FILE
    descriptor = json.loads(path.read_text(encoding="utf-8"))
    for key, value in change.items():
        if value is None:
            del descriptor[key]
        else:
            descriptor[key] = value
    path.write_text(json.dumps(descriptor), encoding="utf-8")


def _resources_of(folder: Path) -> list[dict[str, object]]:
    """Read the resources that the descriptor of a written package lists, one for each table."""
    descriptor = json.loads((folder / DESCRIPTOR_FILE).read_text(encoding="utf-8"))
    return list(descriptor["resources"])


def _replace_in(folder: Path, table: Table, old: str, new: str) -> None:
    path = folder / table.file_name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_package_that_follows_the_standard_has_no_problem(folder: Path) -> None:
    assert validate_package(folder) == ()


def test_a_new_version_of_a_package_for_publication_has_no_problem(tmp_path: Path) -> None:
    first = PublishedPackageId(uuid.UUID(int=900))
    second = PublishedPackageId(uuid.UUID(int=901))
    made = dataclasses.replace(METADATA, published=PublishedVersion(second, "1.1", first))
    write_package(tmp_path, sources(), made)

    assert validate_package(tmp_path) == ()


def test_a_folder_without_a_descriptor_has_the_one_problem_that_it_cannot_be_read(
    tmp_path: Path,
) -> None:
    (problem,) = validate_package(tmp_path)

    assert (problem.file, problem.row) == (DESCRIPTOR_FILE, None)
    assert "cannot be read" in problem.message


def test_a_descriptor_that_is_no_json_has_the_one_problem_that_it_cannot_be_read(
    folder: Path,
) -> None:
    (folder / DESCRIPTOR_FILE).write_text("{ not json", encoding="utf-8")

    (problem,) = validate_package(folder)

    assert (problem.file, "cannot be read" in problem.message) == (DESCRIPTOR_FILE, True)


def test_a_descriptor_that_is_no_object_names_what_the_profile_and_the_resources_require(
    folder: Path,
) -> None:
    (folder / DESCRIPTOR_FILE).write_text("[]", encoding="utf-8")

    problems = validate_package(folder)

    assert {problem.file for problem in problems} == {DESCRIPTOR_FILE}
    assert {problem.field for problem in problems} >= {f"resources/{table}" for table in Table}


def test_a_descriptor_without_a_required_key_names_the_key(folder: Path) -> None:
    _edit_descriptor(folder, {"created": None})

    (problem,) = validate_package(folder)

    assert (problem.file, problem.row, problem.subject) == (DESCRIPTOR_FILE, None, None)
    assert "created" in problem.message


def test_a_contributor_with_a_role_outside_the_standard_is_named_by_its_path(folder: Path) -> None:
    _edit_descriptor(folder, {"contributors": [{"title": "Dana Whitfield", "role": "boss"}]})

    (problem,) = validate_package(folder)

    assert (problem.file, problem.field) == (DESCRIPTOR_FILE, "contributors/0/role")


def test_the_problems_of_the_descriptor_come_in_the_order_of_their_paths(folder: Path) -> None:
    _edit_descriptor(
        folder,
        {"temporal": {"start": "1 March 2025", "end": "2025-03-31"}, "taxonomic": [{}]},
    )

    problems = validate_package(folder)

    assert [problem.field for problem in problems] == ["taxonomic/0", "temporal/start"]


def test_a_resource_list_with_entries_that_are_no_objects_names_each_missing_table(
    folder: Path,
) -> None:
    _edit_descriptor(folder, {"resources": ["name", 7, None]})

    problems = validate_package(folder)

    assert {(p.field, p.message) for p in problems} >= {
        (f"resources/{table}", "the descriptor must list the resource") for table in Table
    }


def test_a_licence_with_no_name_is_named_by_its_path(folder: Path) -> None:
    made = dataclasses.replace(METADATA, licences=Licences(data="CC BY 4.0", media=""))
    write_package(folder, sources(), made)

    (problem,) = validate_package(folder)

    assert (problem.file, problem.field) == (DESCRIPTOR_FILE, "licenses/1/name")


def test_a_cell_with_accents_is_quoted_in_the_message_as_it_was_written(folder: Path) -> None:
    _replace_in(folder, Table.OBSERVATIONS, ",animal,", ",mamífero,")

    (problem,) = validate_package(folder)

    assert "mamífero" in problem.message


def test_a_table_that_is_not_utf_8_is_named_by_its_file(folder: Path) -> None:
    path = folder / Table.MEDIA.file_name
    path.write_bytes(path.read_bytes().replace(b"IMG_0001.JPG", "NIÑO.JPG".encode("latin-1")))

    problems = validate_package(folder)

    assert (problems[0].file, problems[0].row) == ("media.csv", None)
    assert "utf-8" in problems[0].message.lower()


def test_a_date_that_is_no_date_is_named_by_its_path(folder: Path) -> None:
    _edit_descriptor(folder, {"temporal": {"start": "1 March 2025", "end": "2025-03-31"}})

    (problem,) = validate_package(folder)

    assert problem.field == "temporal/start"


def test_a_resource_that_names_another_file_or_another_version_of_the_schema_is_named(
    folder: Path,
) -> None:
    resources = _resources_of(folder)
    resources[1]["path"] = "pictures.csv"
    resources[2]["schema"] = str(resources[2]["schema"]).replace("1.0.2", "1.0.1")
    _edit_descriptor(folder, {"resources": resources})

    problems = validate_package(folder)

    assert {problem.field for problem in problems if "must give" in problem.message} == {
        "resources/media",
        "resources/observations",
    }


def test_a_resource_that_declares_another_format_encoding_or_media_type_is_named_by_its_key(
    folder: Path,
) -> None:
    resources = _resources_of(folder)
    resources[0]["format"] = "tsv"
    resources[0]["encoding"] = "latin-1"
    resources[1]["mediatype"] = "text/plain"
    _edit_descriptor(folder, {"resources": resources})

    problems = validate_package(folder)

    assert {(problem.field, problem.message) for problem in problems} == {
        ("resources/deployments", "the resource deployments must give format csv"),
        ("resources/deployments", "the resource deployments must give encoding utf-8"),
        ("resources/media", "the resource media must give mediatype text/csv"),
    }


def test_a_resource_with_a_key_that_the_writer_does_not_declare_is_named_by_the_key(
    folder: Path,
) -> None:
    resources = _resources_of(folder)
    resources[2]["dialect"] = {"delimiter": ";"}
    _edit_descriptor(folder, {"resources": resources})

    (problem,) = validate_package(folder)

    assert (problem.file, problem.field) == (DESCRIPTOR_FILE, "resources/observations")
    assert problem.message == "the resource observations must not give dialect"


def test_an_error_of_the_package_itself_that_frictionless_reports_is_named_under_the_descriptor(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Frictionless reports no such error for a package built in code, so the test hands it one.
    broken = frictionless.Report.from_validation(
        errors=[frictionless.errors.PackageError(note="the package is broken")], time=0.0
    )
    monkeypatch.setattr(frictionless.Package, "validate", lambda _package: broken)

    (problem,) = validate_package(folder)

    assert (problem.file, problem.row, problem.field) == (DESCRIPTOR_FILE, None, None)
    assert "the package is broken" in problem.message


def test_a_deployment_id_that_repeats_is_named_at_its_row_with_its_deployment(folder: Path) -> None:
    _replace_in(folder, Table.DEPLOYMENTS, "ST02_R1", "ST01_R1")

    problems = validate_package(folder)

    assert {(p.file, p.row, p.subject) for p in problems} == {
        ("deployments.csv", 3, "deployment ST01_R1")
    }
    assert "deploymentID" in {p.field for p in problems}


def test_a_deployment_that_still_runs_is_named_for_the_end_that_the_standard_requires(
    folder: Path,
) -> None:
    running = dataclasses.replace(deployment(), period=Interval(START, None))
    write_package(folder, sources(deployments=(running,)), METADATA)

    (problem,) = [p for p in validate_package(folder) if p.file == "deployments.csv"]

    assert (problem.row, problem.field) == (2, "deploymentEnd")
    assert problem.subject == "deployment ST01_R1"


def test_a_required_cell_that_is_empty_is_named_at_its_column(folder: Path) -> None:
    held = sources(
        deployments=(
            dataclasses.replace(
                deployment(),
                station=dataclasses.replace(deployment().station, generalised_position=None),
            ),
        )
    )
    write_package(folder, held, METADATA)

    problems = [p for p in validate_package(folder) if p.file == "deployments.csv"]

    assert {p.field for p in problems} == {"latitude", "longitude"}
    assert {p.subject for p in problems} == {"deployment ST01_R1"}


def test_a_medium_of_a_deployment_that_no_row_lists_is_named_with_both(folder: Path) -> None:
    _replace_in(folder, Table.MEDIA, "ST01_R1", "ST99_R1")

    (problem,) = validate_package(folder)

    assert (problem.file, problem.row) == ("media.csv", 2)
    assert problem.subject == f"medium {medium().id} of deployment ST99_R1"


def test_an_observation_of_a_type_outside_the_standard_is_named_with_its_deployment(
    folder: Path,
) -> None:
    _replace_in(folder, Table.OBSERVATIONS, ",animal,", ",mammal,")

    (problem,) = validate_package(folder)

    assert (problem.file, problem.row, problem.field) == (
        "observations.csv",
        2,
        "observationType",
    )
    assert problem.subject == f"observation {observation().observation_id} of deployment ST01_R1"


def test_an_observation_of_a_medium_that_the_package_lacks_breaks_the_reference(
    folder: Path,
) -> None:
    _replace_in(folder, Table.OBSERVATIONS, "ST01_R1,,", "ST01_R1,no-such-medium,")

    problems = validate_package(folder)

    assert [(p.file, p.row, "foreign key" in p.message.lower()) for p in problems] == [
        ("observations.csv", 2, True)
    ]


def test_a_table_that_is_missing_is_named_by_its_file(folder: Path) -> None:
    (folder / Table.MEDIA.file_name).unlink()

    problems = validate_package(folder)

    assert [(p.file, p.row) for p in problems if p.file == "media.csv"] == [("media.csv", None)]


def test_a_table_with_a_header_that_differs_from_the_standard_is_named(folder: Path) -> None:
    _replace_in(folder, Table.MEDIA, "fileName", "fileTitle")

    problems = validate_package(folder)

    assert [(p.file, p.row) for p in problems] == [("media.csv", None)]
    assert "fileTitle" in problems[0].message or "fileName" in problems[0].message


def test_a_row_of_a_table_names_its_subject_only_for_the_rows_that_break_the_standard(
    folder: Path,
) -> None:
    write_package(folder, sources(media=(medium(1), medium(2), medium(3))), METADATA)
    _replace_in(
        folder,
        Table.MEDIA,
        f"{medium(2).id},ST01_R1,activityDetection",
        f"{medium(2).id},ST01_R1,flash",
    )

    (problem,) = validate_package(folder)

    assert problem.subject == f"medium {medium(2).id} of deployment ST01_R1"
    assert problem.row == 3


def test_a_package_names_the_problems_of_the_descriptor_before_those_of_the_tables(
    folder: Path,
) -> None:
    _edit_descriptor(folder, {"created": None})
    _replace_in(folder, Table.DEPLOYMENTS, "ST02_R1", "ST01_R1")

    files = [problem.file for problem in validate_package(folder)]

    assert files[0] == DESCRIPTOR_FILE
    assert set(files[1:]) == {"deployments.csv"}


def test_a_problem_is_a_value_that_names_where_the_package_breaks_the_standard(
    folder: Path,
) -> None:
    _replace_in(folder, Table.DEPLOYMENTS, ",10,", ",120,")

    (problem,) = validate_package(folder)

    assert isinstance(problem, Problem)
    assert problem.text.startswith("deployments.csv, row 2 (deployment ST01_R1), cameraTilt: ")
