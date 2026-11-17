"""The contract tests of get_partition_result, an operation of Annotation.

The operation returns what became of the partition: whether the coordinator's record counted, or
which earlier act came first. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_partition_result",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.4).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "main.4)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batches, "
                "assignments_closed, sequences_freed, answers_discarded, fields_reopened, counted, "
                "earlier_act."
            ),
            ocl="partitionResult(lock)",
        ),
    ),
)

TestContract = CONTRACT.tests()
