"""The contract tests of delete_evaluation, an operation of Models.

The ML practitioner deletes an evaluation that nobody reviewed, started by mistake. The generator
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
    operation="delete_evaluation",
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
            "An evaluation with this identifier exists (UC-32 V1.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.precondition(
            "P3",
            (
                "The evaluation is not queued, running, interrupted or out on an HPC; she "
                "cancelled it first (UC-32 V1.1, UC-32 V2)."
            ),
            ocl=(
                "evaluations[evaluation].state = #Finished or evaluations[evaluation].state = "
                "#Failed"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.EvaluationReviewed,
            "An expert reviewed the evaluation meanwhile (UC-32 E11, D-216).",
            ocl="evaluations[evaluation].verdict->notEmpty() IMPLIES raise EvaluationReviewed",
        ),
        Clause.postcondition(
            "Q1",
            "The evaluation is removed.",
            ocl="evaluations[evaluation]^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
