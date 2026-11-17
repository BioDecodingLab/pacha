"""The contract tests of cancel_evaluation, an operation of Models.

The ML practitioner cancels an evaluation that is queued, running, interrupted or out on an HPC,
after the warning of the hours lost. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="cancel_evaluation",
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
            "An evaluation with this identifier exists (UC-32 V2.2).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.exception(
            "X1",
            errors.EvaluationNotCancellable,
            "The evaluation is Finished or Failed (UC-32 V2, the catalog's cancel_evaluation).",
            ocl=(
                "evaluations[evaluation].state = #Finished or evaluations[evaluation].state = "
                "#Failed IMPLIES raise EvaluationNotCancellable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The evaluation is Failed.",
            ocl="evaluations[evaluation]^set_state(#Failed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reason is cancelada.",
            ocl="evaluations[evaluation]^set_stopReason('cancelada')",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
