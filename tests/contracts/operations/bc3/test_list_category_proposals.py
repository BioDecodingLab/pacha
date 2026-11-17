"""The contract tests of list_category_proposals, an operation of Models.

The operation lists each category of a target field with fewer training crops than the
organisation's minimum, with the fix PACHA proposes. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_category_proposals",
    query=True,
    definitions=(
        Definition(
            "draw",
            ocl="drawSplit(request)",
            reads="own store and views of BC1, BC4 and BC5",
        ),
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, deployment, target field, parent version, retraining request and "
                "left-out medium that the request names exists (UC-08 V2.1, UC-08 main.1)."
            ),
            ocl=(
                "request.scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.target_fields->forAll(f | FieldView[f]->notEmpty()) and "
                "(request.parent_version->notEmpty() implies "
                "datasetVersions[request.parent_version]->notEmpty()) and "
                "(request.retraining_request->notEmpty() implies "
                "retrainingRequests[request.retraining_request]->notEmpty()) and "
                "request.left_out_media->forAll(m | MediaView[m]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: category, training_crops, "
                "proposed_action, coarser_category, merged_with."
            ),
            ocl=(
                "draw.categories->select(c | c.trainingCrops < "
                "org.minimumTrainingCrops)->collect(c | Tuple{category = c.category, "
                "training_crops = c.trainingCrops, proposed_action = c.proposedAction(), "
                "coarser_category = c.coarserCategory(), merged_with = c.mergedWith()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
