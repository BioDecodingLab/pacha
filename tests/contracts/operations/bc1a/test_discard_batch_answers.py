"""The contract tests of discard_batch_answers, an operation of Annotation.

The operation discards every answer given in the batch, with a reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="discard_batch_answers",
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
            "A person with this identifier exists in the organisation (UC-06 V10.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 V10.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            "The batch is Complete (UC-06 V10.1).",
            ocl="a_batch.state = #Complete",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new discard exists.",
            ocl="new_discard.new_instance_of(Discard)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The discard names each answer given in the batch.",
            ocl="new_discard^add_discardedAnswers(o)",
            guard="for each answer given in the batch",
        ),
        Clause.postcondition(
            "Q3",
            "The discard records when it was made.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The discard carries her reason.",
            ocl="new_discard^set_reason(reason)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
