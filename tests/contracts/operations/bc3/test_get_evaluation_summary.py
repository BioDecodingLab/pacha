"""The contract tests of get_evaluation_summary, an operation of Models.

The operation returns one evaluation as a summary, or nothing when it no longer exists. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_summary",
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
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The identifier names an evaluation that exists or was removed (UC-32 V1.2, UC-32 "
                "V2.2, UC-32 E12.1)."
            ),
            ocl="evaluations[evaluation]->notEmpty() or removalRecordOf(evaluation)->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, model, "
                "dataset_version, designs, state, stop_reason, stations, own_models, "
                "estimated_duration, model_in_use, detector_in_use, offer_for_model_in_use."
            ),
            ocl=(
                "if e->isEmpty() then None else e->collect(e | Tuple{evaluation = e.id, model = "
                "e.model.id, dataset_version = e.datasetVersion.id, designs = e.designs(), state = "
                "e.state, stop_reason = e.stopReason, stations = e.stationsByPart(), own_models = "
                "e.ownRuns->size(), estimated_duration = TaskView.estimatedDurationOf(e), "
                "model_in_use = e.modelInUse.id, detector_in_use = e.detectorInUse.id, "
                "offer_for_model_in_use = e.offerForModelInUse()}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
