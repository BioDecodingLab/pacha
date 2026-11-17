"""The contract tests of connect_epicollect_project, an operation of FieldRegister.

The coordinator connects the organisation to its Epicollect project with the client application's
credentials, for reading only. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="connect_epicollect_project",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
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
            "The organisation has no Epicollect connection yet (UC-13 V8.1).",
            ocl="not connectionExists(org)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The organisation has a connection to the project, in the state Connected.",
            ocl=(
                "new_connection.new_instance_of(EpicollectConnection) and "
                "new_connection^add_organisation(org) and "
                "new_connection^set_projectName(project_name) and "
                "new_connection^set_state(#Connected)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
