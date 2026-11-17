"""The contract tests of list_dependency_circle, an operation of Annotation.

The operation names the fields of the circle that a change of dependencies would close. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_dependency_circle",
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
            "Every field the change depends on exists (UC-43 E9, UC-43 main-update.1, D-805).",
            ocl="depends_on->forAll(x | observationFields[x]->notEmpty())",
            param="depends_on",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: names.",
            ocl="a_field.circleThrough(depends_on)->collect(f | f.name)",
        ),
    ),
)

TestContract = CONTRACT.tests()
