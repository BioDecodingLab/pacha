"""The contract tests of abandon_partition, an operation of Annotation.

The operation drops the partition proposal and releases its lock. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="abandon_partition",
    query=False,
    definitions=(
        Definition(
            "a_lock",
            ocl="partitionLocks[lock]",
            reads="own store, partition lock (strike S12)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V4.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "V4.1)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.postcondition(
            "Q1",
            "Her partition lock ends; no batch is created.",
            ocl="a_lock^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
