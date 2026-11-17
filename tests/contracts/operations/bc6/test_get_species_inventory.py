"""The contract tests of get_species_inventory, an operation of Publication.

The operation returns the species seen in the scope with their counts. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_species_inventory",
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
            "The actor holds the expert role in force (UC-21 V5.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment, camera, card and individual that the filters name "
                "exists, and the independence interval is more than 0 minutes (UC-21 V5.1, UC-21 "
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
                "The result holds the fields that its definition gives: species_list, "
                "observed_richness, accumulation_curve, chao2, sample_coverage, hill_numbers, "
                "similarities."
            ),
            ocl=(
                "Tuple{species_list = speciesCounts(detections), observed_richness = "
                "speciesCounts(detections)->size(), accumulation_curve = "
                "accumulationCurve(detections, in_scope), chao2 = chao2(detections, in_scope), "
                "sample_coverage = coverage(detections), hill_numbers = hillNumbers(detections, "
                "#(0, 1, 2)), similarities = bandSimilarities(detections, in_scope)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
