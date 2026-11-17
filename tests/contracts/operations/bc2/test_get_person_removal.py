"""The contract tests of get_person_removal, an operation of Synchronisation.

The operation returns the folders withdrawn from the deleted person and the backups that still hold
her person files. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_person_removal",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A person with this identifier was deleted from the organisation (UC-36 "
                "main-delete.2)."
            ),
            ocl="PersonRemoval.allInstances()->exists(x | x.person = person)",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "The actor holds the coordinator role in force (UC-36 main-delete.2).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, withdrawn_folders, "
                "backups_not_cleaned."
            ),
            ocl=(
                "let r = PersonRemoval.allInstances()->any(x | x.person = person) in Tuple{person "
                "= person, withdrawn_folders = r.foldersHeld(), backups_not_cleaned = "
                "BackupView.holdingPersonFiles(person)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
