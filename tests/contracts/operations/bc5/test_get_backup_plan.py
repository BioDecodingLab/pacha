"""The contract tests of get_backup_plan, an operation of MediaService.

The operation returns the files that the backup would copy to the place, or verify again, or bring
up to date. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_plan",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup_place]",
            reads="own store",
        ),
        Definition(
            "chosen_deployments",
            ocl=(
                "if request.every_card_not_backed_up then DeploymentView.withCardsNotBackedUp() "
                "else request.deployments->collect(d | DeploymentView[d]) endif"
            ),
            reads="BC4 view",
        ),
        Definition(
            "filesOf(d)",
            ocl=(
                "allMedia->select(m | m.deployment = d.id and (request.verify_again or not "
                "m.verifiedCopy->exists(c | c.backupPlaces = a_place and c.countsAsVerified)))"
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
            "Every deployment, card and backup place that the request names exists (UC-15 main.1).",
            ocl=(
                "request.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.cards->forAll(c | cards[c]->notEmpty()) and "
                "backupPlaces[request.backup_place]->notEmpty()"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "The place is not on the same disk as the local store and not in the cloud store "
                "or its account (UC-15 E4, UC-15 E5)."
            ),
            ocl="BackupDestination.problem(a_place)->isEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, record_files, "
                "place, mode."
            ),
            ocl=(
                "Tuple{deployments = chosen_deployments->collect(d | Tuple{deployment = d.id, code "
                "= d.code, file_count = filesOf(d)->size(), total_size = filesOf(d)->collect(m | "
                "m.sizeBytes)->sum()}), record_files = recordFilesMissingOn(a_place), place = "
                "Tuple{place = a_place.id, name = a_place.name, kind = a_place.kind, keeper = "
                "a_place.keeper, free_space = BackupDestination.freeSpace(a_place), connected = "
                "BackupDestination.connected(a_place), lost = a_place.lost}, mode = if "
                "request.verify_again then #VerifyAgain else if request.only_what_the_place_lacks "
                "then #BringPlaceUpToDate else #CopyMedia endif endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
