"""The contract tests of get_evaluation_out_of_memory, an operation of Models.

The operation returns the training of the evaluation that ran out of memory and the smaller batch
size PACHA proposes. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_out_of_memory",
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
            "An evaluation with this identifier exists (UC-32 E13.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation_training, "
                "smaller_batch_size."
            ),
            ocl=(
                "e.ownRuns->any(t | t.stopReason = 'out of graphics memory')->collect(t | "
                "Tuple{evaluation_training = t.id, smaller_batch_size = t.batchSize div 2})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
