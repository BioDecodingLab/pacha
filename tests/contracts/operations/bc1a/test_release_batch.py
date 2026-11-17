"""The contract tests of release_batch, an operation of Annotation.

The operation releases a batch held off the offer after a hand-back for a media problem. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="release_batch",
    query=False,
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
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-07 V9.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            "The batch is an annotation batch held off the offer (UC-07 V9.1).",
            ocl="a_batch.oclIsKindOf(AnnotationBatch) and a_batch.heldOffOffer",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The batch is no longer held off the offer.",
            ocl="a_batch^set_heldOffOffer(false)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
