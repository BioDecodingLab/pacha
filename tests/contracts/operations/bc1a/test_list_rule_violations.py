"""The contract tests of list_rule_violations, an operation of Annotation.

The operation lists the consistency rules that the answer breaks, each with the part that breaks it
and whether it blocks the save. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_rule_violations",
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
            "A sequence with this identifier exists, read through the Media view (UC-02 main.3).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, field and value that the answer names exists, and every track "
                "belongs to the sequence (UC-02 main.3, UC-02 E5.1)."
            ),
            ocl=(
                "answer.sequence = sequence and answer.track_answers->forAll(t | "
                "a_sequence.tracks->exists(k | k.id = t.track))"
            ),
            param="answer",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: rule, track, field, severity.",
            ocl="consistencyRules->collect(r | r.violationsOf(answer))->flatten()",
        ),
    ),
)

TestContract = CONTRACT.tests()
