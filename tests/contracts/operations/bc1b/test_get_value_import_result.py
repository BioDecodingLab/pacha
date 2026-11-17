"""The contract tests of get_value_import_result, an operation of Annotation.

The operation shows the values that the last list or table added, those refused as already in use,
and the threat categories that PACHA proposes to the coordinators. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_value_import_result",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "import",
            ocl="lastImport(member, a_field)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or coordinator role "
                "(UC-43 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "An observation field with this identifier exists (UC-43 main-update.1, UC-43 "
                "main-delete.1)."
            ),
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P3",
            "She added a list or a table to the field (UC-43 V2.2).",
            ocl="lastImport(member, a_field)->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: added, refused, "
                "threat_proposals."
            ),
            ocl=(
                "Tuple{added = import.addedValues()->collect(v | v.name), refused = "
                "import.refusedNames(), threat_proposals = import.proposals()->collect(p | "
                "Tuple{scientific_name = p.species.scientificName, iucn_category = "
                "p.iucnCategory(), national_category = p.nationalCategory()})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
