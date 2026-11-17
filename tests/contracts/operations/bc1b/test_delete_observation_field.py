"""The contract tests of delete_observation_field, an operation of Annotation.

An expert or a coordinator deletes a field that no answer uses; its values go with it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="delete_observation_field",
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
            (
                'The field is not one of PACHA\'s two fixed fields, "Cuántos" and "Tipo de '
                'observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).'
            ),
            ocl="not a_field.fixed",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The field is not hidden from her: it is unrestricted, or its mark admits her "
                "(UC-43 main-update.1, UC-43 main-retrieve.2, D-360, D-955)."
            ),
            ocl="a_field.readers = #EveryMember or PeopleView[member].mayRead(a_field)",
            param=None,
        ),
        Clause.precondition(
            "P5",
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
            "An answer uses the field (UC-43 E3, D-370).",
            ocl=(
                "a_field.fieldsOfSequences->exists(f | f.observations->notEmpty()) IMPLIES raise "
                "FieldOrValueInUse"
            ),
        ),
        Clause.exception(
            "X2",
            errors.FieldHasCurrentDependents,
            "Other current fields depend on the field (UC-43 E11).",
            ocl=(
                "a_field.dependents->exists(f | not f.retired) IMPLIES raise "
                "FieldHasCurrentDependents"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The field is deleted, and its links to the open batches that ask it go with it.",
            ocl="a_field^destroy()",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "Each value of the field is deleted with it, since a value cannot exist without "
                "its field."
            ),
            ocl="a_field.values->forAll(v | v^destroy())",
            guard="the field has values",
        ),
    ),
)

TestContract = CONTRACT.tests()
