"""The contract tests of get_latest_training_run, an operation of Models.

The operation returns the training run that the practitioner started last, with its state, hardware
and the reason of its last stop. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_latest_training_run",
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
        Clause.precondition(
            "P2",
            (
                "The person started a run; its state and stop reason report any stop that happens "
                "after the start: a crash, an out-of-memory stop, media that went missing or were "
                "erased, an emptied bin (UC-29 main.4, UC-29 E2.3, UC-29 E3, UC-29 E5, UC-29 E11, "
                "UC-29 E20, UC-29 E21, UC-29 E23)."
            ),
            ocl="trainingRuns->exists(r | r.startedBy = ml_practitioner)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: training_run, "
                "dataset_version, state, started_by, hardware, computer, queued_behind, "
                "stop_reason, checkpoint_epoch, checkpoint_kept_until."
            ),
            ocl=(
                "trainingRuns->select(r | r.startedBy = ml_practitioner)->sortedBy(r | "
                "r.madeAt)->last()->collect(r | Tuple{training_run = r.id, dataset_version = "
                "r.datasetVersion.id, state = r.state, started_by = r.startedBy.id, hardware = "
                "TaskView.hardwareOf(r), computer = TaskView.computerOf(r), queued_behind = "
                "TaskView.queuedBehind(r), stop_reason = r.stopReason, checkpoint_epoch = "
                "r.epochs->collect(number)->max(), checkpoint_kept_until = r.checkpointKeptUntil})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
