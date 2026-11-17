"""The contract tests of replace_epicollect_client_app, an operation of FieldRegister.

The coordinator replaces the client application that the Epicollect connection uses. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="replace_epicollect_client_app",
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
            "The connection is Connected with the new client app.",
            ocl="the_connection^set_state(#Connected)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
