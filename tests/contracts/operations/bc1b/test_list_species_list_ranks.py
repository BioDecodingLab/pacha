"""The contract tests of list_species_list_ranks, an operation of Annotation.

The operation lists the taxon ranks that the species list holds, so that she compares species
answers at one of them. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_species_list_ranks",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-09 E2.1, "
                "UC-09 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            "The query returns its result.",
            ocl="species->collect(s | s.rank)->asSet()->asSequence()",
        ),
    ),
)

TestContract = CONTRACT.tests()
