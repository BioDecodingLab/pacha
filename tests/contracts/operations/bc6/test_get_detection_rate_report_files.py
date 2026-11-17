"""The contract tests of get_detection_rate_report_files, an operation of Publication.

The operation returns the files that hold the detection rates of the request. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_detection_rate_report_files",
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
            "The actor holds the expert role in force (UC-23 V2.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "The survey exists, the period lies inside its own dates, and the independence "
                "interval is more than 0 minutes (UC-23 V2.1, UC-23 E4, UC-23 E7)."
            ),
            ocl=(
                "SurveyView[rate_request.survey]->notEmpty() and (rate_request.period->isEmpty() "
                "or SurveyView[rate_request.survey].period.includes(rate_request.period)) and "
                "rate_request.independence_interval > 0"
            ),
            param="rate_request",
        ),
        Clause.precondition(
            "P4",
            "Every deployment she includes belongs to the survey (UC-23 V2.1, UC-23 E3).",
            ocl="included_deployments->forAll(d | DeploymentView[d].survey = rate_request.survey)",
            param="included_deployments",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: pdf, spreadsheet, stamp.",
            ocl=(
                "Tuple{pdf = renderPdf(detectionRateReportOf(rate_request, included_deployments)), "
                "spreadsheet = renderSheet(detectionRateReportOf(rate_request, "
                "included_deployments)), stamp = stampOf(rate_request)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
