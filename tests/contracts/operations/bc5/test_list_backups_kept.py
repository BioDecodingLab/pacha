"""The contract tests of list_backups_kept, an operation of MediaService.

The operation lists the backup places that the person keeps. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="list_backups_kept",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-36 pre, "
                "UC-36 V9.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 V9.1).",
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: backup, place, holds, "
                "backed_up_on."
            ),
            ocl=(
                "backupPlaces->select(p | p.keeper = person)->collect(p | Tuple{backup = p.id, "
                "place = p.name, holds = holdingsOf(p), backed_up_on = p.lastRunAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
