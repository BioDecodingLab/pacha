"""The contract tests of lift_field_restriction, an operation of Annotation.

A coordinator lifts the restricted mark of a field, so every member sees it again. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="lift_field_restriction",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-43 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "An observation field with this identifier exists (UC-43 main-update.1, UC-43 "
                "main-delete.1)."
            ),
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P3",
            "The field is restricted (UC-43 V7.1).",
            ocl="a_field.readers <> #EveryMember",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The field is readable by every member again.",
            ocl="a_field^set_readers(#EveryMember)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
