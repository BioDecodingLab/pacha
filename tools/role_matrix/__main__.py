"""Write the role matrices from the design: python -m tools.role_matrix DESIGN.

DESIGN is the design folder that holds p4/design/contracts_*.json, ssd/ops_catalog.json and
in/uc/UC-xx.md. The command runs from the repository's root and takes each operation's actor from
tools/skeletons/operations.json. It writes four files:

- src/pacha/synchronisation/role_matrix.py, the matrix that the enforcement point reads;
- src/pacha/synchronisation/act_writers.py, the operations that write each record type, which the
  arrival check of acts reads beside the matrix;
- tests/integration/security/expected_role_matrix.json, the matrix that the test of threat LA-6
  checks every reply against;
- tests/integration/security/expected_record_matrix.json, the same rows by record type, which the
  test of threat RF-6 checks every verdict on a record against. A type that a module writes under
  a name of its own takes the rows of the contract types that written_types.py gives it.

The command then names each precondition on roles that stays in its operation, each
contradiction between a contract and its use cases, and each operation that any person may call.
"""

import sys
from collections.abc import Sequence
from pathlib import Path

from pacha.synchronisation.written_types import WRITTEN_AS
from tools.role_matrix import (
    MATRIX_FILE,
    kept_by_operations,
    matrix_of,
    read_actors,
    read_contracts,
    render,
)
from tools.role_matrix.expected import (
    EXPECTED_FILE,
    Source,
    code_matrix,
    describe,
    expected_matrix,
    read_catalog,
    render_expected,
)
from tools.role_matrix.expected_records import (
    EXPECTED_RECORDS_FILE,
    record_authors,
    render_record_authors,
    with_own_names,
)
from tools.role_matrix.use_cases import read_use_cases
from tools.role_matrix.writers import WRITERS_FILE, render_writers, writers_of
from tools.skeletons.output import formatted


def main(arguments: Sequence[str]) -> int:
    """Read the design and write the matrices and the table of writers.

    Args:
        arguments: The design folder, as the only argument.

    Returns:
        0 once every file is written, 2 when the arguments are wrong.
    """
    if len(arguments) != 1 or arguments[0].startswith("-"):
        sys.stderr.write(f"{__doc__.splitlines()[0]}\n")
        return 2
    root = Path.cwd()
    design = Path(arguments[0]).expanduser()
    contracts = read_contracts(design)
    actors = read_actors(root)
    expected = expected_matrix(read_catalog(design), contracts, actors, read_use_cases(design))
    matrix = code_matrix(expected, matrix_of(contracts, actors))
    (root / MATRIX_FILE).write_text(formatted(str(MATRIX_FILE), render(matrix)), encoding="utf-8")
    (root / EXPECTED_FILE).write_text(render_expected(expected.rows), encoding="utf-8")
    writers = writers_of(contracts)
    (root / WRITERS_FILE).write_text(
        formatted(str(WRITERS_FILE), render_writers(writers)), encoding="utf-8"
    )
    authors = with_own_names(record_authors(writers, expected.rows), WRITTEN_AS)
    (root / EXPECTED_RECORDS_FILE).write_text(render_record_authors(authors), encoding="utf-8")
    kept = kept_by_operations(contracts, actors)
    open_to_all = sorted(
        operation
        for operation, row in expected.rows.items()
        if row.callers.any_person and row.source is not Source.NO_PERSON
    )
    without_person = sorted(
        operation for operation, row in expected.rows.items() if row.source is Source.NO_PERSON
    )
    out = sys.stdout
    out.write(f"{MATRIX_FILE}: {len(matrix)} operations ask for a role\n")
    out.write(f"{EXPECTED_FILE}: {len(expected.rows)} operations\n")
    out.write(f"{EXPECTED_RECORDS_FILE}: {len(authors)} record types\n")
    out.write(f"Preconditions on roles that stay in their operations: {len(kept)}\n")
    out.writelines(f"  {precondition}\n" for precondition in kept)
    out.write(
        f"Contradictions between a contract and its use cases: {len(expected.contradictions)}\n"
    )
    out.writelines(
        f"  {found.operation}: contract {describe(found.contract)}, use cases "
        f"{describe(found.use_cases)}, kept {describe(found.kept)}\n"
        for found in expected.contradictions
    )
    out.write(f"Operations that any person may call: {len(open_to_all)}\n")
    out.writelines(f"  {operation}\n" for operation in open_to_all)
    out.write(f"Operations that take no person: {len(without_person)}\n")
    out.writelines(f"  {operation}\n" for operation in without_person)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
