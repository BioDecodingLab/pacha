"""The contract tests of retry_evaluation, an operation of Models.

The ML practitioner retries an Interrupted evaluation, which continues from the last photo scored.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="retry_evaluation",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-32 E12.2, UC-39 V2.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.precondition(
            "P3",
            "The computer key names this computer (UC-32 E12.2).",
            ocl=(
                "ComputerKeyView[this_computer]->notEmpty() and "
                "ComputerKeyView[this_computer].isThisComputer"
            ),
            param="this_computer",
        ),
        Clause.precondition(
            "P4",
            "The evaluation is Interrupted (UC-32 E12.1, UC-32 E12.2).",
            ocl="evaluations[evaluation].state = #Interrupted",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The evaluation is Running again from the last photo scored.",
            ocl="evaluations[evaluation]^set_state(#Running)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason of the earlier stop is cleared.",
            ocl="evaluations[evaluation]^set_stopReason(null)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
