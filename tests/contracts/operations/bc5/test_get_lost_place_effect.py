"""The contract tests of get_lost_place_effect, an operation of MediaService.

The operation returns the media that lose their verified copy when the place is lost. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_lost_place_effect",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[backup_place]",
            reads="own store",
        ),
        Definition(
            "a_place_media",
            ocl=(
                "allMedia->select(m | m.verifiedCopy->exists(c | c.backupPlaces = a_place and "
                "c.countsAsVerified))"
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
            "A backup place with this identifier exists (UC-15 V6.2).",
            ocl="a_place->notEmpty()",
            param="backup_place",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: "
                "deployments_back_to_ingested, cards_no_longer_backed_up, not_yet_cleaned."
            ),
            ocl=(
                "Tuple{deployments_back_to_ingested = a_place_media->collect(m | "
                "m.deployment)->asSet()->select(d | DeploymentView[d].state = #Archived and not "
                "otherPlaceHoldsAll(d, a_place))->collect(d | DeploymentView[d].code), "
                "cards_no_longer_backed_up = a_place_media->collect(m | m.card)->asSet()->select(c "
                "| not otherPlaceHoldsAll(c, a_place))->collect(c | c.id), not_yet_cleaned = if "
                "holdsErased(a_place) then Tuple{place = a_place.id, lost = true, still_holds = "
                "erasedItemsOn(a_place)} else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
