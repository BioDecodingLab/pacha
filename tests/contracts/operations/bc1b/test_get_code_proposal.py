"""The contract tests of get_code_proposal, an operation of Annotation.

The operation names who holds a taken code and proposes the next code that no individual of the
species ever held. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_code_proposal",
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
        Clause.precondition(
            "P3",
            (
                "The code is taken by an individual of the species, a merged one or a deleted one "
                "(UC-49 E1)."
            ),
            ocl="individuals->exists(i | i.species.id = species and i.code = code)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: taken, held_by, proposed.",
            ocl=(
                "Tuple{taken = code, held_by = individuals->any(i | i.code = code).state, proposed "
                "= nextCodeNeverUsed(species)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
