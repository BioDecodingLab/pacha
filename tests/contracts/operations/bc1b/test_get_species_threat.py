"""The contract tests of get_species_threat, an operation of Annotation.

The operation returns the threat categories of a species on the IUCN list and on the national list,
and whether it is sensitive. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_species_threat",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
        Definition(
            "a_species",
            ocl="species[species]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-37 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A species with this identifier exists (UC-37 E5).",
            ocl="species[species]->notEmpty()",
            param="species",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: species, iucn, national, "
                "sensitive."
            ),
            ocl=(
                "Tuple{species = species, iucn = "
                "rule_in_force.speciesConsensusSetting[a_species].iucnCategory, national = "
                "rule_in_force.speciesConsensusSetting[a_species].nationalCategory, sensitive = "
                "a_species.sensitive}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
