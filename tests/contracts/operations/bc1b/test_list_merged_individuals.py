"""The contract tests of list_merged_individuals, an operation of Annotation.

The operation shows both individuals of an undone merge as they were before it, with their
sightings, photos, characteristics and descriptions. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_merged_individuals",
    query=True,
    definitions=(
        Definition(
            "a_merge",
            ocl="merges[merge]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-49 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A merge with this identifier exists (UC-49 V5.2).",
            ocl="merges[merge]->notEmpty()",
            param="merge",
        ),
        Clause.precondition(
            "P3",
            "The merge was undone (UC-49 V5.2).",
            ocl="a_merge.undoneAt->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: view, sightings, "
                "sequences_with_pending_answers, flanks_without_photo."
            ),
            ocl="Set{a_merge.kept, a_merge.absorbed}->collect(i | detailAsBefore(i, a_merge))",
        ),
    ),
)

TestContract = CONTRACT.tests()
