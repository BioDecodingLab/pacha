"""The contract tests of list_detection_counts_by_level, an operation of Publication.

The operation counts the detections of the request for each evidence level. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="list_detection_counts_by_level",
    query=True,
    definitions=(
        Definition(
            "survey",
            ocl="SurveyView[rate_request.survey]",
            reads="view of BC4",
        ),
        Definition(
            "detections",
            ocl=(
                "independentDetections(SequenceView.ofSurvey(rate_request), "
                "rate_request.independence_interval)"
            ),
            reads="views of BC1 and BC5; D-261",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-23 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the expert role in force (UC-23 E2.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "The survey exists, the period lies inside its own dates, and the independence "
                "interval is more than 0 minutes (UC-23 E2.1, UC-23 E4, UC-23 E7)."
            ),
            ocl=(
                "SurveyView[rate_request.survey]->notEmpty() and (rate_request.period->isEmpty() "
                "or SurveyView[rate_request.survey].period.includes(rate_request.period)) and "
                "rate_request.independence_interval > 0"
            ),
            param="rate_request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: level, detections.",
            ocl=(
                "EvidenceLevel.allValues()->collect(l | Tuple{level = l, detections = "
                "independentDetections(SequenceView.ofSurveyAt(rate_request, l), "
                "rate_request.independence_interval)->size()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
