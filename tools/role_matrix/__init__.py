"""Write the role matrix of the code from the contracts' role preconditions and the use cases.

A contract states the roles an operation asks of the person who acts in a precondition that reads
``rolesInForce``, such as «The actor holds the coordinator role in force» of create_person. Each
role conjunct at the top level of such a precondition becomes one set of the operation's row,
which the local API's one enforcement point reads (D-190, QA-5). A conjunct of an «and» must hold
whatever the others say, so the point may refuse the act on it alone, and the operation checks
the other conjuncts itself. A role that only matters under a condition on the input, written with
«or» or «implies», is no row: the operation checks it, since only the input decides it (D-606).
A role asked of another person named in the input, such as the keeper of a backup place, stays in
its operation too, because the enforcement point reads only the actor's roles. An operation whose
contract asks for no role takes the actors of the flows that call it (``use_cases``), and
``expected`` joins both sources.

Run it from the repository's root with the design folder::

    python -m tools.role_matrix ~/claude-tmp/pacha/src
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.enumerations import Role

MATRIX_FILE: Final = Path("src/pacha/synchronisation/role_matrix.py")
OPERATIONS: Final = Path("tools/skeletons/operations.json")

# The contracts write a role as a literal, in either case and without the space of the
# enumeration's value, such as #coordinator, #Coordinator and #MLPractitioner.
_ROLE_LITERALS: Final = {role.name.replace("_", "").lower(): role for role in Role}
# A contract reads a person's row in the people view, by a parameter or by a field of one, such
# as PeopleView[coordinator] or PeopleView[new_place.keeper].
_ROW: Final = r"(?:PeopleView|people)\[(?P<person>[\w.]+)\]"
_ROW_DEFINITION: Final = re.compile(rf"^{_ROW}$")
# A role conjunct reads the roles of that row, written in place or through the name of a
# definition of the contract, such as «a_person = PeopleView[coordinator]».
_HOLDER: Final = rf"(?:{_ROW}|(?P<definition>\w+))"
_INCLUDES: Final = re.compile(rf"^{_HOLDER}\.rolesInForce(?:\(\))?->includes\(#(?P<role>\w+)\)$")
_ANY_OF: Final = re.compile(
    rf"^{_HOLDER}\.rolesInForce(?:\(\))?->exists\(r \| (?P<choices>r = #\w+(?: or r = #\w+)*)\)$",
)
_CHOICE: Final = re.compile(r"#(\w+)")
# OCL gives «and», «or» and «xor» one precedence (OCL 2.4, section 7.4.7), so a precondition
# that mixes them at its top level, or wraps a role in «implies» or «if», asks the role only
# under a condition.
_CONDITIONAL: Final = re.compile(r" (?:or|xor|implies) |^if ")
_AND: Final = " and "
_NO_DEFINITIONS: Final[Mapping[str, str]] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class Requirement:
    """The roles one conjunct asks of a person, one of them at least.

    Attributes:
        person: The parameter that names the person, or the parameter's field, such as
            ``new_place.keeper``.
        roles: The roles that satisfy the conjunct.
    """

    person: str
    roles: frozenset[Role]


def requirements_of(ocl: str, people: Mapping[str, str] = _NO_DEFINITIONS) -> list[Requirement]:
    """Read the role requirements at the top level of one precondition.

    Args:
        ocl: The precondition's OCL text.
        people: The contract's definitions that name a person's row of the people view, as
            ``people_of`` gives them.

    Returns:
        One requirement per conjunct of the top-level «and» that names roles; none when the
        precondition asks a role only under a condition, which leaves it to the operation.
    """
    requirements = (_requirement_of(conjunct, people) for conjunct in _conjuncts(ocl))
    return [requirement for requirement in requirements if requirement is not None]


def people_of(contract: Mapping[str, object]) -> dict[str, str]:
    """Name the person of each definition of a contract that reads a row of the people view.

    Args:
        contract: The contract, whose definitions sit under ``def``.

    Returns:
        The person's parameter by the definition's name, such as ``{"a_person": "coordinator"}``.
    """
    definitions = contract.get("def")
    people: dict[str, str] = {}
    for definition in definitions if isinstance(definitions, list) else []:
        row = _ROW_DEFINITION.match(str(definition.get("expr", "")))
        if row is not None:
            people[str(definition["name"])] = row["person"]
    return people


def _conjuncts(ocl: str) -> list[str]:
    # Only the top level counts: an «and» inside brackets or quotes belongs to a sub-expression,
    # such as the body of a forAll, which asks nothing of the actor.
    level = _top_level(ocl)
    if _CONDITIONAL.search(level):
        return []
    starts = [0, *(found.end() for found in re.finditer(_AND, level))]
    ends = [*(found.start() for found in re.finditer(_AND, level)), len(ocl)]
    return [ocl[start:end].strip() for start, end in zip(starts, ends, strict=True)]


def _top_level(ocl: str) -> str:
    # Each character inside brackets or quotes becomes «_», so the text keeps its positions.
    depth = 0
    quoted = False
    level: list[str] = []
    for character in ocl:
        if character == "'":
            quoted = not quoted
        elif not quoted and character in "([{":
            depth += 1
        elif not quoted and character in ")]}":
            depth -= 1
            level.append("_")
            continue
        level.append(character if depth == 0 and not quoted and character != "'" else "_")
    return "".join(level)


def _requirement_of(conjunct: str, people: Mapping[str, str]) -> Requirement | None:
    single = _INCLUDES.match(conjunct)
    if single is not None:
        person = _person_of(single, people)
        return None if person is None else Requirement(person, frozenset({_role(single["role"])}))
    choices = _ANY_OF.match(conjunct)
    if choices is not None:
        person = _person_of(choices, people)
        roles = frozenset(_role(name) for name in _CHOICE.findall(choices["choices"]))
        return None if person is None else Requirement(person, roles)
    return None


def _person_of(conjunct: re.Match[str], people: Mapping[str, str]) -> str | None:
    # A name that no definition gives a row reads roles of something else, so it asks nothing.
    return conjunct["person"] or people.get(conjunct["definition"])


def _role(literal: str) -> Role:
    return _ROLE_LITERALS[literal.lower()]


def matrix_of(
    contracts: Iterable[Mapping[str, object]],
    actors: Mapping[str, str | None],
) -> dict[str, tuple[frozenset[Role], ...]]:
    """Gather the rows of the matrix from the contracts.

    Args:
        contracts: The contracts, each with its ``op``, its definitions under ``def`` and its
            preconditions under ``pre``.
        actors: The name of the acting person's parameter for each operation, None when the
            operation takes no person first.

    Returns:
        For each operation with a role conjunct on its actor, the sets of roles it asks for:
        the actor must hold one role of every set.
    """
    matrix: dict[str, tuple[frozenset[Role], ...]] = {}
    for contract in contracts:
        needs: list[frozenset[Role]] = []
        for _, roles in _actor_needs(contract, actors):
            for wanted in roles:
                if wanted not in needs:
                    needs.append(wanted)
        if needs:
            matrix[str(contract["op"])] = tuple(needs)
    return dict(sorted(matrix.items()))


def kept_by_operations(
    contracts: Iterable[Mapping[str, object]],
    actors: Mapping[str, str | None],
) -> list[str]:
    """Name each precondition that reads roles in force but asks no role of the actor alone.

    The operation checks such a precondition itself, so the list shows what the matrix leaves
    out, for a reader who compares the matrix with the use cases' actors.

    Args:
        contracts: The contracts, as ``matrix_of`` takes them.
        actors: The acting person's parameter of each operation, as ``matrix_of`` takes them.

    Returns:
        One entry per precondition, such as ``record_backup_keeper P3``, in the contracts' order.
    """
    return [
        f"{contract['op']} {precondition}"
        for contract in contracts
        for precondition, roles in _actor_needs(contract, actors)
        if not roles
    ]


def _actor_needs(
    contract: Mapping[str, object], actors: Mapping[str, str | None]
) -> list[tuple[str, list[frozenset[Role]]]]:
    # Each precondition that reads roles in force, with the role sets it asks of the actor.
    actor = actors.get(str(contract["op"]))
    people = people_of(contract)
    preconditions = contract.get("pre")
    found: list[tuple[str, list[frozenset[Role]]]] = []
    for precondition in preconditions if isinstance(preconditions, list) else []:
        ocl = precondition.get("ocl") if isinstance(precondition, dict) else None
        if isinstance(ocl, str) and "rolesInForce" in ocl:
            asked = requirements_of(ocl, people)
            roles = [wanted.roles for wanted in asked if wanted.person == actor]
            found.append((str(precondition.get("id")), roles))
    return found


def read_contracts(design: Path) -> list[Mapping[str, object]]:
    """Read every contract of the design folder.

    Args:
        design: The design folder, which holds ``p4/design/contracts_*.json``.

    Returns:
        The contracts of every file, in the files' order.
    """
    contracts: list[Mapping[str, object]] = []
    for path in sorted((design / "p4" / "design").glob("contracts_*.json")):
        contracts.extend(json.loads(path.read_text(encoding="utf-8"))["contracts"])
    return contracts


def read_actors(root: Path) -> dict[str, str | None]:
    """Name the acting person's parameter of each operation, from the generator's ledger.

    Args:
        root: The repository's root.

    Returns:
        For each operation, its first parameter when that parameter is a PersonId, else None.
    """
    ledger = json.loads((root / OPERATIONS).read_text(encoding="utf-8"))
    actors: dict[str, str | None] = {}
    for name, operation in ledger.items():
        parameters: Sequence[Sequence[str]] = operation["params"]
        first = parameters[0] if parameters else None
        actors[name] = first[0] if first and first[1].endswith(".PersonId") else None
    return actors


def render(matrix: Mapping[str, Sequence[frozenset[Role]]]) -> str:
    """Write the matrix as the Python module that the enforcement point imports.

    Args:
        matrix: The rows of the matrix.

    Returns:
        The module's text, before Ruff formats it.
    """
    sets = sorted({roles for needs in matrix.values() for roles in needs}, key=_set_name)
    constants = "\n".join(
        f"{_set_name(roles)}: Final = frozenset({{{_role_list(roles)}}})" for roles in sets
    )
    rows = "\n".join(
        f'"{operation}": ({", ".join(_set_name(roles) for roles in needs)},),'
        for operation, needs in matrix.items()
    )
    return _TEMPLATE.format(constants=constants, rows=rows)


def _ordered(roles: frozenset[Role]) -> list[Role]:
    return [role for role in Role if role in roles]


def _set_name(roles: frozenset[Role]) -> str:
    return "_" + "_OR_".join(role.name for role in _ordered(roles))


def _role_list(roles: frozenset[Role]) -> str:
    return ", ".join(f"Role.{role.name}" for role in _ordered(roles))


_TEMPLATE: Final = '''"""The roles that each operation asks of the person who acts (D-190, QA-5).

tools/role_matrix writes this file from two sources: the contracts' preconditions that read the
actor's roles in force and, where a contract asks for no role, the actors of the use-case flows that
call the operation. The person must hold one role of every set in her row. An operation without a
row asks for no role, and checks itself any rule that depends on its input (D-606).
"""

from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.enumerations import Role
from pacha.synchronisation.domain import RoleMatrix

{constants}

ROLE_MATRIX: Final = RoleMatrix(
    MappingProxyType(
        {{
{rows}
        }},
    ),
)
"""The rows of the matrix, by the catalog's name of each operation."""
'''
