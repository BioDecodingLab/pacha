"""The contract tests of get_camera_operation_matrix, an operation of FieldRegister.

The operation returns which cameras ran on which nights, with the gaps and timestamp issues. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_camera_operation_matrix",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-22 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The survey and every deployment of the scope exist (UC-22 V1.1).",
            ocl=(
                "(scope.survey->notEmpty() implies surveys[scope.survey]->notEmpty()) and "
                "scope.deployments->forAll(x | deployments[x]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: rows, effort_gaps, "
                "timestamp_issues, clock_corrections, deployments_without_media."
            ),
            ocl=(
                "Tuple{rows = scopeDeployments(scope)->collect(x | operationRow(x, period)), "
                "effort_gaps = scopeDeployments(scope)->collect(x | effortGaps(x))->flatten(), "
                "timestamp_issues = scopeDeployments(scope)->select(x | "
                "x.timestampIssues)->collect(x | timestampIssue(x))->flatten(), clock_corrections "
                "= scopeDeployments(scope)->collect(x | clockCorrection(x)), "
                "deployments_without_media = scopeDeployments(scope)->select(x | "
                "x.noMediaReason->notEmpty())->collect(x | x.id)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
