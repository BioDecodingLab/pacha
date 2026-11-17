"""The contract tests of list_threat_category_proposals, an operation of Annotation.

The operation lists the threat categories that experts proposed in the species table and that no
coordinator accepted or rejected. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_threat_category_proposals",
    query=True,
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: proposal, species, "
                "threat_list, category, proposed_by, proposed_at."
            ),
            ocl=(
                "threatCategoryProposals->select(p | p.state = #Pending)->collect(p | "
                "Tuple{proposal = p.id, species = p.species.id, threat_list = p.threatList, "
                "category = p.category, proposed_by = p.proposedBy.displayName, proposed_at = "
                "recordMadeAt(p)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
