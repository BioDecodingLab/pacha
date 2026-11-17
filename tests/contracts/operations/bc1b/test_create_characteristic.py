"""The contract tests of create_characteristic, an operation of Annotation.

An expert adds a characteristic to the list kept for a species. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="create_characteristic",
    query=False,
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
        Clause.exception(
            "X1",
            errors.CharacteristicAlreadyListed,
            (
                "The list of the species already holds a characteristic with this wording (UC-49 "
                "V4.1)."
            ),
            ocl=(
                "characteristics->exists(c | c.species = species and c.wording.holds(wording)) "
                "IMPLIES raise CharacteristicAlreadyListed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new characteristic exists.",
            ocl="new_characteristic.new_instance_of(Characteristic)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The characteristic takes her wording, signed by her.",
            ocl="new_characteristic^set_wording(wording)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The characteristic belongs to the list of the species.",
            ocl="new_characteristic^add_species(a_species)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
