"""The contract tests of undo_merge, an operation of Annotation.

An expert undoes a merge made by mistake; both individuals return as they were before it and the
merge stays in the history. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="undo_merge",
    query=False,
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
            "A merge with this identifier exists (UC-49 V5.1).",
            ocl="merges[merge]->notEmpty()",
            param="merge",
        ),
        Clause.precondition(
            "P3",
            "The merge is not undone yet (UC-49 V5.1, D-1015).",
            ocl="a_merge.undoneAt->isEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The merge records when it was undone; it stays in the history.",
            ocl="a_merge^set_undoneAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The photos that the merge moved go back to the individual that held them.",
            ocl=(
                "a_merge.absorbed.referencePhotos->select(p | p.movedBy(a_merge))->forAll(p | "
                "p^replace_individual(a_merge.absorbed))"
            ),
            guard="the merge moved photos",
        ),
        Clause.postcondition(
            "Q3",
            "The individual kept carries the characteristics it had before the merge.",
            ocl="a_merge.kept^replace_characteristics(asBeforeMerge(a_merge.kept).characteristics)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The individual absorbed carries the characteristics it had before the merge.",
            ocl=(
                "a_merge.absorbed^replace_characteristics(asBeforeMerge(a_merge.absorbed).character"
                "istics)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The individual kept takes the description it had before the merge.",
            ocl="a_merge.kept^set_description(asBeforeMerge(a_merge.kept).description)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The individual absorbed takes the description it had before the merge.",
            ocl="a_merge.absorbed^set_description(asBeforeMerge(a_merge.absorbed).description)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
