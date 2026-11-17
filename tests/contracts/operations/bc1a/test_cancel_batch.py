"""The contract tests of cancel_batch, an operation of Annotation.

The operation cancels the batch with a reason and either keeps or discards the answers given in it.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="cancel_batch",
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
            "A person with this identifier exists in the organisation (UC-06 V6.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 V6.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            "The batch is open, not Cancelled, not Deleted (UC-06 V6.1).",
            ocl="a_batch.state = #Open",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The batch records its cancel reason; its state Cancelled follows from it.",
            ocl="a_batch^set_cancelReason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "A new cancellation exists.",
            ocl="new_closing.new_instance_of(Cancellation)",
            guard="for each assignment of the batch that is Issued or Being worked (UC-06 V6.2)",
        ),
        Clause.postcondition(
            "Q3",
            "The cancellation closes that assignment.",
            ocl="new_closing^add_assignment(a)",
            guard="for each such assignment",
        ),
        Clause.postcondition(
            "Q4",
            "The cancellation records when it closed the assignment.",
            ocl="new_closing^set_closedAt(TrustedClock.now())",
            guard="for each such assignment",
        ),
        Clause.postcondition(
            "Q5",
            "The cancellation carries her reason.",
            ocl="new_closing^set_reason(reason)",
            guard="for each such assignment",
        ),
        Clause.postcondition(
            "Q6",
            "A new discard exists.",
            ocl="new_discard.new_instance_of(Discard)",
            guard="she chose to discard the answers (answers = Discard)",
        ),
        Clause.postcondition(
            "Q7",
            "The discard names each answer given in the batch.",
            ocl="new_discard^add_discardedAnswers(o)",
            guard="she chose to discard, for each answer given in the batch",
        ),
        Clause.postcondition(
            "Q8",
            "The discard records when it was made.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard="she chose to discard",
        ),
        Clause.postcondition(
            "Q9",
            "The discard carries her reason.",
            ocl="new_discard^set_reason(reason)",
            guard="she chose to discard",
        ),
    ),
)

TestContract = CONTRACT.tests()
