"""The contract tests of get_destination_problem, an operation of MediaService.

The operation returns why the backup or restore destination cannot be used. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_destination_problem",
    query=True,
    definitions=(
        Definition(
            "destination",
            ocl=(
                "if request.oclIsKindOf(BackupRequest) then backupPlaces[request.backup_place] "
                "else CloudStore end"
            ),
            reads="own store",
        ),
    ),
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
            "Every deployment, card and place that the request names exists (UC-15 E1.1).",
            ocl=(
                "(request.oclIsKindOf(BackupRequest) implies "
                "backupPlaces[request.backup_place]->notEmpty()) and "
                "(request.oclIsKindOf(RestoreRequest) implies (request.backup->isEmpty() or "
                "backupPlaces[request.backup]->notEmpty()))"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            "The destination is unavailable or full (UC-15 E1).",
            ocl=(
                "not BackupDestination.connected(destination) or bytesNeeded(request) > "
                "BackupDestination.freeSpace(destination)"
            ),
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: problem, needed, free.",
            ocl=(
                "Tuple{problem = if not BackupDestination.connected(destination) then "
                "#NotConnected else #LacksRoom endif, needed = bytesNeeded(request), free = "
                "BackupDestination.freeSpace(destination)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
