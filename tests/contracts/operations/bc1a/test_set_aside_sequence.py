"""The contract tests of set_aside_sequence, an operation of Annotation.

The operation puts the sequence aside for later and keeps the answers the annotator gave so far on
her computer. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="set_aside_sequence",
    query=False,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "a_batch",
            ocl="a_assignment.batch",
            reads="own store, Batch.assignments",
        ),
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads=(
                "own store; tracks and fields of the sequence belong to Annotation "
                "(Sequence.tracks, Sequence.fields)"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 V11.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "A sequence with this identifier exists, read through the Media view (UC-02 V11.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P4",
            (
                "Every track, field and value that the partial answer names exists, and every "
                "track belongs to the sequence (UC-02 V11.1, UC-02 E7.2)."
            ),
            ocl=(
                "partial_answer.track_answers->forAll(t | a_sequence.tracks->exists(k | k.id = "
                "t.track))"
            ),
            param="partial_answer",
        ),
        Clause.precondition(
            "P5",
            "She holds the assignment (UC-02 pre).",
            ocl="a_assignment.holder.id = annotator",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment is Reassigned, Handed back or Cancelled, or its batch is Cancelled "
                "(UC-02 E4, UC-02 E9, UC-02 E13)."
            ),
            ocl=(
                "a_assignment.state = #Reassigned or a_assignment.state = #HandedBack or "
                "a_assignment.state = #Cancelled or a_batch.state = #Cancelled IMPLIES raise "
                "AssignmentNoLongerOpen"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The assignment records when she first worked it.",
            ocl="a_assignment^set_openedAt(TrustedClock.now())",
            guard="a_assignment.openedAt is empty",
        ),
    ),
)

TestContract = CONTRACT.tests()
