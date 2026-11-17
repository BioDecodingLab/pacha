"""The contract tests of cancel_inference_run, an operation of Models.

The person cancels an inference run that is queued, running, interrupted or out on an HPC; the run
is Failed with the reason cancelada and writes no proposals. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="cancel_inference_run",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-33 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "An inference run with this identifier exists (UC-33 V3.1, UC-33 V7.1).",
            ocl="inferenceRuns[inference_run]->notEmpty()",
            param="inference_run",
        ),
        Clause.exception(
            "X1",
            errors.InferenceRunNotCancellable,
            "The run is Finished or Failed (UC-33 V3, the catalog's cancel_inference_run).",
            ocl=(
                "inferenceRuns[inference_run].state = #Finished or "
                "inferenceRuns[inference_run].state = #Failed IMPLIES raise "
                "InferenceRunNotCancellable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The run is Failed.",
            ocl="inferenceRuns[inference_run]^set_state(#Failed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason is cancelada.",
            ocl="inferenceRuns[inference_run]^set_stopReason('cancelada')",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The run's period ends now.",
            ocl=(
                "inferenceRuns[inference_run]^set_period(Interval{inferenceRuns[inference_run].peri"
                "od.start, "
                "TrustedClock.now()})"
            ),
            guard="the run had started",
        ),
    ),
)

TestContract = CONTRACT.tests()
