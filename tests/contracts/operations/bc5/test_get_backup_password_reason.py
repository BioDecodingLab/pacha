"""The contract tests of get_backup_password_reason, an operation of MediaService.

The operation returns why the backup asks for a password now. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_password_reason",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The organisation has no password yet, or a coordinator's role was removed since "
                "the password was given (UC-15 V8.1, UC-15 main.4)."
            ),
            ocl=(
                "not BackupDestination.passwordStatus().accepted or "
                "PeopleView.roleRemovedSince(BackupDestination.passwordStatus().given_on)"
            ),
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason.",
            ocl=(
                "Tuple{reason = if backupPlaces->forAll(p | p.lastRunAt->isEmpty()) then "
                "#FirstBackupOfOrganisation else #CoordinatorRoleRemoved endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
