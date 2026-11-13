"""The contract tests of disconnect_epicollect_project, an operation of FieldRegister.

The coordinator disconnects the organisation from its Epicollect project; the deployments already
imported stay. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="disconnect_epicollect_project",
    query=False,
    definitions=(
        Definition(
            "the_connection",
            ocl="connectionOf(OrganisationView.current)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The organisation has an Epicollect connection (UC-13 V13.1).",
            ocl="connectionExists(OrganisationView.current)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The connection is Disconnected.",
            ocl="the_connection^set_state(#Disconnected)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
