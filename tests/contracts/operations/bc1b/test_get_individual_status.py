"""The contract tests of get_individual_status, an operation of Annotation.

The operation says whether an individual is still in the catalogue, was merged into another, or was
deleted. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_status",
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
            (
                "A person with this identifier exists and holds the expert or specialist role "
                "(UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "An individual with this identifier exists, in the catalogue, merged or deleted "
                "(UC-48 E5)."
            ),
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: individual, state, "
                "merged_into."
            ),
            ocl=(
                "Tuple{individual = an_individual.id, state = an_individual.state, merged_into = "
                "if an_individual.state = #Merged then an_individual.mergesAbsorbed->any(m | "
                "m.undoneAt->isEmpty()).kept.id else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
