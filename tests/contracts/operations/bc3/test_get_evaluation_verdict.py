"""The contract tests of get_evaluation_verdict, an operation of Models.

The operation returns the verdict on the evaluation, when it has one: its value, who gave it and
when. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_verdict",
    query=True,
    definitions=(
        Definition(
            "v",
            ocl="evaluations[evaluation].verdict",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-32 E11.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: verdict, reviewed_by, "
                "reviewed_at."
            ),
            ocl=(
                "Tuple{verdict = v.value, reviewed_by = v.reviewedBy.id, reviewed_at = "
                "v.reviewedAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
