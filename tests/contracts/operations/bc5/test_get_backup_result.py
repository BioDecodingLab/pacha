"""The contract tests of get_backup_result, an operation of MediaService.

The operation returns the files that the backup copied, skipped and failed, by deployment. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_result",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup_place]",
            reads="own store",
        ),
        Definition(
            "chosen",
            ocl="request.deployments->collect(d | DeploymentView[d])",
            reads="BC4 view",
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
            (
                "Every deployment, card and backup place that the request names exists (UC-15 "
                "main.4, UC-15 V7.3)."
            ),
            ocl=(
                "request.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.cards->forAll(c | cards[c]->notEmpty()) and "
                "backupPlaces[request.backup_place]->notEmpty()"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, "
                "cards_that_may_be_erased, estimated_time, record_files_verified, "
                "place_left_not_yet_cleaned_list."
            ),
            ocl=(
                "Tuple{deployments = chosen->collect(d | Tuple{deployment = d.id, files_verified = "
                "verifiedOn(d, a_place)->size(), backup_place = a_place.id, verified_on = "
                "verifiedOn(d, a_place)->collect(c | c.verifiedAt)->max(), state = d.state}), "
                "cards_that_may_be_erased = cardsOf(chosen)->select(c | c.backedUp)->collect(c | "
                "c.id)->asSet(), estimated_time = BackupDestination.estimate(a_place), "
                "record_files_verified = verifiedRecordFiles(a_place), "
                "place_left_not_yet_cleaned_list = not holdsErased(a_place)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
