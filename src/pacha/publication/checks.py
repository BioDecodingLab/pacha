"""Validate a package against Camtrap DP 1.0.2 without the network (QA-7, UC-11 main.4 and E3).

A package leaves PACHA only with zero problems. The check reads the package from disk, as a
person who receives it would, and runs three steps:

1. The descriptor ``datapackage.json`` against the profile of Camtrap DP, with ``jsonschema``.
   The profile refers to the Data Package profile and to a GeoJSON profile by web address, so the
   check registers the copies under those addresses, and no request leaves the computer.
2. Each resource of the descriptor against the entry that the writer declares for its table
   (``Table.resource``), whole. A receiver reads a table as its resource says, so a wrong
   ``format``, ``encoding`` or ``dialect`` there breaks the package even when the file is right.
3. The three tables against the standard's table schemas, with ``frictionless``, the validator
   that the standard names. The check hands it each resource as the writer declares it, with the
   schema address swapped for its copy, so ``frictionless`` reads no address either (C17 of
   D-1066).

``jsonschema`` checks a string format only when the library for it is installed. PACHA's lock
holds none of ``rfc3339-validator``, ``rfc3987`` and ``rfc3986-validator``, so step 1 skips the
format «date-time» of ``created`` and the format «uri» of ``profile``, ``project.path`` and
``homepage``. Nobody may rely on this check for those keys; the tests of the descriptor pin
``created`` and ``profile``.

Each problem names the file, the row and the column, and the deployment that the row belongs to,
because the coordinator fixes the package at that deployment (UC-11 E3).
"""

import csv
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import frictionless
import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from pacha.publication import standard
from pacha.publication.standard import DESCRIPTOR_FILE, Table

_SUBJECTS: Final = {
    Table.DEPLOYMENTS: ("deployment", "deploymentID"),
    Table.MEDIA: ("medium", "mediaID"),
    Table.OBSERVATIONS: ("observation", "observationID"),
}
"""The word that names a row of each table, and the column that holds its identifier."""


@dataclass(frozen=True, slots=True)
class Problem:
    """One place where a package breaks Camtrap DP.

    Attributes:
        file: The file of the package that holds the problem, such as «deployments.csv».
        row: The row of a table, counted as a spreadsheet counts it, so the first row of data is
            row 2 below the header; None for a problem of the descriptor or of a whole column.
        field: The column of a table, or the path in the descriptor, such as «contributors/0/role»;
            None for a problem of a whole file.
        subject: What the row describes, such as «deployment ST04_R1», or None when it names none.
        message: What breaks the standard, in the words of the validator.
    """

    file: str
    row: int | None
    field: str | None
    subject: str | None
    message: str

    @property
    def text(self) -> str:
        """Say the problem in one line, from where it sits to what breaks."""
        place = self.file
        if self.row is not None:
            place += f", row {self.row}"
        if self.subject is not None:
            place += f" ({self.subject})"
        if self.field is not None:
            place += f", {self.field}"
        return f"{place}: {self.message}"


def validate_package(folder: Path) -> tuple[Problem, ...]:
    """Validate a package folder against Camtrap DP 1.0.2.

    Args:
        folder: The folder of the package, with its descriptor and its three tables.

    Returns:
        Every problem that the check finds, descriptor first; empty when the package validates.
    """
    try:
        descriptor = json.loads((folder / DESCRIPTOR_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return (Problem(DESCRIPTOR_FILE, None, None, None, f"cannot be read as JSON: {error}"),)
    return (*_profile_problems(descriptor), *_table_problems(folder))


def _profile_problems(descriptor: object) -> list[Problem]:
    """Check the descriptor against the profile, then its resources against the standard."""
    registry = Registry().with_resources(
        (address, Resource.from_contents(document, default_specification=DRAFT4))
        for address, document in (
            (standard.DATA_PACKAGE_ADDRESS, standard.data_package_profile()),
            (standard.GEOJSON_ADDRESS, standard.geojson_profile()),
        )
    )
    validator = jsonschema.Draft4Validator(
        standard.profile(), registry=registry, format_checker=jsonschema.FormatChecker()
    )
    errors = sorted(validator.iter_errors(descriptor), key=lambda item: list(map(str, item.path)))
    found = [
        Problem(DESCRIPTOR_FILE, None, "/".join(map(str, error.path)) or None, None, error.message)
        for error in errors
    ]
    return [*found, *_resource_problems(descriptor)]


def _resource_problems(descriptor: object) -> list[Problem]:
    """Check that the descriptor declares each table as the writer does, key by key."""
    listed = _resources_by_name(descriptor)
    problems = []
    for table in Table:
        resource = listed.get(table.value)
        if resource is None:
            problems.append(_resource_problem(table, "the descriptor must list the resource"))
            continue
        declared = table.resource
        problems.extend(
            _resource_problem(table, f"the resource {table.value} must give {key} {expected}")
            for key, expected in declared.items()
            if resource.get(key) != expected
        )
        problems.extend(
            _resource_problem(table, f"the resource {table.value} must not give {key}")
            for key in resource
            if key not in declared
        )
    return problems


def _resource_problem(table: Table, message: str) -> Problem:
    return Problem(DESCRIPTOR_FILE, None, f"resources/{table.value}", None, message)


def _resources_by_name(descriptor: object) -> Mapping[str, Mapping[str, object]]:
    """Index the descriptor's resources by name, skipping any entry that is no object."""
    resources = descriptor.get("resources") if isinstance(descriptor, dict) else None
    items = resources if isinstance(resources, list) else []
    return {str(item["name"]): item for item in items if isinstance(item, dict) and "name" in item}


def _table_problems(folder: Path) -> list[Problem]:
    """Validate the three tables with frictionless, each as its resource declares it."""
    package = frictionless.Package.from_descriptor(
        {
            "name": "camtrap-dp",
            "profile": "tabular-data-package",
            "resources": [
                {**table.resource, "schema": standard.table_schema(table)} for table in Table
            ],
        },
        basepath=str(folder),
    )
    report = package.validate()
    # The package above is built in code, so frictionless reports no error of the package itself
    # today. The next statement stays as a guard: a package leaves only with zero problems
    # (QA-7), so an error that a later version of frictionless reports must never go unseen.
    problems = [
        Problem(DESCRIPTOR_FILE, None, None, None, error.message) for error in report.errors
    ]
    for task in report.tasks:
        table = Table(task.name)
        errors = [(_row_of(error), error) for error in task.errors]
        subjects = _subjects(folder, table, {row for row, _ in errors if row is not None})
        problems.extend(
            Problem(
                table.file_name,
                row,
                getattr(error, "field_name", None),
                subjects.get(row) if row is not None else None,
                error.message,
            )
            for row, error in errors
        )
    return problems


def _row_of(error: frictionless.Error) -> int | None:
    """Give the row that an error of a table sits in; a label error sits in the header, in none."""
    return getattr(error, "row_number", None)


def _subjects(folder: Path, table: Table, rows: Collection[int]) -> Mapping[int, str]:
    """Name what each of the given rows of a table describes, reading the table once."""
    if not rows:
        return {}
    word, column = _SUBJECTS[table]
    found: dict[int, str] = {}
    with (folder / table.file_name).open(encoding="utf-8", newline="") as handle:
        for number, record in enumerate(csv.DictReader(handle), start=2):
            if number in rows:
                found[number] = _subject(word, record, column, table)
    return found


def _subject(word: str, record: Mapping[str, str | None], column: str, table: Table) -> str:
    """Name a row by its identifier and, for a medium or an observation, by its deployment."""
    name = f"{word} {record.get(column)}"
    if table is Table.DEPLOYMENTS:
        return name
    return f"{name} of deployment {record.get('deploymentID')}"
