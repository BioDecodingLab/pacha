"""The contract tests of get_current_answer, an operation of Annotation.

The operation returns the Current answers the annotator gave on the sequence, if any. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_current_answer",
    query=True,
    definitions=(
        Definition(
            "currentOnes",
            ocl=(
                "assignments[annotator].answers->select(o | o.fieldOfASequence.sequence.id = "
                "sequence and o.state = #Current)"
            ),
            reads="own store, Assignment.answers",
        ),
        Definition(
            "twoAnswers",
            ocl=(
                "currentOnes->union(assignments[annotator].answers->select(o | "
                "o.fieldOfASequence.sequence.id = sequence))"
            ),
            reads="own store, Assignment.answers",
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
            "A sequence with this identifier exists, read through the Media view (UC-02 main.4).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "When she answered one field from two computers, the later answer is already "
                "Current (UC-02 E12, UC-02 E12.1)."
            ),
            ocl=(
                "twoAnswers->forAll(a | a.state = #Current implies a.classificationTimestamp = "
                "latest)"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, track_answers, "
                "blank, marked_camera_setup, raised_counts, comment, time_on_screen, "
                "second_look_confirmed."
            ),
            ocl="if currentOnes->isEmpty() then None else SequenceAnswer.from(currentOnes) endif",
        ),
    ),
)

TestContract = CONTRACT.tests()
