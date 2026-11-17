"""The contract tests of get_training_progress, an operation of Models.

The operation returns how far a running training run has got: the epoch reached, the metrics so far
and the estimated end, from the run's progress record. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_training_progress",
    query=True,
    definitions=(
        Definition(
            "r",
            ocl="trainingRuns[training_run]",
            reads="own store",
        ),
        Definition(
            "progressRecord",
            ocl="progressRecordOf(r)",
            reads="the run's progress record (strike S12; D-924)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-30 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A training run with this identifier exists (UC-30 V2.1, UC-30 E1.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.precondition(
            "P3",
            "The run is Running or out on an HPC (UC-30 E1, UC-30 V2.1).",
            ocl="trainingRuns[training_run].state = #Running",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer, epoch_reached, "
                "epochs_planned, validation_macro_f1, estimated_end, record_written_at, "
                "no_news_since."
            ),
            ocl=(
                "Tuple{computer = TaskView.computerOf(r), epoch_reached = "
                "r.epochs->collect(number)->max(), epochs_planned = r.maxEpochs, "
                "validation_macro_f1 = r.epochs->sortedBy(number)->last().fieldMetric.macroF1, "
                "estimated_end = TaskView.estimatedEndOf(r), record_written_at = "
                "progressRecord.writtenAt, no_news_since = progressRecord.writtenAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
