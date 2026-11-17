"""The contract tests of get_individual_by_code, an operation of Annotation.

The operation returns the individual of a species that carries a code, as get_individual does; the
screen asks it right after a save. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_by_code",
    query=True,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals->any(i | i.species.id = species and i.code = code)",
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
            "An individual of the species carries this code (UC-49 main-create.2).",
            ocl="individuals->exists(i | i.species.id = species and i.code = code)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: individual, species, code, "
                "characteristics, description, photos, version."
            ),
            ocl=(
                "Tuple{individual = an_individual.id, species = an_individual.species.id, code = "
                "an_individual.code, characteristics = an_individual.characteristics->collect(c | "
                "c.id), description = an_individual.description, photos = "
                "an_individual.referencePhotos->collect(p | photoView(p)), version = "
                "an_individual.currentVersion()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
