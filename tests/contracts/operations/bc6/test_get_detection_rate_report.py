"""The contract tests of get_detection_rate_report, an operation of Publication.

The operation returns the detections per 100 trap nights of each species of a survey. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication import errors
from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_detection_rate_report",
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
            "The actor holds the expert role in force (UC-23 main.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "The survey exists, the period lies inside its own dates, and the independence "
                "interval is more than 0 minutes (UC-23 main.1, UC-23 E4, UC-23 E7, UC-23 E2)."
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
            "Every deployment she includes belongs to the survey (UC-23 E3.2, UC-23 E3).",
            ocl="included_deployments->forAll(d | DeploymentView[d].survey = rate_request.survey)",
            param="included_deployments",
        ),
        Clause.exception(
            "X1",
            errors.FewerThanTwoStationsWithEffort,
            "The survey has fewer than two stations with effort (UC-23 E1).",
            ocl=(
                "stationsWithEffort(survey, included_deployments)->size() < 2 IMPLIES raise "
                "FewerThanTwoStationsWithEffort"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey, period, "
                "evidence_level, independence_interval, rates, stations_with_effort, "
                "sequences_without_boxes, not_found_deployments, methods, model_only."
            ),
            ocl=(
                "Tuple{survey = rate_request.survey, period = rate_request.period, evidence_level "
                "= rate_request.evidence_level, independence_interval = "
                "rate_request.independence_interval, rates = speciesRates(detections, survey, "
                "included_deployments), stations_with_effort = stationsWithEffort(survey, "
                "included_deployments)->size(), sequences_without_boxes = "
                "SequenceView.withoutBoxes(rate_request)->size(), not_found_deployments = "
                "notFound(rate_request), methods = methodStatements(rate_request), model_only = if "
                "rate_request.evidence_level = #models only then modelOnlyDetails(rate_request) "
                "else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
