"""The contract tests of get_survey_state, an operation of FieldRegister.

The operation returns whether the survey is live or deleted. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey_state",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="surveys[survey]",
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
            "A survey with this identifier exists (UC-35 main-delete.2).",
            ocl="surveys[survey]->notEmpty()",
            param="survey",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: state.",
            ocl="if a.deletedAt->isEmpty() then #Live else #Deleted endif",
        ),
    ),
)

TestContract = CONTRACT.tests()
