"""The contract tests of get_backup_removals, an operation of MediaService.

The operation returns what the backup would remove from the place, erased since its last backup
there, and the record files it would replace with their blanked version. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_removals",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup_place]",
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
            "Every deployment, card and backup place that the request names exists (UC-15 V7.1).",
            ocl=(
                "request.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.cards->forAll(c | cards[c]->notEmpty()) and "
                "backupPlaces[request.backup_place]->notEmpty()"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: erased_files, "
                "erased_message_texts, erased_person_files, blanked_record_files, "
                "places_not_yet_cleaned."
            ),
            ocl=(
                "Tuple{erased_files = erasedSince(a_place.lastRunAt, #ErasedFile), "
                "erased_message_texts = MessageView.erasedSince(a_place.lastRunAt)->size(), "
                "erased_person_files = "
                "PeopleView.anonymisedOrErasedSince(a_place.lastRunAt)->size(), "
                "blanked_record_files = BlankingView.blankedSince(a_place.lastRunAt)->size(), "
                "places_not_yet_cleaned = backupPlaces->select(p | p <> a_place and "
                "holdsErased(p))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
