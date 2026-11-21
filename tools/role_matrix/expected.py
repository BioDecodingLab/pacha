"""Build the expected role matrix: who may call each operation, and which design file says so.

The local API's test of threat LA-6 checks every reply against this matrix (QA-5). The planner
gave each operation its row from two sources, under D-1114 and reopenable:

1. A contract's precondition on the actor's roles in force, such as «The actor holds the
   coordinator role in force» of create_person, names the operation's roles.
2. Every other operation takes the actors of the flows that call it (``use_cases``).

Where a contract admits a person whom the use cases do not name, the row keeps the stricter
source and the command names the contradiction for the planner. Where the use cases name more
people than the contract, the row keeps the contract, and the command names nothing. An
operation that takes no person keeps no row: it comes before sign-up, for a computer, or from the
Clock, so no role can be checked.
"""

import itertools
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import Role
from tools.role_matrix import kept_by_operations, matrix_of
from tools.role_matrix.use_cases import EVERYONE, Callers, UseCase, callers_of

EXPECTED_FILE: Final = Path("tests/integration/security/expected_role_matrix.json")
CATALOG: Final = Path("ssd/ops_catalog.json")


class Source(StrEnum):
    """The design file that gives an operation its row."""

    CONTRACT = "contract"
    USE_CASES = "use cases"
    NO_PERSON = "no person"


@dataclass(frozen=True, slots=True)
class ExpectedRow:
    """Who may call one operation, and where the design says so.

    Attributes:
        callers: The people whom the enforcement point lets through.
        source: The design file that gives the row.
    """

    callers: Callers
    source: Source


@dataclass(frozen=True, slots=True)
class Contradiction:
    """An operation whose contract admits a person whom its use cases do not name.

    An operation whose use cases name more people than its contract is no contradiction: its row
    keeps the contract, such as create_survey, which UC-35 gives to every role.

    Attributes:
        operation: The catalog's name of the operation.
        contract: The people whom the contract's preconditions let through.
        use_cases: The actors of the flows that call the operation.
        kept: The row that the matrix keeps.
    """

    operation: str
    contract: Callers
    use_cases: Callers
    kept: Callers


@dataclass(frozen=True, slots=True)
class ExpectedMatrix:
    """The rows of every operation, and the contradictions that the planner reads.

    Attributes:
        rows: The row of each operation, by the catalog's name.
        contradictions: The operations whose two sources disagree, in the catalog's order.
    """

    rows: Mapping[str, ExpectedRow]
    contradictions: Sequence[Contradiction]


def expected_matrix(
    catalog: Mapping[str, Sequence[str]],
    contracts: Sequence[Mapping[str, object]],
    actors: Mapping[str, str | None],
    use_cases: Mapping[str, UseCase],
) -> ExpectedMatrix:
    """Give each operation of the catalog its row.

    Args:
        catalog: The flows' steps that call each operation, by the operation's name.
        contracts: The contracts, as ``read_contracts`` gives them.
        actors: The acting person's parameter of each operation, as ``read_actors`` gives them.
        use_cases: The actors of each use case, as ``read_use_cases`` gives them.

    Returns:
        One row per operation of the catalog, with the contradictions found.
    """
    asked = matrix_of(contracts, actors)
    # A role precondition that depends on the input, such as «member = holder or a coordinator»
    # of list_open_assignments, lets any person through on the contract alone.
    conditional = {entry.split()[0] for entry in kept_by_operations(contracts, actors)}
    rows: dict[str, ExpectedRow] = {}
    contradictions: list[Contradiction] = []
    for operation, calls in catalog.items():
        if actors.get(operation) is None:
            rows[operation] = ExpectedRow(EVERYONE, Source.NO_PERSON)
            continue
        named = callers_of(calls, use_cases)
        if operation in asked:
            contract = Callers(_alone(asked[operation]))
        elif operation in conditional:
            contract = EVERYONE
        else:
            rows[operation] = ExpectedRow(named, Source.USE_CASES)
            continue
        row = _stricter(contract, named)
        rows[operation] = row
        if row.callers != contract or not _within(contract, named):
            contradictions.append(Contradiction(operation, contract, named, row.callers))
    return ExpectedMatrix(rows, contradictions)


def _alone(sets: Iterable[frozenset[Role]]) -> frozenset[Role]:
    # The test's callers hold one role each, so a row admits a role that meets every set alone.
    needed = tuple(sets)
    return frozenset(role for role in Role if all(role in roles for roles in needed))


def _within(narrow: Callers, wide: Callers) -> bool:
    # Each kind of person in the narrow row must hold every role of some kind in the wide row.
    return wide.any_person or (
        not narrow.any_person
        and all(any(kind <= person for kind in wide.kinds) for person in narrow.kinds)
    )


def _stricter(contract: Callers, named: Callers) -> ExpectedRow:
    if _within(contract, named):
        return ExpectedRow(contract, Source.CONTRACT)
    if _within(named, contract):
        return ExpectedRow(named, Source.USE_CASES)
    # Neither row holds the other, so the matrix keeps the roles that both name. When they share
    # none, the contract wins, since a row that admits nobody would stop the act for every person.
    shared = contract.roles & named.roles
    return ExpectedRow(Callers(shared or contract.roles), Source.CONTRACT)


def code_matrix(
    expected: ExpectedMatrix,
    asked: Mapping[str, tuple[frozenset[Role], ...]],
) -> dict[str, tuple[frozenset[Role], ...]]:
    """Give the rows of the code's role matrix that make the enforcement point follow ``expected``.

    Args:
        expected: The expected matrix.
        asked: The rows that the contracts give, as ``matrix_of`` gives them, so a row keeps
            each set of roles that its contract asks for.

    Returns:
        The sets of roles of each operation that some person may not call, sorted by name.
    """
    matrix: dict[str, tuple[frozenset[Role], ...]] = {}
    for operation, row in expected.rows.items():
        if row.callers.any_person:
            continue
        sets = asked.get(operation)
        if sets is not None and Callers(_alone(sets)) == row.callers:
            matrix[operation] = sets
        else:
            matrix[operation] = _sets_of(row.callers)
    return dict(sorted(matrix.items()))


def _sets_of(callers: Callers) -> tuple[frozenset[Role], ...]:
    # The code's row asks for one role of every set. A row of several kinds of person therefore
    # becomes every way to pick one role of each kind: an annotator, or a coordinator who also
    # holds the expert role, asks for the annotator or the coordinator, and the annotator or the
    # expert. A pick that holds a smaller pick asks for nothing more.
    picks = {frozenset(pick) for pick in itertools.product(*map(_ordered, callers.kinds))}
    smallest = [pick for pick in picks if not any(other < pick for other in picks)]
    return tuple(sorted(smallest, key=_rank))


def _ordered(roles: frozenset[Role]) -> list[Role]:
    return sorted(roles, key=list(Role).index)


def _rank(roles: frozenset[Role]) -> list[int]:
    # Rows and reports list roles in the enumeration's order, as the code's matrix does.
    return [list(Role).index(role) for role in _ordered(roles)]


def read_catalog(design: Path) -> dict[str, list[str]]:
    """Read the flows' steps that call each operation of the catalog.

    Args:
        design: The design folder, which holds ``ssd/ops_catalog.json``.

    Returns:
        The ``called_by`` list of each operation, by its name, in the catalog's order.
    """
    operations = json.loads((design / CATALOG).read_text(encoding="utf-8"))["operations"]
    return {str(operation["name"]): list(operation["called_by"]) for operation in operations}


def render_expected(rows: Mapping[str, ExpectedRow]) -> str:
    """Write the expected matrix as the data file that the test of threat LA-6 reads.

    The file holds operation names and role names only, since nothing private enters the
    repository (C22 of D-1066).

    Args:
        rows: The row of each operation.

    Returns:
        The file's JSON text, one line per operation sorted by name, with its last line end.
    """
    lines = (
        f"  {json.dumps(operation)}: {json.dumps(_row_data(row), ensure_ascii=False)}"
        for operation, row in sorted(rows.items())
    )
    # One line per operation keeps each change of a row to one line of the file's history.
    return "{\n" + ",\n".join(lines) + "\n}\n"


def _row_data(row: ExpectedRow) -> dict[str, object]:
    return {
        "roles": [role.value for role in Role if role in row.callers.roles],
        "any_person": row.callers.any_person,
        "source": row.source.value,
    }


def read_expected(path: Path) -> dict[str, ExpectedRow]:
    """Read the data file that ``render_expected`` writes.

    Args:
        path: The data file.

    Returns:
        The row of each operation.

    Raises:
        ValueError: When a row names a role or a source outside their enumerations.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(operation): ExpectedRow(
            Callers(_roles(row["roles"]), any_person=row["any_person"] is True),
            Source(row["source"]),
        )
        for operation, row in data.items()
    }


def _roles(values: Iterable[str]) -> frozenset[Role]:
    return frozenset(Role(value) for value in values)


def describe(callers: Callers) -> str:
    """Name the people of a row in a few words, for the command's report.

    Args:
        callers: The people.

    Returns:
        «any person»; or the roles joined by «or», where a person who must hold several roles
        reads as «coordinator with expert»; or «nobody».
    """
    if callers.any_person:
        return "any person"
    kinds = sorted(callers.kinds, key=_rank)
    names = [" with ".join(role.value for role in _ordered(kind)) for kind in kinds]
    return " or ".join(names) or "nobody"
