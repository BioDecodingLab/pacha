"""The contract tests of list_broken_consistency_rules, an operation of Annotation.

The operation lists the consistency rules that the answer would break, each with the part that
breaks it and its severity. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_broken_consistency_rules",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 E5.1, UC-18 E3.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "E5.1, UC-18 E3.1)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, box, value and rank that the answer names exists, and every named "
                "track belongs to the field's sequence (UC-16 E5.1, UC-18 E3.1)."
            ),
            ocl=(
                "answer.tracks->forAll(t | t.track->isEmpty() or a_field.sequence.tracks->exists(k "
                "| k.id = t.track))"
            ),
            param="answer",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: rule, part, severity.",
            ocl=(
                "ruleViolations(member, a_field, answer)->collect(v | Tuple{rule = v.rule, part = "
                "v.part.id, severity = v.severity})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
