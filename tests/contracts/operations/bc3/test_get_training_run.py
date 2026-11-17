"""The contract tests of get_training_run, an operation of Models.

The operation returns one training run as a summary, or nothing when it no longer exists. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_training_run",
    query=True,
    definitions=(
        Definition(
            "r",
            ocl="trainingRuns[training_run]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-29 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The identifier names a run that exists or was removed (UC-29 V1.2, UC-29 V3.2, "
                "UC-29 V8.2, UC-29 E3.1, UC-29 E19, UC-29 E22.1, UC-29 E22.3, UC-29 E23.1)."
            ),
            ocl=(
                "trainingRuns[training_run]->notEmpty() or "
                "removalRecordOf(training_run)->notEmpty()"
            ),
            param="training_run",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: training_run, "
                "dataset_version, state, started_by, hardware, computer, queued_behind, "
                "stop_reason, checkpoint_epoch, checkpoint_kept_until."
            ),
            ocl=(
                "if r->isEmpty() then None else r->collect(r | Tuple{training_run = r.id, "
                "dataset_version = r.datasetVersion.id, state = r.state, started_by = "
                "r.startedBy.id, hardware = TaskView.hardwareOf(r), computer = "
                "TaskView.computerOf(r), queued_behind = TaskView.queuedBehind(r), stop_reason = "
                "r.stopReason, checkpoint_epoch = r.epochs->collect(number)->max(), "
                "checkpoint_kept_until = r.checkpointKeptUntil}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
