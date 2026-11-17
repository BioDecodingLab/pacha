"""The contract tests of get_dataset_preview, an operation of Models.

The operation returns what a dataset version would hold for the request: counts per category, the
split, the checks and every warning. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_dataset_preview",
    query=True,
    definitions=(
        Definition(
            "draw",
            ocl="drawSplit(request)",
            reads="own store and views of BC1, BC4 and BC5",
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
                "left-out medium that the request names exists (UC-08 main.1, UC-08 V4.1)."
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
        Clause.precondition(
            "P3",
            (
                "The request asks for a level that is not models only; the preview answers every "
                "other case, nothing to train on, a category at no held-back station, too few "
                "stations, near-identical media and a split that fails, in its result (UC-08 E1, "
                "UC-08 E2, UC-08 E3, UC-08 E5, UC-08 E7, I-60)."
            ),
            ocl="request.evidence_level <> #ModelsOnly",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.EvidenceLevelModelsOnly,
            "The request asks for the evidence level models only (I-60, D-115, D-529).",
            ocl="request.evidence_level = #ModelsOnly IMPLIES raise EvidenceLevelModelsOnly",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: categories, split, "
                "carried_fields, balance, box_figures, detectors, label_quality, "
                "unplaced_categories, failed_checks, fair_split_warning, near_identical_groups, "
                "nothing_to_train_on."
            ),
            ocl="previewOf(draw)",
        ),
    ),
)

TestContract = CONTRACT.tests()
