"""The contract tests of get_removal_summary, an operation of Annotation.

The operation reports what a deletion removed and how many sequences PACHA judged again. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_removal_summary",
    query=True,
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
                "The field, or the field of the value, was deleted: a record of its removal exists "
                "(UC-43 main-delete.2)."
            ),
            ocl="removalOf(field)->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P3",
            "When a value is given, a record of its removal exists (UC-43 main-delete.2).",
            ocl="value->notEmpty() implies removalOf(value)->notEmpty()",
            param="value",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: removed_field, "
                "removed_value, open_batches_left, sequences_judged_again."
            ),
            ocl=(
                "Tuple{removed_field = if value->isEmpty() then removalOf(field).name else None "
                "endif, removed_value = if value->isEmpty() then None else removalOf(value).name "
                "endif, open_batches_left = removalOf(field).openBatches()->collect(b | b.code), "
                "sequences_judged_again = removalOf(field).openBatches()->collect(b | "
                "b.sequences)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
