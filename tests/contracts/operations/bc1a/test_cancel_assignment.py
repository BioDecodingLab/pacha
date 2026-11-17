"""The contract tests of cancel_assignment, an operation of Annotation.

The operation cancels the assignment and discards the answers on the named fields. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="cancel_assignment",
    query=False,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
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
            "An assignment with this identifier exists in Annotation's store (UC-07 V2.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "Every field named exists and the batch asks it (UC-07 V2.1).",
            ocl=(
                "discarded_fields->forAll(f | a_assignment.batch.askedFields->exists(g | g.id = f))"
            ),
            param="discarded_fields",
        ),
        Clause.precondition(
            "P4",
            "The assignment is Issued or Being worked (UC-07 V2.1).",
            ocl="a_assignment.state = #Issued or a_assignment.state = #BeingWorked",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new cancellation exists.",
            ocl="new_closing.new_instance_of(Cancellation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The cancellation closes the assignment.",
            ocl="new_closing^add_assignment(a_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The cancellation records when it closed the assignment.",
            ocl="new_closing^set_closedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The cancellation carries her reason.",
            ocl="new_closing^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "A new discard exists.",
            ocl="new_discard.new_instance_of(Discard)",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
        Clause.postcondition(
            "Q6",
            "The discard names each answer of the assignment on the fields she discards.",
            ocl="new_discard^add_discardedAnswers(o)",
            guard=(
                "she discards answers of some fields (discarded_fields is not empty), for each "
                "such answer"
            ),
        ),
        Clause.postcondition(
            "Q7",
            "The discard records when it was made.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
        Clause.postcondition(
            "Q8",
            "The discard carries her reason.",
            ocl="new_discard^set_reason(reason)",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
    ),
)

TestContract = CONTRACT.tests()
