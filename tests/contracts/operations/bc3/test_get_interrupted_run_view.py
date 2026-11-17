"""The contract tests of get_interrupted_run_view, an operation of Models.

The operation returns the computer an interrupted run is on, why it stopped, its last good
checkpoint and the acts this computer offers. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_interrupted_run_view",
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
            "A training run with this identifier exists (UC-30 E2.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.precondition(
            "P3",
            "The run is Interrupted (UC-30 E2).",
            ocl="trainingRuns[training_run].state = #Interrupted",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer, stop_reason, "
                "checkpoint_epoch, offered_acts, repeated_crash, out_of_memory_proposal."
            ),
            ocl=(
                "Tuple{computer = TaskView.computerOf(r), stop_reason = r.stopReason, "
                "checkpoint_epoch = r.epochs->collect(number)->max(), offered_acts = "
                "r.offeredActs(thisComputer()), repeated_crash = if r.consecutiveCrashes >= 3 then "
                "r.repeatedCrash() else null endif, out_of_memory_proposal = if "
                "r.stoppedForMemory() then r.outOfMemoryProposal() else null endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
