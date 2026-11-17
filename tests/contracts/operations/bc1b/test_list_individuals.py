"""The contract tests of list_individuals, an operation of Annotation.

The operation lists the individuals of a species in the catalogue, narrowed by characteristics, each
with its code, best photo and number of sightings. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_individuals",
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
                "Every characteristic she narrows by comes from the list of the species (UC-49 "
                "main-retrieve.1)."
            ),
            ocl=(
                "characteristics->forAll(c | characteristics[c]->notEmpty() and "
                "characteristics[c].species.id = species)"
            ),
            param="characteristics",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: individual, code, "
                "characteristics, best_photo, sightings."
            ),
            ocl=(
                "individuals->select(i | i.species.id = species and i.state <> #Merged and i.state "
                "<> #Deleted and characteristics->forAll(c | i.characteristics->exists(x | x.id = "
                "c)))->collect(i | Tuple{individual = i.id, code = i.code, characteristics = "
                "i.characteristics->collect(x | x.id), best_photo = i.bestPhoto(), sightings = "
                "i.sightingCount})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
