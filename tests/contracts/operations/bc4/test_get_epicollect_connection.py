"""The contract tests of get_epicollect_connection, an operation of FieldRegister.

The operation returns the state of the Epicollect connection: connected or not, the project, when
entries were last read, and why access failed. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_epicollect_connection",
    query=True,
    definitions=(
        Definition(
            "connection",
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: state, project_name, "
                "last_read_at, failure."
            ),
            ocl=(
                "Tuple{state = connection.state, project_name = connection.projectName, "
                "last_read_at = connection.lastReadAt, failure = connection.failure}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
