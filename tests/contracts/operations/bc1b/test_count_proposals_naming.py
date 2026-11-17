"""The contract tests of count_proposals_naming, an operation of Annotation.

The operation counts the proposals of the model in use for the field that still name the value, or
the field, that the actor retires or deletes. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="count_proposals_naming",
    query=True,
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
            (
                "A person with this identifier exists and holds the expert or coordinator role "
                "(UC-43 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Coordinator)"
            ),
            param="member",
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
            "When a value is given, it belongs to the field (UC-43 E2).",
            ocl="value->notEmpty() implies a_field.values->exists(v | v.id = value)",
            param="value",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: count.",
            ocl=(
                "proposals->select(p | p.fieldOfASequence.field = a_field and "
                "p.madeByCurrentModel() and (value->isEmpty() or p.values->exists(v | v.id = "
                "value)))->size()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
