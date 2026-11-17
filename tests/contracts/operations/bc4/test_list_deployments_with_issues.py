"""The contract tests of list_deployments_with_issues, an operation of FieldRegister.

The operation lists the deployments of the scope that lack coordinates or carry timestamp issues,
each with its spans marked hora no recuperable. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployments_with_issues",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "Every survey, camera, card and deployment that the filters name exists (UC-21 E2.1).",
            ocl=(
                "(filters.survey->notEmpty() implies surveys[filters.survey]->notEmpty()) and "
                "filters.cameras->forAll(c | cameras[c]->notEmpty()) and "
                "filters.included_deployments->forAll(x | deployments[x]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, "
                "missing_coordinates, unrecoverable_spans."
            ),
            ocl=(
                "scopeDeployments(filters)->select(x | x.station.position->isEmpty() or "
                "x.timestampIssues)->collect(x | Tuple{deployment = x.id, missing_coordinates = "
                "x.station.position->isEmpty(), unrecoverable_spans = unrecoverableSpans(x)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
