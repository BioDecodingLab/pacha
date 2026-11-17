"""The contract tests of discard_assignment_answers, an operation of Annotation.

The operation discards the answers of the assignment on the named fields, with a reason. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="discard_assignment_answers",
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
            "An assignment with this identifier exists in Annotation's store (UC-07 V5.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "Every field named exists and the batch asks it (UC-07 V5.1).",
            ocl=(
                "discarded_fields->forAll(f | a_assignment.batch.askedFields->exists(g | g.id = f))"
            ),
            param="discarded_fields",
        ),
        Clause.precondition(
            "P4",
            "The assignment is Complete (UC-07 V5.1).",
            ocl="a_assignment.state = #Complete",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new discard exists.",
            ocl="new_discard.new_instance_of(Discard)",
            guard="for the fields she discards",
        ),
        Clause.postcondition(
            "Q2",
            "The discard names each answer of the assignment on the fields she discards.",
            ocl="new_discard^add_discardedAnswers(o)",
            guard="for the fields she discards, for each such answer",
        ),
        Clause.postcondition(
            "Q3",
            "The discard records when it was made.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard="for the fields she discards",
        ),
        Clause.postcondition(
            "Q4",
            "The discard carries her reason.",
            ocl="new_discard^set_reason(reason)",
            guard="for the fields she discards",
        ),
    ),
)

TestContract = CONTRACT.tests()
