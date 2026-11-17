"""The contract tests of get_people_listing, an operation of Synchronisation.

The operation returns the people of the organisation, narrowed by role and status, with the folder
holder counts. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_people_listing",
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
            "The actor holds the coordinator role in force (UC-36 main-list.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: people, "
                "coordinators_folder_holders, only_active_coordinator."
            ),
            ocl=(
                "let chosen = people->select(p | (role->isEmpty() or p.roleGrants->exists(g | "
                "g.role = role and g.state = #Granted)) and (status->isEmpty() or p.status = "
                "status)) in Tuple{people = chosen->collect(p | Tuple{person = p.id, full_name = "
                "p.fullName, roles = p.rolesInForce(), status = p.status, open_load = "
                "AssignmentView.openLoad(p.id)}), coordinators_folder_holders = people->select(p | "
                "p.status = #Active and p.rolesInForce()->includes(#coordinator))->size(), "
                "only_active_coordinator = people->select(p | p.status = #Active and "
                "p.rolesInForce()->includes(#coordinator))->size() = 1}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
