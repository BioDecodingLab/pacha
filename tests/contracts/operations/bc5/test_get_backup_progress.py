"""The contract tests of get_backup_progress, an operation of MediaService.

The operation returns how far a backup or restore has got. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_progress",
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
            "Every deployment, card and place that the request names exists (UC-15 E3.1).",
            ocl=(
                "(request.oclIsKindOf(BackupRequest) implies (request.deployments->forAll(d | "
                "DeploymentView[d]->notEmpty()) and request.cards->forAll(c | "
                "cards[c]->notEmpty()) and backupPlaces[request.backup_place]->notEmpty())) and "
                "(request.oclIsKindOf(RestoreRequest) implies ((request.backup->isEmpty() or "
                "backupPlaces[request.backup]->notEmpty()) and (request.deployment->isEmpty() or "
                "DeploymentView[request.deployment]->notEmpty())))"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: files_verified, "
                "files_missing, cards_that_may_be_erased."
            ),
            ocl=(
                "Tuple{files_verified = filesVerifiedSoFar(request), files_missing = "
                "filesMissingSoFar(request), cards_that_may_be_erased = "
                "cardsWhoseFilesAllVerified(request)->collect(c | c.id)->asSet()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
