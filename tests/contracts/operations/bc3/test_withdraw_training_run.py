"""The contract tests of withdraw_training_run, an operation of Models.

The ML practitioner withdraws a run that is configured or queued and has not started; PACHA removes
it as an attempt never used and releases its checkpoint and the run it was to continue. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="withdraw_training_run",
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
            "A training run with this identifier exists (UC-29 V9.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.exception(
            "X1",
            errors.TrainingRunAlreadyStarted,
            "The run is no longer configured or queued: it has started (UC-29 V9, D-216).",
            ocl=(
                "trainingRuns[training_run].state <> #Configured and "
                "trainingRuns[training_run].state <> #Queued IMPLIES raise "
                "TrainingRunAlreadyStarted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The training run is removed.",
            ocl="trainingRuns[training_run]^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
