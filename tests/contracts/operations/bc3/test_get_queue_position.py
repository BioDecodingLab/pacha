"""The contract tests of get_queue_position, an operation of Models.

The operation returns the place of a queued run in the queue: the computer, the task that holds the
hardware, the runs ahead and when it should start. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_queue_position",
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
            "A person with this identifier exists and holds the ML practitioner role (UC-30 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A training run with this identifier exists (UC-30 E3.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.precondition(
            "P3",
            "The run is Queued (UC-30 E3).",
            ocl="trainingRuns[training_run].state = #Queued",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer, holder, "
                "runs_ahead, should_start_about."
            ),
            ocl=(
                "Tuple{computer = TaskView.computerOf(r), holder = TaskView.holderOfHardware(), "
                "runs_ahead = TaskView.runsAhead(r), should_start_about = "
                "TaskView.shouldStartAbout(r)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
