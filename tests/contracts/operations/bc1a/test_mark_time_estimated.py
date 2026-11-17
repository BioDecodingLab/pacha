"""The contract tests of mark_time_estimated, an operation of Annotation.

The operation marks as estimated the time at which an answer written offline was written. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="mark_time_estimated",
    query=False,
    definitions=(
        Definition(
            "her_answer",
            ocl=(
                "assignments[annotator].answers->select(o | o.fieldOfASequence.sequence.id = "
                "sequence and o.fieldOfASequence.field.id = field and o.state = "
                "#Current)->any(true)"
            ),
            reads="own store, Assignment.answers",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 E12.2).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists, read through the Media view (UC-02 E12.2).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "An observation field with this identifier exists in the organisation (UC-02 E12.2).",
            ocl="fields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P4",
            (
                "She has a Current answer of her own on that field of the sequence that she wrote "
                "offline (UC-02 E12.2)."
            ),
            ocl="her_answer->notEmpty() and her_answer.arrivedAt->isEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The answer marks its time as estimated.",
            ocl="her_answer^set_timeEstimated(true)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
