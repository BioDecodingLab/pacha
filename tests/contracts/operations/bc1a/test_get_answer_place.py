"""The contract tests of get_answer_place, an operation of Annotation.

The operation returns where the expert's answer on a field that is not Final belongs. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_answer_place",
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
            "A person with this identifier exists in the organisation (UC-18 E1.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-18 E1.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: result.",
            ocl=(
                "if a_field.queueEntries->exists(e | e.waiting) then #ReviewBatch else if "
                "a_field.needsAnotherExpert then #AnotherExpertOrSpecialist else #AnnotateSequence "
                "endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
