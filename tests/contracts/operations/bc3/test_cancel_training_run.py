"""The contract tests of cancel_training_run, an operation of Models.

The ML practitioner cancels a run that is queued, running, interrupted or out on an HPC; the run is
Failed with the reason cancelada, and its checkpoint stays seven days. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="cancel_training_run",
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
            (
                "A training run with this identifier exists (UC-29 V3.1, UC-29 V8.1, UC-29 E19.2, "
                "UC-29 E20.2, UC-29 E22.2)."
            ),
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.exception(
            "X1",
            errors.TrainingRunNotCancellable,
            (
                "The run is Configured, Finished or Failed (UC-29 V3.1, the catalog's "
                "cancel_training_run)."
            ),
            ocl=(
                "trainingRuns[training_run].state = #Configured or "
                "trainingRuns[training_run].state = #Finished or trainingRuns[training_run].state "
                "= #Failed IMPLIES raise TrainingRunNotCancellable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The run is Failed.",
            ocl="trainingRuns[training_run]^set_state(#Failed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason is cancelada, marked cancelled.",
            ocl="trainingRuns[training_run]^set_stopReason('cancelada')",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The checkpoint stays seven days.",
            ocl="trainingRuns[training_run]^set_checkpointKeptUntil(TrustedClock.now() + 7 days)",
            guard="this computer holds a checkpoint of the run",
        ),
        Clause.postcondition(
            "Q4",
            "The run's period ends now.",
            ocl=(
                "trainingRuns[training_run]^set_period(Interval{trainingRuns[training_run].period.s"
                "tart, "
                "TrustedClock.now()})"
            ),
            guard="the run had started",
        ),
    ),
)

TestContract = CONTRACT.tests()
