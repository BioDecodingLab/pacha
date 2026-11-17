"""The contract tests of list_active_coordinators, an operation of Synchronisation.

The operation lists the coordinators whose status is Active. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_active_coordinators",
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
            "The actor holds the coordinator role in force (UC-36 E6.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, full_name, roles, "
                "status, open_load."
            ),
            ocl=(
                "people->select(p | p.status = #Active and "
                "p.rolesInForce()->includes(#coordinator))->collect(p | Tuple{person = p.id, "
                "full_name = p.fullName, roles = p.rolesInForce(), status = p.status, open_load = "
                "AssignmentView.openLoad(p.id)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
