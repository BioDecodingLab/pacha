"""The contract tests of list_failed_files, an operation of MediaService.

The operation lists the files that a backup or restore could not copy, each with its cause. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="list_failed_files",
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
            "Every deployment, card and place that the request names exists (UC-15 E2.1).",
            ocl=(
                "(request.oclIsKindOf(BackupRequest) implies "
                "backupPlaces[request.backup_place]->notEmpty()) and "
                "(request.oclIsKindOf(RestoreRequest) implies (request.backup->isEmpty() or "
                "backupPlaces[request.backup]->notEmpty()))"
            ),
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: file_name, card.",
            ocl=(
                "failedMedia(request)->collect(m | Tuple{file_name = m.fileName, card = "
                "m.card.label})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
