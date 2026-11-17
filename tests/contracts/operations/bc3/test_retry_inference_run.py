"""The contract tests of retry_inference_run, an operation of Models.

The person retries an Interrupted inference run, which continues from the last sequence it finished.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="retry_inference_run",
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
            "An inference run with this identifier exists (UC-33 E10.2).",
            ocl="inferenceRuns[inference_run]->notEmpty()",
            param="inference_run",
        ),
        Clause.precondition(
            "P3",
            "The run is Interrupted (UC-33 E10.1, UC-33 E10.2).",
            ocl="inferenceRuns[inference_run].state = #Interrupted",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The run is Running again from the last sequence it finished.",
            ocl="inferenceRuns[inference_run]^set_state(#Running)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason of the earlier stop is cleared.",
            ocl="inferenceRuns[inference_run]^set_stopReason(null)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
