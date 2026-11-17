"""The contract tests of get_analysis, an operation of Publication.

The operation returns the map, species list and detection figures for the filters, in public mode
when asked. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_analysis",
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
            "The actor holds the expert role in force (UC-21 main.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment, camera, card and individual that the filters name "
                "exists, and the independence interval is more than 0 minutes (UC-21 main.1, UC-21 "
                "E3, UC-21 E5, UC-21 E1)."
            ),
            ocl=(
                "(filters.survey->isEmpty() or SurveyView[filters.survey]->notEmpty()) and "
                "filters.independence_interval > 0 and filters.included_deployments->forAll(d | "
                "DeploymentView[d]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.precondition(
            "P4",
            (
                "Every deployment she includes is among the deployments of the scope (UC-21 E2, "
                "UC-21 E2.2)."
            ),
            ocl="filters.included_deployments->forAll(d | in_scope->exists(x | x.id = d))",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: map, detections, "
                "species_list, detections_by_month, detections_by_hour, naive_occupancy, "
                "main_finding, warnings, methods, evidence_level, independence_interval."
            ),
            ocl=(
                "Tuple{map = mapOf(in_scope, expert, public_mode), detections = "
                "speciesDetections(detections, filters), species_list = speciesCounts(detections), "
                "detections_by_month = binsOf(detections, #Month), detections_by_hour = "
                "binsOf(detections, #HourOfDay), naive_occupancy = naiveOccupancy(detections, "
                "in_scope), main_finding = mainFinding(detections), warnings = "
                "warningsOf(detections, in_scope), methods = methodsOf(filters), evidence_level = "
                "filters.evidence_level, independence_interval = filters.independence_interval}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
