"""The contract tests of list_field_needs, an operation of Annotation.

The operation lists the fields of the sequence with their state and the answers each still needs.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_field_needs",
    query=True,
    definitions=(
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
            "A sequence with this identifier exists, read through the Media view (UC-02 V10.4).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, state, "
                "answers_still_needed."
            ),
            ocl=(
                "a_sequence.fields->collect(g | Tuple{field = g.field.id, state = g.state, "
                "answers_still_needed = g.answersStillNeeded})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
