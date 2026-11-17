"""The contract tests of restart_evaluation_training, an operation of Models.

The ML practitioner restarts the training run of the evaluation with a smaller batch size; the
evaluation records that batch size with its figures. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="restart_evaluation_training",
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
                "A training run with this identifier exists, and it belongs to the evaluation "
                "(UC-32 E13.2, Evaluation.ownRuns)."
            ),
            ocl=(
                "trainingRuns[own_run]->notEmpty() and trainingRuns[own_run].servesEvaluation = "
                "evaluations[evaluation]"
            ),
            param="own_run",
        ),
        Clause.precondition(
            "P4",
            (
                "The batch size is smaller than the one that ran out of memory (UC-32 E13.1, UC-32 "
                "E13.2)."
            ),
            ocl="batch_size < trainingRuns[own_run].batchSize",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The training of the evaluation takes the smaller batch size.",
            ocl="trainingRuns[own_run]^set_batchSize(batch_size)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The training runs again.",
            ocl="trainingRuns[own_run]^set_state(#Running)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
