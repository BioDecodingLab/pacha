"""The contract tests of delete_field_value, an operation of Annotation.

An expert or a coordinator deletes a value that no answer uses. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="delete_field_value",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "a_value",
            ocl="a_field.values->any(v | v.id = value)",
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
            "A value with this identifier belongs to the field (UC-43 main-delete.1).",
            ocl="a_field.values->exists(v | v.id = value)",
            param="value",
        ),
        Clause.precondition(
            "P4",
            (
                'The field is not one of PACHA\'s two fixed fields, "Cuántos" and "Tipo de '
                'observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).'
            ),
            ocl="not a_field.fixed",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The field is not hidden from her: it is unrestricted, or its mark admits her "
                "(UC-43 main-update.1, UC-43 main-retrieve.2, D-360, D-955)."
            ),
            ocl="a_field.readers = #EveryMember or PeopleView[member].mayRead(a_field)",
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "When a model in use still proposes what she retires or deletes, she saw the count "
                "of those proposals and confirmed (UC-43 E2)."
            ),
            ocl="count_proposals_naming(member, field, value) = 0 or warningConfirmed(member)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.FieldOrValueInUse,
            "An answer uses the value (UC-43 E3, D-370).",
            ocl="a_value.observations->notEmpty() IMPLIES raise FieldOrValueInUse",
        ),
        Clause.postcondition(
            "Q1",
            "The value is deleted.",
            ocl="a_value^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
