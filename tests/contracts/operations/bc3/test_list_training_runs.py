"""The contract tests of list_training_runs, an operation of Models.

The operation lists the training runs that are in one of the given states, each as a summary. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_training_runs",
    query=True,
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: training_run, "
                "dataset_version, state, started_by, hardware, computer, queued_behind, "
                "stop_reason, checkpoint_epoch, checkpoint_kept_until."
            ),
            ocl=(
                "trainingRuns->select(r | states->includes(r.state))->collect(r | "
                "Tuple{training_run = r.id, dataset_version = r.datasetVersion.id, state = "
                "r.state, started_by = r.startedBy.id, hardware = TaskView.hardwareOf(r), computer "
                "= TaskView.computerOf(r), queued_behind = TaskView.queuedBehind(r), stop_reason = "
                "r.stopReason, checkpoint_epoch = r.epochs->collect(number)->max(), "
                "checkpoint_kept_until = r.checkpointKeptUntil})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
