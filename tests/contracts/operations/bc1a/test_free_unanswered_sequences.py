"""The contract tests of free_unanswered_sequences, an operation of Annotation.

The operation frees the sequences of the batch that nobody has answered yet. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="free_unanswered_sequences",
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
            "A person with this identifier exists in the organisation (UC-06 V8.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 V8.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            "The batch is open, not Cancelled, not Deleted (UC-06 V8.1).",
            ocl="a_batch.state = #Open",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "She confirmed the warning when someone answered within the days of the notice of "
                "a silent assignment (UC-06 V8.1)."
            ),
            ocl="warning_confirmed or not a_batch.answeredWithinNoticeDays()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new freeing exists.",
            ocl="new_freeing.new_instance_of(Freeing)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The freeing records when it was made.",
            ocl="new_freeing^set_freedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The freeing carries her reason.",
            ocl="new_freeing^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The freeing ends the membership of each sequence that nobody answered.",
            ocl="new_freeing^add_freedMemberships(m)",
            guard="for each membership whose sequence has no answer given in this batch",
        ),
        Clause.postcondition(
            "Q5",
            "When nobody answered any sequence, the batch is cancelled as in V6.",
            ocl="a_batch^set_cancelReason(reason)",
            guard="every membership of the batch is freed (UC-06 V8.2)",
        ),
    ),
)

TestContract = CONTRACT.tests()
