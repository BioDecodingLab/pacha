"""The contract tests of get_evaluation_review, an operation of Models.

The operation returns the evaluation as the expert reviews it: the part each station played, the
designs that ran, scores, categories, measures and the recommended verdict. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_review",
    query=True,
    definitions=(
        Definition(
            "e",
            ocl="evaluations[evaluation]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-24 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-24 main.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.exception(
            "X1",
            errors.EvaluationNotFinished,
            "The evaluation failed or has not finished (UC-24 E1, UC-32).",
            ocl="evaluations[evaluation].state <> #Finished IMPLIES raise EvaluationNotFinished",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, model, "
                "dataset_version, stations, designs, core_score, extended_score, moved_media, "
                "other_reviewer, headline_measures, categories, changed_test_tracks, recommended, "
                "baseline_model, baseline_replaced, minimum_test_tracks, detection_threshold."
            ),
            ocl=(
                "Tuple{evaluation = e.id, model = e.model.id, dataset_version = "
                "e.datasetVersion.id, stations = e.stationParts(), designs = e.designStatuses(), "
                "core_score = e.coreScore, extended_score = e.extendedScore(), moved_media = "
                "e.movedMedia(), other_reviewer = reviewNotices->any(n | n.evaluation = evaluation "
                "and n.expert <> expert), headline_measures = e.headlineMeasures(), categories = "
                "e.categoryReadings(), changed_test_tracks = e.labelsChangedToday, recommended = "
                "e.recommendedReading(), baseline_model = e.modelInUse.id, baseline_replaced = "
                "e.baselineReplaced(), minimum_test_tracks = e.f1MinimumTestTracks, "
                "detection_threshold = e.detectionThreshold}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
