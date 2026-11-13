"""The contract tests of get_survey_deletion_warning, an operation of FieldRegister.

The operation returns how many deployments the survey groups and which of them still count in
another survey. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey_deletion_warning",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="surveys[survey]",
            reads="own store",
        ),
        Definition(
            "grouped",
            ocl="a.deployments->select(x | x.deletedAt->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-35 pre, "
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
            "A survey with this identifier exists and is not deleted (UC-35 E2.1).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, "
                "counted_elsewhere."
            ),
            ocl=(
                "Tuple{deployments = grouped->size(), counted_elsewhere = grouped->select(x | "
                "x.surveys->exists(s | s <> a and s.deletedAt->isEmpty()))->collect(x | "
                "sharedOf(x, a))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
