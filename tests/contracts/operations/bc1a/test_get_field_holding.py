"""The contract tests of get_field_holding, an operation of Annotation.

The operation returns who holds the field now, or why nobody does. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_field_holding",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[member]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 E4.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-19 E4.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            "She no longer holds the field (UC-19 E4.1).",
            ocl="not a_field.heldBy(member)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, holder.",
            ocl=(
                "Tuple{reason = a_field.holdingLostReason(member), holder = "
                "a_field.currentHolderName()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
