"""The contract tests of get_latest_evaluation, an operation of Models.

The operation returns the evaluation that the practitioner started last for the model and version,
as a summary. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_latest_evaluation",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists, and its weights remain (UC-32 main.2).",
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 main.2).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.precondition(
            "P4",
            (
                "The practitioner started an evaluation of this model on this version; its state "
                "and stop reason report a failure after the start, a stop by shutdown and a "
                "training that ran out of memory (UC-32 main.2, UC-32 E3, UC-32 E12, UC-32 E13)."
            ),
            ocl=(
                "evaluations->exists(e | e.model = models[model] and e.datasetVersion = "
                "datasetVersions[dataset_version] and e.ranBy = ml_practitioner)"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, model, "
                "dataset_version, designs, state, stop_reason, stations, own_models, "
                "estimated_duration, model_in_use, detector_in_use, offer_for_model_in_use."
            ),
            ocl=(
                "evaluations->select(e | e.model = models[model] and e.datasetVersion = "
                "datasetVersions[dataset_version] and e.ranBy = "
                "ml_practitioner)->sortedBy(ranAt)->last()->collect(e | Tuple{evaluation = e.id, "
                "model = e.model.id, dataset_version = e.datasetVersion.id, designs = e.designs(), "
                "state = e.state, stop_reason = e.stopReason, stations = e.stationsByPart(), "
                "own_models = e.ownRuns->size(), estimated_duration = "
                "TaskView.estimatedDurationOf(e), model_in_use = e.modelInUse.id, detector_in_use "
                "= e.detectorInUse.id, offer_for_model_in_use = e.offerForModelInUse()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
