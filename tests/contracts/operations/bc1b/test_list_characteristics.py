"""The contract tests of list_characteristics, an operation of Annotation.

The operation lists the characteristics kept for a species, with their wording. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_characteristics",
    query=True,
    definitions=(
        Definition(
            "a_species",
            ocl="species[species]",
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
            (
                "A species with this identifier exists on the list of species identified "
                "individually (UC-49 main-create.1, D-284)."
            ),
            ocl="species[species]->notEmpty() and species[species].identifiedIndividually",
            param="species",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: characteristic, wording.",
            ocl=(
                "characteristics->select(c | c.species.id = species)->collect(c | "
                "Tuple{characteristic = c.id, wording = c.wording})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
