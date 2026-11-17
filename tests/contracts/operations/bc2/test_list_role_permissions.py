"""The contract tests of list_role_permissions, an operation of Synchronisation.

The operation lists what each role may do and which folders it holds. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_role_permissions",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-36 V5.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: role, use_cases, folders.",
            ocl=(
                "Role.allValues()->collect(r | Tuple{role = r, use_cases = "
                "RoleMatrix.allowedUseCases(r), folders = foldersOf(r)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
