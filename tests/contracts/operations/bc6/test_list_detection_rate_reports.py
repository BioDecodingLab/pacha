"""The contract tests of list_detection_rate_reports, an operation of Publication.

The operation lists the detection rate reports of several surveys. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="list_detection_rate_reports",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-23 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the expert role in force (UC-23 V1.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey exists, and the independence interval is more than 0 minutes (UC-23 "
                "V1.1, UC-23 E4)."
            ),
            ocl="surveys->forAll(s | SurveyView[s]->notEmpty()) and independence_interval > 0",
            param="surveys",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey, period, "
                "evidence_level, independence_interval, rates, stations_with_effort, "
                "sequences_without_boxes, not_found_deployments, methods, model_only."
            ),
            ocl=(
                "surveys->collect(s | detectionRateReportOf(RateRequest(s, None, evidence_level, "
                "independence_interval), s.deployments.id))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
