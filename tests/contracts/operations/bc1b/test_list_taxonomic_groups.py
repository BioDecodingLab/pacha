"""The contract tests of list_taxonomic_groups, an operation of Annotation.

The operation lists the taxonomic groups of the organisation's species list, each class, order and
family once; the list is empty until the organisation gives its species table (UC-43 V2). The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_taxonomic_groups",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert, specialist or "
                "coordinator role (UC-36 pre, D-768)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: group, name, rank.",
            ocl=(
                "taxonomicGroups->select(g | not taxonomicGroups->exists(o | o.rank = g.rank and "
                "o.name = g.name and o.id < g.id))->sortedBy(g | g.rank, g.name)->collect(g | "
                "Tuple{group = g.id, name = g.name, rank = g.rank})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
