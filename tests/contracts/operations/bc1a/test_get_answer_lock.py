"""The contract tests of get_answer_lock, an operation of Annotation.

The operation returns whether the person's answer on the field is locked, and whether she may still
comment or escalate. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_answer_lock",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_field.observations->select(o | o.oclIsKindOf(Answer) and o.classifiedBy.id = "
                "member)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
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
            (
                "A person with this identifier exists in the organisation (UC-16 V12.1, UC-18 "
                "E5.1, UC-48 V6.1)."
            ),
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "V12.1, UC-18 E5.1, UC-48 V6.1)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: locked, may_add_comment, "
                "may_escalate."
            ),
            ocl=(
                "Tuple{locked = her_answer->notEmpty() and her_answer.locked, may_add_comment = "
                "her_answer->notEmpty() and her_answer.locked, may_escalate = a_field.state <> "
                "#Final and a_person.rolesInForce->includes(#expert)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
