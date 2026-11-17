"""The contract tests of get_batch_progress, an operation of Annotation.

The operation returns how far each field of the batch has got and who holds it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_batch_progress",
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
            "A person with this identifier exists in the organisation (UC-52 V6.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-52 V6.1).",
            ocl="a_batch->notEmpty()",
            param="batch",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, field_progress, "
                "share_complete, holders."
            ),
            ocl=(
                "Tuple{batch = a_batch.id, field_progress = a_batch.fieldProgress(), "
                "share_complete = a_batch.shareComplete(), holders = a_batch.assignments->select(a "
                "| a.state = #Issued or a.state = #BeingWorked)->collect(a | "
                "a.holder.id)->asSet()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
