"""The contract tests of hand_back_assignment, an operation of Annotation.

The operation hands the assignment back for the given reason and closes it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="hand_back_assignment",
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
            "A person with this identifier exists in the organisation (UC-05 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-05 main.3).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "She holds the assignment (UC-05 pre).",
            ocl="a_assignment.holder.id = holder",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "A hand-back for another reason comes with a note (UC-05 E3, I-53).",
            ocl="reason = #anotherReason implies note->notEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment is Reassigned, Handed back or Cancelled, or its batch is Cancelled "
                "(UC-05 E2)."
            ),
            ocl=(
                "a_assignment.state = #Reassigned or a_assignment.state = #HandedBack or "
                "a_assignment.state = #Cancelled or a_assignment.batch.state = #Cancelled IMPLIES "
                "raise AssignmentNoLongerOpen"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new hand-back exists.",
            ocl="new_closing.new_instance_of(HandBack)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The hand-back closes her assignment.",
            ocl="new_closing^add_assignment(a_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The hand-back records when it closed the assignment.",
            ocl="new_closing^set_closedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The hand-back carries her reason.",
            ocl="new_closing^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The hand-back carries her note.",
            ocl="new_closing^set_note(note)",
            guard="she wrote a note",
        ),
    ),
)

TestContract = CONTRACT.tests()
