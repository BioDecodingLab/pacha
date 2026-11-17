"""The contract tests of get_acceptance_review, an operation of Models.

The operation returns what the expert needs to accept the model: categories with their recommended
thresholds, targets, stations and the recommended verdict. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_acceptance_review",
    query=True,
    definitions=(
        Definition(
            "e",
            ocl="evaluations[evaluation]",
            reads="own store",
        ),
        Definition(
            "v",
            ocl="e.datasetVersion",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-25 main.1, UC-25 V3.2, UC-25 V8.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "An evaluation of this model with this identifier exists (UC-25 main.1, UC-25 V3.2).",
            ocl=(
                "evaluations[evaluation]->notEmpty() and evaluations[evaluation].model = "
                "models[model]"
            ),
            param="evaluation",
        ),
        Clause.exception(
            "X1",
            errors.NoEvaluationWorthAccepting,
            "The model has no reviewed evaluation that is worth accepting (UC-25 E1).",
            ocl=(
                "models[model].evaluations->select(e | e.verdict.value = "
                "#WorthAccepting)->isEmpty() IMPLIES raise NoEvaluationWorthAccepting"
            ),
        ),
        Clause.exception(
            "X2",
            errors.VersionHasNoTestStations,
            (
                "The model was trained on a dataset version that holds back no station (UC-25 E4, "
                "D-659, I-45)."
            ),
            ocl=(
                "not models[model].trainingRun.datasetVersion.hasTestStations IMPLIES raise "
                "VersionHasNoTestStations"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, evaluation, "
                "categories, detection_threshold, validation_stations, test_stations, "
                "other_decider, targets, recommended, targets_changed_since, minimum_test_tracks, "
                "f1_drop_status, f1_drop_compared_with, model_put_in_use_since, "
                "changed_test_tracks, station_spread, methods."
            ),
            ocl=(
                "Tuple{model = model, evaluation = evaluation, categories = e.categoryProposals(), "
                "detection_threshold = detectorOf(model).detectionThreshold, validation_stations = "
                "v.stationsInGroup(2), test_stations = v.stationsInGroup(1), other_decider = "
                "decisionNotices->any(n | n.model = model and n.expert <> expert), targets = "
                "e.targetReadings(), recommended = e.recommendedReading(), targets_changed_since = "
                "e.targetChanges(), minimum_test_tracks = e.f1MinimumTestTracks, f1_drop_status = "
                "e.f1DropStatus(), f1_drop_compared_with = e.modelInUse.id, model_put_in_use_since "
                "= e.modelInUse.id, changed_test_tracks = e.labelsChangedToday, station_spread = "
                "e.stationSpread(), methods = methodStatements(e)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
