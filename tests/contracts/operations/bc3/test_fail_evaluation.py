"""The contract tests of fail_evaluation, an operation of Models.

The ML practitioner lets the evaluation fail after a training of it ran out of the graphics card's
memory. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="fail_evaluation",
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
            "An evaluation with this identifier exists (UC-32 E13.2).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.precondition(
            "P3",
            (
                "A training of the evaluation stopped for lack of graphics memory (UC-32 E13.1, "
                "UC-32 E13.2)."
            ),
            ocl=(
                "evaluations[evaluation].ownRuns->exists(t | t.stopReason = 'out of graphics "
                "memory')"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The evaluation is Failed.",
            ocl="evaluations[evaluation]^set_state(#Failed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason is the graphics card's memory.",
            ocl="evaluations[evaluation]^set_stopReason('out of graphics memory')",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
