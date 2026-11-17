"""The contract tests of get_activity_pattern, an operation of Publication.

The operation returns the daily activity of a species, and its overlap with a second species when
named. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_activity_pattern",
    query=True,
    definitions=(
        Definition(
            "in_scope",
            ocl="DeploymentView.inScope(filters)",
            reads="views of BC4",
        ),
        Definition(
            "detections",
            ocl=(
                "independentDetections(SequenceView.inScope(filters), "
                "filters.independence_interval)"
            ),
            reads="views of BC1 and BC5; D-261, D-756",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the expert role in force (UC-21 V4.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment, camera, card and individual that the filters name "
                "exists, and the independence interval is more than 0 minutes (UC-21 V4.1, UC-21 "
                "E3, UC-21 E5)."
            ),
            ocl=(
                "(filters.survey->isEmpty() or SurveyView[filters.survey]->notEmpty()) and "
                "filters.independence_interval > 0 and filters.included_deployments->forAll(d | "
                "DeploymentView[d]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: species, clock_time_curve, "
                "sun_time_curve, overlap."
            ),
            ocl=(
                "Tuple{species = species, clock_time_curve = clockCurve(detections, species), "
                "sun_time_curve = sunCurve(detections, species, in_scope), overlap = if "
                "other_species->isEmpty() then None else overlapOf(detections, species, "
                "other_species) endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
