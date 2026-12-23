"""Build the expected matrix by record type: whose record of each type may count.

The test of threat RF-6 checks the arrival check of every computer against this matrix (D-370,
QA-4). A record carries its type and its author, never the operation that made it, so a type
takes the roles of every operation whose contract lists it among its «records». The expected
matrix of the operations (``expected``) gives the roles of each one.

A module also writes some types under names of its own, such as ``VisitRemoval``. The matrix holds
a row for each of them too, so the test never asks the core's own table of these names
(``written_types``) who may write them, and a wrong line of that table fails the test.
"""

import json
from collections.abc import Iterable, Mapping
from functools import reduce
from operator import or_
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import Role
from tools.role_matrix.expected import ExpectedRow
from tools.role_matrix.use_cases import NOBODY, Callers

EXPECTED_RECORDS_FILE: Final = Path("tests/integration/security/expected_record_matrix.json")
# The records of the founding count only in the file that founds the organisation, before any role
# exists (UC-46). The founding therefore lets no member write a type later, and a second
# FoundingRecord counts from nobody (UC-10 E23).
_FOUNDING: Final = "found_organisation"


def record_authors(
    writers: Mapping[str, Iterable[str]], rows: Mapping[str, ExpectedRow]
) -> dict[str, Callers]:
    """Name the people whose record of each type may count.

    A type that one operation writes for a role and another for any person keeps both facts, since
    the second operation may act on its caller alone. For example, a coordinator changes any
    person's row, and every member changes her own display name, both with a Person record.

    Args:
        writers: The operations that write each record type, as ``writers_of`` gives them.
        rows: The expected row of each operation.

    Returns:
        For each type, the roles that its operations ask for, and whether one of them admits any
        person.
    """
    return {
        kind: reduce(
            or_, (_authors_through(rows[name]) for name in names if name != _FOUNDING), NOBODY
        )
        for kind, names in writers.items()
    }


def with_own_names(
    authors: Mapping[str, Callers], written_as: Mapping[str, Iterable[str]]
) -> dict[str, Callers]:
    """Add the row of each type that a module writes under a name of its own.

    Such a type takes the people of every contract type that it stands for: ``VisitRemoval`` takes
    those of «Visit». ``HeldField`` stands for «HeldField» and «ReviewBatch», so its wider row
    replaces the one that the contracts alone give.

    Args:
        authors: The people whose record of each contract type may count.
        written_as: The contract types that each such type stands for, as the core's table
            ``WRITTEN_AS`` gives them.

    Returns:
        The rows of the contract types and of the modules' own types.

    Raises:
        KeyError: When a type stands for a name that no contract writes.
    """
    own = {
        kind: reduce(or_, (authors[name] for name in names), NOBODY)
        for kind, names in written_as.items()
    }
    return {**authors, **own}


def _authors_through(row: ExpectedRow) -> Callers:
    # The row of an operation that any person may call lists the five roles too. Without them, the
    # roles of a type are the ones that its other operations ask for.
    return Callers(frozenset(), any_person=True) if row.callers.any_person else row.callers


def render_record_authors(authors: Mapping[str, Callers]) -> str:
    """Write the matrix as the data file that the test of threat RF-6 reads.

    The file holds the names of record types and roles only, since nothing private enters the
    repository (C22 of D-1066).

    Args:
        authors: The people whose record of each type may count.

    Returns:
        The file's JSON text, one line per type sorted by name, with its last line end.
    """
    lines = (
        f"  {json.dumps(kind)}: {json.dumps(_row_data(callers))}"
        for kind, callers in sorted(authors.items())
    )
    # One line per type keeps each change of a row to one line of the file's history.
    return "{\n" + ",\n".join(lines) + "\n}\n"


def _row_data(callers: Callers) -> dict[str, object]:
    return {
        "roles": [role.value for role in Role if role in callers.roles],
        "any_person": callers.any_person,
    }


def read_record_authors(path: Path) -> dict[str, Callers]:
    """Read the data file that ``render_record_authors`` writes.

    Args:
        path: The data file.

    Returns:
        The people whose record of each type may count.

    Raises:
        ValueError: When a row names a role outside the enumeration.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(kind): Callers(
            frozenset(Role(value) for value in row["roles"]), any_person=row["any_person"] is True
        )
        for kind, row in data.items()
    }
