"""The contract tests of get_out_of_memory_proposal, an operation of Models.

The operation returns the smaller batch size that PACHA proposes after the run ran out of memory,
with the configuration it would continue with. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_out_of_memory_proposal",
    query=True,
    definitions=(
        Definition(
            "r",
            ocl="trainingRuns[training_run]",
            reads="own store",
        ),
    ),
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
            "A training run with this identifier exists (UC-29 E20.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: training_run, "
                "smaller_batch_size, configuration."
            ),
            ocl=(
                "Tuple{training_run = r.asSummary(), smaller_batch_size = r.batchSize div 2, "
                "configuration = r.continuationConfiguration()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
