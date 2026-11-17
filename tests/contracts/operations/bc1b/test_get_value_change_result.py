"""The contract tests of get_value_change_result, an operation of Annotation.

The operation shows the values that a split or a merge retired and the values that replace them. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_value_change_result",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "change",
            ocl="lastChange(member, a_field)",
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
            "She saved a split or a merge on the field (UC-43 V3.2).",
            ocl="lastChange(member, a_field)->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: old_values, new_values.",
            ocl=(
                "Tuple{old_values = change.replacedValues()->collect(v | valueView(v)), new_values "
                "= change.replacingValues()->collect(v | valueView(v))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
