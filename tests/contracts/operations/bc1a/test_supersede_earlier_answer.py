"""The contract tests of supersede_earlier_answer, an operation of Annotation.

The operation makes the later of two answers on a field Current and the earlier one Superseded,
whatever order they arrived in. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="supersede_earlier_answer",
    query=False,
    definitions=(
        Definition(
            "twoAnswers",
            ocl=(
                "assignments[annotator].answers->select(o | o.fieldOfASequence.sequence.id = "
                "sequence and o.fieldOfASequence.field.id = field)"
            ),
            reads="own store, Assignment.answers",
        ),
        Definition(
            "earlier",
            ocl="twoAnswers->sortedBy(classificationTimestamp)->first()",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 E12.1).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists, read through the Media view (UC-02 E12.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "An observation field with this identifier exists in the organisation (UC-02 E12.1).",
            ocl="fields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P4",
            "She has two answers on that field of the sequence (UC-02 E12.1).",
            ocl="twoAnswers->size() = 2",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The answer written first is Superseded by the later one; the state follows from "
                "the later answer, and the record stays in the history."
            ),
            ocl="earlier^set_state(#Superseded)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
