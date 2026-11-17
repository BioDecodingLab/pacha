"""The contract tests of list_waiting_sequences, an operation of Annotation.

The operation lists the sequences of the batch that wait for an annotator. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_waiting_sequences",
    query=True,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.4).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 main.4).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, waiting_fields.",
            ocl=(
                "a_batch.waitingSequences()->collect(s | Tuple{sequence = s.id, waiting_fields = "
                "s.fieldsStillNeeded()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
