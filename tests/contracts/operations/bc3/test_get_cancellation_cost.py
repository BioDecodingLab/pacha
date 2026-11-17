"""The contract tests of get_cancellation_cost, an operation of Models.

The operation returns the running time that cancelling the evaluation would lose, when the
evaluation has finished any run. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_cancellation_cost",
    query=True,
    definitions=(
        Definition(
            "e",
            ocl="evaluations[evaluation]",
            reads="own store",
        ),
    ),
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
            "An evaluation with this identifier exists (UC-32 V2.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl=(
                "if e.ownRuns->select(t | t.state = #Finished)->isEmpty() then None else "
                "e.ownRuns->select(t | t.state = #Finished).computeTime->sum() endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
