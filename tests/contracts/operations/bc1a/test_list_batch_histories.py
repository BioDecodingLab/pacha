"""The contract tests of list_batch_histories, an operation of Annotation.

The operation lists the batches that match the filter, with the history of their assignments. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_batch_histories",
    query=True,
    definitions=(
        Definition(
            "batchesShown",
            ocl=(
                "batches->select(b | (filter.batch->isEmpty() or b.id = filter.batch) and "
                "b.assignments->exists(a | (filter.person->isEmpty() or a.holder.id = "
                "filter.person) and (filter.state->isEmpty() or a.state = filter.state)))"
            ),
            reads="own store, Batch.assignments",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-42 main.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "When the filter names a batch or a person, each exists (UC-42 main.1).",
            ocl=(
                "(filter.batch->isEmpty() or batches[filter.batch]->notEmpty()) and "
                "(filter.person->isEmpty() or PeopleView[filter.person]->notEmpty())"
            ),
            param="filter",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, hand_backs, "
                "people_replaced, escalations."
            ),
            ocl=(
                "batchesShown->collect(b | Tuple{batch = b.code, hand_backs = b.handBackEntries(), "
                "people_replaced = b.replacedNames(), escalations = b.escalationEntries()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
