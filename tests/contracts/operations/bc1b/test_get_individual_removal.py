"""The contract tests of get_individual_removal, an operation of Annotation.

The operation reports the code of a deleted individual and whether the deletion followed a
correction of the species. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_removal",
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
            "The individual was deleted: its record shows a deletion date (UC-49 main-delete.2).",
            ocl=(
                "individuals[individual]->notEmpty() and "
                "individuals[individual].deletedAt->notEmpty()"
            ),
            param="individual",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: code, species_corrected.",
            ocl=(
                "Tuple{code = an_individual.code, species_corrected = "
                "an_individual.deletedAfterSpeciesCorrection()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
