"""The contract tests of list_merges, an operation of Annotation.

The operation lists the merges in force that joined an individual with another. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_merges",
    query=True,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals[individual]",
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
            "An individual with this identifier exists in the catalogue (UC-49 V5.1).",
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: merge, kept, absorbed, "
                "made_by, made_at."
            ),
            ocl=(
                "(an_individual.mergesKept->union(an_individual.mergesAbsorbed))->select(m | "
                "m.undoneAt->isEmpty())->collect(m | Tuple{merge = m.id, kept = m.kept.code, "
                "absorbed = m.absorbed.code, made_by = recordAuthor(m), made_at = m.mergedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
