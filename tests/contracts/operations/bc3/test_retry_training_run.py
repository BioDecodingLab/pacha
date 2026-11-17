"""The contract tests of retry_training_run, an operation of Models.

The ML practitioner retries an Interrupted run, which continues from its last good checkpoint with
the same settings. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="retry_training_run",
    query=False,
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
            "A training run with this identifier exists (UC-29 E3.2, UC-29 E19.2).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.precondition(
            "P3",
            "The run is Interrupted and this computer holds its checkpoint (UC-29 E3.2).",
            ocl=(
                "trainingRuns[training_run].state = #Interrupted and "
                "checkpointOnThisComputer(trainingRuns[training_run])"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CheckpointUnreadable,
            "The checkpoint of the run is damaged or unreadable (UC-29 E3.3, UC-29 E18).",
            ocl=(
                "not checkpointReadable(trainingRuns[training_run]) IMPLIES raise "
                "CheckpointUnreadable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The run is Running again from its last good checkpoint.",
            ocl="trainingRuns[training_run]^set_state(#Running)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason of the earlier stop is cleared.",
            ocl="trainingRuns[training_run]^set_stopReason(null)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
